# ALink/23-candidate · private interoperability trial

This is an experimental exchange between admitted principals. Only the bilateral profile below is intended for implementation from this packet alone. A native reservation is a separate, narrower laboratory binding. Neither is compatible with RC.2 or ALink/22 signatures. No stable endpoints or production assets exist.

## Trust and introduction

Both peers independently generate Ed25519 signing keys. The trusted lab harness opens a private duplex byte stream to each role, provisions a single opportunity and pins the two public keys to a preauthorized identity and a single role. An initial public key line contains 64 lowercase hex digits. This line alone establishes no identity. An approved role receives a private JSON configuration line with the shared base array, role, ledger seconds now and until, an integer limit and either outside (buyer) or cost (seller). Keep all configuration integers between zero and 1,000,000 except times which are bounded to 2^53 minus one. No secrets travel on the stream. The harness is trusted for admission, initial time and routing. The message signatures authenticate subsequent traffic. The local stream provides no confidentiality against its administrator.

The introduction is single-use. A new key or role needs a new authorization. An application must durably bind the deployment and nonce before making a purchase. The trial models one negotiation per mandate. Multiple sessions require an external atomic household limit and a common anti-replay store. The profile supplies neither and cannot independently enforce aggregate spending across sessions. Each trial uses disposable test claims.

## Canonical frames

The five frames have the same fourteen fields in this order.

~~~text
[tag, profile, deployment, buyer, seller, nonce, service, input, expiry, operation, price, predecessor, output, signature]
~~~

The base is the first nine strings. Each line MUST be a compact ASCII JSON array followed by LF. No escapes, whitespace, BOM, embedded newlines or extra fields. Maximum 4096 bytes excluding LF. All strings contain only ASCII alphanumerics, slash, hyphen or period, at most 512 bytes per string. The first thirteen strings, serialized as a complete array without LF, are the Ed25519 signing preimage. Append the 128-character lowercase hex signature. SHA-256 references use the complete signed array without LF. Public vectors include the exact signing bytes.

- The literal tag is ALink/23-candidate and profile is bilateral/1. The deployment digest, buyer key, seller key and fresh opportunity nonce MUST each be 32 nonzero bytes in lowercase hex. The two keys differ. A participant MUST match the entire base against its introduction and verify each signature against the pinned role.
- All decimal strings use minimal unsigned decimal in [0, 18446744073709551615]. Floats and signs are forbidden. Compare losslessly. The trial executes in one logical time tick. Require now < expiry <= until. Expiry prevents a fresh agreement. Historical receipts are checked at the original tick. A live clock extension would require a separately agreed time source.
- Reject unknown profiles, units, services, extensions and any changed base. A new proposal uses a fresh nonce. Reject a conflicting retry. The caller must keep previously possible exposure encumbered until verified resolution. A failed transport does not release a claim.

| Index | Sender | Operation | Price and output |
| --- | --- | --- | --- |
| 0 | Buyer | need | Price 0, empty output and 64 zero characters as predecessor |
| 1 | Seller | quote | Integer 1 through 1,000,000 test octas and empty output |
| 2 | Buyer | reserve | Exact quote and empty output. Refuse above the remaining limit or outside option. |
| 3 | Seller | deliver | Exact quote and canonical service output |
| 4 | Buyer | accept | Exact quote and SHA-256 of the ASCII output field from deliver, encoded in lowercase hex |

From index 1 the predecessor MUST equal the SHA-256 of the entire preceding frame. Verify even the messages that the participant originated when replaying. Sign only the next legal transition. Persist each frame before forwarding it. A valid prefix through reserve encumbers the full price. Deliver alone does not transfer it. Accept recognizes a bilateral claim for the seller. This profile has no office fee, gas, unstated follow-on debit, automatic refund or unilateral adjudication. If one party disappears, the live obligation can remain open. Never substitute this guarantee for ABFT finality. Never infer cash settlement from acceptance.

## Service profiles

