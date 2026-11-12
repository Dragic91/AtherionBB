//! Catalog (spec §6, §11): one in-memory snapshot of `{world}.shop_category/shop_offer/shop_bundle_line/shop_price_rule`
//! joined with `item_template` (name, quality, display id) and the server DBC icon, reloaded every
//! `shop.catalog_cache_secs`. Every price shown anywhere comes from here (server-authoritative, §4.1); the order
//! transaction re-reads the same rows inside its own transaction (§8.1 step 2).

use super::pricing::{self, Rule, Scope};
use super::{err, require_enabled, OptAuth};
use crate::db::RowExt;
use crate::error::{ApiError, ApiResult};
use crate::extract::ClientIp;
use crate::security::{iso, now, sha256_hex};
use crate::AppState;
use axum::extract::{Path, Query, State};
use axum::http::{header, HeaderMap, HeaderValue, StatusCode};
use axum::response::{IntoResponse, Response};
use axum::Json;
use serde::Deserialize;
use serde_json::{json, Value};
use std::collections::{HashMap, HashSet};
use std::sync::Arc;
use std::time::Instant;

#[derive(Debug, Clone)]
pub struct Category {
    pub id: i64,
    pub parent: Option<i64>,
    pub slug: String,
    pub name: String,
    pub icon: Option<String>,
    pub sort: i64,
    pub visible: bool,
}

#[derive(Debug, Clone)]
pub struct Offer {
    pub sku: String,
    pub kind: String,
    pub category_id: i64,
    pub item_id: Option<i64>,
    pub item_count: i64,
    pub service: Option<String>,
    pub power_class: String,
    pub origin: String,
    pub price_dp: Option<i64>,
    pub price_vp: Option<i64>,
    pub flags: HashSet<String>,
    pub available_from: Option<i64>,
    pub available_to: Option<i64>,
    pub max_per_account: Option<i64>,
    pub evidence: String,
    pub sort: i64,
    pub updated_at: i64,
    pub name: String,
    pub quality: i64,
    pub display_id: i64,
    pub icon: Option<String>,
    pub item_class: i64,
    pub item_subclass: i64,
    pub allowable_class: i64,
    pub item_level: i64,
    pub required_level: i64,
    pub lines: Vec<String>,
}

impl Offer {
    pub fn flag(&self, f: &str) -> bool {
        self.flags.contains(f)
    }
    /// Sold for DP at all (P20-D1: never `power`; `progression` not for DP, OWNER-DECISIONS P20-Q1).
    pub fn dp_sellable(&self) -> bool {
        self.price_dp.is_some() && !matches!(self.power_class.as_str(), "power" | "progression")
    }
    pub fn vp_sellable(&self) -> bool {
        self.price_vp.is_some() && self.power_class != "power"
    }
    pub fn in_window(&self, t: i64) -> bool {
        self.available_from.is_none_or(|f| f <= t) && self.available_to.is_none_or(|e| t < e)
    }
    /// Collection unlock (owned once per account).
    pub fn is_collection(&self) -> bool {
        self.kind == "vanity"
    }
}

pub struct Catalog {
    pub content_hash: String,
    pub categories: Vec<Category>,
    pub offers: Vec<Offer>,
    pub idx: HashMap<String, usize>,
    pub rules: Vec<Rule>,
    pub loaded: Instant,
}

/// Price of an offer for a buyer right now.
#[derive(Debug, Clone, Default)]
pub struct Price {
    pub list: Option<i64>,
    pub sale: Option<i64>,
    pub sale_ends: Option<i64>,
    pub sale_label: Option<String>,
    /// Bundle price after the owned-lines reduction (None = not a bundle / nothing owned).
    pub bundle: Option<i64>,
    pub owned_lines: Vec<String>,
    /// Final DP price (None = not sold for DP, or a bundle whose lines are all owned).
    pub dp: Option<i64>,
    pub vp: Option<i64>,
}

impl Catalog {
    pub fn offer(&self, sku: &str) -> Option<&Offer> {
        self.idx.get(sku).map(|&i| &self.offers[i])
    }

    pub fn category(&self, id: i64) -> Option<&Category> {
        self.categories.iter().find(|c| c.id == id)
    }

