//! The MOCK provider's checkout page (spec §9.3): served by bb-api itself, red "TEST PAYMENT — no real money is
//! charged" banner, and buttons Pay (success) / Fail / Cancel / Leave pending; on the receipt (dev or
//! `shop.payments.mock_receipt_actions`) also Refund / Chargeback. Each button makes bb-api send itself a signed
//! webhook through the normal verify path (payments::mock_emit). The URL token is the single-use capability.

use super::payments::mock_emit;
use super::provider::mock_session;
use crate::auth::origin_allowed_or_absent;
use crate::db::RowExt;
use crate::error::{ApiError, ApiResult};
use crate::security::now;
use crate::AppState;
use axum::extract::{Path, State};
use axum::http::{header, HeaderMap, HeaderValue, StatusCode};
use axum::response::{IntoResponse, Response};

fn esc(s: &str) -> String {
    s.replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
        .replace('"', "&quot;")
        .replace('\'', "&#39;")
}

fn money(minor: i64, cur: &str) -> String {
    let sym = match cur {
        "USD" => "$",
        "EUR" => "€",
        "GBP" => "£",
        _ => "",
    };
    if sym.is_empty() {
        format!("{}.{:02} {cur}", minor / 100, minor % 100)
    } else {
        format!("{sym}{}.{:02}", minor / 100, minor % 100)
    }
}

fn receipt_actions(st: &AppState) -> bool {
    st.cfg.shop.payments.mock_receipt_actions || st.cfg.dev.endpoints
}

