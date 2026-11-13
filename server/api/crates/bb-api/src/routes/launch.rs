//! One-time launch tickets for the launcher's automatic game login (P21, LAUNCHER §2.3.2).
//!
//! The launcher is signed in (bearer session, DPAPI on disk). On Play it asks for a ticket: 128 random bits, sent back
//! once as 26 upper-case base32 characters. bb-api never stores the ticket itself:
//!   * `{auth}.account_launch_ticket` gets a fresh random salt and the SRP6 verifier of (ACCOUNT, TICKET), valid for
//!     `launch.ticket_ttl_secs` (DB clock). The authserver claims that row atomically on the next logon challenge for the
//!     account, uses it instead of the password verifier and deletes it (single use; see the core's
//!     `LOGIN_UPD_LAUNCH_TICKET_CLAIM`). The client's unmodified SRP6 exchange then proves knowledge of the ticket.
//!   * `{web}.launch_ticket` keeps the SHA-256 of the ticket, the account, realm, session and IP prefix (audit trail).
//!
//! Upper-case base32 because the 3.3.5a client upper-cases the password before SRP6: the ticket is unchanged by that.

use crate::auth::{audit, BearerAuth, Via};
use crate::db::RowExt;
use crate::error::{ApiError, ApiResult};
use crate::extract::{ClientIp, JsonBody};
use crate::security::{hash_token, ip_prefix, iso, now};
use crate::AppState;
use axum::extract::State;
use axum::http::StatusCode;
use axum::response::{IntoResponse, Response};
use axum::Json;
use rand::rngs::OsRng;
use rand::RngCore;
use serde::Deserialize;
use serde_json::json;
use zeroize::Zeroizing;

/// Ticket entropy in bytes (128 bits).
pub const TICKET_BYTES: usize = 16;
/// Encoded length: ceil(128 / 5).
pub const TICKET_LEN: usize = 26;

#[derive(Deserialize, Default)]
#[serde(default, rename_all = "camelCase")]
pub struct TicketBody {
    realm_id: Option<u32>,
}

/// RFC 4648 base32, upper case, no padding.
pub fn base32_upper(bytes: &[u8]) -> String {
    const A: &[u8; 32] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
    let mut out = String::with_capacity(bytes.len().div_ceil(5) * 8);
    let (mut buf, mut bits) = (0u32, 0u32);
    for &b in bytes {
        buf = (buf << 8) | u32::from(b);
        bits += 8;
        while bits >= 5 {
            bits -= 5;
            out.push(A[((buf >> bits) & 31) as usize] as char);
        }
    }
    if bits > 0 {
        out.push(A[((buf << (5 - bits)) & 31) as usize] as char);
    }
    out
}

/// A new ticket (zeroized on drop).
pub fn new_ticket() -> Zeroizing<String> {
    let mut b = Zeroizing::new([0u8; TICKET_BYTES]);
    OsRng.fill_bytes(&mut b[..]);
    Zeroizing::new(base32_upper(&b[..]))
}