    /// The category and its ancestors (rules for a parent category apply to children).
    pub fn lineage(&self, id: i64) -> (Vec<&str>, Vec<i64>) {
        let (mut slugs, mut ids) = (vec![], vec![]);
        let mut cur = Some(id);
        for _ in 0..8 {
            let Some(c) = cur.and_then(|i| self.category(i)) else { break };
            slugs.push(c.slug.as_str());
            ids.push(c.id);
            cur = c.parent;
        }
        (slugs, ids)
    }

    pub fn category_visible(&self, id: i64) -> bool {
        let mut cur = Some(id);
        for _ in 0..8 {
            match cur.and_then(|i| self.category(i)) {
                Some(c) if !c.visible => return false,
                Some(c) => cur = c.parent,
                None => return cur.is_none(),
            }
        }
        true
    }

    /// Listed in the catalog (not hidden, in its window, category visible, sold for DP or VP).
    pub fn listed(&self, o: &Offer, t: i64) -> bool {
        o.kind != "points" && !o.flag("hidden") && o.in_window(t) && self.category_visible(o.category_id) && (o.dp_sellable() || o.vp_sellable())
    }

    pub fn active_rules_digest(&self, t: i64) -> String {
        self.rules.iter().filter(|r| r.active(t)).map(|r| r.id.to_string()).collect::<Vec<_>>().join(",")
    }

    pub fn version(&self, t: i64) -> String {
        sha256_hex(format!("{}|{}", self.content_hash, self.active_rules_digest(t)).as_bytes())[..16].to_string()
    }

    /// Sale + bundle reduction for a buyer that owns `owned` collection item ids.
    pub fn price(&self, o: &Offer, t: i64, owned: &HashSet<i64>, cfg: &crate::config::ShopCfg) -> Price {
        let mut p = Price {
            list: o.price_dp.filter(|_| o.dp_sellable()),
            vp: o.price_vp.filter(|_| o.vp_sellable()),
            ..Price::default()
        };
        let Some(list) = p.list else { return p };
        let (slugs, ids) = self.lineage(o.category_id);
        if let Some((price, ri)) = pricing::best_sale(list, &o.sku, &slugs, &ids, &self.rules, t) {
            p.sale = Some(price);
            p.sale_ends = Some(self.rules[ri].ends_at);
            p.sale_label = self.rules[ri].label.clone();
        }
        let base = p.sale.unwrap_or(list);
        p.dp = Some(base);
        if o.kind == "bundle" && !o.lines.is_empty() {
            let mut owned_prices = vec![];
            for l in &o.lines {
                if let Some(lo) = self.offer(l) {
                    if lo.is_collection() && lo.item_id.is_some_and(|i| owned.contains(&i)) {
                        owned_prices.push(lo.price_dp.unwrap_or(0));
                        p.owned_lines.push(l.clone());
                    }
                }
            }
            if !owned_prices.is_empty() {
                let b = pricing::bundle_price(base, &owned_prices, o.lines.len(), cfg.bundle_owned_discount, cfg.bundle_min_price_pct);
                p.bundle = b;
                p.dp = b;
            }
        }
        p
    }
}

fn opt_ts(r: &sqlx::mysql::MySqlRow, c: &str) -> Option<i64> {
    r.oi(c)
}

