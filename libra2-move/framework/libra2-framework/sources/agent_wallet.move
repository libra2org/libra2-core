/// Genesis X disposable-chain native LBT custody. No published constructor, capability
/// export, arbitrary withdrawal, delegation, upgrade, price oracle or model callback.
module libra2_framework::agent_wallet {
    use std::bcs;
    use std::signer;
    use std::vector;
    use libra2_std::ed25519;
    use libra2_std::table::{Self, Table};
    use libra2_framework::chain_status;
    use libra2_framework::coin::{Self, Coin};
    use libra2_framework::libra2_coin::Libra2Coin;
    use libra2_framework::timestamp;

    // Authorizer and gas payer are separate keys. An authenticated relay cannot change
    // even one beneficiary or order field without a new economic signature.
    struct Mandate has key {
        domain: vector<u8>,
        owner: address,
        first: address,
        second: address,
        verifier: address,
        coordinator: address,
        approver: vector<u8>,
        generation: u64,
        state: u8, // 0 active, 1 revoked, 2 retired
    }

    struct Vault has key {
        capital: Coin<Libra2Coin>,
        // Unique per account, across rotations, relays, retries and authorizations.
        spent: Table<vector<u8>, bool>,
        count: u64,
    }

    // BCS layout mirrored by agent-wallet. Domain separation and the account,
    // deployment, version, provider and compensation schedule are all signed.
    struct Permit has copy, drop, store {
        label: vector<u8>,
        charter: vector<u8>,
        deployment: vector<u8>,
        waypoint: vector<u8>,
        owner: address,
        service: u8,
        beneficiary: address,
        amount: u64,
        verifier: address,
        verification: u64,
        coordinator: address,
        coordination: u64,
        max_fee: u64,
        generation: u64,
        expiry: u64,
        id: vector<u8>,
        artifact: vector<u8>,
    }

    // An authenticated *historical write*, even after this resource is overwritten.
    struct Receipt has key, drop {
        permit: Permit,
        approver: vector<u8>,
        cancelled: bool,
        count: u64,
        before: u64,
        after: u64,
        provider_before: u64,
        provider_after: u64,
        verifier_before: u64,
        verifier_after: u64,
        coordinator_before: u64,
        coordinator_after: u64,
    }

    fun initialize(
        framework: &signer, principal: &signer, domain: vector<u8>,
        first: address, second: address, verifier: address, coordinator: address, approver: vector<u8>
    ) {
        chain_status::assert_genesis();
        let owner = signer::address_of(principal);
        assert!(signer::address_of(framework) == @libra2_framework, 1);
        assert!(vector::length(&domain) == 32 && vector::length(&approver) == 32, 2);
        assert!(owner != first && owner != second && owner != verifier && owner != coordinator &&
            first != second && first != verifier && first != coordinator && second != verifier &&
            second != coordinator && verifier != coordinator, 3);
        move_to(framework, Mandate {
            domain, owner, first, second, verifier, coordinator, approver, generation: 1, state: 0
        });
        move_to(framework, Vault {
            capital: coin::withdraw<Libra2Coin>(principal, 10000000000),
            spent: table::new(), count: 0
        });
    }

    /// Only the principal's administration credential can change the signer.
    /// Replacing a planner never invokes this path. Rotation preserves the vault
    /// and spent IDs. Retirement is irreversible. No administrator can raise limits.
    public entry fun administer(
        admin: &signer, domain: vector<u8>, generation: u64, state: u8, approver: vector<u8>
    ) acquires Mandate {
        let m = borrow_global_mut<Mandate>(@libra2_framework);
        assert!(m.owner == signer::address_of(admin) && m.domain == domain, 4);
        assert!(m.generation == generation && m.state != 2 && state <= 2, 5);
        if (state == 0) {
            assert!(approver != m.approver &&
                ed25519::new_validated_public_key_from_bytes(approver).is_some(), 6);
            m.approver = approver;
        } else {
            assert!(vector::is_empty(&approver), 7);
        };
        m.state = state;
        m.generation = generation + 1;
    }

    /// Expired permits can only install a zero-principal tombstone. It is
    /// impossible to prove expiry by silence, a timeout or an untrusted REST 404.
    public entry fun settle(
        relay: &signer, deployment: vector<u8>, waypoint: vector<u8>, service: u8, beneficiary: address,
        amount: u64, generation: u64, expiry: u64, id: vector<u8>, artifact: vector<u8>,
        signature: vector<u8>, cancel: bool
    ) acquires Mandate, Vault, Receipt {
        let m = borrow_global<Mandate>(@libra2_framework);
        let sender = signer::address_of(relay);
        assert!(sender == m.owner || sender == m.first || sender == m.second, 8);
        assert!(m.generation == generation && m.state == 0, 9);
        assert!(vector::length(&id) == 32 && vector::length(&artifact) == 32 &&
            vector::length(&deployment) == 32 && vector::length(&waypoint) == 66, 10);
        assert!(service < 3 && (beneficiary == m.first || beneficiary == m.second), 11);
        assert!(amount > 0 && amount <= 10000000, 12);
        let now = timestamp::now_seconds();
        assert!((cancel && now >= expiry) || (!cancel && now < expiry && expiry <= now + 240), 13);
        let permit = Permit {
            label: b"Libra2/AgentWallet/LBT/4/1", charter: m.domain,
            deployment, waypoint, owner: m.owner, service, beneficiary, amount,
            verifier: m.verifier, verification: 100000, coordinator: m.coordinator, coordination: 50000,
            max_fee: 20000000, generation, expiry, id, artifact
        };
        assert!(ed25519::signature_verify_strict(
            &ed25519::new_signature_from_bytes(signature),
            &ed25519::new_unvalidated_public_key_from_bytes(m.approver),
            bcs::to_bytes(&permit)
        ), 14);
        let vault = borrow_global_mut<Vault>(@libra2_framework);
        assert!(!table::contains(&vault.spent, id), 15);
        table::add(&mut vault.spent, id, cancel);
        vault.count = vault.count + 1;
        let before = coin::value(&vault.capital);
        let provider_before = coin::balance<Libra2Coin>(beneficiary);
        let verifier_before = coin::balance<Libra2Coin>(m.verifier);
        let coordinator_before = coin::balance<Libra2Coin>(m.coordinator);
        if (!cancel) {
            // A hard one-billion-octa reserve. Signer rotation cannot reset it.
            assert!(before >= amount + permit.verification + permit.coordination + 1000000000, 16);
            coin::deposit(beneficiary, coin::extract(&mut vault.capital, amount));
            coin::deposit(m.verifier, coin::extract(&mut vault.capital, permit.verification));
            coin::deposit(m.coordinator, coin::extract(&mut vault.capital, permit.coordination));
        };
        let receipt = Receipt {
            permit, approver: m.approver, cancelled: cancel, count: vault.count,
            before, after: coin::value(&vault.capital),
            provider_before, provider_after: coin::balance<Libra2Coin>(beneficiary),
            verifier_before, verifier_after: coin::balance<Libra2Coin>(m.verifier),
            coordinator_before, coordinator_after: coin::balance<Libra2Coin>(m.coordinator)
        };
        // Store on the authenticated relay's address, including its exact read-back balances.
        if (exists<Receipt>(sender)) {
            *borrow_global_mut<Receipt>(sender) = receipt;
        } else {
            move_to(relay, receipt);
        };
    }
}
