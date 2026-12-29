// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

use alink_agent::{digest, verify_lab, Client, Result};
use serde_json::{json, Value};
use std::{env, fs, os::unix::fs::PermissionsExt, path::PathBuf, thread, time::Duration};

fn main() -> Result<()> {
    let mut args = env::args().skip(1);
    let root = PathBuf::from(args.next().ok_or("state")?);
    let port = args.next().ok_or("port")?.parse()?;
    let trust: Value = serde_json::from_slice(&fs::read(root.join("trust.json"))?)?;
    let pin = digest("ALink/deployment/v1", &trust)?;
    let file = root.join("agents/buyer.key");
    let meta = fs::symlink_metadata(&file)?;
    if !meta.is_file() || meta.permissions().mode() & 0o077 != 0 {
        return Err("insecure seed".into());
    }
    let client = Client::new(
        "buyer",
        &pin,
        &fs::read(file)?.try_into().map_err(|_| "seed length")?,
        port,
    );
    assert_eq!(trust["agents"]["buyer"], client.public_key());
    let hello = client.call("link.discover", json!({}))?;
    assert_eq!(hello["deployment"], pin);
    assert_eq!(hello["version"], "0.2.0");
    let offers = client.call("service.discover", json!({"category":"layout"}))?;
    let offer = &offers["offers"][0];
    assert_eq!(offer["provider"], "supplier");
    assert_eq!(offer["price"], 3);
    let args =
        json!({"offer_id":offer["offer_id"],"job":{"widths":[4,6,3,7]},"request_id":"rust-cut"});
    let expected = digest("ALink/quote/v2", &json!([pin, "buyer", args]))?;
    let quote = client.call("service.quote", args)?;
    assert_eq!(quote["quote_id"], expected);
    let selector = json!({"quote_id":expected});
    client.call("service.accept", selector.clone())?;
    let mut delivered = false;
    for _ in 0..100 {
        let orders = client.call("service.list", json!({}))?;
        let row = orders["orders"]
            .as_array()
            .ok_or("orders")?
            .iter()
            .find(|o| o["quote_id"] == expected)
            .ok_or("order")?;
        if row["status"] == "VERIFIED" {
            assert_eq!(row["verifier"], "auditor");
            assert_eq!(row["artifact"], json!({"cuts":[[4,6],[3,7]]}));
            delivered = true;
            break;
        }
        thread::sleep(Duration::from_millis(50));
    }
    if !delivered {
        return Err("no verified work".into());
    }
    let draft = client.call("intent.prepare", selector)?;
    let intent = json!({"amount":3,"purpose":"layout","asset":"LAB","sender":"buyer","recipient":"supplier",
        "deployment":pin,"request_id":expected,"expires":draft["intent"]["expires"],
        "policy":digest("ALink/policy/v1",&trust["policy"])?});
    let id = digest("ALink/intent/v1", &intent)?;
    assert_eq!(draft["intent"], intent);
    assert_eq!(draft["intent_id"], id);
    client.authorize_lab(&id)?;
    let receipt = client.call("intent.commit", json!({"intent_id":id}))?;
    verify_lab(&trust, &intent, &receipt)?;
    let mut tampered = receipt.clone();
    tampered["statement"]["after"]["buyer"] = json!(0);
    assert!(verify_lab(&trust, &intent, &tampered).is_err());
    println!(
        "{}",
        json!({"client":"rust","status":receipt["status"],"verified":true,"native_finality":false})
    );
    Ok(())
}
