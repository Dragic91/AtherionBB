//! Launcher client for the Bronzebeard API (`server/api`, LAUNCHER.md §2.3.1 + the 2026-11-11 addenda).
//!
//! * [`ApiClient`]: one typed async call per endpoint the launcher uses. Auth, session, feed token and realm
//!   status are typed; content-heavy answers (stats, friends, armory, world DB, news) are passed through as
//!   `serde_json::Value` in exactly the shape the route handlers in `server/api/crates/bb-api/src/routes/*.rs`
//!   build them (the shell forwards them to the UI unchanged).
//! * [`ApiError`]: `{code, message, status, retryAfter, field}`. `code` is the API's `error.code`;
//!   `unauthorized` for a 401 without one, `rate_limited` + `retry_after` (from `Retry-After`) for 429,
//!   `api_unreachable` for connect / timeout / transport failures, `bad_response` for an undecodable body.
//! * [`Password`]: owned, zeroed on drop, never printed; [`ApiClient::login`] consumes it right after the request
//!   body is built.
//! * [`store`]: the DPAPI session file (`session.bin`) and the per-PC device id.
//! * [`shop`]: the `/v1/shop/*` calls (P20 shop: catalog, wallet, orders, wishlist, notices, packs, checkout).
//!
//! Base URL rule ([`base_url_ok`]): https anywhere, plain http only for loopback / RFC 1918 / tailnet (100.64/10)
//! addresses, no credentials, query or fragment (mirrors `bb_client::service::feed_url_ok`; no dependency on
//! bb-client so either crate can depend on the other later). Every request has a 10 s timeout, no redirects and
//! no proxy from the environment.

pub mod shop;
pub mod store;

use std::fmt;
use std::time::Duration;

use reqwest::Method;
use reqwest::header::{AUTHORIZATION, CONTENT_TYPE, ORIGIN, RETRY_AFTER};
use serde::de::DeserializeOwned;
use serde::{Deserialize, Serialize};
use serde_json::Value;
use url::Url;
use zeroize::Zeroize;

/// Whole-request timeout (connect + response).
pub const TIMEOUT: Duration = Duration::from_secs(10);

// ------------------------------------------------------------------ URL rule

/// API base URL rule: https anywhere; plain http only for loopback or a private LAN / tailnet address.
/// No credentials, query or fragment. A path prefix (`https://host/api/`) is allowed.
pub fn base_url_ok(s: &str) -> bool {
    if s.len() > 2048 {
        return false;
    }
    let Ok(u) = Url::parse(s) else {
        return false;
    };
    if !u.username().is_empty()
        || u.password().is_some()
        || u.query().is_some()
        || u.fragment().is_some()
    {
        return false;
    }
    match u.scheme() {
        "https" => u.host_str().is_some_and(|h| !h.is_empty()),
        "http" => match u.host() {
            Some(url::Host::Ipv4(ip)) => {
                ip.is_loopback() || ip.is_private() || {
                    let o = ip.octets();
                    o[0] == 100 && (64..128).contains(&o[1]) // tailnet CGNAT range
                }
            }
            Some(url::Host::Domain(d)) => d.eq_ignore_ascii_case("localhost"),
            Some(url::Host::Ipv6(ip)) => ip.is_loopback(),
            None => false,
        },
        _ => false,
    }
}

// ------------------------------------------------------------------ errors

/// Error of any call. Serialises as `{code, message, status?, retryAfter?, field?}`.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, thiserror::Error)]
#[serde(rename_all = "camelCase")]
#[error("{code}: {message}")]
pub struct ApiError {
    pub code: String,
    pub message: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub status: Option<u16>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub retry_after: Option<u64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub field: Option<String>,
}

impl ApiError {
    pub fn new(code: impl Into<String>, message: impl Into<String>) -> Self {
        ApiError {
            code: code.into(),
            message: message.into(),
            status: None,
            retry_after: None,
            field: None,
        }
    }
    /// 401: the session (or bearer) is missing, invalid, expired or revoked — or the login was refused.
    pub fn is_unauthorized(&self) -> bool {
        self.status == Some(401) || (self.status.is_none() && self.code == "unauthorized")
    }
    /// The API could not be reached at all (offline mode).
    pub fn is_unreachable(&self) -> bool {
        self.code == "api_unreachable"
    }
}

