//! Account API wiring for the shell (P16.5, LAUNCHER.md §2.3 / §2.3.1 / §2.4 + addenda): sign-in, the DPAPI
//! session, saved accounts with quick switch, characters + services, stats, friends, armory, world DB, content,
//! feed channels and the API realm status. All HTTP is in `bb-api-client`; this module holds the active session and
//! maps errors.
//!
//! Files (all in `%APPDATA%\Bronzebeard\Launcher\`): `session.bin` = the active session (DPAPI, entropy
//! `bronzebeard-session-v1`), `sessions\<ACCOUNT>.bin` = one saved session per remembered account (same format;
//! the quick-switch list), `device-id` = random per-PC id (not secret). The password is never stored: it is moved
//! into a zeroing buffer and wiped once the login request body is built.
//!
//! Errors are `bb_api_client::ApiError` `{code, message, status?, retryAfter?, field?}`. A 401 on any authenticated
//! call clears the active session (and its saved copy) and answers `login_required`; a 401 on login is
//! `invalid_credentials`; 429 is `rate_limited` + `retryAfter`; no connection is `api_unreachable`.
//!
//! Feed token: `engine::feed_cfg` prefers the active session's feed token ([`active_feed_token`]) and falls back to
//! the DPAPI device token. `auth_session` rotates the feed token (`POST /v1/feed/token`) and refreshes the session
//! (`POST /v1/auth/refresh`) when either expires within 3 days.

use std::future::Future;
use std::path::{Path, PathBuf};
use std::sync::Mutex;

use bb_api_client::store::{self, SessionStore, StoredSession};
use bb_api_client::{ApiClient, ApiError, ContentKind, Password, SecondFactor};
use serde_json::{Value, json};
use tauri::{AppHandle, Manager};

use crate::commands::AppState;
use crate::settings;

/// Rotate / refresh when less than this is left.
const RENEW_SECS: i64 = 3 * 86400;

struct Inner {
    store: SessionStore,
    active: Option<StoredSession>,
    /// The active session is on disk (remember me) — else memory only for this run.
    remember: bool,
    /// Last problem reading the stored session at start (shown once by `auth_session`).
    load_issue: Option<String>,
}

/// Managed state: the active session.
pub struct AccountState {
    dir: PathBuf,
    inner: Mutex<Inner>,
    /// Serialises refresh / rotation (two concurrent refreshes would revoke each other's token).
    op: tokio::sync::Mutex<()>,
}

impl AccountState {
    /// Loads `session.bin` (DPAPI; no network). An unreadable or tampered file is removed and reported.
    pub fn load(config_dir: &Path) -> AccountState {
        let store = SessionStore::new(config_dir.join("session.bin"));
        let (active, load_issue) = match store.load() {
            Ok(s) => (s, None),
            Err(e) => {
                tracing::warn!("stored session ignored: {e}");
                let _ = std::fs::remove_file(store.path());
                (None, Some(e.to_string()))
            }
        };
        let remember = active.is_some();
        AccountState {
            dir: config_dir.to_path_buf(),
            inner: Mutex::new(Inner {
                store,
                active,
                remember,
                load_issue,
            }),
            op: tokio::sync::Mutex::new(()),
        }
    }
    fn saved_dir(&self) -> PathBuf {
        self.dir.join("sessions")
    }
    fn saved_file(&self, name: &str) -> Option<PathBuf> {
        name_ok(name).then(|| self.saved_dir().join(format!("{name}.bin")))
    }
    fn active(&self) -> Option<StoredSession> {
        self.inner.lock().expect("account lock").active.clone()
    }
}

fn name_ok(n: &str) -> bool {
    (1..=17).contains(&n.len()) && n.bytes().all(|b| b.is_ascii_alphanumeric())
}

fn st(app: &AppHandle) -> tauri::State<'_, AccountState> {
    app.state::<AccountState>()
}

/// The active session (shop: bearer for public reads, per-account notice state).
pub(crate) fn active_session(app: &AppHandle) -> Option<StoredSession> {
    app.try_state::<AccountState>()?.active()
}

