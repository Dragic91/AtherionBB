//! Shop wiring for the shell (P20.16, spec `docs/systems/P20-shop-spec.md` §11 / §13.4 + its "CHANGED (launcher)" notes).
//! All HTTP is in `bb_api_client::shop`; this module adds what only the shell can do:
//!
//! * **Session reuse**: bearer calls go through `account::authed` (401 → the session is cleared, `login_required`);
//!   public reads (catalog, offer, suggest, packs, config) send the bearer when signed in so the API adds `owned` /
//!   `wishlisted`, and fall back to an anonymous read when that bearer is refused.
//! * **Offline catalog**: every catalog answer is cached per query in `%LOCALAPPDATA%\…\shop-cache\` (40 newest);
//!   when the API is unreachable the cached answer comes back with `offline: true` + `cachedAt` and the UI disables
//!   buying with a clear reason (spec §13.4).
//! * **Notices poll, badge, toasts**: a background task polls `GET /v1/shop/notices` every 60 s while the window is
//!   visible and every 15 min while it is hidden / in the tray, emits `shop-notices` to the UI, puts an orange dot on the
//!   tray icon + "N new in the Shop" in its tooltip, and shows one Windows notification per new `delivered` / `gift` /
//!   `refund` / `sale` notice (ids remembered per account in `shop-notices.json`, so a restart never repeats one).
//! * **Checkout in the system browser**: `shop_checkout` opens the provider's page with the opener plugin, only when
//!   the URL is https or the API's own origin; a `public-build` binary refuses the mock page (spec §9.5).
//! * **Product art at run time (D-032)**: `shop_art_ensure` extracts the offers' item icons / collection art from the
//!   player's own client into `%LOCALAPPDATA%\…\shop-art\` (served by `art.rs` as `shopicon-<name>.png` /
//!   `shopart-<name>.png`); nothing is downloaded from the API and nothing is bundled.

use std::collections::{HashSet, VecDeque};
use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::sync::atomic::{AtomicBool, AtomicU32, Ordering};
use std::time::Duration;

use bb_api_client::shop::{self, CatalogQuery, NewOrder};
use bb_api_client::{ApiClient, ApiError};
use serde_json::{Value, json};
use tauri::{AppHandle, Emitter, Manager};

use crate::account;

/// Poll interval while the window is visible / hidden (spec §13.4).
pub const POLL_VISIBLE: Duration = Duration::from_secs(60);
pub const POLL_HIDDEN: Duration = Duration::from_secs(15 * 60);
/// Cached catalog answers kept.
const CACHE_KEEP: usize = 40;
/// Notification ids remembered per account.
const TOASTED_KEEP: usize = 300;
/// At most this many toasts per poll; the rest is summed up in one more.
const TOASTS_PER_POLL: usize = 3;

/// Is this a mock-capable (private) build? `public-build` binaries never open the mock checkout (spec §9.5).
pub const ALLOW_MOCK_CHECKOUT: bool = !cfg!(feature = "public-build");

pub struct ShopState {
    cache_dir: PathBuf,
    art_dir: PathBuf,
    notices_file: PathBuf,
    unseen: AtomicU32,
    wake: tokio::sync::Notify,
    art_running: AtomicBool,
    /// shop-art names known to be missing from this client (not retried until the art is re-extracted).
    art_missing: Mutex<HashSet<String>>,
    /// tray icon without / with the badge dot (made once from the window icon).
    tray_icons: Mutex<Option<(tauri::image::Image<'static>, tauri::image::Image<'static>)>>,
}

impl ShopState {
    pub fn new(local_dir: &Path, config_dir: &Path) -> ShopState {
        ShopState {
            cache_dir: local_dir.join("shop-cache"),
            art_dir: local_dir.join("shop-art"),
            notices_file: config_dir.join("shop-notices.json"),
            unseen: AtomicU32::new(0),
            wake: tokio::sync::Notify::new(),
            art_running: AtomicBool::new(false),
            art_missing: Mutex::new(HashSet::new()),
            tray_icons: Mutex::new(None),
        }
    }
    /// Folder of the run-time product art (served by `art.rs` after client-art and launcher-art).
    pub fn art_dir(&self) -> &Path {
        &self.art_dir
    }
}

fn st(app: &AppHandle) -> tauri::State<'_, ShopState> {
    app.state::<ShopState>()
}

// ------------------------------------------------------------------ calls

