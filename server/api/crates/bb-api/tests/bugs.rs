//! Bug reports (POST /v1/bugs, GET /v1/bugs/mine, staff /v1/bugs/admin*) against `bb_api_test`. Skipped (SKIP line)
//! without BB_API_TEST_DB_PASS; run through `server/scripts/85-api.sh test`.

mod common;

use axum::http::{Method, StatusCode};
use common::{setup, setup_with, PW, T};
use serde_json::{json, Value};

async fn token(t: &T, account: &str) -> String {
    let l = t.launcher_login(account, PW, "pc").await;
    assert_eq!(l.status, StatusCode::OK, "{:?}", l.body);
    l.body["session"]["token"].as_str().unwrap().to_string()
}

fn report(extra: Value) -> Value {
    let mut b = json!({"category": "quest", "title": "Quest giver does not offer the quest", "body": "Talked to him twice, no quest mark."});
    for (k, v) in extra.as_object().unwrap() {
        b[k] = v.clone();
    }
    b
}

#[tokio::test]
async fn submit_list_and_staff_status_flow() {
    let Some(t) = setup().await else { return };
    // no session → 401
    assert_eq!(t.post("/v1/bugs", report(json!({}))).await.status, StatusCode::UNAUTHORIZED);
    assert_eq!(t.get("/v1/bugs/mine").await.status, StatusCode::UNAUTHORIZED);
    let tok = token(&t, "BBPLAYER").await;

    // validation: every bad field is reported
    let r = t
        .bearer(Method::POST, "/v1/bugs", &tok, Some(json!({"category": "exploit", "title": "x", "body": ""})))
        .await;
    assert_eq!(r.status, StatusCode::BAD_REQUEST);
    assert_eq!(r.body["error"]["fields"].as_array().unwrap().len(), 3, "{:?}", r.body);
    // another account's character is refused
    let r = t.bearer(Method::POST, "/v1/bugs", &tok, Some(report(json!({"characterGuid": 201})))).await;
    assert_eq!((r.status, r.body["error"]["field"].as_str()), (StatusCode::BAD_REQUEST, Some("characterGuid")));

    // success with an own character and a diagnostics summary
    let r = t
        .bearer(
            Method::POST,
            "/v1/bugs",
            &tok,
            Some(report(
                json!({"characterGuid": 102, "clientVersion": "0.4.5", "launcherVersion": "0.5.8", "diagnostics": {"lines": ["os: Windows 11"]}}),
            )),
        )
        .await;
    assert_eq!(r.status, StatusCode::CREATED, "{:?}", r.body);
    assert_eq!(r.body["status"], "open");
    let id = r.body["id"].as_i64().unwrap();

    let m = t.bearer(Method::GET, "/v1/bugs/mine", &tok, None).await;
    assert_eq!(m.status, StatusCode::OK);
    let mine = m.body["reports"].as_array().unwrap();
    assert_eq!(mine.len(), 1);
    assert_eq!(mine[0]["id"].as_i64(), Some(id));
    assert_eq!(mine[0]["character"].as_str(), Some("Elyndra"));
    assert_eq!(mine[0]["source"], "launcher");
    assert_eq!(mine[0]["diagnosticsAttached"], true);
    assert!(mine[0].get("diagnostics").is_none(), "the reporter's list does not echo diagnostics");

    // staff only
    assert_eq!(t.bearer(Method::GET, "/v1/bugs/admin", &tok, None).await.status, StatusCode::FORBIDDEN);
    let admin = token(&t, "BBADMIN").await;
    let a = t.bearer(Method::GET, "/v1/bugs/admin?status=open", &admin, None).await;
    assert_eq!(a.status, StatusCode::OK, "{:?}", a.body);
    assert_eq!(a.body["total"].as_i64(), Some(1));
    assert_eq!(a.body["reports"][0]["account"], "BBPLAYER");
    assert_eq!(a.body["reports"][0]["diagnostics"]["lines"][0], "os: Windows 11");
    assert_eq!(t.bearer(Method::GET, "/v1/bugs/admin?status=nope", &admin, None).await.status, StatusCode::BAD_REQUEST);
    let p = t
        .bearer(
            Method::PATCH,
            &format!("/v1/bugs/admin/{id}"),
            &admin,
            Some(json!({"status": "confirmed", "staffNote": "Reproduced, fix in the next patch."})),
        )
        .await;
    assert_eq!(p.status, StatusCode::OK, "{:?}", p.body);
    assert_eq!(p.body["status"], "confirmed");
    assert_eq!(
        t.bearer(Method::PATCH, "/v1/bugs/admin/999999", &admin, Some(json!({"status": "fixed"}))).await.status,
        StatusCode::NOT_FOUND
    );
    let m = t.bearer(Method::GET, "/v1/bugs/mine", &tok, None).await;
    assert_eq!(m.body["reports"][0]["status"], "confirmed");
    assert_eq!(m.body["reports"][0]["staffNote"], "Reproduced, fix in the next patch.");

    // website cookie session (Origin + CSRF) uses the same route
    t.reset_limits();
    let (pc, px) = t.web_login("bbplayer", PW).await;
    let w = t.web(Method::POST, "/v1/bugs", &pc, &px, Some(report(json!({"category": "website"})))).await;
    assert_eq!(w.status, StatusCode::CREATED, "{:?}", w.body);
    let w = t.web(Method::GET, "/v1/bugs/mine", &pc, &px, None).await;
    assert_eq!(w.body["reports"][0]["source"], "web");
}

#[tokio::test]
async fn rate_limit_large_body_and_disabled() {
    let Some(t) = setup_with(|c| c.bugs.per_account_per_hour = 2).await else { return };
    let tok = token(&t, "BBPLAYER").await;
    // a full-size report (8000 code points + ~30 KiB diagnostics) passes the route's body limit
    let big = report(json!({"body": "é".repeat(8000), "diagnostics": {"x": "d".repeat(30_000)}}));
    assert_eq!(t.bearer(Method::POST, "/v1/bugs", &tok, Some(big)).await.status, StatusCode::CREATED);
    assert_eq!(t.bearer(Method::POST, "/v1/bugs", &tok, Some(report(json!({})))).await.status, StatusCode::CREATED);
    let r = t.bearer(Method::POST, "/v1/bugs", &tok, Some(report(json!({})))).await;
    assert_eq!((r.status, r.code()), (StatusCode::TOO_MANY_REQUESTS, "rate_limited"));

    let Some(t) = setup_with(|c| c.bugs.enabled = false).await else { return };
    let tok = token(&t, "BBPLAYER").await;
    let r = t.bearer(Method::POST, "/v1/bugs", &tok, Some(report(json!({})))).await;
    assert_eq!(r.status, StatusCode::SERVICE_UNAVAILABLE);
    assert_eq!(t.bearer(Method::GET, "/v1/bugs/mine", &tok, None).await.status, StatusCode::OK);
}
