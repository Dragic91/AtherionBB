// Shop shapes (P20.16). The API's /v1/shop/* JSON as described in docs/systems/P20-shop-spec.md §11 "CHANGED (launcher):
// response shapes" — the shell passes it through unchanged, so these are both the raw and the UI types.

export type ShopKind = "vanity" | "item" | "service" | "bundle" | "points";
export type ShopOrigin = "ascension-custom" | "blizzard-model" | "bronzebeard";
export type ShopSort = "featured" | "newest" | "price_asc" | "price_desc" | "name";
export type ShopFlag = "gift_ok" | "refund_ok" | "account_unlock" | "deliver_to_bags" | "new" | "featured" | "limited" | "hidden";
export type ShopLockedReason = "owned" | "bundle_owned" | "class" | "window" | "limit" | "wallet_locked" | "power" | "signed_out";

export interface ShopCategory {
  id: number;
  slug: string;
  name: string;
  parentId?: number | null;
  /** bb-api names the parent by slug */
  parentSlug?: string | null;
  /** client category-icon key (e.g. "mounts" → shop-cat-mounts) or null */
  icon?: string | null;
  sort: number;
  count?: number;
}

export interface ShopSale {
  label: string;
  pct?: number | null;
  /** ISO end time (every promo shows its end, spec §13.6) */
  endsAt: string;
}

export interface ShopOffer {
  sku: string;
  kind: ShopKind;
  name: string;
  categoryId: number;
  categorySlug?: string;
  itemId?: number | null;
  itemCount: number;
  /** item quality 0-7 (name colour) */
  quality?: number | null;
  /** Interface\Icons file name without extension (extracted from the player's client at run time) */
  icon?: string | null;
  /** client texture path of the collection artwork, if any */
  art?: string | null;
  priceDp?: number | null;
  priceVp?: number | null;
  /** list price before the sale (strikethrough) */
  listPriceDp?: number | null;
  sale?: ShopSale | null;
  flags: ShopFlag[];
  origin: ShopOrigin;
  powerClass: string;
  availableFrom?: string | null;
  availableTo?: string | null;
  maxPerAccount?: number | null;
  createdAt?: string | null;
  /** null/absent when signed out */
  owned?: boolean | null;
  wishlisted?: boolean | null;
  purchasable: boolean;
  lockedReason?: ShopLockedReason | null;
}

export interface ShopBundleLine {
  sku: string;
  name: string;
  itemId?: number | null;
  icon?: string | null;
  quality?: number | null;
  priceDp?: number | null;
  owned: boolean;
}

export interface ShopOfferDetail extends ShopOffer {
  lines?: ShopBundleLine[];
  tooltip?: string[];
  preview?: { kind: "model" | "art" | "none"; displayId?: number; art?: string } | null;
}

export interface ShopCatalog {
  catalogVersion: string;
  page: number;
  pageSize: number;
  total: number;
  hasMore: boolean;
  categories: ShopCategory[];
  offers: ShopOffer[];
  /** set by the shell when the API was unreachable and this is the cached answer */
  offline?: boolean;
  cachedAt?: string;
}

export interface ShopQuery {
  cat?: string;
  q?: string;
  owned?: boolean;
  sort?: ShopSort;
  page?: number;
  new?: boolean;
  sale?: boolean;
  origin?: ShopOrigin;
  min?: number;
  max?: number;
}

export interface ShopSuggestion {
  kind: "offer" | "category";
  sku?: string;
  slug?: string;
  name: string;
  categoryName?: string;
}

export interface ShopWallet {
  dp: number;
  vp: number;
  promoDp: number;
  locked: boolean;
  /** orders paid but not yet delivered */
  pending: number;
  spentThisMonth?: number;
  monthlyLimit?: number | null;
}

export type ShopOrderState =
  | "created"
  | "paid"
  | "delivering"
  | "delivered"
  | "partially_delivered"
  | "failed"
  | "refund_requested"
  | "refunded"
  | "cancelled";
export type ShopLineState = "pending" | "delivered" | "skipped_owned" | "mailed" | "failed" | "refunded";

export interface ShopOrderLine {
  lineNo: number;
  sku: string;
  name: string;
  kind: ShopKind;
  itemId?: number | null;
  count: number;
  priceDp: number;
  priceVp?: number | null;
  state: ShopLineState;
  detail?: string | null;
  deliveredAt?: string | null;
}

export interface ShopOrder {
  id: string;
  state: ShopOrderState;
  surface: "ingame" | "web" | "launcher" | "gm";
  createdAt: string;
  paidAt?: string | null;
  deliveredAt?: string | null;
  totalDp: number;
  totalVp: number;
  target?: { guid: number; name: string } | null;
  gift?: { toCharacter: string | null; message?: string | null; from?: string | null } | null;
  /** Undo is possible until then (spec §8.5) */
  cancellableUntil?: string | null;
  /** bb-api: the buyer may request a refund now (14 days, unused, not a gift) */
  canRequestRefund?: boolean;
  /** bb-api: failed lines can be sent again */
  canResend?: boolean;
  test?: boolean;
  lines: ShopOrderLine[];
}

export interface ShopList<T> {
  page: number;
  hasMore: boolean;
  items: T[];
}

export interface ShopLedgerRow {
  id: number | string;
  currency: "DP" | "VP";
  delta: number;
  balanceAfter: number;
  reason: string;
  orderId?: string | null;
  paymentId?: string | null;
  note?: string | null;
  createdAt: string;
}

export interface ShopWishItem {
  sku: string;
  addedAt: string;
  notifySale: boolean;
}

export interface ShopNotice {
  id: string;
  kind: "delivered" | "gift" | "refund" | "sale" | "balance" | string;
  orderId?: string | null;
  sku?: string | null;
  /** the offer's name (bb-api) */
  name?: string | null;
  title?: string | null;
  body?: string | null;
  createdAt: string;
  seenAt?: string | null;
}

export interface ShopNotices {
  unseen: number;
  items: ShopNotice[];
}

export interface ShopPack {
  sku: string;
  dp: number;
  bonusDp: number;
  /** price in minor units (cents) */
  priceMinor: number;
  currency: string;
}

export interface ShopPacks {
  test: boolean;
  provider: string;
  packs: ShopPack[];
}

export interface ShopConfig {
  enabled: boolean;
  testMode: boolean;
  provider: string;
  currencies: string[];
  catalogVersion: string;
  urls?: { shop?: string; points?: string; orders?: string };
  /** this launcher build may open a mock checkout (private builds; spec §9.5 + launcher note) */
  mockCheckoutAllowed: boolean;
}

export interface ShopCheckout {
  paymentId: string;
  checkoutUrl: string;
  test: boolean;
  /** the system browser was opened */
  opened: boolean;
}

export type ShopPaymentState = "created" | "pending" | "succeeded" | "failed" | "cancelled" | "refunded" | "charged_back";

export interface ShopPayment {
  id: string;
  packSku: string;
  amountMinor: number;
  currency: string;
  dp: number;
  bonusDp: number;
  state: ShopPaymentState;
  test: boolean;
  createdAt: string;
}

export interface NewShopOrder {
  lines: { sku: string }[];
  target?: { guid: number };
  gift?: { toCharacter: string; message?: string };
  /** UUIDv4, one per purchase attempt (a retry reuses it: the API returns the same order) */
  idemKey: string;
}
