"""Reserve distinct loopback service ports below the Darwin ephemeral range.
Do not change any validator addresses, identities, genesis bytes or pin.
"""

import re, socket, contextlib, secrets, json


def assign(root):
    cfg = json.loads((root / "deployment.json").read_text())
    addresses = []
    with contextlib.ExitStack() as stack:

        def free():
            for _ in range(64):
                s = stack.enter_context(socket.socket())
                try:
                    s.bind(("127.0.0.1", 16000 + secrets.randbelow(22000)))
                except OSError:
                    continue
                return s.getsockname()[1]
            raise RuntimeError("No available loopback port")

        for i in range(7):
            api = f"127.0.0.1:{free()}"
            backup = f"127.0.0.1:{free()}"
            f = root / "nodes" / str(i) / "node.yaml"
            text = f.read_text()
            for prefix, value in [
                ("api:\n  address: ", api),
                ("backup_service_address: ", backup),
            ]:
                text, n = re.subn(
                    re.escape(prefix) + r'"127\.0\.0\.1:[0-9]+"',
                    prefix + '"' + value + '"',
                    text,
                )
                assert n == 1
            text, n = re.subn(
                r"(inspection_service:\n  address: 127\.0\.0\.1\n  port: )[0-9]+",
                lambda m: m[1] + str(free()),
                text,
            )
            assert n == 1
            f.write_text(text)
            if i == 0:
                cfg.update(api=api, backup=backup)
            addresses.append(api)
        (root / "api.json").write_text(json.dumps(addresses))
        (root / "deployment.json").write_text(json.dumps(cfg))