/// A public read: with the bearer when signed in (owned / wishlist flags); a refused bearer clears the session and the
/// read is repeated anonymously (browsing keeps working, the UI shows the sign-in state from `auth_session`).
async fn public<T, F, Fut>(app: &AppHandle, f: F) -> Result<T, ApiError>
where
    F: Fn(ApiClient) -> Fut,
    Fut: std::future::Future<Output = Result<T, ApiError>>,
{
    let c = account::client(app)?;
    match account::active_session(app) {
        Some(s) => match f(c.clone().with_bearer(s.session_token)).await {
            Err(e) if e.is_unauthorized() => {
                account::clear_active(app);
                f(c).await
            }
            r => r,
        },
        None => f(c).await,
    }
}

/// FNV-1a of the canonical query (cache file name; not a security boundary).
fn cache_key(pairs: &[(&'static str, String)]) -> String {
    let mut h: u64 = 0xcbf29ce484222325;
    let s = pairs
        .iter()
        .map(|(k, v)| format!("{k}={v}"))
        .collect::<Vec<_>>()
        .join("&");
    for b in s.bytes() {
        h ^= b as u64;
        h = h.wrapping_mul(0x100000001b3);
    }
    format!("catalog-{h:016x}.json")
}

fn cache_put(dir: &Path, name: &str, v: &Value) {
    if std::fs::create_dir_all(dir).is_err() {
        return;
    }
    let body = json!({"cachedAt": crate::now_rfc3339_millis(), "data": v});
    let _ =
        bb_update::fsx::atomic_write(&dir.join(name), &serde_json::to_vec(&body).expect("json"));
    // keep the newest CACHE_KEEP
    if let Ok(rd) = std::fs::read_dir(dir) {
        let mut files: Vec<(std::time::SystemTime, PathBuf)> = rd
            .flatten()
            .filter(|e| e.file_name().to_string_lossy().starts_with("catalog-"))
            .filter_map(|e| Some((e.metadata().ok()?.modified().ok()?, e.path())))
            .collect();
        files.sort_by_key(|f| std::cmp::Reverse(f.0));
        for (_, p) in files.into_iter().skip(CACHE_KEEP) {
            let _ = std::fs::remove_file(p);
        }
    }
}

fn cache_get(dir: &Path, name: &str) -> Option<Value> {
    let v: Value = serde_json::from_slice(&std::fs::read(dir.join(name)).ok()?).ok()?;
    let mut d = v.get("data")?.clone();
    if let Some(o) = d.as_object_mut() {
        o.insert("offline".into(), json!(true));
        o.insert("cachedAt".into(), v["cachedAt"].clone());
    }
    Some(d)
}

/// `GET /v1/shop/config`
#[tauri::command]
pub async fn shop_config(app: AppHandle) -> Result<Value, ApiError> {
    let mut v = account::client(&app)?.shop_config().await?;
    if let Some(o) = v.as_object_mut() {
        // what this binary can do with a mock provider (spec §9.5 + launcher note)
        o.insert("mockCheckoutAllowed".into(), json!(ALLOW_MOCK_CHECKOUT));
    }
    Ok(v)
}

/// `GET /v1/shop/catalog` (cached per query; offline → the cached answer with `offline: true`).
#[tauri::command]
pub async fn shop_catalog(app: AppHandle, query: Option<CatalogQuery>) -> Result<Value, ApiError> {
    let q = query.unwrap_or_default();
    let key = cache_key(&q.to_query()?);
    let dir = st(&app).cache_dir.clone();
    match public(&app, |c| {
        let q = q.clone();
        async move { c.shop_catalog(&q).await }
    })
    .await
    {
        Ok(v) => {
            cache_put(&dir, &key, &v);
            Ok(v)
        }
        Err(e) if e.is_unreachable() => cache_get(&dir, &key).ok_or(e),
        Err(e) => Err(e),
    }
}

/// `GET /v1/shop/offers/{sku}`
#[tauri::command]
pub async fn shop_offer(app: AppHandle, sku: String) -> Result<Value, ApiError> {
    public(&app, |c| {
        let sku = sku.clone();
        async move { c.shop_offer(&sku).await }
    })
    .await
}

/// `GET /v1/shop/search/suggest?q=`
#[tauri::command]
pub async fn shop_suggest(app: AppHandle, q: String) -> Result<Value, ApiError> {
    account::client(&app)?.shop_suggest(&q).await
}

/// `GET /v1/shop/packs`
#[tauri::command]
pub async fn shop_packs(app: AppHandle) -> Result<Value, ApiError> {
    account::client(&app)?.shop_packs().await
}

/// `GET /v1/shop/wallet`
#[tauri::command]
pub async fn shop_wallet(app: AppHandle) -> Result<Value, ApiError> {
    account::authed(&app, |c| async move { c.shop_wallet().await }).await
}

/// `GET /v1/shop/ledger?page=`
#[tauri::command]
pub async fn shop_ledger(app: AppHandle, page: Option<u32>) -> Result<Value, ApiError> {
    account::authed(
        &app,
        |c| async move { c.shop_ledger(page.unwrap_or(1)).await },
    )
    .await
}

/// `POST /v1/shop/orders` (the UI sends its idemKey per attempt; a retry with the same key returns the same order).
/// The notices poll runs right after, so the badge / toast follow the delivery quickly.
#[tauri::command]
pub async fn shop_order_create(app: AppHandle, order: NewOrder) -> Result<Value, ApiError> {
    let order = order.validated()?;
    let lines = order.lines.len();
    let gift = order.gift.is_some();
    let r = account::authed(&app, |c| async move { c.shop_order_create(order).await }).await;
    match &r {
        Ok(o) => tracing::info!(
            order = o["id"].as_str().unwrap_or(""),
            lines = lines as u64,
            gift,
            total_dp = o["totalDp"].as_i64().unwrap_or(0),
            "shop order created"
        ),
        Err(e) => tracing::info!(code = %e.code, lines = lines as u64, gift, "shop order refused"),
    }
    poll_soon(&app);
    r
}

/// `GET /v1/shop/orders?page=`
#[tauri::command]
pub async fn shop_orders(app: AppHandle, page: Option<u32>) -> Result<Value, ApiError> {
    account::authed(
        &app,
        |c| async move { c.shop_orders(page.unwrap_or(1)).await },
    )
    .await
}

/// `GET /v1/shop/orders/{id}`
#[tauri::command]
pub async fn shop_order(app: AppHandle, id: String) -> Result<Value, ApiError> {
    account::authed(&app, |c| async move { c.shop_order(&id).await }).await
}

/// `POST /v1/shop/orders/{id}/cancel` (Undo, spec §8.5)
#[tauri::command]
pub async fn shop_order_cancel(app: AppHandle, id: String) -> Result<Value, ApiError> {
    let r = account::authed(&app, |c| async move { c.shop_order_cancel(&id).await }).await;
    poll_soon(&app);
    r
}

/// `POST /v1/shop/orders/{id}/resend` (failed lines delivered again)
#[tauri::command]
pub async fn shop_order_resend(app: AppHandle, id: String) -> Result<Value, ApiError> {
    let r = account::authed(&app, |c| async move { c.shop_order_resend(&id).await }).await;
    poll_soon(&app);
    r
}

/// `POST /v1/shop/offers/{sku}/preview` ("Preview in game": the try-on shows at the next login)
#[tauri::command]
pub async fn shop_preview(app: AppHandle, sku: String) -> Result<Value, ApiError> {
    account::authed(&app, |c| async move { c.shop_preview(&sku).await }).await
}

/// `POST /v1/shop/orders/{id}/refund-request`
#[tauri::command]
pub async fn shop_refund_request(
    app: AppHandle,
    id: String,
    lines: Option<Vec<u32>>,
    reason: String,
) -> Result<Value, ApiError> {
    account::authed(&app, |c| async move {
        c.shop_refund_request(&id, lines, &reason).await
    })
    .await
}

/// `GET /v1/shop/wishlist`
#[tauri::command]
pub async fn shop_wishlist(app: AppHandle) -> Result<Value, ApiError> {
    account::authed(&app, |c| async move { c.shop_wishlist().await }).await
}

/// `PUT /v1/shop/wishlist/{sku}`
#[tauri::command]
pub async fn shop_wishlist_put(
    app: AppHandle,
    sku: String,
    notify_sale: Option<bool>,
) -> Result<Value, ApiError> {
    account::authed(&app, |c| async move {
        c.shop_wishlist_put(&sku, notify_sale.unwrap_or(true)).await
    })
    .await
}

/// `DELETE /v1/shop/wishlist/{sku}`
#[tauri::command]
pub async fn shop_wishlist_delete(app: AppHandle, sku: String) -> Result<(), ApiError> {
    account::authed(&app, |c| async move { c.shop_wishlist_delete(&sku).await }).await
}

/// `GET /v1/shop/notices` now (also updates the badge; no toasts: the UI is looking).
#[tauri::command]
pub async fn shop_notices(app: AppHandle) -> Result<Value, ApiError> {
    let n = account::authed(&app, |c| async move {
        c.shop_notices().await.map(shop::Notices::normalized)
    })
    .await?;
    set_unseen(&app, n.unseen);
    Ok(serde_json::to_value(&n).expect("json"))
}

/// `POST /v1/shop/notices/seen {ids?}` → `{unseen}`; clears the badge.
#[tauri::command]
pub async fn shop_notices_seen(
    app: AppHandle,
    ids: Option<Vec<String>>,
) -> Result<Value, ApiError> {
    let v = account::authed(&app, |c| async move { c.shop_notices_seen(ids).await }).await?;
    set_unseen(&app, v["unseen"].as_u64().unwrap_or(0) as u32);
    Ok(v)
}

/// Ask the background poll to run now (after a purchase, on sign-in, when the Shop page opens).
#[tauri::command]
pub fn shop_notices_poll(app: AppHandle) {
    poll_soon(&app);
}

/// `POST /v1/shop/checkout {packSku, idemKey}`, then open the checkout page in the system browser (never a webview).
/// Answers `{paymentId, checkoutUrl, test, opened}`; the UI polls `shop_payment` for the result.
#[tauri::command]
pub async fn shop_checkout(
    app: AppHandle,
    pack_sku: String,
    idem_key: String,
) -> Result<Value, ApiError> {
    let base = account::client(&app)?.base().clone();
    let co = account::authed(&app, |c| async move {
        c.shop_checkout(&pack_sku, &idem_key).await
    })
    .await?;
    if !shop::checkout_url_ok(&co.checkout_url, &base, ALLOW_MOCK_CHECKOUT) {
        tracing::warn!(payment = %co.payment_id, "checkout URL refused (not https / not the API origin / mock in a public build)");
        return Err(ApiError::new(
            "payments_unavailable",
            if ALLOW_MOCK_CHECKOUT {
                "The payment page address is not allowed (it must be https or the account server itself)."
            } else {
                "Payments are not available in this launcher build."
            },
        ));
    }
    use tauri_plugin_opener::OpenerExt;
    let opened = app
        .opener()
        .open_url(&co.checkout_url, None::<&str>)
        .map_err(|e| tracing::warn!("opening the checkout page failed: {e}"))
        .is_ok();
    tracing::info!(payment = %co.payment_id, test = co.test, opened, "checkout started in the system browser");
    Ok(
        json!({"paymentId": co.payment_id, "checkoutUrl": co.checkout_url, "test": co.test, "opened": opened}),
    )
}

/// `GET /v1/shop/payments?page=`
#[tauri::command]
pub async fn shop_payments(app: AppHandle, page: Option<u32>) -> Result<Value, ApiError> {
    account::authed(
        &app,
        |c| async move { c.shop_payments(page.unwrap_or(1)).await },
    )
    .await
}

/// `GET /v1/shop/payments/{id}`
#[tauri::command]
pub async fn shop_payment(app: AppHandle, id: String) -> Result<Value, ApiError> {
    let r = account::authed(&app, |c| async move { c.shop_payment(&id).await }).await;
    if r.as_ref().is_ok_and(|p| p["state"] == "succeeded") {
        poll_soon(&app);
    }
    r
}

// ------------------------------------------------------------------ notices poll, badge, toasts

fn poll_soon(app: &AppHandle) {
    st(app).wake.notify_one();
}

fn window_visible(app: &AppHandle) -> bool {
    app.get_webview_window("main")
        .is_some_and(|w| w.is_visible().unwrap_or(false) && !w.is_minimized().unwrap_or(false))
}

/// The tray icon with an orange badge dot (top right), made from the window icon.
pub fn badge_icon(rgba: &[u8], w: u32, h: u32) -> Vec<u8> {
    let mut out = rgba.to_vec();
    let r = (w.min(h) as f32) * 0.24;
    let (cx, cy) = (w as f32 - r - 0.5, r + 0.5);
    for y in 0..h {
        for x in 0..w {
            let d = ((x as f32 + 0.5 - cx).powi(2) + (y as f32 + 0.5 - cy).powi(2)).sqrt();
            let i = ((y * w + x) * 4) as usize;
            if d <= r - 1.0 {
                out[i..i + 4].copy_from_slice(&[0xe8, 0x73, 0x1c, 0xff]); // --primary
            } else if d <= r + 0.6 {
                out[i..i + 4].copy_from_slice(&[0x0f, 0x10, 0x15, 0xff]); // --ink-0 ring
            }
        }
    }
    out
}

fn set_unseen(app: &AppHandle, n: u32) {
    let s = st(app);
    if s.unseen.swap(n, Ordering::SeqCst) == n && n != 0 {
        return;
    }
    let Some(tray) = app.tray_by_id("main") else {
        return;
    };
    let mut icons = s.tray_icons.lock().expect("tray icons lock");
    if icons.is_none()
        && let Some(i) = app.default_window_icon()
    {
        let plain = tauri::image::Image::new_owned(i.rgba().to_vec(), i.width(), i.height());
        let dot = tauri::image::Image::new_owned(
            badge_icon(i.rgba(), i.width(), i.height()),
            i.width(),
            i.height(),
        );
        *icons = Some((plain, dot));
    }
    if let Some((plain, dot)) = icons.as_ref() {
        let _ = tray.set_icon(Some(if n > 0 { dot.clone() } else { plain.clone() }));
    }
    let tip = match n {
        0 => "Atherion".to_string(),
        1 => "Atherion: 1 new in the Shop".to_string(),
        n => format!("Atherion: {n} new in the Shop"),
    };
    let _ = tray.set_tooltip(Some(tip));
}

#[derive(serde::Serialize, serde::Deserialize, Default)]
struct Toasted {
    account: String,
    ids: VecDeque<String>,
}

fn load_toasted(p: &Path, account: &str) -> Toasted {
    std::fs::read(p)
        .ok()
        .and_then(|b| serde_json::from_slice::<Toasted>(&b).ok())
        .filter(|t| t.account == account)
        .unwrap_or_else(|| Toasted {
            account: account.into(),
            ids: VecDeque::new(),
        })
}

/// Toast text for a notice (the API's own title/body win; else composed from the kind and the order's line names).
pub fn toast_text(n: &shop::Notice, names: &[String]) -> (String, String) {
    let what = if names.is_empty() {
        None
    } else if names.len() == 1 {
        Some(names[0].clone())
    } else {
        Some(format!("{} and {} more", names[0], names.len() - 1))
    };
    let (t, b) = match n.kind.as_str() {
        "delivered" => (
            "Shop order delivered",
            match &what {
                Some(w) => format!(
                    "{w} has arrived. Log in to find it in your collection, bags or mailbox."
                ),
                None => "Your order has arrived in game.".into(),
            },
        ),
        "gift" => (
            "You received a gift",
            match &what {
                Some(w) => format!("{w} is waiting for you in game."),
                None => "A gift is waiting for you in game.".into(),
            },
        ),
        "refund" => (
            "Refund processed",
            "The Donation Points are back in your wallet.".into(),
        ),
        "sale" => (
            "A wishlist item is on sale",
            match &what {
                Some(w) => format!("{w} is on sale now."),
                None => "Something on your wishlist is on sale now.".into(),
            },
        ),
        // Donation Points bought, granted by a GM or earned by voting (bb-api payments.rs, admin.rs, vote.rs)
        "balance" => (
            "Balance updated",
            "Your Donation Points balance changed. Your orders page shows the details.".into(),
        ),
        // "Preview in game" (bb-api wallet.rs): the worldserver shows the try-on at the next login
        "preview" => (
            "Preview queued",
            match &what {
                Some(w) => format!("{w} will show on your character the next time you log in."),
                None => "Your preview will show on your character the next time you log in.".into(),
            },
        ),
        _ => (
            "Atherion Shop",
            "Something changed in your shop account.".into(),
        ),
    };
    (
        n.title
            .clone()
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| t.into()),
        n.body.clone().filter(|s| !s.is_empty()).unwrap_or(b),
    )
}

async fn line_names(c: &ApiClient, n: &shop::Notice) -> Vec<String> {
    // bb-api names the offer in the notice itself (sale / gift / single-line orders)
    if n.order_id.is_none()
        && let Some(name) = n.name.as_deref().filter(|s| !s.is_empty())
    {
        return vec![name.to_string()];
    }
    if let Some(id) = n.order_id.as_deref()
        && let Ok(o) = c.shop_order(id).await
    {
        return o["lines"]
            .as_array()
            .map(|a| {
                a.iter()
                    .filter_map(|l| l["name"].as_str().map(str::to_string))
                    .collect()
            })
            .unwrap_or_default();
    }
    if let Some(sku) = n.sku.as_deref()
        && let Ok(o) = c.shop_offer(sku).await
        && let Some(name) = o["name"].as_str()
    {
        return vec![name.to_string()];
    }
    vec![]
}

fn toast(app: &AppHandle, title: &str, body: &str) {
    use tauri_plugin_notification::NotificationExt;
    if let Err(e) = app.notification().builder().title(title).body(body).show() {
        tracing::warn!("desktop notification failed: {e}");
    }
}

/// One poll: fetch notices, update the badge, emit `shop-notices`, toast new ones (once per id per account).
async fn poll_once(app: &AppHandle) {
    let Some(sess) = account::active_session(app) else {
        set_unseen(app, 0);
        return;
    };
    let n = match account::authed(app, |c| async move {
        c.shop_notices().await.map(shop::Notices::normalized)
    })
    .await
    {
        Ok(n) => n,
        Err(e) => {
            if e.code == "login_required" {
                set_unseen(app, 0);
            }
            tracing::debug!(code = %e.code, "shop notices poll failed");
            return;
        }
    };
    set_unseen(app, n.unseen);
    let _ = app.emit("shop-notices", &n);
    let file = st(app).notices_file.clone();
    let mut t = load_toasted(&file, &sess.account.name);
    let first_run = !file.exists();
    let fresh: Vec<&shop::Notice> = n
        .items
        .iter()
        .filter(|x| !x.is_seen())
        .filter(|x| shop::TOAST_KINDS.contains(&x.kind.as_str()))
        .filter(|x| !t.ids.contains(&x.id))
        .collect();
    if fresh.is_empty() {
        if first_run {
            let _ = bb_update::fsx::atomic_write(&file, &serde_json::to_vec(&t).expect("json"));
        }
        return;
    }
    let Ok(c) = account::client(app).map(|c| c.with_bearer(sess.session_token.clone())) else {
        return;
    };
    for x in fresh.iter().take(TOASTS_PER_POLL) {
        let names = line_names(&c, x).await;
        let (title, body) = toast_text(x, &names);
        toast(app, &title, &body);
    }
    if fresh.len() > TOASTS_PER_POLL {
        toast(
            app,
            "Atherion Shop",
            &format!(
                "{} more updates in the Shop.",
                fresh.len() - TOASTS_PER_POLL
            ),
        );
    }
    tracing::info!(
        toasts = fresh.len() as u64,
        unseen = n.unseen,
        "shop notices"
    );
    for x in fresh {
        t.ids.push_back(x.id.clone());
    }
    while t.ids.len() > TOASTED_KEEP {
        t.ids.pop_front();
    }
    if let Err(e) = bb_update::fsx::atomic_write(&file, &serde_json::to_vec(&t).expect("json")) {
        tracing::warn!("shop-notices.json not written: {e}");
    }
}

/// Background poll (spec §13.4): 60 s visible, 15 min hidden / tray; `shop_notices_poll` wakes it early.
pub fn start_poll(app: AppHandle) {
    tauri::async_runtime::spawn(async move {
        tokio::time::sleep(Duration::from_secs(8)).await;
        loop {
            poll_once(&app).await;
            let wait = if window_visible(&app) {
                POLL_VISIBLE
            } else {
                POLL_HIDDEN
            };
            let s = st(&app);
            let _ = tokio::time::timeout(wait, s.wake.notified()).await;
            // a burst of wake-ups (purchase + payment poll) is one fetch
            tokio::time::sleep(Duration::from_millis(400)).await;
        }
    });
}

// ------------------------------------------------------------------ product art (D-032, from the player's client)

/// `Interface\Icons` file name → served name `shopicon-<lowercase, [a-z0-9-]>`.
pub fn icon_name(icon: &str) -> Option<String> {
    let ok = (1..=64).contains(&icon.len())
        && icon
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'-' | b' '));
    ok.then(|| format!("shopicon-{}", slugify(icon)))
}