#[derive(Deserialize)]
struct ErrBody {
    error: ErrInner,
}
#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct ErrInner {
    code: Option<String>,
    message: Option<String>,
    field: Option<String>,
    retry_after: Option<u64>,
}

/// Map a non-2xx response onto an [`ApiError`] (pure; unit-tested).
pub fn error_from_response(status: u16, retry_after: Option<&str>, body: &[u8]) -> ApiError {
    let parsed = serde_json::from_slice::<ErrBody>(body)
        .ok()
        .map(|b| b.error);
    let (code, message, field, body_retry) = match parsed {
        Some(e) => (e.code, e.message, e.field, e.retry_after),
        None => (None, None, None, None),
    };
    let code = match status {
        // a per-character cooldown (unstuck) keeps its own code and message; every other 429 is a rate limit
        429 if code.as_deref() == Some("cooldown") => "cooldown".to_string(),
        429 => "rate_limited".to_string(),
        401 => code.unwrap_or_else(|| "unauthorized".into()),
        _ => code.unwrap_or_else(|| {
            match status {
                403 => "forbidden",
                404 => "not_found",
                400..=499 => "invalid_input",
                _ => "unavailable",
            }
            .into()
        }),
    };
    let retry = if status == 429 {
        retry_after
            .and_then(|v| v.trim().parse::<u64>().ok())
            .or(body_retry)
            .or(Some(60))
            .map(|s| s.max(1))
    } else {
        None
    };
    let message = match (&retry, message) {
        (Some(_), Some(m)) if code == "cooldown" && !m.is_empty() => m,
        (Some(s), _) => format!("Too many attempts. Try again in {s} s."),
        (None, Some(m)) if !m.is_empty() => m,
        (None, _) => format!("The account server answered HTTP {status}."),
    };
    ApiError {
        code,
        message,
        status: Some(status),
        retry_after: retry,
        field,
    }
}

fn transport_error(e: &reqwest::Error) -> ApiError {
    let what = if e.is_timeout() {
        "timed out"
    } else if e.is_connect() {
        "refused the connection"
    } else {
        "failed"
    };
    ApiError::new(
        "api_unreachable",
        format!("The account server could not be reached (the request {what})."),
    )
}

// ------------------------------------------------------------------ password

/// A password held only for the one request that needs it: owned, zeroed on drop, never printed.
pub struct Password(String);

impl Password {
    pub fn new(s: String) -> Self {
        Password(s)
    }
    fn expose(&self) -> &str {
        &self.0
    }
}
impl From<String> for Password {
    fn from(s: String) -> Self {
        Password(s)
    }
}
impl Drop for Password {
    fn drop(&mut self) {
        self.0.zeroize();
    }
}
impl fmt::Debug for Password {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("Password(<redacted>)")
    }
}

/// The second factor sent with a login to an account with two-factor authentication (zeroed on drop, never
/// printed). Without one such an account answers 401 `otp_required` (no `field`); a wrong or reused code answers
/// 401 `otp_required` with `field` = `otp` / `recoveryCode` and counts toward the failure lockout.
#[derive(Debug)]
pub enum SecondFactor {
    /// The 6-digit authenticator (TOTP) code.
    Otp(Password),
    /// A single-use recovery code (`ABCDE-FGH23`).
    RecoveryCode(Password),
}

impl SecondFactor {
    /// An authenticator code: spaces are dropped, then exactly 6 ASCII digits. `None` (input wiped) otherwise.
    pub fn otp(mut s: String) -> Option<Self> {
        s.retain(|c| !c.is_whitespace());
        if s.len() == 6 && s.bytes().all(|b| b.is_ascii_digit()) {
            return Some(SecondFactor::Otp(Password(s)));
        }
        s.zeroize();
        None
    }
    /// A recovery code: spaces are dropped and letters upper-cased, then 8–32 of `A–Z 0–9 -`. `None` (input
    /// wiped) otherwise.
    pub fn recovery_code(mut s: String) -> Option<Self> {
        s.retain(|c| !c.is_whitespace());
        s.make_ascii_uppercase();
        if (8..=32).contains(&s.len())
            && s.bytes()
                .all(|b| b.is_ascii_uppercase() || b.is_ascii_digit() || b == b'-')
        {
            return Some(SecondFactor::RecoveryCode(Password(s)));
        }
        s.zeroize();
        None
    }
}

