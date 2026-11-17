//! Tokens, keyed hashes, client IPs, timestamps.

use base64::engine::general_purpose::URL_SAFE_NO_PAD;
use base64::Engine;
use hmac::{Hmac, Mac};
use rand::rngs::OsRng;
use rand::RngCore;
use sha2::{Digest, Sha256};
use std::net::{IpAddr, Ipv4Addr};
use subtle::ConstantTimeEq;

pub type HmacSha256 = Hmac<Sha256>;

/// Opaque bearer secret: `<prefix>` + 256 random bits (base64url). The server stores only [`hash_token`].
pub fn new_token(prefix: &str) -> (String, [u8; 32]) {
    let mut b = [0u8; 32];
    OsRng.fill_bytes(&mut b);
    let t = format!("{prefix}{}", URL_SAFE_NO_PAD.encode(b));
    let h = hash_token(&t);
    (t, h)
}

pub fn hash_token(t: &str) -> [u8; 32] {
    Sha256::digest(t.as_bytes()).into()
}

pub fn sha256_hex(data: &[u8]) -> String {
    hex::encode(Sha256::digest(data))
}

pub fn hmac(key: &[u8], data: &[u8]) -> [u8; 32] {
    let mut m = HmacSha256::new_from_slice(key).expect("any key length");
    m.update(data);
    m.finalize().into_bytes().into()
}

pub fn ct_eq(a: &[u8], b: &[u8]) -> bool {
    a.len() == b.len() && bool::from(a.ct_eq(b))
}

/// Purpose-separated keys derived from BB_API_MASTER_KEY.
#[derive(Clone)]
pub struct Keys {
    pub csrf: [u8; 32],
    pub captcha: [u8; 32],
    pub ratelimit: [u8; 32],
    /// Signs the per-account vote tokens (P20 §5.3).
    pub vote: [u8; 32],
    /// Signs payment receipt links: the checkout return URL carries `r`, so the receipt opens in a browser whose website
    /// login differs from the account that paid (launcher purchases).
    pub receipt: [u8; 32],
    /// Seals the per-account TOTP secrets at rest (ChaCha20-Poly1305, see `totp::seal`).
    pub totp: [u8; 32],
    /// Keyed hash of the two-factor recovery codes.
    pub recovery: [u8; 32],
}

impl Keys {
    pub fn derive(master: &[u8; 32]) -> Self {
        Self {
            csrf: hmac(master, b"bb-api/csrf/v1"),
            captcha: hmac(master, b"bb-api/captcha/v1"),
            ratelimit: hmac(master, b"bb-api/ratelimit/v1"),
            vote: hmac(master, b"bb-api/shop-vote/v1"),
            receipt: hmac(master, b"bb-api/shop-receipt/v1"),
            totp: hmac(master, b"bb-api/totp-secret/v1"),
            recovery: hmac(master, b"bb-api/totp-recovery/v1"),
        }
    }

    /// Receipt token for a payment id: 128 bits of HMAC, URL-safe. Grants a read-only status view of that one payment.
    pub fn receipt_token(&self, payment_id: &str) -> String {
        URL_SAFE_NO_PAD.encode(&hmac(&self.receipt, payment_id.as_bytes())[..16])
    }

    /// `X-CSRF-Token` = HMAC(server key, session id) (WEBSITE §5.6). Stable for a session across cookie rotation.
    pub fn csrf_token(&self, session_id: &str) -> String {
        URL_SAFE_NO_PAD.encode(hmac(&self.csrf, session_id.as_bytes()))
    }

    /// Keyed hash for rate-limit keys made from emails/account names (no plain identifiers in memory maps).
    pub fn rl_key(&self, kind: &str, value: &str) -> String {
        format!("{kind}:{}", &hex::encode(hmac(&self.ratelimit, value.to_lowercase().as_bytes()))[..32])
    }
}

/// IP truncated to /24 (v4) or /48 (v6) — the only form of an address bb-api stores or shows.
pub fn ip_prefix(ip: IpAddr) -> String {
    match normalize_ip(ip) {
        IpAddr::V4(v4) => {
            let o = v4.octets();
            format!("{}.{}.{}.0/24", o[0], o[1], o[2])
        }
        IpAddr::V6(v6) => {
            let s = v6.segments();
            format!("{:x}:{:x}:{:x}::/48", s[0], s[1], s[2])
        }
    }
}

