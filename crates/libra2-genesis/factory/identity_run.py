from lab import *
from verify import reconcile


def run():
    a = Lab("identity")
    try:
        a.setup("identity.py")
        for name, i in [("issuer", 3), ("child", 4)]:
            d = a.d / name
            if i == 4:
                d.mkdir()
                sp.run(sandbox(L / "offline.sb", EXE, "keys", d), check=True)
                for f in ["pin.json", "deployment.json"]:
                    shutil.copyfile(a.d / f, d / f)
            put(d / "role.json", dict(id=i))
            a.roles.append(d)
            a.role(i, "identity.py")
        a.until(lambda: all((d / "ready").exists() for d in a.roles))
        (a.mail / "run").touch()
        end = time.monotonic() + 260
        while not (a.mail / "confirmed-20").exists():
            assert time.monotonic() < end and not a.active.with_suffix(".stop").exists()
            for n, p in list(a.children.items()):
                if p.poll() == None:
                    continue
                if n == "agent1" and p.returncode == 71:
                    a.kill(n)
                    a.role(1, "identity.py")
                    (a.mail / "restart-ok").touch()
                    a.log("rotated signer restart", revision=5)
                    continue
                raise RuntimeError(n + " " + (a.d / (n + ".log")).read_text()[-800:])
            time.sleep(0.15)
        proof = a.finish()
        b = proof["terminal"]
        assert (
            b["preference"] == 1
            and b["delegates"] == [0, 3, 2]
            and b["cash"] == [276, 10, 2, 12]
        )
        assert [m["status"] for m in b["members"]] == [
            "active",
            "retired",
            "active",
            "revoked",
        ]
        print(reconcile(a.out, False))
    finally:
        a.close()


if __name__ == "__main__":
    run()
