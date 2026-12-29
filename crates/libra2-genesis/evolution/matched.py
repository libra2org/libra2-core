"""Supplementary matched singleton crossover. Never mutates the primary IX study."""

import ast, hashlib, json, os, random, statistics as st, sys, time, subprocess as sp, math
from pathlib import Path
from matched_cell import persist, WIDTH

if not __debug__:
    raise RuntimeError("validation requires assertions")
HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "enterprise"
V = Path(os.environ["V"])
R = Path(os.environ["R"])
FOLDER = R / "matched"
REG = R / "matched-registry.json"
SUMMARY = FOLDER / "report.json"
ADAPTER = V / "private" / "matched-v8-workload"
CELLS = ("v8-direct", "v8-native", "v9-direct", "v9-native")
REQUEST = """def request(order):
    _require(type(order) is int and 0 <= order < 4, "order")
    return dict(version=VERSION, order=order, stock=[WIDTH,HEIGHT],
                parts=[[7 if order%2==0 else 5,10]], rotation=False,
                deadline=26, units="grid cells")


"""


def load(path):
    return json.loads(path.read_bytes())


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def identity(source):
    return sha(ast.dump(ast.parse(source)).encode())


def adapter(read_only):
    # Only change the emitted order book. Do not modify the bind, geometry,
    # layout, verification, consumer, membership or authorization code.
    if not read_only:
        ADAPTER.mkdir(exist_ok=True, parents=True)
    assert ADAPTER.is_dir() and not ADAPTER.is_symlink()
    names = ("network.py", "account.py", "principal.py", "goods.py")
    assets = {}
    assert set(p.name for p in ADAPTER.iterdir()).issubset(names)
    for name in names:
        raw = (OLD / name).read_text()
        path = ADAPTER / name
        if name == "goods.py":
            start = raw.index("def request(order):")
            end = raw.index("def _request(req):")
            raw = raw[:start] + REQUEST + raw[end:]
        if not path.exists() and not read_only:
            path.write_text(raw)
        assert not path.is_symlink() and identity(path.read_bytes()) == identity(raw)
        assets[name] = sha(path.read_bytes())
    return assets


def stamps(read_only):
    sources = [
        OLD / f for f in ("network.py", "account.py", "principal.py", "goods.py")
    ]
    sources += [
        HERE / f
        for f in (
            "network.py",
            "account.py",
            "principal.py",
            "router.py",
            "goods.py",
            "economy.py",
            "matched_cell.py",
            "matched.py",
        )
    ]
    sources += [HERE.parent / "factory" / "lab.py", HERE.parent / "factory" / "wire.py"]
    return dict(
        source={
            p.parent.name + "/" + p.name: identity(p.read_bytes()) for p in sources
        },
        adapter=adapter(read_only),
    )


def schedule(seed):
    rng = random.Random(seed)
    return [rng.sample(CELLS, len(CELLS)) for _ in range(3)]


def register(verify):
    info = stamps(verify)
    if not REG.exists() and not verify:
        assert not FOLDER.exists()
        seed = os.urandom(16).hex()
        data = dict(
            created=time.time(),
            seed=seed,
            blocks=schedule(seed),
            inputs=info,
            work=dict(
                widths=list(WIDTH),
                height=10,
                stock=[12, 10],
                rotation=False,
                price=10,
                deadline=26,
            ),
            scope="Supplementary geometric workload match. VIII mandatory charter with standby and IX partner service. No fault injection. No primary-gate substitution.",
            estimands="Native mean approval milliseconds and escrow duration per output. Incremental mean cost over own direct arm, p95 of whole 4-order production windows. Block resampling across complete blocks only. At most three blocks, descriptive.",
            cost="0.025 per cell second + 0.0001 per gas + 0.0005 per escrow-unit second + 0.001 per signed economic intent approval",
            stopping="All 12 cells once, including retained failures. No resubmission after interruption. Incomplete blocks excluded from paired contrasts, reported separately.",
        )
        persist(REG, data)
    data = load(REG)
    assert data["inputs"] == info and data["blocks"] == schedule(data["seed"])
    if not verify:
        FOLDER.mkdir(exist_ok=True)
    return data


