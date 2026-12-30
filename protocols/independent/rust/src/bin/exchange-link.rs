// Copyright (c) 2026 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0
//! Independent TLS 1.3 AgentExchange participant. No wallet dependencies.
use ed25519_dalek::{Signature, Signer, SigningKey, VerifyingKey};
use rustls::{
    pki_types::{CertificateDer, PrivateKeyDer, PrivatePkcs8KeyDer},
    server::WebPkiClientVerifier,
    ClientConfig, ClientConnection, RootCertStore, ServerConfig, ServerConnection, StreamOwned,
};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{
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
    d <= 32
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
fn version(cfg: &Value) -> Result<&str> {
    match cfg.get("alink") {
        None => Ok("0.5.0"),
        Some(v) => match v.as_str() {
            Some(s @ ("0.5.0" | "0.6.0" | "0.7.0")) => Ok(s),
            _ => Err("unsupported ALink profile".into()),
        },
    }
}
fn verified<'a>(cfg: &Value, cert: &[u8], msg: &'a Value) -> Result<&'a Value> {
    let b = &msg["body"];
    let p = &cfg["peers"][b["actor"].as_str().ok_or("actor")?];
    check(
        msg.as_object().is_some_and(|m| m.len() == 2)
            && p["cert"] == hex::encode(Sha256::digest(cert))
            && b["version"] == version(cfg)?
            && b["domain"] == cfg["domain"],
    )?;
    let expiry = b["expires"].as_u64().ok_or("expiry")?;
    check(now() < expiry && expiry <= now() + 120)?;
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
    s.set_read_timeout(Some(Duration::from_secs(48)))?;
    s.set_write_timeout(Some(Duration::from_secs(48)))?;
    Ok(())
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
    let port = args.get(2).ok_or("port")?.parse::<u16>()?;
    if let Some(peer) = args.get(3) {
        let cmd = read(&mut std::io::stdin())?;
        let client = ClientConfig::builder_with_protocol_versions(protocols)
            .with_root_certificates(ca)
            .with_client_auth_cert(cert, key)?;
        let sock = TcpStream::connect(("127.0.0.1", port))?;
        limit(&sock)?;
        let mut stream = StreamOwned::new(
            ClientConnection::new(Arc::new(client), "localhost".try_into()?)?,
            sock,
        );
        stream.conn.complete_io(&mut stream.sock)?;
        check(
            cfg["peers"][peer]["cert"]
                == hex::encode(Sha256::digest(
                    &stream.conn.peer_certificates().ok_or("no certificate")?[0],
                )),
        )?;
        let mut nonce = [0u8; 16];
        getrandom::fill(&mut nonce).map_err(|_| "rng")?;
        let req = signed(
            &sk,
            json!({"actor":actor,"domain":cfg["domain"],"version":version(&cfg)?,"to":peer,"expires":now()+120,"method":cmd[0],"params":cmd[1],"id":hex::encode(nonce)}),
        );
        writeln!(stream, "{req}")?;
        stream.flush()?;
        let response = read(&mut stream)?;
        let b = verified(
            &cfg,
            &stream.conn.peer_certificates().ok_or("cert")?[0],
            &response,
        )?;
        check(
            b["actor"] == peer.as_str()
                && b["request"] == hash(&req)
                && b["expires"] == req["body"]["expires"]
                && b.as_object().is_some_and(|m| m.len() == 6),
        )?;
        println!("{}", json!([req, response]));
    } else {
        let c = Arc::new(
            ServerConfig::builder_with_protocol_versions(protocols)
                .with_client_cert_verifier(WebPkiClientVerifier::builder(Arc::new(ca)).build()?)
                .with_single_cert(cert, key)?,
        );
        let listener = TcpListener::bind(("127.0.0.1", port))?;
        println!("READY");
        for sock in listener.incoming().flatten() {
            let serve = || -> Result<()> {
                limit(&sock)?;
                let mut stream = StreamOwned::new(ServerConnection::new(c.clone())?, sock);
                let req = read(&mut stream)?;
                let b = verified(
                    &cfg,
                    &stream.conn.peer_certificates().ok_or("cert")?[0],
                    &req,
                )?;
                check(b["to"] == actor && b.as_object().is_some_and(|m| m.len() == 8))?;
                let id = b["id"].as_str().ok_or("id")?;
                check(id.len() == 32 && hex::encode(hex::decode(id)?) == id)?;
                println!("{req}");
                let data = read(&mut std::io::stdin())?;
                let out = signed(
                    &sk,
                    json!({"actor":actor,"domain":cfg["domain"],"version":version(&cfg)?,"request":hash(&req),"expires":b["expires"],"result":data}),
                );
                check(out.to_string().len() < 65536)?;
                writeln!(stream, "{out}")?;
                stream.flush()?;
                Ok(())
            };
            let _ = serve();
        }
    }
    Ok(())
}
