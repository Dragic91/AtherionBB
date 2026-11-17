//! Detached ed25519 signatures for feed files (LAUNCHER.md §3.4) and protected key files (§4.3, §4.5).
//!
//! `<file>.sig` = `{"schema":1,"alg":"ed25519","keyId":"bb-feed-2026a","sig":"<base64 64 bytes>"}`.
//! The signature covers the exact bytes of the signed file (no canonicalisation).

pub mod dpapi;
pub mod keyfile;
pub mod minisign;
pub mod userseal;

use std::collections::BTreeMap;

use base64::Engine as _;
use base64::engine::general_purpose::STANDARD as B64;
use ed25519_dalek::{Signature, Signer, SigningKey, VerifyingKey};
use serde::{Deserialize, Serialize};
use thiserror::Error;

pub use ed25519_dalek;

pub const SIG_SCHEMA: u32 = 1;
pub const ALG: &str = "ed25519";
/// A `.sig` file is tiny; anything bigger is malformed.
pub const MAX_SIG_BYTES: usize = 4096;

#[derive(Debug, Error, Clone, PartialEq, Eq)]
pub enum SignError {
    #[error("signature file is malformed: {0}")]
    Malformed(String),
    #[error("signature uses unknown key id {0:?}")]
    UnknownKey(String),
    #[error("release signature invalid (key id {0:?})")]
    BadSignature(String),
    #[error("public key file is malformed: {0}")]
    BadKeyFile(String),
}

impl SignError {
    pub fn code(&self) -> &'static str {
        match self {
            SignError::UnknownKey(_) => "sig_unknown_key",
            SignError::BadSignature(_) => "sig_invalid",
            _ => "sig_malformed",
        }
    }
}

/// Content of a `.sig` file.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct SigFile {
    pub schema: u32,
    pub alg: String,
    pub key_id: String,
    pub sig: String,
}

impl SigFile {
    pub fn parse(bytes: &[u8]) -> Result<SigFile, SignError> {
        if bytes.len() > MAX_SIG_BYTES {
            return Err(SignError::Malformed("too large".into()));
        }
        let s: SigFile =
            serde_json::from_slice(bytes).map_err(|e| SignError::Malformed(e.to_string()))?;
        if s.schema != SIG_SCHEMA {
            return Err(SignError::Malformed(format!("schema {}", s.schema)));
        }
        if s.alg != ALG {
            return Err(SignError::Malformed(format!("alg {:?}", s.alg)));
        }
        Ok(s)
    }

    pub fn signature(&self) -> Result<Signature, SignError> {
        let raw = B64
            .decode(self.sig.as_bytes())
            .map_err(|e| SignError::Malformed(format!("base64: {e}")))?;
        let arr: [u8; 64] = raw
            .try_into()
            .map_err(|_| SignError::Malformed("signature is not 64 bytes".into()))?;
        Ok(Signature::from_bytes(&arr))
    }

    pub fn to_json_bytes(&self) -> Vec<u8> {
        let mut v = serde_json::to_vec(self).expect("sig serialises");
        v.push(b'\n');
        v
    }
}

/// Sign `data` (exact bytes) with `key`.
pub fn sign(data: &[u8], key: &SigningKey, key_id: &str) -> SigFile {
    let sig = key.sign(data);
    SigFile {
        schema: SIG_SCHEMA,
        alg: ALG.into(),
        key_id: key_id.into(),
        sig: B64.encode(sig.to_bytes()),
    }
}

/// New random key (OS CSPRNG).
pub fn generate_key() -> SigningKey {
    let mut seed = zeroize::Zeroizing::new([0u8; 32]);
    getrandom::fill(seed.as_mut()).expect("OS random generator available");
    SigningKey::from_bytes(&seed)
}

pub fn public_key_b64(vk: &VerifyingKey) -> String {
    B64.encode(vk.to_bytes())
}

/// `launcher/keys/feed-keys.pub.json`.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct PublicKeyFile {
    pub schema: u32,
    pub keys: Vec<PublicKeyEntry>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct PublicKeyEntry {
    pub key_id: String,
    pub alg: String,
    pub public_key: String,
}

impl PublicKeyEntry {
    pub fn new(key_id: &str, vk: &VerifyingKey) -> Self {
        Self {
            key_id: key_id.into(),
            alg: ALG.into(),
            public_key: public_key_b64(vk),
        }
    }
}

/// Pinned public keys `{keyId → key}`. Trust comes only from these pins.
#[derive(Debug, Clone, Default)]
pub struct TrustedKeys {
    keys: BTreeMap<String, VerifyingKey>,
}

impl TrustedKeys {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn insert(&mut self, key_id: &str, vk: VerifyingKey) {
        self.keys.insert(key_id.to_string(), vk);
    }

    pub fn len(&self) -> usize {
        self.keys.len()
    }

    pub fn is_empty(&self) -> bool {
        self.keys.is_empty()
    }

    pub fn from_pub_json(bytes: &[u8]) -> Result<Self, SignError> {
        let f: PublicKeyFile =
            serde_json::from_slice(bytes).map_err(|e| SignError::BadKeyFile(e.to_string()))?;
        if f.schema != 1 {
            return Err(SignError::BadKeyFile(format!("schema {}", f.schema)));
        }
        let mut t = Self::new();
        for k in f.keys {
            if k.alg != ALG {
                return Err(SignError::BadKeyFile(format!("alg {:?}", k.alg)));
            }
            let raw = B64
                .decode(k.public_key.as_bytes())
                .map_err(|e| SignError::BadKeyFile(e.to_string()))?;
            let arr: [u8; 32] = raw
                .try_into()
                .map_err(|_| SignError::BadKeyFile("key is not 32 bytes".into()))?;
            let vk =
                VerifyingKey::from_bytes(&arr).map_err(|e| SignError::BadKeyFile(e.to_string()))?;
            t.insert(&k.key_id, vk);
        }
        Ok(t)
    }