// ------------------------------------------------------------------ launch ticket

/// A one-time game login ticket (P21, LAUNCHER §2.3.2, `POST /v1/launch/ticket`): 26 upper-case base32
/// characters, single use, valid ~60 s. The secret is never printed (redacted `Debug`) and zeroed on drop.
pub struct LaunchTicket {
    pub account: String,
    pub realm_id: u32,
    pub realm_name: String,
    pub expires_at: String,
    ticket: String,
}

impl LaunchTicket {
    /// Only for writing it into the client; never log it.
    pub fn secret(&self) -> &str {
        &self.ticket
    }
    /// For tests and the engine's own fixtures.
    pub fn from_parts(account: &str, realm_id: u32, ticket: String) -> Self {
        LaunchTicket {
            account: account.into(),
            realm_id,
            realm_name: String::new(),
            expires_at: String::new(),
            ticket,
        }
    }
}
impl Drop for LaunchTicket {
    fn drop(&mut self) {
        self.ticket.zeroize();
    }
}
impl fmt::Debug for LaunchTicket {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("LaunchTicket")
            .field("account", &self.account)
            .field("realm_id", &self.realm_id)
            .field("expires_at", &self.expires_at)
            .field("ticket", &"<redacted>")
            .finish()
    }
}

#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct LaunchTicketWire {
    account: String,
    ticket: String,
    realm_id: u32,
    #[serde(default)]
    realm_name: String,
    #[serde(default)]
    expires_at: String,
}

// ------------------------------------------------------------------ typed payloads

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct Account {
    pub id: u32,
    pub name: String,
}

/// `session` of login / refresh. Debug never prints the token.
#[derive(Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct SessionToken {
    pub token: String,
    pub expires_at: String,
}
impl fmt::Debug for SessionToken {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("SessionToken")
            .field("token", &"<redacted>")
            .field("expires_at", &self.expires_at)
            .finish()
    }
}

/// Feed token (`bbf_…`, scoped to `channels`). Debug never prints the token.
#[derive(Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct FeedToken {
    pub token: String,
    pub expires_at: String,
    pub channels: Vec<String>,
}
impl fmt::Debug for FeedToken {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("FeedToken")
            .field("token", &"<redacted>")
            .field("expires_at", &self.expires_at)
            .field("channels", &self.channels)
            .finish()
    }
}

/// `POST /v1/auth/login`
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct LoginResponse {
    pub session: SessionToken,
    pub feed_token: FeedToken,
    pub account: Account,
}

/// `POST /v1/auth/refresh` (the feed token moves to the new session server-side).
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct RefreshResponse {
    pub session: SessionToken,
    pub account: Account,
}

/// `GET /v1/auth/session`
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct SessionInfo {
    pub account: Account,
    pub expires_at: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct FeedChannel {
    pub id: String,
    pub name: String,
    pub allowed: bool,
}

/// `GET /v1/feed/channels` (Live = stable, PTR = test).
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct FeedChannels {
    pub channels: Vec<FeedChannel>,
}

/// `GET /v1/realm/status` (`routes/realm.rs::RealmStatus`).
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct RealmStatus {
    pub name: String,
    pub online: bool,
    pub auth_online: bool,
    pub flags: i64,
    pub population: f64,
    pub uptime_sec: i64,
    pub players_online: i64,
    pub build: i64,
    #[serde(default)]
    pub dbc_set: String,
    pub checked_at: String,
}

/// `GET /v1/health`
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct Health {
    pub ok: bool,
    pub version: String,
    #[serde(default)]
    pub uptime_sec: u64,
}

/// One entry of `GET /v1/account/characters` (`routes/characters.rs::char_json`).
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize, Default)]
#[serde(rename_all = "camelCase", default)]
pub struct Character {
    pub guid: u32,
    pub name: String,
    pub level: i64,
    pub race: String,
    pub race_id: i64,
    pub class: String,
    pub class_id: i64,
    pub gender: String,
    pub faction: String,
    pub zone_id: i64,
    pub zone: Option<String>,
    pub guild: Option<String>,
    pub guild_rank: Option<String>,
    pub online: bool,
    pub played_sec: i64,
    pub money: i64,
    pub honor_kills: i64,
    pub last_logout: Option<String>,
    pub pending_services: Vec<String>,
    pub hidden: bool,
}

