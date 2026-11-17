//! Two-factor authentication for the website and launcher sign-in: TOTP (RFC 6238 over RFC 4226 HOTP; HMAC-SHA-1,
//! 6 digits, 30 s steps, ±1 step), secrets sealed with the server key, one-time recovery codes. The game login is not
//! affected (the 3.3.5a client cannot send a token; the core's `account.totp_secret` is never read or written).

use chacha20poly1305::aead::{Aead, KeyInit, Payload};
use chacha20poly1305::{ChaCha20Poly1305, Nonce};
use hmac::{Hmac, Mac};
use rand::rngs::OsRng;
use rand::RngCore;
use sha1::Sha1;
use subtle::ConstantTimeEq;

pub const ISSUER: &str = "Atherion";
pub const DIGITS: u32 = 6;
pub const PERIOD: i64 = 30;
/// Accepted clock drift in steps on each side.
pub const SKEW: i64 = 1;
pub const SECRET_LEN: usize = 20;
pub const RECOVERY_CODES: usize = 10;

const B32: &[u8; 32] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";

/// RFC 4648 base32, no padding.
pub fn base32_encode(data: &[u8]) -> String {
    let mut out = String::with_capacity(data.len().div_ceil(5) * 8);
    let (mut buf, mut bits) = (0u32, 0u32);
    for &b in data {
        buf = (buf << 8) | u32::from(b);
        bits += 8;
        while bits >= 5 {
            bits -= 5;
            out.push(B32[((buf >> bits) & 31) as usize] as char);
        }
    }
    if bits > 0 {
        out.push(B32[((buf << (5 - bits)) & 31) as usize] as char);
    }
    out
}

/// RFC 4648 base32; case, spaces, dashes and padding are ignored.
pub fn base32_decode(s: &str) -> Option<Vec<u8>> {
    let mut out = Vec::with_capacity(s.len() * 5 / 8);
    let (mut buf, mut bits) = (0u32, 0u32);
    for c in s.chars().filter(|c| !matches!(c, ' ' | '-' | '=')) {
        let v = B32.iter().position(|&x| x as char == c.to_ascii_uppercase())? as u32;
        buf = (buf << 5) | v;
        bits += 5;
        if bits >= 8 {
            bits -= 8;
            out.push((buf >> bits) as u8);
        }
    }
    Some(out)
}

/// RFC 4226 HOTP with HMAC-SHA-1 and dynamic truncation.
pub fn hotp(secret: &[u8], counter: u64, digits: u32) -> u32 {
    let mut m = <Hmac<Sha1> as Mac>::new_from_slice(secret).expect("any key length");
    m.update(&counter.to_be_bytes());
    let h = m.finalize().into_bytes();
    let o = (h[19] & 0x0f) as usize;
    let bin = u32::from_be_bytes([h[o] & 0x7f, h[o + 1], h[o + 2], h[o + 3]]);
    bin % 10u32.pow(digits)
}

/// Time step of a Unix time.
pub fn step_of(unix: i64) -> i64 {
    unix.div_euclid(PERIOD)
}

/// The zero-padded 6-digit code for a Unix time.
pub fn code_at(secret: &[u8], unix: i64) -> String {
    format!("{:0width$}", hotp(secret, step_of(unix) as u64, DIGITS), width = DIGITS as usize)
}

/// The step a 6-digit `code` matches within ±[`SKEW`] of `unix`, newer than `last_step` (a used step never verifies
/// again). Every candidate is compared in constant time.
pub fn verify(secret: &[u8], code: &str, unix: i64, last_step: Option<i64>) -> Option<i64> {
    let code = code.trim();
    if code.len() != DIGITS as usize || !code.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    let now = step_of(unix);
    let mut found = None;
    for s in (now - SKEW)..=(now + SKEW) {
        if s < 0 {
            continue;
        }
        let want = format!("{:0width$}", hotp(secret, s as u64, DIGITS), width = DIGITS as usize);
        if bool::from(want.as_bytes().ct_eq(code.as_bytes())) && last_step.is_none_or(|l| s > l) && found.is_none() {
            found = Some(s);
        }
    }
    found
}

