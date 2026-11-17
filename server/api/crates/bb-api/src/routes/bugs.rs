//! Bug reports from the launcher ("Report a bug") and the website (/bugs): `POST /v1/bugs`, `GET /v1/bugs/mine`, and
//! the staff twins `GET /v1/bugs/admin` + `PATCH /v1/bugs/admin/{id}` (status + a short public note).
//!
//! Same auth as the other account routes (launcher bearer or web cookie + CSRF). A report keeps only what the player
//! typed, an optional character of their own account (name + zone resolved here), the client/launcher versions and,
//! when the player ticks "attach diagnostics summary", the launcher's 10-line summary as a JSON object (≤ 32 KiB). Logs,
//! dumps and files are never accepted.

use crate::auth::{audit, gm_level, AnyAuth, Session, Via};
use crate::db::RowExt;
use crate::error::{ApiError, ApiResult, FieldError};
use crate::extract::{ClientIp, JsonBody};
use crate::security::{ip_prefix, iso, now};
use crate::AppState;
use axum::extract::{FromRequestParts, Path, Query, State};
use axum::http::request::Parts;
use axum::http::StatusCode;
use axum::response::{IntoResponse, Response};
use axum::routing::{get, patch, post};
use axum::{Json, Router};
use serde::Deserialize;
use serde_json::{json, Value};

pub const CATEGORIES: [&str; 7] = ["gameplay", "quest", "item", "npc", "launcher", "website", "other"];
pub const STATUSES: [&str; 4] = ["open", "confirmed", "fixed", "wontfix"];
pub const TITLE_MAX: usize = 120;
pub const TITLE_MIN: usize = 5;
pub const BODY_MAX: usize = 8000;
pub const BODY_MIN: usize = 10;
pub const ZONE_MAX: usize = 64;
pub const VERSION_MAX: usize = 32;
pub const NOTE_MAX: usize = 500;
/// Serialised size limit of the diagnostics summary object.
pub const DIAG_MAX_BYTES: usize = 32 * 1024;
/// Request body limit of the bug routes (body ≤ 8000 code points ≤ 32 000 bytes, diagnostics ≤ 32 KiB, the rest small).
pub const BODY_LIMIT_BYTES: usize = 96 * 1024;
/// "My reports" shows the newest this many.
pub const MINE_MAX: i64 = 50;
pub const ADMIN_PAGE: i64 = 50;

pub fn router() -> Router<AppState> {
    Router::new()
        .route("/v1/bugs", post(submit))
        .route("/v1/bugs/mine", get(mine))
        .route("/v1/bugs/admin", get(admin_list))
        .route("/v1/bugs/admin/{id}", patch(admin_update))
}

#[derive(Deserialize, Default)]
#[serde(default, rename_all = "camelCase")]
pub struct SubmitBody {
    category: Option<String>,
    title: Option<String>,
    body: Option<String>,
    character_guid: Option<u32>,
    zone: Option<String>,
    client_version: Option<String>,
    launcher_version: Option<String>,
    diagnostics: Option<Value>,
}

/// The checked report (everything the INSERT needs except account, character and request facts).
#[derive(Debug, PartialEq)]
pub struct Checked {
    pub category: String,
    pub title: String,
    pub body: String,
    pub zone: Option<String>,
    pub client_version: Option<String>,
    pub launcher_version: Option<String>,
    pub diagnostics: Option<String>,
}

fn fe(field: &'static str, message: impl Into<String>) -> FieldError {
    FieldError {
        field,
        code: "invalid_input",
        message: message.into(),
    }
}

/// One line of text: trimmed, control characters dropped, inner whitespace runs collapsed to one space.
pub fn one_line(raw: &str) -> String {
    raw.split(|c: char| c.is_whitespace() || c.is_control())
        .filter(|w| !w.is_empty())
        .collect::<Vec<_>>()
        .join(" ")
}

/// Multi-line text: CRLF → LF, control characters other than LF/TAB dropped, trimmed.
pub fn multi_line(raw: &str) -> String {
    raw.replace("\r\n", "\n")
        .chars()
        .filter(|c| !c.is_control() || matches!(c, '\n' | '\t'))
        .collect::<String>()
        .trim()
        .to_string()
}

