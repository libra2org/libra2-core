// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

//! AgentBFT proposer pilot. A validator-local estimate can shorten the
//! Quorum Store poll budget on idle branches. Never use this output for
//! leader selection, proposal validation, safety rules, or vote weight.
//! Standard library only, so this file can also be tested with rustc.

use std::{sync::OnceLock, time::Duration};

static ENABLED: OnceLock<bool> = OnceLock::new();

fn eligible(chain_id: u8, waypoint: &str, requested: Option<&str>) -> bool {
    chain_id == 4 && !waypoint.is_empty() && requested == Some(waypoint)
}

/// Called by node startup with the identity read from the database. Missing
/// configuration keeps the stock controller. No policy change during runtime.
pub fn configure_lab(chain_id: u8, waypoint: &str, requested: Option<&str>) {
    ENABLED.get_or_init(|| eligible(chain_id, waypoint, requested));
}

pub(crate) fn lab_authorized() -> bool {
    ENABLED.get().copied().unwrap_or(false)
}

/// The last eight successful, full-budget observations on idle branches.
/// The Beta(1,1) posterior mean for "empty" is (1 + empty_count) / 10.
/// Only shorten when that estimate reaches 80%. Ignore the censored
/// observations from shorter polls and resample at least every fourth pull.
#[derive(Default)]
pub(crate) struct PollPolicy {
    history: u8,
    samples: u8,
    shortened: u8,
    last_round: u64,
    pending: bool,
}

impl PollPolicy {
    pub(crate) fn configured() -> Option<Self> {
        lab_authorized().then(Self::default)
    }

    pub(crate) fn begin(&mut self, round: u64, budget: Duration, idle: bool) -> Duration {
        // Ignore late requests. Old observations or an interrupted pull
        // cause a cold start. Store no per-transaction or per-sender state.
        if round <= self.last_round {
            return budget;
        }
        if self.pending || round - self.last_round > 64 {
            *self = Self::default();
        }
        self.last_round = round;
        if !idle || !(Duration::from_millis(120)..=Duration::from_secs(1)).contains(&budget) {
            self.history = 0;
            self.samples = 0;
            self.shortened = 0;
            return budget;
        }
        if self.samples == 8 && self.history.count_ones() >= 7 && self.shortened < 3 {
            self.shortened += 1;
            return budget - budget / 4;
        }
        self.shortened = 0;
        self.pending = true;
        budget
    }

    pub(crate) fn finish(&mut self, round: u64, empty: bool) {
        if self.pending && round == self.last_round {
            self.history = (self.history << 1) | u8::from(empty);
            self.samples = (self.samples + 1).min(8);
            self.pending = false;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const STOCK: Duration = Duration::from_millis(300);
    const SHORT: Duration = Duration::from_millis(225);

    fn trained() -> PollPolicy {
        let mut p = PollPolicy::default();
        for round in 1..=8 {
            assert_eq!(p.begin(round, STOCK, true), STOCK);
            p.finish(round, true);
        }
        p
    }

    #[test]
    fn lab_activation_requires_the_testing_chain_and_explicit_permission() {
        for chain in 0..=u8::MAX {
            assert!(!eligible(chain, "pin", None));
            assert!(!eligible(chain, "pin", Some("other")));
            assert!(!eligible(chain, "", Some("")));
            assert_eq!(eligible(chain, "pin", Some("pin")), chain == 4);
        }
    }

    #[test]
    fn warmup_and_periodic_full_budget_probes() {
        let mut p = trained();
        for round in 9..=16 {
            let probe = round % 4 == 0;
            assert_eq!(
                p.begin(round, STOCK, true),
                if probe { STOCK } else { SHORT }
            );
            p.finish(round, false);
        }
        // Two non-empty unbiased probes return the estimate below 80%.
        assert_eq!(p.begin(17, STOCK, true), STOCK);
    }

    #[test]
    fn no_shortening_when_busy_stale_or_outside_the_supported_envelope() {
        for ms in [0, 1, 119, 1001, 3600000] {
            let budget = Duration::from_millis(ms);
            assert_eq!(trained().begin(9, budget, true), budget);
        }
        assert_eq!(trained().begin(9, STOCK, false), STOCK);
        assert_eq!(trained().begin(73, STOCK, true), STOCK);
        assert_eq!(trained().begin(8, STOCK, true), STOCK);
        let mut p = PollPolicy::default();
        for round in 1..=128 {
            assert_eq!(p.begin(round, STOCK, true), STOCK);
            p.finish(round, false);
        }
    }

    #[test]
    fn interrupted_probe_and_stale_completion_do_not_train() {
        let mut p = trained();
        for round in 9..=11 {
            assert_eq!(p.begin(round, STOCK, true), SHORT);
            p.finish(round, true);
        }
        assert_eq!(p.begin(12, STOCK, true), STOCK);
        assert_eq!(p.begin(13, STOCK, true), STOCK);
        p.finish(12, true);
        p.finish(13, false);
        p.finish(13, true);
        assert_eq!((p.samples, p.history), (1, 0));
    }
}
