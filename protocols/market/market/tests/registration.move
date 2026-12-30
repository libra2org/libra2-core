#[test_only]
module institution::registration_evidence {
    use std::features;
    use libra2_framework::libra2_coin::{Self, Libra2Coin};
    use libra2_framework::account;
    use libra2_framework::coin;

    fun observe(framework: &signer, paired: bool) {
        let (burn,mint) = libra2_coin::initialize_for_test(framework);
        let flags=vector[features::get_new_accounts_default_to_fa_apt_store_feature(),features::get_new_accounts_default_to_fa_store_feature()];
        if(paired) features::change_feature_flags_for_testing(framework,flags,vector[])
        else features::change_feature_flags_for_testing(framework,vector[],flags);
        let a=account::create_account_for_test(@0xa1);
        let before=account::get_guid_next_creation_num(@0xa1);
        assert!(coin::is_account_registered<Libra2Coin>(@0xa1)==paired,1);
        coin::register<Libra2Coin>(&a);
        assert!(account::get_guid_next_creation_num(@0xa1)==before+if (paired) 0 else 2,2);
        coin::register<Libra2Coin>(&a);
        assert!(coin::is_account_registered<Libra2Coin>(@0xa1),3);
        assert!(account::get_guid_next_creation_num(@0xa1)==before+if (paired) 0 else 2,4);
        coin::deposit(@0xa1,coin::mint(77,&mint));
        assert!(coin::balance<Libra2Coin>(@0xa1)==77,5);
        coin::destroy_burn_cap(burn);
        coin::destroy_mint_cap(mint);
    }
    #[test(framework=@0x1)]
    fun legacy_register_adds_two_guids(framework:&signer) {observe(framework,false)}
    #[test(framework=@0x1)]
    fun paired_registration_no_new_guids(framework:&signer) {observe(framework,true)}
}