/// Optional short field (zone, versions): empty → None; too long → error.
fn short(raw: Option<&str>, field: &'static str, max: usize, errs: &mut Vec<FieldError>) -> Option<String> {
    let v = one_line(raw.unwrap_or(""));
    if v.is_empty() {
        return None;
    }
    if v.chars().count() > max {
        errs.push(fe(field, format!("At most {max} characters.")));
        return None;
    }
    Some(v)
}

/// Shape checks for POST /v1/bugs (no DB): category, title 5–120, body 10–8000, optional zone/versions, diagnostics a
/// JSON object ≤ 32 KiB serialised.
pub fn check(b: &SubmitBody) -> Result<Checked, Vec<FieldError>> {
    let mut errs = vec![];
    let category = b.category.as_deref().unwrap_or("").trim().to_ascii_lowercase();
    if !CATEGORIES.contains(&category.as_str()) {
        errs.push(fe("category", format!("Pick a category: {}.", CATEGORIES.join(", "))));
    }
    let title = one_line(b.title.as_deref().unwrap_or(""));
    let n = title.chars().count();
    if !(TITLE_MIN..=TITLE_MAX).contains(&n) {
        errs.push(fe("title", format!("Use {TITLE_MIN}–{TITLE_MAX} characters.")));
    }
    let body = multi_line(b.body.as_deref().unwrap_or(""));
    let n = body.chars().count();
    if !(BODY_MIN..=BODY_MAX).contains(&n) {
        errs.push(fe("body", format!("Describe the problem in {BODY_MIN}–{BODY_MAX} characters.")));
    }
    let zone = short(b.zone.as_deref(), "zone", ZONE_MAX, &mut errs);
    let client_version = short(b.client_version.as_deref(), "clientVersion", VERSION_MAX, &mut errs);
    let launcher_version = short(b.launcher_version.as_deref(), "launcherVersion", VERSION_MAX, &mut errs);
    let diagnostics = match &b.diagnostics {
        None | Some(Value::Null) => None,
        Some(v @ Value::Object(_)) => {
            let s = serde_json::to_string(v).unwrap_or_default();
            if s.len() > DIAG_MAX_BYTES {
                errs.push(fe("diagnostics", "The diagnostics summary is too large (32 KiB at most)."));
                None
            } else {
                Some(s)
            }
        }
        Some(_) => {
            errs.push(fe("diagnostics", "The diagnostics summary must be a JSON object."));
            None
        }
    };
    if !errs.is_empty() {
        return Err(errs);
    }
    Ok(Checked {
        category,
        title,
        body,
        zone,
        client_version,
        launcher_version,
        diagnostics,
    })
}

fn source(s: &Session) -> &'static str {
    match s.via {
        Via::Bearer => "launcher",
        Via::Cookie => "web",
    }
}

