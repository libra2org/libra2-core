
<a id="0x1_agent_wallet"></a>

# Module `0x1::agent_wallet`

Genesis X disposable-chain native LBT custody. No published constructor, capability
export, arbitrary withdrawal, delegation, upgrade, price oracle or model callback.


-  [Resource `Mandate`](#0x1_agent_wallet_Mandate)
-  [Resource `Vault`](#0x1_agent_wallet_Vault)
-  [Struct `Permit`](#0x1_agent_wallet_Permit)
-  [Resource `Receipt`](#0x1_agent_wallet_Receipt)
-  [Function `initialize`](#0x1_agent_wallet_initialize)
-  [Function `administer`](#0x1_agent_wallet_administer)
-  [Function `settle`](#0x1_agent_wallet_settle)


<pre><code><b>use</b> <a href="../../libra2-stdlib/../move-stdlib/doc/bcs.md#0x1_bcs">0x1::bcs</a>;
<b>use</b> <a href="chain_status.md#0x1_chain_status">0x1::chain_status</a>;
<b>use</b> <a href="coin.md#0x1_coin">0x1::coin</a>;
<b>use</b> <a href="../../libra2-stdlib/doc/ed25519.md#0x1_ed25519">0x1::ed25519</a>;
<b>use</b> <a href="libra2_coin.md#0x1_libra2_coin">0x1::libra2_coin</a>;
<b>use</b> <a href="../../libra2-stdlib/../move-stdlib/doc/option.md#0x1_option">0x1::option</a>;
<b>use</b> <a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer">0x1::signer</a>;
<b>use</b> <a href="../../libra2-stdlib/doc/table.md#0x1_table">0x1::table</a>;
<b>use</b> <a href="timestamp.md#0x1_timestamp">0x1::timestamp</a>;
<b>use</b> <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">0x1::vector</a>;
</code></pre>



<a id="0x1_agent_wallet_Mandate"></a>

## Resource `Mandate`



<pre><code><b>struct</b> <a href="agent_wallet.md#0x1_agent_wallet_Mandate">Mandate</a> <b>has</b> key
</code></pre>



<details>
<summary>Fields</summary>


<dl>
<dt>
<code>domain: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;</code>
</dt>
<dd>

</dd>
<dt>
<code>owner: <b>address</b></code>
</dt>
<dd>

</dd>
<dt>
<code>first: <b>address</b></code>
</dt>
<dd>

</dd>
<dt>
<code>second: <b>address</b></code>
</dt>
<dd>

</dd>
<dt>
<code>verifier: <b>address</b></code>
</dt>
<dd>

</dd>
<dt>
<code>coordinator: <b>address</b></code>
</dt>
<dd>

</dd>
<dt>
<code>approver: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;</code>
</dt>
<dd>

</dd>
<dt>
<code>generation: u64</code>
</dt>
<dd>

</dd>
<dt>
<code>state: u8</code>
</dt>
<dd>

</dd>
</dl>


</details>

<a id="0x1_agent_wallet_Vault"></a>

## Resource `Vault`



<pre><code><b>struct</b> <a href="agent_wallet.md#0x1_agent_wallet_Vault">Vault</a> <b>has</b> key
</code></pre>



<details>
<summary>Fields</summary>


<dl>
<dt>
<code>capital: <a href="coin.md#0x1_coin_Coin">coin::Coin</a>&lt;<a href="libra2_coin.md#0x1_libra2_coin_Libra2Coin">libra2_coin::Libra2Coin</a>&gt;</code>
</dt>
<dd>

</dd>
<dt>
<code>spent: <a href="../../libra2-stdlib/doc/table.md#0x1_table_Table">table::Table</a>&lt;<a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;, bool&gt;</code>
</dt>
<dd>

</dd>
<dt>
<code>count: u64</code>
</dt>
<dd>

</dd>
</dl>


</details>

<a id="0x1_agent_wallet_Permit"></a>

## Struct `Permit`



<pre><code><b>struct</b> <a href="agent_wallet.md#0x1_agent_wallet_Permit">Permit</a> <b>has</b> <b>copy</b>, drop, store
</code></pre>



<details>
<summary>Fields</summary>


<dl>
<dt>
<code>label: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;</code>
</dt>
<dd>

</dd>
<dt>
<code>charter: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;</code>
</dt>
<dd>

</dd>
<dt>
<code>deployment: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;</code>
</dt>
<dd>

</dd>
<dt>
<code>waypoint: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;</code>
</dt>
<dd>

</dd>
<dt>
<code>owner: <b>address</b></code>
</dt>
<dd>

</dd>
<dt>
<code>service: u8</code>
</dt>
<dd>

</dd>
<dt>
<code>beneficiary: <b>address</b></code>
</dt>
<dd>

</dd>
<dt>
<code>amount: u64</code>
</dt>
<dd>

</dd>
<dt>
<code>verifier: <b>address</b></code>
</dt>
<dd>

</dd>
<dt>
<code>verification: u64</code>
</dt>
<dd>

</dd>
<dt>
<code>coordinator: <b>address</b></code>
</dt>
<dd>

</dd>
<dt>
<code>coordination: u64</code>
</dt>
<dd>

</dd>
<dt>
<code>max_fee: u64</code>
</dt>
<dd>

</dd>
<dt>
<code>generation: u64</code>
</dt>
<dd>

</dd>
<dt>
<code>expiry: u64</code>
</dt>
<dd>

</dd>
<dt>
<code>id: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;</code>
</dt>
<dd>

</dd>
<dt>
<code>artifact: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;</code>
</dt>
<dd>

</dd>
</dl>


</details>

<a id="0x1_agent_wallet_Receipt"></a>

## Resource `Receipt`



<pre><code><b>struct</b> <a href="agent_wallet.md#0x1_agent_wallet_Receipt">Receipt</a> <b>has</b> drop, key
</code></pre>



<details>
<summary>Fields</summary>


<dl>
<dt>
<code>permit: <a href="agent_wallet.md#0x1_agent_wallet_Permit">agent_wallet::Permit</a></code>
</dt>
<dd>

</dd>
<dt>
<code>approver: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;</code>
</dt>
<dd>

</dd>
<dt>
<code>cancelled: bool</code>
</dt>
<dd>

</dd>
<dt>
<code>count: u64</code>
</dt>
<dd>

</dd>
<dt>
<code>before: u64</code>
</dt>
<dd>

</dd>
<dt>
<code>after: u64</code>
</dt>
<dd>

</dd>
<dt>
<code>provider_before: u64</code>
</dt>
<dd>

</dd>
<dt>
<code>provider_after: u64</code>
</dt>
<dd>

</dd>
<dt>
<code>verifier_before: u64</code>
</dt>
<dd>

</dd>
<dt>
<code>verifier_after: u64</code>
</dt>
<dd>

</dd>
<dt>
<code>coordinator_before: u64</code>
</dt>
<dd>

</dd>
<dt>
<code>coordinator_after: u64</code>
</dt>
<dd>

</dd>
</dl>


</details>

<a id="0x1_agent_wallet_initialize"></a>

## Function `initialize`



<pre><code><b>fun</b> <a href="agent_wallet.md#0x1_agent_wallet_initialize">initialize</a>(framework: &<a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer">signer</a>, principal: &<a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer">signer</a>, domain: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;, first: <b>address</b>, second: <b>address</b>, verifier: <b>address</b>, coordinator: <b>address</b>, approver: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;)
</code></pre>



<details>
<summary>Implementation</summary>


<pre><code><b>fun</b> <a href="agent_wallet.md#0x1_agent_wallet_initialize">initialize</a>(
    framework: &<a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer">signer</a>, principal: &<a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer">signer</a>, domain: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;,
    first: <b>address</b>, second: <b>address</b>, verifier: <b>address</b>, coordinator: <b>address</b>, approver: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;
) {
    <a href="chain_status.md#0x1_chain_status_assert_genesis">chain_status::assert_genesis</a>();
    <b>let</b> owner = <a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer_address_of">signer::address_of</a>(principal);
    <b>assert</b>!(<a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer_address_of">signer::address_of</a>(framework) == @libra2_framework, 1);
    <b>assert</b>!(<a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector_length">vector::length</a>(&domain) == 32 && <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector_length">vector::length</a>(&approver) == 32, 2);
    <b>assert</b>!(owner != first && owner != second && owner != verifier && owner != coordinator &&
        first != second && first != verifier && first != coordinator && second != verifier &&
        second != coordinator && verifier != coordinator, 3);
    <b>move_to</b>(framework, <a href="agent_wallet.md#0x1_agent_wallet_Mandate">Mandate</a> {
        domain, owner, first, second, verifier, coordinator, approver, generation: 1, state: 0
    });
    <b>move_to</b>(framework, <a href="agent_wallet.md#0x1_agent_wallet_Vault">Vault</a> {
        capital: <a href="coin.md#0x1_coin_withdraw">coin::withdraw</a>&lt;Libra2Coin&gt;(principal, 10000000000),
        spent: <a href="../../libra2-stdlib/doc/table.md#0x1_table_new">table::new</a>(), count: 0
    });
}
</code></pre>



</details>

<a id="0x1_agent_wallet_administer"></a>

## Function `administer`

Only the principal's administration credential can change the signer.
Replacing a planner never invokes this path. Rotation preserves the vault
and spent IDs. Retirement is irreversible. No administrator can raise limits.


<pre><code><b>public</b> entry <b>fun</b> <a href="agent_wallet.md#0x1_agent_wallet_administer">administer</a>(admin: &<a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer">signer</a>, domain: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;, generation: u64, state: u8, approver: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;)
</code></pre>



<details>
<summary>Implementation</summary>


<pre><code><b>public</b> entry <b>fun</b> <a href="agent_wallet.md#0x1_agent_wallet_administer">administer</a>(
    admin: &<a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer">signer</a>, domain: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;, generation: u64, state: u8, approver: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;
) <b>acquires</b> <a href="agent_wallet.md#0x1_agent_wallet_Mandate">Mandate</a> {
    <b>let</b> m = <b>borrow_global_mut</b>&lt;<a href="agent_wallet.md#0x1_agent_wallet_Mandate">Mandate</a>&gt;(@libra2_framework);
    <b>assert</b>!(m.owner == <a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer_address_of">signer::address_of</a>(admin) && m.domain == domain, 4);
    <b>assert</b>!(m.generation == generation && m.state != 2 && state &lt;= 2, 5);
    <b>if</b> (state == 0) {
        <b>assert</b>!(approver != m.approver &&
            <a href="../../libra2-stdlib/doc/ed25519.md#0x1_ed25519_new_validated_public_key_from_bytes">ed25519::new_validated_public_key_from_bytes</a>(approver).is_some(), 6);
        m.approver = approver;
    } <b>else</b> {
        <b>assert</b>!(<a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector_is_empty">vector::is_empty</a>(&approver), 7);
    };
    m.state = state;
    m.generation = generation + 1;
}
</code></pre>



</details>

<a id="0x1_agent_wallet_settle"></a>

## Function `settle`

Expired permits can only install a zero-principal tombstone. It is
impossible to prove expiry by silence, a timeout or an untrusted REST 404.


<pre><code><b>public</b> entry <b>fun</b> <a href="agent_wallet.md#0x1_agent_wallet_settle">settle</a>(relay: &<a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer">signer</a>, deployment: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;, waypoint: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;, service: u8, beneficiary: <b>address</b>, amount: u64, generation: u64, expiry: u64, id: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;, artifact: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;, signature: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;, cancel: bool)
</code></pre>



<details>
<summary>Implementation</summary>


<pre><code><b>public</b> entry <b>fun</b> <a href="agent_wallet.md#0x1_agent_wallet_settle">settle</a>(
    relay: &<a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer">signer</a>, deployment: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;, waypoint: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;, service: u8, beneficiary: <b>address</b>,
    amount: u64, generation: u64, expiry: u64, id: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;, artifact: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;,
    signature: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;, cancel: bool
) <b>acquires</b> <a href="agent_wallet.md#0x1_agent_wallet_Mandate">Mandate</a>, <a href="agent_wallet.md#0x1_agent_wallet_Vault">Vault</a>, <a href="agent_wallet.md#0x1_agent_wallet_Receipt">Receipt</a> {
    <b>let</b> m = <b>borrow_global</b>&lt;<a href="agent_wallet.md#0x1_agent_wallet_Mandate">Mandate</a>&gt;(@libra2_framework);
    <b>let</b> sender = <a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer_address_of">signer::address_of</a>(relay);
    <b>assert</b>!(sender == m.owner || sender == m.first || sender == m.second, 8);
    <b>assert</b>!(m.generation == generation && m.state == 0, 9);
    <b>assert</b>!(<a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector_length">vector::length</a>(&id) == 32 && <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector_length">vector::length</a>(&artifact) == 32 &&
        <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector_length">vector::length</a>(&deployment) == 32 && <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector_length">vector::length</a>(&waypoint) == 66, 10);
    <b>assert</b>!(service &lt; 3 && (beneficiary == m.first || beneficiary == m.second), 11);
    <b>assert</b>!(amount &gt; 0 && amount &lt;= 10000000, 12);
    <b>let</b> now = <a href="timestamp.md#0x1_timestamp_now_seconds">timestamp::now_seconds</a>();
    <b>assert</b>!((cancel && now &gt;= expiry) || (!cancel && now &lt; expiry && expiry &lt;= now + 240), 13);
    <b>let</b> permit = <a href="agent_wallet.md#0x1_agent_wallet_Permit">Permit</a> {
        label: b"Libra2/AgentWallet/LBT/4/1", charter: m.domain,
        deployment, waypoint, owner: m.owner, service, beneficiary, amount,
        verifier: m.verifier, verification: 100000, coordinator: m.coordinator, coordination: 50000,
        max_fee: 20000000, generation, expiry, id, artifact
    };
    <b>assert</b>!(<a href="../../libra2-stdlib/doc/ed25519.md#0x1_ed25519_signature_verify_strict">ed25519::signature_verify_strict</a>(
        &<a href="../../libra2-stdlib/doc/ed25519.md#0x1_ed25519_new_signature_from_bytes">ed25519::new_signature_from_bytes</a>(signature),
        &<a href="../../libra2-stdlib/doc/ed25519.md#0x1_ed25519_new_unvalidated_public_key_from_bytes">ed25519::new_unvalidated_public_key_from_bytes</a>(m.approver),
        <a href="../../libra2-stdlib/../move-stdlib/doc/bcs.md#0x1_bcs_to_bytes">bcs::to_bytes</a>(&permit)
    ), 14);
    <b>let</b> vault = <b>borrow_global_mut</b>&lt;<a href="agent_wallet.md#0x1_agent_wallet_Vault">Vault</a>&gt;(@libra2_framework);
    <b>assert</b>!(!<a href="../../libra2-stdlib/doc/table.md#0x1_table_contains">table::contains</a>(&vault.spent, id), 15);
    <a href="../../libra2-stdlib/doc/table.md#0x1_table_add">table::add</a>(&<b>mut</b> vault.spent, id, cancel);
    vault.count = vault.count + 1;
    <b>let</b> before = <a href="coin.md#0x1_coin_value">coin::value</a>(&vault.capital);
    <b>let</b> provider_before = <a href="coin.md#0x1_coin_balance">coin::balance</a>&lt;Libra2Coin&gt;(beneficiary);
    <b>let</b> verifier_before = <a href="coin.md#0x1_coin_balance">coin::balance</a>&lt;Libra2Coin&gt;(m.verifier);
    <b>let</b> coordinator_before = <a href="coin.md#0x1_coin_balance">coin::balance</a>&lt;Libra2Coin&gt;(m.coordinator);
    <b>if</b> (!cancel) {
        // A hard one-billion-octa reserve. Signer rotation cannot reset it.
        <b>assert</b>!(before &gt;= amount + permit.verification + permit.coordination + 1000000000, 16);
        <a href="coin.md#0x1_coin_deposit">coin::deposit</a>(beneficiary, <a href="coin.md#0x1_coin_extract">coin::extract</a>(&<b>mut</b> vault.capital, amount));
        <a href="coin.md#0x1_coin_deposit">coin::deposit</a>(m.verifier, <a href="coin.md#0x1_coin_extract">coin::extract</a>(&<b>mut</b> vault.capital, permit.verification));
        <a href="coin.md#0x1_coin_deposit">coin::deposit</a>(m.coordinator, <a href="coin.md#0x1_coin_extract">coin::extract</a>(&<b>mut</b> vault.capital, permit.coordination));
    };
    <b>let</b> receipt = <a href="agent_wallet.md#0x1_agent_wallet_Receipt">Receipt</a> {
        permit, approver: m.approver, cancelled: cancel, count: vault.count,
        before, after: <a href="coin.md#0x1_coin_value">coin::value</a>(&vault.capital),
        provider_before, provider_after: <a href="coin.md#0x1_coin_balance">coin::balance</a>&lt;Libra2Coin&gt;(beneficiary),
        verifier_before, verifier_after: <a href="coin.md#0x1_coin_balance">coin::balance</a>&lt;Libra2Coin&gt;(m.verifier),
        coordinator_before, coordinator_after: <a href="coin.md#0x1_coin_balance">coin::balance</a>&lt;Libra2Coin&gt;(m.coordinator)
    };
    // Store on the authenticated relay's <b>address</b>, including its exact read-back balances.
    <b>if</b> (<b>exists</b>&lt;<a href="agent_wallet.md#0x1_agent_wallet_Receipt">Receipt</a>&gt;(sender)) {
        *<b>borrow_global_mut</b>&lt;<a href="agent_wallet.md#0x1_agent_wallet_Receipt">Receipt</a>&gt;(sender) = receipt;
    } <b>else</b> {
        <b>move_to</b>(relay, receipt);
    };
}
</code></pre>



</details>


[move-book]: https://docs.libra2.org/move/book/SUMMARY
