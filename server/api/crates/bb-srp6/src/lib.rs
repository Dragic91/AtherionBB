//! AzerothCore-compatible SRP6 for bb-api.
//!
//! A line-for-line port of the core's `Acore::Crypto::SRP6`
//! (`core/azerothcore-wotlk-coa/src/common/Cryptography/Authentication/SRP6.{h,cpp}`) and the account rules of
//! `AccountMgr::CreateAccount` / `ChangePassword` (`src/server/game/Accounts/AccountMgr.{h,cpp}`):
//!
//! * `v = g ^ H(s || H(UPPER(user) ":" UPPER(pass))) mod N`, `g = 7`, `N` = the core's 32-byte prime.
//! * Every big number is **little-endian** (the core's `BigNumber(std::array)` / `ToByteArray<32>()` default), the
//!   salt is 32 random bytes, the verifier is padded to 32 bytes — exactly the `binary(32)` columns of `account`.
//! * Upper-casing is `Utf8ToUpperOnlyLatin`: only `a`–`z` change (`wcharToUpperOnlyLatin` → `isBasicLatinCharacter`).
//! * Length caps are counted in code points (`utf8length`): account 17, password 16, email 255.
//!
//! The password never leaves this crate in any other form than the verifier; temporary copies are zeroized.
//! [`ServerChallenge`] ports the core's challenge/response so the minimal logon client in [`client`] can be tested
//! offline; the same client logs in against the real authserver in bb-api's integration tests.

pub mod client;

use num_bigint::BigUint;
use rand::rngs::OsRng;
use rand::RngCore;
use sha1::{Digest, Sha1};
use subtle::ConstantTimeEq;
use zeroize::Zeroizing;

/// `SRP6::SALT_LENGTH`
pub const SALT_LENGTH: usize = 32;
/// `SRP6::VERIFIER_LENGTH`
pub const VERIFIER_LENGTH: usize = 32;
/// `SRP6::EPHEMERAL_KEY_LENGTH`
pub const EPHEMERAL_KEY_LENGTH: usize = 32;
/// `MAX_ACCOUNT_STR` (AccountMgr.h)
pub const MAX_ACCOUNT_STR: usize = 17;
/// `MAX_PASS_STR` (AccountMgr.h)
pub const MAX_PASS_STR: usize = 16;
/// `MAX_EMAIL_STR` (AccountMgr.h)
pub const MAX_EMAIL_STR: usize = 255;

pub type Salt = [u8; SALT_LENGTH];
pub type Verifier = [u8; VERIFIER_LENGTH];
pub type EphemeralKey = [u8; EPHEMERAL_KEY_LENGTH];
pub type SessionKey = [u8; 40];
pub type Sha1Digest = [u8; 20];

/// `SRP6::g`
pub const G: [u8; 1] = [7];
/// `SRP6::N` as written in SRP6.cpp (big-endian hex; the core stores it reversed, i.e. little-endian).
pub const N_HEX: &str = "894B645E89E1535BBDAD5B8B290650530801B18EBFBF5E8FAB3C82872A3E9BB7";

/// `SRP6::N` as the core holds it: `HexStrToByteArray<32>(N_HEX, true)` = little-endian bytes.
pub fn n_bytes() -> [u8; 32] {
    let mut b = [0u8; 32];
    hex::decode_to_slice(N_HEX, &mut b).expect("valid N");
    b.reverse();
    b
}

fn big_n() -> BigUint {
    BigUint::from_bytes_le(&n_bytes())
}

fn big_g() -> BigUint {
    BigUint::from_bytes_le(&G)
}

/// `BigNumber::ToByteArray<32>()` (little-endian, zero padded).
fn to_le_32(n: &BigUint) -> [u8; 32] {
    let v = n.to_bytes_le();
    assert!(v.len() <= 32, "value exceeds 32 bytes");
    let mut out = [0u8; 32];
    out[..v.len()].copy_from_slice(&v);
    out
}

fn sha1(parts: &[&[u8]]) -> Sha1Digest {
    let mut h = Sha1::new();
    for p in parts {
        h.update(p);
    }
    h.finalize().into()
}

/// `utf8length`: number of code points.
pub fn utf8_length(s: &str) -> usize {
    s.chars().count()
}