**rail/1.** Input is A.B in integer cells. A and B each comprise at least 10 cells and A+B is at most 92. On a 100-cell bar allocate A+2 and B+4 blanks, two cells of kerf, six cells of finishing scrap and 92−A−B unused cells. Output comprises A copies of 01 followed by B copies of 02, no separators. Reject a different length, order or material. A downstream consumer binds its resulting assembly to the signed need.

**schedule/1.** Exactly five jobs share one machine beginning at tick zero with no idle time or preemption. Separate jobs by hyphens. Each job uses D.T.W.P with duration 1–9, inclusive deadline 1–45, weight 1–99 and predecessor 0 or the one-based index of an earlier job. Output is a permutation of 12345. Each predecessor must finish first. Maximize the sum of weights completed on or before deadline. Break ties by lexicographically smallest permutation. An enumerator can check all 120 orders. A consumer replays individual completions and lateness. A rule set outside these bounds requires a new service identifier.

## Failure behavior and qualification

Every invalid frame or unauthorized action terminates the fixture exchange without a reply. Local outcomes cover malformed frame, unknown profile, incompatible use, binding mismatch, bad signature, wrong predecessor, over-limit quote, expired mandate, rejected output and unresolved evidence. Never retry a changed economic effect. An exact saved prefix can be independently checked. No endpoint accepts a raw signing request.

Implement both roles with your own parser, persistence and decision policy. Run both services. Demonstrate a verifiable positive case and refuse a mutated quote, stale invitation, foreign signature and omitted reserve. Record time, source and dependency provenance, all questions, first failure, number of attempts and the packet digest before receiving help. Preserve the first run. Report administrative and implementation independence separately. This material does not authorize external release or deployment.

## Optional discovery exchange

Before sending the shared base, the local harness can deliver a separate compact configuration containing discover, cost and until to each invited provider. The discover field is the six-string array [ALink/23-candidate, discover/1, deployment, buyer, challenge, service]. The challenge is a fresh 32-byte nonzero nonce in lowercase hex. The seller appends its pinned public key, price, expiry and the literal claim-only. It signs those ten fields as a compact JSON array without LF and appends the lowercase signature as the eleventh field. Price and expiry are minimal decimal strings. The harness never sends the buyer's limit to the seller.

A consumer checks the full challenge, approved key, expiry, profile, service, price range, signature and guarantee before comparing offers. Ignore identical copies from multiple sources. Reject a conflict for one key. No approved offer within the private ceiling means abstain. In the reference policy, ties use ascending key bytes. A selected offer uses the same challenge as the opportunity nonce, the same expiry and exact quoted amount as the price limit. The peer verifies those bindings before providing work. Discovery alone never reserves funds. The directory can omit a provider. No completeness or automatic enrollment guarantee follows.

## Conformance checklist

| Requirement | Independent test |
| --- | --- |
| Canonical frames | Reproduce each preimage from vectors.json and verify its signature. Reject the extra-space example and oversized, escaped and changed messages. |
| Pin, role and predecessor | Exchange buyer and seller keys, reverse two messages, change the challenge and replay on a foreign deployment. Reject each. |
| Time, limit and refusal | Refuse expiry equal to now and an amount one above remaining authority. Do not recognize any payable claim. |
| Output | Verify the two profiles. Reject a short rail, repeated job, invalid precedence, inferior schedule and broken output digest. |
| Recovery | Remove the last two frames. Recover a reservation with no evidence of payment. A different quote cannot reuse the prefix. |
| Discovery | Reverse candidate order, duplicate an advertisement, remove its approval, expire it and substitute a stronger guarantee. Only the unchanged valid cards remain eligible. |

The example pricing rule adds ten percent to input cost, rounded up. Pricing and whether to participate are private decisions. Do not hardcode the examples. The ledger amount in this trial is an integer test octa. The fixture buyer has a finite allowance for one opportunity. This exercise does not give an outside developer access to the seven-node laboratory.