/// The active session's feed token, if it is still valid (used by `engine::feed_cfg`).
pub fn active_feed_token(app: &AppHandle) -> Option<String> {
    let s = app.try_state::<AccountState>()?.active()?;
    let f = s.feed_token?;
    (!bb_api_client::expires_within(&f.expires_at, 0)).then_some(f.token)
}

fn err(code: &str, message: impl Into<String>) -> ApiError {
    ApiError::new(code, message)
}

pub(crate) fn login_required() -> ApiError {
    let mut e = err(
        "login_required",
        "Your sign-in has expired or was revoked. Please sign in again.",
    );
    e.status = Some(401);
    e
}

fn api_url(app: &AppHandle) -> String {
    app.state::<AppState>()
        .settings
        .lock()
        .expect("settings lock")
        .api_url
        .clone()
}

pub(crate) fn client(app: &AppHandle) -> Result<ApiClient, ApiError> {
    let u = api_url(app);
    if u.is_empty() {
        return Err(err(
            "no_api",
            "No account server is configured (Settings → apiUrl). The launcher keeps working with the device token.",
        ));
    }
    ApiClient::new(&u)
}

fn bearer_client(app: &AppHandle) -> Result<(ApiClient, StoredSession), ApiError> {
    let s = st(app).active().ok_or_else(login_required)?;
    let c = client(app)?.with_bearer(s.session_token.clone());
    Ok((c, s))
}

/// Forget the active session (memory, `session.bin`, its saved copy).
pub(crate) fn clear_active(app: &AppHandle) {
    let a = st(app);
    let mut i = a.inner.lock().expect("account lock");
    if let Some(s) = i.active.take()
        && let Some(f) = a.saved_file(&s.account.name)
    {
        let _ = std::fs::remove_file(f);
    }
    i.store.clear();
    i.remember = false;
    tracing::info!("active session cleared");
}

/// Store `s` as the active session (+ its saved copy when remembered). Returns the DPAPI warning, if any.
fn set_active(
    app: &AppHandle,
    s: StoredSession,
    remember: bool,
) -> Result<Option<String>, ApiError> {
    let a = st(app);
    let mut i = a.inner.lock().expect("account lock");
    i.store
        .save(&s, remember)
        .map_err(|e| err("session_store", e.to_string()))?;
    if remember
        && i.store.warning().is_none()
        && let Some(f) = a.saved_file(&s.account.name)
        && let Err(e) = store::write_file(&f, &s)
    {
        tracing::warn!("saved-account copy not written: {e}");
    }
    i.active = Some(s);
    i.remember = remember;
    Ok(i.store.warning().map(str::to_string))
}

/// Run an authenticated call; 401 → clear the session, `login_required`.
pub(crate) async fn authed<T, F, Fut>(app: &AppHandle, f: F) -> Result<T, ApiError>
where
    F: FnOnce(ApiClient) -> Fut,
    Fut: Future<Output = Result<T, ApiError>>,
{
    let (c, _) = bearer_client(app)?;
    match f(c).await {
        Err(e) if e.is_unauthorized() => {
            clear_active(app);
            Err(login_required())
        }
        r => r,
    }
}

fn device_name() -> String {
    let n: String = std::env::var("COMPUTERNAME")
        .unwrap_or_default()
        .chars()
        .filter(|c| c.is_ascii_alphanumeric() || matches!(c, '-' | '_' | ' '))
        .take(48)
        .collect();
    if n.trim().is_empty() {
        "Atherion Launcher".into()
    } else {
        format!("Launcher on {n}")
    }
}

fn view(s: &StoredSession, offline: bool, remember: bool, warning: Option<String>) -> Value {
    json!({
        "account": s.account,
        "expiresAt": s.expires_at,
        "feedToken": {
            "channels": s.feed_token.as_ref().map(|f| f.channels.clone()).unwrap_or_default(),
            "expiresAt": s.feed_token.as_ref().map(|f| f.expires_at.clone()).unwrap_or_default(),
        },
        "deviceName": s.device_name,
        "offline": offline,
        "remembered": remember,
        "warning": warning,
    })
}

