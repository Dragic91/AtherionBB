//! ALTCHA-compatible proof of work (WEBSITE §5.8), verified server-side.
//! challenge = hex(SHA-256(salt ‖ number)), signature = hex(HMAC-SHA-256(key, challenge)),
//! salt = `<random hex>?expires=<unix>`; the client finds `number ≤ maxnumber` and posts
//! base64(JSON{algorithm, challenge, number, salt, signature}). One-time use is enforced by the caller
//! (`bb_web.captcha_used`, keyed by signature).

use crate::security::{ct_eq, hmac, sha256_hex};
use base64::engine::general_purpose::{STANDARD, URL_SAFE_NO_PAD};
use base64::Engine;
use rand::Rng;
use serde::{Deserialize, Serialize};

#[derive(Debug, Serialize)]
pub struct Challenge {
    pub algorithm: &'static str,
    pub challenge: String,
    pub salt: String,
    pub signature: String,
    pub maxnumber: u64,
}

pub fn new_challenge(key: &[u8; 32], maxnumber: u64, expires_at: i64) -> Challenge {
    let mut rng = rand::rngs::OsRng;
    let mut nonce = [0u8; 12];
    rng.fill(&mut nonce);
    let salt = format!("{}?expires={expires_at}", hex::encode(nonce));
    let number = rng.gen_range(0..=maxnumber);
    let challenge = sha256_hex(format!("{salt}{number}").as_bytes());
    let signature = hex::encode(hmac(key, challenge.as_bytes()));
    Challenge {
        algorithm: "SHA-256",
        challenge,
        salt,
        signature,
        maxnumber,
    }
}

#[derive(Deserialize)]
struct Payload {
    algorithm: String,
    challenge: String,
    number: serde_json::Value,
    salt: String,
    signature: String,
}

/// Verify a solved payload. Returns the signature (the replay-store key) when valid and unexpired.
pub fn verify(key: &[u8; 32], payload: &str, now: i64) -> Option<String> {
    if payload.is_empty() || payload.len() > 2048 {
        return None;
    }
    let raw = STANDARD.decode(payload.trim()).or_else(|_| URL_SAFE_NO_PAD.decode(payload.trim())).ok()?;
    let p: Payload = serde_json::from_slice(&raw).ok()?;
    if p.algorithm != "SHA-256" {
        return None;
    }
    let number = match &p.number {
        serde_json::Value::Number(n) => n.as_u64()?,
        serde_json::Value::String(s) => s.parse::<u64>().ok()?,
        _ => return None,
    };
    let expected_sig = hex::encode(hmac(key, p.challenge.as_bytes()));
    if !ct_eq(expected_sig.as_bytes(), p.signature.to_ascii_lowercase().as_bytes()) {
        return None;
    }
    if sha256_hex(format!("{}{number}", p.salt).as_bytes()) != p.challenge {
        return None;
    }
    let expires = p
        .salt
        .split_once('?')
        .and_then(|(_, q)| q.split('&').find_map(|kv| kv.strip_prefix("expires=")))?
        .parse::<i64>()
        .ok()?;
    if expires < now {
        return None;
    }
    Some(expected_sig)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn solve(c: &Challenge) -> String {
        let n = (0..=c.maxnumber).find(|n| sha256_hex(format!("{}{n}", c.salt).as_bytes()) == c.challenge).unwrap();
        STANDARD.encode(serde_json::json!({"algorithm": c.algorithm, "challenge": c.challenge, "number": n, "salt": c.salt, "signature": c.signature}).to_string())
    }

    #[test]
    fn solved_challenge_verifies_and_tampering_fails() {
        let key = [7u8; 32];
        let c = new_challenge(&key, 2000, 1_000);
        let p = solve(&c);
        assert_eq!(verify(&key, &p, 999).as_deref(), Some(c.signature.as_str()));
        assert!(verify(&key, &p, 1_001).is_none(), "expired");
        assert!(verify(&[8u8; 32], &p, 999).is_none(), "other key");
        let forged = STANDARD.encode(serde_json::json!({"algorithm":"SHA-256","challenge":c.challenge,"number":0,"salt":c.salt,"signature":c.signature}).to_string());
        if sha256_hex(format!("{}0", c.salt).as_bytes()) != c.challenge {
            assert!(verify(&key, &forged, 999).is_none(), "wrong number");
        }
        assert!(verify(&key, "x", 0).is_none());
        assert!(verify(&key, "", 0).is_none());
    }
}
