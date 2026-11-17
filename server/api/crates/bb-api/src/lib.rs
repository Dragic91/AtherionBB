//! bb-api: the shared HTTP API of the Bronzebeard launcher (LAUNCHER §2.3.1 + addenda) and website (WEBSITE §5.3).
//! Runs on 127.0.0.1 behind Caddy (TLS, HSTS, outer rate limits); see server/api/README.md.

pub mod auth;
pub mod captcha;
pub mod config;
pub mod db;
pub mod dbc;
pub mod error;
pub mod extract;
pub mod mail;
pub mod ratelimit;
pub mod routes;
pub mod security;
pub mod shop;
pub mod totp;
pub mod validate;

use crate::config::{Config, Secrets};
use crate::db::Db;
use crate::dbc::Dbc;
use crate::error::ApiError;
use crate::mail::Mailer;
use crate::ratelimit::{Failures, Limiter};
use crate::security::Keys;
use axum::body::Body;
use axum::extract::Request;
use axum::http::{header, HeaderName, HeaderValue, Method, StatusCode};
use axum::middleware::{self, Next};
use axum::response::{IntoResponse, Response};
use axum::Router;
use std::net::IpAddr;
use std::ops::Deref;
use std::path::Path;
use std::sync::{Arc, RwLock};
use std::time::{Duration, Instant};
use tower_http::cors::{AllowOrigin, CorsLayer};
use tower_http::set_header::SetResponseHeaderLayer;
use tower_http::trace::TraceLayer;

pub const VERSION: &str = env!("CARGO_PKG_VERSION");
/// Largest payment webhook body (P20 spec §11).
pub const WEBHOOK_BODY_LIMIT: usize = 64 * 1024;

pub struct Inner {
    pub cfg: Config,
    pub keys: Keys,
    pub db: Db,
    pub limiter: Limiter,
    /// Consecutive login failures per account (with exponential lockout).
    pub acct_failures: Failures,
    /// Login failures per IP prefix (captcha trigger only, no lockout).
    pub ip_failures: Failures,
    pub mailer: Arc<Mailer>,
    pub dbc: RwLock<Arc<Dbc>>,
    pub status_cache: tokio::sync::Mutex<Option<(Instant, routes::realm::RealmStatus)>>,
    pub trusted: Vec<IpAddr>,
    pub started: Instant,
    /// P20 shop: catalog cache, payment provider, last integrity result.
    pub shop: shop::ShopState,
}

#[derive(Clone)]
pub struct AppState(pub Arc<Inner>);

impl Deref for AppState {
    type Target = Inner;
    fn deref(&self) -> &Inner {
        &self.0
    }
}

impl AppState {
    pub fn dbc(&self) -> Arc<Dbc> {
        self.dbc.read().unwrap_or_else(|e| e.into_inner()).clone()
    }
}

/// Build the shared state. The DBC names load in the background (Spell.dbc is ~200 MB on this realm).
pub fn build_state(cfg: Config, secrets: &Secrets, db: Db) -> Result<AppState, String> {
    let keys = Keys::derive(&secrets.master_key);
    let mailer = Mailer::new(&cfg.email, &cfg.server.public_base_url, secrets.smtp_password.as_ref())?;
    let trusted = cfg
        .server
        .trusted_proxies
        .iter()
        .map(|s| s.parse::<IpAddr>().map_err(|e| format!("server.trusted_proxies '{s}': {e}")))
        .collect::<Result<Vec<_>, _>>()?;
    let lockout = cfg.limits.lockout_after_failures.max(1);
    // mock webhook key: BB_SHOP_MOCK_SECRET if set, else derived from the master key (purpose-separated)
    let mock_key = match secrets.shop_mock_secret.as_ref() {
        Some(s) => security::hmac(b"bb-api/shop-mock/v1", s.as_bytes()),
        None => security::hmac(&secrets.master_key[..], b"bb-api/shop-mock/v1"),
    };
    let shop = shop::ShopState::new(&cfg, &db, mock_key);
    Ok(AppState(Arc::new(Inner {
        keys,
        db,
        limiter: Limiter::default(),
        acct_failures: Failures::new(Duration::from_secs(15 * 60), lockout),
        ip_failures: Failures::new(Duration::from_secs(15 * 60), u32::MAX),
        mailer,
        dbc: RwLock::new(Arc::new(Dbc::default())),
        status_cache: tokio::sync::Mutex::new(None),
        trusted,
        started: Instant::now(),
        shop,
        cfg,
    })))
}

