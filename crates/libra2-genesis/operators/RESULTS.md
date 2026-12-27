# Operator study on a shared Mac

Fixed standby delivered 233 of 300 orders compared with 163 without backup. Adaptive bought 87 fewer options and delivered 228 orders. Its change in native net value relative to fixed was −0.3372 per demand, with an interval from −1.0825 to 0.4081. This sample cannot establish adaptive superiority.

The direct signed mechanism had the highest point estimate at 14.5409. Native fixed reached 14.1741 with identical service. Its net cost was 0.47222 extra units per on-time delivery versus direct and 0.47132 versus replicated. All six matched native mechanism intervals are below zero. The measured advantage comes from standby. Native settlement added independently checkable quorum evidence at an economic cost.

## Provenance of the atomic comparison

Both published summaries can be reproduced. The source planner outputs, their CPU samples, the 70 paired case/seed memberships per arm and all 350 input files match. Each series has 140 native receipt links checked by transaction hash, shift digest, timing and gas. The original publication used one deployment. The later private recovery series used two. Each original score subtracts (0.001 × native ms + 0.0001 × gas) / 30, with no native deduction on the direct arm. Here CPU and native ms are per block means. Gas is an arm total. Lower elapsed time in the later measurements accounts for the change after its higher gas charge. No cause for the timing difference is inferred.

| Archive | Arm | CPU ms | Native ms | Gas | Value per demand |
| --- | --- | ---: | ---: | ---: | ---: |
| Both | Direct | 0.4081 | 0 | 0 | 9.463925095 |
| Original | Fixed | 32.9459 | 1193.0126 | 1439 | 8.937380486 |
| Original | Adaptive | 33.4716 | 1187.1030 | 916 | 8.852006673 |
| Recovery | Fixed | 32.9459 | 1069.1779 | 1740 | 8.941493974 |
| Recovery | Adaptive | 33.4716 | 1053.8798 | 937 | 8.856446443 |

The original ID is joint-study-1798388751229089000. The recovery IDs are joint-study-1798390332153657000 and joint-study-1798390554160284000. Rounding each series to three places yields the two reported pairs. The historical 10,500 evaluations used a different objective and atomic clearing. Their units cannot be pooled with this study.

## Frozen online comparison

The pilot was excluded. Native elapsed time above 15 seconds limited the live comparison to one regime-change scenario before looking at outcomes. The fixed sample is ten independent worlds with 30 releases each, in three windows of ten jobs. Each world includes a planner loss at its second cut. Announced primary risk is 40%. Conditional common loss rises from 10% to 90% in window three. All nine combinations use identical arrivals and hazards within a world, with randomized execution order. Pilots, fixtures, stress tests and shadow runs are excluded.

The measured profile is pinned at 2c84eab275722f0a2dd7562a74ad387902ad424f. See [cohort.py](cohort.py) for the registration and stopping rule, [trial.py](trial.py) for timing and [measure.py](measure.py) for pairing. The subsequent release restricts C's stock, adds bounded connection retries and service permit export and checks offer state at approval. Its separate release drills do not change the reported timings.

The direct control uses the same optimizer, signed owner-local SQLite journals and a trusted serial ordering driver. The replicated control adds three independent durable replay processes and verifies two matching acknowledgements. It trusts its ordering driver and tolerates one unavailable replica with manual catch-up. No autonomous leader election or Byzantine tolerance is assumed for either control. Native uses seven equal validators, signed proofs and a bootstrap waypoint. All three share the same simulated plant, consumer, operator and host. Planning receives only the current jobs, task-specific offers and buyer history. B and C are complementary, with competing uses for each lane. This is not an unrestricted market of interchangeable vendors.

A dynamic program assigns offers to available lanes. The off policy never purchases backup. Fixed buys eligible affordable capacity whenever possible. Adaptive uses smoothed observed primary failures and conditional backup recoveries, an announced common-mode reset, a value threshold and a capital allowance. Suppliers privately reject uneconomic offers and may change their quote by one unit based on previous utilization. Only exercised standby reveals its realized reliability. The small number of updates, selection effects and announced risk changes limit causal attribution to learning.

