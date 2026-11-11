//! Input validation (WEBSITE §2.3.9). Shape checks only; anything that touches the DB is bound as a parameter.

use crate::error::FieldError;
use bb_srp6::{upper_only_latin, utf8_length, MAX_ACCOUNT_STR, MAX_EMAIL_STR, MAX_PASS_STR};
use std::collections::HashSet;
use std::sync::OnceLock;

const BREACHED_TXT: &str = include_str!("../../../data/breached-passwords.txt");

fn breached() -> &'static HashSet<String> {
    static S: OnceLock<HashSet<String>> = OnceLock::new();
    S.get_or_init(|| {
        BREACHED_TXT
            .lines()
            .map(str::trim)
            .filter(|l| !l.is_empty() && !l.starts_with('#'))
            .map(str::to_lowercase)
            .collect()
    })
}

/// Account names: A–Z / 0–9, 3–17 characters after upper-casing (`MAX_ACCOUNT_STR`).
pub fn account_name(raw: &str) -> Result<String, FieldError> {
    let up = upper_only_latin(raw.trim());
    let ok = (3..=MAX_ACCOUNT_STR).contains(&up.len()) && up.chars().all(|c| c.is_ascii_uppercase() || c.is_ascii_digit());
    if ok {
        Ok(up)
    } else {
        Err(FieldError {
            field: "account",
            code: "invalid_input",
            message: "Use 3–17 letters A–Z or digits 0–9.".into(),
        })
    }
}

/// Lenient login-name normaliser: anything the authserver could hold (≤ 17 code points), upper-cased.
pub fn login_name(raw: &str) -> Option<String> {
    let t = raw.trim();
    (!t.is_empty() && utf8_length(t) <= MAX_ACCOUNT_STR && !t.chars().any(char::is_control)).then(|| upper_only_latin(t))
}

pub fn email(raw: &str, field: &'static str) -> Result<String, FieldError> {
    let e = raw.trim();
    let bad = || FieldError {
        field,
        code: "invalid_input",
        message: "Enter a valid email address.".into(),
    };
    if e.is_empty() || utf8_length(e) > MAX_EMAIL_STR || e.chars().any(|c| c.is_whitespace() || c.is_control()) {
        return Err(bad());
    }
    let (local, domain) = e.rsplit_once('@').ok_or_else(bad)?;
    if local.is_empty() || local.contains('@') || domain.len() < 3 || !domain.contains('.') || domain.starts_with('.') || domain.ends_with('.') || domain.contains("..") {
        return Err(bad());
    }
    Ok(e.to_string())
}

/// New-password rules: 8–16 characters (`MAX_PASS_STR`), printable ASCII (what the 3.3.5a client can type and
/// upper-case identically), not the account name, not on the breached list.
pub fn new_password(pw: &str, account_upper: &str, field: &'static str) -> Result<(), FieldError> {
    let err = |m: &str| FieldError {
        field,
        code: "invalid_input",
        message: m.into(),
    };
    let n = utf8_length(pw);
    if !(8..=MAX_PASS_STR).contains(&n) {
        return Err(err("Use 8–16 characters."));
    }
    if !pw.chars().all(|c| (' '..='~').contains(&c)) {
        return Err(err("Use letters, digits, spaces and common symbols only (the game client cannot type others)."));
    }
    if upper_only_latin(pw) == account_upper {
        return Err(err("The password must not be your account name."));
    }
    if breached().contains(&pw.to_lowercase()) {
        return Err(err("This password is on a list of breached passwords."));
    }
    Ok(())
}

/// Character / guild name from a URL path: 1–24 code points, no control characters.
pub fn entity_name(raw: &str) -> Option<String> {
    let t = raw.trim();
    (!t.is_empty() && utf8_length(t) <= 24 && !t.chars().any(char::is_control)).then(|| t.to_string())
}

/// Character names are stored the way the core's `normalizePlayerName` writes them (first letter upper, rest
/// lower; `characters.name` is utf8mb4_bin), so an exact, index-friendly lookup needs the same casing.
pub fn player_name_case(s: &str) -> String {
    let mut c = s.chars();
    match c.next() {
        Some(f) => f.to_uppercase().chain(c.flat_map(char::to_lowercase)).collect(),
        None => String::new(),
    }
}

/// Search text: trimmed, `min`..=64 code points.
pub fn search_text(raw: &str, min: usize) -> Option<String> {
    let t = raw.trim();
    let n = utf8_length(t);
    (n >= min && n <= 64 && !t.chars().any(char::is_control)).then(|| t.to_string())
}

/// Escape `%`, `_` and `\` for a LIKE pattern (used with `ESCAPE '\\'`).
pub fn like_escape(s: &str) -> String {
    let mut o = String::with_capacity(s.len() + 2);
    for c in s.chars() {
        if matches!(c, '%' | '_' | '\\') {
            o.push('\\');
        }
        o.push(c);
    }
    o
}

/// Launcher device ids / names.
pub fn device_field(raw: Option<&str>, max: usize, fallback: &str) -> String {
    let t: String = raw.unwrap_or("").trim().chars().filter(|c| !c.is_control()).take(max).collect();
    if t.is_empty() {
        fallback.to_string()
    } else {
        t
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn account_names() {
        assert_eq!(account_name("newbie").unwrap(), "NEWBIE");
        assert_eq!(account_name("Ab1").unwrap(), "AB1");
        assert!(account_name("ab").is_err());
        assert!(account_name("ABCDEFGHIJKLMNOPQR").is_err()); // 18
        assert!(account_name("ABCDEFGHIJKLMNOPQ").is_ok()); // 17
        assert!(account_name("bad name").is_err());
        assert!(account_name("x'; DROP").is_err());
        assert!(account_name("äbc").is_err());
    }

    #[test]
    fn emails() {
        assert!(email("player@example.test", "email").is_ok());
        assert!(email(" a@b.co ", "email").is_ok());
        for bad in ["", "a", "a@b", "@b.co", "a b@c.de", "a@.de", "a@b..de", "a@b.de."] {
            assert!(email(bad, "email").is_err(), "{bad}");
        }
        assert!(email(&format!("{}@b.de", "a".repeat(260)), "email").is_err());
    }

    #[test]
    fn passwords() {
        assert!(new_password("Forge-Lit-42", "NEWBIE", "password").is_ok());
        assert!(new_password("short", "NEWBIE", "password").is_err());
        assert!(new_password("12345678901234567", "NEWBIE", "password").is_err());
        assert!(new_password("newbie12", "NEWBIE12", "password").is_err());
        assert!(new_password("PASSWORD1", "NEWBIE", "password").is_err());
        assert!(new_password("pässwörd-123", "NEWBIE", "password").is_err());
    }

    #[test]
    fn like_escaping_and_search() {
        assert_eq!(like_escape("a%b_c\\"), "a\\%b\\_c\\\\");
        assert!(search_text("ab", 3).is_none());
        assert_eq!(search_text("  thor ", 3).as_deref(), Some("thor"));
        assert!(entity_name("Thorgrim").is_some());
        assert!(entity_name(&"x".repeat(25)).is_none());
    }
}
