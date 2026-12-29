// Copyright (c) 2025 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

// Copyright © A-p-t-o-s Foundation
// SPDX-License-Identifier: Apache-2.0

use anyhow::Result;
use clap::Parser;
use libra2_gas_schedule_updator::{generate_update_proposal, GenArgs};

fn main() -> Result<()> {
    let args = GenArgs::parse();

    generate_update_proposal(&args)
}
