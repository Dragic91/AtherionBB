//! Pure price arithmetic shared with the core (spec §5.2, §6.5, §6.6, §9.1). The same cases are in
//! `tests/shop/vectors.json` (repo root), which the core's C++ implementation must also pass (spec §8.1).
//!
//! * Sale (§6.6): the best active `shop_price_rule` wins, rules never stack; `pct` = percent off (floor of the
//!   discounted price, i.e. rounding favours the player), `price_dp` = absolute price; a rule that does not lower the
//!   price is ignored.
//! * Bundle (§6.5): base = sale price if on sale else list; price = base − round(Σ owned standalone list prices ×
//!   discount), floored at ceil(base × min_pct / 100); every line owned → not purchasable.
//! * Pack credit (§5.2, §9.1): base DP + bonus DP (pack column, or the live tier table for free amounts) + promotions:
//!   `multiplier` value = percent of the base DP (400 = "x4": +3× base as promo DP), `bonus` value = flat promo DP per
//!   pack, `threshold_gift` = gift offer when amount ≥ threshold. Inactive/disabled promos do nothing.

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Scope {
    Offer,
    Category,
    All,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Rule {
    pub id: i64,
    pub scope: Scope,
    /// sku (scope offer) or category slug / id (scope category)
    #[serde(rename = "ref", default)]
    pub reference: Option<String>,
    #[serde(default)]
    pub pct: Option<i64>,
    #[serde(default, rename = "priceDp")]
    pub price_dp: Option<i64>,
    #[serde(rename = "startsAt")]
    pub starts_at: i64,
    #[serde(rename = "endsAt")]
    pub ends_at: i64,
    #[serde(default)]
    pub label: Option<String>,
}

impl Rule {
    pub fn active(&self, now: i64) -> bool {
        self.starts_at <= now && now < self.ends_at
    }
    fn applies(&self, sku: &str, category_slugs: &[&str], category_ids: &[i64]) -> bool {
        match self.scope {
            Scope::All => true,
            Scope::Offer => self.reference.as_deref() == Some(sku),
            Scope::Category => self
                .reference
                .as_deref()
                .is_some_and(|r| category_slugs.contains(&r) || r.parse::<i64>().is_ok_and(|id| category_ids.contains(&id))),
        }
    }
    fn price(&self, list: i64) -> Option<i64> {
        let p = match (self.pct, self.price_dp) {
            (Some(pct), _) if (1..=100).contains(&pct) => list * (100 - pct) / 100,
            (None, Some(abs)) if abs >= 0 => abs,
            _ => return None,
        };
        (p < list).then_some(p)
    }
}

/// Best active sale for an offer: `(price, rule index)`. `category_slugs`/`ids` include the parent categories.
pub fn best_sale(list: i64, sku: &str, category_slugs: &[&str], category_ids: &[i64], rules: &[Rule], now: i64) -> Option<(i64, usize)> {
    rules
        .iter()
        .enumerate()
        .filter(|(_, r)| r.active(now) && r.applies(sku, category_slugs, category_ids))
        .filter_map(|(i, r)| r.price(list).map(|p| (p, i)))
        // lowest price wins; equal prices → the rule ending first (shown countdown is the shortest honest one)
        .min_by(|a, b| a.0.cmp(&b.0).then(rules[a.1].ends_at.cmp(&rules[b.1].ends_at)))
}

/// Bundle price for a buyer who already owns some lines (§6.5). `None` = every line owned (not purchasable).
pub fn bundle_price(base: i64, owned_line_prices: &[i64], total_lines: usize, discount: f64, min_pct: i64) -> Option<i64> {
    if total_lines > 0 && owned_line_prices.len() >= total_lines {
        return None;
    }
    let reduction = (owned_line_prices.iter().sum::<i64>() as f64 * discount).round() as i64;
    let floor = (base * min_pct + 99) / 100;
    Some((base - reduction).max(floor).min(base))
}

/// Live bonus tiers (build.b94a3cee.js@20250410010446 `get_bonus_donation_price`): (minimum whole units, bonus DP).
pub const BONUS_TIERS: [(i64, i64); 7] = [(15, 3), (25, 5), (35, 7), (50, 10), (100, 25), (200, 55), (500, 145)];

/// Bonus DP for a free amount (highest tier reached).
pub fn tier_bonus(amount_units: i64) -> i64 {
    BONUS_TIERS.iter().rev().find(|(min, _)| amount_units >= *min).map_or(0, |t| t.1)
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Promo {
    pub id: i64,
    /// multiplier | bonus | threshold_gift
    pub kind: String,
    pub value: i64,
    #[serde(default, rename = "giftSku")]
    pub gift_sku: Option<String>,
    #[serde(default, rename = "thresholdMinor")]
    pub threshold_minor: Option<i64>,
    #[serde(default, rename = "startsAt")]
    pub starts_at: Option<i64>,
    #[serde(default, rename = "endsAt")]
    pub ends_at: Option<i64>,
    pub enabled: bool,
}

impl Promo {
    pub fn active(&self, now: i64) -> bool {
        self.enabled && self.starts_at.is_none_or(|s| s <= now) && self.ends_at.is_none_or(|e| now < e)
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize, Default)]
pub struct Credit {
    pub dp: i64,
    pub bonus: i64,
    pub promo: i64,
    pub gifts: Vec<String>,
}

impl Credit {
    pub fn total(&self) -> i64 {
        self.dp + self.bonus + self.promo
    }
}

/// DP credited for a payment: pack DP + pack bonus + active promotions (multipliers do not stack: the biggest wins).
pub fn credit(dp: i64, bonus: i64, amount_minor: i64, promos: &[Promo], now: i64) -> Credit {
    let active: Vec<&Promo> = promos.iter().filter(|p| p.active(now)).collect();
    let mult = active.iter().filter(|p| p.kind == "multiplier" && p.value > 100).map(|p| p.value).max().unwrap_or(100);
    let flat: i64 = active.iter().filter(|p| p.kind == "bonus" && p.value > 0).map(|p| p.value).sum();
    let gifts = active
        .iter()
        .filter(|p| p.kind == "threshold_gift" && p.threshold_minor.is_some_and(|t| amount_minor >= t))
        .filter_map(|p| p.gift_sku.clone())
        .collect();
    Credit {
        dp,
        bonus,
        promo: dp * (mult - 100) / 100 + flat,
        gifts,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::Value;

    fn vectors() -> Value {
        let p = concat!(env!("CARGO_MANIFEST_DIR"), "/../../../../tests/shop/vectors.json");
        serde_json::from_str(&std::fs::read_to_string(p).expect("tests/shop/vectors.json")).expect("vectors json")
    }

    #[test]
    fn shared_vectors_sale() {
        let v = vectors();
        let cases = v["sale"].as_array().unwrap();
        assert!(!cases.is_empty());
        for c in cases {
            let rules: Vec<Rule> = serde_json::from_value(c["rules"].clone()).unwrap();
            let slugs: Vec<String> = serde_json::from_value(c["categorySlugs"].clone()).unwrap_or_default();
            let slugs: Vec<&str> = slugs.iter().map(String::as_str).collect();
            let ids: Vec<i64> = serde_json::from_value(c["categoryIds"].clone()).unwrap_or_default();
            let got = best_sale(c["list"].as_i64().unwrap(), c["sku"].as_str().unwrap(), &slugs, &ids, &rules, c["now"].as_i64().unwrap());
            let want = c["expect"].as_i64();
            assert_eq!(got.map(|g| g.0), want, "sale case {}", c["name"]);
            if let Some(rid) = c["expectRule"].as_i64() {
                assert_eq!(got.map(|g| rules[g.1].id), Some(rid), "rule of {}", c["name"]);
            }
        }
    }

    #[test]
    fn shared_vectors_bundle() {
        for c in vectors()["bundle"].as_array().unwrap() {
            let owned: Vec<i64> = serde_json::from_value(c["ownedLinePrices"].clone()).unwrap();
            let got = bundle_price(
                c["base"].as_i64().unwrap(),
                &owned,
                c["lines"].as_u64().unwrap() as usize,
                c["discount"].as_f64().unwrap(),
                c["minPct"].as_i64().unwrap(),
            );
            assert_eq!(got, c["expect"].as_i64(), "bundle case {}", c["name"]);
        }
    }

    #[test]
    fn shared_vectors_tiers_and_credit() {
        let v = vectors();
        for c in v["tierBonus"].as_array().unwrap() {
            assert_eq!(tier_bonus(c["amount"].as_i64().unwrap()), c["expect"].as_i64().unwrap(), "tier {}", c["amount"]);
        }
        for c in v["credit"].as_array().unwrap() {
            let promos: Vec<Promo> = serde_json::from_value(c["promos"].clone()).unwrap();
            let got = credit(
                c["dp"].as_i64().unwrap(),
                c["bonus"].as_i64().unwrap(),
                c["amountMinor"].as_i64().unwrap(),
                &promos,
                c["now"].as_i64().unwrap(),
            );
            let want: Credit = serde_json::from_value(c["expect"].clone()).unwrap();
            assert_eq!(got, want, "credit case {}", c["name"]);
        }
    }
}
