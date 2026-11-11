//! Private key files (§4.3 keygen, §4.5 key management).
//!
//! The private key is never stored in clear: either DPAPI (Windows, CurrentUser) or
//! scrypt + XChaCha20-Poly1305 with a passphrase (Linux / portable). The publisher refuses to
//! read or write a key inside a git work tree.

use std::path::{Path, PathBuf};

use base64::Engine as _;
use base64::engine::general_purpose::STANDARD as B64;
use chacha20poly1305::aead::{Aead, KeyInit};
use chacha20poly1305::{Key, XChaCha20Poly1305, XNonce};
use ed25519_dalek::SigningKey;
use serde::{Deserialize, Serialize};
use thiserror::Error;
use zeroize::Zeroizing;

use crate::{ALG, PublicKeyEntry, dpapi};

const DPAPI_ENTROPY: &[u8] = b"bronzebeard-feed-signing-key-v1";
/// scrypt cost used by `keygen` (2^15 × 8 × 128 B = 32 MiB).
pub const DEFAULT_LOG_N: u8 = 15;

#[derive(Debug, Error)]
pub enum KeyFileError {
    #[error("key file IO error: {0}")]
    Io(#[from] std::io::Error),
    #[error("key file is malformed: {0}")]
    Malformed(String),
    #[error("wrong passphrase or damaged key file")]
    Decrypt,
    #[error("a passphrase is required for this key file")]
    NeedPassphrase,
    #[error("DPAPI: {0}")]
    Dpapi(#[from] dpapi::DpapiError),
    #[error("refusing to use a key inside a git work tree ({0})")]
    InsideGit(PathBuf),
    #[error("key file already exists: {0}")]
    Exists(PathBuf),
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(tag = "kind", rename_all = "kebab-case")]
pub enum Protection {
    Dpapi {
        blob: String,
    },
    #[serde(rename = "scrypt-xchacha20poly1305")]
    Scrypt {
        #[serde(rename = "logN")]
        log_n: u8,
        r: u32,
        p: u32,
        salt: String,
        nonce: String,
        ciphertext: String,
    },
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct SecretKeyFile {
    pub schema: u32,
    pub key_id: String,
    pub alg: String,
    pub public_key: String,
    pub protection: Protection,
}

fn rand_bytes<const N: usize>() -> [u8; N] {
    let mut b = [0u8; N];
    getrandom::fill(&mut b).expect("OS random generator available");
    b
}

fn derive(
    pass: &[u8],
    salt: &[u8],
    log_n: u8,
    r: u32,
    p: u32,
) -> Result<Zeroizing<[u8; 32]>, KeyFileError> {
    let params = scrypt::Params::new(log_n, r, p, 32)
        .map_err(|e| KeyFileError::Malformed(format!("scrypt params: {e}")))?;
    let mut k = Zeroizing::new([0u8; 32]);
    scrypt::scrypt(pass, salt, &params, k.as_mut())
        .map_err(|e| KeyFileError::Malformed(format!("scrypt: {e}")))?;
    Ok(k)
}

impl SecretKeyFile {
    pub fn seal_passphrase(
        key: &SigningKey,
        key_id: &str,
        pass: &[u8],
        log_n: u8,
    ) -> Result<Self, KeyFileError> {
        let salt: [u8; 16] = rand_bytes();
        let nonce: [u8; 24] = rand_bytes();
        let (r, p) = (8, 1);
        let k = derive(pass, &salt, log_n, r, p)?;
        let cipher = XChaCha20Poly1305::new(Key::from_slice(k.as_ref()));
        let ct = cipher
            .encrypt(XNonce::from_slice(&nonce), key.to_bytes().as_ref())
            .map_err(|_| KeyFileError::Decrypt)?;
        Ok(Self {
            schema: 1,
            key_id: key_id.into(),
            alg: ALG.into(),
            public_key: crate::public_key_b64(&key.verifying_key()),
            protection: Protection::Scrypt {
                log_n,
                r,
                p,
                salt: B64.encode(salt),
                nonce: B64.encode(nonce),
                ciphertext: B64.encode(ct),
            },
        })
    }

    pub fn seal_dpapi(key: &SigningKey, key_id: &str) -> Result<Self, KeyFileError> {
        let seed = Zeroizing::new(key.to_bytes());
        let blob = dpapi::protect(seed.as_ref(), DPAPI_ENTROPY)?;
        Ok(Self {
            schema: 1,
            key_id: key_id.into(),
            alg: ALG.into(),
            public_key: crate::public_key_b64(&key.verifying_key()),
            protection: Protection::Dpapi {
                blob: B64.encode(blob),
            },
        })
    }

    pub fn open(&self, pass: Option<&[u8]>) -> Result<SigningKey, KeyFileError> {
        if self.schema != 1 || self.alg != ALG {
            return Err(KeyFileError::Malformed("schema/alg".into()));
        }
        let dec = |s: &str| {
            B64.decode(s.as_bytes())
                .map_err(|e| KeyFileError::Malformed(e.to_string()))
        };
        let seed: Zeroizing<Vec<u8>> = match &self.protection {
            Protection::Dpapi { blob } => {
                Zeroizing::new(dpapi::unprotect(&dec(blob)?, DPAPI_ENTROPY)?)
            }
            Protection::Scrypt {
                log_n,
                r,
                p,
                salt,
                nonce,
                ciphertext,
            } => {
                let pass = pass.ok_or(KeyFileError::NeedPassphrase)?;
                let k = derive(pass, &dec(salt)?, *log_n, *r, *p)?;
                let nonce = dec(nonce)?;
                if nonce.len() != 24 {
                    return Err(KeyFileError::Malformed("nonce".into()));
                }
                let cipher = XChaCha20Poly1305::new(Key::from_slice(k.as_ref()));
                Zeroizing::new(
                    cipher
                        .decrypt(XNonce::from_slice(&nonce), dec(ciphertext)?.as_ref())
                        .map_err(|_| KeyFileError::Decrypt)?,
                )
            }
        };
        let arr: [u8; 32] = seed
            .as_slice()
            .try_into()
            .map_err(|_| KeyFileError::Malformed("seed length".into()))?;
        let key = SigningKey::from_bytes(&arr);
        if crate::public_key_b64(&key.verifying_key()) != self.public_key {
            return Err(KeyFileError::Malformed(
                "public key does not match private key".into(),
            ));
        }
        Ok(key)
    }

    pub fn public_entry(&self) -> PublicKeyEntry {
        PublicKeyEntry {
            key_id: self.key_id.clone(),
            alg: self.alg.clone(),
            public_key: self.public_key.clone(),
        }
    }

    pub fn needs_passphrase(&self) -> bool {
        matches!(self.protection, Protection::Scrypt { .. })
    }
}

/// Error if `path` (or its nearest existing ancestor) is inside a git work tree.
pub fn ensure_outside_git(path: &Path) -> Result<(), KeyFileError> {
    let abs = std::path::absolute(path)?;
    for anc in abs.ancestors() {
        if anc.join(".git").exists() {
            return Err(KeyFileError::InsideGit(anc.to_path_buf()));
        }
    }
    Ok(())
}

pub fn read_key_file(path: &Path) -> Result<SecretKeyFile, KeyFileError> {
    ensure_outside_git(path)?;
    let bytes = std::fs::read(path)?;
    serde_json::from_slice(&bytes).map_err(|e| KeyFileError::Malformed(e.to_string()))
}

pub fn write_key_file(path: &Path, f: &SecretKeyFile) -> Result<(), KeyFileError> {
    ensure_outside_git(path)?;
    if path.exists() {
        return Err(KeyFileError::Exists(path.to_path_buf()));
    }
    if let Some(dir) = path.parent() {
        std::fs::create_dir_all(dir)?;
    }
    let mut bytes = serde_json::to_vec_pretty(f).expect("key file serialises");
    bytes.push(b'\n');
    let tmp = path.with_extension("tmp");
    std::fs::write(&tmp, &bytes)?;
    std::fs::rename(&tmp, path)?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn passphrase_roundtrip_and_wrong_passphrase() {
        let k = crate::generate_key();
        let f = SecretKeyFile::seal_passphrase(&k, "bb-feed-test", b"correct horse", 10).unwrap();
        let json = serde_json::to_string(&f).unwrap();
        assert!(!json.contains(&B64.encode(k.to_bytes())));
        let back: SecretKeyFile = serde_json::from_str(&json).unwrap();
        assert_eq!(
            back.open(Some(b"correct horse")).unwrap().to_bytes(),
            k.to_bytes()
        );
        assert!(matches!(
            back.open(Some(b"wrong")),
            Err(KeyFileError::Decrypt)
        ));
        assert!(matches!(back.open(None), Err(KeyFileError::NeedPassphrase)));
    }

    #[test]
    fn tampered_ciphertext_or_public_key_refused() {
        let k = crate::generate_key();
        let mut f = SecretKeyFile::seal_passphrase(&k, "id", b"pw", 10).unwrap();
        if let Protection::Scrypt { ciphertext, .. } = &mut f.protection {
            let mut raw = B64.decode(&*ciphertext).unwrap();
            raw[0] ^= 1;
            *ciphertext = B64.encode(raw);
        }
        assert!(matches!(f.open(Some(b"pw")), Err(KeyFileError::Decrypt)));
        let mut g = SecretKeyFile::seal_passphrase(&k, "id", b"pw", 10).unwrap();
        g.public_key = crate::public_key_b64(&crate::generate_key().verifying_key());
        assert!(matches!(
            g.open(Some(b"pw")),
            Err(KeyFileError::Malformed(_))
        ));
    }

    #[cfg(windows)]
    #[test]
    fn dpapi_roundtrip() {
        let k = crate::generate_key();
        let f = SecretKeyFile::seal_dpapi(&k, "id").unwrap();
        assert!(!f.needs_passphrase());
        assert_eq!(f.open(None).unwrap().to_bytes(), k.to_bytes());
    }

    #[test]
    fn refuses_git_work_tree() {
        let d = tempfile::tempdir().unwrap();
        std::fs::create_dir(d.path().join(".git")).unwrap();
        let p = d.path().join("keys").join("k.json");
        let k = crate::generate_key();
        let f = SecretKeyFile::seal_passphrase(&k, "id", b"pw", 10).unwrap();
        assert!(matches!(
            write_key_file(&p, &f),
            Err(KeyFileError::InsideGit(_))
        ));
        let e = tempfile::tempdir().unwrap();
        let q = e.path().join("k.json");
        write_key_file(&q, &f).unwrap();
        assert!(matches!(
            write_key_file(&q, &f),
            Err(KeyFileError::Exists(_))
        ));
        let back = read_key_file(&q).unwrap();
        assert_eq!(back.open(Some(b"pw")).unwrap().to_bytes(), k.to_bytes());
    }
}
