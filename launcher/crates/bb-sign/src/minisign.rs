//! The same ed25519 key in minisign format, for the Tauri updater (LAUNCHER.md §2.11, IMPLEMENTATION-NOTES 36, 86).
//!
//! The launcher updater key `bb-updater-2026a` is a raw ed25519 key (DPAPI key file). Tauri's updater plugin
//! (`minisign-verify`) wants a minisign public key and minisign signatures, each base64-encoded once more as a
//! whole text. Nothing is re-generated: the minisign key id is the first 8 bytes of the public key, and the
//! signature uses minisign's legacy `Ed` algorithm (ed25519 over the raw file bytes; the plugin calls
//! `verify(.., allow_legacy = true)`). The trusted comment carries `version:<v>` so the app can turn on
//! `requireSignedVersion` (a replayed old installer under a new version number is refused), plus
//! `rollback:true` for a signed launcher rollback.

use base64::Engine as _;
use base64::engine::general_purpose::STANDARD as B64;
use ed25519_dalek::{Signer, SigningKey, VerifyingKey};

/// minisign key id: the first 8 bytes of the ed25519 public key (deterministic, so the conversion is repeatable).
pub fn key_id(vk: &VerifyingKey) -> [u8; 8] {
    let mut id = [0u8; 8];
    id.copy_from_slice(&vk.to_bytes()[..8]);
    id
}

/// minisign shows the key id as the little-endian u64 in upper-case hex.
pub fn key_id_hex(vk: &VerifyingKey) -> String {
    format!("{:016X}", u64::from_le_bytes(key_id(vk)))
}

/// `minisign.pub` text: untrusted comment + base64("Ed" ‖ key id ‖ public key).
pub fn public_key_text(vk: &VerifyingKey) -> String {
    let mut bin = Vec::with_capacity(42);
    bin.extend_from_slice(b"Ed");
    bin.extend_from_slice(&key_id(vk));
    bin.extend_from_slice(&vk.to_bytes());
    format!(
        "untrusted comment: minisign public key {}\n{}\n",
        key_id_hex(vk),
        B64.encode(bin)
    )
}

/// The string for Tauri's `plugins.updater.pubkey` (base64 of the `minisign.pub` text).
pub fn tauri_pubkey(vk: &VerifyingKey) -> String {
    B64.encode(public_key_text(vk))
}

/// A minisign signature file (legacy `Ed` algorithm) over `data` with the given trusted comment
/// (must be one line, without the `trusted comment: ` prefix).
pub fn signature_text(data: &[u8], key: &SigningKey, trusted_comment: &str) -> String {
    assert!(
        !trusted_comment.contains(['\n', '\r']),
        "trusted comment is one line"
    );
    let vk = key.verifying_key();
    let sig = key.sign(data).to_bytes();
    let mut bin1 = Vec::with_capacity(74);
    bin1.extend_from_slice(b"Ed");
    bin1.extend_from_slice(&key_id(&vk));
    bin1.extend_from_slice(&sig);
    let mut global = Vec::with_capacity(64 + trusted_comment.len());
    global.extend_from_slice(&sig);
    global.extend_from_slice(trusted_comment.as_bytes());
    let gsig = key.sign(&global).to_bytes();
    format!(
        "untrusted comment: signature from bb-publish secret key {}\n{}\ntrusted comment: {}\n{}\n",
        key_id_hex(&vk),
        B64.encode(bin1),
        trusted_comment,
        B64.encode(gsig)
    )
}

/// The string for the update JSON's `signature` field / the `.sig` file next to the installer
/// (base64 of the minisign signature text, as `tauri signer sign` writes it).
pub fn tauri_signature(data: &[u8], key: &SigningKey, trusted_comment: &str) -> String {
    B64.encode(signature_text(data, key, trusted_comment))
}

/// The trusted comment of a Tauri signature string (no verification: callers use it only after the
/// updater plugin verified the signature, whose global signature covers this comment).
pub fn trusted_comment_of(tauri_sig: &str) -> Option<String> {
    let text = String::from_utf8(B64.decode(tauri_sig.trim()).ok()?).ok()?;
    text.lines()
        .find_map(|l| l.strip_prefix("trusted comment: "))
        .map(str::to_string)
}

/// `key:value` field of a trusted comment (`timestamp:…\tfile:…\tversion:…`).
pub fn comment_field<'a>(comment: &'a str, key: &str) -> Option<&'a str> {
    comment
        .split('\t')
        .find_map(|f| f.strip_prefix(key)?.strip_prefix(':'))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn key() -> SigningKey {
        SigningKey::from_bytes(&[7u8; 32])
    }

    #[test]
    fn verifies_with_the_updater_plugins_verifier() {
        // minisign-verify is the crate tauri-plugin-updater uses; same decode + verify path
        let k = key();
        let pk_text =
            String::from_utf8(B64.decode(tauri_pubkey(&k.verifying_key())).unwrap()).unwrap();
        let pk = minisign_verify::PublicKey::decode(&pk_text).unwrap();
        let data = b"installer bytes";
        let comment = "timestamp:1794436571\tfile:Bronzebeard_0.3.1_x64-setup.exe\tversion:0.3.1";
        let sig_b64 = tauri_signature(data, &k, comment);
        let sig_text = String::from_utf8(B64.decode(&sig_b64).unwrap()).unwrap();
        let sig = minisign_verify::Signature::decode(&sig_text).unwrap();
        pk.verify(data, &sig, true).unwrap();
        assert_eq!(sig.trusted_comment(), comment);
        assert!(
            pk.verify(b"installer bytez", &sig, true).is_err(),
            "flipped data refused"
        );
        // a changed trusted comment (e.g. another version) breaks the global signature
        let forged = sig_text.replace("version:0.3.1", "version:9.9.9");
        let sig2 = minisign_verify::Signature::decode(&forged).unwrap();
        assert!(
            pk.verify(data, &sig2, true).is_err(),
            "forged comment refused"
        );
        // another key is refused (key id differs)
        let other = SigningKey::from_bytes(&[8u8; 32]);
        let sig3 = minisign_verify::Signature::decode(
            &String::from_utf8(B64.decode(tauri_signature(data, &other, comment)).unwrap())
                .unwrap(),
        )
        .unwrap();
        assert!(pk.verify(data, &sig3, true).is_err());
        assert_eq!(trusted_comment_of(&sig_b64).as_deref(), Some(comment));
        assert_eq!(comment_field(comment, "version"), Some("0.3.1"));
        assert_eq!(comment_field(comment, "rollback"), None);
    }

    #[test]
    fn pinned_updater_key_converts() {
        // keys/updater-keys.pub.json (bb-updater-2026a) as Tauri pubkey: stable output
        let raw = B64
            .decode("2H5dRDG5N/qzLFW+8ZnLlP1rGdintCfv5Tr0ikxFvBg=")
            .unwrap();
        let vk = VerifyingKey::from_bytes(&raw.try_into().unwrap()).unwrap();
        let text = public_key_text(&vk);
        assert!(text.starts_with("untrusted comment: minisign public key "));
        assert!(text.lines().nth(1).unwrap().starts_with("RW"), "{text}");
        minisign_verify::PublicKey::decode(&text).unwrap();
    }
}
