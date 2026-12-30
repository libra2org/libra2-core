# Genesis XVII • The division of intelligence

Private chain 4 experiment for a factory producing a cutting witness and a feasible
machine calendar. There are no public endpoints, real assets or physical actuators.
[spec.json](spec.json) describes ALink 0.9.0 and [prereg.json](prereg.json) fixes
the samples, units and contrasts. These formats are experimental.

## Architecture and trust

* AgentMesh 1.0 binds nineteen named roles to immutable addresses, a deployment pin
  and a charter. Discovery queries admitted peers over pinned mutual TLS. The
  network, roster and quote opportunities are provisioned. Endpoint discovery
  cannot admit a signer. Capabilities describe an offer, never an authorization.
* AgentExchange 4.0 asks planners and specialists for a plan, quantity, counter,
  scope, expiry and fee. Choose the lowest feasible cutting quote. Supplier price
  preferences rotate by pair to exercise languages. The finite paired design
  preassigns demand opportunities and backups. The buyer generates complementary
  lengths and machine times locally. This is a controlled demand experiment.
* AgentWallet 8.0 separates TLS, envelope and economic keys. A service with its
  own home runs the appropriate Rust, Python or TypeScript signer with an action
  allowlist. Persist ambiguous writes, recover by sender, sequence and hash.
  The Rust proof reader checks ledger and resource evidence against the deployment
  committee. REST alone can delay progress. It cannot certify a payment.
* AgentOps 2.0 meters the watcher (54,000) and rescue service (45,000) per
  accepted ticket. The challenged ticket earns an additional 15,000 for recovery.
  Reimbursement is bounded at 10,000 each for inspection and standby once per
  wave, checked against receipts offline. The director attests these figures.
  Move enforces caps, not actual machine cost. Uptime beyond the probes, truth
  of private costs and economic independence require separate evidence.
* AgentVerify 3.0 independently checks the material and calendar witness. An
  inconsistent score freezes ticket one. A peer correction and recovery vote
  must agree before it can pay. Move checks commitments, equality, role, masks
  and limits. It does not solve the factory problem or detect collusion.
  Cold Python reconstruction uses authenticated writes and a separate geometric
  and scheduling checker. It assumes trusted bootstrap pins and local binaries.

## Agreement and authority

The budget is in test octas. Each deployment has one Market resource, one active
wave and up to sixteen concurrently payable tickets. In the first production wave
two buyers fund separate shares. Subsequent paired waves use a single buyer.
The director backs the wave against sales while protecting 3,200,000 cash and
a 240,000 claim. Capacity and material reservations can arrive in either order.
Cutting consumes one length unit per piece plus its useful length. Offcuts
remain accounted for and are not restored by replacing a scheduler. A calendar
respects release, precedence, grade transitions, eligibility, downtime and due
dates. Search branches exhaustively for up to two parts. Larger waves use a
bounded heuristic. The receipt binds the graph, allocation and calendar.

The vault archives before verification. Each buyer consumes only an eligible
mask. Any stale, duplicate, contested or unconsumed bit rejects the entire release.
A replacement relay may submit another eligible subset. The contract pays fixed
recipients only. The gas account, scheduler replacement allowance and issuer
surplus are distinct from escrow. Inspect the distribution in
[settle](market/sources/mesh.move). Cancellation is limited to uncommitted or
expired reversible work. A missing indispensable quorum after cutting can strand
work. Shared revisions serialize writes and couple wave lifetimes. There is no
unrestricted parallelism or autonomous membership change. Intelligence,
replication, profit and possession of a message confer no additional rights.

## Reproduce

Use macOS, local loopback, the Genesis XVI native prerequisites and matched
libra2-python-sdk (with .venv) and libra2-ts-sdk siblings. Install Node 22.16,
the pinned offline Rust dependencies, Python 3.12 with PyNaCl and cryptography,
and the local models configured by protocols/exchange/skills.py. Set ALINK_PY,
NODE, CARGO_TARGET_DIR and ROOT to absolute paths. Set V to a new absolute
private directory outside source and R to a new child of V/runs. Never reuse a
previous release directory. Run from core with no external credentials.

    export V="$(mktemp -d /tmp/mesh.XXXXXX | xargs realpath)"
    export R="$V/runs/local"
    ./genesis v170-all

The composite invokes doctor, build (including conformance), baseline (a **new**
XVI network), three division campaigns, proof reconstruction, projections,
intelligence, economics, observatory and checksums. Division starts seven local
validators, creates throwaway keys, kills only owned children in the fault drill
and stops its network. It appends one completed deployment per call. A failed
attempt retains a separate directory. Inspect the failure before retrying.
Never share V/private or any participant home. Sandbox policies are for local
testing, not isolation against the machine administrator.

Read a completed study with v170-audit, v170-mesh, v170-capabilities,
v170-production, v170-negotiation, v170-treasury, v170-compensation,
v170-challenge, v170-batch, v170-recovery, v170-interoperability, v170-consensus,
v170-performance and v170-break-even. Audit creates a missing reconstruction
only for an unsealed run. v170-checksums creates the first manifest and verifies
an existing one. Open R/observatory.html offline. Measured timings include
polling. Replication is a three-file crash-only receipt replay on the same host.
The seven economic alternatives are matched simulations, not live services.

## Implement a specialist

Implement the registry and method triples in spec.json. Use vectors.json with
specialist.rs or the Python and TypeScript mesh specialist examples in the SDKs.
Inputs are available ticket capacity, tickets, bar cost, readiness, risk, total ceiling,
expiry and current time. Refuse expired, underfunded or infeasible work.
These examples are pure quote functions. For transport, reference.mjs sends a
request from an admitted channel home, for example
`node reference.mjs mill capability.publish '{"cycle":1}'`. Send only to a
preconfigured peer. Preserve request bytes on retry. Check both TLS fingerprint
and signed reply binding before using a quote. The signing interface is separate.

Use `$ALINK_PY protocols/mesh/deploy.py package` once to export source
and a topology template to V/specialist-package. In a provisioned operator home
run deploy.py with qualify, start, health, status, recover or export ABSOLUTE_PATH.
The campaign builds the example operator.json, deployment, private mandate,
channel material, export directory and proof paths. An independent operator must
provision its own keys, node and role separately and authorize every private host.
Recover only after the old process stops. Stop with SIGTERM, preserve pending
receipts, rotate compromised identities out of band and withhold disputed funds.
Exported transcripts require privacy review. Qualification reports shared
failure domains even when seven validator processes are active. No independent
administration, hardware attestation or deployment approval is implied.