def cell(block, arm, verify):
    profile, kind = arm.split("-")
    target = FOLDER / f"{block}-{arm}.json"
    if target.exists() and not verify:
        return load(target)
    if verify:
        row = load(target)
        assert (row["profile"], row["kind"], row["block"]) == (profile, kind, block)
        if row["state"] != "completed":
            return row
    else:
        assert not any((V / "active").iterdir())
        row = dict(
            state="started",
            block=block,
            profile=profile,
            kind=kind,
            started=time.time(),
        )
        persist(target, row)
    cmd = [
        sys.executable,
        "-B",
        str(HERE / "matched_cell.py"),
        "verify" if verify else "execute",
        profile,
        kind,
        str(target),
        str(ADAPTER),
    ]
    start = time.monotonic()
    print(time.ctime(), block, arm, cmd[3], flush=True)
    result = sp.run(cmd, cwd=HERE, env=dict(os.environ, R=str(FOLDER)), check=False)
    row = load(target)
    if result.returncode:
        if verify:
            raise RuntimeError("verification error")
        seconds = time.monotonic() - start
        row.update(
            state="failed",
            elapsed=seconds,
            exit=result.returncode,
            minimum_cost=0.025 * seconds,
        )
        persist(target, row)
    else:
        assert row["state"] == "completed"
    return row


def stats(table, blocks):
    metrics = (
        "setup",
        "full_seconds",
        "admission",
        "production_seconds",
        "closure",
        "verification",
        "approval_ms",
        "capital_per",
        "gas",
        "signatures",
        "revisions",
        "cost",
        "start_load",
        "end_load",
        "child_cpu_s",
        "child_peak_bytes",
    )

    def arm(a, draws):
        rows = [table[i, a] for i in draws]
        avg = {k: st.fmean(row[k] for row in rows) for k in metrics}
        avg["p95"] = max(row["production_seconds"] for row in rows)
        avg["warm"] = st.fmean(row["latencies"][0] for row in rows)
        avg["steady"] = st.fmean(st.fmean(row["latencies"][1:]) for row in rows)
        return avg

    def delta(draws, key):
        def estimate(profile):
            rows = [table[i, profile + "-native"] for i in draws]
            if key == "incremental":
                return st.fmean(
                    table[i, profile + "-native"]["cost"]
                    - table[i, profile + "-direct"]["cost"]
                    for i in draws
                )
            if key == "p95":
                return max(row["production_seconds"] for row in rows)
            return st.fmean(row[key] for row in rows)

        base = estimate("v8")
        return 1 - estimate("v9") / base if base > 0 else None

    failed = [r for r in table.values() if r["state"] != "completed"]
    for i in blocks:
        for a in CELLS:
            r = table[i, a]
            assert r["geometry"] == table[i, "v8-native"]["geometry"]
            assert r["balances"] == table[i, a.split("-")[0] + "-direct"]["balances"]
    report = dict(
        complete_blocks=blocks,
        failed=failed,
        status="feasibility only" if len(blocks) == 3 else "incomplete",
        observed_failed_seconds=sum(r.get("elapsed", 0.0) for r in failed),
        observed_total_cost_lower_bound=sum(
            x.get("cost", x.get("minimum_cost", 0)) for x in table.values()
        ),
        interrupted_unpriced=sum(r["state"] == "started" for r in failed),
    )
    if not blocks:
        return report
    report["arms"] = {a: arm(a, blocks) for a in CELLS}
    for version in ("v8", "v9"):
        a = report["arms"]
        a[version + "-native"]["incremental"] = (
            a[version + "-native"]["cost"] - a[version + "-direct"]["cost"]
        )
    report["contrasts"] = {}
    # All n**n ordered resamples of whole blocks, exact percentile endpoints.
    import itertools

    for metric in ("approval_ms", "p95", "capital_per", "incremental"):
        vals = [
            delta(draw, metric)
            for draw in itertools.product(blocks, repeat=len(blocks))
        ]
        ci = None
        if len(blocks) > 1 and None not in vals:
            vals.sort()
            ci = [vals[math.ceil(len(vals) * p) - 1] for p in (0.025, 0.975)]
        report["contrasts"][metric] = dict(reduction=delta(blocks, metric), interval=ci)
    return report