fn remember_flag(app: &AppHandle) -> bool {
    st(app).inner.lock().expect("account lock").remember
}

fn save_last_account(app: &AppHandle, name: &str) {
    let state = app.state::<AppState>();
    let mut cur = state.settings.lock().expect("settings lock");
    let merged = settings::merged(&cur, &json!({ "lastAccountName": name }));
    match settings::save(&state.paths.settings_file(), &merged, &state.defaults) {
        Ok((stored, _)) => *cur = stored,
        Err(e) => tracing::warn!("lastAccountName not saved: {e}"),
    }
}

// ------------------------------------------------------------------ auth commands

/// The optional second factor of a login: at most one of the 6-digit `otp` and a `recovery_code` (empty = not
/// sent). A malformed code is refused here (`invalid_input` + `field`) without a request.
fn second_factor(
    otp: Option<String>,
    recovery_code: Option<String>,
) -> Result<Option<SecondFactor>, ApiError> {
    let otp = otp.filter(|s| !s.trim().is_empty());
    let recovery_code = recovery_code.filter(|s| !s.trim().is_empty());
    match (otp, recovery_code) {
        (None, None) => Ok(None),
        (Some(o), None) => SecondFactor::otp(o).map(Some).ok_or_else(|| {
            err(
                "invalid_input",
                "Enter the 6-digit code from your authenticator app.",
            )
            .with_field("otp")
        }),
        (None, Some(r)) => SecondFactor::recovery_code(r).map(Some).ok_or_else(|| {
            err("invalid_input", "Enter a recovery code (like ABCDE-FGH23).")
                .with_field("recoveryCode")
        }),
        (Some(o), Some(r)) => {
            drop((SecondFactor::otp(o), SecondFactor::recovery_code(r)));
            Err(err(
                "invalid_input",
                "Send either an authenticator code or a recovery code.",
            )
            .with_field("otp"))
        }
    }
}

/// `POST /v1/auth/login`. `remember` = keep the session (DPAPI) and add the account to the quick-switch list.
/// `otp` / `recovery_code` = the second factor for an account with two-factor authentication; such an account
/// answers 401 `otp_required` without one (no `field`) or with a wrong one (`field` = `otp` / `recoveryCode`).
#[tauri::command]
pub async fn auth_login(
    app: AppHandle,
    account: String,
    password: String,
    remember: bool,
    otp: Option<String>,
    recovery_code: Option<String>,
) -> Result<Value, ApiError> {
    let password = Password::new(password);
    let second = second_factor(otp, recovery_code)?;
    let name = account.trim().to_string();
    if name.is_empty() || name.chars().count() > 32 || name.chars().any(char::is_control) {
        return Err(err("invalid_input", "Enter your account name.").with_field("account"));
    }
    let c = client(&app)?;
    let a = st(&app);
    let device_id = store::device_id(&a.dir);
    let device = device_name();
    let _g = a.op.lock().await;
    let r = c
        .login_2fa(&name, password, second, &device_id, &device)
        .await?;
    let s = StoredSession {
        schema: store::SCHEMA,
        session_token: r.session.token,
        expires_at: r.session.expires_at,
        account: r.account,
        feed_token: Some(r.feed_token),
        device_id,
        device_name: device,
        last_used: bb_api_client::now_unix(),
    };
    let warning = set_active(&app, s.clone(), remember)?;
    if remember {
        save_last_account(&app, &s.account.name);
    }
    crate::shop::session_changed(&app);
    tracing::info!(account = %s.account.name, remember, "signed in");
    Ok(view(&s, false, remember, warning))
}

