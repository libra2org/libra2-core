"""Four isolated enrollment processes. Only public identities enter genesis."""

import hashlib, json, os, subprocess as sp, sys, secrets, shutil
from pathlib import Path
from nacl.signing import SigningKey, VerifyKey

GROUPS = ((5, 6), (0, 1), (2, 3), (4,))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def wire(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":")).encode()


def check(value):
    if not value:
        raise ValueError("operator agreement")


def operator(mode, group, cli):
    home = Path.cwd()
    seats = GROUPS[group]
    if mode == "init":
        key = SigningKey.generate()
        with Path("enrollment").open("xb") as f:
            f.write(bytes(key))
        for n in seats:
            folder = home / str(n)
            folder.mkdir()
            sp.run(
                [cli, "genesis", "generate-keys", "--output-dir", folder, "--assume-no"],
                check=True,
                stdout=sp.DEVNULL,
                timeout=25,
            )
        data = {
            "id": bytes(key.verify_key).hex(),
            "nonce": secrets.token_hex(32),
            "keys": {str(n): sha(home / str(n) / "public-keys.yaml") for n in seats},
        }
    else:
        key = SigningKey(Path("enrollment").read_bytes())
        data = json.load(sys.stdin)
        check(data["seats"] == [list(g) for g in GROUPS] and data["threshold"] == 5)
        for n in seats:
            path = home / str(n)
            node = home.parent / "nodes" / str(n)
            check(
                sha(path / "public-keys.yaml")
                == data["keys"][str(n)]
                == sha(node / "public-identity.yaml")
            )
            check(
                sha(node / "genesis.blob") == data["genesis"]
                and sha(node / "node.yaml") == data["configs"][str(n)]
            )
            for source, target in [
                ("validator-identity.yaml", "validator-identity.yaml"),
                ("validator-full-node-identity.yaml", "vfn-identity.yaml"),
            ]:
                with (node / target).open("xb") as f:
                    f.write((path / source).read_bytes())
    print(json.dumps([data, key.sign(wire(data)).signature.hex()]))


def request(lab, group, mode, data=None):
    from native import sandbox, L, BIN

    path = lab.d / f"operator-{group}"
    if mode == "init":
        path.mkdir()
        allow = [path] + [lab.d / "nodes" / str(n) for n in GROUPS[group]]
        rule = (
            L / "offline.sb"
        ).read_text() + f'\n(deny file-read-data file-write* (subpath "{lab.d}"))\n'
        for p in allow:
            rule += f'(allow file-read-data file-write* (subpath "{p}"))\n'
        (path / "policy.sb").write_text(rule)
    r = sp.check_output(
        sandbox(
            path / "policy.sb",
            sys.executable,
            "-B",
            Path(__file__).resolve(),
            mode,
            str(group),
            BIN / "libra2",
        ),
        input=wire(data),
        cwd=path,
        timeout=90,
        env={"PATH": "/usr/bin:/bin", "HOME": str(path)},
    )
    return json.loads(r)


def prepare(lab):
    nodes = lab.d / "nodes"
    nodes.mkdir()
    lab.enrolled = []
    for group, seats in enumerate(GROUPS):
        record, sig = request(lab, group, "init")
        VerifyKey(bytes.fromhex(record["id"])).verify(wire(record), bytes.fromhex(sig))
        lab.enrolled.append((record, sig))
        for n in seats:
            path = lab.d / f"operator-{group}" / str(n) / "public-keys.yaml"
            check(sha(path) == record["keys"][str(n)])
            (nodes / str(n)).mkdir()
            shutil.copyfile(path, nodes / str(n) / "public-identity.yaml")


def bind(lab):
    from native import put

    nodes = lab.d / "nodes"
    keys = {k: v for row, _ in lab.enrolled for k, v in row["keys"].items()}
    check(len(set(keys.values())) == 7 and len({r["id"] for r, _ in lab.enrolled}) == 4)
    packet = dict(
        seats=GROUPS,
        keys=keys,
        threshold=5,
        genesis=sha(nodes / "0/genesis.blob"),
        waypoint=lab.waypoint,
        configs={str(n): sha(nodes / str(n) / "node.yaml") for n in range(7)},
    )
    signatures = {}
    for group, (record, _) in enumerate(lab.enrolled):
        data, sig = request(lab, group, "install", packet)
        check(wire(data) == wire(packet))
        VerifyKey(bytes.fromhex(record["id"])).verify(wire(packet), bytes.fromhex(sig))
        signatures[record["id"]] = sig
    put(
        lab.out / "operators.json",
        dict(
            packet=packet,
            enrollments=lab.enrolled,
            signatures=signatures,
            physical=False,
            administrators=1,
        ),
    )


if __name__ == "__main__":
    os.umask(0o077)
    operator(sys.argv[1], int(sys.argv[2]), sys.argv[3])