/// POST /v1/bugs {category, title, body, characterGuid?, zone?, clientVersion?, launcherVersion?, diagnostics?}
/// → 201 {id, status, createdAt}
pub async fn submit(State(st): State<AppState>, ClientIp(ip): ClientIp, AnyAuth(s): AnyAuth, JsonBody(b): JsonBody<SubmitBody>) -> ApiResult<Response> {
    if !st.cfg.bugs.enabled {
        return Err(ApiError::unavailable("Bug reports are closed right now"));
    }
    let c = check(&b).map_err(ApiError::invalid_fields)?;
    st.limiter
        .check_all(&[
            (&format!("bugs-h:{}", s.account_id), st.cfg.bugs.per_account_per_hour, std::time::Duration::from_secs(3600)),
            (&format!("bugs-d:{}", s.account_id), st.cfg.bugs.per_account_per_day, std::time::Duration::from_secs(86400)),
        ])
        .map_err(ApiError::rate_limited)?;
    // the character must belong to this account; its zone fills in a missing zone
    let (char_name, zone) = match b.character_guid {
        None | Some(0) => (None, c.zone.clone()),
        Some(guid) => {
            let r = sqlx::query(&st.db.sql("SELECT name, zone FROM {chars}.characters WHERE guid = ? AND account = ?"))
                .bind(guid)
                .bind(s.account_id)
                .fetch_optional(&st.db.pool)
                .await?
                .ok_or_else(|| ApiError::invalid("characterGuid", "Pick one of your own characters"))?;
            let z = c.zone.clone().or_else(|| st.dbc().zone(r.i("zone")).map(|z| z.chars().take(ZONE_MAX).collect()));
            (Some(r.s("name")), z)
        }
    };
    let t = now();
    let res = sqlx::query(&st.db.sql(
        "INSERT INTO {web}.bug_report (account_id, account_name, category, title, body, character_guid, character_name, zone, client_version, \
         launcher_version, source, diagnostics, status, ip_prefix, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?, ?)",
    ))
    .bind(s.account_id)
    .bind(&s.account)
    .bind(&c.category)
    .bind(&c.title)
    .bind(&c.body)
    .bind(char_name.as_ref().and(b.character_guid))
    .bind(&char_name)
    .bind(&zone)
    .bind(&c.client_version)
    .bind(&c.launcher_version)
    .bind(source(&s))
    .bind(&c.diagnostics)
    .bind(ip_prefix(ip))
    .bind(t)
    .bind(t)
    .execute(&st.db.pool)
    .await?;
    let id = res.last_insert_id();
    audit(&st, Some(s.account_id), "bug_report", ip, Some(&format!("#{id} {}", c.category))).await;
    Ok((StatusCode::CREATED, Json(json!({"id": id, "status": "open", "createdAt": iso(t)}))).into_response())
}

const COLS: &str = "id, account_id, account_name, category, title, body, character_guid, character_name, zone, client_version, launcher_version, \
                    source, diagnostics, status, staff_note, created_at, updated_at";

/// A report as the reporter sees it (no IP, no account id).
fn view(r: &sqlx::mysql::MySqlRow) -> Value {
    json!({
        "id": r.i("id"),
        "category": r.s("category"),
        "title": r.s("title"),
        "body": r.s("body"),
        "character": r.os("character_name"),
        "zone": r.os("zone"),
        "clientVersion": r.os("client_version"),
        "launcherVersion": r.os("launcher_version"),
        "source": r.s("source"),
        "diagnosticsAttached": r.os("diagnostics").is_some(),
        "status": r.s("status"),
        "staffNote": r.os("staff_note"),
        "createdAt": iso(r.i("created_at")),
        "updatedAt": iso(r.i("updated_at")),
    })
}

/// Staff view: + account, character guid and the diagnostics object.
fn staff_view(r: &sqlx::mysql::MySqlRow) -> Value {
    let mut v = view(r);
    v["account"] = json!(r.s("account_name"));
    v["accountId"] = json!(r.i("account_id"));
    v["characterGuid"] = json!(r.oi("character_guid"));
    v["diagnostics"] = r.os("diagnostics").and_then(|d| serde_json::from_str::<Value>(&d).ok()).unwrap_or(Value::Null);
    v
}

/// GET /v1/bugs/mine → {reports: [report]} (newest first, at most 50)
pub async fn mine(State(st): State<AppState>, AnyAuth(s): AnyAuth) -> ApiResult<Response> {
    crate::routes::limit(&st, &format!("reads:{}", s.account_id), st.cfg.limits.reads_per_min, 60)?;
    let rows = sqlx::query(&st.db.sql(&format!("SELECT {COLS} FROM {{web}}.bug_report WHERE account_id = ? ORDER BY id DESC LIMIT ?")))
        .bind(s.account_id)
        .bind(MINE_MAX)
        .fetch_all(&st.db.pool)
        .await?;
    Ok(Json(json!({"reports": rows.iter().map(view).collect::<Vec<_>>()})).into_response())
}

/// gmlevel ≥ bugs.staff_min_gmlevel (at least 1) or an account named in bugs.staff_accounts.
pub struct BugStaff(pub Session);

