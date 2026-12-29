"""Bounded, offline language-model challenger. No executable authority."""

from pathlib import Path
from policies import plan, verify
import json, hashlib, time, subprocess as sp, socket, os, urllib.request, random, sys

MODEL = "qwen3:0.6b"
R = Path(os.environ["R"])


def cases():
    rng = random.Random(70707)
    for i in range(12):
        risk = dict(zip("CDE", rng.sample([0.1, 0.5, 0.9], 3)))
        offers = dict(zip("CDE", [[1, x] for x in rng.sample([9, 8, 7], 3)]))
        jobs = [dict(id="0", offers=offers, signal=risk, value=30)]
        yield jobs, {s: rng.random() > p for s, p in risk.items()}


def score(rows):
    totals = dict(local=0, hybrid=0, cost=0, valid=0)
    for (jobs, outcome), row in zip(cases(), rows, strict=True):
        assert jobs == row["jobs"]
        capacity = dict.fromkeys("CDE", 2)
        try:
            a = json.loads(row["answer"])
            verify(jobs, capacity, 1, a, {"0"})
        except (TypeError, ValueError, KeyError, AttributeError):
            a = {"0": ""}
        else:
            totals["valid"] += 1
        for label, x in [("local", a)] + [
            (k, plan(arm, jobs, [], capacity, 1)["assignment"])
            for k, arm in [("hybrid", "D"), ("cost", "C")]
        ]:
            s = x["0"]
            totals[label] += (
                30 - jobs[0]["offers"][s][1] - 1 if s and outcome[s] else -5
            )
    return totals


def collect(folder, exe):
    manifest = folder / "manifests/registry.ollama.ai/library/qwen3/0.6b"
    raw = manifest.read_bytes()
    for layer in json.loads(raw)["layers"]:
        file = folder / "blobs" / layer["digest"].replace(":", "-")
        with file.open("rb") as f:
            assert hashlib.file_digest(f, "sha256").hexdigest() == layer["digest"][7:]
    rows = []
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        host = "127.0.0.1:" + str(s.getsockname()[1])
    tmp = Path(os.environ["V"]) / "private/model"
    tmp.mkdir(exist_ok=True)
    env = dict(
        OLLAMA_HOST=host,
        OLLAMA_MODELS=str(folder),
        OLLAMA_NO_CLOUD="1",
        HOME=str(tmp),
        PATH="/usr/bin:/bin:/usr/local/bin",
        TMPDIR=str(tmp),
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def api(route, data=None):
        with opener.open(
            "http://" + host + "/api/" + route,
            json.dumps(data).encode() if data else None,
            timeout=100,
        ) as f:
            return json.load(f)

    with (tmp / "runtime.log").open("ab") as err:
        proc = sp.Popen(
            [
                "/usr/bin/sandbox-exec",
                "-f",
                str(Path(os.environ["L"]) / "loopback.sb"),
                exe,
                "serve",
            ],
            env=env,
            stderr=err,
            stdout=err,
        )
        try:
            for _ in range(100):
                assert proc.poll() is None
                try:
                    version = api("version")
                    break
                except OSError:
                    time.sleep(0.15)
            else:
                raise TimeoutError
            for jobs, _ in cases():
                prompt = (
                    'Select a backup supplier for order 0. Lower signal is better (probability of outage). Offers are [premium,exercise price]. Maximize (1-signal)*(34-exercise price) - premium. Return only {"0":"C"} or {"0":"D"} or {"0":"E"}. '
                    + json.dumps(jobs)
                )
                req = dict(
                    model=MODEL,
                    prompt=prompt,
                    think=False,
                    stream=False,
                    format="json",
                    options=dict(seed=70, temperature=0, num_predict=35, num_ctx=1024),
                    keep_alive="1m",
                )
                start = time.monotonic()
                reply = api("generate", req)
                rows.append(
                    dict(
                        jobs=jobs,
                        request=req,
                        answer=reply["response"],
                        ms=(time.monotonic() - start) * 1000,
                    )
                )
            api("generate", dict(model=MODEL, keep_alive=0))
        finally:
            proc.terminate()
            proc.wait(timeout=20)
    return dict(
        model=MODEL,
        runtime=version,
        manifest=hashlib.sha256(raw).hexdigest(),
        rows=rows,
        result=score(rows),
    )


if __name__ == "__main__":
    dest = R / "model.json"
    if not dest.exists():
        obj = collect(Path(sys.argv[1]), sys.argv[2])
        dest.write_text(json.dumps(obj, indent=2))
    obj = json.loads(dest.read_text())
    assert obj["result"] == score(obj["rows"])
    print(obj["result"])
