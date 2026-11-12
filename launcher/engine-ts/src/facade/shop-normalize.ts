// bb-api's /v1/shop JSON (as built in commit f9e6aac, server/api/crates/bb-api/src/shop/*.rs) → the UI shapes in
// shop-types.ts. bb-api was written in parallel with the launcher's shape note in the spec (§11 "CHANGED (launcher)");
// where they differ, the implemented API wins and this file adapts. Every function also accepts the UI shape itself
// (idempotent), so the in-browser mock and a future API that follows the note both pass through unchanged.
// Pure (type imports only): engine-ts/test/shop-normalize.test.ts runs it under plain Node.
import type {
  ShopCatalog,
  ShopCategory,
  ShopConfig,
  ShopFlag,
  ShopLedgerRow,
  ShopOffer,
  ShopOfferDetail,
  ShopOrder,
  ShopSuggestion,
  ShopWishItem,
} from "./shop-types";

type J = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any

/** `category-icon-mounts` / `Interface\…\category-icon-mounts.blp` / `mounts` → `mounts` (the shop-cat-<x> art key). */
export function catIconKey(icon: unknown): string | null {
  if (typeof icon !== "string" || !icon) return null;
  const file = icon.replace(/\//g, "\\").split("\\").pop()!.replace(/\.blp$/i, "");
  return file.replace(/^category-icon-/i, "").toLowerCase() || null;
}

const FLAG_KEYS: [string, ShopFlag][] = [
  ["giftable", "gift_ok"],
  ["refundable", "refund_ok"],
  ["accountUnlock", "account_unlock"],
  ["deliverToBags", "deliver_to_bags"],
  ["new", "new"],
  ["featured", "featured"],
  ["limited", "limited"],
  ["hidden", "hidden"],
];

export function normFlags(f: unknown): ShopFlag[] {
  if (Array.isArray(f)) return f as ShopFlag[];
  if (!f || typeof f !== "object") return [];
  return FLAG_KEYS.filter(([k]) => (f as J)[k] === true).map(([, v]) => v);
}

export function normCategory(c: J, i: number): ShopCategory {
  return {
    id: typeof c.id === "number" ? c.id : i + 1,
    slug: String(c.slug ?? ""),
    name: String(c.name ?? c.slug ?? ""),
    parentId: typeof c.parentId === "number" ? c.parentId : null,
    parentSlug: typeof c.parent === "string" ? c.parent : null,
    icon: catIconKey(c.icon),
    sort: typeof c.sort === "number" ? c.sort : i,
    count: typeof c.count === "number" ? c.count : undefined,
  } as ShopCategory;
}

/** One offer. bb-api: `priceDp` = list price, `salePriceDp` / `bundlePriceDp` / `finalPriceDp`, `flags` object,
 *  `category` slug, `saleLabel` / `saleEndsAt` / `discountPct`. UI: `priceDp` = what you pay, `listPriceDp` = struck. */
export function normOffer(o: J, cats: ShopCategory[] = []): ShopOffer {
  if (Array.isArray(o.flags)) {
    // the UI shape (mock, bb-api dd5cf28): bb-api repeats the list price when there is no reduction, so only a
    // higher list price is a strikethrough
    const ui = o as ShopOffer;
    const strike = ui.listPriceDp != null && ui.priceDp != null && ui.listPriceDp > ui.priceDp ? ui.listPriceDp : null;
    if (strike === ui.listPriceDp && (ui.categorySlug || !o.category)) return ui;
    return { ...ui, listPriceDp: strike, categorySlug: ui.categorySlug ?? o.category };
  }
  const list: number | null = o.priceDp ?? null;
  const pay: number | null = o.finalPriceDp ?? o.salePriceDp ?? o.bundlePriceDp ?? list;
  const slug: string | undefined = o.categorySlug ?? o.category ?? undefined;
  const cat = cats.find((c) => c.slug === slug);
  const owned = o.owned ?? null;
  const purchasable = !!o.purchasable;
  return {
    sku: String(o.sku),
    kind: o.kind,
    name: String(o.name ?? o.sku),
    categoryId: cat?.id ?? 0,
    categorySlug: slug,
    itemId: o.itemId ?? null,
    itemCount: o.itemCount ?? 1,
    quality: o.quality ?? null,
    icon: o.icon ?? null,
    art: o.art ?? null,
    priceDp: pay,
    priceVp: o.priceVp ?? null,
    listPriceDp: list != null && pay != null && list > pay ? list : null,
    sale: o.salePriceDp != null ? { label: o.saleLabel || "Sale", pct: o.discountPct ?? null, endsAt: o.saleEndsAt ?? "" } : null,
    flags: normFlags(o.flags),
    origin: o.origin,
    powerClass: o.powerClass ?? "cosmetic",
    availableFrom: o.availableFrom ?? null,
    availableTo: o.availableTo ?? null,
    maxPerAccount: o.maxPerAccount ?? null,
    createdAt: o.createdAt ?? null,
    owned,
    wishlisted: o.wishlisted ?? null,
    purchasable,
    lockedReason: o.lockedReason ?? (owned ? "owned" : !purchasable && pay == null && o.priceVp == null ? "power" : null),
  };
}

export function normCatalog(c: J): ShopCatalog {
  const categories = (c.categories ?? []).map((x: J, i: number) => normCategory(x, i));
  return {
    catalogVersion: String(c.catalogVersion ?? ""),
    page: c.page ?? 1,
    pageSize: c.pageSize ?? 24,
    total: c.total ?? (c.offers ?? []).length,
    hasMore: !!c.hasMore,
    categories,
    offers: (c.offers ?? []).map((o: J) => normOffer(o, categories)),
    offline: c.offline,
    cachedAt: c.cachedAt,
  };
}

const BONDING = ["", "Binds when picked up", "Binds when equipped", "Binds when used", "Quest item"];

/** Detail: bundle lines (owned may be null when signed out), tooltip lines from bb-api's `item`, preview flag. */
export function normDetail(o: J, cats: ShopCategory[] = []): ShopOfferDetail {
  const base = normOffer(o, cats);
  const item = o.item as J | null | undefined;
  let tooltip: string[] | undefined = Array.isArray(o.tooltip) ? o.tooltip : undefined;
  if (!tooltip) {
    tooltip = [];
    if (item) {
      if (item.bonding && BONDING[item.bonding]) tooltip.push(BONDING[item.bonding]);
      if (item.requiredLevel > 1) tooltip.push(`Requires level ${item.requiredLevel}`);
      if (item.description) tooltip.push(`"${item.description}"`);
    }
  }
  const pv = o.preview as J | null | undefined;
  return {
    ...base,
    lines: (o.lines ?? []).map((l: J) => ({ sku: l.sku, name: l.name, itemId: l.itemId ?? null, icon: l.icon ?? null, quality: l.quality ?? null, priceDp: l.priceDp ?? null, owned: !!l.owned })),
    tooltip,
    preview: pv ? { kind: pv.kind ?? (pv.inGame ? "model" : "none"), displayId: pv.displayId, ...(pv.art ? { art: pv.art } : {}) } : null,
  };
}

export function normSuggestion(s: J): ShopSuggestion {
  // bb-api: `type` = offer|category, `kind` = the offer kind
  return { kind: s.type ?? s.kind, sku: s.sku, slug: s.slug, name: s.name, categoryName: s.categoryName ?? s.category };
}

export function normConfig(c: J, mockCheckoutAllowed: boolean): ShopConfig {
  return {
    enabled: c.enabled !== false,
    testMode: !!(c.testMode ?? c.test),
    provider: String(c.provider ?? "none"),
    currencies: (c.currencies ?? []).map((x: unknown) => (typeof x === "string" ? x : String((x as J).code))),
    catalogVersion: String(c.catalogVersion ?? ""),
    urls: c.urls ?? (c.webUrl ? { shop: c.webUrl } : undefined),
    mockCheckoutAllowed: c.mockCheckoutAllowed ?? mockCheckoutAllowed,
  };
}

export function normLedgerRow(r: J): ShopLedgerRow {
  return { ...r, createdAt: r.createdAt ?? r.at, note: r.note ?? (r.test ? "test" : null) } as ShopLedgerRow;
}

/** bb-api: `canCancel` + `cancelUntil`, `canRequestRefund`, `canResend`, `gift.from` (received gifts). */
export function normOrder(o: J): ShopOrder {
  return {
    ...o,
    cancellableUntil: o.cancellableUntil ?? (o.canCancel ? (o.cancelUntil ?? null) : null),
    lines: (o.lines ?? []).map((l: J) => ({ ...l, name: l.name ?? l.sku })),
  } as ShopOrder;
}

export function normWish(w: J): ShopWishItem {
  return { sku: w.sku, addedAt: w.addedAt ?? "", notifySale: w.notifySale !== false };
}
