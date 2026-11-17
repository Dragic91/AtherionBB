//! Configuration: compiled-in defaults < `server/conf/api.overrides.toml` (BB_API_CONFIG) < a few env vars.
//! DB host/port/schema names and realm ports come from `server/bronzebeard.env` (BB_ENV_FILE), the single home of
//! those values (CLAUDE.md "a value lives in exactly one config file"). Secrets come only from the environment or
//! the env files (`BB_API_ENV_FILE`, default `server/api/api.env`, mode 600) and are never logged or serialised.

#![allow(clippy::derivable_impls)] // explicit Default impls document every default in one place

use serde::Deserialize;
use std::collections::HashMap;
use std::net::SocketAddr;
use std::path::{Path, PathBuf};
use zeroize::Zeroizing;

#[derive(Debug, Clone, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct Config {
    pub server: ServerCfg,
    pub db: DbCfg,
    pub realm: RealmCfg,
    pub accounts: AccountsCfg,
    pub sessions: SessionsCfg,
    pub feed: FeedCfg,
    pub web: WebCfg,
    pub cors: CorsCfg,
    pub captcha: CaptchaCfg,
    pub email: EmailCfg,
    pub limits: LimitsCfg,
    pub content: ContentCfg,
    pub armory: ArmoryCfg,
    pub worlddb: WorldDbCfg,
    pub shop: ShopCfg,
    pub launch: LaunchCfg,
    pub bugs: BugsCfg,
    pub dev: DevCfg,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct ServerCfg {
    pub bind: String,
    /// Peers whose X-Forwarded-For is trusted (Caddy on the same host).
    pub trusted_proxies: Vec<String>,
    pub body_limit_bytes: usize,
    pub request_timeout_secs: u64,
    /// Origin used to build links in emails, e.g. https://bronzebeard.example
    pub public_base_url: String,
    /// "dev" | "staging" | "production". Default production: test-only features (the mock payment provider) must be
    /// switched on explicitly in a non-production config (P20 spec §9.5).
    pub environment: String,
}

