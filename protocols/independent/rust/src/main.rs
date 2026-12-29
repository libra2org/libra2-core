// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0
//! Independent TLS 1.3 quote service and client. No wallet dependencies.
use ed25519_dalek::{Signature, Signer, SigningKey, VerifyingKey};
use rustls::{
    pki_types::{CertificateDer, PrivateKeyDer, PrivatePkcs8KeyDer},
    server::WebPkiClientVerifier,
    ClientConfig, ClientConnection, RootCertStore, ServerConfig, ServerConnection, StreamOwned,
};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{
    collections::BTreeMap,
    env, fs,
    io::{BufRead, BufReader, Read, Write},
    net::{TcpListener, TcpStream},
    path::Path,
    sync::Arc,
    time::{Duration, SystemTime, UNIX_EPOCH},
};
type Result<T> = std::result::Result<T, Box<dyn std::error::Error>>;
fn check(b: bool) -> Result<()> {
    if b {
        Ok(())
    } else {
        Err("invalid federation frame".into())
    }
}
fn now() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs()
}
fn profile(v: &Value, d: u8) -> bool {
    d < 13
        && match v {
            Value::String(s) => s.bytes().all(|b| (32..127).contains(&b)),
            Value::Number(n) => n.as_u64().is_some_and(|n| n < (1 << 53)),
            Value::Array(a) => a.iter().all(|v| profile(v, d + 1)),
            Value::Object(m) => m
                .iter()
                .all(|(k, v)| k.bytes().all(|b| (32..127).contains(&b)) && profile(v, d + 1)),
            _ => false,
        }
}
fn hash(v: &Value) -> String {
    hex::encode(Sha256::digest(v.to_string().as_bytes()))
}
fn signed(sk: &SigningKey, b: Value) -> Value {
    let s = hex::encode(sk.sign(b.to_string().as_bytes()).to_bytes());
    json!({"body":b,"signature":s})
}
fn verified<'a>(cfg: &Value, cert: &[u8], msg: &'a Value) -> Result<&'a Value> {
    let b = &msg["body"];
    let p = &cfg["peers"][b["actor"].as_str().ok_or("actor")?];
    check(
        msg.as_object().is_some_and(|m| m.len() == 2)
            && p["cert"] == hex::encode(Sha256::digest(cert))
            && b["version"] == "0.3.0"
            && b["domain"] == cfg["domain"],
    )?;
    let expiry = b["expires"].as_u64().ok_or("expiry")?;
    check(now() < expiry && expiry <= now() + 60)?;
    let sig = msg["signature"].as_str().ok_or("sig")?;
    check(hex::encode(hex::decode(sig)?) == sig)?;
    let pk = VerifyingKey::from_bytes(
        &hex::decode(p["key"].as_str().ok_or("key")?)?
            .try_into()
            .map_err(|_| "key")?,
    )?;
    pk.verify_strict(
        b.to_string().as_bytes(),
        &Signature::from_slice(&hex::decode(msg["signature"].as_str().ok_or("signature")?)?)?,
    )?;
    Ok(b)
}
fn read(s: &mut impl Read) -> Result<Value> {
    let mut line = String::new();
    BufReader::new(s.take(65536)).read_line(&mut line)?;
    let raw = line.strip_suffix('\n').ok_or("frame")?;
    let msg: Value = serde_json::from_str(raw)?;
    check(profile(&msg, 0) && msg.to_string() == raw)?;
    Ok(msg)
}
fn limit(s: &TcpStream) -> Result<()> {
    s.set_read_timeout(Some(Duration::from_secs(4)))?;
    s.set_write_timeout(Some(Duration::from_secs(4)))?;
    Ok(())
}
fn price(c: &Value, peer: &str) -> Value {
    json!({"price":c["peers"][peer]["price"],"service":"layout"})
}
fn main() -> Result<()> {
    let args: Vec<_> = env::args().collect();
    let dir = Path::new(args.get(1).ok_or("directory")?);
    let cfg: Value = serde_json::from_slice(&fs::read(dir.join("config.json"))?)?;
    let actor = cfg["actor"].as_str().ok_or("actor")?;
    let sk = SigningKey::from_bytes(
        &fs::read(dir.join("signer"))?
            .try_into()
            .map_err(|_| "key length")?,
    );
    let cert = vec![CertificateDer::from(fs::read(dir.join("certificate.der"))?)];
    let key = PrivateKeyDer::Pkcs8(PrivatePkcs8KeyDer::from(fs::read(dir.join("tls.der"))?));
    let mut ca = RootCertStore::empty();
    ca.add(CertificateDer::from(fs::read(dir.join("ca.der"))?))?;
    let protocols = &[&rustls::version::TLS13];
    if let Some(port) = args.get(2) {
        let peer = args.get(3).ok_or("peer")?;
        let c = ClientConfig::builder_with_protocol_versions(protocols)
            .with_root_certificates(ca)
            .with_client_auth_cert(cert, key)?;
        for op in ["link.negotiate", "service.quote"] {
            let socket = TcpStream::connect(("127.0.0.1", port.parse::<u16>()?))?;
            limit(&socket)?;
            let mut s = StreamOwned::new(
                ClientConnection::new(Arc::new(c.clone()), "localhost".try_into()?)?,
                socket,
            );
            let mut nonce = [0u8; 16];
            getrandom::fill(&mut nonce).map_err(|_| "rng")?;
            let params = if op == "service.quote" {
                json!({"service":"layout"})
            } else {
                json!({})
            };
            let req = signed(
                &sk,
                json!({"actor":actor,"domain":cfg["domain"],"version":"0.3.0","to":peer,"expires":now()+60,"method":op,"params":params,"id":hex::encode(nonce)}),
            );
            writeln!(s, "{req}")?;
            s.flush()?;
            let msg = read(&mut s)?;
            let b = verified(&cfg, &s.conn.peer_certificates().ok_or("cert")?[0], &msg)?;
            let expected = if op == "service.quote" {
                price(&cfg, peer)
            } else {
                json!({"version":"0.3.0"})
            };
            check(
                b["actor"] == peer.as_str()
                    && b["request"] == hash(&req)
                    && b["result"] == expected
                    && b["expires"] == req["body"]["expires"]
                    && b.as_object().is_some_and(|m| m.len() == 6),
            )?;
            println!("{}", b["result"]);
        }
    } else {
        let c = Arc::new(
            ServerConfig::builder_with_protocol_versions(protocols)
                .with_client_cert_verifier(WebPkiClientVerifier::builder(Arc::new(ca)).build()?)
                .with_single_cert(cert, key)?,
        );
        let listener = TcpListener::bind("127.0.0.1:0")?;
        println!("{}", listener.local_addr()?.port());
        let mut seen = BTreeMap::new();
        for sock in listener.incoming().flatten() {
            let serve = || -> Result<()> {
                limit(&sock)?;
                let mut s = StreamOwned::new(ServerConnection::new(c.clone())?, sock);
                let req = read(&mut s)?;
                let b = verified(&cfg, &s.conn.peer_certificates().ok_or("cert")?[0], &req)?;
                check(b["to"] == actor && b.as_object().is_some_and(|m| m.len() == 8))?;
                let id = b["id"].as_str().ok_or("id")?;
                check(id.len() == 32 && hex::encode(hex::decode(id)?) == id)?;
                let answer = match b["method"].as_str() {
                    Some("link.negotiate") if b["params"] == json!({}) => {
                        json!({"version":"0.3.0"})
                    },
                    Some("service.quote") if b["params"] == json!({"service":"layout"}) => {
                        price(&cfg, actor)
                    },
                    _ => return Err("unsupported".into()),
                };
                seen.retain(|_, t| *t > now());
                let key = (b["actor"].to_string(), id.to_owned());
                check(seen.len() < 4096 && !seen.contains_key(&key))?;
                seen.insert(key, b["expires"].as_u64().ok_or("expiry")?);
                let out = signed(
                    &sk,
                    json!({"actor":actor,"domain":cfg["domain"],"version":"0.3.0","request":hash(&req),"expires":b["expires"],"result":answer}),
                );
                writeln!(s, "{out}")?;
                s.flush()?;
                Ok(())
            };
            let _ = serve();
        }
    }
    Ok(())
}
