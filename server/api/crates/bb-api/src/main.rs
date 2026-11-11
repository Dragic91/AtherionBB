//! bb-api command line.
//!   bb-api serve     run the HTTP server (migrates bb_web first unless BB_API_NO_MIGRATE=1)
//!   bb-api migrate   apply pending bb_web migrations and exit
//!   bb-api check     load + validate config and secrets, connect to MySQL, print a redacted summary
//!   bb-api seed-test seed the *_test schemas with the website fixtures (dev.allow_fixture_reset only)
//!   bb-api version
//! Config: BB_API_CONFIG (TOML, default <BB_SERVER_DIR>/conf/api.overrides.toml), BB_ENV_FILE (bronzebeard.env),
//! BB_API_ENV_FILE (secrets). Logs: RUST_LOG (default info), BB_API_LOG_FORMAT=json for JSON lines.

use bb_api::config::{default_toml_path, Config, EnvSources, Secrets};
use bb_api::db::Db;
use std::process::ExitCode;
use tracing_subscriber::EnvFilter;

fn init_logs() {
    let filter = EnvFilter::try_from_default_env().unwrap_or_else(|_| EnvFilter::new("info,sqlx=warn,tower_http=info"));
    let ansi = std::io::IsTerminal::is_terminal(&std::io::stdout());
    let b = tracing_subscriber::fmt().with_env_filter(filter).with_target(false).with_ansi(ansi);
    if std::env::var("BB_API_LOG_FORMAT").as_deref() == Ok("json") {
        b.json().flatten_event(true).init();
    } else {
        b.init();
    }
}

async fn shutdown_signal() {
    let ctrl_c = async {
        let _ = tokio::signal::ctrl_c().await;
    };
    #[cfg(unix)]
    let term = async {
        if let Ok(mut s) = tokio::signal::unix::signal(tokio::signal::unix::SignalKind::terminate()) {
            s.recv().await;
        }
    };
    #[cfg(not(unix))]
    let term = std::future::pending::<()>();
    tokio::select! { _ = ctrl_c => {}, _ = term => {} }
    tracing::info!("shutdown requested; draining connections");
}

async fn load() -> Result<(Config, Secrets, Db), String> {
    let env = EnvSources::load()?;
    let toml = default_toml_path();
    let cfg = Config::load(toml.as_deref(), &env)?;
    let secrets = Secrets::load(&cfg, &env)?;
    if secrets.master_key_ephemeral {
        tracing::warn!("BB_API_MASTER_KEY not set: using an ephemeral key (dev only; CSRF/captcha tokens die on restart)");
    }
    let db = Db::connect(&cfg, &secrets)
        .await
        .map_err(|e| format!("mysql {}@{}:{}: {e}", cfg.db.user, cfg.db.host, cfg.db.port))?;
    tracing::info!(config = ?toml, bind = %cfg.server.bind, db_user = %cfg.db.user, auth = %cfg.db.auth, chars = %cfg.db.characters, world = %cfg.db.world, web = %cfg.db.web, email = %cfg.email.mode, "config loaded");
    Ok((cfg, secrets, db))
}

async fn run(cmd: &str) -> Result<(), String> {
    match cmd {
        "version" | "--version" => {
            println!("bb-api {}", bb_api::VERSION);
            Ok(())
        }
        "migrate" => {
            let (_, _, db) = load().await?;
            db.migrate().await.map_err(|e| format!("migrate: {e}"))?;
            tracing::info!("bb_web migrations applied");
            Ok(())
        }
        "check" => {
            let (cfg, _, db) = load().await?;
            sqlx::query("SELECT 1").execute(&db.pool).await.map_err(|e| e.to_string())?;
            println!(
                "ok: bind={} db_user={} schemas={}/{}/{}/{} email={} dev_endpoints={}",
                cfg.server.bind, cfg.db.user, cfg.db.auth, cfg.db.characters, cfg.db.world, cfg.db.web, cfg.email.mode, cfg.dev.endpoints
            );
            Ok(())
        }
        "seed-test" => {
            let (cfg, secrets, db) = load().await?;
            if !cfg.dev.allow_fixture_reset {
                return Err("seed-test needs dev.allow_fixture_reset = true (and *_test schemas)".into());
            }
            db.migrate().await.map_err(|e| format!("migrate: {e}"))?;
            let st = bb_api::build_state(cfg, &secrets, db)?;
            bb_api::routes::dev::seed_fixtures(&st).await.map_err(|e| e.message)?;
            println!("fixtures seeded");
            Ok(())
        }
        "serve" => {
            let (cfg, secrets, db) = load().await?;
            if std::env::var("BB_API_NO_MIGRATE").as_deref() != Ok("1") {
                db.migrate().await.map_err(|e| format!("migrate: {e}"))?;
            }
            let addr = cfg.bind_addr()?;
            let st = bb_api::build_state(cfg, &secrets, db)?;
            drop(secrets);
            let tasks = bb_api::spawn_background(st.clone());
            let app = bb_api::router(st.clone());
            let listener = tokio::net::TcpListener::bind(addr).await.map_err(|e| format!("bind {addr}: {e}"))?;
            tracing::info!(%addr, version = bb_api::VERSION, "bb-api listening");
            axum::serve(listener, app.into_make_service_with_connect_info::<std::net::SocketAddr>())
                .with_graceful_shutdown(shutdown_signal())
                .await
                .map_err(|e| format!("serve: {e}"))?;
            for t in tasks {
                t.abort();
            }
            st.db.pool.close().await;
            tracing::info!("bb-api stopped");
            Ok(())
        }
        other => Err(format!("unknown command '{other}' (serve | migrate | check | seed-test | version)")),
    }
}

#[tokio::main]
async fn main() -> ExitCode {
    init_logs();
    let cmd = std::env::args().nth(1).unwrap_or_else(|| "serve".into());
    match run(&cmd).await {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            tracing::error!(error = %e, "bb-api failed");
            eprintln!("bb-api: {e}");
            ExitCode::FAILURE
        }
    }
}
