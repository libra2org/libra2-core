# Genesis X · the payment nobody saw

A disposable buyer commissions a cutting plan. Its wallet loses the submission acknowledgement. The planner, wallet service and marketplace disappear. Four validators cannot extend the committed ledger alone. When five can communicate, another agent reconstructs the approved purchase, independently verifies its native payment and uses the cut list once.

This is an experimental macOS lab. All private records, key material and validator databases must stay outside the checkout. It uses real native execution on a disposable chain with valueless test balances. It never needs a production address, access token, external model, seed phrase or a public endpoint.

## Start from a core checkout

Use an Apple silicon Mac with a local Rust toolchain matching [rust-toolchain.toml](../../rust-toolchain.toml), the standard native Libra2 build dependencies (CMake, Clang, OpenSSL, Protobuf and PostgreSQL headers), Python 3.11 or newer, Node 22.6+ and the macOS process sandbox. Place the virtual environment outside the checkout and outside the run directory. If Python lives in a protected home path, use a system or Homebrew interpreter accessible to restricted workers.

```sh
export LIBRA2_STUDY_DIR="$(mktemp -d "$HOME/libra2-study.XXXXXXXX")"
python3 -m venv "$HOME/.venvs/libra2-x"
. "$HOME/.venvs/libra2-x/bin/activate"
python -m pip install -r protocols/sovereign/requirements.txt
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_TEST_DEBUG=0
./genesis v100-doctor
./genesis v100-build
./genesis v100-alink
./genesis v100-vanish
./genesis v100-audit
./genesis v100-observatory
```

Open the printed HTML file. For a temporary read-only live preview, run `./genesis v100-observatory --serve --duration 300` before the experiment in another terminal using the same study directory. Only a private loopback URL is printed. Use the Python, [TypeScript](../alink/examples/agent-v2.mts), [Rust](../alink/examples/rust/src/main.rs) and [MCP](../alink/mcp_v2.py) clients without validators through [ALink conformance](../alink/README.md). Those client exercises use synthetic LAB receipts. The native walkthrough uses the [signed HTTP agents](operator_x.py) and the [Rust wallet service](wallet.md). Each command accesses the same local experimental directory. Pin it independently when checking another operator's evidence.

## What to inspect

| Command suffix after v100- | Experiment and files under runs/main |
|---|---|
| abft | Seven validators, a closed epoch and restart. Inspect consensus.json in the new run. An optional argument selects native, reputation, rotation, fixed, adaptive, explore or inverted |
| wallet | Provider-sponsored gas, independent sequences, rotation, revocation, retirement, replay and exact balance checks. See wallet-checks.json and wallet-audit.json |
| market, vanish, smoke, partition, asset or recovery | One full [failure drill](vanish.py) per invocation. The original processes die. The original databases persist. Inspect events.json, orders.json, receipts.json, wallet.json and audit.json |
| intent | Reconstruct signed terms, submission, block, fee, outstanding state and application for all purchases or a specified ID |
| audit | Recheck the latest completed drill, or pass its directory name. Read-only replay requires both the report and private database directories. No node or gateway is started |
| coordination, seven-minds or wrong | Run the [three-round allocation](allocation.md), including deliberately invalid unanimous advice and loss of search workers |
| benchmark | Run the [paired simulation](RESEARCH.md) and equal-retry sensitivity. Inspect [findings](FINDINGS.md) |
| performance | Run the seven-policy native pilot. Sequential by default, optionally set STUDY_SLOTS=2 on a suitably sized machine. See [preregistration](registry.md) |
| paired | Run the longer [twenty-pair follow-up](FOLLOWUP.md). Use --report to summarize existing cells. Keep interruptions and run fresh campaigns under distinct study roots |
| regression | Configuration, election, wallet, workload, allocation, UI, protocol and earlier Genesis checks |
| seal, checksums | Seal a stopped study and verify the file manifest. Preserve its digest separately. A local hash alone cannot authenticate the author |
| cleanup | Signal owned native runs to stop at a checkpoint. Completed runs normally stop themselves. No DBs, keys or evidence are deleted |

After sealing, use a new study directory for new experiments. The wrapper routes most repeated experiments to runs/repeat. The main audit continues to inspect the sealed evidence. For a fresh copy of a completed study, keep keys and databases private and preserve original directory names. Check the deployment pin and waypoint through an independent channel before trusting evidence.

## Operational boundaries

A lab process cannot confer authority by describing itself as a verifier, successor or model. Software credentials prove possession. This demonstration assumes a trusted OS, supervisor, executable set and initial enrollment. Roles are separate processes on one host. Trusted software bridges are privileged. A privileged local administrator could replace binaries or roll back local state. An unattended cold restart without database access, genuinely remote operators, hardware custody and attested AI identity require separate qualification. Setting LIBRA2_STRICT_ATTESTATION=1 refuses native launch.

Read the [architecture](architecture.md), [ABFT specification](abft.md), [mandate](wallet.md), [ALink 0.2.0 protocol](../alink/docs/v2.md), [security limits](security.md) and [observatory guide](OBSERVATORY.md) before extending the lab.
