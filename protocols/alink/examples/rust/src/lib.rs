// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

//! Minimal ALink v2 client for a pinned loopback gateway, plus independent
//! verification of one synthetic LAB certificate. No validator is required.
use ed25519_dalek::{Signature, Signer, SigningKey, VerifyingKey};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{
    error::Error,
    io::{Read, Write},
    net::{Ipv4Addr, TcpStream},
    time::{Duration, SystemTime, UNIX_EPOCH},
};

pub type Result<T> = std::result::Result<T, Box<dyn Error>>;

fn profile(v: &Value, depth: usize) -> bool {
    depth <= 20
        && match v {
            Value::Object(fields) => fields
                .iter()
                .all(|(k, v)| k.is_ascii() && profile(v, depth + 1)),
            Value::Array(items) => items.iter().all(|v| profile(v, depth + 1)),
            Value::Number(n) => n.as_i64().is_some_and(|n| n.unsigned_abs() < (1_u64 << 53)),
            _ => true,
        }
}

fn encode(v: &Value) -> Result<Vec<u8>> {
    if !profile(v, 0) {
        return Err("outside ALink JSON profile".into());
    }
    // This standalone manifest uses serde_json's default sorted object keys.
    Ok(serde_json::to_vec(v)?)
}

pub fn digest(domain: &str, value: &Value) -> Result<String> {
    Ok(hex::encode(Sha256::digest(encode(&json!([
        domain, value
    ]))?)))
}

pub fn now() -> Result<u64> {
    Ok(SystemTime::now().duration_since(UNIX_EPOCH)?.as_secs())
}

fn send(port: u16, body: &[u8]) -> Result<Value> {
    if body.len() > 65536 {
        return Err("request limit".into());
    }
    let timeout = Duration::from_secs(5);
    let mut conn = TcpStream::connect_timeout(&(Ipv4Addr::LOCALHOST, port).into(), timeout)?;
    conn.set_write_timeout(Some(timeout))?;
    conn.set_read_timeout(Some(timeout))?;
    write!(conn,"POST /alink HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\nContent-Type: application/json\r\nContent-Length: {}\r\n\r\n",body.len())?;
    conn.write_all(body)?;
    let mut raw = Vec::new();
    conn.take(270337).read_to_end(&mut raw)?;
    let (head, data) = std::str::from_utf8(&raw)?
        .split_once("\r\n\r\n")
        .ok_or("missing headers")?;
    if !head.starts_with("HTTP/1.0 200 ")
        || head.len() > 8192
        || data.len() > 262144
        || !head
            .lines()
            .any(|l| l == format!("Content-Length: {}", data.len()))
    {
        return Err("invalid HTTP response".into());
    }
    let parsed: Value = serde_json::from_str(data)?;
    if encode(&parsed)? != data.as_bytes() {
        return Err("noncanonical response".into());
    }
    Ok(parsed)
}

pub struct Client {
    actor: String,
    deployment: String,
    port: u16,
    key: SigningKey,
}

impl Client {
    pub fn new(actor: &str, deployment: &str, seed: &[u8; 32], port: u16) -> Self {
        Self {
            actor: actor.into(),
            deployment: deployment.into(),
            key: SigningKey::from_bytes(seed),
            port,
        }
    }

    pub fn public_key(&self) -> String {
        hex::encode(self.key.verifying_key().as_bytes())
    }

    pub fn call(&self, method: &str, params: Value) -> Result<Value> {
        let mut nonce = [0_u8; 16];
        getrandom::fill(&mut nonce).map_err(|_| "unavailable OS randomness")?;
        let id = hex::encode(nonce);
        let mut req = json!({"jsonrpc":"2.0","id":id,"method":method,"params":params,
            "auth":{"actor":self.actor,"deployment":self.deployment,"version":"0.2.0","expires":now()?+60}});
        let sig = self.key.sign(&encode(&json!(["ALink/request/v2", req]))?);
        req["signature"] = json!(hex::encode(sig.to_bytes()));
        let reply = send(self.port, &encode(&req)?)?;
        if reply["id"] != id
            || reply["jsonrpc"] != "2.0"
            || !reply["result"].is_object()
            || reply.as_object().map(|obj| obj.len()) != Some(3)
        {
            return Err("no correlated success, preserve uncertain state".into());
        }
        Ok(reply["result"].clone())
    }