/// Load a fresh snapshot (also used by the order transaction's caller to resolve names/icons).
pub async fn load(st: &AppState) -> ApiResult<Catalog> {
    let p = &st.db.pool;
    let cats = sqlx::query(
        &st.db
            .sql("SELECT id, parent_id, slug, name, icon_path, sort, visible FROM {world}.shop_category ORDER BY sort, id"),
    )
    .fetch_all(p)
    .await?;
    let categories: Vec<Category> = cats
        .iter()
        .map(|r| Category {
            id: r.i("id"),
            parent: r.oi("parent_id"),
            slug: r.s("slug"),
            name: r.s("name"),
            icon: r.os("icon_path"),
            sort: r.i("sort"),
            visible: r.i("visible") != 0,
        })
        .collect();
    let rows = sqlx::query(&st.db.sql(
        "SELECT o.sku, o.kind, o.category_id, o.item_id, o.item_count, o.service, o.power_class, o.origin, o.price_dp, o.price_vp, o.flags, \
         CAST(UNIX_TIMESTAMP(o.available_from) AS SIGNED) AS af, CAST(UNIX_TIMESTAMP(o.available_to) AS SIGNED) AS at, o.max_per_account, o.evidence, \
         o.sort, CAST(UNIX_TIMESTAMP(o.updated_at) AS SIGNED) AS upd, o.name AS oname, \
         it.name AS iname, it.Quality AS quality, it.displayid, it.class AS iclass, it.subclass AS isub, it.AllowableClass AS aclass, it.ItemLevel AS ilvl, it.RequiredLevel AS rlvl \
         FROM {world}.shop_offer o LEFT JOIN {world}.item_template it ON it.entry = o.item_id ORDER BY o.sort, o.sku",
    ))
    .fetch_all(p)
    .await?;
    let lines = sqlx::query(&st.db.sql("SELECT bundle_sku, line_sku FROM {world}.shop_bundle_line ORDER BY bundle_sku, line_sku"))
        .fetch_all(p)
        .await?;
    let mut bl: HashMap<String, Vec<String>> = HashMap::new();
    for r in &lines {
        bl.entry(r.s("bundle_sku")).or_default().push(r.s("line_sku"));
    }
    let dbc = st.dbc();
    let mut hash_src = String::new();
    let offers: Vec<Offer> = rows
        .iter()
        .map(|r| {
            let sku = r.s("sku");
            let display_id = r.i("displayid");
            let name = r.os("oname").filter(|n| !n.is_empty()).or_else(|| r.os("iname")).unwrap_or_else(|| sku.clone());
            hash_src.push_str(&format!("{sku}:{}:{}:{}:{};", r.i("upd"), r.oi("price_dp").unwrap_or(-1), r.s("flags"), name));
            Offer {
                kind: r.s("kind"),
                category_id: r.i("category_id"),
                item_id: r.oi("item_id"),
                item_count: r.oi("item_count").unwrap_or(1).max(1),
                service: r.os("service"),
                power_class: r.os("power_class").unwrap_or_else(|| "power".into()),
                origin: r.os("origin").unwrap_or_else(|| "ascension-custom".into()),
                price_dp: r.oi("price_dp"),
                price_vp: r.oi("price_vp"),
                flags: r.s("flags").split(',').filter(|f| !f.is_empty()).map(String::from).collect(),
                available_from: opt_ts(r, "af"),
                available_to: opt_ts(r, "at"),
                max_per_account: r.oi("max_per_account"),
                evidence: r.s("evidence"),
                sort: r.i("sort"),
                updated_at: r.i("upd"),
                name,
                quality: r.oi("quality").unwrap_or(1),
                display_id,
                icon: dbc.item_icon(display_id).map(String::from),
                item_class: r.i("iclass"),
                item_subclass: r.i("isub"),
                allowable_class: r.oi("aclass").unwrap_or(-1),
                item_level: r.i("ilvl"),
                required_level: r.i("rlvl"),
                lines: bl.remove(&sku).unwrap_or_default(),
                sku,
            }
        })
        .collect();
    let rule_rows = sqlx::query(&st.db.sql(
        "SELECT id, scope, ref, pct, price_dp, CAST(UNIX_TIMESTAMP(starts_at) AS SIGNED) AS s, CAST(UNIX_TIMESTAMP(ends_at) AS SIGNED) AS e, label \
         FROM {world}.shop_price_rule WHERE ends_at > UTC_TIMESTAMP() - INTERVAL 1 DAY ORDER BY id",
    ))
    .fetch_all(p)
    .await?;
    let rules: Vec<Rule> = rule_rows
        .iter()
        .filter_map(|r| {
            let scope = match r.s("scope").as_str() {
                "offer" => Scope::Offer,
                "category" => Scope::Category,
                "all" => Scope::All,
                _ => return None,
            };
            Some(Rule {
                id: r.i("id"),
                scope,
                reference: r.os("ref"),
                pct: r.oi("pct"),
                price_dp: r.oi("price_dp"),
                starts_at: r.i("s"),
                ends_at: r.i("e"),
                label: r.os("label"),
            })
        })
        .collect();
    for r in &rules {
        hash_src.push_str(&format!("r{}:{}:{}:{:?}:{:?};", r.id, r.starts_at, r.ends_at, r.pct, r.price_dp));
    }
    for c in &categories {
        hash_src.push_str(&format!("c{}:{}:{}:{};", c.id, c.slug, c.name, c.visible));
    }
    let idx = offers.iter().enumerate().map(|(i, o)| (o.sku.clone(), i)).collect();
    Ok(Catalog {
        content_hash: sha256_hex(hash_src.as_bytes()),
        categories,
        offers,
        idx,
        rules,
        loaded: Instant::now(),
    })
}