/// One entry of `GET /v1/account/characters/deleted`.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize, Default)]
#[serde(rename_all = "camelCase", default)]
pub struct DeletedCharacter {
    pub guid: u32,
    pub name: String,
    pub level: i64,
    pub race: String,
    pub class: String,
    pub deleted_at: String,
    pub restorable_until: Option<String>,
}

// ------------------------------------------------------------------ path parameters

/// `/v1/content/{kind}`
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ContentKind {
    News,
    PatchNotes,
    Timeline,
    DevFeed,
}
impl ContentKind {
    pub fn parse(s: &str) -> Option<Self> {
        Some(match s {
            "news" => Self::News,
            "patch-notes" => Self::PatchNotes,
            "timeline" => Self::Timeline,
            "dev-feed" => Self::DevFeed,
            _ => return None,
        })
    }
    pub fn as_str(self) -> &'static str {
        match self {
            Self::News => "news",
            Self::PatchNotes => "patch-notes",
            Self::Timeline => "timeline",
            Self::DevFeed => "dev-feed",
        }
    }
}

/// Character services (`at_login` flags).
pub const CHARACTER_SERVICES: [&str; 4] = ["rename", "customize", "faction", "race"];
/// Armory search types.
pub const ARMORY_KINDS: [&str; 2] = ["character", "guild"];
/// World DB search types; detail paths are the plural (`items`, `quests`, …).
pub const DB_KINDS: [&str; 5] = ["item", "quest", "npc", "spell", "zone"];

// ------------------------------------------------------------------ client

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct LoginBody<'a> {
    account: &'a str,
    password: &'a str,
    device_id: &'a str,
    device_name: &'a str,
    #[serde(skip_serializing_if = "Option::is_none")]
    otp: Option<&'a str>,
    #[serde(skip_serializing_if = "Option::is_none")]
    recovery_code: Option<&'a str>,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct RegisterBody<'a> {
    account: &'a str,
    email: &'a str,
    password: &'a str,
    rules_version: &'a str,
    captcha: &'a str,
    locale: &'a str,
}

/// Serialise a body that contains a secret into a pre-sized buffer (no reallocation leaves stray copies).
fn secret_body<T: Serialize>(v: &T, cap: usize) -> Vec<u8> {
    let mut buf = Vec::with_capacity(cap);
    serde_json::to_writer(&mut buf, v).expect("plain struct serialises");
    buf
}

/// HTTP client for one API base URL, optionally with a bearer session token.
#[derive(Clone)]
pub struct ApiClient {
    base: Url,
    bearer: Option<String>,
    http: reqwest::Client,
}

impl fmt::Debug for ApiClient {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("ApiClient")
            .field("base", &self.base.as_str())
            .field("bearer", &self.bearer.as_ref().map(|_| "<redacted>"))
            .finish()
    }
}

impl ApiClient {
    /// `base` must pass [`base_url_ok`]; a missing trailing `/` is added.
    pub fn new(base: &str) -> Result<ApiClient, ApiError> {
        if !base_url_ok(base) {
            return Err(ApiError::new(
                "invalid_api_url",
                "The account server address must be https://…, or http:// on this PC, your LAN or Tailscale.",
            ));
        }
        let mut url =
            Url::parse(base).map_err(|e| ApiError::new("invalid_api_url", e.to_string()))?;
        if !url.path().ends_with('/') {
            let p = format!("{}/", url.path());
            url.set_path(&p);
        }
        let _ = rustls::crypto::ring::default_provider().install_default();
        let http = reqwest::Client::builder()
            .timeout(TIMEOUT)
            .connect_timeout(TIMEOUT)
            .redirect(reqwest::redirect::Policy::none())
            .no_proxy()
            .user_agent(concat!("BronzebeardLauncher/", env!("CARGO_PKG_VERSION")))
            .build()
            .map_err(|e| ApiError::new("internal", format!("http client: {e}")))?;
        Ok(ApiClient {
            base: url,
            bearer: None,
            http,
        })
    }