/// P20 shop (docs/systems/P20-shop-spec.md). Off by default; the live realm keeps today's behaviour until the owner
/// sets `shop.enabled = true` (plan row P20.18).
#[derive(Debug, Clone, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct ShopCfg {
    pub enabled: bool,
    /// Accounts allowed on /v1/shop/admin/* in addition to gmlevel >= admin_min_gmlevel.
    pub admin_accounts: Vec<String>,
    pub admin_min_gmlevel: u8,
    /// Most DP one GM grant may add (spec §12 Shop.GM.MaxGrant).
    pub max_grant: i64,
    /// §6.5: owned bundle lines reduce the bundle price by line price × this, floored at min_price_pct of list.
    pub bundle_owned_discount: f64,
    pub bundle_min_price_pct: i64,
    /// §8.5 undo window, §8.6 refund-request window.
    pub cancel_secs: i64,
    pub refund_days: i64,
    pub max_lines: usize,
    /// Base URL of the website (checkout return page, links); default = server.public_base_url.
    pub web_url: String,
    pub catalog_cache_secs: u64,
    pub limits: ShopLimitsCfg,
    pub payments: PaymentsCfg,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct ShopLimitsCfg {
    pub orders_per_hour: u32,
    pub checkout_per_hour: u32,
    pub refund_requests_per_day: u32,
    pub wishlist_per_hour: u32,
    pub reads_per_min: u32,
    pub suggest_per_min: u32,
    pub admin_per_min: u32,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct PaymentsCfg {
    /// "none" | "mock" (spec §9.2). Real providers are added later, one file each.
    pub provider: String,
    /// Must be exactly "NO-REAL-MONEY" for the mock to start (§9.5).
    pub mock_ack: String,
    pub currency: String,
    /// Free amount in whole currency units (§5.2: any whole dollar ≥ $5); 0 disables free amounts.
    pub custom_min: i64,
    pub custom_max: i64,
    /// Webhook replay window in seconds (§9.3: 5 min).
    pub webhook_tolerance_secs: i64,
    /// Mock receipt page offers Refund / Chargeback buttons (admin/dev only, §9.3).
    pub mock_receipt_actions: bool,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct DbCfg {
    pub host: String,
    pub port: u16,
    pub user: String,
    pub auth: String,
    pub characters: String,
    pub world: String,
    pub web: String,
    pub max_connections: u32,
    /// Name of the env var holding the password (lets tests use a separate user).
    pub password_env: String,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct RealmCfg {
    pub id: u32,
    pub auth_host: String,
    pub auth_port: u16,
    /// worldserver UpdateUptimeInterval in seconds (the realm counts as up while uptime is fresher than 3×).
    pub uptime_interval_secs: i64,
    pub status_cache_secs: u64,
    pub dbc_set: String,
    pub sample_interval_secs: u64,
    pub history_keep_days: i64,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct AccountsCfg {
    pub registration_enabled: bool,
    /// Same value as worldserver.conf `Expansion` (AccountMgr::CreateAccount writes CONFIG_EXPANSION).
    pub expansion: u8,
    pub rules_version: String,
    pub registration_ttl_hours: i64,
    pub reset_ttl_minutes: i64,
    pub email_change_ttl_hours: i64,
    pub delete_grace_days: i64,
    /// worldserver.conf CharDelete.KeepDays / CharDelete.MinLevel; 0 KeepDays = keep forever.
    pub char_delete_keep_days: i64,
    pub char_delete_min_level: u8,
    pub max_characters: u32,
    pub max_level: u8,
    /// Character services offered (at_login flags): rename, customize, faction, race.
    pub character_services: Vec<String>,
    pub character_delete_enabled: bool,
    /// "Unstuck": move an offline character to its hearthstone bind point (character_homebind).
    pub unstuck_enabled: bool,
    /// Per-character cooldown between two unstuck uses.
    pub unstuck_cooldown_secs: i64,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct SessionsCfg {
    pub web_idle_days: i64,
    pub web_absolute_days: i64,
    pub launcher_days: i64,
    pub feed_token_days: i64,
    /// true = `__Host-bb_session; Secure` (HTTPS); false = `bb_session` without Secure (plain-HTTP dev only).
    pub cookie_secure: bool,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct FeedCfg {
    pub channels: Vec<String>,
    pub default_channels: Vec<String>,
    /// Accounts with gmlevel ≥ this also get the `test` channel (0 = everyone).
    pub test_min_gmlevel: u8,
    pub test_accounts: Vec<String>,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct WebCfg {
    /// Origins allowed for cookie-authenticated requests (CSRF Origin check, WEBSITE §5.6).
    pub origins: Vec<String>,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct CorsCfg {
    /// Cross-origin callers (dev servers, the launcher webview). Same-origin website traffic needs none.
    pub origins: Vec<String>,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct CaptchaCfg {
    pub maxnumber: u64,
    pub expire_secs: i64,
    pub required_after_failures: u32,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct EmailCfg {
    /// "outbox" (dev: kept in memory, readable at /__dev/outbox), "smtp", or "off".
    pub mode: String,
    pub from: String,
    pub smtp_host: String,
    pub smtp_port: u16,
    pub smtp_user: String,
    /// "starttls" | "tls" | "plain" (plain only to a loopback catcher such as Mailpit)
    pub smtp_security: String,
    pub outbox_size: usize,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct LimitsCfg {
    pub login_per_min: u32,
    pub register_per_hour: u32,
    pub register_per_day: u32,
    pub mail_per_hour_email: u32,
    pub mail_per_hour_ip: u32,
    pub password_per_hour: u32,
    pub captcha_per_min: u32,
    pub armory_search_per_min: u32,
    pub reads_per_min: u32,
    pub services_per_hour: u32,
    pub lockout_after_failures: u32,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct ContentCfg {
    /// Website content build (website/dist-feed) or any folder with news.json / patch-notes.json / timeline.json.
    pub dir: String,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct ArmoryCfg {
    /// SQL LIKE patterns of account names never shown (bots, test accounts). GMs are always hidden.
    pub hidden_account_patterns: Vec<String>,
    pub max_results: u32,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct WorldDbCfg {
    /// Server DataDir/dbc (names of zones, races, classes, skills, spells, achievement points).
    pub dbc_dir: String,
    pub page_size: u32,
    pub max_page: u32,
    pub load_spells: bool,
}

/// One-time launch tickets (P21 auto-login, LAUNCHER §2.3.2): the launcher trades its bearer session for a
/// single-use SRP6 verifier the authserver accepts once instead of the password.
#[derive(Debug, Clone, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct LaunchCfg {
    /// Off → POST /v1/launch/ticket answers 503 `unavailable` and the launcher shows the normal login screen.
    pub tickets_enabled: bool,
    /// Validity of a ticket in seconds (10..=300; default 60).
    pub ticket_ttl_secs: i64,
    pub per_account_per_min: u32,
    pub per_account_per_hour: u32,
    pub per_ip_per_min: u32,
}

/// Bug reports from the launcher and the website (POST /v1/bugs, GET /v1/bugs/mine, staff /v1/bugs/admin*).
#[derive(Debug, Clone, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct BugsCfg {
    /// Off → POST /v1/bugs answers 503 `unavailable` (listing your own reports keeps working).
    pub enabled: bool,
    pub per_account_per_hour: u32,
    pub per_account_per_day: u32,
    /// Staff listing / status changes: gmlevel ≥ this (default 2 = SEC_GAMEMASTER) or an account named here.
    pub staff_min_gmlevel: u8,
    pub staff_accounts: Vec<String>,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct DevCfg {
    /// Dev-only endpoints (/__dev/outbox, /__mock/*). Refused unless bound to loopback with email mode "outbox".
    pub endpoints: bool,
    /// /__mock/reset may wipe and re-seed fixtures — only when every schema name ends in "_test".
    pub allow_fixture_reset: bool,
}

impl Default for Config {
    fn default() -> Self {
        Self {
            server: ServerCfg::default(),
            db: DbCfg::default(),
            realm: RealmCfg::default(),
            accounts: AccountsCfg::default(),
            sessions: SessionsCfg::default(),
            feed: FeedCfg::default(),
            web: WebCfg::default(),
            cors: CorsCfg::default(),
            captcha: CaptchaCfg::default(),
            email: EmailCfg::default(),
            limits: LimitsCfg::default(),
            content: ContentCfg::default(),
            armory: ArmoryCfg::default(),
            worlddb: WorldDbCfg::default(),
            shop: ShopCfg::default(),
            launch: LaunchCfg::default(),
            bugs: BugsCfg::default(),
            dev: DevCfg::default(),
        }
    }
}

impl Default for ServerCfg {
    fn default() -> Self {
        Self {
            bind: "127.0.0.1:8095".into(),
            trusted_proxies: vec!["127.0.0.1".into(), "::1".into()],
            body_limit_bytes: 16 * 1024,
            request_timeout_secs: 15,
            public_base_url: "http://127.0.0.1:4321".into(),
            environment: "production".into(),
        }
    }
}

impl Default for ShopCfg {
    fn default() -> Self {
        Self {
            enabled: false,
            admin_accounts: vec![],
            admin_min_gmlevel: 3,
            max_grant: 10_000,
            bundle_owned_discount: 1.0,
            bundle_min_price_pct: 30,
            cancel_secs: 60,
            refund_days: 14,
            max_lines: 20,
            web_url: String::new(),
            catalog_cache_secs: 30,
            limits: ShopLimitsCfg::default(),
            payments: PaymentsCfg::default(),
        }
    }
}

impl Default for ShopLimitsCfg {
    fn default() -> Self {
        Self {
            orders_per_hour: 20,
            checkout_per_hour: 10,
            refund_requests_per_day: 5,
            wishlist_per_hour: 60,
            reads_per_min: 120,
            suggest_per_min: 30,
            admin_per_min: 120,
        }
    }
}

impl Default for PaymentsCfg {
    fn default() -> Self {
        Self {
            provider: "none".into(),
            mock_ack: String::new(),
            currency: "USD".into(),
            custom_min: 5,
            custom_max: 500,
            webhook_tolerance_secs: 300,
            mock_receipt_actions: false,
        }
    }
}

/// True for hosts that can only be reached on this machine or a private LAN (mock payments are allowed only there).
pub fn is_lan_host(host: &str) -> bool {
    let h = host.trim_start_matches('[').trim_end_matches(']').to_ascii_lowercase();
    if let Ok(ip) = h.parse::<std::net::IpAddr>() {
        return match ip {
            std::net::IpAddr::V4(v) => v.is_loopback() || v.is_private() || v.is_link_local(),
            std::net::IpAddr::V6(v) => v.is_loopback() || (v.segments()[0] & 0xfe00) == 0xfc00 || (v.segments()[0] & 0xffc0) == 0xfe80,
        };
    }
    h == "localhost" || [".localhost", ".local", ".lan", ".home.arpa", ".test", ".internal"].iter().any(|s| h.ends_with(s))
}

/// Host part of an origin / URL (`https://a.b:1/x` → `a.b`).
pub fn url_host(u: &str) -> &str {
    let rest = u.split_once("://").map_or(u, |(_, r)| r);
    let hostport = rest.split(['/', '?', '#']).next().unwrap_or("");
    let hostport = hostport.rsplit_once('@').map_or(hostport, |(_, h)| h);
    if let Some(stripped) = hostport.strip_prefix('[') {
        return stripped.split(']').next().unwrap_or("");
    }
    hostport.split(':').next().unwrap_or("")
}

impl Default for DbCfg {
    fn default() -> Self {
        Self {
            host: "127.0.0.1".into(),
            port: 3306,
            user: "bb_api".into(),
            auth: "bb_auth".into(),
            characters: "bb_characters".into(),
            world: "bb_world".into(),
            web: "bb_web".into(),
            max_connections: 10,
            password_env: "BB_API_DB_PASS".into(),
        }
    }
}

impl Default for RealmCfg {
    fn default() -> Self {
        Self {
            id: 1,
            auth_host: "127.0.0.1".into(),
            auth_port: 3724,
            uptime_interval_secs: 60,
            status_cache_secs: 15,
            dbc_set: String::new(),
            sample_interval_secs: 60,
            history_keep_days: 30,
        }
    }
}

impl Default for AccountsCfg {
    fn default() -> Self {
        Self {
            registration_enabled: true,
            expansion: 2,
            rules_version: "1".into(),
            registration_ttl_hours: 24,
            reset_ttl_minutes: 60,
            email_change_ttl_hours: 24,
            delete_grace_days: 14,
            char_delete_keep_days: 30,
            char_delete_min_level: 0,
            max_characters: 10,
            max_level: 60,
            character_services: vec!["rename".into(), "customize".into(), "faction".into(), "race".into()],
            character_delete_enabled: true,
            unstuck_enabled: true,
            unstuck_cooldown_secs: 1800,
        }
    }
}

impl Default for SessionsCfg {
    fn default() -> Self {
        Self {
            web_idle_days: 7,
            web_absolute_days: 30,
            launcher_days: 30,
            feed_token_days: 30,
            cookie_secure: true,
        }
    }
}

impl Default for FeedCfg {
    fn default() -> Self {
        Self {
            channels: vec!["stable".into(), "test".into()],
            default_channels: vec!["stable".into()],
            test_min_gmlevel: 1,
            test_accounts: vec![],
        }
    }
}

impl Default for WebCfg {
    fn default() -> Self {
        Self {
            origins: vec!["http://127.0.0.1:4321".into(), "http://localhost:4321".into()],
        }
    }
}

impl Default for CorsCfg {
    fn default() -> Self {
        Self { origins: vec![] }
    }
}

impl Default for CaptchaCfg {
    fn default() -> Self {
        Self {
            maxnumber: 50_000,
            expire_secs: 600,
            required_after_failures: 3,
        }
    }
}

impl Default for EmailCfg {
    fn default() -> Self {
        Self {
            mode: "outbox".into(),
            from: "Atherion <no-reply@localhost>".into(),
            smtp_host: String::new(),
            smtp_port: 587,
            smtp_user: String::new(),
            smtp_security: "starttls".into(),
            outbox_size: 200,
        }
    }
}

impl Default for LimitsCfg {
    fn default() -> Self {
        Self {
            login_per_min: 5,
            register_per_hour: 3,
            register_per_day: 20,
            mail_per_hour_email: 3,
            mail_per_hour_ip: 10,
            password_per_hour: 5,
            captcha_per_min: 30,
            armory_search_per_min: 30,
            reads_per_min: 120,
            services_per_hour: 10,
            lockout_after_failures: 10,
        }
    }
}

impl Default for BugsCfg {
    fn default() -> Self {
        Self {
            enabled: true,
            per_account_per_hour: 5,
            per_account_per_day: 20,
            staff_min_gmlevel: 2,
            staff_accounts: vec![],
        }
    }
}

impl Default for LaunchCfg {
    fn default() -> Self {
        Self {
            tickets_enabled: true,
            ticket_ttl_secs: 60,
            per_account_per_min: 6,
            per_account_per_hour: 60,
            per_ip_per_min: 20,
        }
    }
}

impl Default for ContentCfg {
    fn default() -> Self {
        Self { dir: String::new() }
    }
}

impl Default for ArmoryCfg {
    fn default() -> Self {
        Self {
            hidden_account_patterns: vec!["BBTEST%".into()],
            max_results: 25,
        }
    }
}

impl Default for WorldDbCfg {
    fn default() -> Self {
        Self {
            dbc_dir: String::new(),
            page_size: 25,
            max_page: 20,
            load_spells: true,
        }
    }
}

impl Default for DevCfg {
    fn default() -> Self {
        Self {
            endpoints: false,
            allow_fixture_reset: false,
        }
    }
}

/// Secrets. Deliberately no Debug/Serialize.
pub struct Secrets {
    pub db_password: Zeroizing<String>,
    pub master_key: Zeroizing<[u8; 32]>,
    pub master_key_ephemeral: bool,
    pub smtp_password: Option<Zeroizing<String>>,
    /// BB_SHOP_MOCK_SECRET (mock payment webhook HMAC key, spec §9.3). Unset → derived from the master key.
    pub shop_mock_secret: Option<Zeroizing<String>>,
}

/// Parse `KEY=value` / `KEY="value"` lines (comments, blank lines, `export` prefix tolerated). Shell expansions
/// are not evaluated; only literal values are used.
pub fn parse_env_file(text: &str) -> HashMap<String, String> {
    let mut out = HashMap::new();
    for raw in text.lines() {
        let line = raw.trim().trim_end_matches('\r');
        if line.is_empty() || line.starts_with('#') {
            continue;
        }
        let line = line.strip_prefix("export ").unwrap_or(line);
        let Some((k, v)) = line.split_once('=') else { continue };
        let k = k.trim();
        if k.is_empty() || !k.chars().all(|c| c.is_ascii_alphanumeric() || c == '_') {
            continue;
        }
        let mut v = v.trim().to_string();
        // strip a trailing comment after a closing quote: KEY="x"  # note
        if v.starts_with('"') {
            if let Some(end) = v[1..].find('"') {
                v = v[1..1 + end].to_string();
            }
        } else if v.starts_with('\'') {
            if let Some(end) = v[1..].find('\'') {
                v = v[1..1 + end].to_string();
            }
        } else if let Some(i) = v.find(" #") {
            v.truncate(i);
            v = v.trim().to_string();
        }
        out.insert(k.to_string(), v);
    }
    out
}

/// Where values come from, highest priority first: process env, api env file, bronzebeard.env.
pub struct EnvSources {
    files: Vec<HashMap<String, String>>,
}

impl EnvSources {
    pub fn load() -> Result<Self, String> {
        let mut files = Vec::new();
        for (var, default) in [("BB_API_ENV_FILE", None::<&str>), ("BB_ENV_FILE", None)] {
            let path = std::env::var(var).ok().or(default.map(String::from));
            if let Some(p) = path {
                if p.is_empty() {
                    continue;
                }
                match std::fs::read_to_string(&p) {
                    Ok(t) => files.push(parse_env_file(&t)),
                    Err(e) if e.kind() == std::io::ErrorKind::NotFound => {
                        return Err(format!("{var}={p}: file not found"));
                    }
                    Err(e) => return Err(format!("{var}={p}: {e}")),
                }
            }
        }
        Ok(Self { files })
    }

    pub fn from_maps(files: Vec<HashMap<String, String>>) -> Self {
        Self { files }
    }

    pub fn get(&self, key: &str) -> Option<String> {
        if let Ok(v) = std::env::var(key) {
            return Some(v);
        }
        self.files.iter().find_map(|m| m.get(key).cloned())
    }
}

fn valid_ident(s: &str) -> bool {
    !s.is_empty() && s.len() <= 64 && s.chars().all(|c| c.is_ascii_alphanumeric() || c == '_')
}

impl Config {
    /// Load defaults, then env-file values for DB/realm, then the TOML overrides (which win), then BB_API_BIND.
    pub fn load(toml_path: Option<&Path>, env: &EnvSources) -> Result<Self, String> {
        let mut base = toml::Table::new();
        let mut db = toml::Table::new();
        let mut realm = toml::Table::new();
        if let Some(v) = env.get("DB_HOST") {
            db.insert("host".into(), v.into());
        }
        if let Some(v) = env.get("DB_PORT").and_then(|v| v.parse::<i64>().ok()) {
            db.insert("port".into(), v.into());
        }
        for (k, key) in [("DB_AUTH", "auth"), ("DB_CHARS", "characters"), ("DB_WORLD", "world")] {
            if let Some(v) = env.get(k) {
                db.insert(key.into(), v.into());
            }
        }
        if let Some(v) = env.get("REALM_ID").and_then(|v| v.parse::<i64>().ok()) {
            realm.insert("id".into(), v.into());
        }
        if let Some(v) = env.get("AUTH_PORT").and_then(|v| v.parse::<i64>().ok()) {
            realm.insert("auth_port".into(), v.into());
        }
        base.insert("db".into(), db.into());
        base.insert("realm".into(), realm.into());
        // Paths derived from the server layout (common.sh): RUN_DIR/data/dbc and <repo>/website/dist-feed.
        let home = std::env::var("HOME").unwrap_or_default();
        let run_dir = env
            .get("RUN_DIR")
            .map(|v| v.replace("${HOME}", &home).replace("$HOME", &home))
            .filter(|v| !v.is_empty() && !v.contains('$'))
            .or_else(|| env.get("BB_SERVER_DIR").map(|s| format!("{s}/run")));
        if let Some(r) = run_dir {
            let mut w = toml::Table::new();
            w.insert("dbc_dir".into(), format!("{r}/data/dbc").into());
            base.insert("worlddb".into(), w.into());
        }
        if let Some(s) = env.get("BB_SERVER_DIR").filter(|v| !v.is_empty()) {
            let mut c = toml::Table::new();
            c.insert("dir".into(), format!("{s}/../website/dist-feed").into());
            base.insert("content".into(), c.into());
        }

        if let Some(p) = toml_path {
            let text = std::fs::read_to_string(p).map_err(|e| format!("{}: {e}", p.display()))?;
            let over: toml::Table = toml::from_str(&text).map_err(|e| format!("{}: {e}", p.display()))?;
            merge(&mut base, over);
        }
        let mut cfg: Config = toml::Value::Table(base).try_into().map_err(|e| format!("config: {e}"))?;
        if let Some(b) = env.get("BB_API_BIND") {
            cfg.server.bind = b;
        }
        cfg.validate()?;
        Ok(cfg)
    }

    pub fn bind_addr(&self) -> Result<SocketAddr, String> {
        self.server.bind.parse().map_err(|e| format!("server.bind '{}': {e}", self.server.bind))
    }

    pub fn validate(&self) -> Result<(), String> {
        for (name, v) in [
            ("db.auth", &self.db.auth),
            ("db.characters", &self.db.characters),
            ("db.world", &self.db.world),
            ("db.web", &self.db.web),
        ] {
            if !valid_ident(v) {
                return Err(format!("{name} '{v}' must match [A-Za-z0-9_]{{1,64}}"));
            }
        }
        let bind = self.bind_addr()?;
        if !["outbox", "smtp", "off"].contains(&self.email.mode.as_str()) {
            return Err(format!("email.mode '{}' must be outbox|smtp|off", self.email.mode));
        }
        if self.email.mode == "smtp" && self.email.smtp_host.is_empty() {
            return Err("email.mode = smtp needs email.smtp_host".into());
        }
        if !["starttls", "tls", "plain"].contains(&self.email.smtp_security.as_str()) {
            return Err("email.smtp_security must be starttls|tls|plain".into());
        }
        if self.dev.endpoints && (!bind.ip().is_loopback() || self.email.mode != "outbox") {
            return Err("dev.endpoints requires a loopback bind and email.mode = \"outbox\"".into());
        }
        if self.dev.allow_fixture_reset && !self.all_test_schemas() {
            return Err("dev.allow_fixture_reset requires every db schema name to end in _test".into());
        }
        if !self.sessions.cookie_secure && !bind.ip().is_loopback() {
            return Err("sessions.cookie_secure = false is only allowed on a loopback bind".into());
        }
        for c in &self.feed.default_channels {
            if !self.feed.channels.contains(c) {
                return Err(format!("feed.default_channels: unknown channel {c}"));
            }
        }
        for s in &self.accounts.character_services {
            if !["rename", "customize", "faction", "race"].contains(&s.as_str()) {
                return Err(format!("accounts.character_services: unknown service {s}"));
            }
        }
        if self.accounts.unstuck_cooldown_secs < 0 {
            return Err("accounts.unstuck_cooldown_secs must be >= 0".into());
        }
        if self.armory.max_results == 0 || self.armory.max_results > 100 {
            return Err("armory.max_results must be 1..=100".into());
        }
        if self.worlddb.page_size == 0 || self.worlddb.page_size > 100 {
            return Err("worlddb.page_size must be 1..=100".into());
        }
        if !(10..=300).contains(&self.launch.ticket_ttl_secs) {
            return Err("launch.ticket_ttl_secs must be 10..=300".into());
        }
        if self.launch.per_account_per_min == 0 || self.launch.per_account_per_hour == 0 || self.launch.per_ip_per_min == 0 {
            return Err("launch.* rate limits must be > 0".into());
        }
        if self.bugs.per_account_per_hour == 0 || self.bugs.per_account_per_day == 0 {
            return Err("bugs.* rate limits must be > 0".into());
        }
        if self.captcha.maxnumber < 1000 {
            return Err("captcha.maxnumber must be ≥ 1000".into());
        }
        if !["dev", "staging", "production"].contains(&self.server.environment.as_str()) {
            return Err(format!("server.environment '{}' must be dev|staging|production", self.server.environment));
        }
        self.validate_shop()
    }

    /// Shop settings and the "mock can never be live by accident" guards (P20 spec §9.5, owner decision P20-O3).
    pub fn validate_shop(&self) -> Result<(), String> {
        let s = &self.shop;
        let p = &s.payments;
        if !["none", "mock"].contains(&p.provider.as_str()) {
            return Err(format!("shop.payments.provider '{}' must be none|mock (real providers are not built yet)", p.provider));
        }
        if p.currency.len() != 3 || !p.currency.chars().all(|c| c.is_ascii_uppercase()) {
            return Err("shop.payments.currency must be an ISO 4217 code such as USD".into());
        }
        if !(0.0..=1.0).contains(&s.bundle_owned_discount) || !(0..=100).contains(&s.bundle_min_price_pct) {
            return Err("shop.bundle_owned_discount must be 0..=1 and shop.bundle_min_price_pct 0..=100".into());
        }
        if s.max_lines == 0 || s.max_lines > 50 || s.max_grant <= 0 {
            return Err("shop.max_lines must be 1..=50 and shop.max_grant > 0".into());
        }
        if p.custom_min < 0 || (p.custom_min > 0 && p.custom_max < p.custom_min) {
            return Err("shop.payments.custom_min/custom_max invalid".into());
        }
        if p.provider == "mock" {
            let why = "shop.payments.provider = \"mock\" (TEST payments, no real money) refused";
            if self.server.environment == "production" {
                return Err(format!(
                    "{why}: server.environment is \"production\" (set \"dev\" or \"staging\" on a private test install)"
                ));
            }
            if p.mock_ack != "NO-REAL-MONEY" {
                return Err(format!("{why}: shop.payments.mock_ack must be exactly \"NO-REAL-MONEY\""));
            }
            let public: Vec<&String> = self
                .web
                .origins
                .iter()
                .chain(self.cors.origins.iter())
                .chain(std::iter::once(&self.server.public_base_url))
                .chain((!s.web_url.is_empty()).then_some(&s.web_url))
                .filter(|o| !is_lan_host(url_host(o)))
                .collect();
            if let Some(o) = public.first() {
                return Err(format!("{why}: {o} is a public (non-LAN) origin; mock payments run only on loopback/LAN hosts"));
            }
        }
        Ok(())
    }

    /// Website base URL used for shop links (checkout return).
    pub fn shop_web_url(&self) -> String {
        let u = if self.shop.web_url.is_empty() {
            &self.server.public_base_url
        } else {
            &self.shop.web_url
        };
        u.trim_end_matches('/').to_string()
    }

    pub fn all_test_schemas(&self) -> bool {
        [&self.db.auth, &self.db.characters, &self.db.world, &self.db.web].iter().all(|s| s.ends_with("_test"))
    }

    pub fn cookie_name(&self) -> &'static str {
        if self.sessions.cookie_secure {
            "__Host-bb_session"
        } else {
            "bb_session"
        }
    }
}

fn merge(base: &mut toml::Table, over: toml::Table) {
    for (k, v) in over {
        match (base.get_mut(&k), v) {
            (Some(toml::Value::Table(b)), toml::Value::Table(o)) => merge(b, o),
            (_, v) => {
                base.insert(k, v);
            }
        }
    }
}

impl Secrets {
    pub fn load(cfg: &Config, env: &EnvSources) -> Result<Self, String> {
        let db_password = env
            .get(&cfg.db.password_env)
            .filter(|v| !v.is_empty())
            .ok_or_else(|| format!("{} is not set (run: server/scripts/85-api.sh init)", cfg.db.password_env))?;
        let (master_key, ephemeral) = match env.get("BB_API_MASTER_KEY").filter(|v| !v.is_empty()) {
            Some(h) => {
                let mut k = [0u8; 32];
                hex::decode_to_slice(h.trim(), &mut k).map_err(|_| "BB_API_MASTER_KEY must be 64 hex characters".to_string())?;
                (k, false)
            }
            None if cfg.dev.endpoints => {
                let mut k = [0u8; 32];
                rand::RngCore::fill_bytes(&mut rand::rngs::OsRng, &mut k);
                (k, true)
            }
            None => return Err("BB_API_MASTER_KEY is not set (run: server/scripts/85-api.sh init)".into()),
        };
        let smtp_password = env.get("BB_API_SMTP_PASS").filter(|v| !v.is_empty()).map(Zeroizing::new);
        let shop_mock_secret = env.get("BB_SHOP_MOCK_SECRET").filter(|v| !v.is_empty()).map(Zeroizing::new);
        Ok(Self {
            db_password: Zeroizing::new(db_password),
            master_key: Zeroizing::new(master_key),
            master_key_ephemeral: ephemeral,
            smtp_password,
            shop_mock_secret,
        })
    }
}

/// Default overrides path: `$BB_API_CONFIG`, else `<server>/conf/api.overrides.toml` if `BB_SERVER_DIR` is set and
/// the file exists.
pub fn default_toml_path() -> Option<PathBuf> {
    if let Ok(p) = std::env::var("BB_API_CONFIG") {
        return if p.is_empty() { None } else { Some(PathBuf::from(p)) };
    }
    let dir = std::env::var("BB_SERVER_DIR").ok()?;
    let p = Path::new(&dir).join("conf/api.overrides.toml");
    p.exists().then_some(p)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn env_file_parser_handles_quotes_comments_and_expansions() {
        let m = parse_env_file("# c\nDB_HOST=\"127.0.0.1\"\nDB_PORT=3306 # note\nexport X='a b'\nJOBS=\"$(nproc)\"\nbad line\n");
        assert_eq!(m["DB_HOST"], "127.0.0.1");
        assert_eq!(m["DB_PORT"], "3306");
        assert_eq!(m["X"], "a b");
        assert_eq!(m["JOBS"], "$(nproc)");
        assert!(!m.contains_key("bad line"));
    }

    #[test]
    fn toml_overrides_env_and_validation_guards_dev_mode() {
        let env = EnvSources::from_maps(vec![[("DB_AUTH".to_string(), "bb_auth".to_string())].into()]);
        let dir = std::env::temp_dir().join(format!("bbapi-cfg-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let p = dir.join("a.toml");
        std::fs::write(&p, "[db]\nauth = \"x_test\"\n[server]\nbind = \"127.0.0.1:9999\"\n").unwrap();
        let c = Config::load(Some(&p), &env).unwrap();
        assert_eq!(c.db.auth, "x_test");
        assert_eq!(c.server.bind, "127.0.0.1:9999");
        std::fs::write(&p, "[dev]\nendpoints = true\n[server]\nbind = \"0.0.0.0:8095\"\n").unwrap();
        assert!(Config::load(Some(&p), &env).is_err());
        std::fs::write(&p, "[dev]\nallow_fixture_reset = true\n").unwrap();
        assert!(Config::load(Some(&p), &env).is_err());
        std::fs::write(&p, "[db]\nauth = \"bb_auth; DROP\"\n").unwrap();
        assert!(Config::load(Some(&p), &env).is_err());
        std::fs::write(&p, "[unknown]\nx = 1\n").unwrap();
        assert!(Config::load(Some(&p), &env).is_err());
        std::fs::remove_dir_all(&dir).ok();
    }
}
