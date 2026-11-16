// Shop state (P20.16): wallet, config, notices badge, new-items count, wishlist, cart. One instance; the Shop page,
// the top-bar balance widget and the nav badge read it. Server-authoritative (spec §4.1): every number shown here
// comes from bb-api through the shell; the cart only holds SKUs the API prices again on checkout.
import * as engine from "./engine";
import type { CharacterFull, CommandError, ShopCategory, ShopConfig, ShopNotice, ShopOffer, ShopQuery, ShopWallet } from "./engine";
import { app } from "./app.svelte";

export type ShopView = "home" | "browse" | "detail" | "wishlist" | "orders" | "points";

/** bb-api's "New" and "Deals" categories hold no offers of their own (they are the store's dynamic tabs): the shop
 *  shows them once, as the "new" / "on sale" filters, never as a second, empty category. */
export const VIRTUAL_CATS: Record<string, ShopQuery> = { new: { new: true }, sales: { sale: true }, sale: { sale: true }, deals: { sale: true } };

export interface CatNode {
  c: ShopCategory;
  kids: ShopCategory[];
}
/** The category rail: top-level categories by sort, each with its sub-categories; the dynamic tabs and categories with
 *  nothing in them (count 0, no non-empty child) are left out. */
export function catTree(cats: ShopCategory[]): CatNode[] {
  const real = [...cats].filter((c) => !VIRTUAL_CATS[c.slug]).sort((a, b) => a.sort - b.sort);
  const isKid = (k: ShopCategory, p: ShopCategory) => (k.parentId != null && k.parentId === p.id) || (!!k.parentSlug && k.parentSlug === p.slug);
  const full = (c: ShopCategory) => c.count == null || c.count > 0;
  return real
    .filter((c) => c.parentId == null && !c.parentSlug)
    .map((p) => ({ c: p, kids: real.filter((k) => isKid(k, p) && full(k)) }))
    .filter((n) => full(n.c) || n.kids.length > 0);
}

const PUBLIC_BUILD = import.meta.env.VITE_PUBLIC_BUILD === "1";

function store(key: string): Storage | null {
  try {
    return typeof localStorage !== "undefined" ? localStorage : null;
  } catch {
    return null;
  }
}

class Shop {
  config = $state<ShopConfig | null>(null);
  /** the shop service answered at least once (config) */
  available = $state<boolean | null>(null);
  configError = $state<CommandError | null>(null);
  wallet = $state<ShopWallet | null>(null);
  unseen = $state(0);
  notices = $state<ShopNotice[]>([]);
  /** offers flagged "new" that appeared since the last Shop visit (badge part) */
  newCount = $state(0);
  wish = $state<Set<string>>(new Set());
  cart = $state<ShopOffer[]>([]);
  /** the catalog answered from the shell's cache (API unreachable): buying is off */
  offline = $state(false);
  characters = $state<CharacterFull[]>([]);

  view = $state<ShopView>("home");
  query = $state<ShopQuery>({});
  detailSku = $state<string | null>(null);
  /** checkout dialog: the cart, or one offer (quick buy / gift) */
  checkout = $state<{ lines: ShopOffer[]; gift: boolean; fromCart: boolean } | null>(null);

  private started = false;
  private seenIds = new Set<string>();

  get signedIn(): boolean {
    return !!app.session && !app.session.local;
  }
  get testMode(): boolean {
    return !!this.config?.testMode;
  }
  /** a mock provider cannot take payments in public builds (spec §9.5 + launcher note) */
  get paymentsAvailable(): boolean {
    if (!this.config) return false;
    if (this.config.provider === "none") return false;
    if (this.config.provider === "mock") return !PUBLIC_BUILD && this.config.mockCheckoutAllowed;
    return true;
  }
  get badge(): number {
    return this.unseen + this.newCount;
  }
  get cartDp(): number {
    return engine.cartTotal(this.cart);
  }
  private get acct(): string {
    return app.session?.account.name ?? "anon";
  }

  /** Once, after sign-in: config, wallet, wishlist, notices, new-items count; subscribe to the shell's poll. */
  async start() {
    if (this.started) return;
    this.started = true;
    engine.on("shop-notices", (n) => this.applyNotices(n.items, n.unseen, true));
    await this.refresh();
    void engine.shopNoticesPoll();
  }

  async refresh() {
    this.loadCart();
    try {
      this.config = await engine.shopConfig();
      this.available = true;
      this.configError = null;
    } catch (e) {
      this.configError = e as CommandError;
      this.available = (e as CommandError).code === "api_unreachable" ? null : false;
    }
    if (!this.signedIn) return;
    await Promise.all([this.refreshWallet(), this.refreshWish(), this.refreshNotices(), this.countNew()]);
    void engine.charactersGet().then((c) => (this.characters = c));
  }

  async refreshWallet() {
    try {
      this.wallet = await engine.shopWallet();
    } catch {
      /* offline: keep the last one */
    }
  }
  async refreshWish() {
    try {
      this.wish = new Set((await engine.shopWishlist()).items.map((w) => w.sku));
    } catch {
      /* keep */
    }
  }
  async refreshNotices() {
    try {
      const n = await engine.shopNotices();
      this.applyNotices(n.items, n.unseen, false);
    } catch {
      /* keep */
    }
  }