    pub fn with_bearer(mut self, token: impl Into<String>) -> Self {
        self.bearer = Some(token.into());
        self
    }
    pub fn set_bearer(&mut self, token: Option<String>) {
        if let Some(old) = self.bearer.as_mut() {
            old.zeroize();
        }
        self.bearer = token;
    }
    pub fn has_bearer(&self) -> bool {
        self.bearer.is_some()
    }
    pub fn base(&self) -> &Url {
        &self.base
    }

    fn url(&self, segs: &[&str], query: &[(&str, String)]) -> Url {
        let mut u = self.base.clone();
        {
            let mut p = u.path_segments_mut().expect("http(s) base has a path");
            p.pop_if_empty();
            p.extend(segs);
        }
        if !query.is_empty() {
            let mut q = u.query_pairs_mut();
            for (k, v) in query {
                q.append_pair(k, v);
            }
        }
        u
    }

    async fn send(
        &self,
        method: Method,
        url: Url,
        body: Option<Vec<u8>>,
        auth: bool,
        origin: Option<&str>,
    ) -> Result<Vec<u8>, ApiError> {
        let mut rq = self.http.request(method, url);
        if auth {
            let Some(t) = &self.bearer else {
                return Err(ApiError::new("unauthorized", "Not signed in"));
            };
            rq = rq.header(AUTHORIZATION, format!("Bearer {t}"));
        }
        if let Some(o) = origin {
            rq = rq.header(ORIGIN, o);
        }
        if let Some(b) = body {
            rq = rq.header(CONTENT_TYPE, "application/json").body(b);
        }
        let res = rq.send().await.map_err(|e| transport_error(&e))?;
        let status = res.status();
        let retry = res
            .headers()
            .get(RETRY_AFTER)
            .and_then(|v| v.to_str().ok())
            .map(str::to_string);
        let bytes = res.bytes().await.map_err(|e| transport_error(&e))?;
        if status.is_success() {
            Ok(bytes.to_vec())
        } else {
            Err(error_from_response(
                status.as_u16(),
                retry.as_deref(),
                &bytes,
            ))
        }
    }

    async fn json<T: DeserializeOwned>(
        &self,
        method: Method,
        segs: &[&str],
        query: &[(&str, String)],
        body: Option<Vec<u8>>,
        auth: bool,
    ) -> Result<T, ApiError> {
        let b = self
            .send(method, self.url(segs, query), body, auth, None)
            .await?;
        decode(&b)
    }

    async fn get<T: DeserializeOwned>(
        &self,
        segs: &[&str],
        query: &[(&str, String)],
        auth: bool,
    ) -> Result<T, ApiError> {
        self.json(Method::GET, segs, query, None, auth).await
    }

    // ---- meta
    /// `GET /v1/health`
    pub async fn health(&self) -> Result<Health, ApiError> {
        self.get(&["v1", "health"], &[], false).await
    }
    /// `GET /v1/captcha/challenge` (ALTCHA: `{algorithm, challenge, salt, signature, maxnumber}`).
    pub async fn captcha_challenge(&self) -> Result<Value, ApiError> {
        self.get(&["v1", "captcha", "challenge"], &[], false).await
    }

