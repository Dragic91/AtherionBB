// The normalizer against REAL bb-api answers (samples written by crates/bb-api-client/tests/shop_live.rs with
// BB_SHOP_LIVE_SAMPLES=<file>). Skipped unless BB_SHOP_SAMPLES points at such a file (the samples stay outside git).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { normCatalog, normConfig, normDetail, normLedgerRow, normOrder, normSuggestion, normWish } from "../src/facade/shop-normalize.ts";
import { buyState, categoryOf, offerBadges } from "../src/facade/shop-logic.ts";

const file = process.env.BB_SHOP_SAMPLES;
test("live bb-api samples normalise to the UI shapes", { skip: !file && "BB_SHOP_SAMPLES not set" }, () => {
  const s = JSON.parse(readFileSync(file!, "utf8"));
  const cfg = normConfig(s.config, true);
  assert.equal(cfg.provider, "mock");
  assert.equal(cfg.testMode, true);
  for (const key of ["catalog", "catalogSale"]) {
    const c = normCatalog(s[key]);
    assert.ok(c.categories.length > 0 && c.categories.every((x) => x.slug && x.name && !String(x.icon ?? "").startsWith("category-icon-")));
    for (const o of c.offers) {
      assert.ok(o.sku && o.name && Array.isArray(o.flags), o.sku);
      assert.ok(categoryOf(c.categories, o), `${o.sku} has a category`);
      if (o.listPriceDp != null) assert.ok(o.priceDp != null && o.listPriceDp > o.priceDp, `${o.sku} strike > pay`);
      offerBadges(o, { now: Date.now() });
      buyState(o, { wallet: { dp: 5000, vp: 0, promoDp: 0, locked: false, pending: 0 }, signedIn: true, offline: false });
    }
    if (key === "catalogSale") assert.ok(c.offers.every((o) => o.sale && o.listPriceDp), "sale offers carry the sale + struck price");
  }
  const d = normDetail(s.detail);
  assert.ok(d.sku && Array.isArray(d.lines) && Array.isArray(d.tooltip));
  assert.ok(s.suggest.suggestions.map(normSuggestion).every((x: { kind: string }) => x.kind === "offer" || x.kind === "category"));
  const o = normOrder(s.order);
  assert.ok(o.id && o.lines.length && o.lines.every((l) => l.name));
  assert.ok(s.orders.items.map(normOrder).some((x: { state: string }) => x.state === "cancelled"));
  assert.ok(s.ledger.items.map(normLedgerRow).every((r: { createdAt?: string }) => !!r.createdAt));
  assert.ok(s.wishlist.items.map(normWish).every((w: { sku: string }) => !!w.sku));
  assert.ok(s.notices.items.every((n: { createdAt: string }) => !!n.createdAt));
  assert.equal(s.payment.state, "succeeded");
});