/// `Utf8ToUpperOnlyLatin`: `wcharToUpperOnlyLatin` maps only basic Latin letters, so only `a`–`z` change.
pub fn upper_only_latin(s: &str) -> String {
    s.chars().map(|c| if c.is_ascii_lowercase() { c.to_ascii_uppercase() } else { c }).collect()
}

/// `SRP6::CalculateVerifier`. Username and password must already be upper-cased ([`upper_only_latin`]).
pub fn calculate_verifier(username: &str, password: &str, salt: &Salt) -> Verifier {
    // v = g ^ H(s || H(u || ':' || p)) mod N
    let inner = sha1(&[username.as_bytes(), b":", password.as_bytes()]);
    let x = BigUint::from_bytes_le(&sha1(&[salt, &inner]));
    to_le_32(&big_g().modpow(&x, &big_n()))
}

/// `SRP6::MakeRegistrationData`: random salt + verifier. Inputs must already be upper-cased.
pub fn make_registration_data(username: &str, password: &str) -> (Salt, Verifier) {
    let mut salt = [0u8; SALT_LENGTH];
    OsRng.fill_bytes(&mut salt);
    let v = calculate_verifier(username, password, &salt);
    (salt, v)
}

/// `SRP6::CheckLogin`, with a constant-time comparison. Inputs must already be upper-cased.
pub fn check_login(username: &str, password: &str, salt: &Salt, verifier: &Verifier) -> bool {
    calculate_verifier(username, password, salt).ct_eq(verifier).into()
}

/// Why account data was refused (`AccountOpResult` names).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum AccountError {
    NameTooLong,
    PassTooLong,
    EmailTooLong,
}

/// Account registration data exactly as `AccountMgr::CreateAccount` writes it.
pub struct Registration {
    /// `Utf8ToUpperOnlyLatin(username)`
    pub username: String,
    pub salt: Salt,
    pub verifier: Verifier,
}

/// `AccountMgr::CreateAccount` without the DB write: same length checks (before upper-casing, like the core),
/// same upper-casing, `MakeRegistrationData`.
pub fn create_account_data(username: &str, password: &str) -> Result<Registration, AccountError> {
    if utf8_length(username) > MAX_ACCOUNT_STR {
        return Err(AccountError::NameTooLong);
    }
    if utf8_length(password) > MAX_PASS_STR {
        return Err(AccountError::PassTooLong);
    }
    let user = upper_only_latin(username);
    let pass = Zeroizing::new(upper_only_latin(password));
    let (salt, verifier) = make_registration_data(&user, &pass);
    Ok(Registration { username: user, salt, verifier })
}

/// `AccountMgr::ChangePassword` without the DB write: new salt + verifier for an existing (already upper-case)
/// username.
pub fn change_password_data(username: &str, new_password: &str) -> Result<(Salt, Verifier), AccountError> {
    if utf8_length(new_password) > MAX_PASS_STR {
        return Err(AccountError::PassTooLong);
    }
    let user = upper_only_latin(username);
    let pass = Zeroizing::new(upper_only_latin(new_password));
    Ok(make_registration_data(&user, &pass))
}

/// Server-side password check used by bb-api logins: upper-cases like the client/authserver, refuses passwords the
/// core could never have stored (> 16 code points), constant-time compare.
pub fn verify_password(username: &str, password: &str, salt: &Salt, verifier: &Verifier) -> bool {
    if utf8_length(password) > MAX_PASS_STR || password.is_empty() {
        // Still spend the same work so timing does not tell "too long" from "wrong".
        let _ = calculate_verifier("X", "X", salt);
        return false;
    }
    let user = upper_only_latin(username);
    let pass = Zeroizing::new(upper_only_latin(password));
    check_login(&user, &pass, salt, verifier)
}

/// `SRP6::SHA1Interleave`
pub fn sha1_interleave(s: &EphemeralKey) -> SessionKey {
    let mut buf0 = [0u8; EPHEMERAL_KEY_LENGTH / 2];
    let mut buf1 = [0u8; EPHEMERAL_KEY_LENGTH / 2];
    for i in 0..EPHEMERAL_KEY_LENGTH / 2 {
        buf0[i] = s[2 * i];
        buf1[i] = s[2 * i + 1];
    }
    let mut p = 0usize;
    while p < EPHEMERAL_KEY_LENGTH && s[p] == 0 {
        p += 1;
    }
    if p & 1 == 1 {
        p += 1;
    }
    p /= 2;
    let h0 = sha1(&[&buf0[p..]]);
    let h1 = sha1(&[&buf1[p..]]);
    let mut k = [0u8; 40];
    for i in 0..20 {
        k[2 * i] = h0[i];
        k[2 * i + 1] = h1[i];
    }
    k
}