    // ---- launcher auth
    /// `POST /v1/auth/login`. The password is wiped as soon as the request body is built.
    pub async fn login(
        &self,
        account: &str,
        password: Password,
        device_id: &str,
        device_name: &str,
    ) -> Result<LoginResponse, ApiError> {
        self.login_2fa(account, password, None, device_id, device_name)
            .await
    }
    /// `POST /v1/auth/login` with an optional second factor (`otp` / `recoveryCode`). The password and the code
    /// are wiped as soon as the request body is built.
    pub async fn login_2fa(
        &self,
        account: &str,
        password: Password,
        second: Option<SecondFactor>,
        device_id: &str,
        device_name: &str,
    ) -> Result<LoginResponse, ApiError> {
        let (otp, recovery_code) = match &second {
            Some(SecondFactor::Otp(c)) => (Some(c.expose()), None),
            Some(SecondFactor::RecoveryCode(c)) => (None, Some(c.expose())),
            None => (None, None),
        };
        let body = LoginBody {
            account,
            password: password.expose(),
            device_id,
            device_name,
            otp,
            recovery_code,
        };
        let code_len = otp.or(recovery_code).map_or(0, str::len);
        let buf = secret_body(
            &body,
            256 + account.len()
                + 6 * password.0.len()
                + 6 * code_len
                + device_id.len()
                + device_name.len(),
        );
        drop(password);
        drop(second);
        self.json(
            Method::POST,
            &["v1", "auth", "login"],
            &[],
            Some(buf),
            false,
        )
        .await
    }
    /// `POST /v1/launch/ticket` (bearer): a one-time game login ticket for `realm_id` (None = the API's realm).
    /// The response bytes are wiped after decoding.
    pub async fn launch_ticket(&self, realm_id: Option<u32>) -> Result<LaunchTicket, ApiError> {
        let body = match realm_id {
            Some(r) => format!("{{\"realmId\":{r}}}"),
            None => "{}".to_string(),
        };
        let mut b = self
            .send(
                Method::POST,
                self.url(&["v1", "launch", "ticket"], &[]),
                Some(body.into_bytes()),
                true,
                None,
            )
            .await?;
        let r: Result<LaunchTicketWire, ApiError> = decode(&b);
        b.zeroize();
        let mut w = r?;
        let ok = w.ticket.len() == 26
            && w.ticket
                .bytes()
                .all(|c| c.is_ascii_uppercase() || (b'2'..=b'7').contains(&c));
        if !ok {
            w.ticket.zeroize();
            return Err(ApiError::new(
                "bad_response",
                "The account server sent an invalid login ticket.",
            ));
        }
        Ok(LaunchTicket {
            account: std::mem::take(&mut w.account),
            realm_id: w.realm_id,
            realm_name: std::mem::take(&mut w.realm_name),
            expires_at: std::mem::take(&mut w.expires_at),
            ticket: std::mem::take(&mut w.ticket),
        })
    }
    /// `GET /v1/auth/session`
    pub async fn session(&self) -> Result<SessionInfo, ApiError> {
        self.get(&["v1", "auth", "session"], &[], true).await
    }
    /// `POST /v1/auth/refresh`: new session token; the old one is revoked.
    pub async fn refresh(&self) -> Result<RefreshResponse, ApiError> {
        self.json(Method::POST, &["v1", "auth", "refresh"], &[], None, true)
            .await
    }
    /// `POST /v1/auth/logout` (204): revokes the session and this device's feed token.
    pub async fn logout(&self) -> Result<(), ApiError> {
        self.send(
            Method::POST,
            self.url(&["v1", "auth", "logout"], &[]),
            None,
            true,
            None,
        )
        .await
        .map(|_| ())
    }
    /// `POST /v1/account/register` (website flow: captcha + rules + email verification → 202 `{status:"pending"}`).
    /// `origin` must be one of the API's `web.origins` when sent.
    pub async fn register(
        &self,
        account: &str,
        email: &str,
        password: Password,
        rules_version: &str,
        captcha: &str,
        origin: Option<&str>,
    ) -> Result<Value, ApiError> {
        let body = RegisterBody {
            account,
            email,
            password: password.expose(),
            rules_version,
            captcha,
            locale: "en",
        };
        let buf = secret_body(
            &body,
            512 + account.len() + email.len() + 6 * password.0.len() + captcha.len(),
        );
        drop(password);
        let b = self
            .send(
                Method::POST,
                self.url(&["v1", "account", "register"], &[]),
                Some(buf),
                false,
                origin,
            )
            .await?;
        decode(&b)
    }

    // ---- feed
    /// `POST /v1/feed/token`: rotate this device's feed token (the previous one is revoked).
    pub async fn feed_token(&self) -> Result<FeedToken, ApiError> {
        self.json(Method::POST, &["v1", "feed", "token"], &[], None, true)
            .await
    }
    /// `GET /v1/feed/channels`
    pub async fn feed_channels(&self) -> Result<FeedChannels, ApiError> {
        self.get(&["v1", "feed", "channels"], &[], true).await
    }

