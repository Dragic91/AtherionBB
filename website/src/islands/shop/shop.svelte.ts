// Shared state of the shop islands (P20 spec §13.3): session, shop config, wallet, cart (this browser), wishlist set.
// Every island on a shop page imports this one module, so the balance bar, cards and pages stay in step. Prices,
// balances and ownership always come from bb-api (/api/v1/shop/*); the cart only remembers SKUs.
import { ApiError, errorText, getSession, request, type Session } from '../api.ts';
import { toast } from '../toast.ts';

export interface Traits { giftable: boolean; refundable: boolean; accountUnlock: boolean; deliverToBags: boolean; new: boolean; featured: boolean; limited: boolean }
export interface Offer {
  sku: string; kind: 'vanity' | 'item' | 'service' | 'bundle'; name: string; quality: number; itemId: number | null; itemCount: number; icon: string | null;
  category: string | null; categoryName: string | null; service: string | null; powerClass: string; origin: string;
  priceDp: number | null; priceVp: number | null; salePriceDp: number | null; saleEndsAt: string | null; saleLabel: string | null; discountPct: number | null;
  bundlePriceDp: number | null; ownedLines: string[]; finalPriceDp: number | null; lineCount: number; availableTo: string | null; maxPerAccount: number | null;
  allowableClass: number; flags: string[]; traits: Traits; listPriceDp: number | null; owned: boolean | null; wishlisted: boolean | null; purchasable: boolean;
}
export interface Category { slug: string; name: string; icon: string | null; parent: string | null; count: number }
export interface Catalog { catalogVersion: string; total: number; page: number; pageSize: number; hasMore: boolean; offers: Offer[]; categories: Category[] }
export interface ShopConfig { enabled: boolean; test: boolean; provider: string; paymentsAvailable: boolean; refundDays: number; cancelSecs: number; maxLines: number; giftMessageMax: number }
export interface Wallet { dp: number; vp: number; promoDp: number; locked: boolean; pending: number; unseenNotices: number; spentThisMonth: number; monthlyLimit: number | null; test: boolean }
/**
 * Client art of builds that show it (src/lib/art.ts shopArt(); null in every other build): `cats` = client Store-tab
 * category icons, `banners` = captured mount renders (matched to offers by name), `sides` = captured category cutout
 * renders, `scenes` = loading-screen paintings used as card/hero backdrops, `renders` = sku → "c" card / "h" hero /
 * "x" transparent cutout / "m" 3D model from the per-offer render pipeline (assets-private/shop-renders, P20 renders agent).
 */
export interface ShopArt { base: string; dp: boolean; vp: boolean; promo: boolean; cats: string[]; banners: string[]; sides: string[]; scenes: string[]; renders: Record<string, string> }

export const shop = $state({
  ready: false,
  session: null as Session | null,
  config: null as ShopConfig | null,
  wallet: null as Wallet | null,
  cart: [] as string[],
  wish: new Set<string>(),
  error: '',
  /** offers seen on this page, by sku (the cart drawer shows them without another request) */
  known: {} as Record<string, Offer>,
  /** cart drawer: open + the sku just added */
  drawer: false,
  /** mannequin of armor renders (male / female), remembered per viewer: setGender() */
  gender: 'male' as 'male' | 'female',
  added: '',
});

const catalogs = new Map<string, Promise<Catalog>>();
/** A GET the page shell started early (inline script in ShopLayout), handed over once; null when there is none. */
export function takeEarly(path: string): Promise<unknown> | null {
  const w = window as unknown as { __bbEarly?: Record<string, Promise<unknown>> };
  const p = w.__bbEarly?.[path] ?? null;
  if (p) delete w.__bbEarly![path];
  return p;
}
/** GET /shop/catalog?<q>, shared by the islands of one page (the home hero and the home rows ask for the same list). */
export function catalog(q: string): Promise<Catalog> {
  let p = catalogs.get(q);
  if (!p) {
    // the page shell may have started this exact request before the islands loaded (window.__bbEarly, ShopLayout `early`)
    const early = takeEarly(`/shop/catalog?${q}`) as Promise<Catalog | null> | null;
    p = (early ? early.then((c) => c ?? request<Catalog>('GET', `/shop/catalog?${q}`)) : request<Catalog>('GET', `/shop/catalog?${q}`)).then((c) => { for (const o of c.offers) shop.known[o.sku] = o; return c; });
    p.catch(() => catalogs.delete(q));
    catalogs.set(q, p);
  }
  return p;
}

const CART = 'bb:shop:cart';
const read = () => { try { return JSON.parse(localStorage.getItem(CART) ?? '[]') as string[]; } catch { return []; } };
const save = () => { try { localStorage.setItem(CART, JSON.stringify(shop.cart)); } catch { /* storage blocked: cart lives for this page */ } };