def main(verify):
    os.umask(0o077)
    if not verify and (R / "checksums.sha256").exists():
        raise RuntimeError("sealed study")
    d = register(verify)
    table = {}
    for i, arms in enumerate(d["blocks"]):
        for a in arms:
            table[i, a] = cell(i, a, verify)
    blocks = [
        i
        for i in range(len(d["blocks"]))
        if all(table[i, a]["state"] == "completed" for a in CELLS)
    ]
    result = stats(table, blocks)
    if verify or SUMMARY.exists():
        assert result == load(SUMMARY)
    else:
        persist(SUMMARY, result)
    print(result["status"], blocks, result.get("contrasts", {}), flush=True)


def preflight(direct):
    """Use separate roots so diagnostic operations can never populate a study cell."""
    import tempfile

    os.umask(0o077)
    if direct:
        assert not any((V / "active").iterdir())
        assert not (R / "checksums.sha256").exists()
    base = Path(tempfile.mkdtemp(prefix="matched-preflight-", dir=V / "private"))
    for name in ("private", "runs", "active"):
        (base / name).mkdir()
    print("Diagnostic directory", base, flush=True)
    check_code = """
import matched as m
import copy,sys,importlib.util
reg=m.register(False)
assert reg==m.register(True)
def goods(name,path):
    spec=importlib.util.spec_from_file_location(name,path/'goods.py')
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
old=goods('matched_goods_v8',m.ADAPTER)
new=goods('matched_goods_v9',m.HERE)
for i,w in enumerate(m.WIDTH):
    x=old.request(i)
    y=[[i,0,w,10,0,26,0]]
    a=old.schedule(x,old.optimize(x,old.layout(x)))
    b=new.plan(y)
    assert old.verify(x,a)['on_time']
    assert new.verify(y,b)['sheets']==1
    assert old.consume(x,a)['waste']==120-w*10
    new.consume(y,b,0)
    assert a['plan']['placements']==[[0,0,0,0,w,10]]
    assert b['placements']==[[i,0,0,0,0,w,10]]
    assert b['remnants']==[[0,w,0,12-w,10]]
    for req,mod,item in ((x,old,a),(y,new,b)):
        altered=copy.deepcopy(item)
        altered.get('plan',altered)['placements'][0][-2]+=1
        try:mod.verify(req,altered)
        except ValueError:pass
        else:raise ValueError("altered dimensions accepted")
print("Matched singleton shapes and negative tests passed",flush=True)
if sys.argv[1]=="signed":
    rows=[]
    for name in ("v8-direct","v9-direct"):
        out=m.cell(0,name,False)
        assert out["state"]=="completed"
        assert m.cell(0,name,True)==out
        rows.append(out)
    assert rows[0]["geometry"]==rows[1]["geometry"]
    assert not any((m.V/"active").iterdir())
    print("Two signed direct trials and independent replay passed",flush=True)
"""
    sp.run(
        [sys.executable, "-B", "-c", check_code, "signed" if direct else "offline"],
        env=dict(os.environ, V=str(base), R=str(base / "runs")),
        cwd=HERE,
        check=True,
    )


if __name__ == "__main__":
    assert len(sys.argv) == 2
    command = sys.argv[1]
    if command in ("preflight", "offline"):
        preflight(command == "preflight")
    elif command in ("run", "verify"):
        main(command == "verify")
    else:
        raise ValueError("expected offline, preflight, run or verify")