    // ---- realm
    /// `GET /v1/realm/status`
    pub async fn realm_status(&self) -> Result<RealmStatus, ApiError> {
        self.get(&["v1", "realm", "status"], &[], false).await
    }
    /// `GET /v1/realm/status/history?range=24h|7d` → `{range, step, points:[{t, online, playersOnline, samples}]}`.
    pub async fn realm_history(&self, range: &str) -> Result<Value, ApiError> {
        let r = if range == "7d" { "7d" } else { "24h" };
        self.get(
            &["v1", "realm", "status", "history"],
            &[("range", r.into())],
            false,
        )
        .await
    }

    // ---- account + characters
    /// `GET /v1/account/characters`
    pub async fn characters(&self) -> Result<Vec<Character>, ApiError> {
        self.get(&["v1", "account", "characters"], &[], true).await
    }
    /// `GET /v1/account/characters/deleted`
    pub async fn characters_deleted(&self) -> Result<Vec<DeletedCharacter>, ApiError> {
        self.get(&["v1", "account", "characters", "deleted"], &[], true)
            .await
    }
    /// `POST /v1/account/characters/{guid}/services {service}` → 202 `{guid, service, pendingServices}`.
    pub async fn character_service(&self, guid: u32, service: &str) -> Result<Value, ApiError> {
        let body = serde_json::to_vec(&serde_json::json!({ "service": service })).expect("json");
        let g = guid.to_string();
        self.json(
            Method::POST,
            &["v1", "account", "characters", &g, "services"],
            &[],
            Some(body),
            true,
        )
        .await
    }
    /// `POST /v1/account/characters/{guid}/delete {confirmName}` → 202 `{guid, restorableUntil}`.
    pub async fn character_delete(&self, guid: u32, confirm_name: &str) -> Result<Value, ApiError> {
        let body =
            serde_json::to_vec(&serde_json::json!({ "confirmName": confirm_name })).expect("json");
        let g = guid.to_string();
        self.json(
            Method::POST,
            &["v1", "account", "characters", &g, "delete"],
            &[],
            Some(body),
            true,
        )
        .await
    }
    /// `POST /v1/account/characters/{guid}/restore` → `{guid, name}`.
    pub async fn character_restore(&self, guid: u32) -> Result<Value, ApiError> {
        let g = guid.to_string();
        self.json(
            Method::POST,
            &["v1", "account", "characters", &g, "restore"],
            &[],
            None,
            true,
        )
        .await
    }
    /// `POST /v1/account/characters/{guid}/unstuck` → `{guid, mapId, zoneId, zone, nextAvailableAt}`; 409
    /// `character_online` / `no_homebind`, 429 `cooldown` (+ Retry-After), 404 (not this account's, or an older bb-api).
    pub async fn character_unstuck(&self, guid: u32) -> Result<Value, ApiError> {
        let g = guid.to_string();
        self.json(
            Method::POST,
            &["v1", "account", "characters", &g, "unstuck"],
            &[],
            None,
            true,
        )
        .await
    }
    // ---- bug reports
    /// `POST /v1/bugs {category, title, body, characterGuid?, zone?, clientVersion?, launcherVersion?, diagnostics?}`
    /// → 201 `{id, status, createdAt}`; 400 `invalid_input` (+ field/fields), 429 `rate_limited`, 503 `unavailable`
    /// (reports closed), 404 (an older bb-api without the route).
    pub async fn bug_submit(&self, report: &Value) -> Result<Value, ApiError> {
        let body = serde_json::to_vec(report)
            .map_err(|e| ApiError::new("invalid_input", e.to_string()))?;
        self.json(Method::POST, &["v1", "bugs"], &[], Some(body), true)
            .await
    }
    /// `GET /v1/bugs/mine` → `{reports:[{id, category, title, body, character, zone, status, staffNote, createdAt, …}]}`.
    pub async fn bugs_mine(&self) -> Result<Value, ApiError> {
        self.get(&["v1", "bugs", "mine"], &[], true).await
    }
    /// `GET /v1/account/stats` → `{characters, maxLevel, maxLevelCount, playedSec, money, honorKills, achievements,
    /// byClass:[{name,count}], byRace, byLevelBand:[{band,count}], table:[character]}`.
    pub async fn stats(&self) -> Result<Value, ApiError> {
        self.get(&["v1", "account", "stats"], &[], true).await
    }
    /// `GET /v1/account/friends` → `[{character, friends:[{name, level, class, race, online, note?}]}]`.
    pub async fn friends(&self) -> Result<Value, ApiError> {
        self.get(&["v1", "account", "friends"], &[], true).await
    }

