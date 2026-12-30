// Copyright (c) 2025 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

// Copyright © A-p-t-o-s Foundation
// SPDX-License-Identifier: Apache-2.0

use crate::{
    randomness::{decrypt_key_map, script_to_update_consensus_config, verify_dkg_transcript},
    smoke_test_environment::SwarmBuilder,
    utils::{get_current_consensus_config, get_on_chain_resource},
};
use libra2_forge::{Node, Swarm, SwarmExt};
use libra2_logger::{debug, info};
use libra2_types::{
    dkg::DKGState,
    on_chain_config::{ConfigurationResource, OnChainRandomnessConfig},
    randomness::PerBlockRandomness,
};
use std::{sync::Arc, time::Duration};

/// Disable on-chain randomness by only disabling validator transactions.
#[tokio::test]
async fn disable_feature_1() {
    let epoch_duration_secs = 20;

    let (swarm, mut cli, _faucet) = SwarmBuilder::new_local(4)
        .with_num_fullnodes(1)
        .with_libra2()
        .with_init_genesis_config(Arc::new(move |conf| {
            conf.epoch_duration_secs = epoch_duration_secs;
            conf.allow_new_validators = true;

            // Ensure randomness is enabled.
            conf.consensus_config.enable_validator_txns();
            conf.randomness_config_override = Some(OnChainRandomnessConfig::default_enabled());
        }))
        .build_with_cli(0)
        .await;

    let root_addr = swarm.chain_info().root_account().address();
    let root_idx = cli.add_account_with_address_to_cli(swarm.root_key(), root_addr);

    let decrypt_key_map = decrypt_key_map(&swarm);

    let client_endpoint = swarm.validators().nth(1).unwrap().rest_api_endpoint();
    let client = libra2_rest_client::Client::new(client_endpoint.clone());

    swarm
        .wait_for_all_nodes_to_catchup_to_epoch(3, Duration::from_secs(epoch_duration_secs * 2))
        .await
        .expect("Waited too long for epoch 3.");

    info!("Now in epoch 3. Disabling validator transactions.");
    let mut config = get_current_consensus_config(&client).await;
    assert!(config.is_vtxn_enabled());
    config.disable_validator_txns();
    let disable_vtxn_script = script_to_update_consensus_config(&config);
    debug!("disable_vtxn_script={}", disable_vtxn_script);
    let txn_summary = cli
        .run_script(root_idx, disable_vtxn_script.as_str())
        .await
        .expect("Txn execution error.");
    debug!("disabling_vtxn_summary={:?}", txn_summary);

    // Building the governance script may span several epochs on a cold runner.
    // Anchor the transition to the actual transaction, before it reconfigures.
    let prior = txn_summary.version.expect("committed disable transaction") - 1;
    let target = super::get_on_chain_resource_at_version::<ConfigurationResource>(
        &swarm.chain_info().rest_client(),
        prior,
    )
    .await
    .epoch()
        + 1;
    assert!(target >= 4);
    swarm
        .wait_for_all_nodes_to_catchup_to_epoch(
            target,
            Duration::from_secs(epoch_duration_secs * 2),
        )
        .await
        .expect("disable did not reconfigure");

    let dkg_session = get_on_chain_resource::<DKGState>(&client)
        .await
        .last_completed
        .expect("transition requires a completed DKG");
    assert_eq!(target, dkg_session.target_epoch());
    assert!(verify_dkg_transcript(&dkg_session, &decrypt_key_map).is_ok());
    assert!(!get_current_consensus_config(&client)
        .await
        .is_vtxn_enabled());
    let randomness_seed = get_on_chain_resource::<PerBlockRandomness>(&client).await;
    assert!(randomness_seed.seed.is_none());

    swarm
        .wait_for_all_nodes_to_catchup_to_epoch(
            target + 1,
            Duration::from_secs(epoch_duration_secs * 2),
        )
        .await
        .expect("first full epoch without validator transactions");
    let latest = get_on_chain_resource::<DKGState>(&client)
        .await
        .last_completed;
    assert!(latest.map_or(true, |dkg| dkg.target_epoch() == target));
    let randomness_seed = get_on_chain_resource::<PerBlockRandomness>(&client).await;
    assert!(randomness_seed.seed.is_none());
}