pub fn normalize_ip(ip: IpAddr) -> IpAddr {
    match ip {
        IpAddr::V6(v6) => v6.to_ipv4_mapped().map(IpAddr::V4).unwrap_or(IpAddr::V6(v6)),
        v4 => v4,
    }
}

/// Client address: the peer, or — when the peer is a trusted proxy — the right-most X-Forwarded-For entry.
pub fn client_ip(peer: Option<IpAddr>, xff: Option<&str>, trusted: &[IpAddr]) -> IpAddr {
    let peer = normalize_ip(peer.unwrap_or(IpAddr::V4(Ipv4Addr::LOCALHOST)));
    if trusted.contains(&peer) {
        if let Some(ip) = xff.and_then(|h| h.rsplit(',').next()).and_then(|s| s.trim().parse::<IpAddr>().ok()) {
            return normalize_ip(ip);
        }
    }
    peer
}

pub fn now() -> i64 {
    time::OffsetDateTime::now_utc().unix_timestamp()
}

/// RFC 3339 UTC, seconds precision: `2026-11-11T12:00:00Z`.
pub fn iso(ts: i64) -> String {
    let fmt = time::macros::format_description!("[year]-[month]-[day]T[hour]:[minute]:[second]Z");
    time::OffsetDateTime::from_unix_timestamp(ts).ok().and_then(|t| t.format(&fmt).ok()).unwrap_or_default()
}

/// `player@example.test` → `p***@e***.test` (same shape as the website mock).
pub fn mask_email(e: &str) -> String {
    let e = e.to_lowercase();
    let (u, d) = e.split_once('@').unwrap_or((&e, ""));
    let (dn, tld) = d.split_once('.').unwrap_or((d, "tld"));
    let first = |s: &str| s.chars().next().map(String::from).unwrap_or_default();
    format!("{}***@{}***.{}", first(u), first(dn), if tld.is_empty() { "tld" } else { tld })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tokens_are_random_prefixed_and_hashed() {
        let (a, ha) = new_token("bbs_");
        let (b, hb) = new_token("bbs_");
        assert!(a.starts_with("bbs_") && a.len() == 4 + 43);
        assert_ne!(a, b);
        assert_ne!(ha, hb);
        assert_eq!(hash_token(&a), ha);
    }

    #[test]
    fn csrf_token_depends_on_key_and_session() {
        let k1 = Keys::derive(&[1u8; 32]);
        let k2 = Keys::derive(&[2u8; 32]);
        assert_eq!(k1.csrf_token("s1"), k1.csrf_token("s1"));
        assert_ne!(k1.csrf_token("s1"), k1.csrf_token("s2"));
        assert_ne!(k1.csrf_token("s1"), k2.csrf_token("s1"));
    }

    #[test]
    fn ip_prefixes_and_forwarded_for() {
        assert_eq!(ip_prefix("192.168.1.77".parse().unwrap()), "192.168.1.0/24");
        assert_eq!(ip_prefix("2001:db8:abcd:12::1".parse().unwrap()), "2001:db8:abcd::/48");
        assert_eq!(ip_prefix("::ffff:10.1.2.3".parse().unwrap()), "10.1.2.0/24");
        let trusted = vec!["127.0.0.1".parse().unwrap()];
        let lo = Some("127.0.0.1".parse().unwrap());
        assert_eq!(client_ip(lo, Some("6.6.6.6, 1.2.3.4"), &trusted), "1.2.3.4".parse::<IpAddr>().unwrap());
        let other = Some("9.9.9.9".parse().unwrap());
        assert_eq!(client_ip(other, Some("1.2.3.4"), &trusted), "9.9.9.9".parse::<IpAddr>().unwrap());
        assert_eq!(client_ip(lo, Some("garbage"), &trusted), "127.0.0.1".parse::<IpAddr>().unwrap());
    }

    #[test]
    fn masks_and_formats() {
        assert_eq!(mask_email("Player@Example.test"), "p***@e***.test");
        assert_eq!(mask_email("n@e.co.uk"), "n***@e***.co.uk");
        assert_eq!(iso(0), "1970-01-01T00:00:00Z");
    }
}