/// Cached snapshot (reloaded after shop.catalog_cache_secs).
pub async fn snapshot(st: &AppState) -> ApiResult<Arc<Catalog>> {
    let mut g = st.shop.catalog.lock().await;
    if let Some(c) = g.as_ref() {
        if c.loaded.elapsed().as_secs() < st.cfg.shop.catalog_cache_secs.max(1) {
            return Ok(c.clone());
        }
    }
    let c = Arc::new(load(st).await?);
    *g = Some(c.clone());
    Ok(c)
}

/// Drop the cache (admin price/visibility changes, tests).
pub async fn invalidate(st: &AppState) {
    *st.shop.catalog.lock().await = None;
}

/// What a signed-in caller adds to the catalog: owned collection items and wishlist.
#[derive(Default)]
pub struct Viewer {
    pub signed_in: bool,
    pub owned: HashSet<i64>,
    pub wishlist: HashMap<String, bool>,
}

pub async fn owned_items(st: &AppState, account_id: u32) -> ApiResult<HashSet<i64>> {
    Ok(sqlx::query(&st.db.sql("SELECT item_id FROM {chars}.account_vanity_collection WHERE account_id = ?"))
        .bind(account_id)
        .fetch_all(&st.db.pool)
        .await?
        .iter()
        .map(|r| r.i("item_id"))
        .collect())
}

pub async fn viewer(st: &AppState, account_id: Option<u32>) -> ApiResult<Viewer> {
    let Some(a) = account_id else { return Ok(Viewer::default()) };
    let wl = sqlx::query(&st.db.sql("SELECT sku, notify_sale FROM {auth}.shop_wishlist WHERE account_id = ?"))
        .bind(a)
        .fetch_all(&st.db.pool)
        .await?;
    Ok(Viewer {
        signed_in: true,
        owned: owned_items(st, a).await?,
        wishlist: wl.iter().map(|r| (r.s("sku"), r.i("notify_sale") != 0)).collect(),
    })
}

/// Public JSON of one offer (the same shape for website, launcher and the admin page).
pub fn offer_json(c: &Catalog, o: &Offer, t: i64, v: &Viewer, cfg: &crate::config::ShopCfg) -> Value {
    let p = c.price(o, t, &v.owned, cfg);
    let cat = c.category(o.category_id);
    let owned = o.is_collection() && o.item_id.is_some_and(|i| v.owned.contains(&i));
    let discount = match (p.list, p.sale) {
        (Some(l), Some(s)) if l > 0 => Some(((l - s) * 100 + l / 2) / l),
        _ => None,
    };
    let all_owned = o.kind == "bundle" && !o.lines.is_empty() && p.owned_lines.len() >= o.lines.len();
    json!({
        "sku": o.sku,
        "kind": o.kind,
        "name": o.name,
        "quality": o.quality,
        "itemId": o.item_id,
        "itemCount": o.item_count,
        "icon": o.icon,
        "category": cat.map(|c| c.slug.clone()),
        "categoryId": o.category_id,
        "categorySlug": cat.map(|c| c.slug.clone()),
        "categoryName": cat.map(|c| c.name.clone()),
        "service": o.service,
        "powerClass": o.power_class,
        "origin": o.origin,
        // priceDp = what this buyer pays now (sale and bundle reduction applied); listPriceDp = the struck-through list price
        "priceDp": p.dp,
        "listPriceDp": p.list,
        "priceVp": p.vp,
        "sale": p.sale.map(|_| json!({"label": p.sale_label, "pct": discount, "endsAt": p.sale_ends.map(iso)})),
        "salePriceDp": p.sale,
        "saleEndsAt": p.sale_ends.map(iso),
        "saleLabel": p.sale_label,
        "discountPct": discount,
        "bundlePriceDp": p.bundle,
        "ownedLines": p.owned_lines,
        "finalPriceDp": p.dp,
        "lineCount": o.lines.len(),
        "availableTo": o.available_to.map(iso),
        "maxPerAccount": o.max_per_account,
        "allowableClass": o.allowable_class,
        "flags": o.flags.iter().collect::<std::collections::BTreeSet<_>>(),
        "traits": {
            "giftable": o.flag("gift_ok"),
            "refundable": o.flag("refund_ok"),
            "accountUnlock": o.flag("account_unlock") || o.is_collection(),
            "deliverToBags": o.flag("deliver_to_bags"),
            "new": o.flag("new"),
            "featured": o.flag("featured"),
            "limited": o.flag("limited") || o.available_to.is_some(),
        },
        "owned": v.signed_in.then_some(owned || all_owned),
        "wishlisted": v.signed_in.then(|| v.wishlist.contains_key(&o.sku)),
        "purchasable": !(owned || all_owned) && (p.dp.is_some() || p.vp.is_some()),
        "lockedReason": if owned { Some("owned") } else if all_owned { Some("bundle_owned") } else if p.dp.is_none() && p.vp.is_none() { Some("power") } else { None },
        "availableFrom": o.available_from.map(iso),
    })
}

