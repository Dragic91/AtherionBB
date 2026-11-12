//! Live proof against the running realm (BB_API_LIVE=1, set by `85-api.sh test --live`):
//!  1. an account registered + verified through bb-api (real bb_auth, least-privilege user bb_api) logs in to the
//!     real authserver (127.0.0.1:3724) with a minimal SRP6 logon client and sees the Bronzebeard realm;
//!  2. a password changed through bb-api works at the authserver, the old one no longer does;
//!  3. an account created by the core itself (65-account.sh → worldserver console → AccountMgr::CreateAccount) logs
//!     in through bb-api's web and launcher logins.
//!
//! Only disposable BBTEST* accounts are created; they and their bb_web rows are deleted at the end (admin user
//! `bb` for bb_auth, since bb_api has no DELETE there).

mod common;

use axum::http::{Method, StatusCode};
use bb_api::config::{Config, Secrets};
use bb_api::db::Db;
use bb_srp6::client::{logon, LogonOutcome};
use common::{ORIGIN, T};
use serde_json::json;
use sqlx::mysql::MySqlConnectOptions;
use sqlx::{MySqlPool, Row};
use std::time::Duration;
use zeroize::Zeroizing;

fn env(k: &str) -> String {
    std::env::var(k).unwrap_or_default()
}

async fn admin_pool() -> MySqlPool {
    let o = MySqlConnectOptions::new()
        .host("127.0.0.1")
        .port(3306)
        .username(&env("BB_API_LIVE_ADMIN_USER"))
        .password(&env("BB_API_LIVE_ADMIN_PASS"));
    MySqlPool::connect_with(o).await.expect("admin connect")
}

async fn cleanup(t: &T, admin: &MySqlPool, name: &str) {
    tokio::time::sleep(Duration::from_millis(500)).await; // let background audit writes land first
    let auth = env("BB_API_LIVE_DB_AUTH");
    let id: Option<u32> = sqlx::query(&format!("SELECT id FROM `{auth}`.account WHERE username = ?"))
        .bind(name)
        .fetch_optional(admin)
        .await
        .unwrap()
        .map(|r| r.get("id"));
    assert!(name.starts_with("BBTEST"), "only disposable accounts are ever deleted");
    if let Some(id) = id {
        for tbl in ["session", "feed_token", "account_profile", "audit_log", "email_token", "hidden_character"] {
            sqlx::query(&t.st.db.sql(&format!("DELETE FROM {{web}}.{tbl} WHERE account_id = ?")))
                .bind(id)
                .execute(&t.st.db.pool)
                .await
                .unwrap();
        }
        sqlx::query(&format!("DELETE FROM `{auth}`.realmcharacters WHERE acctid = ?"))
            .bind(id)
            .execute(admin)
            .await
            .unwrap();
        sqlx::query(&format!("DELETE FROM `{auth}`.account_access WHERE id = ?"))
            .bind(id)
            .execute(admin)
            .await
            .unwrap();
        sqlx::query(&format!("DELETE FROM `{auth}`.account WHERE id = ? AND username LIKE 'BBTEST%'"))
            .bind(id)
            .execute(admin)
            .await
            .unwrap();
    }
    sqlx::query(&t.st.db.sql("DELETE FROM {web}.registration WHERE username = ?"))
        .bind(name)
        .execute(&t.st.db.pool)
        .await
        .unwrap();
    sqlx::query(&t.st.db.sql("DELETE FROM {web}.audit_log WHERE account_id IS NULL AND detail = ?"))
        .bind(name)
        .execute(&t.st.db.pool)
        .await
        .unwrap();
    eprintln!("cleanup: {name} removed (id {id:?})");
}