impl FromRequestParts<AppState> for BugStaff {
    type Rejection = ApiError;
    async fn from_request_parts(parts: &mut Parts, st: &AppState) -> Result<Self, Self::Rejection> {
        let AnyAuth(s) = AnyAuth::from_request_parts(parts, st).await?;
        let named = st.cfg.bugs.staff_accounts.iter().any(|a| a.eq_ignore_ascii_case(&s.account));
        if !named && gm_level(st, s.account_id).await? < i64::from(st.cfg.bugs.staff_min_gmlevel.max(1)) {
            return Err(ApiError::forbidden("Staff only"));
        }
        crate::routes::limit(st, &format!("bugs-admin:{}", s.account_id), 120, 60)?;
        Ok(BugStaff(s))
    }
}

#[derive(Deserialize, Default)]
#[serde(default)]
pub struct AdminQuery {
    status: Option<String>,
    category: Option<String>,
    account: Option<String>,
    page: Option<u32>,
}

/// GET /v1/bugs/admin?status=&category=&account=&page= → {page, pageSize, total, reports: [staff report]}
pub async fn admin_list(State(st): State<AppState>, BugStaff(_s): BugStaff, Query(q): Query<AdminQuery>) -> ApiResult<Response> {
    let status = q.status.filter(|v| !v.is_empty());
    if status.as_deref().is_some_and(|v| !STATUSES.contains(&v)) {
        return Err(ApiError::invalid("status", "Unknown status"));
    }
    let category = q.category.filter(|v| !v.is_empty());
    if category.as_deref().is_some_and(|v| !CATEGORIES.contains(&v)) {
        return Err(ApiError::invalid("category", "Unknown category"));
    }
    let account = q.account.map(|a| bb_srp6::upper_only_latin(a.trim())).filter(|a| !a.is_empty());
    let page = i64::from(q.page.unwrap_or(1).clamp(1, 1000));
    let filter = "(? IS NULL OR status = ?) AND (? IS NULL OR category = ?) AND (? IS NULL OR account_name = ?)";
    let total = sqlx::query(&st.db.sql(&format!("SELECT COUNT(*) AS n FROM {{web}}.bug_report WHERE {filter}")))
        .bind(&status)
        .bind(&status)
        .bind(&category)
        .bind(&category)
        .bind(&account)
        .bind(&account)
        .fetch_one(&st.db.pool)
        .await?
        .i("n");
    let rows = sqlx::query(
        &st.db
            .sql(&format!("SELECT {COLS} FROM {{web}}.bug_report WHERE {filter} ORDER BY id DESC LIMIT ? OFFSET ?")),
    )
    .bind(&status)
    .bind(&status)
    .bind(&category)
    .bind(&category)
    .bind(&account)
    .bind(&account)
    .bind(ADMIN_PAGE)
    .bind((page - 1) * ADMIN_PAGE)
    .fetch_all(&st.db.pool)
    .await?;
    Ok(Json(json!({
        "page": page,
        "pageSize": ADMIN_PAGE,
        "total": total,
        "reports": rows.iter().map(staff_view).collect::<Vec<_>>(),
    }))
    .into_response())
}

#[derive(Deserialize, Default)]
#[serde(default, rename_all = "camelCase")]
pub struct AdminPatch {
    status: Option<String>,
    staff_note: Option<String>,
}