#[derive(Deserialize, Default)]
#[serde(default, rename_all = "camelCase")]
pub struct CatalogQuery {
    cat: Option<String>,
    q: Option<String>,
    owned: Option<String>,
    sort: Option<String>,
    page: Option<u32>,
    page_size: Option<u32>,
    new: Option<String>,
    sale: Option<String>,
    origin: Option<String>,
    kind: Option<String>,
    min_dp: Option<i64>,
    max_dp: Option<i64>,
    cls: Option<i64>,
    giftable: Option<String>,
    wishlist: Option<String>,
    skus: Option<String>,
    /// aliases used by the launcher client (spec §11 CHANGED (launcher)): min/max DP, owned=1|0
    min: Option<i64>,
    max: Option<i64>,
}

fn yes(v: &Option<String>) -> bool {
    v.as_deref().is_some_and(|s| matches!(s, "1" | "true" | "yes"))
}

fn read_limit(st: &AppState, ip: std::net::IpAddr) -> ApiResult<()> {
    super::limit(st, &format!("shop-read:{}", crate::security::ip_prefix(ip)), st.cfg.shop.limits.reads_per_min, 60)
}

/// Category slugs below (and including) `slug`.
fn subtree(c: &Catalog, slug: &str) -> HashSet<i64> {
    let Some(root) = c.categories.iter().find(|x| x.slug == slug) else {
        return HashSet::new();
    };
    let mut out: HashSet<i64> = [root.id].into();
    loop {
        let before = out.len();
        for x in &c.categories {
            if x.parent.is_some_and(|p| out.contains(&p)) {
                out.insert(x.id);
            }
        }
        if out.len() == before {
            return out;
        }
    }
}

fn norm(s: &str) -> String {
    s.to_lowercase().chars().filter(|c| c.is_alphanumeric() || c.is_whitespace()).collect()
}

