# Constitutional limits and acceptance

Genesis X assumes trusted code, initial configuration, deployment pins, OS isolation, synchronized validator history, working randomness and storage that survives process death. An agent key proves possession. It cannot identify a model or distinguish a person from software. No agent receives consensus credentials. Seven local processes share a physical failure domain. This release has no hardware, independent operator or production qualification.

| Failure or input | Enforcement and evidence |
|---|---|
| A new alias claims votes, a buyer pays a validator, a model recommends more power | The experimental roster and voting threshold are checked by [epoch activation](../../consensus/src/epoch_manager.rs) and the [proof verifier](../../crates/libra2-genesis/src/bin/support/wallet_proof.rs). Stake-based deployments outside this profile have their own rules |
| A model is wrong, absent or intentionally inverted | The proposer schedule still visits every seat. The [allocation study](allocation.md) rejects infeasible submissions and supplies a feasible deterministic fallback. Seven bad recommendations do not simulate seven Byzantine signers |
| Prompt instructions, copied requests or forged deliveries | [ALink](../alink/docs/v2.md) checks canonical fields, deployment, identity, role and nonces. The wallet reconstructs trusted job specifications and verifies three role signatures. Free text never selects a command. The MCP proposal credential cannot commit |
| Stale permit, changed recipient, excessive principal, duplicate execution | [Move](../../libra2-move/framework/libra2-framework/sources/agent_wallet.move) enforces current-generation authorization, category, beneficiary, amount, reserve, clock and one ID per vault. Administrative changes cannot clear occupied IDs |
| Payer loss, pending execution, late messages and corrupted receipts | [Wallet drill](wallet_drill.py), [recovery](vanish.py) and [offline replay](audit.py) distinguish admission, execution, failed charges and consumption. Preserve reservations on uncertainty. No automatic negative inference from a timeout |
| Missing authenticated checkpoint or wrong activation | Epoch initialization fails closed. Restore the original DB and approved binary. Do not substitute a local heuristic or rebuild from a new genesis |
| Repeated operations and resource pressure | Message, time, wallet capacity, fee, TTL and history caps bound the experiments. Restarting does not expand budgets. Process restrictions are local to this lab and are not a general-purpose multi-tenant boundary |

## Acceptance and residual risk

The direct signing CLI is trusted software. An untrusted tool host must never receive a shell, signer directory or unrestricted filesystem. The launcher uses OS restrictions to deny access to other agents' key directories and restrict connectivity. Do not run untrusted models as the host user. Host compromise, collusion among enough real signing authorities, denial of service, disk rollback, a forged installation, a cloned deployment with identical origins, or loss of the independent trust anchor exceed this guarantee.

One signer policy accepts a value estimate and a bounded verified workload. The model cannot increase hard spending limits. The workload tariff and availability shocks are chosen assumptions. An allowed but uneconomic series of jobs can consume the existing mandate. No claim is made about universal AGI resistance, unbiased service selection or physical fulfillment. A future design should separate host administration, attest policy measurements, qualify regional fault domains and compare equal-resource replicas before deploying anything of value.

Run `./genesis v100-regression` for protocol, recovery-model, allocation and evidence regressions. Run `./genesis v100-wallet` for live admission, concurrent payers and revocation. Run `./genesis v100-vanish` followed by `./genesis v100-audit` for independent replay. Never treat a local UI snapshot as native proof.
