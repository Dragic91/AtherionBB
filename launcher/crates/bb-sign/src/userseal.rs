//! Per-user protection of the launcher's small local secrets (saved sign-in sessions, the device token).
//!
//! - Windows: exactly [`crate::dpapi`] (CurrentUser scope, same blobs as before, so existing files keep working).
//! - Elsewhere (Linux): XChaCha20-Poly1305 with a random 32-byte key in `<key dir>/userseal.key` (created once with
//!   mode 0600 in a 0700 folder). The `entropy` is the AEAD associated data, so a blob made for one purpose does not
//!   open as another. Like DPAPI this binds the data to the user account's files, not to a password: it stops a
//!   copied session file from working elsewhere, not malware running as the same user. A desktop keyring
//!   (Secret Service) would be stronger; not used to keep the Linux build free of D-Bus dependencies (UNVERIFIED
//!   whether every target desktop offers one).
//!
//! Never used for the release-signing keys ([`crate::keyfile`] keeps requiring real DPAPI or a passphrase).

use std::path::{Path, PathBuf};
use std::sync::OnceLock;

use thiserror::Error;

#[derive(Debug, Error, Clone, PartialEq, Eq)]
pub enum SealError {
    #[error("{0}")]
    Dpapi(#[from] crate::dpapi::DpapiError),
    #[error("the local key file could not be used ({0})")]
    Key(String),
    #[error("the protected data is corrupt or was made for another user or purpose")]
    Open,
}

static KEY_DIR: OnceLock<PathBuf> = OnceLock::new();

/// Where the non-Windows key file lives (the launcher's config folder; set once at start-up, before any seal/open).
/// Without it: `$XDG_CONFIG_HOME/Bronzebeard/Launcher` (default `~/.config/…`). Ignored on Windows.
pub fn set_key_dir(dir: &Path) {
    let _ = KEY_DIR.set(dir.to_path_buf());
}

#[cfg_attr(windows, allow(dead_code))]
fn key_dir() -> PathBuf {
    KEY_DIR.get().cloned().unwrap_or_else(|| {
        let v = |k: &str| {
            std::env::var_os(k)
                .filter(|s| !s.is_empty())
                .map(PathBuf::from)
        };
        v("XDG_CONFIG_HOME")
            .or_else(|| v("HOME").map(|h| h.join(".config")))
            .unwrap_or_else(|| PathBuf::from("."))
            .join("Bronzebeard")
            .join("Launcher")
    })
}

#[cfg(windows)]
pub fn seal(plain: &[u8], entropy: &[u8]) -> Result<Vec<u8>, SealError> {
    Ok(crate::dpapi::protect(plain, entropy)?)
}

#[cfg(windows)]
pub fn open(blob: &[u8], entropy: &[u8]) -> Result<Vec<u8>, SealError> {
    Ok(crate::dpapi::unprotect(blob, entropy)?)
}

#[cfg(not(windows))]
pub fn seal(plain: &[u8], entropy: &[u8]) -> Result<Vec<u8>, SealError> {
    imp::seal_with(&*imp::load_or_create_key(&key_dir())?, plain, entropy)
}

#[cfg(not(windows))]
pub fn open(blob: &[u8], entropy: &[u8]) -> Result<Vec<u8>, SealError> {
    let key = imp::load_key(&key_dir())?.ok_or(SealError::Open)?;
    imp::open_with(&key, blob, entropy)
}

#[cfg_attr(windows, allow(dead_code))]
mod imp {
    use super::SealError;
    use chacha20poly1305::aead::{Aead, KeyInit, Payload};
    use chacha20poly1305::{Key, XChaCha20Poly1305, XNonce};
    use std::path::Path;
    use zeroize::Zeroizing;

    pub const MAGIC: &[u8; 5] = b"BBUS1";
    pub const KEY_FILE: &str = "userseal.key";

    pub fn load_key(dir: &Path) -> Result<Option<Zeroizing<[u8; 32]>>, SealError> {
        match std::fs::read(dir.join(KEY_FILE)) {
            Ok(b) if b.len() == 32 => {
                let mut k = Zeroizing::new([0u8; 32]);
                k.copy_from_slice(&b);
                Ok(Some(k))
            }
            Ok(_) => Err(SealError::Key("userseal.key has the wrong size".into())),
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(None),
            Err(e) => Err(SealError::Key(e.to_string())),
        }
    }

