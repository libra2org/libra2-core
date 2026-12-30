# RC.2 state transitions and refusals

## Private bootstrap

Use a fresh disposable chain with chain ID 4. All commitments also carry the independently provisioned deployment pin. Every invitation is 32 random bytes. The registrar holds its SHA256 digest and one authorized commercial role. The bearer proves possession of both keys. A roster has at most twelve active or pending entries and twenty lifetime entries. A single members response fits the protocol frame. Never silently fall back to a prior profile.

Require an authenticated introduction. A discovery reply can supply a publisher and two API locations. Check the module against independent evidence before relying on its code. A client with only the issuer as its publisher authority must disclose that trust. Do not equate an API hint with a checkpoint.

An order snapshots both generations and binds one buyer, one provider, one quote hash and one service. At most 64 orders per deployment, three concurrent per provider. No arbitrary data or executable service code. Native time means ledger seconds. The TLS pin is a SHA256 digest of the DER leaf. Use a new introduction after trust expiry. Reject a changed pin or stale channel key. The reference directory has no automatic recovery after rotation.

## Authority and compensation

Every row also requires a valid native account signature, current sequence, fee cap, chain and deployment. Require certified success before accounting for a state change. A committed abort consumes gas and sequence only. Uncertain submission must be reconciled against the hash before any new action.

| Operation | Signer and condition | Effect |
| --- | --- | --- |
| form | Publisher once, distinct offices | Empty roster. Ring-fence 4,000,000 for reserves and 240,000 for the protected claim. |
| permit | Registrar, unused native account and unique current channel, 1–3600 seconds | Insert pending record, fund gas according to the deployment revision. |
| join | Pending account, matching key before expiry | Activate. Zero commercial credit. |
| grant | Steward, active role 1 without prior allocation | Pay up to 12,000,000 from the steward into the vault, total at most 36,000,000. |
| rotate | Active account and matching generation | Replace channel key, increase generation. No change of account, accrued debt or rights. |
| suspend | Steward | Disable admission or new work. Increment generation. No liquidation. |
| leave | Member | Same commercial restriction. Existing parties retain settlement duties. |
| withdraw | Member with available credit | Return this member's credit to the same native address. |
| order | Buyer 1 or 3 with credit and active unrelated counterparty 2 or 3 | Both memberships must outlive the deadline. Lock price and reserve floor(price/8). Preserve 3,200,000 free capital. |
| deliver | Named supplier, funded order and matching terms before expiry | Store validated result. No proceeds yet. |
| hold | Named payer, delivered | Suspend consumption. Keep escrow and bond. |
| resolve | Steward, held | Restore delivered state after review. Never redirect funds. |
| refund | Any sender, undelivered and past deadline | Restore credit and release the bond. |
| consume | Named payer, delivered and result matches | Release the bond. Credit supplier with price minus 10,000. Pay 5,000 each to registrar and steward. No second payout. |

No forced settlement exists for a disappeared payer after delivery. Keep that claim open. A role assignment is not a validator seat. The production charter, cross-account succession, renewable credentials and recovery of lost native credentials are outside this revision.

## Disposition

* AUTH or DENIED means refuse and inspect authorization. DATA and UNSUPPORTED require a new compatible request. CONFLICT means freeze the conflicting action and recover the original signed intent.
* STATE means retrieve certified state and reconcile. FUNDS and LIMIT require a new budget or a legitimate release of capacity. TIME and STALE require a new observation and expiry check. BUSY permits a bounded retry within the same request lifetime.
* A transport timeout, malformed reply, stale proof or pin mismatch cannot release a payment. Persist the signed envelope. Read the transaction by hash, sequence and state from independent endpoints. Never manufacture an empty response or replace an uncertain order.

For a quote of 220,000 the supplier receives 210,000 after consumption. A 27,500 bond is released, never paid as proceeds. Charge the actual net gas from each fee event separately, even when operations fail.