let booting: Promise<void> | null = null;
/** Load session + config + wallet once per page (every island calls it). */
export function boot(): Promise<void> {
  booting ??= (async () => {
    shop.cart = read();
    loadGender();
    try {
      // only ask for a session when this browser has signed in before (site.ts hint): no 401 noise for visitors
      let hinted = false;
      try { hinted = localStorage.getItem('bb:signed-in') === '1'; } catch { /* storage blocked */ }
      const [s, c] = await Promise.all([hinted ? getSession().catch(() => null) : Promise.resolve(null), request<ShopConfig>('GET', '/shop/config')]);
      shop.session = s;
      shop.config = c;
      if (s && c.enabled) await refreshWallet();
    } catch (e) {
      shop.error = errorText(e);
    } finally {
      shop.ready = true;
    }
  })();
  return booting;
}

export async function refreshWallet() {
  if (!shop.session) return;
  try { shop.wallet = await request<Wallet>('GET', '/shop/wallet'); } catch { /* keep the last value */ }
}

export function loginHref() {
  return `/account/login/?next=${encodeURIComponent(location.pathname + location.search)}`;
}

export function addToCart(o: Offer) {
  if (o.kind !== 'item' && shop.cart.includes(o.sku)) { toast('info', `${o.name} is already in your cart.`); return; }
  if (shop.cart.length >= (shop.config?.maxLines ?? 20)) { toast('warn', 'Your cart is full.'); return; }
  shop.cart = [...shop.cart, o.sku];
  shop.known[o.sku] = o;
  save();
  shop.added = o.sku;
  shop.drawer = true; // the shop bar's cart drawer opens with the line highlighted (no toast on top of it)
}
export function removeFromCart(sku: string, all = false) {
  const i = shop.cart.indexOf(sku);
  shop.cart = all ? shop.cart.filter((s) => s !== sku) : shop.cart.filter((_, j) => j !== i);
  save();
}
export function clearCart() { shop.cart = []; save(); }

export async function toggleWish(o: Offer): Promise<boolean | null> {
  if (!shop.session) { location.assign(loginHref()); return null; }
  const on = !(o.wishlisted ?? shop.wish.has(o.sku));
  try {
    await request(on ? 'PUT' : 'DELETE', `/shop/wishlist/${encodeURIComponent(o.sku)}`, on ? { notifySale: true } : undefined);
    if (on) shop.wish.add(o.sku); else shop.wish.delete(o.sku);
    shop.wish = new Set(shop.wish);
    toast('success', on ? `${o.name} is on your wishlist. We tell you when it goes on sale.` : `${o.name} removed from your wishlist.`);
    return on;
  } catch (e) { toast('error', errorText(e)); return null; }
}