    pub fn load_or_create_key(dir: &Path) -> Result<Zeroizing<[u8; 32]>, SealError> {
        if let Some(k) = load_key(dir)? {
            return Ok(k);
        }
        std::fs::create_dir_all(dir).map_err(|e| SealError::Key(e.to_string()))?;
        let mut k = Zeroizing::new([0u8; 32]);
        getrandom::fill(k.as_mut()).map_err(|e| SealError::Key(e.to_string()))?;
        let path = dir.join(KEY_FILE);
        let mut o = std::fs::OpenOptions::new();
        o.write(true).create_new(true);
        #[cfg(unix)]
        {
            use std::os::unix::fs::{OpenOptionsExt, PermissionsExt};
            o.mode(0o600);
            let _ = std::fs::set_permissions(dir, std::fs::Permissions::from_mode(0o700));
        }
        match o.open(&path) {
            Ok(mut f) => {
                use std::io::Write;
                f.write_all(k.as_ref())
                    .and_then(|_| f.sync_all())
                    .map_err(|e| SealError::Key(e.to_string()))?;
                Ok(k)
            }
            // another launcher instance won the race: use its key
            Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => {
                load_key(dir)?.ok_or_else(|| SealError::Key("userseal.key vanished".into()))
            }
            Err(e) => Err(SealError::Key(e.to_string())),
        }
    }

    pub fn seal_with(key: &[u8; 32], plain: &[u8], aad: &[u8]) -> Result<Vec<u8>, SealError> {
        let c = XChaCha20Poly1305::new(Key::from_slice(key));
        let mut nonce = [0u8; 24];
        getrandom::fill(&mut nonce).map_err(|e| SealError::Key(e.to_string()))?;
        let ct = c
            .encrypt(XNonce::from_slice(&nonce), Payload { msg: plain, aad })
            .map_err(|_| SealError::Open)?;
        let mut out = Vec::with_capacity(MAGIC.len() + nonce.len() + ct.len());
        out.extend_from_slice(MAGIC);
        out.extend_from_slice(&nonce);
        out.extend_from_slice(&ct);
        Ok(out)
    }

    pub fn open_with(key: &[u8; 32], blob: &[u8], aad: &[u8]) -> Result<Vec<u8>, SealError> {
        let body = blob.strip_prefix(MAGIC.as_slice()).ok_or(SealError::Open)?;
        if body.len() < 24 + 16 {
            return Err(SealError::Open);
        }
        let (nonce, ct) = body.split_at(24);
        XChaCha20Poly1305::new(Key::from_slice(key))
            .decrypt(XNonce::from_slice(nonce), Payload { msg: ct, aad })
            .map_err(|_| SealError::Open)
    }
}

#[cfg(test)]
mod tests {
    use super::imp::*;

    #[test]
    fn roundtrip_tamper_and_purpose_bound() {
        let d = tempfile::tempdir().unwrap();
        let k = load_or_create_key(d.path()).unwrap();
        assert_eq!(
            &*load_or_create_key(d.path()).unwrap(),
            &*k,
            "key is reused"
        );
        let blob = seal_with(&k, b"secret", b"purpose-a").unwrap();
        assert!(!blob.windows(6).any(|w| w == b"secret"));
        assert_eq!(open_with(&k, &blob, b"purpose-a").unwrap(), b"secret");
        assert!(open_with(&k, &blob, b"purpose-b").is_err());
        let mut t = blob.clone();
        let n = t.len() - 3;
        t[n] ^= 1;
        assert!(open_with(&k, &t, b"purpose-a").is_err());
        assert!(open_with(&k, b"BBUS1short", b"purpose-a").is_err());
        let other = [7u8; 32];
        assert!(open_with(&other, &blob, b"purpose-a").is_err());
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            let m = std::fs::metadata(d.path().join(KEY_FILE))
                .unwrap()
                .permissions()
                .mode();
            assert_eq!(m & 0o777, 0o600);
        }
    }
}