/// `NgHash = H(N) xor H(g)`
pub fn ng_hash() -> Sha1Digest {
    let nh = sha1(&[&n_bytes()]);
    let gh = sha1(&[&G]);
    let mut out = [0u8; 20];
    for i in 0..20 {
        out[i] = nh[i] ^ gh[i];
    }
    out
}

/// `SRP6::GetSessionVerifier` (M2)
pub fn session_verifier(a: &EphemeralKey, client_m: &Sha1Digest, k: &SessionKey) -> Sha1Digest {
    sha1(&[a, client_m, k])
}

/// Port of the core's SRP6 object (server side of the logon challenge). Used to test [`client`] offline.
pub struct ServerChallenge {
    i: Sha1Digest,
    b: BigUint,
    v: BigUint,
    used: bool,
    pub s: Salt,
    pub big_b: EphemeralKey,
}

impl ServerChallenge {
    /// `SRP6::SRP6(username, salt, verifier)`; `username` upper-case.
    pub fn new(username: &str, salt: Salt, verifier: Verifier) -> Self {
        let mut b_bytes = [0u8; 32];
        OsRng.fill_bytes(&mut b_bytes);
        Self::with_b(username, salt, verifier, b_bytes)
    }

    /// Deterministic variant for known-answer tests.
    pub fn with_b(username: &str, salt: Salt, verifier: Verifier, b_bytes: [u8; 32]) -> Self {
        let b = BigUint::from_bytes_le(&b_bytes);
        let v = BigUint::from_bytes_le(&verifier);
        let n = big_n();
        // _B = ((g.ModExp(b, N) + (v * 3)) % N)
        let big_b = to_le_32(&((big_g().modpow(&b, &n) + (&v * 3u32)) % &n));
        Self {
            i: sha1(&[username.as_bytes()]),
            b,
            v,
            used: false,
            s: salt,
            big_b,
        }
    }

    /// `SRP6::VerifyChallengeResponse`
    pub fn verify_challenge_response(&mut self, a: &EphemeralKey, client_m: &Sha1Digest) -> Option<SessionKey> {
        assert!(!self.used, "A single SRP6 object must only ever be used to verify ONCE!");
        self.used = true;
        let n = big_n();
        let big_a = BigUint::from_bytes_le(a);
        if (&big_a % &n) == BigUint::from(0u32) {
            return None;
        }
        let u = BigUint::from_bytes_le(&sha1(&[a, &self.big_b]));
        let s = to_le_32(&((big_a * self.v.modpow(&u, &n)).modpow(&self.b, &n)));
        let k = sha1_interleave(&s);
        let our_m = sha1(&[&ng_hash(), &self.i, &self.s, a, &self.big_b, &k]);
        if bool::from(our_m.ct_eq(client_m)) {
            Some(k)
        } else {
            None
        }
    }
}

/// Client side of the logon proof (what the game client computes).
pub struct ClientProof {
    pub a: EphemeralKey,
    pub m1: Sha1Digest,
    pub k: SessionKey,
    pub expected_m2: Sha1Digest,
}

/// Compute A, M1, K and the expected M2 from the server's challenge. `username`/`password` upper-case;
/// `g`/`n` are the little-endian bytes the server sent.
pub fn client_proof(username: &str, password: &str, big_b: &EphemeralKey, g: &[u8], n: &[u8], salt: &Salt) -> ClientProof {
    let mut a_bytes = [0u8; 32];
    OsRng.fill_bytes(&mut a_bytes);
    client_proof_with_a(username, password, big_b, g, n, salt, a_bytes)
}

