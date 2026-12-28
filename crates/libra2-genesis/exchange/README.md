# Genesis VII · self-reconfiguring production

A closed local laboratory for a synthetic 300-unit supply. Keep the fixed allocation policy as the default. Prefer a direct contract when the participants accept a single operator. The simulated plant cannot attest to a physical effect.

## Reproduce on macOS

Use the repository Rust toolchain, the locked Cargo graph already populated for the target, the native dependencies required for a local seven-node Libra2 network, macOS sandbox-exec and a Python 3.12 virtual environment with PyNaCl. Keep the run directory outside the repository. Use a fresh directory for a new measurement. The root workspace wrapper maps `./genesis v70-<name>` to this launcher.

```sh
export LIBRA2_STUDY_DIR="$(mktemp -d)"
export LIBRA2_PYTHON="$(command -v python3)"
run=crates/libra2-genesis/exchange/launch
bash "$run" build
bash "$run" regression
bash "$run" smoke
bash "$run" exchange
bash "$run" vanish
bash "$run" async
bash "$run" recovery
bash "$run" security
bash "$run" hosts
bash "$run" market
bash "$run" performance
bash "$run" audit
bash "$run" observatory
bash "$run" stop
bash "$run" seal
bash "$run" checksums
```

The first market or performance call registers both studies before scoring. Run market before performance for a complete joint report. A repeat of an existing scenario verifies its proof. The demo command is the vanish replay. Stop requests cooperative shutdown at the next worker boundary. Never copy the private directory, run archives, deployment configurations or logs into source control. Strict admission rejects this lab because no independent runtime identity root was provisioned.

## Contract

The opt-in profile is identified by its own prefix, digest of the Rust transition source and charter nonce. The VM computes the entire next book before invoking the existing Move `genesis_v2::step` boundary. Move enforces sender membership, revision, size, enrollment and closed supply. Old evidence and operator profiles retain their own dispatch and hashes.

Each command binds the deployment digest including genesis and waypoint, credential generations, tick, expiry, revision, sorted terms and exact operation payload. A transaction has one external gas payer. The payer cannot change the internal participant approvals. The epoch verifier checks the waypoint, transaction inclusion, state write and a monotonically advancing checkpoint. A separate offline reader walks the seven ledger histories. The Python reconstruction rechecks intent signatures, resource windows, reservations, receipts, queue histories, cash, escrow, payouts and applications.

Terms contain order, beneficiary, stock, stock generation, lane flags, start tick, primary fee, bond, premium and initial exercise fee. The low four lane bits select a unit of primary capacity. Bits 4 and 5 select C, D or E. Bit 6 permits one narrowly defined release from C to D with E after two matching primary fences. Transfer retires that concession. A replacement pays at most nine units and never more than the primary fee. A paid premium stays with the original supplier. The fee and B's bond remain in escrow across a swap.

An offer becomes executable when the exact command has all its time-limited approvals. Advertisements, refusals, counteroffers and model scores carry no such right. Swap rows name old revision, seller, incoming supplier and strike. Every beneficiary, outgoing owner and incoming owner signs the full basket. Individual obligations remain indivisible. A basket can be split into subsets or consolidated by committing multiple rows. Only the final calendar is validated, allowing an exchange between two full calendars. Capacity is two contemporaneous rights per supplier. Commission takes the union of reserve and cut approvals. Only finalized permits may enter the queue. Consumer application remains a distinct durable stage.

## Experiments

- [Execution and failure bounds](EXECUTION.md) documents how to replay the two custody journals.
- [Policy study](SCIENCE.md) describes the offline oracle, uncertainty and coverage restrictions.
- [Measured results](RESULTS.md) distinguishes the independent simulations and enforced trials.
- [Trust boundaries](SECURITY.md) records the assumptions for this opt-in experiment.

The model challenger is optional. When the launcher environment is loaded, pass a local isolated copy of the Ollama model directory and the installed ollama executable to `model.py`. It verifies cached layers for qwen3:0.6b, serves only on loopback in the lab sandbox, records bounded responses and terminates its own server. Invoking it again consumes the saved decisions.
