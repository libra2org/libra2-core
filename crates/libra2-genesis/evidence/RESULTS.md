# Genesis 0.6.0 local measurements

The exact public baseline was `fdea6bde9c943df16d7da0044fab738391fccb7a`. The frozen 0.5 study used `2c84eab275722f0a2dd7562a74ad387902ad424f`. The following are measurements from one shared Mac. No private deployments, seeds or signatures are checked in.

## Recovery

The eight separate native forks matched the external accounting oracle. Starting at tick three with two unrelated orders already applied, the unresolved fork preserved 74 / 118 / 90 with 18 held. Late primary evidence yielded 74 / 136 / 90. Standby success yielded 77 / 124 / 99. A missing standby acknowledgement held 12 with 74 / 124 / 90 liquid. Fenced failures yielded 86 / 124 / 90 and one unfinished cut part. Only the selected deployment can settle an obligation. Nothing changed the prior historical quarantine.

All 139 studied deployments reconciled, including eight recovery forks, one partition drill and 130 completed market deployments. Sixteen were native, with 112 verified replica databases and 326 revisions. These counts exclude pilot and partial deployments. One native attempt failed to acquire a loopback port before release. A second lost the finality connection after two windows. Its separate replay accounted for 20 released jobs, 13 applications, 27 revisions and zero outstanding escrow. The repeated deployments used independent keys. No first-attempt success claim is made for either trial.

## Learning

There were 900 distinct demands, ten worlds per scenario and 30 demands per world. Four policies each ran on the direct signed process mechanism in every world. A smaller preselected cohort used the replicated and native mechanisms. There were 3,900 completed arm-demand evaluations. The table gives on-time jobs per 300 and extra full-cost modeled value per demand for adaptive versus fixed. Intervals use paired world means plus or minus 4.5 standard errors across six contrasts.

| Scenario | No option | Fixed | Conditional | Adaptive | Difference and simultaneous interval |
| --- | ---: | ---: | ---: | ---: | ---: |
| Independent | 180 | 256 | 251 | 251 | −0.51 [−1.81, 0.80] |
| Reversal | 132 | 199 | 194 | 193 | −0.55 [−2.74, 1.64] |
| Shared outage | 50 | 100 | 91 | 87 | −1.07 [−2.14, 0.01] |

Fixed standby had the highest average modeled value under these conditions. Adaptive bought 39 fewer options and delivered 24 fewer jobs. The conditional estimator in the selected reversal world shifted from favoring C to favoring D one window after the exposure changed. It rescued seven orders compared with five for fixed in that one world. The wider sample did not support promotion. A training pilot estimated 117, 47 and 90 worlds respectively for a half-unit effect under the conservative correction. The realized comparison is underpowered. The nominated learner used full history with 10% mixture exploration, giving limited adaptation to a change. Per-scenario calibration applies only to exercised options.

## Finality and capital

The original 0.5 formula reproduced 233 on-time orders and 14.5409 direct, 14.5402 replicated and 14.1741 native units per demand. The historical modeled premium was 0.47222 units per on-time completion. A new three-party control served 23 of 30 with a 0.63811 modeled premium. Different jobs and rights prevent a causal comparison between those three-party runs and the four-party study.

For each selected world all three mechanisms executed the same fixed plan. Premium uses the old objective. Latency is measured from release through final application. Capital integrates observed finalized escrow until archival shutdown, including unresolved balances.

| Selected environment | On time per 30 | Native premium | Native p95 seconds | Native unit-seconds / on time |
| --- | ---: | ---: | ---: | ---: |
| Independent | 25 | 1.004 | 12.70 | 57.46 |
| Reversal | 21 | 1.135 | 11.05 | 62.82 |
| Shared outage | 12 | 1.931 | 9.26 | 113.46 |

The selected reversal world held the fixed plan constant across four native configurations. Sequential approvals and single ticks measured 9.58 seconds p95. Parallel approvals alone measured 17.33, coalesced clock advances alone 13.08, and both 11.05. All delivered 21 jobs. The sequential configuration needed a retry. One pair per configuration under changing host load cannot isolate a reliable speed effect. None of the timing, premium or escrow reduction targets passed. Choose direct signed commitments when centralized ordering is acceptable. These tests establish no economic premium for decentralization.

## Limits

The trust and measurement assumptions in [the reproduction guide](README.md) apply. Physical independence and runtime appraisal remain unqualified. The results establish neither general autonomous safety nor production readiness. The existing repository license gate still rejects 20 dependency expressions. The project license manifest correction resolves only the local crate finding. No policy exceptions were added.
