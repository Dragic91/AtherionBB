// Shop rules the UI shows (P20.16): badges, whether an offer can be bought and why not, cart totals, sale countdowns,
// state labels, error texts. Pure (type imports only), so engine-ts/test/shop-logic.test.ts runs it under plain Node and
// both the real facade and ui-v3's mock use the same rules. The server stays authoritative (spec §4.1): these only
// explain what the API answered; a purchase is always re-checked and priced by bb-api.
import type { ShopOffer, ShopOrderState, ShopLineState, ShopWallet, ShopNotice, ShopQuery, ShopWishItem } from "./shop-types";

/** UUIDv4 for one purchase attempt (a retry of the same attempt reuses it). */
export function newIdemKey(): string {
  const c = globalThis.crypto;
  if (c && typeof c.randomUUID === "function") return c.randomUUID();
  const b = new Uint8Array(16);
  c.getRandomValues(b);
  b[6] = (b[6] & 0x0f) | 0x40;
  b[8] = (b[8] & 0x3f) | 0x80;
  const h = [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}

export const fmtDp = (n: number | null | undefined) => `${(n ?? 0).toLocaleString("en-US")} DP`;
export const fmtMoney = (minor: number, currency: string) =>
  new Intl.NumberFormat("en-US", { style: "currency", currency: currency || "USD" }).format(minor / 100);

/** "2d 4h" · "3h 12m" · "12m 05s" · "ended" (a countdown never resets: it is the rule's own end time, spec §13.6). */
export function countdown(endsAt: string | null | undefined, now: number): string {
  const t = endsAt ? Date.parse(endsAt) : NaN;
  if (!Number.isFinite(t)) return "";
  let s = Math.floor((t - now) / 1000);
  if (s <= 0) return "ended";
  const d = Math.floor(s / 86400);
  s -= d * 86400;
  const h = Math.floor(s / 3600);
  s -= h * 3600;
  const m = Math.floor(s / 60);
  s -= m * 60;
  if (d) return `${d}d ${h}h`;
  if (h) return `${h}h ${String(m).padStart(2, "0")}m`;
  return `${m}m ${String(s).padStart(2, "0")}s`;
}

export interface Badge {
  id: "new" | "sale" | "owned" | "limited" | "giftable" | "locked" | "test";
  label: string;
  /** screen-reader text */
  sr: string;
}

export function salePct(o: ShopOffer): number | null {
  if (o.sale?.pct) return o.sale.pct;
  if (o.listPriceDp && o.priceDp != null && o.listPriceDp > o.priceDp) return Math.round((1 - o.priceDp / o.listPriceDp) * 100);
  return null;
}

/** Card badges in display order (spec §13.1: NEW, SALE −x %, OWNED ✓, LIMITED, GIFTABLE, TEST). */
export function offerBadges(o: ShopOffer, opts: { test?: boolean; now?: number } = {}): Badge[] {
  const out: Badge[] = [];
  const now = opts.now ?? Date.now();
  if (o.owned) out.push({ id: "owned", label: "Owned", sr: "You own this" });
  else if (o.lockedReason && o.lockedReason !== "signed_out" && o.lockedReason !== "wallet_locked") out.push({ id: "locked", label: "Locked", sr: lockedText(o.lockedReason) });
  const pct = salePct(o);
  if (pct && (!o.sale || countdown(o.sale.endsAt, now) !== "ended")) out.push({ id: "sale", label: `−${pct}%`, sr: `On sale, ${pct} percent off` });
  if (o.flags.includes("new")) out.push({ id: "new", label: "New", sr: "New in the shop" });
  if (o.flags.includes("limited")) out.push({ id: "limited", label: "Limited", sr: o.availableTo ? `Limited, available until ${o.availableTo.slice(0, 10)}` : "Limited time" });
  if (o.flags.includes("gift_ok")) out.push({ id: "giftable", label: "Gift", sr: "Can be sent as a gift" });
  if (opts.test) out.push({ id: "test", label: "Test", sr: "Test mode: no real money" });
  return out;
}

export function lockedText(r: string | null | undefined): string {
  switch (r) {
    case "owned":
      return "You already own this. Owned collection items are never sold twice.";
    case "bundle_owned":
      return "You already own everything in this bundle. You can still send it as a gift.";
    case "class":
      return "None of your characters can use this.";
    case "window":
      return "Not available right now.";
    case "limit":
      return "You have reached the limit for this item.";
    case "wallet_locked":
      return "Your wallet is locked. Contact the realm team.";
    case "power":
      return "Not sold for Donation Points.";
    case "signed_out":
      return "Sign in to buy.";
    default:
      return "Not available.";
  }
}

export interface BuyState {
  can: boolean;
  /** why not, in plain words ("" when it can) */
  reason: string;
  /** may be sent as a gift even when it cannot be bought for yourself */
  giftable: boolean;
}

/** Can this offer go into the cart / be bought now? `gift` = buying it for someone else. */
export function buyState(o: ShopOffer, ctx: { wallet: ShopWallet | null; signedIn: boolean; offline: boolean; gift?: boolean; cartDp?: number }): BuyState {
  const giftable = o.flags.includes("gift_ok") && o.priceDp != null;
  const no = (reason: string): BuyState => ({ can: false, reason, giftable });
  if (ctx.offline) return no("The shop is offline: the account server cannot be reached. Prices may be out of date.");
  if (!ctx.signedIn) return no("Sign in to buy.");
  if (o.priceDp == null) return no("Not sold for Donation Points.");
  if (ctx.wallet?.locked) return no(lockedText("wallet_locked"));
  if (ctx.gift) {
    if (!giftable) return no("This item cannot be sent as a gift.");
  } else if (!o.purchasable || o.owned) {
    return no(lockedText(o.owned ? "owned" : o.lockedReason));
  }
  const have = ctx.wallet?.dp ?? 0;
  const need = (ctx.cartDp ?? 0) + o.priceDp;
  if (ctx.wallet && need > have) return no(`You need ${fmtDp(need - have)} more.`);
  return { can: true, reason: "", giftable };
}

export function cartTotal(offers: ShopOffer[]): number {
  return offers.reduce((a, o) => a + (o.priceDp ?? 0), 0);
}

export const ORDER_STATE: Record<ShopOrderState, { label: string; tone: "ok" | "warn" | "err" | "info" }> = {
  created: { label: "Created", tone: "info" },
  paid: { label: "Paid, waiting for delivery", tone: "info" },
  delivering: { label: "Delivering", tone: "info" },
  delivered: { label: "Delivered", tone: "ok" },
  partially_delivered: { label: "Partly delivered", tone: "warn" },
  failed: { label: "Delivery failed (refunded)", tone: "err" },
  refund_requested: { label: "Refund requested", tone: "warn" },
  refunded: { label: "Refunded", tone: "info" },
  cancelled: { label: "Cancelled", tone: "info" },
};

export const LINE_STATE: Record<ShopLineState, string> = {
  pending: "Waiting",
  delivered: "Delivered",
  skipped_owned: "Already owned (not charged)",
  mailed: "Sent by mail",
  failed: "Failed",
  refunded: "Refunded",
};

/** Plain-language text for the shop error codes of spec §10.3 (all surfaces) + bb-api additions (§11 CHANGED (api)). */
export const SHOP_ERRORS: Record<string, string> = {
  // §10.3
  insufficient_funds: "You don't have enough Donation Points for this order.",
  owned: "You already own this item.",
  not_sold: "This item is not sold right now.",
  not_eligible: "This can't be done for this order (refunds: unused items within 14 days, not delivered gifts).",
  limit_reached: "You have reached the limit for this item (or your monthly spending limit).",
  gift_not_allowed: "This can't be sent as a gift (some items can't be gifted, and never to your own account).",
  target_offline_required: "Log that character out first, then try again.",
  shop_disabled: "The shop is closed right now.",
  wallet_locked: "Your wallet is locked. Contact the realm team.",
  rate_limited: "Too many requests. Wait a moment and try again.",
  internal: "The shop had a problem. Nothing was charged; try again later.",
  // bb-api
  not_cancellable: "Too late to undo: the order is already being delivered.",
  payments_unavailable: "Payments are not available.",
  // launcher / transport
  login_required: "Your sign-in has expired. Sign in again.",
  api_unreachable: "The account server can't be reached. Check your connection.",
  not_found: "The shop service is not available on this server yet.",
};

/** UI-side texts (checks done before a request is sent; not API codes). */
export const SHOP_UI_TEXT = {
  unknown_character: "No character with that name on Atherion.",
  own_account: "That character is on your own account. Pick it under “For me” instead.",
};

export function shopErrorText(e: { code?: string; message?: string } | null | undefined): string {
  if (!e) return "";
  if (e.code === "invalid_input" && (e as { field?: string }).field === "toCharacter") return SHOP_UI_TEXT.unknown_character;
  return (e.code && SHOP_ERRORS[e.code]) || e.message || "Something went wrong.";
}

/** Text of a notice (the API's own title/body win), as the shell's toast composes it. */
export function noticeText(n: ShopNotice, names: string[] = []): { title: string; body: string } {
  const what = names.length === 0 ? null : names.length === 1 ? names[0] : `${names[0]} and ${names.length - 1} more`;
  let t = "Atherion Shop";
  let b = "Something changed in your shop account.";
  switch (n.kind) {
    case "delivered":
      t = "Shop order delivered";
      b = what ? `${what} has arrived. Log in to find it in your collection, bags or mailbox.` : "Your order has arrived in game.";
      break;
    case "gift":
      t = "You received a gift";
      b = what ? `${what} is waiting for you in game.` : "A gift is waiting for you in game.";
      break;
    case "refund":
      t = "Refund processed";
      b = "The Donation Points are back in your wallet.";
      break;
    case "sale":
      t = "A wishlist item is on sale";
      b = what ? `${what} is on sale now.` : "Something on your wishlist is on sale now.";
      break;
    case "balance": // Donation Points bought, granted or earned by voting
      t = "Balance updated";
      b = "Your Donation Points balance changed. Your orders page shows the details.";
      break;
    case "preview": // "Preview in game": the worldserver shows the try-on at the next login
      t = "Preview queued";
      b = what ? `${what} will show on your character the next time you log in.` : "Your preview will show on your character the next time you log in.";
      break;
  }
  return { title: n.title || t, body: n.body || b };
}

/** Wishlist items that are on sale now (with notifySale on): part of the Shop badge (spec §13.4). */
export function wishlistOnSale(wish: ShopWishItem[], offers: ShopOffer[], now: number): ShopOffer[] {
  const on = new Set(wish.filter((w) => w.notifySale).map((w) => w.sku));
  return offers.filter((o) => on.has(o.sku) && !o.owned && !!salePct(o) && (!o.sale || countdown(o.sale.endsAt, now) !== "ended"));
}

/** The Shop tab badge: unseen notices (delivered, gifts, refunds, sales the server announced). */
export function shopBadge(unseen: number): string {
  if (unseen <= 0) return "";
  return unseen > 9 ? "9+" : String(unseen);
}

/** Drop empty filter values (what goes to the API, and the cache key). */
export function cleanQuery(q: ShopQuery): ShopQuery {
  const out: ShopQuery = {};
  if (q.cat) out.cat = q.cat;
  if (q.q && q.q.trim()) out.q = q.q.trim();
  if (q.owned !== undefined) out.owned = q.owned;
  if (q.sort && q.sort !== "featured") out.sort = q.sort;
  if (q.page && q.page > 1) out.page = q.page;
  if (q.new) out.new = true;
  if (q.sale) out.sale = true;
  if (q.origin) out.origin = q.origin;
  if (q.min !== undefined && q.min > 0) out.min = Math.floor(q.min);
  if (q.max !== undefined && q.max > 0) out.max = Math.floor(q.max);
  return out;
}

/** Character name a gift may go to (letters only, 2-24; the API checks it exists, spec §8.3). */
export const giftNameOk = (s: string) => /^\p{L}{2,24}$/u.test(s.trim());
export const GIFT_MESSAGE_MAX = 140;

/** The offer's category: by slug (bb-api names categories by slug), else by id (the mock / the launcher note). */
export function categoryOf<C extends { id: number; slug: string }>(cats: C[], o: { categorySlug?: string; categoryId: number }): C | undefined {
  return (o.categorySlug ? cats.find((c) => c.slug === o.categorySlug) : undefined) ?? cats.find((c) => c.id === o.categoryId);
}
