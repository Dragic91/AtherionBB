//! MySQL access. One pool for the least-privilege user `bb_api`; every statement is a prepared statement with bound
//! parameters. Schema names (auth/characters/world/web) are configuration, validated as `[A-Za-z0-9_]{1,64}` at load
//! time and substituted into the SQL text once per statement — request data never is.

use crate::config::{Config, Secrets};
use sqlx::mysql::{MySqlConnectOptions, MySqlPoolOptions, MySqlRow};
use sqlx::{MySqlPool, Row};
use std::time::Duration;

pub static MIGRATOR: sqlx::migrate::Migrator = sqlx::migrate!("../../migrations");

#[derive(Clone)]
pub struct Db {
    pub pool: MySqlPool,
    auth: String,
    chars: String,
    world: String,
    web: String,
}

impl Db {
    pub async fn connect(cfg: &Config, secrets: &Secrets) -> Result<Self, sqlx::Error> {
        let opts = MySqlConnectOptions::new()
            .host(&cfg.db.host)
            .port(cfg.db.port)
            .username(&cfg.db.user)
            .password(&secrets.db_password)
            .database(&cfg.db.web)
            .charset("utf8mb4");
        let pool = MySqlPoolOptions::new()
            .max_connections(cfg.db.max_connections)
            .acquire_timeout(Duration::from_secs(5))
            .idle_timeout(Some(Duration::from_secs(300)))
            .connect_with(opts)
            .await?;
        Ok(Self::from_pool(pool, cfg))
    }

    pub fn from_pool(pool: MySqlPool, cfg: &Config) -> Self {
        let q = |s: &str| format!("`{s}`");
        Self {
            pool,
            auth: q(&cfg.db.auth),
            chars: q(&cfg.db.characters),
            world: q(&cfg.db.world),
            web: q(&cfg.db.web),
        }
    }

    /// Replace `{auth}`, `{chars}`, `{world}`, `{web}` with the configured (validated, back-quoted) schema names.
    pub fn sql(&self, t: &str) -> String {
        t.replace("{auth}", &self.auth)
            .replace("{chars}", &self.chars)
            .replace("{world}", &self.world)
            .replace("{web}", &self.web)
    }

    pub async fn migrate(&self) -> Result<(), sqlx::migrate::MigrateError> {
        MIGRATOR.run(&self.pool).await
    }
}

/// Lenient column access: integers of any width/sign decode as i64 (the core's schemas mix signed/unsigned), NULL →
/// None. A decode failure is logged and treated as NULL/0 rather than failing a whole page.
pub trait RowExt {
    fn oi(&self, col: &str) -> Option<i64>;
    fn i(&self, col: &str) -> i64 {
        self.oi(col).unwrap_or(0)
    }
    fn os(&self, col: &str) -> Option<String>;
    fn s(&self, col: &str) -> String {
        self.os(col).unwrap_or_default()
    }
    fn of(&self, col: &str) -> Option<f64>;
    fn bytes(&self, col: &str) -> Option<Vec<u8>>;
}

impl RowExt for MySqlRow {
    fn oi(&self, col: &str) -> Option<i64> {
        match self.try_get_unchecked::<Option<i64>, _>(col) {
            Ok(v) => v,
            Err(e) => {
                tracing::warn!(col, error = %e, "integer column decode");
                None
            }
        }
    }
    fn os(&self, col: &str) -> Option<String> {
        match self.try_get_unchecked::<Option<String>, _>(col) {
            Ok(v) => v,
            Err(_) => match self.try_get_unchecked::<Option<Vec<u8>>, _>(col) {
                Ok(v) => v.map(|b| String::from_utf8_lossy(&b).into_owned()),
                Err(e) => {
                    tracing::warn!(col, error = %e, "text column decode");
                    None
                }
            },
        }
    }
    fn of(&self, col: &str) -> Option<f64> {
        if let Ok(v) = self.try_get_unchecked::<Option<f32>, _>(col) {
            return v.map(f64::from);
        }
        self.try_get_unchecked::<Option<f64>, _>(col).ok().flatten()
    }
    fn bytes(&self, col: &str) -> Option<Vec<u8>> {
        self.try_get_unchecked::<Option<Vec<u8>>, _>(col).ok().flatten()
    }
}

/// `true` for MySQL error 1062 (duplicate key).
pub fn is_duplicate(e: &sqlx::Error) -> bool {
    matches!(e, sqlx::Error::Database(d) if d.code().as_deref() == Some("23000") || d.message().contains("Duplicate entry"))
}