/// Check the stored session with the API, refresh it / rotate the feed token when they expire within 3 days.
/// `null` = no session stored (the UI shows its sign-in screen). API unreachable → the stored session with
/// `offline: true` (update / play keep working on the stored feed token).
#[tauri::command]
pub async fn auth_session(app: AppHandle) -> Result<Option<Value>, ApiError> {
    let a = st(&app);
    let _g = a.op.lock().await;
    let issue = a.inner.lock().expect("account lock").load_issue.take();
    let Some(mut s) = a.active() else {
        if let Some(i) = issue {
            tracing::info!("no session: {i}");
        }
        return Ok(None);
    };
    let remember = remember_flag(&app);
    let warning = a
        .inner
        .lock()
        .expect("account lock")
        .store
        .warning()
        .map(str::to_string);
    let mut c = match client(&app) {
        Ok(c) => c.with_bearer(s.session_token.clone()),
        Err(_) => return Ok(Some(view(&s, true, remember, warning))),
    };
    match c.session().await {
        Ok(info) => {
            s.account = info.account;
            s.expires_at = info.expires_at;
        }
        Err(e) if e.is_unauthorized() => {
            clear_active(&app);
            return Err(login_required());
        }
        Err(e) => {
            tracing::info!("account server not reachable ({}); offline session", e.code);
            return Ok(Some(view(&s, true, remember, warning)));
        }
    }
    let mut changed = false;
    if bb_api_client::expires_within(&s.expires_at, RENEW_SECS) {
        match c.refresh().await {
            Ok(r) => {
                s.session_token = r.session.token;
                s.expires_at = r.session.expires_at;
                c.set_bearer(Some(s.session_token.clone()));
                changed = true;
                tracing::info!("session refreshed");
            }
            Err(e) if e.is_unauthorized() => {
                clear_active(&app);
                return Err(login_required());
            }
            Err(e) => tracing::warn!("session refresh failed: {e}"),
        }
    }
    if s.feed_token
        .as_ref()
        .is_none_or(|f| bb_api_client::expires_within(&f.expires_at, RENEW_SECS))
    {
        match c.feed_token().await {
            Ok(f) => {
                s.feed_token = Some(f);
                changed = true;
                tracing::info!("feed token rotated");
            }
            Err(e) if e.is_unauthorized() => {
                clear_active(&app);
                return Err(login_required());
            }
            Err(e) => tracing::warn!("feed token rotation failed: {e}"),
        }
    }
    let warning = if changed {
        set_active(&app, s.clone(), remember)?
    } else {
        warning
    };
    if !changed {
        a.inner.lock().expect("account lock").active = Some(s.clone());
    }
    Ok(Some(view(&s, false, remember, warning)))
}

/// `POST /v1/auth/refresh` now (session rotation; the feed token moves to the new session server-side).
#[tauri::command]
pub async fn auth_refresh(app: AppHandle) -> Result<Value, ApiError> {
    let a = st(&app);
    let _g = a.op.lock().await;
    let (c, mut s) = bearer_client(&app)?;
    let r = match c.refresh().await {
        Ok(r) => r,
        Err(e) if e.is_unauthorized() => {
            clear_active(&app);
            return Err(login_required());
        }
        Err(e) => return Err(e),
    };
    s.session_token = r.session.token;
    s.expires_at = r.session.expires_at;
    s.account = r.account;
    let remember = remember_flag(&app);
    let warning = set_active(&app, s.clone(), remember)?;
    Ok(view(&s, false, remember, warning))
}

/// `POST /v1/auth/logout` (revokes the session + this device's feed token) and forget the session locally —
/// also when the API is unreachable or the session was already revoked.
#[tauri::command]
pub async fn auth_logout(app: AppHandle) -> Result<(), ApiError> {
    let a = st(&app);
    let _g = a.op.lock().await;
    if let Ok((c, s)) = bearer_client(&app) {
        if let Err(e) = c.logout().await {
            tracing::info!(account = %s.account.name, "logout not confirmed by the API ({}); forgotten locally", e.code);
        }
        clear_active(&app);
        tracing::info!(account = %s.account.name, "signed out");
        crate::shop::session_changed(&app);
    }
    Ok(())
}

