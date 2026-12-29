"""Portable one-order capabilities. No private wallet data enters these calls."""

from native import HERE, V, L, digest, need, os, sys, Path, json, sp, time, sandbox, put
from nacl.signing import VerifyKey

ROOT = HERE.parents[2]
SPEC = json.loads((HERE / "spec.json").read_bytes())
TOOLS = {
    "python": [sys.executable, "-B", ROOT / "libra2-python-sdk/examples/agent_org_link.py"],
    "rust": [V / "fed/debug/agent-org-link"],
    "typescript": [
        os.environ["NODE"],
        "--experimental-strip-types",
        ROOT / "libra2-ts-sdk/examples/agent-org-link.mts",
    ],
}
ZERO = "0" * 64


def wire(x):
    return json.dumps(x, separators=(",", ":")).encode()


def invoke(lang, folder, command):
    res = sp.run(
        sandbox(folder / "policy.sb", *TOOLS[lang]),
        cwd=folder,
        input=wire(command),
        capture_output=True,
        timeout=15,
        env={"PATH": "/usr/bin:/bin", "PYTHONNOUSERSITE": "1", "NODE_NO_WARNINGS": "1"},
    )
    need(not res.returncode, (lang, res.stderr[-260:]))
    return json.loads(res.stdout)


def verify(log):
    grant = log["grant"]
    for i, (q, s, tx, h, reply) in enumerate(log["steps"]):
        need(q == grant[:6] + [i, SPEC["methods"][i]] + grant[6:] and q[0] == "0.4.0", "binding")
        VerifyKey(bytes.fromhex(q[4])).verify(wire(q), bytes.fromhex(s))
        VerifyKey(bytes.fromhex(q[5])).verify(
            wire([q, s, SPEC["statuses"][i], tx, h]), bytes.fromhex(reply)
        )
        if i < 6:
            need(tx == ZERO and h == 0, "premature claim")
        else:
            need(
                h > 0 and tx != ZERO and (i == 6 or log["steps"][6][2:4] == [tx, h]),
                "native receipt",
            )
    need(len(log["steps"]) == 8, "incomplete")


class Link:
    def __init__(self, lab, c, g, order):
        self.c, self.g = c, g
        self.path = lab.d / ("link-" + order["id"])
        self.path.mkdir()
        self.cp, self.gp = [self.path / k for k in ("client", "gateway")]

        def init(p, lang):
            p.mkdir()
            rule = (
                L / "offline.sb"
            ).read_text() + f'\n(deny file-read-data file-write* (subpath "{V}/private"))\n(allow file-read-data file-write* (subpath "{p}"))\n'
            (p / "policy.sb").write_text(rule)
            return invoke(lang, p, ["init"])

        grant = [
            "0.4.0",
            lab.pin,
            order["id"],
            order["generation"],
            init(self.cp, c),
            init(self.gp, g),
            int(time.time()) + 900,
            digest(order["terms"]),
            order["amount"],
            order["artifact"],
        ]
        for p in [self.cp, self.gp]:
            (p / "grant").write_bytes(wire(grant))
        self.log = dict(grant=grant, client=c, gateway=g, steps=[])
        self.journal = self.path / "cursor.json"
        put(self.journal, self.log)

    def step(self, i, receipt=None):
        log = json.loads(self.journal.read_bytes())
        need(i == len(log["steps"]), "out of order")
        grant = log["grant"]
        q = grant[:6] + [i, SPEC["methods"][i]] + grant[6:]
        sig = invoke(self.c, self.cp, ["issue", q, "", ZERO, 0, ""])
        tx, h = (receipt["hash"][2:], receipt["version"]) if receipt else (ZERO, 0)
        request = [q, sig, tx, h]
        reply = invoke(self.g, self.gp, ["serve", *request, ""])
        need(
            invoke(self.c, self.cp, ["accept", *request, reply]) == SPEC["statuses"][i],
            "bad status",
        )
        log["steps"].append([*request, reply])
        put(self.journal, log)
        self.log = log

    def replay(self, gateway, count):
        """A fresh implementation must reproduce every persisted reply exactly."""
        log = json.loads(self.journal.read_bytes())
        need(
            log["grant"] == self.log["grant"]
            and log["client"] == self.c
            and log["gateway"] == self.log["gateway"]
            and len(log["steps"]) == count,
            "journal binding",
        )
        for i, (q, sig, tx, height, reply) in enumerate(log["steps"]):
            need(q[6] == i, "reordered cursor")
            packet = [q, sig, tx, height]
            need(invoke(gateway, self.gp, ["serve", *packet, ""]) == reply, "gateway divergence")
            need(
                invoke(self.c, self.cp, ["accept", *packet, reply]) == SPEC["statuses"][i],
                "client divergence",
            )
        self.log = log

    def settle(self, receipt):
        for i in [6, 7]:
            self.step(i, receipt)
        q, s, t, h, r = self.log["steps"][-1]
        need(invoke(self.g, self.gp, ["serve", q, s, t, h, ""]) == r, "non-idempotent gateway")
        for lang, path, cmd in [
            (self.c, self.cp, ["accept", q, s, t, h, "0" * 128]),
            (self.g, self.gp, ["serve", q, s, t, h + 1, ""]),
            (self.g, self.gp, ["serve", ["0.3.0", *q[1:]], s, t, h, ""]),
        ]:
            try:
                invoke(lang, path, cmd)
            except ValueError:
                pass
            else:
                raise ValueError("accepted invalid retry")
        verify(self.log)
        return self.log