    /// Verify `data` against the `.sig` bytes. Returns the key id that signed it.
    pub fn verify(&self, data: &[u8], sig_bytes: &[u8]) -> Result<String, SignError> {
        let s = SigFile::parse(sig_bytes)?;
        let vk = self
            .keys
            .get(&s.key_id)
            .ok_or_else(|| SignError::UnknownKey(s.key_id.clone()))?;
        let sig = s.signature()?;
        vk.verify_strict(data, &sig)
            .map_err(|_| SignError::BadSignature(s.key_id.clone()))?;
        Ok(s.key_id)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn setup() -> (SigningKey, TrustedKeys) {
        let k = generate_key();
        let mut t = TrustedKeys::new();
        t.insert("bb-feed-test", k.verifying_key());
        (k, t)
    }

    #[test]
    fn good_signature_verifies() {
        let (k, t) = setup();
        let data = br#"{"schema":1}"#;
        let s = sign(data, &k, "bb-feed-test").to_json_bytes();
        assert_eq!(t.verify(data, &s).unwrap(), "bb-feed-test");
    }

    #[test]
    fn flipped_byte_in_data_fails() {
        let (k, t) = setup();
        let data = b"exact bytes as downloaded".to_vec();
        let s = sign(&data, &k, "bb-feed-test").to_json_bytes();
        for i in 0..data.len() {
            let mut d = data.clone();
            d[i] ^= 0x01;
            assert_eq!(
                t.verify(&d, &s),
                Err(SignError::BadSignature("bb-feed-test".into()))
            );
        }
        // trailing whitespace changes the bytes too (no canonicalisation)
        let mut d = data.clone();
        d.push(b'\n');
        assert!(t.verify(&d, &s).is_err());
    }

    #[test]
    fn flipped_byte_in_signature_fails() {
        let (k, t) = setup();
        let data = b"payload";
        let mut s = sign(data, &k, "bb-feed-test");
        let mut raw = B64.decode(&s.sig).unwrap();
        raw[10] ^= 0x80;
        s.sig = B64.encode(raw);
        assert_eq!(
            t.verify(data, &s.to_json_bytes()).unwrap_err().code(),
            "sig_invalid"
        );
    }

    #[test]
    fn wrong_key_id_and_wrong_key() {
        let (k, t) = setup();
        let data = b"payload";
        let s = sign(data, &k, "bb-feed-other").to_json_bytes();
        assert_eq!(
            t.verify(data, &s),
            Err(SignError::UnknownKey("bb-feed-other".into()))
        );
        // right key id, different key
        let other = generate_key();
        let s = sign(data, &other, "bb-feed-test").to_json_bytes();
        assert_eq!(t.verify(data, &s).unwrap_err().code(), "sig_invalid");
    }

    #[test]
    fn malformed_sig_files() {
        let (k, t) = setup();
        let data = b"payload";
        let good = sign(data, &k, "bb-feed-test");
        let mut cases: Vec<Vec<u8>> = vec![
            b"".to_vec(),
            b"{}".to_vec(),
            b"not json".to_vec(),
            vec![b' '; MAX_SIG_BYTES + 1],
        ];
        let mut s = good.clone();
        s.alg = "rsa".into();
        cases.push(s.to_json_bytes());
        let mut s = good.clone();
        s.schema = 2;
        cases.push(s.to_json_bytes());
        let mut s = good.clone();
        s.sig = "!!!".into();
        cases.push(s.to_json_bytes());
        let mut s = good.clone();
        s.sig = B64.encode([0u8; 63]);
        cases.push(s.to_json_bytes());
        let mut v: serde_json::Value = serde_json::from_slice(&good.to_json_bytes()).unwrap();
        v["extra"] = serde_json::json!(1);
        cases.push(serde_json::to_vec(&v).unwrap());
        for c in cases {
            assert_eq!(t.verify(data, &c).unwrap_err().code(), "sig_malformed");
        }
    }

    #[test]
    fn empty_trust_refuses_everything() {
        let k = generate_key();
        let t = TrustedKeys::new();
        let s = sign(b"x", &k, "a").to_json_bytes();
        assert!(matches!(t.verify(b"x", &s), Err(SignError::UnknownKey(_))));
    }

    #[test]
    fn pub_json_roundtrip_and_rotation() {
        let a = generate_key();
        let b = generate_key();
        let f = PublicKeyFile {
            schema: 1,
            keys: vec![
                PublicKeyEntry::new("bb-feed-2026a", &a.verifying_key()),
                PublicKeyEntry::new("bb-feed-2027a", &b.verifying_key()),
            ],
        };
        let t = TrustedKeys::from_pub_json(&serde_json::to_vec(&f).unwrap()).unwrap();
        assert_eq!(t.len(), 2);
        // old and new key both accepted during rotation
        for (k, id) in [(&a, "bb-feed-2026a"), (&b, "bb-feed-2027a")] {
            let s = sign(b"m", k, id).to_json_bytes();
            assert_eq!(t.verify(b"m", &s).unwrap(), id);
        }
        assert!(TrustedKeys::from_pub_json(b"{\"schema\":1,\"keys\":[{\"keyId\":\"x\",\"alg\":\"ed25519\",\"publicKey\":\"AAAA\"}]}").is_err());
        assert!(TrustedKeys::from_pub_json(b"{\"schema\":2,\"keys\":[]}").is_err());
    }
}