All durations start when jobs are released, before bids, and include negotiation, milestone execution, recovery and downstream application. Planning has a separate two-second bound. Delivery after 35 seconds receives no output benefit. Charge 2 per cut, 2 per scrap, observed outside opportunity costs, 4 per missed deadline, 0.08 per waiting second per job, 0.08 per window second, 0.02 per measured driver CPU second, 0.01 per planning second and 0.015 per second from reservation through window clearance. The CPU sample includes terminated children and excludes ongoing validator CPU. Setup, archival verification and machine energy are unpriced. Capital in unit-seconds below uses actual outstanding escrow between observed finalities. The scoring time charge is a window proxy. Premiums, deposits and payouts are transfers. Values are synthetic.

## Live outcomes

There were 300 unique demands, 2,700 arm-demand evaluations, 900 native evaluations and 1036 native revisions including ten bootstraps per native policy. Each row has 300 releases.
The run retained two native loopback connection refusals and retried identical cells. Only completed deployments enter the matched estimates. This conditions the timing results on eventual completion.

| Arm | Net / demand | Worst world | On time | Cut | Scrap | Options | Displaced cost | Unresolved | Use p50 / p95 s | Recovery p50 / p95 s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| direct-off | 8.1006 | -0.1372 | 163 | 300 | 137 | 0 | 0 | 0 | 0.19 / 0.25 | — / — |
| direct-fixed | 14.5409 | 10.0614 | 233 | 300 | 67 | 235 | 178 | 0 | 0.22 / 0.50 | 0.35 / 0.43 |
| direct-learn | 14.1809 | 9.6284 | 228 | 300 | 72 | 148 | 116 | 0 | 0.22 / 0.49 | 0.36 / 0.43 |
| replicated-off | 8.1003 | -0.1367 | 163 | 300 | 137 | 0 | 0 | 0 | 0.20 / 0.26 | — / — |
| replicated-fixed | 14.5402 | 10.0591 | 233 | 300 | 67 | 235 | 178 | 0 | 0.22 / 0.52 | 0.35 / 0.42 |
| replicated-learn | 14.1798 | 9.6265 | 228 | 300 | 72 | 148 | 116 | 0 | 0.23 / 0.52 | 0.37 / 0.46 |
| native-off | 7.7573 | -0.5572 | 163 | 300 | 137 | 0 | 0 | 0 | 2.32 / 3.75 | — / — |
| native-fixed | 14.1741 | 9.6143 | 233 | 300 | 67 | 235 | 178 | 0 | 2.62 / 6.56 | 4.84 / 5.72 |
| native-learn | 13.8369 | 9.1924 | 228 | 300 | 72 | 148 | 116 | 0 | 2.50 / 6.33 | 4.44 / 5.14 |

Recovery starts just after cutting and ends at application of a substituted part. Blank quantiles mean no such completions. Observed costs include time lost to finality. Physical effects are simulated. No wrong recipient or duplicate effect was accepted by the completed-run audit.

| Arm | Elapsed s | Overhead | Miss + wait | Peak escrow | Unit-seconds | Premium | Deposits | C refusals | Planner input bytes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| direct-off | 12.9 | 1.43 | 555.4 | 56 | 317.99 | 0 | 600 | 61 | 18570 |
| direct-fixed | 15.79 | 1.75 | 275.99 | 56 | 348.01 | 413 | 600 | 61 | 18635 |
| direct-learn | 15.37 | 1.7 | 296.04 | 66 | 394.45 | 312 | 600 | 61 | 18635 |
| replicated-off | 13.07 | 1.44 | 555.48 | 56 | 322.03 | 0 | 600 | 61 | 18570 |
| replicated-fixed | 16.13 | 1.78 | 276.16 | 56 | 356.08 | 413 | 600 | 61 | 18635 |
| replicated-learn | 16.0 | 1.77 | 296.3 | 66 | 403.52 | 312 | 600 | 61 | 18635 |
| native-off | 172.79 | 16.16 | 643.64 | 56 | 3879.56 | 0 | 600 | 61 | 18570 |
| native-fixed | 205.39 | 19.25 | 368.51 | 56 | 4153.59 | 413 | 600 | 61 | 18635 |
| native-learn | 191.33 | 17.93 | 383.0 | 66 | 4390.52 | 312 | 600 | 61 | 18635 |

