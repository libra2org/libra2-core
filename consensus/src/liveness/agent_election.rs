// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

//! ABFT V1. Read one *closed* epoch, once. Never sample the moving DB tip
//! or the local telemetry model when deciding which signatures to accept.
use super::proposer_election::ProposerElection;
use anyhow::{ensure, Context, Result};
use libra2_consensus_types::common::{Author, Round};
use libra2_logger::prelude::*;
use libra2_storage_interface::DbReader;
use libra2_types::{
    epoch_change::Verifier, epoch_state::EpochState, on_chain_config::AgentBftMode as Mode,
};

const N: usize = 7;
const HISTORY: usize = 64;
type Sample = [(u32, u32); N];

pub(crate) struct Schedule {
    seats: [Author; N],
    policy: Mode,
    rank: [usize; N],
}

impl Schedule {
    pub fn load(state: &EpochState, policy: Mode, db: &dyn DbReader) -> Result<Self> {
        let seats: [Author; N] = state
            .verifier
            .get_ordered_account_addresses_iter()
            .collect::<Vec<_>>()
            .try_into()
            .map_err(|_| anyhow::anyhow!("seven seats required"))?;
        ensure!(
            state.verifier.quorum_voting_power() == 47
                && seats
                    .iter()
                    .all(|a| state.verifier.get_voting_power(a) == Some(10)),
            "unexpected power"
        );
        let e = state.epoch;
        let mut sample = [(0, 0); N];
        let mut checkpoint = 0;
        let started = std::time::Instant::now();
        // Epoch 1 contains just bootstrap. Empty prior is protocol-defined.
        if e > 2 && policy != Mode::Fixed {
            let proof = db.get_epoch_ending_ledger_infos(e - 2, e)?;
            let [start, end] = proof.ledger_info_with_sigs.as_slice() else {
                anyhow::bail!("incomplete checkpoint")
            };
            let previous = start
                .ledger_info()
                .next_epoch_state()
                .context("previous roster")?;
            ensure!(previous.epoch == e - 1);
            previous.verify(end)?;
            ensure!(
                end.ledger_info().next_epoch_state() == Some(state),
                "checkpoint roster"
            );
            checkpoint = end.ledger_info().version();
            ensure!(
                db.get_accumulator_root_hash(checkpoint)?
                    == end.ledger_info().transaction_accumulator_hash()
            );
            let old: Vec<_> = previous
                .verifier
                .get_ordered_account_addresses_iter()
                .collect();
            let mut next_height = None;
            let mut cursor = checkpoint;
            for offset in 0..HISTORY {
                if cursor <= start.ledger_info().version() {
                    break;
                }
                let (first, last, block) = db.get_block_info_by_version(cursor)?;
                ensure!(
                    last == cursor
                        && first > start.ledger_info().version()
                        && first <= last
                        && block.epoch == e - 1,
                    "incomplete block interval"
                );
                // An index hit alone is not an authenticated event. Bind the
                // full event vector and transaction to this exact closed epoch.
                let witness = db.get_transaction_by_version(first, checkpoint, true)?;
                ensure!(witness.version == first);
                witness.verify(end.ledger_info())?;
                let key = libra2_types::account_config::new_block_event_key();
                let encoded = bcs::to_bytes(&block)?;
                ensure!(
                    witness
                        .events
                        .context("missing events")?
                        .iter()
                        .any(|event| event.event_key() == Some(&key)
                            && event.event_data() == encoded),
                    "block event proof"
                );
                if let Some(height) = next_height {
                    ensure!(block.height.checked_add(1) == Some(height), "history gap");
                }
                next_height = Some(block.height);
                // Recent 16 blocks count twice. The remainder retain a unit vote
                // in the estimator only. No floating point or local time inputs.
                let weight = if policy.factors().0 == 2 && offset < 16 {
                    2
                } else {
                    1
                };
                if let Some(i) = seats.iter().position(|p| *p == block.proposer) {
                    sample[i].0 += weight;
                }
                ensure!(
                    block.failed_proposer_indices.len() <= 1024,
                    "history bounds"
                );
                for index in block.failed_proposer_indices {
                    let author = old.get(usize::try_from(index)?).context("unknown seat")?;
                    if let Some(i) = seats.iter().position(|p| p == author) {
                        sample[i].1 += weight;
                    }
                }
                cursor = first - 1;
            }
        }
        let rank = rank(sample, policy, e);
        info!("ABFT_V1 epoch={} mode={:?} checkpoint={} rank={:?} history={:?} seats={:?} inference_us={}",
              e, policy, checkpoint, rank, sample, seats, started.elapsed().as_micros());
        Ok(Self {
            seats,
            policy,
            rank,
        })
    }
}

// Q16 posterior mean from successes and missed slots with a Beta(1,1)
// prior. At most 80 weighted successes and 81920 weighted misses. Break ties cyclically.
fn rank(sample: Sample, mode: Mode, epoch: u64) -> [usize; N] {
    let mut order = std::array::from_fn(|i| i);
    order.sort_by_key(|&i| {
        let (ok, miss) = sample[i];
        let prior = if mode.factors().0 == 2 { 4 } else { 1 };
        let score = ((ok + prior) << 16) / (ok + miss + 2 * prior);
        let priority = match mode {
            Mode::Fixed => 0,
            Mode::Inverted => score,
            _ => 65536 - score,
        };
        (priority, (i + N - (epoch % N as u64) as usize) % N)
    });
    order
}

fn slot(policy: Mode, rank: &[usize; N], round: Round) -> usize {
    // Two bonus slots per nine rounds. Explore moves one bonus through
    // ranks 3..7. A full permutation between bonuses is mandatory.
    let t = round.saturating_sub(1);
    if policy == Mode::Fixed {
        return rank[(t % N as u64) as usize];
    }
    let period = t / 9;
    let idx = t % 9;
    let pick = match idx {
        7 => 0,
        8 if policy == Mode::Explore || policy.factors().0 == 2 => 2 + (period % 5) as usize,
        8 => 1,
        _ => idx as usize,
    };
    rank[pick]
}

impl ProposerElection for Schedule {
    fn get_valid_proposer(&self, round: Round) -> Author {
        self.seats[slot(self.policy, &self.rank, round)]
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn certified_outcomes_change_proposers_but_not_eligibility() {
        for mode in [
            Mode::Fixed,
            Mode::Adaptive,
            Mode::Explore,
            Mode::Inverted,
            Mode::E2p1c1,
        ] {
            for mask in 0u32..128 {
                let samples = std::array::from_fn(|i| {
                    if mask & (1 << i) == 0 {
                        (64, 0)
                    } else {
                        (0, 65536)
                    }
                });
                let order = rank(samples, mode, u64::MAX);
                let period = if mode == Mode::Fixed { 7 } else { 9 };
                for cycle in 0..10 {
                    let mut count = [0; N];
                    for offset in 1..=period {
                        count[slot(mode, &order, cycle * period + offset)] += 1;
                    }
                    assert!(count.iter().all(|n| (1..=2).contains(n)));
                }
                assert!(slot(mode, &order, u64::MAX) < N);
                if mask != 127 && mode == Mode::Adaptive {
                    assert_eq!(samples[order[0]].1, 0);
                }
            }
        }
    }
}
