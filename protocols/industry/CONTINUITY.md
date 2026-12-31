# Can a different controller finish a paid cut?

A prime sells two blanks. Someone removes its planner and the booked finishing shop. The buyer still owns the blanks. The open invoice, the prime's remaining credit and the authority it has already used all stay on the ledger. A new controller has to prove what happened before it can spend.

The [original recovery exercise](README.md) uses `./genesis v210-recovery` to restart a process with its existing key. This supplement runs six shifts and tests a different controller. The [experiment plan](continuity-plan.json) separates seven scenarios. All use private chain 4 and the existing immutable [Move package](workshop/sources/industry.move). One administrator runs the laboratory.

## Reproduce one deployment

Follow the [Mac prerequisites](README.md#reproduce-on-a-private-mac) through the doctor, build and conformance steps. Use absolute paths, the same SDK checkouts and private build directory V. Keep the run outside source. Each invocation below uses the same empty-at-registration R. Store output elsewhere.

~~~sh
export R="$V/runs/continuity"
./genesis v210-freeze
./genesis v210-continuity loss
./genesis v210-history loss
~~~

Freeze records the checkout, source digests and seven demand commitments. It also creates private inputs. One attempt per scenario is allowed. Run other scenarios individually before sealing, using their names in both commands. Avoid concurrent deployments on a busy machine. A second start refuses the existing marker. After an interruption preserve the original directories, including the failure record. Starting over in a fresh R is a distinct experiment.

| Scenario | Intervention | What to inspect |
| --- | --- | --- |
| control | Initial high-value opportunity, no outage | Six closing states and customer receipts |
| loss | Remove the first prime and finisher after booking | Refund, two rotation signatures, fresh grants, alternate input and customer use |
| open | Apply the same trigger to unconditioned demand | A first-shift booking may never happen |
| dispute | Defective cut and ten-second keeper delay | Unrelated consumptions in duringDispute |
| absent | Remove customer and prime for one shift | Keeper settlement in closures before either returns |
| exhausted | Also remove the first replacement shop | A second timeout must leave no fictitious assembly |
| crash | Kill the isolated Python signer at three boundaries | Recovered transaction identities and ledger versions in crashes |

Once all desired scenarios have ended, run `./genesis v210-seal`, then `./genesis v210-checksums`. Running `./genesis v210-history loss` between two checksum checks exercises read-only replay. Never publish the private run, seeds, wallets or proof files.

## Follow the money and the authority

1. Locate the removed actors in the trial's events.json and loss.json. Match their identities to the original finishing worker, booked job and paid parent. Keep the wallet's anchor outside the merchant's custody.
2. The keeper can refund an undelivered order only after its 40-second deadline. The original invoice still counts against cumulative gross. A delivered incorrect part spends the input even if the customer recovers the cash.
3. Both nominees observe from the start. The eligible nominee and the steward each verify the final refund from a native receipt. The nominated key requests rotation and the steward ratifies. This trigger is a participant policy. The Move charter enforces consent, signatures and generation. A timeout alone cannot prove that a controller is permanently gone.
4. A generation-two worker has its own key and supplier-specific grant. The successor reads the earlier sale again, verifies the payment, checks available budget and may decline. No controller receives its predecessor's wallet or a refreshed ceiling. The process sandbox separates the participating homes. Host administrators still control the machine.
5. The consumer reconstructs the full rail from its three witnesses. The offline reader checks the transaction, package, principal, lot, actual use, refund and replacement in one history. Each item in histories lists the version of the cut payment, first booking, refund, request, ratification, replacement order, finishing payment and assembly payment. Its returns list counts later finished products for the same customer and principal. Empty lists are valid negative observations.

## What the evidence supports

The [offline reader](history21.py) compares AgentWallet proofs, the portable reader and all seven seat observations. Both proof paths depend on the same waypoint and cryptographic libraries. The verifier accounts for the 100 billion test octas, including wallet gas, outstanding escrow, vault, protected funds and collateral. The 1,000,000 per principal and 3,000,000 shared ceilings apply to gross purchases. Runway records remaining authorization after each shift. Actual orders also require liquidity and a willing supplier. The timing summary uses local wallet and customer clocks. Missing receipts are censored. The timestamps do not establish a network latency guarantee.

[Inspection](inspection21.py) withholds the local receipt, rejects altered evidence and reconstructs the product from a verified copy. The complete witness is in the job. There is no availability guarantee for an arbitrary external file. The [signer drill](interrupted.py) tests a killed Python SDK child with a surviving supervisor and endpoint failover. It does not kill the entire host or certify other SDKs at those boundaries.

The [fixed-decision controls](comparison21.py) apply real order and terminal amounts to synthetic signed agreements and three in-memory replicas. One replica catches up after each pair, and each duplicate must leave balances unchanged. They assume willing counterparties. The direct solver gets all requested bars. The upper bound grants perfect foresight, free settlement and successful fulfillment at the cheapest bid subject to each customer's budget. The separate [buyer projections](economics21.py) use model assumptions. Neither comparison measures independent hosting, physical production or live alternative networks. A changed choice alone establishes no advantage.