| Arm | Ending mean cash A / B / C | Peak exposure | Total modeled net A / B / C | Options by window | Brier loss primary / conditional | Quote regret |
| --- | --- | --- | --- | --- | --- | --- |
| direct-off | 191.4 / 78.6 / 30 | 36 / 20 / 0 | 2252.18 / 178 / 0 | 0 / 0 / 0 | 0.2513 / 0.0859 | 5.987 |
| direct-fixed | 136.1 / 78.6 / 85.3 | 50 / 20 / -7 | 3809.27 / 178 / 375 | 87 / 70 / 78 | 0.2513 / 0.0859 | 1.222 |
| direct-learn | 136.2 / 89.6 / 74.2 | 59 / 20 / 0 | 3640.26 / 288 / 326 | 87 / 61 / 0 | 0.2535 / 0.0881 | 1.163 |
| replicated-off | 191.4 / 78.6 / 30 | 36 / 20 / 0 | 2252.08 / 178 / 0 | 0 / 0 / 0 | 0.2513 / 0.0859 | 5.987 |
| replicated-fixed | 136.1 / 78.6 / 85.3 | 50 / 20 / -7 | 3809.06 / 178 / 375 | 87 / 70 / 78 | 0.2513 / 0.0859 | 1.222 |
| replicated-learn | 136.2 / 89.6 / 74.2 | 59 / 20 / 0 | 3639.93 / 288 / 326 | 87 / 61 / 0 | 0.2535 / 0.0881 | 1.163 |
| native-off | 191.4 / 78.6 / 30 | 36 / 20 / 0 | 2149.2 / 178 / 0 | 0 / 0 / 0 | 0.2513 / 0.0859 | 5.987 |
| native-fixed | 136.1 / 78.6 / 85.3 | 50 / 20 / -7 | 3699.24 / 178 / 375 | 87 / 70 / 78 | 0.2513 / 0.0859 | 1.222 |
| native-learn | 136.2 / 89.6 / 74.2 | 59 / 20 / 0 | 3537.07 / 288 / 326 | 87 / 61 / 0 | 0.2535 / 0.0881 | 1.163 |

Exposure is the largest observed reduction in spendable cash at activation. Regret compares the proposal’s option recommendation with the ex-post recovery opportunity at the quoted premium, before final allocation. It is a diagnostic with hindsight, not attainable system welfare. Planner input counts the specified current-window payload in JSON bytes. It excludes transport metadata and the cold reader’s verified public history.

## Paired contrasts

Simultaneous 95% Student intervals across twelve contrasts with Bonferroni correction, clustered by world (nine degrees of freedom). The prespecified test requires a lower bound above 0.25 per demand, on-time service parity and zero incorrect effects. Wide intervals are inconclusive.

| Difference | Mean | Lower | Upper |
| --- | --- | --- | --- |
| direct-fixed minus direct-off | 6.4403 | 2.9661 | 9.9145 |
| direct-learn minus direct-fixed | -0.36 | -1.0921 | 0.372 |
| replicated-fixed minus replicated-off | 6.4399 | 2.9669 | 9.913 |
| replicated-learn minus replicated-fixed | -0.3604 | -1.094 | 0.3732 |
| native-fixed minus native-off | 6.4168 | 2.9682 | 9.8654 |
| native-learn minus native-fixed | -0.3372 | -1.0825 | 0.4081 |
| native-off minus direct-off | -0.3433 | -0.4157 | -0.2708 |
| native-off minus replicated-off | -0.3429 | -0.4158 | -0.27 |
| native-fixed minus direct-fixed | -0.3668 | -0.4225 | -0.311 |
| native-fixed minus replicated-fixed | -0.3661 | -0.4214 | -0.3107 |
| native-learn minus direct-learn | -0.344 | -0.3904 | -0.2976 |
| native-learn minus replicated-learn | -0.3429 | -0.389 | -0.2967 |

