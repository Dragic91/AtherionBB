//! Test harness: an in-process bb-api against the disposable schema `bb_api_test` (85-api.sh test-db), with the
//! website fixtures seeded. Tests are skipped (with a SKIP line) when BB_API_TEST_DB_PASS is not set.
#![allow(dead_code)]

use axum::body::Body;
use axum::http::{HeaderMap, Method, Request, StatusCode};
use axum::Router;
use base64::Engine;
use bb_api::config::{Config, Secrets};
use bb_api::db::Db;
use bb_api::AppState;
use http_body_util::BodyExt;
use serde_json::Value;
use sha2::{Digest, Sha256};
use std::io::Write;
use std::sync::{Arc, Mutex, OnceLock};
use tower::ServiceExt;
use zeroize::Zeroizing;

pub const ORIGIN: &str = "https://site.test";
pub const PW: &str = bb_api::routes::dev::FIXTURE_PASSWORD;

/// Captured log output of this test binary (for the "password never logged" checks).
#[derive(Clone, Default)]
pub struct LogBuf(pub Arc<Mutex<Vec<u8>>>);
impl Write for LogBuf {
    fn write(&mut self, b: &[u8]) -> std::io::Result<usize> {
        self.0.lock().unwrap().extend_from_slice(b);
        Ok(b.len())
    }
    fn flush(&mut self) -> std::io::Result<()> {
        Ok(())
    }
}
impl<'a> tracing_subscriber::fmt::MakeWriter<'a> for LogBuf {
    type Writer = LogBuf;
    fn make_writer(&'a self) -> LogBuf {
        self.clone()
    }
}

pub fn logs() -> &'static LogBuf {
    static L: OnceLock<LogBuf> = OnceLock::new();
    L.get_or_init(|| {
        let buf = LogBuf::default();
        let _ = tracing_subscriber::fmt()
            .with_writer(buf.clone())
            .with_env_filter("debug,sqlx=info,hyper=info")
            .with_ansi(false)
            .try_init();
        buf
    })
}

pub fn log_text() -> String {
    String::from_utf8_lossy(&logs().0.lock().unwrap()).into_owned()
}

pub struct T {
    pub app: Router,
    pub st: AppState,
}

pub fn test_config() -> Option<(Config, Zeroizing<String>)> {
    let pass = std::env::var("BB_API_TEST_DB_PASS").ok().filter(|p| !p.is_empty())?;
    let db = std::env::var("BB_API_TEST_DB").unwrap_or_else(|_| "bb_api_test".into());
    let mut cfg = Config::default();
    cfg.db.user = std::env::var("BB_API_TEST_USER").unwrap_or_else(|_| "bb_api_test".into());
    cfg.db.auth = db.clone();
    cfg.db.characters = db.clone();
    cfg.db.world = db.clone();
    cfg.db.web = db;
    cfg.web.origins = vec![ORIGIN.into()];
    cfg.captcha.maxnumber = 1000;
    cfg.dev.endpoints = true;
    cfg.dev.allow_fixture_reset = true;
    cfg.worlddb.dbc_dir = std::env::var("BB_API_TEST_DBC_DIR").unwrap_or_default();
    cfg.worlddb.load_spells = false;
    cfg.content.dir = concat!(env!("CARGO_MANIFEST_DIR"), "/../../../../website/dist-feed").into();
    cfg.validate().expect("test config valid");
    Some((cfg, Zeroizing::new(pass)))
}

pub async fn setup_with(f: impl FnOnce(&mut Config)) -> Option<T> {
    logs();
    let Some((mut cfg, pass)) = test_config() else {
        eprintln!("SKIP: BB_API_TEST_DB_PASS not set (run server/scripts/85-api.sh test)");
        return None;
    };
    f(&mut cfg);
    let secrets = Secrets {
        db_password: pass,
        master_key: Zeroizing::new([9u8; 32]),
        master_key_ephemeral: false,
        smtp_password: None,
        shop_mock_secret: None,
    };
    let db = Db::connect(&cfg, &secrets).await.expect("connect to bb_api_test");
    db.migrate().await.expect("migrate bb_api_test");
    let st = bb_api::build_state(cfg, &secrets, db).expect("state");
    bb_api::load_dbc_now(&st);
    bb_api::routes::dev::seed_fixtures(&st).await.expect("seed fixtures");
    Some(T {
        app: bb_api::router(st.clone()),
        st,
    })
}

pub async fn setup() -> Option<T> {
    setup_with(|_| {}).await
}

pub struct Res {
    pub status: StatusCode,
    pub headers: HeaderMap,
    pub body: Value,
    pub raw: Vec<u8>,
}

impl Res {
    pub fn code(&self) -> &str {
        self.body["error"]["code"].as_str().unwrap_or("")
    }
    pub fn cookie(&self) -> Option<String> {
        self.headers.get_all("set-cookie").iter().filter_map(|v| v.to_str().ok()).next().map(String::from)
    }
}

