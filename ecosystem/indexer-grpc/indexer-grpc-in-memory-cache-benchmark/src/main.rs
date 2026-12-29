// Copyright (c) 2025 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

// Copyright © A-p-t-o-s Foundation
// SPDX-License-Identifier: Apache-2.0

// Concurrent read throughput on a warmed, fixed set of transactions. This
// measures cache reads and payload cloning, not Redis ingestion or eviction.
use libra2_indexer_grpc_utils::{
    compression_util::{CacheEntry, StorageFormat},
    in_memory_cache::{InMemoryCache, InMemoryCacheConfig, WARM_UP_CACHE_ENTRIES},
};
use libra2_protos::transaction::v1::{Transaction, TransactionInfo};
use redis_test::{MockCmd, MockRedisConnection};
use std::sync::Arc;

#[cfg(unix)]
#[global_allocator]
static ALLOC: jemallocator::Jemalloc = jemallocator::Jemalloc;

fn generate_transaction_bytes(version: u64, size: usize) -> Vec<u8> {
    let txn = Transaction {
        version,
        info: Some(TransactionInfo {
            hash: vec![1; size],
            ..TransactionInfo::default()
        }),
        ..Transaction::default()
    };
    let storage_format = StorageFormat::Lz4CompressedProto;
    let cache_entry = CacheEntry::from_transaction(txn, storage_format);
    cache_entry.into_inner()
}

fn mock_get_latest_version(version: i64) -> MockCmd {
    MockCmd::new(redis::cmd("GET").arg("latest_version"), Ok(version))
}

fn mock_mget_transactions(starting_version: u64, count: usize, txn_size: usize) -> MockCmd {
    let keys: Vec<String> = (0..count)
        .map(|i| {
            let version = starting_version + i as u64;
            CacheEntry::build_key(version, StorageFormat::Lz4CompressedProto)
        })
        .collect();
    let values = (0..count)
        .map(|i| {
            redis::Value::Data(generate_transaction_bytes(
                starting_version + i as u64,
                txn_size,
            ))
        })
        .collect();
    let redis_resp = redis::Value::Bulk(values);
    MockCmd::new(redis::cmd("MGET").arg(keys), Ok(redis_resp))
}

async fn warm_cache(transaction_size: usize, duration_in_secs: u64) -> Arc<InMemoryCache> {
    // Bound each reader's batch to 8 MiB even for the 1 MiB workload.
    // Generating a stream up front used to allocate 25.6M mock keys per
    // small-payload run, while faster readers could exhaust the stream.
    let count = (8 * 1024 * 1024 / transaction_size).min(WARM_UP_CACHE_ENTRIES as usize);
    assert!(count > 0);
    let latest = count as i64;
    let commands = [
        mock_get_latest_version(latest),
        mock_mget_transactions(0, count, transaction_size),
    ];
    // The background updater polls every 10 ms. Allow one query per ms
    // plus startup time, always returning the same high-water mark.
    let polls = (0..(duration_in_secs + 10) * 1000).map(|_| mock_get_latest_version(latest));
    let connection = MockRedisConnection::new(commands.into_iter().chain(polls));
    Arc::new(
        InMemoryCache::new_with_redis_connection(
            InMemoryCacheConfig::default(),
            connection,
            StorageFormat::Lz4CompressedProto,
        )
        .await
        .unwrap(),
    )
}

async fn run_transaction_test(
    transaction_size: usize,
    task_count: usize,
    duration_in_secs: u64,
    expected_tps: f64,
) {
    let cache = warm_cache(transaction_size, duration_in_secs).await;
    let count = cache.latest_version().await as usize;
    let barrier = Arc::new(tokio::sync::Barrier::new(task_count));
    let tasks = (0..task_count)
        .map(|_| {
            let cache = cache.clone();
            let barrier = barrier.clone();
            tokio::spawn(async move {
                barrier.wait().await;
                let start = std::time::Instant::now();
                let mut total = 0_u64;
                while start.elapsed().as_secs() < duration_in_secs {
                    let txns = cache.get_transactions(0).await;
                    assert_eq!(txns.len(), count);
                    for (version, txn) in txns.into_iter().enumerate() {
                        assert_eq!(txn.version, version as u64);
                        total += 1;
                    }
                    // Keep all clients active even when reads never block.
                    tokio::task::yield_now().await;
                }
                total as f64 / start.elapsed().as_secs_f64()
            })
        })
        .collect::<Vec<_>>();
    let results = futures::future::join_all(tasks).await;
    let tps = results.into_iter().map(Result::unwrap).sum::<f64>() / task_count as f64;
    println!("{transaction_size} bytes, {task_count} readers: {tps:.1} transactions/s per reader");
    assert!(
        tps > expected_tps,
        "required more than {expected_tps} TPS per reader"
    );
}

#[tokio::main(flavor = "multi_thread", worker_threads = 16)]
async fn main() -> anyhow::Result<()> {
    run_transaction_test(2 * 1024, 10, 20, 20_000.0).await;
    run_transaction_test(2 * 1024, 1000, 20, 100.0).await;
    run_transaction_test(1024 * 1024, 20, 5, 500.0).await;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test]
    async fn consecutive_workloads_read_the_requested_payload_sizes() {
        for size in [2048, 1024 * 1024] {
            let cache = warm_cache(size, 1).await;
            let count = cache.latest_version().await as usize;
            assert!(count > 0 && count * size <= 8 * 1024 * 1024);
            for _ in 0..2 {
                let batch = cache.get_transactions(0).await;
                assert_eq!(batch.len(), count);
                for (i, txn) in batch.into_iter().enumerate() {
                    assert_eq!(txn.version, i as u64);
                    assert_eq!(txn.info.unwrap().hash.len(), size);
                }
            }
        }
    }
}