fn saved_list(app: &AppHandle) -> Vec<Value> {
    let a = st(app);
    let active = a.active();
    let mut out: Vec<(i64, Value)> = vec![];
    let mut seen_active = false;
    if let Ok(rd) = std::fs::read_dir(a.saved_dir()) {
        for e in rd.flatten() {
            let p = e.path();
            let Some(stem) = p.file_stem().and_then(|s| s.to_str()) else {
                continue;
            };
            if p.extension().and_then(|x| x.to_str()) != Some("bin") || !name_ok(stem) {
                continue;
            }
            match store::read_file(&p) {
                Ok(Some(s)) if s.account.name == stem => {
                    let is_active = active
                        .as_ref()
                        .is_some_and(|x| x.account.name == s.account.name);
                    seen_active |= is_active;
                    let last = if is_active {
                        active.as_ref().map_or(s.last_used, |x| x.last_used)
                    } else {
                        s.last_used
                    };
                    out.push((last, json!({"name": s.account.name, "lastUsed": last * 1000, "active": is_active})));
                }
                _ => tracing::warn!(file = %p.display(), "saved account unreadable; skipped"),
            }
        }
    }
    if let (false, Some(s)) = (seen_active, active) {
        out.push((
            s.last_used,
            json!({"name": s.account.name, "lastUsed": s.last_used * 1000, "active": true}),
        ));
    }
    out.sort_by_key(|a| std::cmp::Reverse(a.0));
    out.into_iter().map(|(_, v)| v).collect()
}

/// Saved accounts (quick switch), newest first: `[{name, lastUsed (ms), active}]`.
#[tauri::command]
pub fn accounts_saved(app: AppHandle) -> Vec<Value> {
    saved_list(&app)
}

/// Make a saved account the active one (checked with the API; 401 → it is forgotten, `login_required`).
#[tauri::command]
pub async fn account_switch(app: AppHandle, name: String) -> Result<Value, ApiError> {
    let a = st(&app);
    let f = a
        .saved_file(&name)
        .ok_or_else(|| err("invalid_input", "Unknown account name").with_field("name"))?;
    let mut s = match store::read_file(&f) {
        Ok(Some(s)) if s.account.name == name => s,
        Ok(_) => {
            return Err(err(
                "not_found",
                format!("{name} is not a saved account. Sign in once with “remember me”."),
            ));
        }
        Err(e) => {
            let _ = std::fs::remove_file(&f);
            return Err(err("session_store", e.to_string()));
        }
    };
    s.last_used = bb_api_client::now_unix();
    {
        let _g = a.op.lock().await;
        set_active(&app, s.clone(), true)?;
    }
    save_last_account(&app, &name);
    tracing::info!(account = %name, "switched account");
    crate::shop::session_changed(&app);
    match auth_session(app.clone()).await? {
        Some(v) => Ok(v),
        None => Err(login_required()),
    }
}

/// Remove a saved account from this PC (its session is revoked on the API when reachable).
#[tauri::command]
pub async fn account_forget(app: AppHandle, name: String) -> Result<Vec<Value>, ApiError> {
    let a = st(&app);
    let f = a
        .saved_file(&name)
        .ok_or_else(|| err("invalid_input", "Unknown account name").with_field("name"))?;
    if a.active().is_some_and(|s| s.account.name == name) {
        auth_logout(app.clone()).await?;
    } else if let Ok(Some(s)) = store::read_file(&f)
        && let Ok(c) = client(&app)
    {
        let _ = c.with_bearer(s.session_token).logout().await;
    }
    let _ = std::fs::remove_file(&f);
    Ok(saved_list(&app))
}

// ------------------------------------------------------------------ account data (bearer)

/// `GET /v1/account/characters`
#[tauri::command]
pub async fn account_characters(app: AppHandle) -> Result<Vec<bb_api_client::Character>, ApiError> {
    authed(&app, |c| async move { c.characters().await }).await
}

