# Genesis VII supplier study

The unit of inference is an independent 30-demand world. Every arm faces
the same 10 windows of three simultaneous jobs. A world starts with no
private history. The study compares allocation policies in a simulator.
The real signed, replicated and native mechanisms use their own smaller
matched cohort and registry. Their execution, recovery and latency claims
require direct evidence from those deployments.

## Reproduction

Run these commands in the exchange directory with the launcher environment
loaded. `R` is the evidence directory and `V/private` holds seed commitments
and checkpoints. Use fresh directories for a new registration. The commands
refuse to overwrite an existing registry or completed comparison.

```sh
"$PY" -B science_test.py -v
"$PY" -B science.py register
"$PY" -B science.py run
"$PY" -B science.py verify
"$PY" -B science_test.py --audit
```

To reproduce an existing run, put `experiment-registry.json`,
`science-openings.json`, `worlds.jsonl.gz` and `comparison.json` in
`R` and execute the last two commands under the registered Python version.
The first replay regenerates the trial order, offers, hidden outcomes,
observations, allocations, metrics, intervals and report. The additional
audit uses the same workload generator and an independent accounting
implementation. It reprices the recorded allocations, checks each proposal
against the original limits and owner responses, and verifies the upper
bound by a second exhaustive enumeration. Neither replay requires access
to the private checkpoint tree.

After interruption, inspect `science-attempts.jsonl` and rerun `run` with
the same files. Attempts are append-only. Each completed world has its
own compressed checkpoint and digest. A failed or interrupted trial
cannot be dropped from the analysis. A changed policy or evaluator
invalidates the frozen registration. The local registry and hash
commitments provide reproducibility, without an external timestamp
authority.

## What the planner knows

`policies.plan(arm, jobs, history, capacity, budget, prior=None, draw=99)`
expects up to four public jobs with a unique string id, value and a mapping
of eligible suppliers to premium and exercise price. Each capacity slot
includes two units of collateral. The integer budget limits total premium.
The primary is B. C, D and E can supply options. No variable supplies a
signature, proof or delegation. The calling mechanism checks actual
credentials, inventory, collateral, evidence and consent.

The stateless policy process receives only released jobs, the current
limits, a uniform exploration draw and this arm's observed prior outcomes.
No future windows, scenario identifiers, realized current loss, evaluator
seeds or oracle assignments enter its messages. Immutable decisions precede
outcome release. This is an information boundary for trusted local code.
It does not sandbox hostile code with the same filesystem access.

History triples give primary loss, selected supplier or empty string, and
rescue outcome or `None`. Missing primary proof, a standby never called,
or a called supplier whose evidence missed the cutoff cannot create a
negative example. A rescue label requires a primary loss, a call and
observed evidence. Calibration therefore describes exercised, observed
options only. Sparse support, policy-dependent censoring and short histories
make extrapolation to other suppliers hazardous.

Each learner estimates primary failure from observed releases with a
Beta(2,3) prior. A Beta(2,1) conditional rescue estimate discounts past
labels by 0.89 per elapsed demand. When two recent labels differ in mean
by at least 0.65 from the preceding three to six, it temporarily uses
only the recent pair. The planner deducts 0.35 posterior standard deviations
from the mean and prices expected rescue against premiums, exercise and
holding costs. On 6% of draws it explores the most uncertain feasible
portfolio with the same covered ids. Each decision logs the probability
of its initial portfolio, including overlap with the greedy choice.
The heuristic does not identify causal effects of a single supplier.
The unit of causal comparison here is the entire policy in matched worlds.

## Controls, decisions and bounds

| Arm | Decision |
| --- | --- |
| A | Primary only, no standby solicitations |
| B | Maximize coverage then use the prior nominal rescue objective on the fixed primary jobs |
| C | Minimize premium plus 0.4 times strike on B's exact coverage |
| D | Select suppliers using observed outcomes and uncertainty on B's exact coverage |
| E | Start as D and reconsider once on a public risk advisory |
| F | Drop unprofitable reservations from B without switching suppliers |
| G | Learn quantity and supplier allocation jointly, then permit exchange |
| H | Perfect foresight available only to the evaluator |

All three primary jobs are already cut and cannot be reassigned. Each
window has its own bonded appointments and funding. Previous unresolved
assets remain locked and cannot underwrite a later window. C, D and E
must cover exactly the job ids selected by B at both decision stages.
All arms share the original offers, premium ceiling and supplier slot
ceilings. G may change quantity initially. No swap may subsequently reduce
coverage. E and G can request one basket of substitutions after seeing
an imperfect impairment advisory. Each leg requires the consent of the
outgoing and incoming supplier. A refusal or expiry leaves the original
basket intact. The model holds transferable premium in escrow and charges
all attempted exchange costs. These are simulated consent decisions.

H enumerates every eligible initial allocation, including no purchase,
using the realized costs of successful, lost and delayed work. There are
at most 64 portfolios for three jobs. Later trades introduce no cheaper
offers or new eligible suppliers. Each final allocation was feasible at
release and a swap adds cost. Therefore the best initial choice with full
foresight bounds every realized dynamic path in this model. The oracle
can skip solicitation when it buys nothing. Its regret includes the value
of information unavailable online.

## Economics and inference