/// POST /v1/launch/ticket — launcher bearer session only.
pub async fn issue(State(st): State<AppState>, ClientIp(ip): ClientIp, BearerAuth(s): BearerAuth, JsonBody(b): JsonBody<TicketBody>) -> ApiResult<Response> {
    if s.via != Via::Bearer {
        return Err(ApiError::unauthorized());
    }
    let cfg = &st.cfg.launch;
    if !cfg.tickets_enabled {
        return Err(ApiError::unavailable("Automatic login is not available"));
    }
    let realm_id = b.realm_id.unwrap_or(st.cfg.realm.id);
    let acck = st.keys.rl_key("acct", &s.account);
    let ipk = super::ip_key(ip);
    st.limiter
        .check_all(&[
            (&format!("ticket:m:{acck}"), cfg.per_account_per_min, std::time::Duration::from_secs(60)),
            (&format!("ticket:h:{acck}"), cfg.per_account_per_hour, std::time::Duration::from_secs(3600)),
            (&format!("ticket:{ipk}"), cfg.per_ip_per_min, std::time::Duration::from_secs(60)),
        ])
        .map_err(ApiError::rate_limited)?;
    // Bound to the one realm this API serves, and that realm must exist.
    let realm = sqlx::query(&st.db.sql("SELECT id, name FROM {auth}.realmlist WHERE id = ?"))
        .bind(realm_id)
        .fetch_optional(&st.db.pool)
        .await?;
    let realm_name = match realm {
        Some(r) if realm_id == st.cfg.realm.id => r.s("name"),
        _ => {
            audit(&st, Some(s.account_id), "launch_ticket_refused", ip, Some(&format!("realm={realm_id}"))).await;
            return Err(ApiError::new(StatusCode::BAD_REQUEST, "invalid_realm", "Unknown realm").field("realmId"));
        }
    };
    if super::active_ban(&st, s.account_id).await?.is_some() {
        return Err(ApiError::locked("Account suspended"));
    }
    let ticket = new_ticket();
    let (salt, verifier) = bb_srp6::make_registration_data(&s.account, &ticket);
    let ttl = cfg.ticket_ttl_secs;
    let t = now();
    let res = sqlx::query(&st.db.sql(
        "INSERT INTO {auth}.account_launch_ticket (account_id, realm_id, salt, verifier, created_at, expires_at) \
         VALUES (?, ?, ?, ?, UNIX_TIMESTAMP(), UNIX_TIMESTAMP() + ?)",
    ))
    .bind(s.account_id)
    .bind(realm_id)
    .bind(&salt[..])
    .bind(&verifier[..])
    .bind(ttl)
    .execute(&st.db.pool)
    .await;
    if let Err(e) = res {
        // Core migration not applied yet (table missing) → feature unavailable, the launcher falls back to the login screen.
        if matches!(&e, sqlx::Error::Database(d) if d.code().as_deref() == Some("42S02")) {
            return Err(ApiError::unavailable("Automatic login is not available on this realm yet"));
        }
        return Err(e.into());
    }
    sqlx::query(
        &st.db
            .sql("INSERT INTO {web}.launch_ticket (ticket_hash, account_id, realm_id, session_id, ip_prefix, created_at, expires_at) VALUES (?, ?, ?, ?, ?, ?, ?)"),
    )
    .bind(&hash_token(&ticket)[..])
    .bind(s.account_id)
    .bind(realm_id)
    .bind(&s.id)
    .bind(ip_prefix(ip))
    .bind(t)
    .bind(t + ttl)
    .execute(&st.db.pool)
    .await?;
    audit(&st, Some(s.account_id), "launch_ticket", ip, Some(&format!("realm={realm_id}"))).await;
    Ok(Json(json!({
        "account": s.account,
        "ticket": ticket.as_str(),
        "realmId": realm_id,
        "realmName": realm_name,
        "expiresAt": iso(t + ttl),
        "ttlSecs": ttl,
    }))
    .into_response())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn base32_rfc4648_vectors() {
        assert_eq!(base32_upper(b""), "");
        assert_eq!(base32_upper(b"f"), "MY");
        assert_eq!(base32_upper(b"fo"), "MZXQ");
        assert_eq!(base32_upper(b"foo"), "MZXW6");
        assert_eq!(base32_upper(b"foob"), "MZXW6YQ");
        assert_eq!(base32_upper(b"fooba"), "MZXW6YTB");
        assert_eq!(base32_upper(b"foobar"), "MZXW6YTBOI");
    }

    #[test]
    fn tickets_are_26_upper_case_chars_and_random() {
        let a = new_ticket();
        let b = new_ticket();
        assert_eq!(a.len(), TICKET_LEN);
        assert!(a.chars().all(|c| c.is_ascii_uppercase() || ('2'..='7').contains(&c)));
        assert_eq!(bb_srp6::upper_only_latin(&a), *a, "the client's upper-casing must not change a ticket");
        assert_ne!(*a, *b);
    }
}
