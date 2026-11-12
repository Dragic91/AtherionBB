// bb-api /v1/shop JSON (shapes copied from server/api/crates/bb-api/src/shop/*.rs at f9e6aac) → the UI shapes.
// Runs under plain Node (type stripping): `npm test`.
import { test } from "node:test";
import assert from "node:assert/strict";
import { catIconKey, normCatalog, normConfig, normDetail, normLedgerRow, normOffer, normOrder, normSuggestion, normWish } from "../src/facade/shop-normalize.ts";
import { categoryOf } from "../src/facade/shop-logic.ts";

// catalog.rs offer_json
const tiger = {
  sku: "v-49284", kind: "vanity", name: "Reins of the Swift Spectral Tiger", quality: 4, itemId: 49284, itemCount: 1,
  icon: "ability_mount_spectraltiger", category: "mounts", categoryName: "Mounts", service: null, powerClass: "cosmetic",
  origin: "blizzard-model", priceDp: 50, priceVp: null, salePriceDp: 40, saleEndsAt: "2026-11-15T00:00:00Z", saleLabel: "Winter Veil",
  discountPct: 20, bundlePriceDp: null, ownedLines: [], finalPriceDp: 40, lineCount: 0, availableTo: null, maxPerAccount: null,
  allowableClass: -1,
  flags: { giftable: true, refundable: false, accountUnlock: true, deliverToBags: false, new: false, featured: true, limited: false },
  owned: false, wishlisted: true, purchasable: true,
};

test("catalog: categories by slug, prices, sale, flags", () => {
  const c = normCatalog({
    catalogVersion: "v7", now: "2026-11-12T12:00:00Z", total: 1, page: 1, pageSize: 24, hasMore: false, offers: [tiger],
    categories: [
      { slug: "services", name: "Services", icon: "category-icon-services", parent: null, count: 4 },
      { slug: "mounts", name: "Mounts", icon: "category-icon-mounts", parent: null, count: 9 },
    ],
  });
  assert.equal(c.categories[1].icon, "mounts");
  const o = c.offers[0];
  assert.equal(categoryOf(c.categories, o)?.name, "Mounts");
  assert.equal(o.categoryId, c.categories[1].id);
  assert.deepEqual([o.priceDp, o.listPriceDp], [40, 50], "pay the sale price, strike the list price");
  assert.deepEqual(o.sale, { label: "Winter Veil", pct: 20, endsAt: "2026-11-15T00:00:00Z" });
  assert.deepEqual(o.flags.sort(), ["account_unlock", "featured", "gift_ok"]);
  assert.equal(o.lockedReason, null);
});

test("offers: owned, bundle reduction, not sold, signed out, already-normalized", () => {
  assert.equal(normOffer({ ...tiger, owned: true, purchasable: false }).lockedReason, "owned");
  const b = normOffer({ ...tiger, kind: "bundle", salePriceDp: null, saleLabel: null, discountPct: null, priceDp: 200, bundlePriceDp: 140, finalPriceDp: 140 });
  assert.deepEqual([b.priceDp, b.listPriceDp, b.sale], [140, 200, null]);
  assert.equal(normOffer({ ...tiger, priceDp: null, salePriceDp: null, finalPriceDp: null, purchasable: false }).lockedReason, "power");
  assert.equal(normOffer({ ...tiger, owned: null, wishlisted: null }).owned, null);
  const ui = normOffer(tiger);
  assert.equal(normOffer(ui as never), ui, "idempotent");
});

test("detail: lines, tooltip from the item row, preview in game", () => {
  const d = normDetail({
    ...tiger,
    lines: [{ sku: "a", name: "A", kind: "vanity", quality: 3, icon: "inv_x", itemId: 1, priceDp: 12, owned: null }],
    item: { id: 49284, name: "x", quality: 4, itemLevel: 20, requiredLevel: 20, bonding: 1, description: "Fast." },
    preview: { inGame: true, displayId: 1234 },
  });
  assert.equal(d.lines?.[0].owned, false);
  assert.deepEqual(d.tooltip, ["Binds when picked up", "Requires level 20", '"Fast."']);
  assert.deepEqual(d.preview, { kind: "model", displayId: 1234 });
});

test("config, suggestions, ledger, orders, wishlist", () => {
  const cfg = normConfig({ enabled: true, test: true, provider: "mock", paymentsAvailable: true, currencies: [{ code: "DP", name: "Donation Points" }], catalogVersion: null, webUrl: "http://127.0.0.1:4321" }, true);
  assert.deepEqual([cfg.testMode, cfg.provider, cfg.currencies, cfg.catalogVersion, cfg.mockCheckoutAllowed], [true, "mock", ["DP"], "", true]);
  assert.deepEqual(normConfig({ provider: "mock", test: true, mockCheckoutAllowed: false }, true).mockCheckoutAllowed, false, "the shell's answer wins");
  assert.deepEqual(normSuggestion({ type: "offer", sku: "v-1", name: "Tiger", category: "Mounts", kind: "vanity" }), { kind: "offer", sku: "v-1", slug: undefined, name: "Tiger", categoryName: "Mounts" });
  const r = normLedgerRow({ id: 3, currency: "DP", delta: -40, balanceAfter: 80, reason: "purchase", orderId: "01J", test: true, note: null, at: "2026-11-12T10:00:00Z" });
  assert.deepEqual([r.createdAt, r.note], ["2026-11-12T10:00:00Z", "test"]);
  const o = normOrder({ id: "01J", state: "paid", lines: [{ lineNo: 1, sku: "v-1", name: "Tiger" }], canCancel: true, cancelUntil: "2026-11-12T10:01:00Z", canRequestRefund: false, canResend: false, gift: null });
  assert.equal(o.cancellableUntil, "2026-11-12T10:01:00Z");
  assert.equal(normOrder({ id: "x", state: "delivered", lines: [], canCancel: false, cancelUntil: null }).cancellableUntil, null);
  assert.deepEqual(normWish({ ...tiger, notifySale: true, addedAt: "2026-11-01T00:00:00Z", available: true }), { sku: "v-49284", addedAt: "2026-11-01T00:00:00Z", notifySale: true });
  assert.equal(catIconKey("Interface\\AddOns\\AwAddons\\Textures\\Collections\\category-icon-Pets.blp"), "pets");
});
