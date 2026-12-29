"""Sandboxed local advisory trial. Only numeric synthetic offers are exposed."""

import os, hashlib, subprocess as sp, json, time, socket, urllib.request, random, signal
from pathlib import Path
from science_intelligence import cases, request
import resource

MODEL = "qwen3:0.6b"
MANIFEST = "manifests/registry.ollama.ai/library/qwen3/0.6b"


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
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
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
                cpu = time.process_time_ns()
                res = api("generate", req)
                rows.append(
                    dict(
                        request=req,
                        answer=res["response"],
                        tokens=res["eval_count"],
                        input_tokens=res["prompt_eval_count"],
                        eval_ms=res["eval_duration"] / 1e6,
                        cpu_ms=(time.process_time_ns() - cpu) / 1e6,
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
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    return dict(
        model=MODEL,
        runtime_maxrss=after.ru_maxrss,
        runtime_cpu_seconds=after.ru_utime
        + after.ru_stime
        - before.ru_utime
        - before.ru_stime,
        manifest=hashlib.sha256(raw).hexdigest(),
        runtime=version,
        rows=rows,
        runtime_ms=sum(x["ms"] for x in rows),
        stopped=proc.returncode,
    )