  /** New delivered / gift / refund notices while the launcher is open: an in-app toast + wallet refresh (the shell
   *  shows the Windows notification). The first fetch only records what is already there. */
  private applyNotices(items: ShopNotice[], unseen: number, live: boolean) {
    this.notices = items;
    this.unseen = unseen;
    const fresh = items.filter((n) => !n.seenAt && !this.seenIds.has(n.id));
    for (const n of items) this.seenIds.add(n.id);
    if (!live || !fresh.length) return;
    void this.refreshWallet();
    for (const n of fresh.slice(0, 3)) {
      const names = [n.name ?? (n.sku ? this.nameOf(n.sku) : "")].filter(Boolean);
      const t = engine.noticeText(n, names as string[]);
      app.toast(n.kind === "refund" ? "info" : "success", `${t.title}${names.length ? `: ${names[0]}` : ""}`);
    }
  }
  private names = new Map<string, string>();
  remember(offers: ShopOffer[]) {
    for (const o of offers) this.names.set(o.sku, o.name);
  }
  nameOf(sku: string): string {
    return this.names.get(sku) ?? "";
  }

  async markSeen() {
    if (!this.unseen) return;
    try {
      this.unseen = (await engine.shopNoticesSeen()).unseen;
      this.notices = this.notices.map((n) => ({ ...n, seenAt: n.seenAt ?? new Date().toISOString() }));
    } catch {
      /* keep */
    }
  }

  /** Offers flagged `new` that were not there at the last Shop visit (per account, this PC). bb-api sends no creation
   *  date, so the SKUs seen at the last visit are remembered instead. */
  private newSkus: string[] = [];
  async countNew() {
    let seen: string[] = [];
    try {
      seen = JSON.parse(store("x")?.getItem(`bb.shop.seenNew.${this.acct}`) ?? "[]");
    } catch {
      /* private mode / bad JSON */
    }
    try {
      const c = await engine.shopCatalog({ new: true });
      this.remember(c.offers);
      this.newSkus = c.offers.map((o) => o.sku);
      this.newCount = this.newSkus.filter((s) => !seen.includes(s)).length;
      if (app.page === "shop") this.visited();
    } catch {
      this.newCount = 0;
    }
  }
  visited() {
    this.newCount = 0;
    try {
      store("x")?.setItem(`bb.shop.seenNew.${this.acct}`, JSON.stringify(this.newSkus.slice(0, 500)));
    } catch {
      /* private mode */
    }
  }

  // ---- navigation inside the Shop page
  open(view: ShopView, q?: ShopQuery) {
    if (q?.cat && VIRTUAL_CATS[q.cat]) q = { ...VIRTUAL_CATS[q.cat], sort: q.sort };
    if (q) this.query = q;
    this.view = view;
    if (view !== "detail") this.detailSku = null;
  }
  openOffer(sku: string) {
    this.detailSku = sku;
    this.view = "detail";
  }

  // ---- wishlist
  async toggleWish(o: ShopOffer) {
    if (!this.signedIn) return app.toast("info", "Sign in to keep a wishlist.");
    const on = !this.wish.has(o.sku);
    const next = new Set(this.wish);
    if (on) next.add(o.sku);
    else next.delete(o.sku);
    this.wish = next;
    try {
      await engine.shopWishlistSet(o.sku, on, true);
      app.toast("success", on ? `${o.name} is on your wishlist. You'll hear when it goes on sale.` : `${o.name} removed from your wishlist`);
    } catch (e) {
      const back = new Set(this.wish);
      if (on) back.delete(o.sku);
      else back.add(o.sku);
      this.wish = back;
      app.toast("error", engine.shopErrorText(e as CommandError));
    }
  }

  // ---- cart (SKUs only; kept on this PC per account)
  private loadCart() {
    try {
      const raw = store("x")?.getItem(`bb.shop.cart.${this.acct}`);
      this.cart = raw ? (JSON.parse(raw) as ShopOffer[]).slice(0, 20) : [];
    } catch {
      this.cart = [];
    }
  }
  private saveCart() {
    try {
      store("x")?.setItem(`bb.shop.cart.${this.acct}`, JSON.stringify(this.cart));
    } catch {
      /* private mode: the cart lives for this run */
    }
  }
  inCart(sku: string): boolean {
    return this.cart.some((o) => o.sku === sku);
  }
  addToCart(o: ShopOffer) {
    if (this.inCart(o.sku)) return app.toast("info", `${o.name} is already in your cart.`);
    if (this.cart.length >= 20) return app.toast("warn", "A cart holds up to 20 items.");
    this.cart = [...this.cart, o];
    this.saveCart();
    app.toast("success", `${o.name} added to your cart`);
  }
  removeFromCart(sku: string) {
    this.cart = this.cart.filter((o) => o.sku !== sku);
    this.saveCart();
  }
  clearCart() {
    this.cart = [];
    this.saveCart();
  }
  buyState(o: ShopOffer, gift = false, inCartAlready = false) {
    return engine.buyState(o, { wallet: this.wallet, signedIn: this.signedIn, offline: this.offline, gift, cartDp: inCartAlready ? 0 : 0 });
  }
}

export const shop = new Shop();
