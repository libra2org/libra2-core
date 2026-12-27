// Isolated four-validator compatibility test only. Both participants must sign.
script {
    use std::signer;
    use libra2_framework::libra2_account;

    fun pay(sender: &signer, recipient: &signer) {
        libra2_account::transfer(sender, signer::address_of(recipient), 9)
    }
}