fn html(st: &AppState, status: StatusCode, title: &str, body: &str) -> Response {
    let origins: Vec<String> = st.cfg.web.origins.iter().map(|o| o.trim_end_matches('/').to_string()).collect();
    let web = st.cfg.shop_web_url();
    let page = format!(
        r#"<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex, nofollow"><title>{t} · Bronzebeard TEST checkout</title><style>
:root{{color-scheme:dark}}*{{box-sizing:border-box}}body{{margin:0;background:#0c0c0f;color:#d2d2d8;font:16px/1.55 "Open Sans","Segoe UI",Arial,sans-serif}}
.test{{background:#b3261e;color:#fff;text-align:center;font-weight:700;letter-spacing:.06em;padding:12px 16px;text-transform:uppercase;font-size:15px}}
main{{max-width:560px;margin:40px auto;padding:0 16px}}h1{{font:600 26px/1.2 Montserrat,"Segoe UI",Arial,sans-serif;color:#fff;margin:0 0 6px}}
.card{{background:#18181e;border:1px solid #2b2b33;border-radius:8px;padding:24px;margin-top:20px}}dl{{display:grid;grid-template-columns:max-content 1fr;gap:6px 20px;margin:0}}dt{{color:#9e9ea8}}dd{{margin:0;color:#fff}}
.row{{display:flex;flex-wrap:wrap;gap:10px;margin-top:22px}}button{{font:600 15px "Open Sans","Segoe UI",Arial,sans-serif;min-height:46px;padding:0 20px;border-radius:4px;border:1px solid #5a5a66;background:#121216;color:#fff;cursor:pointer}}
button:focus-visible{{outline:3px solid #ffd043;outline-offset:2px}}.pay{{background:linear-gradient(180deg,#ffcc1a,#f2a900);color:#1a1204;border-color:#ffd84d}}.bad{{color:#ff8a80;border-color:#ef6b60}}
p.note{{color:#9e9ea8;font-size:14px}}.state{{display:inline-block;font-weight:700;color:#ffd043}}a{{color:#f8c23a}}
</style></head><body><div class="test" role="note">Test payment — no real money is charged</div><main><h1>{t}</h1>{b}<p class="note">Mock payment provider (Bronzebeard P20). Real payment providers are not connected; nothing you do here moves money. <a href="{web}/shop/points/">Back to the shop</a></p></main></body></html>"#,
        t = esc(title),
        b = body,
        web = esc(&web)
    );
    let mut r = (status, page).into_response();
    let h = r.headers_mut();
    h.insert(header::CONTENT_TYPE, HeaderValue::from_static("text/html; charset=utf-8"));
    let csp = format!(
        "default-src 'none'; style-src 'unsafe-inline'; form-action 'self' {}; frame-ancestors 'none'; base-uri 'none'",
        origins.join(" ")
    );
    if let Ok(v) = HeaderValue::from_str(&csp) {
        h.insert(header::CONTENT_SECURITY_POLICY, v);
    }
    // the API default "no-referrer" makes browsers send `Origin: null` on the page's form POSTs, which the action's
    // origin check refuses; same-origin keeps the real Origin (and still sends no referrer to other sites)
    h.insert(header::REFERRER_POLICY, HeaderValue::from_static("same-origin"));
    r
}

/// GET /v1/shop/mock/checkout/{session}
pub async fn page(State(st): State<AppState>, Path(token): Path<String>) -> ApiResult<Response> {
    if st.shop.mock_key.is_none() {
        return Err(ApiError::not_found());
    }
    let Some(s) = mock_session(&st.db, &token).await? else {
        return Ok(html(
            &st,
            StatusCode::NOT_FOUND,
            "Checkout link not valid",
            "<div class=\"card\"><p>This test checkout link is invalid or was replaced by a newer one. Start again from the Points page.</p></div>",
        ));
    };
    let state = s.s("state");
    let expired = s.i("expires_at") < now() && matches!(state.as_str(), "open" | "pending");
    let total = s.i("dp") + s.i("bonus_dp");
    let details = format!(
        "<dl><dt>Pack</dt><dd>{}</dd><dt>Donation Points</dt><dd>{} DP{}</dd><dt>Price</dt><dd>{} (test)</dd><dt>Status</dt><dd><span class=\"state\" data-state=\"{}\">{}</span></dd></dl>",
        esc(&s.s("label")),
        s.i("dp"),
        if s.i("bonus_dp") > 0 { format!(" + {} bonus = {total} DP", s.i("bonus_dp")) } else { String::new() },
        money(s.i("amount_minor"), &s.s("currency")),
        esc(&state),
        esc(&state.replace('_', " "))
    );
    let form = |action: &str, label: &str, class: &str| {
        format!(
            r#"<form method="post" action="{}/{action}"><button type="submit" class="{class}" data-action="{action}">{label}</button></form>"#,
            esc(&token)
        )
    };
    let body = if expired {
        format!("<div class=\"card\">{details}<p>This test checkout expired. Start again from the Points page.</p></div>")
    } else if matches!(state.as_str(), "open" | "pending") {
        format!(
            "<p>Choose what the mock provider should report. The shop credits DP only when the signed webhook says <em>succeeded</em>.</p><div class=\"card\">{details}<div class=\"row\">{}{}{}{}</div></div>",
            form("pay", "Pay (success)", "pay"),
            form("fail", "Fail", "bad"),
            form("cancel", "Cancel", ""),
            if state == "open" { form("pending", "Leave pending", "") } else { String::new() }
        )
    } else {
        let extra = if receipt_actions(&st) && matches!(state.as_str(), "succeeded" | "refunded") {
            format!(
                "<p class=\"note\">Admin/dev only: simulate what a provider can do after the payment.</p><div class=\"row\">{}{}</div>",
                if s.i("refunded_minor") < s.i("amount_minor") {
                    form("refund", "Refund", "")
                } else {
                    String::new()
                },
                form("chargeback", "Chargeback", "bad")
            )
        } else {
            String::new()
        };
        format!(
            "<div class=\"card\">{details}{extra}</div><p><a href=\"{}/shop/checkout/return/?payment={}\">Show the receipt in the shop</a></p>",
            esc(&st.cfg.shop_web_url()),
            esc(&s.s("payment_id"))
        )
    };
    Ok(html(&st, StatusCode::OK, "Bronzebeard Shop · test checkout", &body))
}

/// POST /v1/shop/mock/checkout/{session}/{action} — pay | fail | cancel | pending | refund | chargeback
pub async fn action(State(st): State<AppState>, headers: HeaderMap, Path((token, act)): Path<(String, String)>) -> ApiResult<Response> {
    if st.shop.mock_key.is_none() {
        return Err(ApiError::not_found());
    }
    origin_allowed_or_absent(&st, &headers)?;
    let s = mock_session(&st.db, &token).await?.ok_or_else(ApiError::not_found)?;
    let state = s.s("state");
    let ppid = s.s("provider_payment_id");
    let open = matches!(state.as_str(), "open" | "pending") && s.i("expires_at") >= now();
    let gone = || super::err("not_eligible", "This test checkout is already finished or expired");
    let to_page = |st: &AppState| format!("{}/api/v1/shop/mock/checkout/{token}", st.cfg.shop_web_url());
    let (kind, amount, back_to_page) = match act.as_str() {
        "pay" if open => ("succeeded", s.i("amount_minor"), false),
        "fail" if open => ("failed", 0, false),
        "cancel" if open => ("cancelled", 0, false),
        "pending" if state == "open" && open => ("pending", 0, true),
        "refund" | "chargeback" if receipt_actions(&st) && matches!(state.as_str(), "succeeded" | "refunded") => {
            if act == "refund" {
                let remaining = s.i("amount_minor") - s.i("refunded_minor");
                let p = st.shop.provider.clone().ok_or_else(ApiError::not_found)?;
                p.refund(&ppid, remaining, "mock receipt").await.map_err(|e| super::err("not_eligible", e))?;
                ("refunded", remaining, true)
            } else {
                ("charged_back", 0, true)
            }
        }
        "pay" | "fail" | "cancel" | "pending" | "refund" | "chargeback" => return Err(gone()),
        _ => return Err(ApiError::not_found()),
    };
    if matches!(kind, "succeeded" | "failed" | "cancelled") {
        // single use: the first terminal click wins
        let u = sqlx::query(
            &st.db
                .sql("UPDATE {web}.shop_mock_session SET used_at = ? WHERE token_hash = ? AND used_at IS NULL AND state IN ('open', 'pending')"),
        )
        .bind(now())
        .bind(&s.bytes("token_hash").unwrap_or_default()[..])
        .execute(&st.db.pool)
        .await?;
        if u.rows_affected() != 1 {
            return Err(gone());
        }
    }
    mock_emit(&st, kind, &ppid, amount).await?;
    let loc = if back_to_page {
        to_page(&st)
    } else {
        format!("{}/shop/checkout/return/?payment={}", st.cfg.shop_web_url(), s.s("payment_id"))
    };
    let mut r = StatusCode::SEE_OTHER.into_response();
    r.headers_mut()
        .insert(header::LOCATION, HeaderValue::from_str(&loc).map_err(|e| ApiError::internal("redirect", e))?);
    Ok(r)
}
