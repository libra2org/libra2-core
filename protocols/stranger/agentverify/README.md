# Offline RC.2 payment verifier

The Go reader accepts binary workshop proofs and an independently supplied expectation. It uses the Go standard library for SHA-3, SHA-256 and Ed25519, and the same small blst binding as the Python reader for BLS. It needs no node, JSON transaction service or Rust verdict. The parsers are separate implementations. They share the same trust anchor and BLS dependency.

Build in this directory using Go 1.25 or later, cgo and a trusted local blst 0.3.16 build. Point BLST_HEADERS at the directory containing blst.h and BLST_ARCHIVE at the matching static library.

~~~sh
export CGO_ENABLED=1 GOPROXY=off GOWORK=off
export CGO_CFLAGS="-I$BLST_HEADERS"
export CGO_LDFLAGS="$BLST_ARCHIVE"
go test ./...
go build -trimpath -o /tmp/receipt-reader ./cmd/receipt
/tmp/receipt-reader PROOF.bcs EXPECTED.json
~~~

Set ALINK_RECEIPTS during the tests to a private directory of paired HASH.bcs and HASH.json fixtures. The test fixtures use minVersion equal to the actual paid version. Missing private evidence skips the export test. Do not publish keys or participant records.

Supply the local charter, pin, publisher, waypoint, payer, seller, job id, terms, service, inputs a and b, net amount after the fixed 10,000 fee, transaction hash and minVersion. Use lowercase bare hex for 32-byte fields. The waypoint begins with 0 followed by a colon and its digest. See [the proof format](../packet/PROOFS.md). The reader validates the precise signed consume call, the fee statement and events, the successful job write and the full path to the pinned committee. It also requires a canonical genesis record with zero round, block ID and consensus hash, empty bitmap and no signature.

## Using evidence before a purchase

Set ALINK_EXPORT_RECEIPTS=1 only on a private test run to opt into the local file transport. A reference buyer atomically deposits JOB.bcs in a deployment-specific spool after native consumption. The first 32 bytes are a transaction hash locator. The remainder is the unmodified receipt. The buyer receives write access, the outsider receives read access through ALINK_RECEIPT_DIR. The spool contains private commercial data. It is a local harness feature, outside the wire protocol.

A receiving agent must match its own saved offer and trusted introduction. Treat the locator as untrusted, verify the transaction hash from the signed bytes, and deduplicate using the job ID. Fetching two copies of one proof cannot create two payments. For a single-purchase mandate that starts at zero, limit spending to the lesser of certified sales proceeds and available credit. Recheck the same limits inside the signing process. Rebuild the proof cache after restart. Missing evidence, mismatch, and unsupported formats provide zero additional spending capacity.

A single proof cannot rule out later debits or certify the current balance. Native escrow independently checks available funds. Multi-purchase wallets also need a debit ledger and duplicate protection. No unaffiliated implementation, independent key custody or hardware attestation follows from these tests.