/// Load the DBC names synchronously (tests) or from a background task (server).
pub fn load_dbc_now(st: &AppState) {
    let d = Dbc::load(Path::new(&st.cfg.worlddb.dbc_dir), st.cfg.worlddb.load_spells);
    *st.dbc.write().unwrap_or_else(|e| e.into_inner()) = Arc::new(d);
}

/// Security headers on every API response (WEBSITE §5.7: API responses add a `default-src 'none'` CSP).
fn security_headers<S: Clone + Send + Sync + 'static>(r: Router<S>) -> Router<S> {
    let set = |name: HeaderName, v: &'static str| SetResponseHeaderLayer::if_not_present(name, HeaderValue::from_static(v));
    r.layer(set(header::CACHE_CONTROL, "no-store"))
        .layer(set(header::CONTENT_SECURITY_POLICY, "default-src 'none'; frame-ancestors 'none'"))
        .layer(set(header::X_CONTENT_TYPE_OPTIONS, "nosniff"))
        .layer(set(header::X_FRAME_OPTIONS, "DENY"))
        .layer(set(header::REFERRER_POLICY, "no-referrer"))
        .layer(set(HeaderName::from_static("cross-origin-resource-policy"), "same-origin"))
        .layer(set(
            HeaderName::from_static("permissions-policy"),
            "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
        ))
}

/// Turn framework errors without a body (405, 408, 413, 415 …) into our JSON error format.
async fn json_errors(req: Request, next: Next) -> Response {
    let res = next.run(req).await;
    let st = res.status();
    let is_json = res
        .headers()
        .get(header::CONTENT_TYPE)
        .and_then(|v| v.to_str().ok())
        .is_some_and(|v| v.starts_with("application/json"));
    if (st.is_client_error() || st.is_server_error()) && !is_json {
        let (code, msg) = match st {
            StatusCode::METHOD_NOT_ALLOWED => ("invalid_input", "Method not allowed"),
            StatusCode::PAYLOAD_TOO_LARGE => ("invalid_input", "Body too large"),
            StatusCode::REQUEST_TIMEOUT => ("unavailable", "Request timed out"),
            StatusCode::UNSUPPORTED_MEDIA_TYPE => ("invalid_input", "Body must be JSON"),
            StatusCode::NOT_FOUND => ("not_found", "No such endpoint"),
            s if s.is_server_error() => ("unavailable", "Service temporarily unavailable"),
            _ => ("invalid_input", "Bad request"),
        };
        let mut out = ApiError::new(st, code, msg).into_response();
        if let Some(allow) = res.headers().get(header::ALLOW) {
            out.headers_mut().insert(header::ALLOW, allow.clone());
        }
        return out;
    }
    res
}

/// Access log span: method + path (never the query string — it can carry search text; tokens never travel in URLs).
fn make_span(req: &Request<Body>) -> tracing::Span {
    tracing::info_span!("req", method = %req.method(), path = %req.uri().path())
}