/// `GET /v1/account/characters/deleted`
#[tauri::command]
pub async fn account_characters_deleted(
    app: AppHandle,
) -> Result<Vec<bb_api_client::DeletedCharacter>, ApiError> {
    authed(&app, |c| async move { c.characters_deleted().await }).await
}

/// `POST /v1/account/characters/{guid}/services` (rename | customize | faction | race).
#[tauri::command]
pub async fn character_service(
    app: AppHandle,
    guid: u32,
    service: String,
) -> Result<Value, ApiError> {
    if !bb_api_client::CHARACTER_SERVICES.contains(&service.as_str()) {
        return Err(err(
            "invalid_input",
            "service must be rename, customize, faction or race",
        )
        .with_field("service"));
    }
    authed(&app, |c| async move {
        c.character_service(guid, &service).await
    })
    .await
}

/// `POST /v1/account/characters/{guid}/delete {confirmName}` (soft delete, restorable within CharDelete.KeepDays).
#[tauri::command]
pub async fn character_delete(
    app: AppHandle,
    guid: u32,
    confirm_name: String,
) -> Result<Value, ApiError> {
    if confirm_name.trim().is_empty() || confirm_name.chars().count() > 24 {
        return Err(
            err("invalid_input", "Type the character's name to confirm.").with_field("confirmName"),
        );
    }
    authed(&app, |c| async move {
        c.character_delete(guid, confirm_name.trim()).await
    })
    .await
}

/// `POST /v1/account/characters/{guid}/restore`
#[tauri::command]
pub async fn character_restore(app: AppHandle, guid: u32) -> Result<Value, ApiError> {
    authed(&app, |c| async move { c.character_restore(guid).await }).await
}

/// `POST /v1/account/characters/{guid}/unstuck` (offline character → hearthstone bind point, per-character cooldown).
#[tauri::command]
pub async fn character_unstuck(app: AppHandle, guid: u32) -> Result<Value, ApiError> {
    authed(&app, |c| async move { c.character_unstuck(guid).await }).await
}

/// One "Report a bug" form as the UI sends it. The launcher adds its own version and, when asked, the diagnostics
/// summary itself (the UI never passes diagnostics text, so nothing else can ride along).
#[derive(serde::Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct BugReportInput {
    pub category: String,
    pub title: String,
    pub body: String,
    #[serde(default)]
    pub character_guid: Option<u32>,
    #[serde(default)]
    pub zone: Option<String>,
    #[serde(default)]
    pub client_version: Option<String>,
}

/// The JSON body of `POST /v1/bugs` (pure; unit-tested).
pub(crate) fn bug_report_body(
    r: &BugReportInput,
    launcher_version: &str,
    diagnostics: Option<Value>,
) -> Value {
    let mut b = json!({
        "category": r.category.trim(),
        "title": r.title.trim(),
        "body": r.body.trim(),
        "launcherVersion": launcher_version,
    });
    if let Some(g) = r.character_guid.filter(|g| *g != 0) {
        b["characterGuid"] = json!(g);
    }
    if let Some(z) = r.zone.as_deref().map(str::trim).filter(|z| !z.is_empty()) {
        b["zone"] = json!(z);
    }
    if let Some(v) = r
        .client_version
        .as_deref()
        .map(str::trim)
        .filter(|v| !v.is_empty())
    {
        b["clientVersion"] = json!(v);
    }
    if let Some(d) = diagnostics {
        b["diagnostics"] = d;
    }
    b
}

/// `POST /v1/bugs`: "Report a bug". `attachDiagnostics` adds the redacted 10-line diagnostics summary (the same text
/// as "Copy summary"; never logs, dumps or files).
#[tauri::command]
pub async fn bug_report_submit(
    app: AppHandle,
    report: BugReportInput,
    attach_diagnostics: bool,
) -> Result<Value, ApiError> {
    if report.title.trim().chars().count() > 120 || report.body.trim().chars().count() > 8000 {
        return Err(err(
            "invalid_input",
            "The title or the description is too long.",
        ));
    }
    let diag = attach_diagnostics.then(|| crate::engine::diagnostics_summary_json(&app));
    let body = bug_report_body(&report, &app.package_info().version.to_string(), diag);
    tracing::info!(category = %report.category, diagnostics = attach_diagnostics, "bug report");
    authed(&app, |c| async move { c.bug_submit(&body).await }).await
}

