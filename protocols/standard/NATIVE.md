# Private chain-4 evidence companion

This is a description of the native bridge used in the laboratory. The chain-4 workshop remains the XXII immutable package. Its native signature domain covers the deployment pin and entry arguments. The ALink preview commitment is a local consistency check and is not an additional on-chain authorization. Require the approved waypoint, deployment pin, publisher and exact package digest independently. Do not assume an unsigned service directory is trustworthy.

For the supported reservation the transaction is an Ed25519 chain-4 entry function with a 32-byte sender, little-endian u64 sequence, payload variant 2, 32-byte publisher, module lot, method backed, zero type arguments, eight argument byte vectors, maximum 10000 gas units, 100 test octas per unit, u64 ledger expiry, and chain byte 4. Use canonical BCS lengths. The arguments in order are pin, job, seller, price, A, B, preferred keeper, 6 × call ceiling + lot. Arguments 1, 2, 3 and 7 are 32-byte vectors with inner length byte 32. Other arguments are little-endian u64. Job is the lowercase SHA-256 of ASCII industry/v1 then pin, worker, 32 zero bytes, seller and eight little-endian lot bytes. The native lot is in 0 through 5. This restriction belongs only to this settlement profile.

A charge of P plus call ceiling C locks P+C, consumes that lifetime gross even on refund and bonds floor(P/8) from the office reserve. The worker may use only its own live grant for that supplier and generation. Keep root gross at most 1,000,000 and total gross at most 3,000,000, at most two active purchases per root and three per supplier. Reserve must remain at least 3,200,000 with 240,000 protected. No duplicate first cut for a spent owner and lot. No new authority arises from the preview.

The provider may deliver through ledger second booking+40 inclusive. A valid first cut gives A+2 and B+4. Self-close pays P−40000, 30000 and 10000 to supplier, registrar and steward respectively. An eligible resolver may earn C for an objective claim after delivery+18, or on an undelivered refund strictly after expiry. The preferred bidder has twelve seconds of reward priority. Unused coverage returns to the principal. Damage can refund cash without restoring stock. The original sender also risks up to 1,000,000 test octas of native gas, accounted separately.

Recover from the approved trust record and a portable pre-submit intent with the expected hash. Obtain a native inclusion proof using an independently allowed endpoint. Match waypoint, pin, publisher, sender, sequence, signed bytes, version, gas, outcome, resulting Market resource and the job and coverage rows together. A verified resource lists the principal's obligations at that certified version only. Earlier evidence cannot clear later liabilities. Unknown effects prohibit another reservation. A proven included abort consumes sequence and gas. A later certified append-only jobs table carrying an independent booking time past the old transaction's expiry can rule out its successful reservation if the exact job is absent. This still leaves gas reconciliation separate.

The two laboratory effect readers use a common decoded Market. Native proof verification uses Rust and a second Python verifier with blst for successful workshop entries. A complete independent chain bootstrap, native proof grammar for every outcome, live admission and cross-session completeness are outside the bilateral profile. Treat unsupported operations and unproven state as unavailable.

### Market byte layout

All fields are positional. An address occupies 32 bytes. A word is byte 0x20 and a 32-byte value. A flag is exactly 0 or 1. All unmarked fields are little-endian u64. Each bounded vector has a one-byte element count. Reject nonminimal sizes, non-unique identifiers within an indexed vector, count disagreements and trailing bytes. Convert no integer through a floating-point approximation. The reference Node reader refuses values above its exact integer range.

1. Read pin word, registrar address, steward address.
2. Up to 12 people, each with id, controller and successor addresses, approved, joined, recovering and retired flags, generation, credit, gross, open, role, ask, assembly, expiry and confirmed flag.
3. Up to 72 grants with agent, root and supplier addresses, generation, limit, used, until, revoked and accepted flags.
4. Up to 96 jobs with id word, root, worker and supplier addresses, generation, price, a, b, expires, review, result, state, parent word, stage, lot, owner address and right.
5. Vault, reserve, bonds, protected, escrow and fees.
6. Up to eight bids with keeper address, price, until, earned and drawn.
7. One cover for every job in matching order, with preferred address, ceiling, winner address and closed. End with contingent.

Job states 1 through 5 are ordered, delivered, held, paid and refunded. Inspect the whole jobs vector when checking an obligation within the certified boundary. The resource bytes alone have no authority without a validated proof.
