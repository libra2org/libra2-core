# Measured outcomes for the 040 strip study

The independently signed ledger completed all three reference orders on two simulated sheets. A direct online scheduler tied that result. Independent cuts completed two. The functional fixture was excluded from scoring. A separate loss drill preserved a six-unit-wide cut after a finisher disappeared. The original finishing payment returned to the buyer and a compatible replacement earned the agreed fee. The seven replicas agreed on each transition.

## Matched study

The pilot selected ten held-out seeds, 30 released parts per seed and seven scenarios. Every arm saw the same 2,100 demands. All 140 native shifts were finalized and replayed. The experiment counted each on-time part once, excluded transfers from system value, charged coordination costs and kept the 40 ms planning limit in force. The primary outcome is modeled net value per released demand. More is better.

| Arm | On time | Sheets opened | Value per demand |
| --- | ---: | ---: | ---: |
| Independent | 1,146 | 1,146 | 5.108 |
| Direct rolling scheduler | 1,510 | 850 | 9.464 |
| Direct peers | 1,453 | 812 | 8.952 |
| Fixed native | 1,458 | 818 | 8.937 |
| Adaptive native | 1,453 | 818 | 8.852 |

| Workload | Best direct method | Direct pooling gain over independent | Adaptive minus best direct | Simultaneous interval |
| --- | --- | ---: | ---: | --- |
| Small | Scheduler | 4.740 | -0.612 | [-1.359, 0.136] |
| Complementary | Scheduler | 9.670 | -0.255 | [-0.795, 0.286] |
| Incompatible | Independent | -0.054 | -0.251 | [-0.715, 0.213] |
| Abundant | Scheduler | 4.736 | -1.108 | [-1.941, -0.274] |
| Scarce | Scheduler | 2.935 | -0.605 | [-1.344, 0.134] |
| Volatile | Scheduler | 4.456 | -0.831 | [-1.914, 0.252] |
| Correlated outage | Scheduler | 4.009 | -0.677 | [-1.255, -0.098] |

The intervals are paired over seeds with a two-sided Student procedure and Bonferroni allocation across 56 contrasts. None of the adaptive-versus-fixed intervals excluded zero. No candidate specialty cleared both the training and unseen validation gates. No policy promotion was warranted. Under the simulated outage the direct scheduler lost an average of 4.1 orders per shift against its matched no-outage replay. Fixed and adaptive schedules lost 4.4 and 4.3. These are simulated service outages. They do not measure physical fault isolation.

On the same accepted schedules, native shift finalization took a mean 1,193 ms for fixed and 1,187 ms for adaptive. Local schedule and signature checks took 63 and 61 ms. One shift covers 30 demands. The control uses an in-memory store. The native path also establishes joint consent and a replicated receipt. These timing windows cover different guarantees. The 40 ms planning limit applies per business tick, separate from settlement. There were 42 late peer decisions and 37 each for fixed and adaptive under concurrent local compilation. Hardware load can materially change the result.

Use the [local optimizer](planning.py) when ownership permits direct allocation. The closed study shows pooling gains in six settings. Neither native arm established superior value or service parity against the strongest direct control. The study prices no external benefit for enforceable independent ownership. Those benefits would have to cover each measured deficit. Functional drills use individual milestones, while scored schedules are atomically cleared by shift. A flexible graph of manufacturing operations, independent hosted operators and a hardware-backed runtime were outside this test. No deployment qualification follows from these results.

