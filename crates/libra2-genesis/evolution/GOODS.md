# Genesis IX · Production and operator evidence

## Production contract

`goods.plan(rows)` accepts one or two unsigned integer rows in this order.

    demand, customer, width, height, material, deadline, rotation_allowed

Demand IDs fit 16 bits and are unique. Each customer (X = 0, Y = 1) can request one output. Materials are 0 through 15. Each part must fit a 12 × 10 blank, optionally after a quarter turn if the last field is 1. A virtual cutter needs one tick to load or switch blanks and one tick per part. Each deadline is inclusive between ticks 2 and 100. These times apply to the individual job.

For two axis-aligned rectangles, a valid placement separates the two on at least one axis. The solver tests both axes, both orders and each permitted orientation, plus separate sheets. It minimizes sheets then finish time, prefers a larger reusable strip and breaks remaining ties deterministically. This models zero kerf and no surface defects.

`verify(rows, artifact)` checks all cells, material grades, owners, operations and free regions independently of optimization. `consume(rows, artifact, customer)` fills a simulated assembly jig in the requested orientation and returns the owner's component receipt. Invalid inputs raise ValueError. Compact, key-sorted JSON determines internal material commitments. Deployment-bound messages use the separate tagged ledger encoding.

## What the controls measure

The exact-fit example uses fresh blanks for each independent job. A merchant can also satisfy both customers from one blank by returning the first remnant to stock. Across 256 generated pairs the merchant fixes the first placement without seeing the second order. A joint plan may reorder both. The comparison values each delivered part at 12 units, each blank at 5 and each cutter tick at 0.10. Joint coordination costs 0 for central, 0.40 for spot and selective, or 0.15 for standing. The modeled split divides incremental benefit equally in hundredths, with Y receiving the remainder. Both customers must permit sharing and meet their individual minimums. Formation, planning and settlement costs belong to the separate economic study.

`goods_stock.py` replays a hash-linked SQLite stock journal. A started cut cannot be cancelled. Remnants keep their original coordinates and every source cell must be accounted for. A dispute can coexist with an accepted sibling and reuse of a disjoint remnant. This control models eligibility only. Native orders bind entire sheet identifiers and do not reallocate residual rectangles between orders.

## Reproduction

Run the following offline in this directory with R set to the private run directory, using the project Python environment.

    python3 -B goods_test.py
    python3 -B operators.py
    python3 -B goods_projection.py
    python3 -B goods_projection.py --verify
    python3 -B observatory.py

The projection independently checks completed proof histories, signers, cash, escrow, material geometry and consumer receipts. It excludes local-only runs without proof histories. Native inclusion still requires the validator database replay. Retain an independent checkpoint or sealed manifest to detect history replacement. Open the generated observatory.html alongside its evidence files. Exports contain private experimental data. Sealed reports are preserved.

Operator packages are disabled and carry no live credentials. Their isolated Python self-tests require PyNaCl. Transport checks use OpenSSL and in-memory mutual TLS. The optional local Secure Enclave challenge uses the existing Swift probe and a separate Python ecdsa verifier. A successful custody challenge establishes only local use of the disposable key. Independent administration, physical hosts and runtime attestation remain unqualified.
