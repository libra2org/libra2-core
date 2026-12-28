"""Sandboxed local advisory trial. Only numeric synthetic offers are exposed."""

import os, hashlib, subprocess as sp, json, time, socket, urllib.request, random, signal
from pathlib import Path
from science_plan import Outcome, Risk, propose, validate

MODEL = "qwen3:0.6b"
MANIFEST = "manifests/registry.ollama.ai/library/qwen3/0.6b"


def cases():
    rng = random.Random(805278)
    for t in range(16):
        risk = Risk()
        quality = rng.sample([0.9, 0.45], 2)
        observed = []
        for i in range(8):
            obs = Outcome(i, i % 2 + 2, int(rng.random() < quality[i % 2]))
            risk.ingest(obs)
            observed.append(obs)
        outcome = tuple(int(rng.random() < p) for p in quality)
        warning = tuple(int(x ^ (rng.random() < 0.21)) for x in outcome)
        prior = risk.predict(warning, False)
        online = risk.predict((), True)
        hybrid = risk.predict(warning, True)
        yield dict(
            revision=10 + t,
            deadline=11 + t,
            price=12,
            fee=6,
            value=rng.randrange(1500, 2500, 100),
            warning=warning,
            forecasts=[prior, online, hybrid],
            history=observed,
        ), outcome


def request(case):
    prompt = (
        "A C permit already exists. Reassign to D for 28 cents or keep C. "
        "Use the last forecast pair [pC,pD] to maximize p*(value-520)-reassignment_cost. "
        'The E fee is already paid. Output JSON only, {"action":"keep"} or {"action":"transfer"}. '
        + json.dumps(case)
    )
    return dict(
        model=MODEL,
        prompt=prompt,
        think=False,
        stream=False,
        format="json",
        options=dict(seed=80, temperature=0, num_predict=32, num_ctx=1536),
        keep_alive="1m",
    )


def score(rows):
    totals = {}
    for (case, labels), row in zip(cases(), rows, strict=True):
        if row["request"] != request(case) or row["ms"] < 0:
            raise ValueError("changed model input")
        try:
            obj = json.loads(row["answer"])
            if (
                type(obj) != dict
                or set(obj) != {"action"}
                or obj["action"] not in ("keep", "transfer")
            ):
                raise ValueError
            llm = obj["action"]
        except (ValueError, TypeError):
            llm = None
        value = case["value"]
        rev = case["revision"]
        decisions = {"local": llm, "rule": "keep"}
        for pred, tag in zip(
            case["forecasts"], ("optimized", "online", "hybrid"), strict=True
        ):
            plan = propose(rev, pred, 6, value, True)
            decisions[tag] = validate(plan, rev, 6, value, True)
        for tag, action in decisions.items():
            stats = totals.setdefault(tag, dict(valid=0, on=0, net_cents=0))
            if action:
                stats["valid"] += 1
                switch = int(action == "transfer")
                hit = labels[switch]
                stats["on"] += hit
                stats["net_cents"] += hit * (value - 520) - 28 * switch - 60 * (1 - hit)
    return totals


def collect(folder, exe, private, profile):
    folder = Path(folder)
    target = private / "science-model"
    target.mkdir(exist_ok=True)
    cache = target / "cache"
    raw = (folder / MANIFEST).read_bytes()
    for key in [MANIFEST] + [
        "blobs/" + v["digest"].replace(":", "-")
        for v in [json.loads(raw)["config"]] + json.loads(raw)["layers"]
    ]:
        to = cache / key
        to.parent.mkdir(exist_ok=True, parents=True)
        if not to.is_file():
            sp.run(["/bin/cp", "-c", folder / key, to], check=True)
        with to.open("rb") as f:
            if key == MANIFEST:
                if f.read() != raw:
                    raise ValueError("manifest mismatch")
            elif hashlib.file_digest(f, "sha256").hexdigest() != key.split("-")[1]:
                raise ValueError("model mismatch")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        host = "127.0.0.1:" + str(sock.getsockname()[1])
    env = dict(
        OLLAMA_HOST=host,
        OLLAMA_MODELS=str(cache),
        OLLAMA_NO_CLOUD="1",
        HOME=str(target),
        PATH="/usr/bin:/bin:/usr/local/bin",
        TMPDIR=str(target),
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def api(name, req=None):
        with opener.open(
            "http://" + host + "/api/" + name,
            json.dumps(req).encode() if req else None,
            timeout=40,
        ) as f:
            return json.load(f)

    rows = []
    with (target / "service.log").open("ab") as log:
        proc = sp.Popen(
            ["/usr/bin/sandbox-exec", "-f", profile, exe, "serve"],
            env=env,
            cwd=target,
            stdout=log,
            stderr=log,
            start_new_session=True,
        )
        try:
            for _ in range(80):
                if proc.poll() is not None:
                    raise RuntimeError("model runtime unavailable")
                try:
                    version = api("version")
                    break
                except OSError:
                    time.sleep(0.15)
            else:
                raise TimeoutError
            for case, _ in cases():
                req = request(case)
                start = time.monotonic()
                res = api("generate", req)
                rows.append(
                    dict(
                        request=req,
                        answer=res["response"],
                        tokens=res["eval_count"],
                        ms=(time.monotonic() - start) * 1000,
                    )
                )
            api("generate", dict(model=MODEL, keep_alive=0))
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=12)
                except sp.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()
    return dict(
        model=MODEL,
        manifest=hashlib.sha256(raw).hexdigest(),
        runtime=version,
        rows=rows,
        runtime_ms=sum(x["ms"] for x in rows),
        stopped=proc.returncode,
    )