/// Deterministic variant of [`client_proof`].
pub fn client_proof_with_a(username: &str, password: &str, big_b: &EphemeralKey, g: &[u8], n: &[u8], salt: &Salt, a_bytes: [u8; 32]) -> ClientProof {
    let n = BigUint::from_bytes_le(n);
    let g = BigUint::from_bytes_le(g);
    let a = BigUint::from_bytes_le(&a_bytes) % &n;
    let big_a = to_le_32(&g.modpow(&a, &n));
    let b = BigUint::from_bytes_le(big_b);
    let u = BigUint::from_bytes_le(&sha1(&[&big_a, big_b]));
    let inner = sha1(&[username.as_bytes(), b":", password.as_bytes()]);
    let x = BigUint::from_bytes_le(&sha1(&[salt, &inner]));
    let kgx = (g.modpow(&x, &n) * 3u32) % &n;
    let base = ((&b % &n) + &n - kgx) % &n;
    let s = to_le_32(&base.modpow(&(&a + &u * &x), &n));
    let k = sha1_interleave(&s);
    let ng = {
        let nh = sha1(&[&to_le_32(&n)]);
        let gh = sha1(&[&g.to_bytes_le()]);
        let mut o = [0u8; 20];
        for i in 0..20 {
            o[i] = nh[i] ^ gh[i];
        }
        o
    };
    let m1 = sha1(&[&ng, &sha1(&[username.as_bytes()]), salt, &big_a, big_b, &k]);
    let expected_m2 = session_verifier(&big_a, &m1, &k);
    ClientProof { a: big_a, m1, k, expected_m2 }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn n_matches_the_core_constant() {
        let n = n_bytes();
        // HexStrToByteArray(..., true) reverses: last hex byte first.
        assert_eq!(n[0], 0xB7);
        assert_eq!(n[31], 0x89);
        assert_eq!(ng_hash().len(), 20);
    }

    #[test]
    fn upper_only_latin_matches_the_core_rules() {
        assert_eq!(upper_only_latin("abcXYZ09"), "ABCXYZ09");
        // Non-basic-Latin letters are left alone by wcharToUpperOnlyLatin.
        assert_eq!(upper_only_latin("äöü-ß-é"), "äöü-ß-é");
        assert_eq!(upper_only_latin("forge-lit-42!"), "FORGE-LIT-42!");
    }

    #[test]
    fn length_caps_count_code_points() {
        assert_eq!(create_account_data("ABCDEFGHIJKLMNOPQ", "x").err(), None); // 17 ok
        assert_eq!(create_account_data("ABCDEFGHIJKLMNOPQR", "x").err(), Some(AccountError::NameTooLong));
        assert!(create_account_data("A", "1234567890123456").is_ok()); // 16 ok
        assert_eq!(create_account_data("A", "12345678901234567").err(), Some(AccountError::PassTooLong));
        assert_eq!(create_account_data("A", "ääääääääääääääää").err(), None); // 16 code points, 32 bytes
    }

    #[test]
    fn registration_roundtrip_and_case_insensitivity() {
        let r = create_account_data("bbtest", "Forge-Lit-42").unwrap();
        assert_eq!(r.username, "BBTEST");
        assert!(verify_password("BBTEST", "FORGE-LIT-42", &r.salt, &r.verifier));
        assert!(verify_password("bbtest", "forge-lit-42", &r.salt, &r.verifier));
        assert!(!verify_password("BBTEST", "Forge-Lit-43", &r.salt, &r.verifier));
        assert!(!verify_password("BBTEST", "", &r.salt, &r.verifier));
        assert!(!verify_password("BBTEST", "Forge-Lit-42-too-long", &r.salt, &r.verifier));
    }

    #[test]
    fn client_and_server_challenge_agree() {
        let r = create_account_data("BBTEST", "SECRET1").unwrap();
        let mut srv = ServerChallenge::new("BBTEST", r.salt, r.verifier);
        let p = client_proof("BBTEST", "SECRET1", &srv.big_b, &G, &n_bytes(), &srv.s);
        let k = srv.verify_challenge_response(&p.a, &p.m1).expect("proof accepted");
        assert_eq!(k, p.k);
        assert_eq!(session_verifier(&p.a, &p.m1, &k), p.expected_m2);

        let mut srv2 = ServerChallenge::new("BBTEST", r.salt, r.verifier);
        let bad = client_proof("BBTEST", "SECRET2", &srv2.big_b, &G, &n_bytes(), &srv2.s);
        assert!(srv2.verify_challenge_response(&bad.a, &bad.m1).is_none());
    }

    #[test]
    fn interleave_skips_leading_zero_bytes_like_the_core() {
        let mut s = [1u8; 32];
        s[0] = 0;
        s[1] = 0;
        s[2] = 0; // p = 3 → odd → 4 → offset 2
        let k = sha1_interleave(&s);
        let even: Vec<u8> = (0..16).map(|i| s[2 * i]).collect();
        assert_eq!(&k[0..1], &sha1(&[&even[2..]])[0..1]);
    }
}
