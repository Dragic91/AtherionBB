//! Signature compatibility across the ed25519-dalek 2.2.0 -> 3.0.0 (curve25519-dalek 4.1.3 -> 5.1.0) upgrade.
//! The vectors below were produced by bb-sign on ed25519-dalek 2.2.0 (2026-11-30, before the bump): seed [0x42; 32],
//! its public key, the detached .sig over the exact manifest bytes below, and a passphrase-protected key file
//! (scrypt logN 10, passphrase "golden passphrase"). Every signed manifest and every key file in the feed was made
//! the same way, so these must keep verifying / opening after the upgrade.

const SEED: [u8; 32] = [0x42; 32];
const KEY_ID: &str = "bb-golden-2026";
const PUB_B64: &str = "IVL40Zt5HSRFMkLhXy6rbLfP+ntqXtMAl5YOBpiB2xI=";
const MANIFEST: &[u8] = br#"{"schema":1,"product":"bronzebeard-client","channel":"test","version":"0.4.28","sequence":42,"createdAt":"2026-11-30T12:00:00Z","files":[{"path":"Ascension.exe","size":7694848,"sha256":"0000000000000000000000000000000000000000000000000000000000000000","mode":"required","origin":"client"}]}
"#;
const SIG_V2: &str = r#"{"schema":1,"alg":"ed25519","keyId":"bb-golden-2026","sig":"DqxBbxzMSnRxOBkYJynCaKIXql44jY2doEBFNoniY3XSU2NdkN64jVm9qtUDB3fb4tNVlQbQ/JBICxi5rPQoDw=="}
"#;
const KEYFILE_V2: &str = r#"{"schema":1,"keyId":"bb-golden-2026","alg":"ed25519","publicKey":"IVL40Zt5HSRFMkLhXy6rbLfP+ntqXtMAl5YOBpiB2xI=","protection":{"kind":"scrypt-xchacha20poly1305","logN":10,"r":8,"p":1,"salt":"zOM1azoXZe3Dv60BYqbAPA==","nonce":"lmiTXT84k4IEW/HCQn7pQ7tp9euoespy","ciphertext":"uaMXFdj3MD7oe3h3aNP4YvurWJMizkj2b24kD3mOaK0RrsQ8+GLmYUGzhFdQqnB3"}}"#;

fn pinned() -> bb_sign::TrustedKeys {
    let pub_json = format!(
        r#"{{"schema":1,"keys":[{{"keyId":"{KEY_ID}","alg":"ed25519","publicKey":"{PUB_B64}"}}]}}"#
    );
    bb_sign::TrustedKeys::from_pub_json(pub_json.as_bytes()).unwrap()
}

#[test]
fn manifest_signed_with_dalek2_still_verifies() {
    assert_eq!(
        pinned().verify(MANIFEST, SIG_V2.as_bytes()).unwrap(),
        KEY_ID
    );
    // one changed byte in the manifest or the signature is refused
    let mut m = MANIFEST.to_vec();
    m[20] ^= 1;
    assert_eq!(
        pinned().verify(&m, SIG_V2.as_bytes()).unwrap_err().code(),
        "sig_invalid"
    );
    let bad = SIG_V2.replace("DqxB", "DqxC");
    assert!(pinned().verify(MANIFEST, bad.as_bytes()).is_err());
}

#[test]
fn same_seed_gives_the_same_public_key_and_byte_identical_signature() {
    let k = bb_sign::ed25519_dalek::SigningKey::from_bytes(&SEED);
    assert_eq!(bb_sign::public_key_b64(&k.verifying_key()), PUB_B64);
    // Ed25519 is deterministic (RFC 8032): the new library must reproduce the old signature exactly
    let now = bb_sign::sign(MANIFEST, &k, KEY_ID).to_json_bytes();
    assert_eq!(String::from_utf8(now).unwrap(), SIG_V2);
}

#[test]
fn key_file_sealed_with_dalek2_still_opens() {
    let f: bb_sign::keyfile::SecretKeyFile = serde_json::from_str(KEYFILE_V2).unwrap();
    let k = f.open(Some(b"golden passphrase")).unwrap();
    assert_eq!(k.to_bytes(), SEED);
    assert_eq!(bb_sign::public_key_b64(&k.verifying_key()), PUB_B64);
    assert!(f.open(Some(b"wrong")).is_err());
}