/// PATCH /v1/bugs/admin/{id} {status?, staffNote?} → the staff report. An empty staffNote clears the note.
pub async fn admin_update(
    State(st): State<AppState>,
    ClientIp(ip): ClientIp,
    BugStaff(s): BugStaff,
    Path(id): Path<u64>,
    JsonBody(b): JsonBody<AdminPatch>,
) -> ApiResult<Response> {
    if b.status.as_deref().is_some_and(|v| !STATUSES.contains(&v)) {
        return Err(ApiError::invalid("status", format!("Use one of: {}", STATUSES.join(", "))));
    }
    let note = b.staff_note.as_deref().map(multi_line);
    if note.as_deref().is_some_and(|n| n.chars().count() > NOTE_MAX) {
        return Err(ApiError::invalid("staffNote", format!("At most {NOTE_MAX} characters.")));
    }
    if b.status.is_none() && note.is_none() {
        return Err(ApiError::bad_body("Nothing to change (status or staffNote)"));
    }
    let set_note = note.is_some();
    let note = note.filter(|n| !n.is_empty());
    let u = sqlx::query(
        &st.db
            .sql("UPDATE {web}.bug_report SET status = COALESCE(?, status), staff_note = IF(?, ?, staff_note), updated_at = ? WHERE id = ?"),
    )
    .bind(&b.status)
    .bind(set_note)
    .bind(&note)
    .bind(now())
    .bind(id)
    .execute(&st.db.pool)
    .await?;
    if u.rows_affected() == 0 {
        return Err(ApiError::not_found());
    }
    audit(
        &st,
        Some(s.account_id),
        "bug_report.admin",
        ip,
        Some(&format!("#{id} status={}", b.status.as_deref().unwrap_or("-"))),
    )
    .await;
    let r = sqlx::query(&st.db.sql(&format!("SELECT {COLS} FROM {{web}}.bug_report WHERE id = ?")))
        .bind(id)
        .fetch_one(&st.db.pool)
        .await?;
    Ok(Json(staff_view(&r)).into_response())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn body(v: Value) -> SubmitBody {
        serde_json::from_value(v).unwrap()
    }

    #[test]
    fn valid_report_is_normalised() {
        let c = check(&body(json!({
            "category": " Quest ",
            "title": "  The   Defias\tpillager  ",
            "body": "Line one\r\nLine two\u{0007}\n",
            "zone": "",
            "clientVersion": "0.4.5",
            "diagnostics": {"lines": ["os: Windows 11"]},
        })))
        .unwrap();
        assert_eq!(c.category, "quest");
        assert_eq!(c.title, "The Defias pillager");
        assert_eq!(c.body, "Line one\nLine two");
        assert_eq!(c.zone, None);
        assert_eq!(c.client_version.as_deref(), Some("0.4.5"));
        assert_eq!(c.diagnostics.as_deref(), Some(r#"{"lines":["os: Windows 11"]}"#));
    }

    #[test]
    fn every_field_is_checked() {
        let e = check(&body(json!({
            "category": "exploit",
            "title": "abc",
            "body": "short",
            "zone": "z".repeat(65),
            "launcherVersion": "1".repeat(33),
            "diagnostics": "a string",
        })))
        .unwrap_err();
        let f: Vec<&str> = e.iter().map(|e| e.field).collect();
        assert_eq!(f, ["category", "title", "body", "zone", "launcherVersion", "diagnostics"]);
    }

    #[test]
    fn limits_are_code_points_and_bytes() {
        let ok = json!({"category": "other", "title": "é".repeat(TITLE_MAX), "body": "ü".repeat(BODY_MAX)});
        assert!(check(&body(ok)).is_ok(), "120 / 8000 code points pass even when multi-byte");
        let long = json!({"category": "other", "title": "x".repeat(TITLE_MAX + 1), "body": "y".repeat(BODY_MAX + 1)});
        assert_eq!(check(&body(long)).unwrap_err().len(), 2);
        let big = json!({"category": "npc", "title": "Too big", "body": "diagnostics too large", "diagnostics": {"x": "d".repeat(DIAG_MAX_BYTES)}});
        assert_eq!(check(&body(big)).unwrap_err()[0].field, "diagnostics");
        // the largest valid request fits the route's body limit
        let max = json!({"category": "other", "title": "€".repeat(TITLE_MAX), "body": "€".repeat(BODY_MAX),
            "diagnostics": {"x": "d".repeat(DIAG_MAX_BYTES - 10)}, "zone": "z".repeat(ZONE_MAX)});
        assert!(serde_json::to_vec(&max).unwrap().len() < BODY_LIMIT_BYTES);
    }

    #[test]
    fn categories_and_statuses_match_the_contract() {
        assert_eq!(CATEGORIES, ["gameplay", "quest", "item", "npc", "launcher", "website", "other"]);
        assert_eq!(STATUSES, ["open", "confirmed", "fixed", "wontfix"]);
    }
}
