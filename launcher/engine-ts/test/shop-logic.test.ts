// P20.16 shop rules the UI shows (badges, buy state, countdown, texts). Runs under plain Node (type stripping): `npm test`.
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  buyState,
  cartTotal,
  cleanQuery,
  countdown,
  fmtDp,
  fmtMoney,
  giftNameOk,
  newIdemKey,
  noticeText,
  offerBadges,
  salePct,
  shopBadge,
  shopErrorText,
  wishlistOnSale,
} from "../src/facade/shop-logic.ts";
import type { ShopOffer, ShopWallet } from "../src/facade/shop-types.ts";

const NOW = Date.parse("2026-11-12T12:00:00Z");
const offer = (o: Partial<ShopOffer> = {}): ShopOffer => ({
  sku: "mount-swift-spectral-tiger",
  kind: "vanity",
  name: "Reins of the Swift Spectral Tiger",
  categoryId: 1,
  itemCount: 1,
  priceDp: 40,
  flags: [],
  origin: "blizzard-model",
  powerClass: "cosmetic",
  purchasable: true,
  ...o,
});
const wallet = (dp: number, locked = false): ShopWallet => ({ dp, vp: 0, promoDp: 0, locked, pending: 0 });
const ctx = (w: ShopWallet | null, over = {}) => ({ wallet: w, signedIn: true, offline: false, ...over });

test("idempotency keys are UUIDv4 and unique", () => {
  const a = newIdemKey();
  assert.match(a, /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
  assert.notEqual(a, newIdemKey());
});

test("countdown never shows a negative or reset time", () => {
  assert.equal(countdown("2026-11-14T16:30:00Z", NOW), "2d 4h");
  assert.equal(countdown("2026-11-12T15:05:00Z", NOW), "3h 05m");
  assert.equal(countdown("2026-11-12T12:07:09Z", NOW), "7m 09s");
  assert.equal(countdown("2026-11-12T11:00:00Z", NOW), "ended");
  assert.equal(countdown(null, NOW), "");
});

test("badges: owned, sale, new, limited, gift, test — in order", () => {
  const o = offer({ flags: ["new", "limited", "gift_ok"], listPriceDp: 50, priceDp: 40, sale: { label: "Winter Veil", endsAt: "2026-11-20T00:00:00Z" } });
  assert.deepEqual(offerBadges(o, { test: true, now: NOW }).map((b) => b.label), ["−20%", "New", "Limited", "Gift", "Test"]);
  assert.deepEqual(offerBadges(offer({ owned: true }), { now: NOW }).map((b) => b.id), ["owned"]);
  assert.deepEqual(offerBadges(offer({ purchasable: false, lockedReason: "class" }), { now: NOW }).map((b) => b.id), ["locked"]);
  const ended = offer({ listPriceDp: 50, sale: { label: "x", pct: 20, endsAt: "2026-11-01T00:00:00Z" } });
  assert.equal(offerBadges(ended, { now: NOW }).length, 0, "an ended sale shows no badge");
  assert.equal(salePct(offer({ listPriceDp: 80, priceDp: 40 })), 50);
});

test("buy state explains every refusal", () => {
  assert.deepEqual(buyState(offer(), ctx(wallet(100))), { can: true, reason: "", giftable: false });
  assert.match(buyState(offer(), ctx(wallet(30))).reason, /You need 10 DP more/);
  assert.match(buyState(offer(), ctx(wallet(50), { cartDp: 20 })).reason, /10 DP more/, "the cart counts");
  assert.match(buyState(offer({ owned: true }), ctx(wallet(100))).reason, /already own/);
  assert.match(buyState(offer(), ctx(wallet(100), { offline: true })).reason, /offline/);
  assert.match(buyState(offer(), ctx(null, { signedIn: false })).reason, /Sign in/);
  assert.match(buyState(offer(), ctx(wallet(100, true))).reason, /locked/);
  assert.match(buyState(offer({ priceDp: null }), ctx(wallet(100))).reason, /Not sold/);
  // owned + giftable: cannot buy for yourself, can gift
  const g = offer({ owned: true, flags: ["gift_ok"] });
  assert.equal(buyState(g, ctx(wallet(100))).can, false);
  assert.equal(buyState(g, ctx(wallet(100), { gift: true })).can, true);
  assert.match(buyState(offer(), ctx(wallet(100), { gift: true })).reason, /cannot be sent as a gift/);
});

test("cart total, query cleaning, gift names, money", () => {
  assert.equal(cartTotal([offer(), offer({ priceDp: 10 }), offer({ priceDp: null })]), 50);
  assert.deepEqual(cleanQuery({ cat: "", q: "  tiger ", sort: "featured", page: 1, min: 0, max: 50.7, sale: false, new: true }), { q: "tiger", max: 50, new: true });
  assert.ok(giftNameOk("Hildegard") && giftNameOk("Ëlwynn"));
  assert.ok(!giftNameOk("Hil degard") && !giftNameOk("A") && !giftNameOk("Bob1"));
  assert.equal(fmtDp(1234), "1,234 DP");
  assert.equal(fmtMoney(1500, "USD"), "$15.00");
});

test("errors and notices read as sentences", () => {
  assert.equal(shopErrorText({ code: "insufficient_funds", message: "x" }), "You don't have enough Donation Points for this order.");
  assert.equal(shopErrorText({ code: "weird", message: "Raw API text" }), "Raw API text");
  assert.equal(noticeText({ id: "1", kind: "delivered", createdAt: "" }, ["Reins of the Swift Spectral Tiger"]).title, "Shop order delivered");
  assert.match(noticeText({ id: "1", kind: "gift", createdAt: "" }, ["A", "B"]).body, /^A and 1 more/);
  assert.equal(noticeText({ id: "1", kind: "sale", createdAt: "", title: "Own title" }).title, "Own title");
});

test("badge counts, wishlist sales", () => {
  assert.equal(shopBadge(0), "");
  assert.equal(shopBadge(3), "3");
  assert.equal(shopBadge(14), "9+");
  const offers = [offer({ sku: "a", listPriceDp: 50 }), offer({ sku: "b" }), offer({ sku: "c", listPriceDp: 50, owned: true })];
  const wish = [
    { sku: "a", addedAt: "", notifySale: true },
    { sku: "b", addedAt: "", notifySale: true },
    { sku: "c", addedAt: "", notifySale: true },
  ];
  assert.deepEqual(wishlistOnSale(wish, offers, NOW).map((o) => o.sku), ["a"]);
  assert.deepEqual(wishlistOnSale([{ ...wish[0], notifySale: false }], offers, NOW), []);
});

test("bb-api error codes (spec §10.3) read as sentences", () => {
  assert.match(shopErrorText({ code: "owned", message: "x" }), /already own/);
  assert.match(shopErrorText({ code: "not_cancellable", message: "x" }), /Too late to undo/);
  assert.match(shopErrorText({ code: "invalid_input", message: "x", field: "toCharacter" } as never), /No character with that name/);
  assert.equal(shopErrorText({ code: "invalid_input", message: "Type 2 to 64 characters." }), "Type 2 to 64 characters.");
});