impl T {
    pub async fn req(&self, method: Method, uri: &str, headers: &[(&str, &str)], body: Option<Value>) -> Res {
        self.req_raw(method, uri, headers, body.map(|b| (b.to_string().into_bytes(), "application/json"))).await
    }

    pub async fn req_raw(&self, method: Method, uri: &str, headers: &[(&str, &str)], body: Option<(Vec<u8>, &str)>) -> Res {
        let mut b = Request::builder().method(method).uri(uri);
        for (k, v) in headers {
            b = b.header(*k, *v);
        }
        let req = match body {
            Some((bytes, ct)) => {
                if !headers.iter().any(|(k, _)| k.eq_ignore_ascii_case("content-type")) {
                    b = b.header("content-type", ct);
                }
                b.body(Body::from(bytes)).unwrap()
            }
            None => b.body(Body::empty()).unwrap(),
        };
        let res = self.app.clone().oneshot(req).await.unwrap();
        let status = res.status();
        let headers = res.headers().clone();
        let raw = res.into_body().collect().await.unwrap().to_bytes().to_vec();
        let body = serde_json::from_slice(&raw).unwrap_or(Value::Null);
        Res { status, headers, body, raw }
    }

    pub async fn get(&self, uri: &str) -> Res {
        self.req(Method::GET, uri, &[], None).await
    }

    pub async fn post(&self, uri: &str, body: Value) -> Res {
        self.req(Method::POST, uri, &[], Some(body)).await
    }

    /// Solve an ALTCHA challenge like the website's captcha.ts.
    pub async fn captcha(&self) -> String {
        let c = self.get("/v1/captcha/challenge").await.body;
        let salt = c["salt"].as_str().unwrap();
        let target = c["challenge"].as_str().unwrap();
        let max = c["maxnumber"].as_u64().unwrap();
        let n = (0..=max)
            .find(|n| hex::encode(Sha256::digest(format!("{salt}{n}").as_bytes())) == target)
            .expect("solvable");
        let payload = serde_json::json!({"algorithm": "SHA-256", "challenge": target, "number": n, "salt": salt, "signature": c["signature"]});
        base64::engine::general_purpose::STANDARD.encode(payload.to_string())
    }

    /// Web login → (cookie header value "name=token", csrf token).
    pub async fn web_login(&self, account: &str, password: &str) -> (String, String) {
        let r = self
            .req(
                Method::POST,
                "/v1/auth/web/login",
                &[("origin", ORIGIN)],
                Some(serde_json::json!({"account": account, "password": password})),
            )
            .await;
        assert_eq!(r.status, StatusCode::OK, "web login {account}: {:?}", r.body);
        let set = r.cookie().expect("set-cookie");
        let pair = set.split(';').next().unwrap().to_string();
        (pair, r.body["csrfToken"].as_str().unwrap().to_string())
    }

    /// Cookie-authenticated call with Origin + CSRF header.
    pub async fn web(&self, method: Method, uri: &str, cookie: &str, csrf: &str, body: Option<Value>) -> Res {
        let body = if method == Method::GET {
            body
        } else {
            Some(body.unwrap_or_else(|| serde_json::json!({})))
        };
        self.req(method, uri, &[("cookie", cookie), ("origin", ORIGIN), ("x-csrf-token", csrf)], body).await
    }

    pub async fn launcher_login(&self, account: &str, password: &str, device: &str) -> Res {
        self.post(
            "/v1/auth/login",
            serde_json::json!({"account": account, "password": password, "deviceId": device, "deviceName": format!("PC {device}")}),
        )
        .await
    }

    pub async fn bearer(&self, method: Method, uri: &str, token: &str, body: Option<Value>) -> Res {
        let auth = format!("Bearer {token}");
        self.req(method, uri, &[("authorization", auth.as_str())], body).await
    }

    pub fn outbox(&self, to: &str) -> Vec<bb_api::mail::OutboxEntry> {
        self.st.mailer.outbox(Some(to))
    }

    pub fn token_from_link(link: &str) -> String {
        link.split_once("#t=").or_else(|| link.split_once("#e=")).map(|(_, t)| t.to_string()).expect("token link")
    }

    pub fn reset_limits(&self) {
        self.st.limiter.clear();
        self.st.acct_failures.clear();
        self.st.ip_failures.clear();
    }
}

/// Run the core's SRP6 harness (85-api.sh kat-build) if BB_SRP6_KAT points at it.
pub fn core_kat(args: &[&str]) -> Option<String> {
    let bin = std::env::var("BB_SRP6_KAT").ok().filter(|p| std::path::Path::new(p).exists())?;
    let out = std::process::Command::new(bin).args(args).output().expect("run srp6_kat");
    Some(String::from_utf8_lossy(&out.stdout).trim().to_string())
}
