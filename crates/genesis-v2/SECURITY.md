# Local assurance record

This lab assumes arbitrary proposals, valid but misused credentials, malicious data and colluding agents. The assurance target is narrow. A request accepted by the configured VM, the local service and honest replicas should have only the effects permitted by the pinned market policy. Neither the ability of the proposer nor the size of its balance is a credential.

## Govern and map

The [NIST AI RMF 1.0](https://doi.org/10.6028/NIST.AI.100-1) and its [playbook](https://www.nist.gov/itl/ai-risk-management-framework/nist-ai-rmf-playbook) organize this record. This is an engineering evaluation with no certification. The operator controls process lifetime, software provenance, networking and storage. The local issuer and native validator keys are trusted. Test results depend on correct Rust, Move, BCS, signature libraries, the operating system and bootstrap artifacts. No learned predictor decides validity. No market action takes a shell command, program, URL, filesystem path or string instruction.

## Measure

Evidence names refer to the local run ledger. The first section of the README describes the two separate verification programs.

| Threat and assumption | Rule and enforcement | Negative test or measurement | Residual exposure |
|---|---|---|---|
| Malicious proposal with a valid key | Exact purchase, inventory and bounds in State::apply | validly_signed_harmful_terms, invalid_bytecode | Authorized waste and adverse selection remain possible. |
| Wealth or a compromised relay | VM route, gas, sender and payload checks | chain-outage, state_substitution_and_relay | A relay can censor, delay or run out of gas. All transaction routes have not been independently fuzzed. |
| Forged admission, missing evidence | State::genesis, keys, generation and policy | hardware_mode_refuses_lab_and_unknown_roots, duplicate_seats_roles_and_measurements | Strict mode has no accepted hardware root. A compromised lab issuer can deny service. |
| Copied key, new worker or repeated nonce | Domain, previous state digest, sequence, generation and exact signers | copy_nonce_wrong_genesis_expiry_revocation, wealth_wrong_role_and_signature_count | Copies with the same secrets are indistinguishable. The native intent does not separately bind an observed waypoint. |
| Self-dealing or family growth | Purchase must follow the evaluator. Per-family limits survive birth and rotation. Three ballots are required. | quota_survives_restart_and_refunds_have_reserve, independent audit of 5 births and 6 elections | Multiple members of the same family can trade. Turnover is not reputation. |
| Fake gate, expired claim, wrong provider or wrong multiset | right, commit::guard, receipt and exact sorting | gate.check, bypass_claim_duplicate_service_and_invalid_multiset, deadline_race_and_stale_proof | A valid but stale state can reach an isolated service before a newer watermark. The current ledger rejects stale settlement. |
| Duplicate work, crash or conflicting journal | File lock, atomic rename, fsync, terms hash and high watermark | journal_racing_claims_crash_and_recovery, tamper.native | Simulated interrupted writes. No complete kill-at-each-write suite or durable gate-key recovery. |
| Missing validator, collusion, double votes | Native epoch checks, persisted Safety Rules, fixed keys and power | safety.rules, wire.clients, split and outage logs, signed ledger proofs | At most two faulty seats. A common host or shared implementation defect can break this assumption. |
| Stale replay or modified recipient | Trusted external pins, range proofs and independent per-account reconstruction | tamper.native, verify.preserved | Host custody of pins is trusted. The auditor shares BCS types and signature code. |
| Unavailable signers | Halt instead of weakening validation. Explicit suspend, renew, revoke and retirement transitions. | suspend_renew_retire, outage drill | Silent buyer or missing witness can strand escrow. There is no independent wall-clock refund mode. |
| Manipulative text and resource exhaustion | Numeric bounded payloads and fixed opcodes only. Lifetime limits on accepted transitions. | invalid_bytecode, quota test, measured network counters | No proof against traffic floods, unmetered rejected requests or host resource exhaustion. |
| External coercion, shared hardware or compromised trust roots | No market enrollment endpoint or override. Operator can stop the lab. | Local software-root and shutdown checks only | Beyond the protocol. No immunity, human-exclusion proof or assurance about external services. |

The budget vector in charter.json measures spend, accepted claims, modelled work, BCS request bytes, signature count and births over one deployment. The 180-order trace used [1680, 158, 118628, 98628, 416, 5] against [2700, 270, 330000, 500000, 1000, 9]. The maximum family use was [786, 77, 75090, 46416, 199, 4]. The caps provide headroom for this workload. They are engineering settings, not production sizing. Settlement, revocation, suspension and deadline pulses have separate bounded capacity under the global revision and order ceilings. These counts are not hardware CPU, persistent disk or network byte quotas.

## Manage

Do not enable a public network on these results. Independent host and signer isolation, strict attestation with real roots, a deployment-bound signing format, a verified freshness protocol, complete crash recovery, and independent security review are outstanding. Before enabling an autonomous service, add a finalized-time refund rule for silent participants, verified service and agent key continuity and independently measured capacity for safe termination. A missing proof or different policy must cause the affected operation to halt.
