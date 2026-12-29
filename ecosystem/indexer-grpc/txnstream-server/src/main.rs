// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

use clap::Parser;
use std::net::SocketAddr;

/// Tiny CLI to run the txnstream gRPC server
#[derive(Parser, Debug)]
#[command(name = "txnstream-server")]
struct Args {
    /// Address to bind the gRPC server to, e.g. 127.0.0.1:50052
    #[arg(long, default_value = "127.0.0.1:50052")]
    addr: SocketAddr,

    /// REST endpoint of the local node, used by the server to fetch data
    #[arg(long, default_value = "http://127.0.0.1:8080")]
    rest: String,

    /// Verify version zero against the local REST API and exit.
    #[arg(long)]
    probe: bool,
}

#[tokio::main]
async fn main() -> anyhow::Result<()> {
    let args = Args::parse();
    if args.probe {
        use libra2_protos::txnstream::v1::{
            txn_stream_client::TxnStreamClient, Empty, TransactionsRequest,
        };
        let rest = libra2_rest_client::Client::new(args.rest.parse()?);
        let ledger = rest.get_ledger_information().await?.into_inner();
        let mut client = TxnStreamClient::connect(format!("http://{}", args.addr)).await?;
        anyhow::ensure!(
            client.get_chain_id(Empty {}).await?.into_inner().chain_id == ledger.chain_id as u32,
            "chain id"
        );
        let mut stream = client
            .stream_transactions(TransactionsRequest {
                include_events: true,
                batch_size: 1,
                ..Default::default()
            })
            .await?
            .into_inner();
        let msg = tokio::time::timeout(std::time::Duration::from_secs(15), stream.message())
            .await??
            .ok_or_else(|| anyhow::anyhow!("no batch"))?;
        let libra2_api_types::TransactionData::OnChain(t) =
            rest.get_transaction_by_version_bcs(0).await?.into_inner()
        else {
            anyhow::bail!("pending")
        };
        let events = t
            .events
            .iter()
            .map(bcs::to_bytes)
            .collect::<Result<Vec<_>, _>>()?;
        anyhow::ensure!(
            msg.batch.len() == 1
                && msg.batch[0].version == 0
                && msg.batch[0].txn == bcs::to_bytes(&t.transaction)?
                && msg.batch[0].info == bcs::to_bytes(&t.info)?
                && msg.batch[0].events == events,
            "receipt mismatch"
        );
        println!(
            "Verified chain {}, version 0, info and {} events",
            ledger.chain_id,
            events.len()
        );
        return Ok(());
    }
    libra2_txnstream_server::run_server(args.addr, args.rest).await
}