async fn live_state() -> Option<T> {
    if env("BB_API_LIVE") != "1" {
        eprintln!("SKIP live authserver proof (BB_API_LIVE != 1)");
        return None;
    }
    common::logs();
    let mut cfg = Config::default();
    cfg.db.auth = env("BB_API_LIVE_DB_AUTH");
    cfg.db.characters = env("BB_API_LIVE_DB_CHARS");
    cfg.db.world = env("BB_API_LIVE_DB_WORLD");
    cfg.web.origins = vec![ORIGIN.into()];
    cfg.captcha.maxnumber = 1000;
    cfg.worlddb.load_spells = false;
    cfg.validate().unwrap();
    let secrets = Secrets {
        db_password: Zeroizing::new(env("BB_API_LIVE_DB_PASS")),
        master_key: Zeroizing::new([5u8; 32]),
        master_key_ephemeral: false,
        smtp_password: None,
        shop_mock_secret: None,
    };
    let db = Db::connect(&cfg, &secrets).await.expect("connect as bb_api");
    db.migrate().await.expect("migrate bb_web");
    let st = bb_api::build_state(cfg, &secrets, db).unwrap();
    Some(T {
        app: bb_api::router(st.clone()),
        st,
    })
}

fn suffix() -> String {
    format!("{:06}", (bb_api::security::now() as u64 * 7919 + std::process::id() as u64) % 1_000_000)
}

