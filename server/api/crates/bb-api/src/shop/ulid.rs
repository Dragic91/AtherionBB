//! ULIDs for shop_order.id / shop_payment.id (CHAR(26), spec §7.2): 48-bit Unix milliseconds + 80 random bits,
//! Crockford base32. Lexicographic order = creation order, which keeps the history pages sorted by id.

use rand::RngCore;

const ALPHABET: &[u8; 32] = b"0123456789ABCDEFGHJKMNPQRSTVWXYZ";

pub fn new() -> String {
    let ms = time::OffsetDateTime::now_utc().unix_timestamp_nanos() / 1_000_000;
    let mut r = [0u8; 10];
    rand::rngs::OsRng.fill_bytes(&mut r);
    encode(ms as u64, &r)
}

pub fn encode(ms: u64, rand80: &[u8; 10]) -> String {
    let mut v: u128 = u128::from(ms & 0xFFFF_FFFF_FFFF) << 80;
    for (i, b) in rand80.iter().enumerate() {
        v |= u128::from(*b) << (72 - 8 * i);
    }
    let mut out = [0u8; 26];
    for o in out.iter_mut().rev() {
        *o = ALPHABET[(v & 31) as usize];
        v >>= 5;
    }
    String::from_utf8(out.to_vec()).expect("ascii")
}

/// A syntactically valid ULID (26 Crockford base32 characters, first ≤ '7').
pub fn valid(s: &str) -> bool {
    s.len() == 26 && s.as_bytes()[0] <= b'7' && s.bytes().all(|c| ALPHABET.contains(&c))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn encodes_known_value_and_sorts_by_time() {
        assert_eq!(encode(0, &[0; 10]), "00000000000000000000000000");
        assert_eq!(encode(1, &[0; 10]), "00000000010000000000000000");
        let a = encode(1_700_000_000_000, &[255; 10]);
        let b = encode(1_700_000_000_001, &[0; 10]);
        assert!(a < b);
        assert!(valid(&a) && valid(&new()));
        assert!(!valid("not-a-ulid") && !valid("80000000000000000000000000"));
    }
}
