# Genesis X paired simulation

This is a cost and scheduling model. It cannot establish a native consensus or security result. [Protocol 1](registry.md) fixes the sample, endpoints and decision rule. This supplement fixes modeling assumptions before scoring. Keep a copy of both and the executed [research code](research.py) with each result.

## Experimental unit

One history supplies a common prior, 36 opportunities and 12 three-round demands to every arm. Use SHA-256 of the ASCII string `100043:cohort:index:channel` as the positive big-endian seed of each separate Python random stream. The channels are conditions, training, slots and jobs. Training is a rotating prior with eight observations per seat. Validation is a separate cohort for deterministic and conservation tests. The evaluation cohort contains exactly 10,000 paired histories. No parameters are fitted to evaluation. Scenario index equals history number modulo 12. Each scenario has 833 or 834 independent histories. The mixed population deliberately oversamples disruptions.

Report history-level paired mean differences with normal 95% confidence intervals (sample standard deviation divided by the square root of the number of histories, multiplied by 1.96). With the three direct policies, compare a candidate against each on the same histories. Require all three lower endpoints positive before reporting an advantage. These are exploratory marginal intervals without a joint coverage guarantee. Each row in the compressed evidence file is one whole history. Recompute from its index without reading credentials.

## Consensus model

All arms operate against identical seven-seat response masks, congestion, observed empty pulls, delay shocks and disappearance schedules. A round succeeds only if its scheduled seat is reachable, its group contains at least five seats and the modeled quorum delay stays below a 900 ms timeout. A demand meets its deadline at the first successful slot among three. Later slots still influence the following epoch. Misses carry through into the prior only when a later success closes the history. If the epoch cannot close, retain the existing schedule until progress. No proof verification or duplicate-finality inference is possible in this model.

* Native and reputation sample with common random quantiles using 1000/10/1 weights, 10% failure threshold, an epoch window and a successful active seat proxy. The latter also models the v0.1 polling shortcut. These controls approximate the native sliding window and seed. They do not reproduce the validator election byte for byte.
* Rotation uses round index modulo seven. Fixed, adaptive, exploration and inverted use the Q16 prior mean, epoch tie break and bonus slots in [agent_election.rs](../../consensus/src/liveness/agent_election.rs). The second scoring epoch starts after a certified boundary at or after round 18. Inversion gives low scores priority. Polling simulates idle branches only, with seven of eight prior empty unshortened pulls and every fourth pull at full budget.
* Latency is a synthetic additive budget for the proposer, fifth response, execution and optional polling. A missing poll model uses the full delay. Messages count possible proposal, vote and certificate transmissions. CPU work units count local checks and response processing. No host timing enters the model.
* Report mean per-history inclusion throughput, nearest-rank latency quantiles on completed demands, missed rounds, recovery from first failure until success or censoring, messages, CPU units, selection concentration (sum of squared seat shares), longest within-epoch unselected run including boundary gaps, and completion-rate spread across three equally sized service classes. All 36 opportunities count toward costs and throughput. A right-censored recovery is a lower bound. This experiment cannot promote a native default.

## Economic model

Every demand draws one task from the same [layout, histogram and auditing implementations](services.py) as the local experiment. Compute the answer once, verify through the separate predicate and consume the result. Share this capability and outcome across arms. A malformed provider response is tested independently. Supply, costs, benefit, outages and provider quotations are common random inputs. No arm sees future failure flags at selection time.

Each task has a gross value of 8–16 synthetic units, a local alternative costing 1–8 and two providers with noisy cost quotes. The buyer selects the cheapest provider with a stable identity tie break when its quoted price plus expected overhead beats local cost. Include a common verification charge for every execution. Lost or malformed service output triggers direct fallback with charged recovery. An ambiguous settlement leaves the payment unresolved and the customer cannot consume. Record failed work without revenue. Costs are debited immediately, service and administration transfers only on settlement. Buyer, provider, verifier and operator net surpluses add to system surplus. Fees, receipts, refunds, exposure and execution costs here are synthetic, without native token equivalents.

| Arm | External service payment condition | Coordination / settlement resource units |
|---|---|---|
| local | Never requests external service | 0 / 0 |
| central | One responsive coordinator | 0.10 / 0.05 |
| replicated | At least two of three coordinators | 0.22 / 0.13 |
| ix | Central dispatcher plus native reputation deadline proxy | 0.30 / 0.38 |
| alink | Native reputation deadline proxy | 0.16 / 0.38 |
| fixed / adaptive / explore | Respective schedule deadline | 0.16 / 0.38 |

Direct replicas and validators share the same first-round outage mask. This is a stress model for common dependencies. The IX arm is a dispatcher proxy for a market with serial submission. It does not replay original IX ledger records. Raw gas is outside this model. A failed decentralized payment cannot be treated as free work. The opportunity charge is 0.15 per locked second plus 0.02 times the reserved amount per second. Histories end after 12 demands, so outstanding claims and censored downtime do not receive future recovery credit. The comparison values completed useful work and explicit costs only. External trust and operator diversity have no assumed benefit.

## Reproduce

From this directory with Python 3.11+ use `python3 research.py --test` and `python3 research.py /private/output/benchmark.json`. Supply a fresh output path to retain previous trials. The compressed history file is deterministic and contains no secrets. Check its SHA-256 against the JSON report. Native evidence is generated separately by [campaign.py](campaign.py).
