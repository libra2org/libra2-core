/// Closed parity network. The VM authenticates the entire typed transition and
/// compares all six arguments against its computed result before Move execution.
module libra2_framework::genesis_v2 {
    use std::signer;
    use std::vector;
    use libra2_framework::chain_status;

    struct Profile has key {
        relay: address,
        rev: u64,
        raw: vector<u8>,
        cash: vector<u64>,
        retained: vector<u64>,
        escrow: u64
    }

    struct Committee has key { power: u64 }

    fun initialize(framework: &signer, relay: address, raw: vector<u8>, power: u64) {
        chain_status::assert_genesis();
        assert!(signer::address_of(framework) == @libra2_framework && power > 0, 1);
        move_to(framework, Committee { power });
        move_to(framework, Profile {
            relay, rev: 0, raw, cash: vector[300,0,0], retained: vector[0,0,0], escrow: 0
        });
    }

    public fun voting_power(normal: u64): u64 acquires Committee {
        if (exists<Committee>(@libra2_framework)) {
            borrow_global<Committee>(@libra2_framework).power
        } else normal
    }

    public entry fun step(
        relay: &signer, rev: u64, request: vector<u8>, raw: vector<u8>,
        cash: vector<u64>, retained: vector<u64>, escrow: u64
    ) acquires Profile {
        let book = borrow_global_mut<Profile>(@libra2_framework);
        assert!(signer::address_of(relay) == book.relay && rev == book.rev + 1, 2);
        assert!(rev <= 8192 && vector::length(&request) <= 4090 && vector::length(&raw) <= 16384, 3);
        let n = vector::length(&cash);
        let old = vector::length(&book.cash);
        assert!(old <= n && n <= old + 1 && n <= 12 && n == vector::length(&retained), 4);
        assert!(escrow == 0 || escrow == 9, 5);
        let total = escrow;
        let i = 0;
        while (i < n) {
            let units = *vector::borrow(&cash, i);
            assert!(*vector::borrow(&retained, i) <= units, 6);
            total = total + units;
            i = i + 1;
        };
        assert!(total == 300, 7);
        book.rev = rev;
        book.raw = raw;
        book.cash = cash;
        book.retained = retained;
        book.escrow = escrow;
    }

    #[test(framework = @libra2_framework, agent = @0x123)]
    #[expected_failure(abort_code = 7, location = Self)]
    fun inflation(framework: &signer, agent: &signer) acquires Profile {
        initialize(framework, signer::address_of(agent), x"01", 1);
        step(agent, 1, x"01", x"02", vector[292,0,0], vector[0,0,0], 9);
    }

    #[test(framework = @libra2_framework, agent = @0x123)]
    #[expected_failure(abort_code = 2, location = Self)]
    fun duplicate(framework: &signer, agent: &signer) acquires Profile {
        initialize(framework, signer::address_of(agent), x"01", 1);
        step(agent, 1, x"01", x"02", vector[291,0,0], vector[0,0,0], 9);
        step(agent, 1, x"01", x"02", vector[291,0,0], vector[0,0,0], 9);
    }
}
