// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

//! Disposable unprofiled network. Never move this test key into the closed market.
use super::*;
use genesis_v2::digest;
use libra2_crypto::hash::CryptoHash;
use libra2_types::account_config::libra2_test_root_address;
const COIN: &str = "0x1::libra2_coin::Libra2Coin";
struct ChildGuard(Child);
impl Drop for ChildGuard {
    fn drop(&mut self) {
        let _ = self.0.kill();
        let _ = self.0.wait();
    }
}
pub(super) fn run(public: &Path, private: &Path) -> Result<()> {
    fs::create_dir(public)?;
    fs::create_dir(private)?;
    let bundle = head_release_bundle();
    let (key, genesis, pin, configs) = Builder::new(private, bundle.clone())?
        .with_num_validators(NonZeroUsize::new(4).unwrap())
        .with_loopback()
        .build(rand::rngs::OsRng)?;
    let config = configs[0].config.override_config();
    let backup = config.storage.backup_service_address;
    let mut guards = Vec::new();
    for i in 0..4 {
        let folder = private.join(i.to_string());
        let node = std::env::current_exe()?.with_file_name("libra2-node");
        let log = File::create(folder.join("node.log"))?;
        guards.push(ChildGuard(
            Command::new(node)
                .current_dir(&folder)
                .args(["-f", "node.yaml"])
                .stdin(Stdio::null())
                .stdout(log.try_clone()?)
                .stderr(log)
                .spawn()?,
        ));
    }
    let rt = Runtime::new()?;
    let client = Client::new(format!("http://{}", config.api.address).parse()?);
    let start = Instant::now();
    while !rt
        .block_on(client.get_ledger_information())
        .is_ok_and(|v| v.inner().version > 2)
    {
        ensure!(
            start.elapsed() < Duration::from_secs(90) && guards[0].0.try_wait()?.is_none(),
            "startup"
        );
        std::thread::sleep(Duration::from_millis(250));
    }
    let remote = rt.block_on(client.get_transaction_by_version_bcs(0))?;
    let chain = remote.state().chain_id;
    let TransactionData::OnChain(g) = remote.into_inner() else {
        bail!("genesis")
    };
    let (gp, gl) = commit::certificate(backup, 0)?;
    pin.verify(gl.ledger_info())?;
    ensure!(
        gp.transaction_info().transaction_hash() == g.transaction.hash(),
        "genesis proof"
    );
    let matches = |network: u8, hash: [u8; 32], module: &[u8]| {
        network == ChainId::test().id()
            && hash == digest(&genesis)
            && bundle.code().contains(&module)
    };
    for name in ["libra2_account", "libra2_coin"] {
        let module = rt
            .block_on(client.get_account_module(AccountAddress::ONE, name))?
            .into_inner()
            .try_parse_abi()?;
        let code = module.bytecode.inner();
        ensure!(
            matches(chain, digest(&g.transaction), code),
            "trust mismatch"
        );
        ensure!(
            !matches(chain + 1, digest(&g.transaction), code)
                && !matches(chain, [1; 32], code)
                && !matches(chain, digest(&g.transaction), &[]),
            "negative trust fixture"
        );
        let abi = serde_json::to_value(module.abi.context("ABI")?)?;
        ensure!(abi["name"] == name, "module");
        if name == "libra2_account" {
            ensure!(
                abi["exposed_functions"]
                    .as_array()
                    .context("functions")?
                    .iter()
                    .any(|f| f["name"] == "transfer"
                        && f["is_entry"] == true
                        && f["params"] == serde_json::json!(["&signer", "address", "u64"])),
                "transfer ABI"
            );
        } else {
            ensure!(
                abi["structs"]
                    .as_array()
                    .context("structs")?
                    .iter()
                    .any(|s| s["name"] == "Libra2Coin"),
                "asset"
            );
        }
        fs::write(
            public.join(format!("{name}.json")),
            serde_json::to_vec_pretty(&abi)?,
        )?;
    }
    let root = libra2_test_root_address();
    let sender_key = KeyGen::from_os_rng().generate_ed25519_private_key();
    let sender = from_public_key(&sender_key.public_key());
    let receiver_key = KeyGen::from_os_rng().generate_ed25519_private_key();
    let receiver = from_public_key(&receiver_key.public_key());
    // Compiled from tests/paired-transfer/sources/pay.move. The CLI check
    // compares these fixed bytes with the committed two-signer transaction.
    const PAIRED_TRANSFER: &str = "a11ceb0b0700000a0601000403040c0510100720370857401097011f0102010400030203000101050401000102060c060c0001060c010503060c0503083c53454c463e5f3003706179067369676e65720a616464726573735f6f660e6c69627261325f6163636f756e74087472616e73666572ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff000000000000000000000000000000000000000000000000000000000000000114636f6d70696c6174696f6e5f6d65746164617461090003322e3003322e31000001060b000b011100060900000000000000110102";
    let mut prev: Option<[u64; 3]> = None;
    for (i, (src, dest, value)) in [
        (root, sender, 50_000_000u64),
        (sender, receiver, 9),
        (sender, receiver, 9),
        (sender, receiver, 9),
    ]
    .into_iter()
    .enumerate()
    {
        let seq = rt
            .block_on(client.get_account(src))?
            .inner()
            .sequence_number;
        let raw = RawTransaction::new_entry_function(
            src,
            seq,
            EntryFunction::new(
                ModuleId::new(AccountAddress::ONE, Identifier::new("libra2_account")?),
                Identifier::new("transfer")?,
                vec![],
                vec![dest.to_vec(), value.to_le_bytes().to_vec()],
            ),
            200000,
            100,
            SystemTime::now().duration_since(UNIX_EPOCH)?.as_secs() + 120,
            ChainId::test(),
        );
        let signed = match i {
            0 => raw.sign(&key, key.public_key())?,
            1 => raw.sign(&sender_key, sender_key.public_key())?,
            2 => raw.sign_fee_payer(&sender_key, vec![], vec![], root, &key)?,
            _ => RawTransaction::new_script(
                sender,
                seq,
                libra2_types::transaction::Script::new(
                    hex::decode(PAIRED_TRANSFER)?,
                    vec![],
                    vec![],
                ),
                200000,
                100,
                SystemTime::now().duration_since(UNIX_EPOCH)?.as_secs() + 120,
                ChainId::test(),
            )
            .sign_multi_agent(&sender_key, vec![receiver], vec![&receiver_key])?,
        }
        .into_inner();
        signed.verify_signature()?;
        fs::write(
            public.join(format!("signed-{i}.bcs")),
            bcs::to_bytes(&signed)?,
        )?;
        let r = rt
            .block_on(client.submit_and_wait_bcs(&signed))?
            .into_inner();
        let cert = commit::certificate(backup, r.version)?;
        let first = commit::certificate(backup, 1)?.1;
        commit::verify_chain(pin, &gl, &first, &cert.1)?;
        ensure!(
            cert.0.transaction_info() == &r.info
                && r.info.transaction_hash() == signed.committed_hash()
                && r.info.status() == &ExecutionStatus::Success
                && r.info.state_change_hash() == r.changes.hash(),
            "receipt"
        );
        let balance = |addr| -> Result<u64> {
            Ok(rt
                .block_on(client.view_account_balance_bcs_impl(addr, COIN, Some(r.version)))?
                .into_inner())
        };
        let state = [
            balance(root)?,
            balance(sender)?,
            if i > 0 { balance(receiver)? } else { 0 },
        ];
        if let Some([payer, buyer, seller]) = prev {
            let fee = r.info.gas_used() * 100;
            ensure!(
                state
                    == [
                        payer - if i == 2 { fee } else { 0 },
                        buyer - 9 - if i != 2 { fee } else { 0 },
                        seller + 9
                    ],
                "delta"
            );
            ensure!(
                rt.block_on(client.submit_bcs(&signed)).is_err(),
                "stale sequence"
            );
        }
        println!(
            "step={i} version={} balances={state:?} gas={} signatures verified",
            r.version,
            r.info.gas_used()
        );
        prev = Some(state);
        fs::write(
            public.join(format!("receipt-{i}.bcs")),
            bcs::to_bytes(&(&gl, first, cert, &r))?,
        )?;
    }
    println!(
        "chain={chain} waypoint={pin} digest={} asset={COIN} negative client trust checks passed",
        hex::encode(digest(&genesis))
    );
    Ok(())
}