/// GET /v1/shop/catalog
pub async fn list(State(st): State<AppState>, ClientIp(ip): ClientIp, OptAuth(s): OptAuth, headers: HeaderMap, Query(q): Query<CatalogQuery>) -> ApiResult<Response> {
    require_enabled(&st)?;
    read_limit(&st, ip)?;
    let c = snapshot(&st).await?;
    let t = now();
    let version = c.version(t);
    if s.is_none() {
        if let Some(inm) = headers.get(header::IF_NONE_MATCH).and_then(|v| v.to_str().ok()) {
            if inm.trim_matches('"') == version || inm.trim_start_matches("W/").trim_matches('"') == version {
                let mut r = StatusCode::NOT_MODIFIED.into_response();
                set_cache(&mut r, &version, true);
                return Ok(r);
            }
        }
    }
    let v = viewer(&st, s.as_ref().map(|s| s.account_id)).await?;
    let mut q = q;
    q.min_dp = q.min_dp.or(q.min);
    q.max_dp = q.max_dp.or(q.max);
    q.owned = match q.owned.as_deref() {
        Some("1") => Some("owned".into()),
        Some("0") => Some("unowned".into()),
        _ => q.owned,
    };
    let cats = q.cat.as_deref().filter(|x| !x.is_empty() && *x != "all").map(|x| subtree(&c, x));
    let needle = q.q.as_deref().map(norm).filter(|x| x.trim().len() >= 2);
    let skus: Option<HashSet<&str>> = q.skus.as_deref().map(|x| x.split(',').take(60).collect());
    let mut rows: Vec<(&Offer, Value)> = c
        .offers
        .iter()
        .filter(|o| c.listed(o, t))
        .filter(|o| cats.as_ref().is_none_or(|set| set.contains(&o.category_id)))
        .filter(|o| skus.as_ref().is_none_or(|set| set.contains(o.sku.as_str())))
        .filter(|o| needle.as_ref().is_none_or(|n| n.split_whitespace().all(|w| norm(&o.name).contains(w))))
        .filter(|o| q.origin.as_deref().is_none_or(|x| x.is_empty() || x == o.origin))
        .filter(|o| q.kind.as_deref().is_none_or(|x| x.is_empty() || x == o.kind))
        .filter(|o| !yes(&q.new) || o.flag("new"))
        .filter(|o| !yes(&q.giftable) || o.flag("gift_ok"))
        .filter(|o| !yes(&q.wishlist) || v.wishlist.contains_key(&o.sku))
        .filter(|o| {
            q.cls
                .is_none_or(|cl| (1..=11).contains(&cl) && (o.allowable_class == -1 || o.allowable_class & (1 << (cl - 1)) != 0))
        })
        .map(|o| (o, offer_json(&c, o, t, &v, &st.cfg.shop)))
        .filter(|(_, j)| !yes(&q.sale) || !j["salePriceDp"].is_null())
        .filter(|(_, j)| match q.owned.as_deref() {
            Some("owned") => j["owned"] == json!(true),
            Some("unowned") => j["owned"] != json!(true),
            _ => true,
        })
        .filter(|(_, j)| q.min_dp.is_none_or(|m| j["finalPriceDp"].as_i64().is_some_and(|p| p >= m)))
        .filter(|(_, j)| q.max_dp.is_none_or(|m| j["finalPriceDp"].as_i64().is_some_and(|p| p <= m)))
        .collect();
    let price = |j: &Value| j["finalPriceDp"].as_i64().unwrap_or(i64::MAX);
    match q.sort.as_deref().unwrap_or("featured") {
        "newest" => rows.sort_by(|a, b| {
            b.0.flag("new")
                .cmp(&a.0.flag("new"))
                .then(b.0.updated_at.cmp(&a.0.updated_at))
                .then(a.0.name.cmp(&b.0.name))
        }),
        "price_asc" => rows.sort_by(|a, b| price(&a.1).cmp(&price(&b.1)).then(a.0.name.cmp(&b.0.name))),
        "price_desc" => rows.sort_by(|a, b| price(&b.1).cmp(&price(&a.1)).then(a.0.name.cmp(&b.0.name))),
        "name" => rows.sort_by_key(|a| a.0.name.to_lowercase()),
        "discount" => rows.sort_by(|a, b| {
            b.1["discountPct"]
                .as_i64()
                .unwrap_or(0)
                .cmp(&a.1["discountPct"].as_i64().unwrap_or(0))
                .then(a.0.sort.cmp(&b.0.sort))
        }),
        _ => rows.sort_by(|a, b| b.0.flag("featured").cmp(&a.0.flag("featured")).then(a.0.sort.cmp(&b.0.sort)).then(a.0.name.cmp(&b.0.name))),
    }
    let page_size = q.page_size.unwrap_or(24).clamp(1, 60) as usize;
    let page = q.page.unwrap_or(1).clamp(1, 1000) as usize;
    let total = rows.len();
    let offers: Vec<Value> = rows.into_iter().skip((page - 1) * page_size).take(page_size).map(|(_, j)| j).collect();
    let mut counts: HashMap<i64, usize> = HashMap::new();
    for o in c.offers.iter().filter(|o| c.listed(o, t)) {
        for id in c.lineage(o.category_id).1 {
            *counts.entry(id).or_default() += 1;
        }
    }
    let categories: Vec<Value> = c
        .categories
        .iter()
        .filter(|x| c.category_visible(x.id))
        .map(|x| {
            json!({"id": x.id, "slug": x.slug, "name": x.name, "icon": x.icon, "parent": x.parent.and_then(|p| c.category(p)).map(|p| p.slug.clone()), "parentId": x.parent, "sort": x.sort, "count": counts.get(&x.id).copied().unwrap_or(0)})
        })
        .collect();
    let body = json!({
        "catalogVersion": version, "now": iso(t), "total": total, "page": page, "pageSize": page_size,
        "hasMore": page * page_size < total, "offers": offers, "categories": categories,
    });
    let mut r = Json(body).into_response();
    set_cache(&mut r, &version, s.is_none());
    Ok(r)
}