pub fn new_secret() -> [u8; SECRET_LEN] {
    let mut s = [0u8; SECRET_LEN];
    OsRng.fill_bytes(&mut s);
    s
}

/// `otpauth://totp/Atherion:<account>?secret=…&issuer=Atherion&algorithm=SHA1&digits=6&period=30`.
pub fn otpauth_uri(account: &str, secret_b32: &str) -> String {
    let label = format!("{ISSUER}:{account}");
    format!(
        "otpauth://totp/{}?secret={secret_b32}&issuer={}&algorithm=SHA1&digits={DIGITS}&period={PERIOD}",
        pct(&label),
        pct(ISSUER)
    )
}

fn pct(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    for b in s.bytes() {
        if b.is_ascii_alphanumeric() || matches!(b, b'-' | b'.' | b'_' | b'~' | b':') {
            out.push(b as char);
        } else {
            out.push_str(&format!("%{b:02X}"));
        }
    }
    out
}

/// Seal a secret: `nonce(12) ‖ ChaCha20-Poly1305(key, secret, aad = account id)`, so a sealed value is bound to its
/// account.
pub fn seal(key: &[u8; 32], account_id: u32, secret: &[u8]) -> Vec<u8> {
    let mut nonce = [0u8; 12];
    OsRng.fill_bytes(&mut nonce);
    let aad = account_id.to_be_bytes();
    let ct = ChaCha20Poly1305::new(key.into())
        .encrypt(Nonce::from_slice(&nonce), Payload { msg: secret, aad: &aad })
        .expect("encrypt");
    let mut out = nonce.to_vec();
    out.extend_from_slice(&ct);
    out
}

/// Open a value made by [`seal`]; `None` when the key, account or bytes differ.
pub fn open(key: &[u8; 32], account_id: u32, sealed: &[u8]) -> Option<zeroize::Zeroizing<Vec<u8>>> {
    if sealed.len() < 12 + 16 {
        return None;
    }
    let (nonce, ct) = sealed.split_at(12);
    let aad = account_id.to_be_bytes();
    ChaCha20Poly1305::new(key.into())
        .decrypt(Nonce::from_slice(nonce), Payload { msg: ct, aad: &aad })
        .ok()
        .map(zeroize::Zeroizing::new)
}

/// A recovery code: 50 random bits as `XXXXX-XXXXX` (base32 alphabet).
pub fn new_recovery_code() -> String {
    let mut b = [0u8; 7];
    OsRng.fill_bytes(&mut b);
    let s = base32_encode(&b);
    format!("{}-{}", &s[..5], &s[5..10])
}

/// Canonical form for hashing: upper case, base32 characters only.
pub fn normalize_recovery_code(code: &str) -> Option<String> {
    let c: String = code.chars().filter(|c| !matches!(c, ' ' | '-')).map(|c| c.to_ascii_uppercase()).collect();
    (c.len() == 10 && c.bytes().all(|b| B32.contains(&b))).then_some(c)
}

/// Keyed hash of a recovery code (the only form stored).
pub fn recovery_hash(key: &[u8; 32], account_id: u32, normalized: &str) -> [u8; 32] {
    let mut m = <crate::security::HmacSha256 as Mac>::new_from_slice(key).expect("any key length");
    m.update(&account_id.to_be_bytes());
    m.update(normalized.as_bytes());
    m.finalize().into_bytes().into()
}

#[cfg(test)]
mod tests {
    use super::*;

    /// RFC 6238 Appendix B, SHA-1 rows (8 digits, seed "12345678901234567890").
    #[test]
    fn rfc6238_sha1_vectors() {
        let seed = b"12345678901234567890";
        for (t, want) in [
            (59i64, 94287082u32),
            (1111111109, 7081804),
            (1111111111, 14050471),
            (1234567890, 89005924),
            (2000000000, 69279037),
            (20000000000, 65353130),
        ] {
            assert_eq!(hotp(seed, step_of(t) as u64, 8), want, "T={t}");
        }
        assert_eq!(code_at(seed, 59), "287082");
        assert_eq!(code_at(seed, 1111111109), "081804");
    }