/// Client texture path (`Interface\…`, no `..`) → served name `shopart-<file stem>`.
pub fn art_name(path: &str) -> Option<String> {
    let p = path.replace('/', "\\");
    let ok = (10..=200).contains(&p.len())
        && p.to_ascii_lowercase().starts_with("interface\\")
        && !p.contains("..")
        && p.bytes()
            .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'-' | b' ' | b'\\' | b'.'));
    if !ok {
        return None;
    }
    let file = p.rsplit('\\').next()?;
    let stem = file
        .strip_suffix(".blp")
        .or(file.strip_suffix(".BLP"))
        .unwrap_or(file);
    Some(format!("shopart-{}", slugify(stem)))
}

fn slugify(s: &str) -> String {
    let mut out = String::new();
    for c in s.chars() {
        let c = c.to_ascii_lowercase();
        if c.is_ascii_alphanumeric() {
            out.push(c);
        } else if !out.ends_with('-') {
            out.push('-');
        }
    }
    out.trim_matches('-').chars().take(80).collect()
}

/// Extract the given item icons / collection art from the player's client into `shop-art` (background; emits
/// `client-art` when done so the UI retries its images). Names already there or known missing are skipped; the
/// folder is rebuilt with the union (the extractor swaps whole folders).
#[tauri::command]
pub fn shop_art_ensure(app: AppHandle, icons: Vec<String>, art: Option<Vec<String>>) -> Value {
    let s = st(&app);
    let mut wanted: Vec<bb_client::clientart::Entry> = vec![];
    let have: HashSet<String> = std::fs::read_dir(&s.art_dir)
        .map(|rd| {
            rd.flatten()
                .filter_map(|e| {
                    e.file_name()
                        .to_str()
                        .and_then(|n| n.strip_suffix(".png"))
                        .map(str::to_string)
                })
                .collect()
        })
        .unwrap_or_default();
    let missing = s.art_missing.lock().expect("missing lock").clone();
    let mut add = |mpq: String, out: String| {
        if !wanted.iter().any(|e| e.out == out) {
            wanted.push(bb_client::clientart::Entry {
                mpq,
                out,
                use_: "shop product art (P20)".into(),
                crop: None,
                trim: false,
                sm: None,
                stitch: None,
                tile: 256,
            });
        }
    };
    for i in icons.iter().take(400) {
        if let Some(n) = icon_name(i) {
            add(format!("Interface\\Icons\\{i}.blp"), n);
        }
    }
    for a in art.unwrap_or_default().iter().take(200) {
        if let Some(n) = art_name(a) {
            let p = a.replace('/', "\\");
            let p = if p.to_ascii_lowercase().ends_with(".blp") {
                p
            } else {
                format!("{p}.blp")
            };
            add(p, n);
        }
    }
    let new = wanted
        .iter()
        .filter(|e| !have.contains(&e.out) && !missing.contains(&e.out))
        .count();
    if new == 0 {
        return json!({"queued": 0, "running": s.art_running.load(Ordering::SeqCst)});
    }
    // keep what is there: re-list every existing name from the old manifest (sources are recorded there)
    if let Ok(b) = std::fs::read(s.art_dir.join("manifest.json"))
        && let Ok(m) = serde_json::from_slice::<Value>(&b)
        && let Some(files) = m["files"].as_object()
    {
        for (name, f) in files {
            if let Some(src) = f["source"].as_str()
                && !wanted.iter().any(|e| &e.out == name)
            {
                wanted.push(bb_client::clientart::Entry {
                    mpq: src.to_string(),
                    out: name.clone(),
                    use_: "shop product art (P20)".into(),
                    crop: None,
                    trim: false,
                    sm: None,
                    stitch: None,
                    tile: 256,
                });
            }
        }
    }
    if s.art_running.swap(true, Ordering::SeqCst) {
        return json!({"queued": 0, "running": true});
    }
    let Some(client) = crate::art::source_profile(&app) else {
        s.art_running.store(false, Ordering::SeqCst);
        return json!({"queued": 0, "running": false, "error": "no_profile"});
    };
    let Some(exe) = bb_client::foreign::find_mpqcli(
        app.state::<crate::engine::Shell>().launcher_dir.as_deref(),
    ) else {
        s.art_running.store(false, Ordering::SeqCst);
        return json!({"queued": 0, "running": false, "error": "no_mpqcli"});
    };
    let app2 = app.clone();
    std::thread::spawn(move || {
        let s = app2.state::<ShopState>();
        let src = bb_client::clientart::MpqCliSource { exe: exe.exe };
        match bb_client::clientart::extract(&client, &src, &wanted, &s.art_dir, &|_, _| {}) {
            Ok(rep) => {
                tracing::info!(
                    written = rep.written as u64,
                    missing = rep.missing.len() as u64,
                    "shop art extracted"
                );
                let mut m = s.art_missing.lock().expect("missing lock");
                for e in &wanted {
                    if rep.missing.contains(&e.mpq) {
                        m.insert(e.out.clone());
                    }
                }
            }
            Err(e) => tracing::warn!(error = %e, "shop art extraction failed"),
        }
        s.art_running.store(false, Ordering::SeqCst);
        let _ = app2.emit("client-art", crate::art::client_art_status(app2.clone()));
    });
    json!({"queued": new, "running": true})
}