fn set_cache(r: &mut Response, version: &str, public: bool) {
    let h = r.headers_mut();
    if let Ok(v) = HeaderValue::from_str(&format!("\"{version}\"")) {
        h.insert(header::ETAG, v);
    }
    h.insert(
        header::CACHE_CONTROL,
        HeaderValue::from_static(if public { "public, max-age=60" } else { "private, no-store" }),
    );
    h.insert(header::VARY, HeaderValue::from_static("Cookie, Authorization"));
}

/// GET /v1/shop/offers/{sku}
pub async fn detail(State(st): State<AppState>, ClientIp(ip): ClientIp, OptAuth(s): OptAuth, Path(sku): Path<String>) -> ApiResult<Response> {
    require_enabled(&st)?;
    read_limit(&st, ip)?;
    let c = snapshot(&st).await?;
    let t = now();
    let o = c.offer(&sku).filter(|o| c.listed(o, t)).ok_or_else(ApiError::not_found)?;
    let v = viewer(&st, s.as_ref().map(|s| s.account_id)).await?;
    let mut j = offer_json(&c, o, t, &v, &st.cfg.shop);
    let lines: Vec<Value> = o
        .lines
        .iter()
        .filter_map(|l| c.offer(l))
        .map(|lo| {
            let owned = lo.is_collection() && lo.item_id.is_some_and(|i| v.owned.contains(&i));
            json!({"sku": lo.sku, "name": lo.name, "kind": lo.kind, "quality": lo.quality, "icon": lo.icon, "itemId": lo.item_id, "priceDp": lo.price_dp, "owned": v.signed_in.then_some(owned)})
        })
        .collect();
    let item = match o.item_id {
        Some(id) => sqlx::query(&st.db.sql(
            "SELECT entry, name, Quality, ItemLevel, RequiredLevel, class, subclass, InventoryType, AllowableClass, AllowableRace, displayid, description, bonding FROM {world}.item_template WHERE entry = ?",
        ))
        .bind(id)
        .fetch_optional(&st.db.pool)
        .await?
        .map(|r| {
            json!({"id": r.i("entry"), "name": r.s("name"), "quality": r.i("Quality"), "itemLevel": r.i("ItemLevel"), "requiredLevel": r.i("RequiredLevel"),
                   "class": r.i("class"), "subclass": r.i("subclass"), "inventoryType": r.i("InventoryType"), "allowableClass": r.i("AllowableClass"),
                   "allowableRace": r.i("AllowableRace"), "displayId": r.i("displayid"), "description": r.os("description").filter(|d| !d.is_empty()), "bonding": r.i("bonding")})
        }),
        None => None,
    };
    let related: Vec<Value> = c
        .offers
        .iter()
        .filter(|x| x.category_id == o.category_id && x.sku != o.sku && c.listed(x, t))
        .take(6)
        .map(|x| offer_json(&c, x, t, &v, &st.cfg.shop))
        .collect();
    // 3D try-on exists in game for wearable/mount/pet models (no model files on the web, spec §13.3)
    let previewable = o.display_id > 0 && matches!(o.kind.as_str(), "vanity" | "item") && o.item_class != 0;
    j["lines"] = json!(lines);
    j["item"] = json!(item);
    j["related"] = json!(related);
    j["preview"] = json!({"inGame": previewable, "kind": if previewable { "model" } else { "none" }, "displayId": o.display_id});
    j["evidence"] = json!(o.evidence);
    j["catalogVersion"] = json!(c.version(t));
    let mut r = Json(j).into_response();
    if s.is_none() {
        r.headers_mut().insert(header::CACHE_CONTROL, HeaderValue::from_static("public, max-age=60"));
    }
    Ok(r)
}