#[tokio::test]
async fn api_account_logs_in_to_the_real_authserver_and_core_account_logs_in_to_the_api() {
    let Some(t) = live_state().await else { return };
    let admin = admin_pool().await;
    let auth_addr = env("BB_API_LIVE_AUTH");
    let name = format!("BBTEST{}", suffix());
    let email = format!("{}@example.test", name.to_lowercase());
    let pw = "Live-Proof-42";

    // register + verify through the API (as bb_api, column-level grants)
    let captcha = t.captcha().await;
    let r = t
        .req(
            Method::POST,
            "/v1/account/register",
            &[("origin", ORIGIN)],
            Some(json!({"account": name, "email": email, "password": pw, "rulesVersion": "1", "captcha": captcha})),
        )
        .await;
    assert_eq!(r.status, StatusCode::ACCEPTED, "{:?}", r.body);
    let link = t.outbox(&email)[0].link.clone().unwrap();
    let v = t.post("/v1/account/verify-email", json!({"token": T::token_from_link(&link)})).await;
    assert_eq!(v.status, StatusCode::CREATED, "{:?}", v.body);
    eprintln!("created {name} through bb-api (id {})", v.body["account"]["id"]);

    let result = std::panic::AssertUnwindSafe(async {
        // 1. real authserver logon
        let a = logon(&auth_addr, &name, pw, Duration::from_secs(5)).expect("authserver reachable");
        match &a {
            LogonOutcome::Success { realms, .. } => {
                eprintln!("PROOF authserver {auth_addr}: {name} logged in (server M2 verified); realms: {realms:?}");
                assert!(realms.iter().any(|r| r.starts_with("Bronzebeard - Warcraft Reborn")), "realm list");
            }
            other => panic!("authserver refused the API-made account: {other:?}"),
        }
        let w = logon(&auth_addr, &name, "Wrong-Pass-42", Duration::from_secs(5)).unwrap();
        assert_eq!(w, LogonOutcome::ProofRefused(0x04), "wrong password refused by the authserver");
        eprintln!("PROOF authserver refuses a wrong password: {w:?}");

        // API logins + live realm status with the least-privilege user
        let l = t.launcher_login(&name, pw, "live-pc").await;
        assert_eq!(l.status, StatusCode::OK, "{:?}", l.body);
        let tok = l.body["session"]["token"].as_str().unwrap().to_string();
        assert_eq!(t.bearer(Method::GET, "/v1/account/characters", &tok, None).await.body, json!([]));
        let rs = bb_api::routes::realm::compute(&t.st).await.unwrap();
        eprintln!(
            "live realm status: online={} authOnline={} players={} uptimeSec={} build={} name={:?}",
            rs.online, rs.auth_online, rs.players_online, rs.uptime_sec, rs.build, rs.name
        );
        assert!(rs.auth_online);

        // 2. password change through the API → authserver accepts the new one only
        let (cookie, csrf) = t.web_login(&name, pw).await;
        let ch = t
            .web(
                Method::POST,
                "/v1/account/password/change",
                &cookie,
                &csrf,
                Some(json!({"currentPassword": pw, "newPassword": "Live-Proof-43"})),
            )
            .await;
        assert_eq!(ch.status, StatusCode::NO_CONTENT, "{:?}", ch.body);
        assert!(matches!(
            logon(&auth_addr, &name, "Live-Proof-43", Duration::from_secs(5)).unwrap(),
            LogonOutcome::Success { .. }
        ));
        assert_eq!(logon(&auth_addr, &name, pw, Duration::from_secs(5)).unwrap(), LogonOutcome::ProofRefused(0x04));
        eprintln!("PROOF password changed through bb-api: authserver accepts the new password, refuses the old one");
    });
    let ok = futures_catch(result).await;
    cleanup(&t, &admin, &name).await;
    if let Err(e) = ok {
        std::panic::resume_unwind(e);
    }

    // 3. the core creates an account (65-account.sh → worldserver console); bb-api must accept its verifier
    if env("BB_API_LIVE_CORE_ACCOUNT") == "1" {
        let core_name = format!("BBTESTC{}", suffix());
        let core_pw = "CoreMade-77";
        let script = concat!(env!("CARGO_MANIFEST_DIR"), "/../../../scripts/65-account.sh");
        let out = std::process::Command::new("bash").args([script, &core_name, core_pw]).output().expect("65-account.sh");
        assert!(out.status.success(), "65-account.sh failed: {}", String::from_utf8_lossy(&out.stderr));
        let up = core_name.to_uppercase();
        let res = std::panic::AssertUnwindSafe(async {
            t.reset_limits();
            let (_c, _x) = t.web_login(&up, core_pw).await;
            let l = t.launcher_login(&core_name.to_lowercase(), core_pw, "core-pc").await;
            assert_eq!(l.status, StatusCode::OK, "{:?}", l.body);
            assert_eq!(t.launcher_login(&up, "CoreMade-78", "core-pc").await.status, StatusCode::UNAUTHORIZED);
            eprintln!("PROOF {up} created by the core (AccountMgr::CreateAccount via 65-account.sh) logs in through /v1/auth/web/login and /v1/auth/login");
        });
        let ok = futures_catch(res).await;
        cleanup(&t, &admin, &up).await;
        if let Err(e) = ok {
            std::panic::resume_unwind(e);
        }
    } else {
        eprintln!("SKIP core-made account check (BB_API_LIVE_CORE_ACCOUNT != 1)");
    }
    let logs = common::log_text();
    assert!(!logs.contains(pw) && !logs.contains("Live-Proof-43") && !logs.contains("CoreMade-77"), "password in logs");
}

/// Run a future, catching a panic so cleanup always happens.
async fn futures_catch<F: std::future::Future<Output = ()>>(f: std::panic::AssertUnwindSafe<F>) -> Result<(), Box<dyn std::any::Any + Send>> {
    use std::pin::Pin;
    use std::task::{Context, Poll};
    struct CatchUnwind<F>(Pin<Box<F>>);
    impl<F: std::future::Future<Output = ()>> std::future::Future for CatchUnwind<F> {
        type Output = Result<(), Box<dyn std::any::Any + Send>>;
        fn poll(mut self: Pin<&mut Self>, cx: &mut Context<'_>) -> Poll<Self::Output> {
            let fut = self.0.as_mut();
            match std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| fut.poll(cx))) {
                Ok(Poll::Pending) => Poll::Pending,
                Ok(Poll::Ready(())) => Poll::Ready(Ok(())),
                Err(e) => Poll::Ready(Err(e)),
            }
        }
    }
    CatchUnwind(Box::pin(f.0)).await
}