/// `GET /v1/bugs/mine` ("My reports" with status).
#[tauri::command]
pub async fn bug_reports_mine(app: AppHandle) -> Result<Value, ApiError> {
    authed(&app, |c| async move { c.bugs_mine().await }).await
}

/// `GET /v1/account/stats`
#[tauri::command]
pub async fn account_stats(app: AppHandle) -> Result<Value, ApiError> {
    authed(&app, |c| async move { c.stats().await }).await
}

/// `GET /v1/account/friends` (in-game friend lists of the account's characters + presence).
#[tauri::command]
pub async fn account_friends(app: AppHandle) -> Result<Value, ApiError> {
    authed(&app, |c| async move { c.friends().await }).await
}

/// `GET /v1/feed/channels` (Live = stable, PTR = test, `allowed` per account).
#[tauri::command]
pub async fn feed_channels(app: AppHandle) -> Result<bb_api_client::FeedChannels, ApiError> {
    authed(&app, |c| async move { c.feed_channels().await }).await
}

// ------------------------------------------------------------------ public data

fn search_text(q: &str, min: usize) -> Result<String, ApiError> {
    let t = q.trim();
    let n = t.chars().count();
    if n < min || n > 64 || t.chars().any(char::is_control) {
        return Err(err("invalid_input", format!("Type {min} to 64 characters.")).with_field("q"));
    }
    Ok(t.to_string())
}

/// `GET /v1/armory/search?q=&type=character|guild`
#[tauri::command]
pub async fn armory_search(
    app: AppHandle,
    q: String,
    kind: Option<String>,
) -> Result<Value, ApiError> {
    let kind = kind.unwrap_or_else(|| "character".into());
    if !bb_api_client::ARMORY_KINDS.contains(&kind.as_str()) {
        return Err(err("invalid_input", "kind must be character or guild").with_field("kind"));
    }
    let q = search_text(&q, 3)?;
    client(&app)?.armory_search(&q, &kind).await
}

/// `GET /v1/armory/characters/{name}`
#[tauri::command]
pub async fn armory_character(app: AppHandle, name: String) -> Result<Value, ApiError> {
    let n = name.trim();
    if n.is_empty() || n.chars().count() > 24 || n.chars().any(char::is_control) {
        return Err(err("invalid_input", "Unknown character name").with_field("name"));
    }
    client(&app)?.armory_character(n).await
}

/// `GET /v1/db/search?type=&q=&page=`
#[tauri::command]
pub async fn db_search(
    app: AppHandle,
    kind: String,
    q: String,
    page: Option<u32>,
) -> Result<Value, ApiError> {
    if !bb_api_client::DB_KINDS.contains(&kind.as_str()) {
        return Err(err(
            "invalid_input",
            "kind must be item, quest, npc, spell or zone",
        )
        .with_field("kind"));
    }
    let q = search_text(&q, 2)?;
    let page = page.unwrap_or(1).clamp(1, 20);
    client(&app)?.db_search(&kind, &q, page).await
}

/// `GET /v1/db/{kind}s/{id}`: one world-database record (item tooltips in the Armory and Database pages).
#[tauri::command]
pub async fn db_detail(app: AppHandle, kind: String, id: u32) -> Result<Value, ApiError> {
    if !bb_api_client::DB_KINDS.contains(&kind.as_str()) {
        return Err(err(
            "invalid_input",
            "kind must be item, quest, npc, spell or zone",
        )
        .with_field("kind"));
    }
    if id == 0 {
        return Err(err("invalid_input", "id must be positive").with_field("id"));
    }
    client(&app)?.db_detail(&kind, id).await
}