#[derive(Deserialize, Default)]
#[serde(default)]
pub struct SuggestQuery {
    q: Option<String>,
}

/// GET /v1/shop/search/suggest?q= — 8 suggestions (offer name prefix/word match + categories), 30/min/IP.
pub async fn suggest(State(st): State<AppState>, ClientIp(ip): ClientIp, Query(q): Query<SuggestQuery>) -> ApiResult<Response> {
    require_enabled(&st)?;
    super::limit(&st, &format!("shop-suggest:{}", crate::security::ip_prefix(ip)), st.cfg.shop.limits.suggest_per_min, 60)?;
    let needle = norm(q.q.as_deref().unwrap_or("")).trim().to_string();
    if needle.chars().count() < 2 || needle.len() > 64 {
        return Ok(Json(json!({"q": needle, "suggestions": []})).into_response());
    }
    let c = snapshot(&st).await?;
    let t = now();
    let mut out: Vec<Value> = c
        .categories
        .iter()
        .filter(|x| c.category_visible(x.id) && norm(&x.name).contains(&needle))
        .take(2)
        .map(|x| json!({"type": "category", "kind": "category", "slug": x.slug, "name": x.name}))
        .collect();
    let mut hits: Vec<(u8, &Offer)> = c
        .offers
        .iter()
        .filter(|o| c.listed(o, t))
        .filter_map(|o| {
            let n = norm(&o.name);
            if n.starts_with(&needle) {
                Some((0, o))
            } else if n.split_whitespace().any(|w| w.starts_with(&needle)) {
                Some((1, o))
            } else if n.contains(&needle) {
                Some((2, o))
            } else {
                None
            }
        })
        .collect();
    hits.sort_by(|a, b| a.0.cmp(&b.0).then(a.1.name.len().cmp(&b.1.name.len())));
    for (_, o) in hits.into_iter().take(8 - out.len()) {
        out.push(json!({"type": "offer", "kind": "offer", "offerKind": o.kind, "sku": o.sku, "name": o.name, "quality": o.quality, "icon": o.icon, "category": c.category(o.category_id).map(|x| x.name.clone()), "categoryName": c.category(o.category_id).map(|x| x.name.clone())}));
    }
    Ok(Json(json!({"q": needle, "suggestions": out})).into_response())
}

/// GET /v1/shop/config — public: enabled, test mode, provider, currencies, catalogVersion, web URLs.
pub async fn config(State(st): State<AppState>) -> ApiResult<Response> {
    let s = &st.cfg.shop;
    let provider = st.shop.provider.as_ref();
    let version = if s.enabled { snapshot(&st).await.ok().map(|c| c.version(now())) } else { None };
    let body = json!({
        "enabled": s.enabled,
        "test": provider.is_some_and(|p| p.is_test()),
        "provider": provider.map_or("none", |p| p.id()),
        "paymentsAvailable": provider.is_some(),
        "testMode": provider.is_some_and(|p| p.is_test()),
        "currencies": ["DP", "VP"],
        "currencyNames": {"DP": "Donation Points", "VP": "Loyalty Points"},
        "urls": {"shop": format!("{}/shop/", st.cfg.shop_web_url()), "points": format!("{}/shop/points/", st.cfg.shop_web_url()), "orders": format!("{}/shop/orders/", st.cfg.shop_web_url())},
        "moneyCurrency": s.payments.currency,
        "catalogVersion": version,
        "webUrl": st.cfg.shop_web_url(),
        "refundDays": s.refund_days,
        "cancelSecs": s.cancel_secs,
        "maxLines": s.max_lines,
        "giftMessageMax": 140,
        "customAmount": (s.payments.custom_min > 0).then(|| json!({"min": s.payments.custom_min, "max": s.payments.custom_max})),
        "bonusTiers": pricing::BONUS_TIERS.iter().map(|(a, b)| json!({"min": a, "bonusDp": b})).collect::<Vec<_>>(),
    });
    let mut r = Json(body).into_response();
    r.headers_mut().insert(header::CACHE_CONTROL, HeaderValue::from_static("public, max-age=30"));
    Ok(r)
}

/// Shared by orders/admin: an error when the shop has no such sellable offer.
pub fn not_sold(sku: &str) -> ApiError {
    err("not_sold", format!("{sku} is not sold"))
}