    /// RFC 4226 Appendix D.
    #[test]
    fn rfc4226_hotp_vectors() {
        let want = [755224, 287082, 359152, 969429, 338314, 254676, 287922, 162583, 399871, 520489];
        for (c, w) in want.iter().enumerate() {
            assert_eq!(hotp(b"12345678901234567890", c as u64, 6), *w);
        }
    }

    #[test]
    fn base32_round_trip_and_rfc4648_vectors() {
        for (raw, enc) in [
            ("", ""),
            ("f", "MY"),
            ("fo", "MZXQ"),
            ("foo", "MZXW6"),
            ("foob", "MZXW6YQ"),
            ("fooba", "MZXW6YTB"),
            ("foobar", "MZXW6YTBOI"),
        ] {
            assert_eq!(base32_encode(raw.as_bytes()), enc);
            assert_eq!(base32_decode(enc).unwrap(), raw.as_bytes());
        }
        assert_eq!(base32_decode("mzxw 6ytb-oi======").unwrap(), b"foobar");
        assert!(base32_decode("MZ1W").is_none());
        let s = new_secret();
        assert_eq!(base32_encode(&s).len(), 32);
        assert_eq!(base32_decode(&base32_encode(&s)).unwrap(), s);
    }

    #[test]
    fn verify_window_and_replay() {
        let k = b"12345678901234567890";
        let t = 1_800_000_015;
        let now = step_of(t);
        assert_eq!(verify(k, &code_at(k, t), t, None), Some(now));
        assert_eq!(verify(k, &code_at(k, t - 30), t, None), Some(now - 1));
        assert_eq!(verify(k, &code_at(k, t + 30), t, None), Some(now + 1));
        assert_eq!(verify(k, &code_at(k, t - 60), t, None), None);
        assert_eq!(verify(k, &code_at(k, t + 60), t, None), None);
        // a used step (or an older one) never verifies again
        assert_eq!(verify(k, &code_at(k, t), t, Some(now)), None);
        assert_eq!(verify(k, &code_at(k, t - 30), t, Some(now - 1)), None);
        assert_eq!(verify(k, &code_at(k, t + 30), t, Some(now)), Some(now + 1));
        for bad in ["", "12345", "1234567", "12a456", " "] {
            assert_eq!(verify(k, bad, t, None), None, "{bad:?}");
        }
    }

    #[test]
    fn otpauth_uri_format() {
        assert_eq!(
            otpauth_uri("BB PLAYER", "JBSWY3DPEHPK3PXP"),
            "otpauth://totp/Atherion:BB%20PLAYER?secret=JBSWY3DPEHPK3PXP&issuer=Atherion&algorithm=SHA1&digits=6&period=30"
        );
    }

    #[test]
    fn sealed_secrets_are_bound_to_key_and_account() {
        let k1 = [1u8; 32];
        let k2 = [2u8; 32];
        let s = new_secret();
        let a = seal(&k1, 7, &s);
        let b = seal(&k1, 7, &s);
        assert_ne!(a, b, "fresh nonce");
        assert_eq!(open(&k1, 7, &a).unwrap().as_slice(), &s);
        assert!(open(&k2, 7, &a).is_none());
        assert!(open(&k1, 8, &a).is_none());
        let mut t = a.clone();
        *t.last_mut().unwrap() ^= 1;
        assert!(open(&k1, 7, &t).is_none());
        assert!(open(&k1, 7, &a[..10]).is_none());
    }

    #[test]
    fn recovery_codes() {
        let c = new_recovery_code();
        assert_eq!(c.len(), 11);
        assert_eq!(&c[5..6], "-");
        let n = normalize_recovery_code(&c.to_lowercase().replace('-', " ")).unwrap();
        assert_eq!(n, c.replace('-', ""));
        assert!(normalize_recovery_code("ABCDE-FGH2").is_none());
        assert!(normalize_recovery_code("ABCDE-FGH21").is_none());
        let k = [3u8; 32];
        assert_eq!(recovery_hash(&k, 1, &n), recovery_hash(&k, 1, &n));
        assert_ne!(recovery_hash(&k, 1, &n), recovery_hash(&k, 2, &n));
    }
}