| Native policy | Extra cost per on-time use vs direct | Extra cost vs replicated |
| --- | --- | --- |
| off | 0.63176 | 0.63113 |
| fixed | 0.47222 | 0.47132 |
| learn | 0.4526 | 0.45115 |

This is the net-value gap times 300 divided by verified on-time native uses. It includes any service differences. It does not price the value of trust.

## Shadow sensitivity

Separate planning-only exercise with ten shadow worlds per scenario, 30 jobs per world and four policies. There are 9,600 evaluations. These omit measured settlement costs. Single removes owner pricing constraints. The planner scenario by itself models no restart delay. Unknown effects have no completion credit.

| Scenario | Single | Off | Fixed | Adaptive | Adaptive unresolved |
| --- | --- | --- | --- | --- | --- |
| quiet | 20.423 | 20.443 | 20.9 | 20.703 | 0 |
| competition | 11.96 | 5.24 | 11.423 | 11.423 | 0 |
| scarce | 18.31 | 9.483 | 12.207 | 11.89 | 0 |
| independent | 19.217 | 8.86 | 17.287 | 16.05 | 0 |
| correlated | 9.387 | 9.74 | 10.0 | 9.873 | 0 |
| planner | 18.81 | 8.417 | 16.89 | 15.973 | 0 |
| uncertain | 15.853 | 7.8 | 14.967 | 14.173 | 30 |
| regime | 16.82 | 10.053 | 15.767 | 14.81 | 0 |

The model break-even premium at primary fee 4 is max(0, failure × (1 − common loss) × (delivery value − 2) − 0.44). At delivery value 25 and 40% primary risk the ceiling falls from 7.84 to 0.48 when common loss rises from 10% to 90%. The 36-point frontier is model-based. It is not a measured price curve.

## Release checks outside the estimator

The live order opened with [240,30,30]. B quoted two units. C quoted a one-unit option and a two-unit exercise fee. The planner and B were killed after cutting. A blank reader reconstructed revision 3 from signed state. At tick 3 the plant fenced B without confiscating its bond. C collected two from escrow, a late B request failed and the consumer journal recorded one use. The terminal state was [237,30,33], zero held. A separate unscored 30-demand check finished with 24 applications and [134,105,61] under all three mechanisms.

| Native fixture | A | B | C | Held | Material |
| --- | ---: | ---: | ---: | ---: | --- |
| Primary | 87 | 112 | 101 | 0 | Applied once |
| Signed exit and substitution | 96 | 94 | 110 | 0 | Applied once |
| Silent primary and substitution | 90 | 100 | 110 | 0 | Applied once |
| Both silent after cut | 99 | 100 | 101 | 0 | Unfinished |
| No cut | 99 | 100 | 101 | 0 | Uncut |
| Signed exit and silent backup | 105 | 94 | 101 | 0 | Unfinished |

All six fixture deployments were separately audited from 42 validator databases across 45 revisions. The finite reference projection matched all six. Its state and edge counts describe the reference model only.

The concurrent drill ended with [74,118,90] and 18 held. One job proceeded while a lost acknowledgement was reconciled against the restarted service. A third job had no trustworthy result and remains unresolved. The quarantine preserves the cut stock and blocks both an unproved refund and a second finish. Rejections covered overlapping reservations, wrong stock ownership, duplicate use, conflicting execution evidence and the wrong finisher. Under rotation and revocation the plant refused a stale generation and B refused revoked authority.

Five validators advanced to revision 2. With four, a fresh signed cut did not finalize during the six-second observation. All seven rejoined and the identical stored transaction was rebroadcast. The book advanced to revision 5 including finish and use. A previous attempt exposed a wrong HTTP media type on the relay. Another encountered an occupied port. The corrected drill passed without manual settlement. The replicated control continued with two replicas and caught up a restarted third. These are bounded observations on one host.
