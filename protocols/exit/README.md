# Genesis XXIV · The Right to Leave · The forgotten order

**Private research candidate. Network decision: HOLD.** A customer authorized one order, the reply never came, and the application that sent it is gone. A different implementation, starting from an empty directory, must serve a second need before the first is resolved, then find the first from authenticated records without any identifier, reconcile, and let the customer leave lawfully.

Start with [the packet](SPEC.md), [the native evidence](NATIVE.md) and [the first-contact brief](FIRST-CONTACT.md). The exit charter (`workshop/sources/exit.move`) is the XXII charter plus one rule: one open first cut per delegated worker. The reference XXII charter stays available as a regression control.

## Reproduce locally

From the Core root, use the private macOS laboratory described in [the continuity setup](../continuity/README.md): an isolated Python with cryptography (`ALINK_PY`), Node 22, the pinned blst library in `V`, the three local SDK signers, the four native binaries in `BIN`, loopback policies in `L`, `R` a fresh direct child of `V/runs` per trial. The dispatcher refuses writes to sealed runs and never reads signing homes.

~~~sh
./genesis v240-doctor        # binaries, charter identities, free space
./genesis v240-baseline      # every one of the 2,129 XXIII digests
./genesis v240-build         # compile both clients, both calculators and the exit charter offline
./genesis v240-model         # exhaustive possible-histories model against safe.py
./genesis v240-conformance   # public arithmetic check through both readers
./genesis v240-reserve       # executable reserve proof and audit of every recorded Market
./genesis v240-packet        # source-free implementer kit
~~~

Native runs, each in its own `R`:

- `./genesis v240-forgotten-order <python|node> <held|posted> [index]`: the first trial. `node` names the replacement client; `held` keeps the original instruction unsent until after the lawful revocation, `posted` commits it while the reply is dropped. Then `./genesis v240-audit`.
- `./genesis v240-discover` and `./genesis v240-safe-actions`: run the read-only replacement (`client.py inspect`) against `R/trust.json` in a fresh directory.
- `./genesis v240-exit`: the reachable-limits drive on the unchanged reference deployment (`limits.py`).
- `./genesis v240-succession <failed|nosteward|noheir|split>`: software change, controller loss, no-signer and five-of-seven quorum on the exit charter.
- `./genesis v240-faults`: score the frozen 96-cell fault matrix from recorded runs only.
- `./genesis v240-freeze` then `./genesis v240-endurance`: one hour with two empty-start replacements, a quiet interval, drain and a paged export. `./genesis v240-drain` reads the drain record.
- `./genesis v240-comparison` and `./genesis v240-market`: the economics blocks from recorded books and runs (`economics.py`).
- `./genesis v240-first-contact`: the unchanged XXIII bilateral lab. `./genesis v240-independent` reports the external block (BLOCKED).
- `./genesis v240-export`, `v240-report`, `v240-seal`, `v240-checksums`, `v240-rebuild`: reference kit, viewer, seal and recheck.

## Capability boundaries

| Component | Verified scope |
| --- | --- |
| Python (`safe.py`, `client.py`) and Node (`safe.mjs`, `client.mjs`) | Two independently written calculators and two replacement clients; both decode the authenticated Market on their own and must agree byte for byte before any signature. |
| Rust (`agent-wallet`) | Native proof fetch and verification with the authenticated ledger time; shared by both clients as the primitive proof tool and disclosed as such. |
| Python + blst (`portable.py`) | Second evidence path over successful and aborted receipts. |
| SDK signers (Python, TypeScript, Rust) | Inherited lab signers behind the principal's own signer interface (`authority.py`); no SDK-wide claim. |
| AgentBFT | Seven equal seats, five for finality. |

Aliases: `v240-replace` = `v240-forgotten-order`, `v240-vectors` = `v240-conformance`.
