// Copyright (c) 2025 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

// Copyright © A-p-t-o-s Foundation
// SPDX-License-Identifier: Apache-2.0

#[allow(clippy::all)]
pub mod pb;
pub use pb::libra2::*;

#[test]
fn txnstream_prost_defaults() {
    use txnstream::v1::{Empty, TransactionsRequest};
    let _: Empty = Default::default();
    let request = TransactionsRequest::default();
    assert_eq!(request.start_version, 0);
    assert!(!request.include_events);
}