    /// Separate, typed LAB operation. Never an arbitrary digest signing API.
    pub fn authorize_lab(&self, intent_id: &str) -> Result<Value> {
        if self.actor != "buyer" || hex::decode(intent_id)?.len() != 32 {
            return Err("bad LAB authority".into());
        }
        let expiry = now()? + 60;
        let body = json!(["ALink/proof/v1",self.deployment,self.actor,"intent.commit",{"intent_id":intent_id},expiry]);
        let sig = self.key.sign(&encode(&body)?);
        self.call(
            "intent.authorize",
            json!({"intent_id":intent_id,"proof":{
            "actor":self.actor,"expires":expiry,"signature":hex::encode(sig.to_bytes())}}),
        )
    }
}

fn verify(key: &Value, payload: Value, sig: &Value) -> Result<()> {
    let pk = VerifyingKey::from_bytes(
        &hex::decode(key.as_str().ok_or("key")?)?
            .try_into()
            .map_err(|_| "length")?,
    )?;
    pk.verify_strict(
        &encode(&payload)?,
        &Signature::from_slice(&hex::decode(sig.as_str().ok_or("sig")?)?)?,
    )?;
    Ok(())
}

/// Verify a single effect under separately pinned LAB trust, independently of
/// a gateway verification response. Does not prove ancestry or native finality.
pub fn verify_lab(trust: &Value, expected: &Value, receipt: &Value) -> Result<()> {
    let s = &receipt["statement"];
    let c = &receipt["certificate"];
    let reg = &trust["committee"];
    let pin = digest("ALink/deployment/v1", trust)?;
    let iid = digest("ALink/intent/v1", expected)?;
    let amount = expected["amount"].as_u64().ok_or("price")?;
    if receipt["status"] != "LAB_COMMITTED"
        || s["deployment"] != pin
        || s["intent"] != *expected
        || s["intent_id"] != iid
        || expected["deployment"] != pin
        || expected["asset"] != "LAB"
        || expected["sender"] != "buyer"
        || expected["recipient"] != "supplier"
        || expected["purpose"] != "layout"
        || !(1..=12).contains(&amount)
        || trust["scope"] != "local-lab-only"
    {
        return Err("unexpected effect".into());
    }
    let mut body = s.clone();
    let sig = body
        .as_object_mut()
        .ok_or("statement")?
        .remove("wallet_signature")
        .ok_or("wallet")?;
    verify(&trust["wallet"], json!(["ALink/wallet/v1", body]), &sig)?;
    let proof = &s["proof"];
    let at = s["at"].as_u64().ok_or("time")?;
    let exp = proof["expires"].as_u64().ok_or("expiry")?;
    let expiry = expected["expires"].as_u64().ok_or("terms")?;
    if proof["actor"] != "buyer" || exp <= at || exp > at + 90 || expiry <= at || expiry > at + 300
    {
        return Err("invalid authorization time".into());
    }
    verify(
        &trust["agents"]["buyer"],
        json!(["ALink/proof/v1",pin,"buyer","intent.commit",{"intent_id":iid},exp]),
        &proof["signature"],
    )?;
    let mut balances = s["before"].clone();
    if balances
        .as_object()
        .ok_or("balances")?
        .values()
        .map(|v| v.as_u64().unwrap_or(301).min(301))
        .sum::<u64>()
        != 300
    {
        return Err("invalid supply".into());
    }
    let buyer = balances["buyer"]
        .as_u64()
        .ok_or("buyer")?
        .checked_sub(amount)
        .ok_or("budget")?;
    balances["buyer"] = json!(buyer);
    balances["supplier"] = json!(balances["supplier"].as_u64().ok_or("supplier")? + amount);
    if balances != s["after"] || buyer < 86 {
        return Err("unbalanced".into());
    }
    let header = json!({"scheme":"agentbft-lab-v1","committee_id":digest("ALink/agentbft/committee/v1",reg)?,
        "statement_id":digest("ALink/agentbft/statement/v1",s)?});
    let votes = c["votes"].as_array().ok_or("votes")?;
    let keys = reg["keys"].as_array().ok_or("keys")?;
    if reg["threshold"] != 47
        || reg["power"] != 10
        || reg["scheme"] != header["scheme"]
        || c["committee_id"] != header["committee_id"]
        || c["statement_id"] != header["statement_id"]
        || c["scheme"] != header["scheme"]
        || keys.len() != 7
        || keys.iter().enumerate().any(|(i, k)| keys[..i].contains(k))
        || !(5..=7).contains(&votes.len())
    {
        return Err("bad committee".into());
    }
    let mut next = 0;
    for v in votes {
        let seat = v["seat"].as_u64().ok_or("seat")?;
        if seat < next || seat >= 7 {
            return Err("invalid seat".into());
        }
        verify(
            &keys[seat as usize],
            json!(["ALink/agentbft/vote/v1", header, seat]),
            &v["signature"],
        )?;
        next = seat + 1;
    }
    Ok(())
}