All money fields in `counts` use hundredths of a model unit except
`unresolved`, which reports nominal locked units. The objective values
each on-time verified delivery at its released value. Every demand costs
two material and five primary units. Confirmed unfinished work incurs
four waste units. Charges include the premium, paid exercise, two
hundredths per message, settlement, recovery and opportunity cost of one
hundredth per escrow-unit tick. A failed exchange also incurs 12 hundredths
per basket and 24 per proposed leg. See the registry for the full cost
schedule. A missing receipt leaves escrow unresolved at the horizon.
A censoring cutoff cannot establish failure or authorize replacement.
Ticks model time. The objective is a buyer-side cost model. It cannot
establish network-wide welfare, actual validator costs, capital continuity
across shifts, physical execution or exactly-once enforcement.

The registry specifies the policy and evaluator hashes, disjoint pilot,
held-out and order seed commitments, and sample size before measurement.
Separate pilot worlds estimate the paired standard deviation. The largest
required sample across scenarios and endpoints receives a 40% variance
allowance, with at least 150 and at most 1,200 worlds per case. Power is
80% per contrast under the registered alternatives. The 48 simultaneous
intervals use two-sided 95% familywise Bonferroni normal bounds for E
against B and C on two outcomes in 11 scenarios and the equal-weight
pooled analysis. Standard errors come from paired world differences.
World means are the independent samples.

Promotion requires the pooled lower value bounds to exceed +0.5 model
units per demand and both delivery bounds to exceed −3 percentage points.
The registered power alternatives are +1 unit and unchanged delivery.
Insufficient calculated power is inconclusive. Safety and actual matched
native evaluation remain separate gates. Other arm comparisons, forecast
scores, decomposition and regret are descriptive. No secondary arm is
eligible for post hoc promotion.

`worlds.jsonl.gz` records each trial's seed and workload digest, all
initial and final allocations, proposed exchanges, charges, forecast
support, selected predictions and aggregate metrics. Prediction lists
follow release order in the regenerated workload. The archive sorts JSON
object keys. Calibration bins in `comparison.json` hold count, sum of
forecast probabilities and sum of observed successes by probability decile.
A null metric means there were no observations or no valid denominator.

## Measured Genesis VII run

The 32 pilot worlds per case gave a largest requirement of 169 pairs.
After the 40% allowance the registered study used 237 worlds per case.
All 2,607 held-out worlds completed in one campaign, across 78,210 distinct
demands and 625,680 policy-demand evaluations. The separate replay and
accounting audit agreed with the full stored run. B and C selected
different portfolios in 3,350 of 26,070 windows.

| Arm | Reservations | On time | Rescues | Net per demand | Regret |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 0 | 43,859 | 0 | 5.1075 | 5.4387 |
| B | 64,011 | 55,839 | 11,980 | 6.9461 | 3.6002 |
| C | 64,011 | 55,802 | 11,943 | 6.9224 | 3.6239 |
| D | 64,011 | 56,028 | 12,169 | 6.9874 | 3.5588 |
| E | 64,011 | 56,294 | 12,435 | 7.0278 | 3.5185 |
| F | 61,428 | 55,455 | 11,596 | 6.9620 | 3.5843 |
| G | 60,727 | 55,813 | 11,954 | 7.0560 | 3.4902 |
| H | 21,069 | 64,605 | 20,746 | 10.5462 | 0 |

The delivery bounds cleared the noninferiority requirement. Both net
value intervals sit above zero and entirely below the required +0.5 units.
The power check passed. The promotion gate failed. Keep fixed standby
as the default. G had the highest descriptive live-policy value and
delivered 481 fewer orders than E.

| Pooled contrast | Estimate | Simultaneous interval |
| --- | ---: | ---: |
| E minus B, net per demand | +0.0817 | +0.0176 to +0.1458 |
| E minus C, net per demand | +0.1054 | +0.0406 to +0.1702 |
| E minus B, delivery percentage points | +0.582 | +0.320 to +0.844 |
| E minus C, delivery percentage points | +0.629 | +0.364 to +0.894 |

E gained 14,624 model units of gross output and avoided 1,836 in waste
relative to B. Additional exercise expense of 3,763, premiums of 3,154,
messages of 758, capital cost of 121.55 and exchange charges of 2,274
left 6,389.45 units in total net gains. Of 4,840 proposed baskets, 2,614
completed, 1,238 were refused and 988 expired. Successful baskets changed
3,465 assignments. E incurred 31,578 nominal units of unresolved exposure
summed across separate synthetic budgets. This figure cannot be added
to native quarantines.

E had 24,625 observed labels for 64,011 reservations. Of 25,197 exercises,
572 lacked definitive rescue evidence at the cutoff. Its observed Brier
score was 0.2354 and its ten-bin calibration error was 0.0960. The mean
recency-weighted label mass was just 0.634 per supplier at decision time.
Learning therefore remained strongly influenced by the prior. In the
symmetric case E lost 0.0907 per demand against B. All four fixed-coverage
policies earned 2.0641 in the common blackout case while A earned 4.1679.
Correlation and lost time impose limits on replacement alone. To isolate
the next source of value, compare the same public health advisory under a
fixed risk rule and a learned rule in a new preregistered study. The E
comparison combines online learning, advisory access and exchange rights.