/// `GET /v1/content/{news|patch-notes|timeline|dev-feed}`
#[tauri::command]
pub async fn content_get(app: AppHandle, kind: String) -> Result<Value, ApiError> {
    let k = ContentKind::parse(&kind).ok_or_else(|| {
        err(
            "invalid_input",
            "kind must be news, patch-notes, timeline or dev-feed",
        )
        .with_field("kind")
    })?;
    client(&app)?.content(k).await
}

/// `GET /v1/realm/status` (the TCP probe `realm_status` stays the fallback when this fails).
#[tauri::command]
pub async fn realm_status_api(app: AppHandle) -> Result<bb_api_client::RealmStatus, ApiError> {
    client(&app)?.realm_status().await
}

trait WithField {
    fn with_field(self, f: &str) -> Self;
}
impl WithField for ApiError {
    fn with_field(mut self, f: &str) -> Self {
        self.field = Some(f.to_string());
        self
    }
}

#[cfg(test)]
mod tests {
    #[test]
    fn bug_report_body_shape() {
        let r = super::BugReportInput {
            category: "quest".into(),
            title: "  Hogger does not respawn ".into(),
            body: "Waited 20 minutes.
"
            .into(),
            character_guid: Some(0),
            zone: Some("  ".into()),
            client_version: Some("0.4.5".into()),
        };
        let b = super::bug_report_body(&r, "0.5.8", None);
        assert_eq!(
            b,
            serde_json::json!({"category": "quest", "title": "Hogger does not respawn", "body": "Waited 20 minutes.",
                "launcherVersion": "0.5.8", "clientVersion": "0.4.5"})
        );
        let r = super::BugReportInput {
            character_guid: Some(102),
            zone: Some("Elwynn Forest".into()),
            client_version: None,
            ..r
        };
        let d = serde_json::json!({"format": "atherion-summary-1", "lines": ["os: x"]});
        let b = super::bug_report_body(&r, "0.5.8", Some(d.clone()));
        assert_eq!(
            (&b["characterGuid"], &b["zone"], &b["diagnostics"]),
            (
                &serde_json::json!(102),
                &serde_json::json!("Elwynn Forest"),
                &d
            )
        );
        assert!(b.get("clientVersion").is_none());
    }

    #[test]
    fn saved_account_names_are_file_safe() {
        assert!(super::name_ok("THORGRIM"));
        assert!(super::name_ok("BBLTEST123456"));
        for bad in [
            "",
            "..",
            "a/b",
            "A B",
            "CON.bin",
            "x".repeat(18).as_str(),
            "Ä",
        ] {
            assert!(!super::name_ok(bad), "{bad}");
        }
    }

    #[test]
    fn search_text_bounds() {
        assert!(super::search_text("ab", 3).is_err());
        assert_eq!(super::search_text("  abc ", 3).unwrap(), "abc");
        assert!(super::search_text(&"x".repeat(65), 2).is_err());
        assert_eq!(
            super::search_text("a\u{7}b", 2)
                .unwrap_err()
                .field
                .as_deref(),
            Some("q")
        );
    }

    #[test]
    fn second_factor_input() {
        use bb_api_client::SecondFactor;
        let f = |o: Option<&str>, r: Option<&str>| {
            super::second_factor(o.map(Into::into), r.map(Into::into))
        };
        assert!(matches!(f(None, None), Ok(None)));
        assert!(matches!(f(Some(" "), Some("")), Ok(None)));
        assert!(matches!(
            f(Some("123 456"), None),
            Ok(Some(SecondFactor::Otp(_)))
        ));
        assert!(matches!(
            f(None, Some("abcde-fgh23")),
            Ok(Some(SecondFactor::RecoveryCode(_)))
        ));
        for (o, r, field) in [
            (Some("12345"), None, "otp"),
            (None, Some("x"), "recoveryCode"),
            (Some("123456"), Some("ABCDE-FGH23"), "otp"),
        ] {
            let e = f(o, r).unwrap_err();
            assert_eq!(
                (e.code.as_str(), e.field.as_deref()),
                ("invalid_input", Some(field))
            );
        }
    }
}