/// Sign-in / sign-out / account switch: the badge belongs to the old account until the next poll, so clear it and
/// poll now.
pub fn session_changed(app: &AppHandle) {
    if app.try_state::<ShopState>().is_some() {
        set_unseen(app, 0);
        poll_soon(app);
    }
}

/// Forget the "missing" memory (after a client update / re-extract).
pub fn art_reset(app: &AppHandle) {
    st(app).art_missing.lock().expect("missing lock").clear();
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn art_names() {
        assert_eq!(
            icon_name("INV_Misc_Bag_10").as_deref(),
            Some("shopicon-inv-misc-bag-10")
        );
        assert_eq!(
            icon_name("Ability_Mount_Spectraltiger").as_deref(),
            Some("shopicon-ability-mount-spectraltiger")
        );
        assert!(
            icon_name("..\\..\\x").is_none()
                && icon_name("").is_none()
                && icon_name("a/b").is_none()
        );
        assert_eq!(
            art_name(
                "Interface\\AddOns\\AwAddons\\Textures\\Collections\\SpectralTiger-IngameCollection"
            )
            .as_deref(),
            Some("shopart-spectraltiger-ingamecollection")
        );
        assert_eq!(
            art_name("Interface/AddOns/AwAddons/Textures/Collections/X_Y.blp").as_deref(),
            Some("shopart-x-y")
        );
        assert!(art_name("Interface\\..\\..\\Windows\\x").is_none());
        assert!(art_name("C:\\Windows\\x.blp").is_none());
        for n in [
            icon_name("INV_Misc_Bag_10").unwrap(),
            art_name("Interface\\Icons\\A b").unwrap(),
        ] {
            assert!(
                bb_client::clientart::name_ok(&n),
                "{n} must be servable by art.rs"
            );
        }
    }

    #[test]
    fn badge_draws_a_dot_top_right_only() {
        let (w, h) = (32u32, 32u32);
        let src = vec![0x40u8; (w * h * 4) as usize];
        let out = badge_icon(&src, w, h);
        let px = |x: u32, y: u32| &out[((y * w + x) * 4) as usize..((y * w + x) * 4 + 4) as usize];
        assert_eq!(px(24, 7), [0xe8, 0x73, 0x1c, 0xff], "dot centre");
        assert_eq!(px(3, 28), [0x40, 0x40, 0x40, 0x40], "rest untouched");
    }

    #[test]
    fn toast_texts() {
        let n = |kind: &str| shop::Notice {
            id: "1".into(),
            kind: kind.into(),
            ..Default::default()
        };
        let (t, b) = toast_text(&n("delivered"), &["Swift Spectral Tiger".into()]);
        assert_eq!(t, "Shop order delivered");
        assert!(b.starts_with("Swift Spectral Tiger has arrived"));
        let (_, b) = toast_text(&n("gift"), &["A".into(), "B".into(), "C".into()]);
        assert!(b.starts_with("A and 2 more"));
        let mut own = n("sale");
        own.title = Some("Winter Veil sale".into());
        assert_eq!(toast_text(&own, &[]).0, "Winter Veil sale");
        assert_eq!(toast_text(&n("balance"), &[]).0, "Balance updated");
        assert!(
            toast_text(&n("preview"), &["Swift Spectral Tiger".into()])
                .1
                .starts_with("Swift Spectral Tiger will show")
        );
    }

    #[test]
    fn catalog_cache_round_trip_and_trim() {
        let d = tempfile::tempdir().unwrap();
        let q = CatalogQuery {
            cat: Some("mounts".into()),
            ..Default::default()
        };
        let key = cache_key(&q.to_query().unwrap());
        assert_eq!(key, cache_key(&q.to_query().unwrap()), "stable");
        assert_ne!(key, cache_key(&CatalogQuery::default().to_query().unwrap()));
        cache_put(d.path(), &key, &json!({"offers": [{"sku": "a"}]}));
        let v = cache_get(d.path(), &key).unwrap();
        assert_eq!(
            (v["offline"].as_bool(), v["offers"][0]["sku"].as_str()),
            (Some(true), Some("a"))
        );
        assert!(v["cachedAt"].is_string());
        for i in 0..(CACHE_KEEP + 5) {
            cache_put(d.path(), &format!("catalog-{i:04}.json"), &json!({}));
        }
        let n = std::fs::read_dir(d.path()).unwrap().count();
        assert!(n <= CACHE_KEEP, "{n} files kept");
    }

    #[test]
    fn toasted_ids_are_per_account() {
        let d = tempfile::tempdir().unwrap();
        let p = d.path().join("shop-notices.json");
        let t = Toasted {
            account: "THORGRIM".into(),
            ids: ["5".to_string()].into(),
        };
        std::fs::write(&p, serde_json::to_vec(&t).unwrap()).unwrap();
        assert_eq!(load_toasted(&p, "THORGRIM").ids.len(), 1);
        assert!(
            load_toasted(&p, "HILDEGARD").ids.is_empty(),
            "another account starts fresh"
        );
    }
}
