"""Return laboratory. Seven local validators, test octas, one process and one key home per party.

The harness knows no signing key. It writes down what each attempt should do, asks the party to do
it, and keeps the authenticated outcome. A mismatch stops the run and the run is preserved.
"""
import contextlib, hashlib, http.client, http.server, json, os, re, secrets, shutil, signal, socket, subprocess as sp, sys, threading, time, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
for p in ("standard", "continuity", "stranger"): sys.path.insert(0, str(HERE.parent / p))
from lab22 import Industry, R, V, L, BIN, audit, caught_up, cmds, load, sandbox, save, short
from roles import ZERO, check, normalize, serial
from native19 import readproof
from outside25 import exchange, spec

OFFICES = ("publisher", "registry", "steward")
CODES = dict(AUTH=1, DATA=2, CAP=3, STATE=4, TIME=5, MONEY=6, GROUP_CAP=7)
SOURCES = {"exit": HERE.parent / "exit/workshop/sources/exit.move", "return": HERE / "workshop/sources/return.move"}


def naive(text):
    """The matched control: the same charter with only the no-resurrection block removed."""
    a, rest = text.split("        // BEGIN no-resurrection\n"); _, b = rest.split("        // END no-resurrection\n"); return a + b


def verdict(x):
    if x["success"]: return "OK"
    n = re.search(r"code: (\d+)", x["execution"] or ""); return next((k for k, v in CODES.items() if n and v == int(n[1])), "OTHER " + str(x["execution"])[:120])


def free_port():
    with socket.socket() as s: s.bind(("127.0.0.1", 0)); return s.getsockname()[1]


