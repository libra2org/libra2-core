
<a id="0x1_genesis_v2"></a>

# Module `0x1::genesis_v2`

Closed parity network. The VM authenticates the entire typed transition and
compares all six arguments against its computed result before Move execution.


-  [Resource `Profile`](#0x1_genesis_v2_Profile)
-  [Resource `Committee`](#0x1_genesis_v2_Committee)
-  [Resource `Factory`](#0x1_genesis_v2_Factory)
-  [Resource `Agents`](#0x1_genesis_v2_Agents)
-  [Function `enable_factory`](#0x1_genesis_v2_enable_factory)
-  [Function `enable_production`](#0x1_genesis_v2_enable_production)
-  [Function `enable_operators`](#0x1_genesis_v2_enable_operators)
-  [Function `register_agents`](#0x1_genesis_v2_register_agents)
-  [Function `initialize`](#0x1_genesis_v2_initialize)
-  [Function `voting_power`](#0x1_genesis_v2_voting_power)
-  [Function `step`](#0x1_genesis_v2_step)


<pre><code><b>use</b> <a href="chain_status.md#0x1_chain_status">0x1::chain_status</a>;
<b>use</b> <a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer">0x1::signer</a>;
<b>use</b> <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">0x1::vector</a>;
</code></pre>



<a id="0x1_genesis_v2_Profile"></a>

## Resource `Profile`



<pre><code><b>struct</b> <a href="genesis_v2.md#0x1_genesis_v2_Profile">Profile</a> <b>has</b> key
</code></pre>



<details>
<summary>Fields</summary>


<dl>
<dt>
<code>relay: <b>address</b></code>
</dt>
<dd>

</dd>
<dt>
<code>rev: u64</code>
</dt>
<dd>

</dd>
<dt>
<code>raw: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;</code>
</dt>
<dd>

</dd>
<dt>
<code>cash: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u64&gt;</code>
</dt>
<dd>

</dd>
<dt>
<code>retained: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u64&gt;</code>
</dt>
<dd>

</dd>
<dt>
<code>escrow: u64</code>
</dt>
<dd>

</dd>
</dl>


</details>

<a id="0x1_genesis_v2_Committee"></a>

## Resource `Committee`



<pre><code><b>struct</b> <a href="genesis_v2.md#0x1_genesis_v2_Committee">Committee</a> <b>has</b> key
</code></pre>



<details>
<summary>Fields</summary>


<dl>
<dt>
<code>power: u64</code>
</dt>
<dd>

</dd>
</dl>


</details>

<a id="0x1_genesis_v2_Factory"></a>

## Resource `Factory`

Only genesis can opt a deployment into variable prices.


<pre><code><b>struct</b> <a href="genesis_v2.md#0x1_genesis_v2_Factory">Factory</a> <b>has</b> key
</code></pre>



<details>
<summary>Fields</summary>


<dl>
<dt>
<code>ceiling: u64</code>
</dt>
<dd>

</dd>
</dl>


</details>

<a id="0x1_genesis_v2_Agents"></a>

## Resource `Agents`



<pre><code><b>struct</b> <a href="genesis_v2.md#0x1_genesis_v2_Agents">Agents</a> <b>has</b> key
</code></pre>



<details>
<summary>Fields</summary>


<dl>
<dt>
<code>senders: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;<b>address</b>&gt;</code>
</dt>
<dd>

</dd>
</dl>


</details>

<a id="0x1_genesis_v2_enable_factory"></a>

## Function `enable_factory`



<pre><code><b>fun</b> <a href="genesis_v2.md#0x1_genesis_v2_enable_factory">enable_factory</a>(framework: &<a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer">signer</a>)
</code></pre>



<details>
<summary>Implementation</summary>


<pre><code><b>fun</b> <a href="genesis_v2.md#0x1_genesis_v2_enable_factory">enable_factory</a>(framework: &<a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer">signer</a>) {
    <a href="chain_status.md#0x1_chain_status_assert_genesis">chain_status::assert_genesis</a>();
    <b>assert</b>!(<a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer_address_of">signer::address_of</a>(framework) == @libra2_framework, 9);
    <b>move_to</b>(framework, <a href="genesis_v2.md#0x1_genesis_v2_Factory">Factory</a> { ceiling: 12 });
}
</code></pre>



</details>

<a id="0x1_genesis_v2_enable_production"></a>

## Function `enable_production`

Three buyers, each reserving at most one cut and five finishing units.


<pre><code><b>fun</b> <a href="genesis_v2.md#0x1_genesis_v2_enable_production">enable_production</a>(framework: &<a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer">signer</a>)
</code></pre>



<details>
<summary>Implementation</summary>


<pre><code><b>fun</b> <a href="genesis_v2.md#0x1_genesis_v2_enable_production">enable_production</a>(framework: &<a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer">signer</a>) {
    <a href="chain_status.md#0x1_chain_status_assert_genesis">chain_status::assert_genesis</a>();
    <b>assert</b>!(<a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer_address_of">signer::address_of</a>(framework) == @libra2_framework, 9);
    <b>move_to</b>(framework, <a href="genesis_v2.md#0x1_genesis_v2_Factory">Factory</a> { ceiling: 18 });
}
</code></pre>



</details>

<a id="0x1_genesis_v2_enable_operators"></a>

## Function `enable_operators`

Escrow for all simultaneously outstanding 050 agreements shares one closed supply.


<pre><code><b>fun</b> <a href="genesis_v2.md#0x1_genesis_v2_enable_operators">enable_operators</a>(framework: &<a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer">signer</a>)
</code></pre>



<details>
<summary>Implementation</summary>


<pre><code><b>fun</b> <a href="genesis_v2.md#0x1_genesis_v2_enable_operators">enable_operators</a>(framework: &<a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer">signer</a>) {
    <a href="chain_status.md#0x1_chain_status_assert_genesis">chain_status::assert_genesis</a>();
    <b>assert</b>!(<a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer_address_of">signer::address_of</a>(framework) == @libra2_framework, 9);
    <b>move_to</b>(framework, <a href="genesis_v2.md#0x1_genesis_v2_Factory">Factory</a> { ceiling: 300 });
}
</code></pre>



</details>

<a id="0x1_genesis_v2_register_agents"></a>

## Function `register_agents`



<pre><code><b>fun</b> <a href="genesis_v2.md#0x1_genesis_v2_register_agents">register_agents</a>(framework: &<a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer">signer</a>, senders: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;<b>address</b>&gt;)
</code></pre>



<details>
<summary>Implementation</summary>


<pre><code><b>fun</b> <a href="genesis_v2.md#0x1_genesis_v2_register_agents">register_agents</a>(framework: &<a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer">signer</a>, senders: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;<b>address</b>&gt;) {
    <a href="chain_status.md#0x1_chain_status_assert_genesis">chain_status::assert_genesis</a>();
    <b>assert</b>!(<a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer_address_of">signer::address_of</a>(framework) == @libra2_framework && <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector_length">vector::length</a>(&senders) == 3, 8);
    <b>move_to</b>(framework, <a href="genesis_v2.md#0x1_genesis_v2_Agents">Agents</a> { senders });
}
</code></pre>



</details>

<a id="0x1_genesis_v2_initialize"></a>

## Function `initialize`



<pre><code><b>fun</b> <a href="genesis_v2.md#0x1_genesis_v2_initialize">initialize</a>(framework: &<a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer">signer</a>, relay: <b>address</b>, raw: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;, power: u64)
</code></pre>



<details>
<summary>Implementation</summary>


<pre><code><b>fun</b> <a href="genesis_v2.md#0x1_genesis_v2_initialize">initialize</a>(framework: &<a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer">signer</a>, relay: <b>address</b>, raw: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;, power: u64) {
    <a href="chain_status.md#0x1_chain_status_assert_genesis">chain_status::assert_genesis</a>();
    <b>assert</b>!(<a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer_address_of">signer::address_of</a>(framework) == @libra2_framework && power &gt; 0, 1);
    <b>move_to</b>(framework, <a href="genesis_v2.md#0x1_genesis_v2_Committee">Committee</a> { power });
    <b>move_to</b>(framework, <a href="genesis_v2.md#0x1_genesis_v2_Profile">Profile</a> {
        relay, rev: 0, raw, cash: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>[300,0,0], retained: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>[0,0,0], escrow: 0
    });
}
</code></pre>



</details>

<a id="0x1_genesis_v2_voting_power"></a>

## Function `voting_power`



<pre><code><b>public</b> <b>fun</b> <a href="genesis_v2.md#0x1_genesis_v2_voting_power">voting_power</a>(normal: u64): u64
</code></pre>



<details>
<summary>Implementation</summary>


<pre><code><b>public</b> <b>fun</b> <a href="genesis_v2.md#0x1_genesis_v2_voting_power">voting_power</a>(normal: u64): u64 <b>acquires</b> <a href="genesis_v2.md#0x1_genesis_v2_Committee">Committee</a> {
    <b>if</b> (<b>exists</b>&lt;<a href="genesis_v2.md#0x1_genesis_v2_Committee">Committee</a>&gt;(@libra2_framework)) {
        <b>borrow_global</b>&lt;<a href="genesis_v2.md#0x1_genesis_v2_Committee">Committee</a>&gt;(@libra2_framework).power
    } <b>else</b> normal
}
</code></pre>



</details>

<a id="0x1_genesis_v2_step"></a>

## Function `step`



<pre><code><b>public</b> entry <b>fun</b> <a href="genesis_v2.md#0x1_genesis_v2_step">step</a>(relay: &<a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer">signer</a>, rev: u64, request: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;, raw: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;, cash: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u64&gt;, retained: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u64&gt;, escrow: u64)
</code></pre>



<details>
<summary>Implementation</summary>


<pre><code><b>public</b> entry <b>fun</b> <a href="genesis_v2.md#0x1_genesis_v2_step">step</a>(
    relay: &<a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer">signer</a>, rev: u64, request: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;, raw: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u8&gt;,
    cash: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u64&gt;, retained: <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector">vector</a>&lt;u64&gt;, escrow: u64
) <b>acquires</b> <a href="genesis_v2.md#0x1_genesis_v2_Profile">Profile</a>, <a href="genesis_v2.md#0x1_genesis_v2_Agents">Agents</a>, <a href="genesis_v2.md#0x1_genesis_v2_Factory">Factory</a> {
    <b>let</b> book = <b>borrow_global_mut</b>&lt;<a href="genesis_v2.md#0x1_genesis_v2_Profile">Profile</a>&gt;(@libra2_framework);
    <b>let</b> sender = <a href="../../libra2-stdlib/../move-stdlib/doc/signer.md#0x1_signer_address_of">signer::address_of</a>(relay);
    <b>let</b> permitted = <b>if</b> (<b>exists</b>&lt;<a href="genesis_v2.md#0x1_genesis_v2_Agents">Agents</a>&gt;(@libra2_framework)) {
        <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector_contains">vector::contains</a>(&<b>borrow_global</b>&lt;<a href="genesis_v2.md#0x1_genesis_v2_Agents">Agents</a>&gt;(@libra2_framework).senders, &sender)
    } <b>else</b> sender == book.relay;
    <b>assert</b>!(permitted && rev == book.rev + 1, 2);
    <b>assert</b>!(rev &lt;= 8192 && <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector_length">vector::length</a>(&request) &lt;= 4090 && <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector_length">vector::length</a>(&raw) &lt;= 16384, 3);
    <b>let</b> n = <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector_length">vector::length</a>(&cash);
    <b>let</b> <b>old</b> = <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector_length">vector::length</a>(&book.cash);
    <b>assert</b>!(<b>old</b> &lt;= n && n &lt;= <b>old</b> + 1 && n &lt;= 12 && n == <a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector_length">vector::length</a>(&retained), 4);
    <b>if</b> (<b>exists</b>&lt;<a href="genesis_v2.md#0x1_genesis_v2_Factory">Factory</a>&gt;(@libra2_framework)) {
        <b>assert</b>!(escrow &lt;= <b>borrow_global</b>&lt;<a href="genesis_v2.md#0x1_genesis_v2_Factory">Factory</a>&gt;(@libra2_framework).ceiling, 5);
    } <b>else</b> {
        <b>assert</b>!(escrow == 0 || escrow == 9, 5);
    };
    <b>let</b> total = escrow;
    <b>let</b> i = 0;
    <b>while</b> (i &lt; n) {
        <b>let</b> units = *<a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector_borrow">vector::borrow</a>(&cash, i);
        <b>assert</b>!(*<a href="../../libra2-stdlib/../move-stdlib/doc/vector.md#0x1_vector_borrow">vector::borrow</a>(&retained, i) &lt;= units, 6);
        total = total + units;
        i = i + 1;
    };
    <b>assert</b>!(total == 300, 7);
    book.rev = rev;
    book.raw = raw;
    book.cash = cash;
    book.retained = retained;
    book.escrow = escrow;
}
</code></pre>



</details>


[move-book]: https://docs.libra2.org/move/book/SUMMARY
