# Libra2 Consensus Intelligence Observatory

The [renderer](observatory.py) turns selected local Genesis X reports into a portable read-only investigation. It uses Python 3.10 or later and a modern browser. Run from the core checkout with $R set to the report directory. Keep reports in a private directory outside the source tree.

```sh
python3 -B protocols/sovereign/test_observatory.py
python3 -B protocols/sovereign/observatory.py "$R"
python3 -B protocols/sovereign/observatory.py "$R" --serve --duration 300
```

Open $R/observatory.html offline or use the temporary loopback URL printed by the final command. The second mode rereads selected JSON reports every four seconds. It binds only to 127.0.0.1 on an ephemeral port. Keep the URL private. Use Ctrl-C to stop early. The preview expires after the specified number of seconds. A stale badge means that the last refresh failed. It says nothing about chain availability. The static HTML does not require a server or network access.

## Investigating a lost acknowledgement

1. Replay opens on the first stable 4/3 boundary of the latest audited recovery run, when one exists. Select the original planner’s disappearance, then advance past the halt to the 5/2 restoration. Inspect each process’s last observed ledger version. The edges model allowed connectivity. A reporting process is not a vote.
2. Open AgentWallet and select a payment. Follow its permit digest, principal split, native gas charge, economic write and ledger root. The balance is the exported snapshot. The timeline does not reconstruct past wallet balances. The native audit may include charges for rejected attempts absent from successful receipts.
3. In Proposers, step through independent round observations. A V-number identifies the process that logged an expected proposer. Rank refers to the on-chain seat ordering. Do not assume these orderings match. Raw votes and packet counts are unavailable.
4. Benchmarks separates native attempts and simulated histories. Where present, the post hoc retry sensitivity compares the first-response controls with a three-attempt model. Trials in the selector include interrupted and exploratory runs. Use the [research results](FINDINGS.md) for cohort decisions.
5. Constitution shows the selected run’s observed checks. A separate [coordination experiment](allocation.md) compares feasible proposals and the rejection of signed but invalid assignments. Its source deployment is identified separately.

## Evidence boundaries

Only use trusted report directories. The renderer projects fields from z-x-*/ reports, benchmark.json and benchmark.sensitivity.json. It excludes credentials, unfiltered node logs, raw wallet stores, HTTP addresses and arbitrary gateway messages. The local HTML still contains public transaction identifiers, deployment timing and experimental economic summaries. Treat it as a private lab artifact. No raw directory or transaction endpoint is served.

The observatory displays verifier outputs. It cannot authenticate a copied report or prove a service was delivered. Use [the independent recovery audit](audit.py) against trusted deployment material and the native verifier before relying on a receipt. A missing value is shown as a dash or unavailable. Distinguish absence of observations from observed zero.
