# What changes when the direct scheduler retries?

**The model does not establish a general return from independent enforcement.** Giving a direct replicated scheduler the same three opportunities as the settlement policies reverses the primary result. The seven-seat network still has a modeled advantage during the particular restart schedule. A separate experiment should compare equally provisioned replicas under that stress.

These figures come from the [paired simulation](RESEARCH.md), with seed 100043, 10,000 independent histories and 12 demands per history. Each arm received the same demands and shocks. Value is in synthetic units per demand. No figure here measures a native validator's latency or gas bill.

| Strategy | Net | Resource cost | Completed | Average lock, s |
|---|---:|---:|---:|---:|
| Local | 7.278 | 4.726 | 100.00% | 0 |
| Central, first response | 8.621 | 2.292 | 90.93% | 0.292 |
| Replicated, first response | 9.101 | 2.401 | 95.81% | 0.210 |
| IX dispatcher proxy | 8.104 | 2.763 | 90.54% | 0.476 |
| ALink, native reputation proxy | 9.177 | 2.557 | 97.75% | 0.329 |
| ALink, fixed ABFT | 9.142 | 2.567 | 97.54% | 0.370 |
| ALink, adaptive ABFT | 9.159 | 2.566 | 97.68% | 0.372 |
| ALink, bounded exploration | 9.156 | 2.566 | 97.65% | 0.371 |

The first-response comparison favors ALink over direct replication by 0.076, paired 95% interval [0.050, 0.102]. In that arm the buyer retains 8.880 and the providers earn 0.330 net in aggregate. Operators retain 0.021. The verification budget runs a deficit of 0.054 because audits, including local checks and failed attempts, consume resources while compensation is paid only at successful external settlement. This accounting convention leaves those checks without an explicit revenue source.

## Post-hoc retry comparison

The baseline direct controls use the first response mask. Each ledger demand can wait through three slots. The [sensitivity study](sensitivity.py) reuses the original archive and extends only direct availability across the same three slots. Each extra wait costs one timeout and its associated capital and opportunity charges.

| Alternative assumption | Replicated net | ALink minus replicated | Paired 95% interval |
|---|---:|---:|---:|
| Reuse the original setup | 9.473 | −0.296 | [−0.312, −0.280] |
| Charge full setup every attempt | 9.451 | −0.274 | [−0.290, −0.258] |

With setup reuse, ALink trails the strongest direct control in 11 of 12 disruption categories. It leads in the restart case by 0.303 [0.194, 0.413]. That scenario removes two of seven seats for several rounds. The three-member direct replica set can lose its majority while five of seven validators remain available. This result depends on replication level and fault placement. It cannot isolate the contribution of a ledger.

## Scheduling

Compared with the native reputation proxy, adaptive election changes mean simulated throughput by +0.0030 operations per second [0.0022, 0.0037], from a baseline of 0.633. It adds 117 ms [106, 128] to the mean within-history P95 and 1.242 failed rounds [1.194, 1.290] per 36 opportunities. The longest within-epoch unselected run drops from 29 to 8. Neither speed threshold in the [evaluation protocol](registry.md) is met. Proof safety and default selection require separate native evidence.

## Replay

Use Python 3.11+ from this directory. The output path must be fresh to prevent accidental replacement of prior evidence.

```sh
OUT="$(mktemp -d)"
python3 research.py --test
python3 research.py "$OUT/benchmark.json"
python3 sensitivity.py "$OUT/benchmark.json"
```

The first command exercises all 128 binary seat masks for four ABFT schedules and five cycles, then validates 24 disjoint histories. The second produces a summary and compressed per-history records. The third verifies archive identity and direct baselines before writing a separate sensitivity report. Numeric rounding in the tables is for presentation only.

## Native follow-up

All 20 [matched deployment pairs](FOLLOWUP.md) completed on one Mac with two concurrent workers. Across 40 independent local genesis configurations the verifier checked 480 purchases. Intervals below use the paired difference across deployments, adaptive minus stock. Each cell includes twelve sequential purchases and the fault schedule. An end-to-end verified purchase rate includes proof collection and is unsuitable as a network capacity estimate.

| Measure | Stock | Adaptive | Difference with 95% paired interval |
|---|---:|---:|---:|
| Verified purchases per second | 1.103 | 1.054 | −0.049 [−0.172, 0.074] |
| Mean within-deployment P95, seconds | 1.446 | 1.626 | 0.180 [−0.094, 0.454] |
| CPU seconds including startup | 191.77 | 171.17 | −20.60 [−31.10, −10.11] |
| Observed timeout rounds | 7.25 | 19.60 | 12.35 [10.70, 14.00] |

Both policies spent 659,000 test octas per cell. The CPU reduction came with more timeouts. Neither primary performance target was met. The stock profile remains the default. With twelve observations per deployment the nearest-rank P95 and P99 coincide. No public-network, independent-operator or transaction inclusion fairness conclusion follows from these runs.