    // ---- armory (public)
    /// `GET /v1/armory/search?q=&type=character|guild` → `[{name, level, race, class, guild?}]` or
    /// `[{name, memberCount}]` (q ≥ 3 characters).
    pub async fn armory_search(&self, q: &str, kind: &str) -> Result<Value, ApiError> {
        let k = if kind == "guild" {
            "guild"
        } else {
            "character"
        };
        self.get(
            &["v1", "armory", "search"],
            &[("q", q.into()), ("type", k.into())],
            false,
        )
        .await
    }
    /// `GET /v1/armory/characters/{name}`
    pub async fn armory_character(&self, name: &str) -> Result<Value, ApiError> {
        self.get(&["v1", "armory", "characters", name], &[], false)
            .await
    }
    /// `GET /v1/armory/guilds/{name}`
    pub async fn armory_guild(&self, name: &str) -> Result<Value, ApiError> {
        self.get(&["v1", "armory", "guilds", name], &[], false)
            .await
    }

    // ---- world database (public)
    /// `GET /v1/db/search?type=&q=&page=` → `{type, q, page, pageSize, hasMore, results}`.
    pub async fn db_search(&self, kind: &str, q: &str, page: u32) -> Result<Value, ApiError> {
        if !DB_KINDS.contains(&kind) {
            return Err(ApiError::new(
                "invalid_input",
                "type must be item, quest, npc, spell or zone",
            ));
        }
        self.get(
            &["v1", "db", "search"],
            &[
                ("type", kind.into()),
                ("q", q.into()),
                ("page", page.max(1).to_string()),
            ],
            false,
        )
        .await
    }
    /// `GET /v1/db/{items|quests|npcs|spells|zones}/{id}` (`kind` singular as in [`DB_KINDS`]).
    pub async fn db_detail(&self, kind: &str, id: u32) -> Result<Value, ApiError> {
        if !DB_KINDS.contains(&kind) {
            return Err(ApiError::new(
                "invalid_input",
                "type must be item, quest, npc, spell or zone",
            ));
        }
        let plural = format!("{kind}s");
        let i = id.to_string();
        self.get(&["v1", "db", &plural, &i], &[], false).await
    }

    // ---- content (public)
    /// `GET /v1/content/{news|patch-notes|timeline|dev-feed}` → `{schema, items:[{id, date, category, title, body,
    /// url?}]}` (the website content build).
    pub async fn content(&self, kind: ContentKind) -> Result<Value, ApiError> {
        self.get(&["v1", "content", kind.as_str()], &[], false)
            .await
    }
}

fn decode<T: DeserializeOwned>(b: &[u8]) -> Result<T, ApiError> {
    serde_json::from_slice(b).map_err(|e| {
        ApiError::new(
            "bad_response",
            format!("The account server sent an unexpected answer ({e})."),
        )
    })
}

// ------------------------------------------------------------------ time helpers

/// Unix seconds of an RFC 3339 timestamp (`2026-11-11T21:15:20Z`).
pub fn unix_of(iso: &str) -> Option<i64> {
    time::OffsetDateTime::parse(iso, &time::format_description::well_known::Rfc3339)
        .ok()
        .map(|t| t.unix_timestamp())
}

pub fn now_unix() -> i64 {
    time::OffsetDateTime::now_utc().unix_timestamp()
}

/// True when `iso` is in the past or less than `secs` away (an unparsable timestamp counts as expiring).
pub fn expires_within(iso: &str, secs: i64) -> bool {
    unix_of(iso).is_none_or(|t| t - now_unix() < secs)
}

#[cfg(test)]
mod shop_api_tests;
#[cfg(test)]
mod tests;
