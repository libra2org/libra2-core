"""The outside provider: two fresh processes, signed messages, payment on acceptance, no fee.

Same wire path and verifier as standard/interop.py. Two differences: the seller's cost is an
input, and a seller can take the order and never deliver, in which case the buyer pays nothing.
"""
import json, secrets, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "standard"))
from interop import peer, send, read, downstream
from profile import BIND, TAG, consume, digest, journal, parse, require, verify


def exchange(d, spec, cost, fail=False, reverse=False, service="schedule/1"):
    d.mkdir(parents=True); langs = ["node", "python"] if reverse else ["python", "node"]; peers = []; price = cost + (cost + 9) // 10
    try:
        for n, language in enumerate(langs): peers.append(peer(d / str(n), language))
        ids = [read(p[2]) for p in peers]; now = int(time.time())
        base = [TAG, BIND, secrets.token_hex(32), *ids, secrets.token_hex(32), service, spec, str(now + 60)]
        c = dict(base=base, now=now, until=now + 90, limit=1000000)
        for i, extra in enumerate((dict(role="buyer", outside=price), dict(role="seller", cost=cost))): send(peers[i][1], json.dumps(dict(c, **extra)))
        lines = []
        for i in range(5):
            if fail and i == 3:
                # The seller accepted the order and disappears before delivering.
                peers[1][0].kill(); peers[1][0].wait(5); peers[0][1].shutdown(1)
                require(peers[0][0].wait(25) == 3, "buyer must close without paying")
                out = dict(outcome="undelivered", price=price, debit=0, roles=langs, messages=len((d / "0/journal").read_text().splitlines())); break
            line = read(peers[i % 2][2]); verify(line, c, i, lines[-1] if i else ""); lines.append(line); send(peers[1 - i % 2][1], line)
        else:
            require(all(p[0].wait(25) == 0 for p in peers))
            for i in range(2):
                seen = (d / str(i) / "journal").read_text().splitlines(); require(journal(seen, c) == 5 and seen == lines, "journal divergence")
            artifact = parse(lines[3])[12]; result = downstream(base, artifact, digest(lines[0])); require(result["value"] == consume(service, spec, artifact))
            out = dict(outcome="accepted", price=int(parse(lines[1])[10]), debit=price, roles=langs, commitment=digest(lines[-1]), value=result["value"]); require(out["price"] == price)
        (d / "verified.json").write_text(json.dumps(out)); return out
    finally:
        for p, s, f in peers:
            f.close(); s.close()
            if p.poll() is None: p.kill()
            p.wait(5)


def spec(n):
    """A five-task schedule whose input varies with the opportunity."""
    return f"7.9.1.0-1.1.{30 + n % 40}.0-2.4.5.2-1.4.8.2-3.8.9.3"