export const idem = () => (crypto.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2)}`);

/** Quick buy / cart checkout: one POST, then an Undo toast for the cancel window (spec §8.5). */
export async function placeOrder(body: { lines: Array<{ sku: string; currency?: 'DP' | 'VP' }>; target?: { guid: number }; gift?: { toCharacter: string; message?: string } }) {
  const order = await request<Order>('POST', '/shop/orders', { ...body, idemKey: idem() });
  await refreshWallet();
  return order;
}

export async function cancelOrder(id: string) {
  const o = await request<Order>('POST', `/shop/orders/${id}/cancel`);
  await refreshWallet();
  return o;
}

export interface OrderLine { lineNo: number; sku: string; kind: string; name: string; icon: string | null; quality: number | null; count: number; priceDp: number; priceVp: number; state: string; deliveredAt: string | null; detail: string | null; refundable: boolean }
export interface Order {
  id: string; state: string; surface: string; createdAt: string; paidAt: string | null; deliveredAt: string | null; totalDp: number; totalVp: number;
  target: { guid: number; name: string | null } | null; gift: { toCharacter: string | null; message: string | null; from: string | null } | null; lines: OrderLine[];
  canCancel: boolean; cancelUntil: string | null; canRequestRefund: boolean; refundUntil: string | null; canResend: boolean;
}

// ----------------------------------------------------------------------------------------------- formatting

const nf = new Intl.NumberFormat('en-US');
export const num = (n: number) => nf.format(n);
export const money = (minor: number, cur = 'USD') => new Intl.NumberFormat('en-US', { style: 'currency', currency: cur }).format(minor / 100);
export const date = (iso: string) => new Date(iso).toLocaleString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' });

/** "2 d 4 h", "3 h 12 min", "12 min 30 s" until `iso` (honest countdown: the real end time, never reset). */
export function left(iso: string, now = Date.now()): string {
  const s = Math.max(0, Math.floor((Date.parse(iso) - now) / 1000));
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
  if (d > 0) return `${d} d ${h} h`;
  if (h > 0) return `${h} h ${m} min`;
  return `${m} min ${s % 60} s`;
}

/** A clock that ticks once a second while a countdown is on screen. */
export const clock = $state({ now: Date.now() });
let ticking = false;
export function tick() {
  if (ticking || typeof window === 'undefined') return;
  ticking = true;
  setInterval(() => { if (document.visibilityState === 'visible') clock.now = Date.now(); }, 1000);
}

export const KIND: Record<string, string> = { vanity: 'Collection unlock', item: 'Item', service: 'Character service', bundle: 'Bundle' };
export const ORIGIN: Record<string, string> = { 'ascension-custom': 'Custom design', 'blizzard-model': 'Blizzard model', bronzebeard: 'Realm original' };
export const STATE: Record<string, string> = {
  created: 'Created', paid: 'Paid, waiting for delivery', delivering: 'Delivering', delivered: 'Delivered', partially_delivered: 'Partly delivered', failed: 'Delivery failed',
  refund_requested: 'Refund requested', refunded: 'Refunded', cancelled: 'Cancelled', pending: 'Pending', skipped_owned: 'Already owned', mailed: 'Sent by mail',
  succeeded: 'Paid', charged_back: 'Charged back',
};
export const CLASS_NAMES = ['Warrior', 'Paladin', 'Hunter', 'Rogue', 'Priest', 'Death Knight', 'Shaman', 'Mage', 'Warlock', '', 'Druid'];

/** Icon URL of an item icon in builds with client art (null otherwise: the card shows its neutral glyph). */
export const iconUrl = (art: ShopArt | null, icon: string | null) => (art && icon ? `${art.base}shop-icon-${icon.replace(/_/g, '-')}.webp` : null);
export const catUrl = (art: ShopArt | null, icon: string | null) => {
  // The catalog sends the client texture path (Interface\AddOns\AwAddons\Textures\Collections\category-icon-hot).
  const k = icon?.split(/[\\/]/).pop()?.replace(/\.blp$/i, '').replace(/^category-icon-/i, '').toLowerCase();
  return art && k && art.cats.includes(k) ? `${art.base}shop-cat-${k}.webp` : null;
};
/** Promo tile art for an offer whose name matches a captured mount render (private builds only). */
export function bannerFor(art: ShopArt | null, name: string): string | null {
  if (!art) return null;
  const n = name.toLowerCase().replace(/[^a-z ]/g, '').replace(/\s+/g, '-');
  const hit = art.banners.find((b) => n.includes(b));
  return hit ? `${art.base}shop-banner-${hit}.webp` : null;
}

// ----------------------------------------------------------------------------------------------- art direction

/** Backdrop painting per category (client loading screens; private builds only) and per name keyword (wins). */
const SCENE_CAT: Record<string, string> = {
  mounts: 'ls-eastern-kingdoms', pets: 'ls-zulgurub', toys: 'ls-gnomeregan', appearances: 'ls-blackwing-lair', weapons: 'ls-blackwing-lair',
  armor: 'ls-scholomance', convenience: 'ls-deeprun-tram', services: 'ls-uldaman', guild: 'ls-alterac-valley', bundles: 'ls-blackrock-depths',
  'bazaar-tokens': 'ls-blackrock-depths',
  // bb-api's live slugs (the short ones above are the mock's)
  'character-services': 'ls-uldaman', 'guild-services': 'ls-alterac-valley', 'spell-visuals': 'ls-blackwing-lair', 'misc-appearances': 'ls-blackwing-lair',
  'pet-cosmetics': 'ls-zulgurub', 'scrolls-and-tomes': 'ls-deeprun-tram', 'lp-items': 'ls-deeprun-tram',
};
const SCENE_WORD: Array<[RegExp, string]> = [
  [/blizzard|snow|frost|glacial|ice|winter/i, 'ls-snowgrave'], [/fire|flam|molten|ember|infern/i, 'ls-molten-core'], [/fel|nightmar|risen|shadow|dusk|catacomb/i, 'ls-scholomance'],
  [/serpent|cloud|celestial|sky/i, 'ls-kalimdor'], [/jungle|wave|fish|turtle|raptor|tiger/i, 'ls-zulgurub'], [/iron|engineer|goggle|mech|gyro|hopper/i, 'ls-gnomeregan'],
  [/arcane|mage|crystal|rune|blink/i, 'ls-naxxramas'], [/silver hand|charger|paladin|altar/i, 'ls-blackrock-spire'],
];
/** Category cutout render (captured Store sidebar art) for category tiles. */
export const SIDE_CAT: Record<string, string> = {
  mounts: 'mount', pets: 'pet', toys: 'toy', appearances: 'vanity', weapons: 'vanity', armor: 'oldvanity', convenience: 'hearthstone',
  guild: 'item', bundles: 'featured', 'bazaar-tokens': 'progressionbag', services: 'special',
  'character-services': 'special', 'guild-services': 'item', 'spell-visuals': 'vanity', 'misc-appearances': 'oldvanity', 'pet-cosmetics': 'pet',
  'scrolls-and-tomes': 'item', 'lp-items': 'item',
};
/** Lucide glyph standing in for product art in builds without client art. */
export const GLYPH: Record<string, 'star' | 'package' | 'shield' | 'gift' | 'coins' | 'key' | 'user'> = { bundles: 'package', services: 'user', guild: 'shield', 'character-services': 'user', 'guild-services': 'shield', 'bazaar-tokens': 'coins', convenience: 'key', toys: 'gift' };

export interface Visual { kind: 'render' | 'banner' | 'icon'; img: string | null; scene: string | null; icon: string | null; model: string | null; cut?: boolean }
type Look = { sku: string; name: string; icon: string | null; category: string | null; kind?: string };
/**
 * How an offer is pictured (most specific first): its own render from the client model (card or hero), a captured
 * mount render matched by name, else its item icon large in a quality frame over the category's painting. Builds
 * without client art get { kind: 'icon', all null } and render the neutral category surface + glyph.
 */
export function visual(art: ShopArt | null, o: Look, size: 'card' | 'hero' = 'card', variant: Variant = 'male'): Visual {
  const none: Visual = { kind: 'icon', img: null, scene: null, icon: null, model: null };
  if (!art) return none;
  const all = art.renders[o.sku] ?? '';
  // armor offers have a female variant (upper-case flags, files with -f); fall back to the default render per file kind
  const fem = variant === 'female' && /[CH]/.test(all);
  const r = fem ? all.replace(/[a-z]/g, '').toLowerCase() : all.replace(/[A-Z]/g, '');
  const sfx = fem ? '-f' : '';
  const model = r.includes('m') ? `${art.base}shop-render-${o.sku}${sfx}.glb` : null;
  const key = SCENE_WORD.find(([re]) => re.test(o.name))?.[1] ?? SCENE_CAT[o.category ?? ''] ?? 'ls-eastern-kingdoms';
  const scene = art.scenes.includes(key) ? `${art.base}${key}${size === 'card' ? '-sm' : ''}.webp` : null;
  // hero/card are the complete look (round 2: cutouts are clean but carry no additive glows), so the transparent cutout
  // over the category painting is used only when an offer has no hero render
  if (size === 'hero' && !r.includes('h') && r.includes('x')) return { ...none, kind: 'render', img: `${art.base}shop-render-${o.sku}-cut${sfx}.webp`, scene, model, cut: true };
  const want = size === 'hero' ? 'h' : 'c';
  const alt = size === 'hero' ? 'c' : 'h';
  const pick = r.includes(want) ? want : r.includes(alt) ? alt : '';
  if (pick) return { ...none, kind: 'render', img: `${art.base}shop-render-${o.sku}-${pick === 'h' ? 'hero' : 'card'}${sfx}.webp`, model };
  const b = bannerFor(art, o.name) ?? (o.kind === 'bundle' && art.promo ? `${art.base}shop-promo.webp` : null);
  if (b) return { ...none, kind: 'banner', img: size === 'card' ? b.replace(/\.webp$/, '-sm.webp') : b, model };
  return { ...none, scene, icon: iconUrl(art, o.icon), model };
}
/** True when the offer has renders on the female mannequin too (armor offers). */
export const hasFemale = (art: ShopArt | null, sku: string) => !!art && /[CH]/.test(art.renders[sku] ?? '');

export type Variant = 'male' | 'female';
const GENDER = 'bb:shop:mannequin';
/** Mannequin for armor pictures and the 3D try-on: the viewer's last choice on this device (localStorage). */
export function setGender(g: Variant) {
  shop.gender = g;
  try { localStorage.setItem(GENDER, g); } catch { /* storage blocked: the choice lasts for this page */ }
}
export function loadGender() {
  try { if (localStorage.getItem(GENDER) === 'female') shop.gender = 'female'; } catch { /* storage blocked */ }
}
export const sideUrl = (art: ShopArt | null, cat: string) => (art && SIDE_CAT[cat] && art.sides.includes(SIDE_CAT[cat]) ? `${art.base}shop-side-${SIDE_CAT[cat]}.webp` : null);

export function apiErr(e: unknown): string {
  if (e instanceof ApiError && e.code === 'insufficient_funds') return `${e.message}. Get more Donation Points on the Points page.`;
  return errorText(e);
}