class Doors(Industry):
    charter = "return"
    customers = ("acme",)
    workers = 2
    suppliers = dict(forge=300_000, mill=200_000)
    nominees = {}            # principal: nominee account
    extra = ()               # funded addresses with no role
    deposit = 1_000_000

    def __init__(self, kind):
        self.cast = OFFICES + tuple(self.suppliers) + tuple(self.nominees.values()) + tuple(self.extra) + tuple(self.customers)
        self.children_of = {c: [f"{c}-{i}" for i in range(self.workers)] for c in self.customers}
        self.accounts = self.cast + tuple(w for ws in self.children_of.values() for w in ws)
        check(len(self.accounts) <= 31, "bootstrap transfers")
        super().__init__(kind, 0); self.participant = HERE / "actor25.py"; self.attempts = 0; self.facts = {}

    # --- deployment -----------------------------------------------------------------------
    def package_profile(self, package):
        text = SOURCES["exit" if self.charter == "exit" else "return"].read_text()
        (package / "sources/industry.move").write_text(naive(text) if self.charter == "naive" else text)

    def prepare(self):
        self.setup(); self.new("seed", fund=False)
        for n in self.accounts: self.new(n); self.dirs[n] = self.d / ("person-" + n)
        self.target = self.addr["publisher"] + "::lot"; dest = self.d / "package.json"; package = self.d / "package"; (package / "sources").mkdir(parents=True)
        (self.d / "libra2-move").symlink_to(HERE.parents[1] / "libra2-move", target_is_directory=True)
        (package / "Move.toml").write_text((HERE.parent / "continuity/workshop/Move.toml").read_text().replace("../../../libra2-move", "../libra2-move")); self.package_profile(package)
        sp.run(sandbox(L / "offline.sb", BIN / "libra2", "move", "build-publish-payload", "--package-dir", package, "--named-addresses", "institution=" + self.addr["publisher"], "--included-artifacts", "none",
                       "--json-output-file", dest, "--skip-fetch-latest-git-deps", "--assume-yes"), check=True, timeout=900, stdout=sp.DEVNULL)
        self.send("publisher", "publish_package_txn", *[x["value"] for x in load(dest)["args"]]); (self.d / "owner0/keys").unlink()
        self.a = {n: short(x) for n, x in self.addr.items()}; self.port = {n: free_port() for n in ("registry", "steward", *self.customers)}
        self.anchor = dict(pin=self.pin, kind=self.kind, index=0, waypoint=self.waypoint, addresses=self.a, until=int(self.read()["ledger_timestamp"]) // 1000000 + 3000, payload=hashlib.sha256(dest.read_bytes()).hexdigest(),
                           source=hashlib.sha256((package / "sources/industry.move").read_bytes()).hexdigest(), charter=self.charter, revision=sp.check_output(["git", "rev-parse", "HEAD"], text=True, cwd=HERE).strip())
        shutil.copyfile(dest, self.out / "package.json")
        for d in self.dirs.values(): self.pins(d)
        for n in self.cast:
            d = self.dirs[n]; children = {k: str(self.dirs[k]) for k in self.children_of.get(n, ())}; allowed = " ".join(f'(subpath "{x}")' for x in [d, *children.values()])
            (d / "policy.sb").write_text((L / "loopback.sb").read_text() + f'\n(deny file-read-data file-write* (subpath "{V}/private") (subpath "{V}/runs"))\n(deny file-write* (subpath "{V}"))\n(allow file-read-data file-write* {allowed})\n')
            save(d / "firm.json", dict(self.anchor, name=n, children=children, sdk=cmds()["python"], apis=["http://" + x + "/v1" for x in self.apis[1::-1]], port=self.port.get(n), offices={k: self.port[k] for k in ("registry", "steward")},
                                       policy=dict(deposit=self.deposit, limit=1_000_000, lots=list(range(6)))))
        save(self.out / "anchor.json", self.anchor)
        self.act("publisher", ("form", self.a["registry"], self.a["steward"])); self.admit(*self.suppliers, *self.customers)

    def start_firm(self, name, verb):
        d = self.dirs[name]; (d / "ready").unlink(missing_ok=True); super().start_firm(name, verb)
        if verb in ("office", "signer"): self.until(lambda: (d / "ready").exists() or self.actors[name].poll() is not None, 40)

    # --- recorded attempts ------------------------------------------------------------------
    def note(self, **kw):
        with (self.out / "attempts.ndjson").open("a") as f: print(json.dumps(kw, sort_keys=True), file=f, flush=True)

    def level(self):
        """Wait until both public seats have executed what either had. A sequence number read from a lagging seat is never accepted."""
        def head(api):
            with urllib.request.urlopen(f"http://{api}/v1", timeout=8) as r: return int(json.loads(r.read())["ledger_version"])
        top = max(map(head, self.apis[:2])); self.until(lambda: min(map(head, self.apis[:2])) >= top, 120)

    def many(self, calls, verb="tx"):
        """calls: {party: [(op, *args[, options])]}. Parties act concurrently, each in order."""
        self.level(); plan = {}
        for who, ops in calls.items():
            check(who not in self.actors, who + " is busy"); rows = []
            for op in ops:
                opt = op[-1] if type(op[-1]) is dict else {}; args = op[:-1] if opt else op; self.attempts += 1
                rows.append((self.attempts, opt.get("expect", "OK"), dict(key=opt.get("key", who), op=args[0], args=list(args[1:]))))
                if verb == "tx": self.note(event="expect", n=self.attempts, by=rows[-1][2]["key"], op=args[0], args=list(args[1:]), outcome=rows[-1][1], why=opt.get("why"))
            plan[who] = rows; save(self.dirs[who] / "in.json", [r[2] for r in rows]); self.start_firm(who, verb)
        out = {}
        for who, rows in plan.items():
            self.wait_firm(who, 400); got = load(self.dirs[who] / "out.json"); out[who] = got
            if verb == "tx":
                for (n, want, q), x in zip(rows, got, strict=True):
                    self.note(event="got", n=n, outcome=verdict(x), **{k: x[k] for k in ("hash", "version", "gas")}); print(n, q["key"], q["op"], verdict(x), x["gas"], flush=True)
                    check(verdict(x) == want, (who, q["op"], "wanted", want, "got", verdict(x)))
        return out

    def act(self, who, *ops): return self.many({who: list(ops)})[who]

    def admit(self, *names, **join):
        ids = [self.a[n] for n in names]; self.act("registry", *[("permit", i) for i in ids]); self.act("steward", *[("permit", i) for i in ids])
        heir = lambda n: self.a[self.nominees[n]] if n in self.nominees else secrets.token_hex(32)
        self.many({n: [("join", heir(n), 0, 2, self.suppliers[n], 120_000) if n in self.suppliers else ("join", heir(n), join.get("deposit", self.deposit), 1, 0, 0)] for n in names})

    # --- state and services ---------------------------------------------------------------
    def m(self): return normalize(self.market())
    def who(self, n, m=None): return next(p for p in (m or self.m())["people"] if p["id"] == self.a[n])
    def now(self): return int(self.read()["ledger_timestamp"]) // 1000000
    def version(self): return int(self.read()["ledger_version"])
    def serve(self, *names):
        for n in names: self.start_firm(n, "office" if n in ("registry", "steward") else "signer")
    def supplying(self, *names):
        for n in names: self.start_firm(n, "supply")
    def stop(self, *names):
        for n in names: (self.dirs[n] / "pause").touch()
        for n in names: self.wait_firm(n, 90)

    def terms(self, c, w, s, lot, price, a=35, b=44):
        w = f"{c}-{w}"; return serial(self.pin, self.a[w], lot, ZERO, self.a[s]), self.a[s], price, a, b, ZERO, lot

    def delegate(self, c, w, s, limit=1_000_000, until=None):
        w = f"{c}-{w}"; u = until or self.now() + 3000; self.act(c, ("grant", self.a[c], self.a[w], self.a[s], limit, u), ("grant", self.a[c], self.a[w], self.a[s], limit, u, dict(key=w)))

    def book(self, c, w, s, lot, expect="OK", why=None, price=None):
        t = self.terms(c, w, s, lot, price or self.suppliers[s]); return t[0], self.act(c, ("order", *t, dict(key=f"{c}-{w}", expect=expect, why=why)))[0]

    def use(self, c, job):
        self.until(lambda: next(j for j in self.m()["jobs"] if j["id"] == job)["state"] >= 2, 40); return self.act(c, ("consume", job))[0]

    def buy(self, c, w, s, lot, price=None): j, _ = self.book(c, w, s, lot, price=price); self.use(c, j); return j

    def reopen(self, n, *args, expect="OK"):
        self.act("registry", ("permit", self.a[n])); self.act("steward", ("permit", self.a[n])); return self.act(n, ("rejoin", self.a[n], *args, dict(expect=expect)))[0]

    # --- raw transport and clients ---------------------------------------------------------
    def post(self, blob, seat=0):
        conn = http.client.HTTPConnection(self.apis[seat], timeout=8)
        try:
            conn.request("POST", "/v1/transactions", bytes.fromhex(blob), {"Content-Type": "application/x.libra2.signed_transaction+bcs"}); r = conn.getresponse(); return r.status, json.loads(r.read(8192) or b"null")
        finally: conn.close()

    def outcome(self, h):
        d = self.d / "reader"; self.pins(d); (d / "proofs").mkdir(exist_ok=True)
        for _ in range(40):
            try: x = readproof(d, self.pin, self.waypoint, h, True); return dict(hash=h, outcome=verdict(x), version=x["version"], gas=x["gas"], payer=x["payer"])
            except ValueError: time.sleep(0.8)
        return dict(hash=h, outcome="never committed")

    def release(self, held, expect, why):
        """Deliver bytes that were signed earlier and withheld."""
        self.attempts += 1; n = self.attempts; self.note(event="expect", n=n, by="withheld", op="deliver signed bytes", args=[held["hash"]], outcome=expect, why=why)
        status, _ = self.post(held["blob"]); x = self.outcome(held["hash"]); x["status"] = status; self.note(event="got", n=n, **x); print(n, "withheld", x["outcome"], flush=True)
        check(x["outcome"] == expect, ("withheld", "wanted", expect, x)); return x

    def isolated(self, name, cmd, timeout=300):
        d = self.d / name; rule = d / "policy.sb"
        rule.write_text((L / "loopback.sb").read_text() + f'\n(deny file-read-data file-write* (subpath "{self.d.parent}") (subpath "{R.parent}"))\n(deny file-write* (subpath "{V}"))\n(allow file-read-data file-write* (subpath "{d}"))\n')
        env = {k: os.environ[k] for k in ("PATH", "NODE", "V", "BIN")}
        env.update(TMPDIR=str(d), HOME=str(d), NO_PROXY="*", PYTHONDONTWRITEBYTECODE="1", ALINK_PY=sys.executable, PYTHONPATH=str(HERE.parents[2] / "libra2-python-sdk"), PYTHONNOUSERSITE="1")
        with (self.d / (name + ".log")).open("ab") as log: return sp.run(sandbox(rule, *cmd), env=env, cwd=d, stdout=log, stderr=log, timeout=timeout).returncode

    def client(self, name, customer, language, need, cut=None, url=None):
        """A replacement that starts from an empty directory. Returns its exit code and its files."""
        d = self.d / name; self.pins(d)
        save(d / "trust.json", dict(pin=self.pin, waypoint=self.waypoint, principal=self.a[customer], minimum=self.since, addresses=dict(publisher=self.a["publisher"]), url=url or "http://" + self.apis[0] + "/v1",
                                    signer=f"127.0.0.1:{self.port[customer]}", need=need, returnCost=75_000, **(dict(cut=cut) if cut else {})))
        t = time.time(); rc = self.isolated(name, [os.environ["NODE"], HERE / "client25.mjs"] if language == "node" else [sys.executable, "-B", HERE / "client25.py"]); out = self.out / name; out.mkdir()
        for f in ("trust.json", "scope.json", "decision.json", "result.json", "clock.ndjson"):
            if (d / f).exists(): shutil.copyfile(d / f, out / f)
        if (d / "spans").exists(): shutil.copytree(d / "spans", out / "spans")
        r = dict(name=name, language=language, exit=rc, seconds=round(time.time() - t, 1), cut=cut, result=load(out / "result.json") if (out / "result.json").exists() else None, scope=load(out / "scope.json") if (out / "scope.json").exists() else None)
        print("client", name, language, rc, r["seconds"], flush=True)
        if rc and not cut and os.environ.get("DEV25"):
            # Development only: keep the network up while the client is repaired, then start another empty client.
            print((self.d / (name + ".log")).read_text()[-700:], flush=True); self.until((R / "retry").exists, 1500); (R / "retry").unlink(); return self.client(name + "x", customer, language, need, cut, url)
        if rc and not cut: raise RuntimeError((name, rc, (self.d / (name + ".log")).read_text()[-900:]))
        return r

    @contextlib.contextmanager
    def liar(self, hide):
        """A gateway that answers truthfully except that its listing omits one charter transaction."""
        api = self.apis[0]; seen = []
        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                with urllib.request.urlopen(f"http://{api}{self.path}", timeout=8) as r: body = r.read()
                if self.path.startswith("/v1/transactions?"):
                    rows = json.loads(body); keep = [x for x in rows if short(x["hash"]) != hide]; seen.append(len(rows) - len(keep)); body = json.dumps(keep).encode()
                self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
        try: yield f"http://127.0.0.1:{srv.server_address[1]}/v1", seen
        finally: srv.shutdown(); srv.server_close()

    # --- one run -------------------------------------------------------------------------------
    def trial(self): raise NotImplementedError

    def run(self):
        started = time.time()
        try:
            self.prepare(); self.since = self.version(); self.trial()
            for n in list(self.actors): (self.dirs[n] / "pause").touch()
            for n in list(self.actors): self.wait_firm(n, 90)
            tip = self.version(); self.until(lambda: caught_up(self.read, tip) and self.epoch() >= 3, 260); receipts = self.snapshot()
        finally:
            for n in list(self.actors): self.halt(n)
            self.close()
            if self.facts: save(self.out / "facts.json", self.facts)
        self.consensus_trace(); audit(self.out, receipts)
        for n in self.cast:
            f = self.dirs[n] / "actor.ndjson"
            if f.exists(): shutil.copyfile(f, self.out / (n + "-actor.ndjson"))
        self.facts.update(kind=self.kind, charter=self.charter, seconds=round(time.time() - started), attempts=self.attempts); save(self.out / "facts.json", self.facts)
        with (R / "trial").open("x") as f: print(self.out.name, file=f)
        print("COMPLETE", json.dumps(self.facts)[:1500], flush=True)