pub fn router(st: AppState) -> Router {
    let api = routes::v1(&st);
    let mut app = Router::new().merge(api.clone()).nest("/api", api);
    if st.cfg.dev.endpoints {
        app = app.merge(routes::dev::router());
    }
    let cors = CorsLayer::new()
        .allow_origin(AllowOrigin::list(st.cfg.cors.origins.iter().filter_map(|o| HeaderValue::from_str(o).ok())))
        .allow_methods([Method::GET, Method::POST, Method::PUT, Method::PATCH, Method::DELETE])
        .allow_headers([header::AUTHORIZATION, header::CONTENT_TYPE, HeaderName::from_static("x-csrf-token")])
        .allow_credentials(true)
        .max_age(Duration::from_secs(600));
    let body_limit = st.cfg.server.body_limit_bytes;
    let timeout = Duration::from_secs(st.cfg.server.request_timeout_secs);
    let app = app
        .layer(axum::extract::DefaultBodyLimit::max(body_limit))
        .layer(tower_http::limit::RequestBodyLimitLayer::new(body_limit));
    // payment webhooks: raw body up to 64 KiB (P20 spec §11), no session/CSRF
    let hook = shop::webhook_router();
    let hook = Router::new()
        .merge(hook.clone())
        .nest("/api", hook)
        .layer(axum::extract::DefaultBodyLimit::max(WEBHOOK_BODY_LIMIT))
        .layer(tower_http::limit::RequestBodyLimitLayer::new(WEBHOOK_BODY_LIMIT));
    // bug reports: description (≤ 8000 code points) + diagnostics summary (≤ 32 KiB) need more than the default limit
    let bugs = routes::bugs::router();
    let bugs = Router::new()
        .merge(bugs.clone())
        .nest("/api", bugs)
        .layer(axum::extract::DefaultBodyLimit::max(routes::bugs::BODY_LIMIT_BYTES))
        .layer(tower_http::limit::RequestBodyLimitLayer::new(routes::bugs::BODY_LIMIT_BYTES));
    let app = app
        .merge(hook)
        .merge(bugs)
        .fallback(|| async { ApiError::new(StatusCode::NOT_FOUND, "not_found", "No such endpoint") })
        .with_state(st);
    security_headers(app)
        .layer(middleware::from_fn(json_errors))
        .layer(tower_http::timeout::TimeoutLayer::with_status_code(StatusCode::REQUEST_TIMEOUT, timeout))
        .layer(cors)
        .layer(
            TraceLayer::new_for_http()
                .make_span_with(make_span as fn(&Request<Body>) -> tracing::Span)
                .on_request(())
                .on_response(tower_http::trace::DefaultOnResponse::new().level(tracing::Level::INFO)),
        )
}

/// Background work: realm status sampler (every realm.sample_interval_secs) and housekeeping (expired rows,
/// in-memory limiter entries).
pub fn spawn_background(st: AppState) -> Vec<tokio::task::JoinHandle<()>> {
    let s1 = st.clone();
    let sampler = tokio::spawn(async move {
        let mut tick = tokio::time::interval(Duration::from_secs(s1.cfg.realm.sample_interval_secs.max(10)));
        loop {
            tick.tick().await;
            if let Err(e) = routes::realm::sample(&s1).await {
                tracing::warn!(error = %e.message, "status sample failed");
            }
        }
    });
    let s2 = st.clone();
    let housekeeping = tokio::spawn(async move {
        let mut tick = tokio::time::interval(Duration::from_secs(300));
        loop {
            tick.tick().await;
            s2.limiter.prune(Duration::from_secs(86_400));
            s2.acct_failures.prune();
            s2.ip_failures.prune();
            if let Err(e) = routes::housekeeping(&s2).await {
                tracing::warn!(error = %e.message, "housekeeping failed");
            }
        }
    });
    let s4 = st.clone();
    let shop_jobs = tokio::spawn(async move {
        // sale alerts every 5 min, the §8.7 integrity check every hour (first run after 5 min)
        let mut tick = tokio::time::interval(Duration::from_secs(300));
        let mut n: u64 = 0;
        loop {
            tick.tick().await;
            if !s4.cfg.shop.enabled {
                continue;
            }
            if let Err(e) = shop::wallet::sale_alerts(&s4, None).await {
                tracing::warn!(error = %e.message, "shop sale alerts failed");
            }
            if n % 12 == 1 {
                if let Err(e) = shop::integrity::run(&s4).await {
                    tracing::warn!(error = %e.message, "shop integrity check failed");
                }
            }
            n += 1;
        }
    });
    let s3 = st;
    let dbc = tokio::task::spawn_blocking(move || load_dbc_now(&s3));
    let dbc = tokio::spawn(async move {
        let _ = dbc.await;
    });
    vec![sampler, housekeeping, shop_jobs, dbc]
}
