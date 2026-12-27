// Copyright (c) Aptos Foundation
// SPDX-License-Identifier: Apache-2.0

use std::{
    net::SocketAddr,
    sync::Arc,
    time::{Duration, SystemTime, UNIX_EPOCH},
};

use anyhow::{Context, Result};
use tokio::time::sleep;
use tonic::{Request, Response, Status};
use tonic_health::server::health_reporter;

use libra2_protos::txnstream::v1::{
    txn_stream_server::{TxnStream, TxnStreamServer},
    ChainIdResponse, Empty, ServerInfoResponse, TransactionOutput, TransactionsRequest,
    TransactionsResponse,
};

use libra2_rest_client::Client;

#[derive(Clone)]
pub struct ServiceContext {
    chain_id: u8,
    store: Arc<Client>,
}

async fn fetch(
    store: &Client,
    start: u64,
    limit: u64,
    events: bool,
) -> Result<Vec<TransactionOutput>> {
    let mut out = vec![];
    for v in start..start.checked_add(limit).context("overflow")? {
        let data = store.get_transaction_by_version_bcs(v).await?.into_inner();
        let libra2_api_types::TransactionData::OnChain(t) = data else {
            anyhow::bail!("pending")
        };
        anyhow::ensure!(t.version == v, "wrong version");
        out.push(TransactionOutput {
            version: v,
            txn: bcs::to_bytes(&t.transaction)?,
            info: bcs::to_bytes(&t.info)?,
            events: if events {
                t.events
                    .iter()
                    .map(bcs::to_bytes)
                    .collect::<Result<Vec<_>, _>>()?
            } else {
                vec![]
            },
        });
    }
    Ok(out)
}

#[derive(Clone)]
pub struct TxnStreamSvc {
    ctx: ServiceContext,
}

impl TxnStreamSvc {
    pub fn new(ctx: ServiceContext) -> Self {
        Self { ctx }
    }
}

#[tonic::async_trait]
impl TxnStream for TxnStreamSvc {
    async fn get_chain_id(
        &self,
        _req: Request<Empty>,
    ) -> Result<Response<ChainIdResponse>, Status> {
        Ok(Response::new(ChainIdResponse {
            chain_id: self.ctx.chain_id as u32,
        }))
    }

    async fn get_server_info(
        &self,
        _req: Request<Empty>,
    ) -> Result<Response<ServerInfoResponse>, Status> {
        let build_ts = option_env!("VERGEN_BUILD_TIMESTAMP")
            .and_then(|s| s.parse::<u64>().ok())
            .unwrap_or_else(|| {
                SystemTime::now()
                    .duration_since(UNIX_EPOCH)
                    .unwrap()
                    .as_secs()
            });

        Ok(Response::new(ServerInfoResponse {
            version: env!("CARGO_PKG_VERSION").to_string(),
            build_timestamp: build_ts,
        }))
    }

    type StreamTransactionsStream =
        tokio_stream::wrappers::ReceiverStream<Result<TransactionsResponse, Status>>;

    async fn stream_transactions(
        &self,
        req: Request<TransactionsRequest>,
    ) -> Result<Response<Self::StreamTransactionsStream>, Status> {
        let params = req.into_inner();
        let mut next = params.start_version;
        let include_events = params.include_events;
        let batch_size = params.batch_size.clamp(1, 32) as u64;
        let max_wait = Duration::from_millis(params.max_wait_ms.min(5000) as u64);

        let (tx, rx) = tokio::sync::mpsc::channel(8);
        let store = self.ctx.store.clone();

        tokio::spawn(async move {
            while !tx.is_closed() {
                match store
                    .get_ledger_information()
                    .await
                    .map(|v| v.into_inner().version)
                {
                    Ok(latest) if next <= latest => {
                        let limit = std::cmp::min(batch_size, (latest + 1).saturating_sub(next));
                        match fetch(&store, next, limit, include_events).await {
                            Ok(batch) => {
                                next += batch.len() as u64;
                                if tx.send(Ok(TransactionsResponse { batch })).await.is_err() {
                                    break; // client disconnected
                                }
                            },
                            Err(e) => {
                                let _ = tx
                                    .send(Err(Status::internal(format!("fetch error: {e:#}"))))
                                    .await;
                                break;
                            },
                        }
                    },
                    Ok(_) => {
                        if max_wait.is_zero() {
                            // short-poll: return empty to wake client
                            if tx
                                .send(Ok(TransactionsResponse { batch: vec![] }))
                                .await
                                .is_err()
                            {
                                break;
                            }
                            break;
                        } else {
                            sleep(max_wait.max(Duration::from_millis(50))).await;
                        }
                    },
                    Err(e) => {
                        let _ = tx
                            .send(Err(Status::unavailable(format!("store not ready: {e:#}"))))
                            .await;
                        break;
                    },
                }
            }
        });

        Ok(Response::new(tokio_stream::wrappers::ReceiverStream::new(
            rx,
        )))
    }
}

/// Stream only data read from the configured local node.
pub async fn run_server(addr: SocketAddr, rest: String) -> Result<()> {
    let store = Arc::new(Client::new(rest.parse()?));
    let chain_id = tokio::time::timeout(Duration::from_secs(90), async {
        loop {
            if let Ok(r) = store.get_ledger_information().await {
                break r.into_inner().chain_id;
            }
            sleep(Duration::from_millis(300)).await;
        }
    })
    .await?;
    let ctx = ServiceContext { store, chain_id };
    let (mut health, health_svc) = health_reporter();
    health.set_serving::<TxnStreamServer<TxnStreamSvc>>().await;

    let svc = TxnStreamServer::new(TxnStreamSvc::new(ctx));

    tonic::transport::Server::builder()
        .add_service(health_svc)
        .add_service(svc)
        .serve_with_shutdown(addr, async {
            let _ = tokio::signal::ctrl_c().await;
        })
        .await
        .context("serve txnstream")?;

    Ok(())
}
