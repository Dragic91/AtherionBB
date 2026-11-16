// In-browser mock of bb-api's /v1/shop/* as the shell forwards it (spec §11 + the launcher shape note), for design
// review, screenshots, axe and the shop UI tests (scripts/shop-test.mjs). Same function names/signatures as the real
// facade ($engine/facade). Nothing here touches the network.
//
// Content: the curated demo offers below are real store items named in the spec's evidence (§1.2, §1.6: the Alpha Founder
// bundles at 100 / 200 DP, the service potions, Bazaar Token bundles, Book of Ascension, Battle Horn, Lootbot 3000,
// Wondrous Wisdomball) and well-known mounts. Every other price is a MOCK value (the live per-item prices were not
// archived, spec §1.7). Icons are the items' real Interface\Icons names (dev copies: static/client-art/shopicon-*).
// ?fresh=1 (scripts/shots.mjs FRESH=1): what a new real account sees with the real engine: no friends, no Discord invite
// configured, no notices, no shop notices. Without it the mock keeps its demo people/data for UI work and the UI tests.
export const FRESH = typeof location !== "undefined" && new URLSearchParams(location.search).has("fresh");
import type {
  CommandError,
  EngineEvents,
  NewShopOrder,
  ShopCatalog,
  ShopCategory,
  ShopCheckout,
  ShopConfig,
  ShopLedgerRow,
  ShopList,
  ShopNotice,
  ShopNotices,
  ShopOffer,
  ShopOfferDetail,
  ShopOrder,
  ShopPacks,
  ShopPayment,
  ShopQuery,
  ShopSuggestion,
  ShopWallet,
  ShopWishItem,
} from "./types";
import { cleanQuery, salePct } from "$engine/facade/shop-logic";
import { characters } from "./mock-data";
import LIVE from "./mock-shop-live.json";

type Emit = <K extends keyof EngineEvents>(event: K, payload: EngineEvents[K]) => void;
let emit: Emit = () => {};
/** mock.ts hands over its event emitter (shop-notices). */
export function setShopEmitter(e: Emit) {
  emit = e;
}
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));
const clone = <T>(v: T): T => structuredClone(v);
const fail = (code: string, message: string, field?: string): CommandError => ({ code, message, ...(field ? { field } : {}) }) as CommandError;
const iso = (ms: number) => new Date(ms).toISOString();
const NOW = Date.now();
const H = 3600_000;
const D = 24 * H;

// The live category tree and catalog (scripts/shop-snapshot.mjs → mock-shop-live.json, read-only GETs of bb-api): the
// curated offers above the snapshot carry the demo states (sale, new, owned, locked, wishlist, bundles); the snapshot
// fills every category with the real items so the rail counts and the grids match what a player sees.
const CATEGORIES: ShopCategory[] = LIVE.categories.map((c) => ({ ...c }));
const catBy = (slug: string) => CATEGORIES.find((c) => c.slug === slug)!;
/** A category and its ancestors (bb-api counts an offer in every category of its lineage). */
function lineage(id: number): number[] {
  const out: number[] = [];
  for (let c = CATEGORIES.find((x) => x.id === id); c; c = c.parentId ? CATEGORIES.find((x) => x.id === c!.parentId) : undefined) out.push(c.id);
  return out;
}

type Mk = Partial<ShopOffer> & Pick<ShopOffer, "sku" | "name" | "categoryId"> & { lines?: ShopOfferDetail["lines"]; tooltip?: string[] };
const offer = (o: Mk): ShopOffer & { lines?: ShopOfferDetail["lines"]; tooltip?: string[] } => ({
  kind: "vanity",
  itemCount: 1,
  flags: [],
  origin: "ascension-custom",
  powerClass: "cosmetic",
  purchasable: true,
  owned: false,
  wishlisted: false,
  createdAt: iso(NOW - 40 * D),
  ...o,
  categorySlug: CATEGORIES.find((c) => c.id === o.categoryId)?.slug,
});
const C = (slug: string) => catBy(slug).id;

const SALE_WV = { label: "Winter Veil sale", pct: 20, endsAt: iso(NOW + 2 * D + 5 * H) };
const SALE_HE = { label: "Hallow's End: Bazaar Tokens half price", pct: 50, endsAt: iso(NOW + 19 * H + 42 * 60_000) };
const INITIAL: ReturnType<typeof offer>[] = [
  offer({ sku: "mount-swift-spectral-tiger", name: "Reins of the Swift Spectral Tiger", categoryId: C("mounts"), itemId: 49284, quality: 4, icon: "Ability_Mount_SpectralTiger", priceDp: 40, listPriceDp: 50, sale: SALE_WV, flags: ["featured", "gift_ok", "account_unlock"], origin: "blizzard-model", wishlisted: true, tooltip: ["Binds when picked up", "Use: Teaches you how to summon this mount.", "Account-wide: every character on Atherion can ride it."] }),
  offer({ sku: "mount-big-battle-bear", name: "Reins of the Big Battle Bear", categoryId: C("mounts"), itemId: 38576, quality: 4, icon: "Ability_Mount_BigBlizzardBear", priceDp: 35, flags: ["featured", "new", "gift_ok", "account_unlock"], origin: "blizzard-model", createdAt: iso(NOW - 3 * D), tooltip: ["Binds when picked up", "Use: Teaches you how to summon this mount."] }),
  offer({ sku: "mount-savage-raptor", name: "Savage Raptor", categoryId: C("mounts"), quality: 4, icon: "Ability_Mount_Raptor", priceDp: 30, flags: ["featured", "gift_ok", "account_unlock"], origin: "blizzard-model" }),
  offer({ sku: "mount-celestial-steed", name: "Celestial Steed", categoryId: C("mounts"), itemId: 54811, quality: 4, icon: "Ability_Mount_CelestialHorse", priceDp: 45, flags: ["new", "limited", "gift_ok", "account_unlock"], availableTo: iso(NOW + 6 * D), origin: "blizzard-model", createdAt: iso(NOW - 1 * D), wishlisted: true }),
  offer({ sku: "mount-riding-turtle", name: "Riding Turtle", categoryId: C("mounts"), itemId: 23720, quality: 4, icon: "Ability_Hunter_Pet_Turtle", priceDp: 20, flags: ["gift_ok", "account_unlock"], origin: "blizzard-model", owned: true, purchasable: false, lockedReason: "owned" }),
  offer({ sku: "pet-baby-blizzard-bear", name: "Baby Blizzard Bear", categoryId: C("pets"), itemId: 44819, quality: 3, icon: "INV_Pet_BabyBlizzardBear", priceDp: 10, flags: ["gift_ok", "account_unlock"], origin: "blizzard-model" }),
  offer({ sku: "pet-rikkis-pith-helmet", name: "Rikki's Pith Helmet", categoryId: C("pets"), itemId: 176142, quality: 3, icon: "INV_Helmet_31", priceDp: 12, flags: ["gift_ok", "account_unlock"], origin: "ascension-custom" }),
  offer({ sku: "toy-wondrous-wisdomball", name: "Wondrous Wisdomball", categoryId: C("toys"), quality: 3, icon: "INV_Misc_Orb_05", priceDp: 8, flags: ["gift_ok", "account_unlock"], origin: "ascension-custom" }),
  offer({ sku: "toy-battle-horn", name: "Battle Horn", categoryId: C("toys"), quality: 3, icon: "INV_Misc_Horn_02", priceDp: 6, flags: ["gift_ok", "account_unlock"], origin: "ascension-custom" }),
  offer({ sku: "app-lamplighters-torch", name: "Lamplighter's Torch", categoryId: C("weapons"), itemId: 210732, quality: 4, icon: "INV_Torch_Lit", priceDp: 12, flags: ["gift_ok", "account_unlock"], origin: "ascension-custom" }),
  offer({ sku: "app-tabard-of-the-forge", name: "Guard Tabard of the Forge", categoryId: C("misc-appearances"), quality: 3, icon: "INV_Misc_Tabardpvp_01", priceDp: 9, flags: ["gift_ok", "account_unlock"], origin: "bronzebeard", purchasable: false, lockedReason: "class", createdAt: iso(NOW - 2 * D) }),
  offer({ sku: "conv-book-of-ascension", name: "Book of Ascension", categoryId: C("convenience"), kind: "item", itemId: 98457, quality: 4, icon: "INV_Misc_Book_11", art: "Interface\\AddOns\\AwAddons\\Textures\\Collections\\bookofascension", priceDp: 25, flags: ["account_unlock"], powerClass: "convenience" }),
  offer({ sku: "conv-lootbot-3000", name: "Lootbot 3000", categoryId: C("convenience"), quality: 3, icon: "INV_Misc_EngGizmos_17", priceDp: 15, flags: ["gift_ok", "account_unlock"], powerClass: "convenience" }),
  offer({ sku: "svc-race-change", name: "Race Change Potion", categoryId: C("character-services"), kind: "service", itemId: 200001, quality: 6, priceDp: 20, flags: [], powerClass: "service", origin: "bronzebeard", tooltip: ["Changes your character's race at the next login.", "Log out to apply."] }),
  offer({ sku: "svc-faction-change", name: "Faction Change Potion", categoryId: C("character-services"), kind: "service", itemId: 910200, quality: 6, priceDp: 25, flags: [], powerClass: "service", origin: "bronzebeard", tooltip: ["Changes faction (includes race) at the next login."] }),
  offer({ sku: "svc-customization", name: "Customization Potion", categoryId: C("character-services"), kind: "service", itemId: 910201, quality: 6, priceDp: 10, flags: [], powerClass: "service", origin: "bronzebeard" }),
  offer({ sku: "svc-guild-rename", name: "Guild Rename Scroll", categoryId: C("guild-services"), kind: "service", itemId: 98485, quality: 6, priceDp: 15, flags: [], powerClass: "service", origin: "bronzebeard" }),
  offer({ sku: "bt-25", name: "25 Bazaar Tokens", categoryId: C("bazaar-tokens"), kind: "item", itemId: 778025, itemCount: 1, quality: 1, icon: "Spell_Shadow_Teleport", priceDp: 2, flags: ["gift_ok"], powerClass: "currency" }),
  offer({ sku: "bt-100", name: "100 Bazaar Tokens", categoryId: C("bazaar-tokens"), kind: "item", itemId: 777800, quality: 1, icon: "Spell_Shadow_Teleport", priceDp: 8, flags: ["gift_ok"], powerClass: "currency" }),
  offer({ sku: "bt-500", name: "500 Bazaar Tokens", categoryId: C("bazaar-tokens"), kind: "item", itemId: 778023, quality: 1, icon: "Spell_Shadow_Teleport", priceDp: 35, flags: ["gift_ok"], powerClass: "currency" }),
  offer({ sku: "bt-1000", name: "1000 Bazaar Tokens", categoryId: C("bazaar-tokens"), kind: "item", itemId: 778022, quality: 1, icon: "Spell_Shadow_Teleport", priceDp: 33, listPriceDp: 65, sale: SALE_HE, flags: ["gift_ok"], powerClass: "currency" }),
  offer({
    sku: "bundle-bb-alpha-founder", name: "Alpha Founder Bundle", categoryId: C("bundles"), kind: "bundle", quality: 4, icon: "INV_Misc_Gift_05", priceDp: 100, flags: ["featured", "gift_ok"], origin: "bronzebeard",
    lines: [
      { sku: "pet-rikkis-pith-helmet", name: "Rikki's Pith Helmet", itemId: 176142, icon: "INV_Helmet_31", quality: 3, priceDp: 12, owned: false },
      { sku: "mount-explorers-jungle-hopper", name: "Keys to the Explorer's Jungle Hopper", itemId: 196728, icon: "INV_Misc_Key_14", quality: 4, priceDp: 60, owned: false },
      { sku: "app-lamplighters-torch", name: "Lamplighter's Torch", itemId: 210732, icon: "INV_Torch_Lit", quality: 4, priceDp: 12, owned: false },
    ],
  }),
  offer({
    sku: "bundle-bb-alpha-masters-founder", name: "Alpha Master's Founder Bundle", categoryId: C("bundles"), kind: "bundle", quality: 5, icon: "INV_Box_02", priceDp: 200, flags: ["gift_ok"], origin: "bronzebeard",
    lines: [
      { sku: "pet-rikkis-pith-helmet", name: "Rikki's Pith Helmet", itemId: 176142, icon: "INV_Helmet_31", quality: 3, priceDp: 12, owned: false },
      { sku: "mount-explorers-jungle-hopper", name: "Keys to the Explorer's Jungle Hopper", itemId: 196728, icon: "INV_Misc_Key_14", quality: 4, priceDp: 60, owned: false },
      { sku: "app-lamplighters-torch", name: "Lamplighter's Torch", itemId: 210732, icon: "INV_Torch_Lit", quality: 4, priceDp: 12, owned: false },
      { sku: "toy-bronzebeard-travel-guide", name: "Original 9 Classes - Travel Guide", itemId: 397318, icon: "INV_Misc_Note_02", quality: 4, priceDp: null, owned: true },
    ],
  }),
];

type LiveRow = [string, string, number, string | null, number | null, number | null, number | null, ShopOffer["kind"], ShopOffer["origin"], string, string | null, number];
type Line = Omit<NonNullable<ShopOfferDetail["lines"]>[number], "owned">;
/** every offer of the live snapshot, as listed */
const LIVE_ALL = (LIVE.rows as LiveRow[]).map(([sku, name, categoryId, icon, quality, priceDp, itemId, kind, origin, flags]) => {
  const lines = (LIVE.bundles as Record<string, Line[] | undefined>)[sku];
  return offer({ sku, name, categoryId, icon: icon ?? undefined, quality: quality ?? undefined, priceDp: priceDp ?? undefined, itemId: itemId ?? undefined, kind, origin, flags: flags ? (flags.split(",") as ShopOffer["flags"]) : [], ...(lines ? { lines: lines.map((l) => ({ ...l, owned: false })) } : {}) });
});
{
  // default: the curated offers + the snapshot, less one item per curated offer of the same category (the same item
  // when it is in the snapshot), so each category count stays the live count
  const curated = new Set<number | string>([...INITIAL.map((o) => o.itemId ?? 0).filter(Boolean), ...INITIAL.map((o) => o.name.toLowerCase())]);
  const left = new Map<number, number>();
  for (const o of INITIAL) left.set(o.categoryId, (left.get(o.categoryId) ?? 0) + 1);
  const same = LIVE_ALL.filter((o) => (o.itemId && curated.has(o.itemId)) || curated.has(o.name.toLowerCase()));
  for (const o of same) left.set(o.categoryId, (left.get(o.categoryId) ?? 0) - 1);
  for (const o of LIVE_ALL) {
    if (same.includes(o)) continue;
    if ((left.get(o.categoryId) ?? 0) > 0) {
      left.set(o.categoryId, left.get(o.categoryId)! - 1);
      continue;
    }
    INITIAL.push(o);
  }
}

// ------------------------------------------------------------------ state
// "live": only the snapshot, exactly what the live store lists (no demo sale / new / featured / owned states)
type Scenario = "default" | "offline" | "lowfunds" | "locked" | "empty" | "disabled" | "public" | "live";
let scenario: Scenario = "default";
let frozen = false;
let offers = clone(INITIAL);
let wallet: ShopWallet = { dp: 120, vp: 10, promoDp: 0, locked: false, pending: 0, spentThisMonth: 35, monthlyLimit: null };
let wish: ShopWishItem[] = [
  { sku: "mount-swift-spectral-tiger", addedAt: iso(NOW - 9 * D), notifySale: true },
  { sku: "mount-celestial-steed", addedAt: iso(NOW - 2 * D), notifySale: true },
];
let orders: ShopOrder[] = [
  { id: "01JC9ZPA3QX4WN8M2E7RB5TF6K", state: "delivered", surface: "web", createdAt: iso(NOW - 2 * D - 3 * H), paidAt: iso(NOW - 2 * D - 3 * H), deliveredAt: iso(NOW - 2 * D - 3 * H + 6000), totalDp: 8, totalVp: 0, gift: { toCharacter: "Hildegard", message: "For the forge!" }, test: true, lines: [{ lineNo: 1, sku: "bt-100", name: "100 Bazaar Tokens", kind: "item", itemId: 777800, count: 1, priceDp: 8, state: "mailed", detail: "Sent by mail to Hildegard", deliveredAt: iso(NOW - 2 * D - 3 * H + 6000) }] },
  { id: "01JC2H7XKQ0V5S9T3D4MNYB8RW", state: "delivered", surface: "launcher", createdAt: iso(NOW - 6 * D), paidAt: iso(NOW - 6 * D), deliveredAt: iso(NOW - 6 * D + 4000), totalDp: 20, totalVp: 0, target: { guid: 1, name: "Thorgrim" }, test: true, lines: [{ lineNo: 1, sku: "mount-riding-turtle", name: "Riding Turtle", kind: "vanity", itemId: 23720, count: 1, priceDp: 20, state: "delivered", detail: "Added to your collection", deliveredAt: iso(NOW - 6 * D + 4000) }] },
];
let payments: ShopPayment[] = [{ id: "01JBYQ4M7TR2C8ZK5V0X3N9EHD", packSku: "pack-25", amountMinor: 2500, currency: "USD", dp: 25, bonusDp: 5, state: "succeeded", test: true, createdAt: iso(NOW - 8 * D) }];
let ledger: ShopLedgerRow[] = [
  { id: 4, currency: "DP", delta: -8, balanceAfter: 120, reason: "gift_sent", orderId: orders[0].id, createdAt: orders[0].createdAt, note: "test" },
  { id: 3, currency: "DP", delta: -20, balanceAfter: 128, reason: "purchase", orderId: orders[1].id, createdAt: orders[1].createdAt, note: "test" },
  { id: 2, currency: "DP", delta: 5, balanceAfter: 148, reason: "pack_bonus", paymentId: payments[0].id, createdAt: payments[0].createdAt, note: "test" },
  { id: 1, currency: "DP", delta: 25, balanceAfter: 143, reason: "payment", paymentId: payments[0].id, createdAt: payments[0].createdAt, note: "test" },
  { id: 0, currency: "DP", delta: 118, balanceAfter: 118, reason: "gm_grant", createdAt: iso(NOW - 20 * D), note: "test: owner grant" },
];
let notices: ShopNotice[] = FRESH ? [] : [
  { id: "57", kind: "sale", sku: "mount-swift-spectral-tiger", createdAt: iso(NOW - 2 * H) },
  { id: "56", kind: "gift", sku: "toy-wondrous-wisdomball", createdAt: iso(NOW - 2 * D), seenAt: iso(NOW - 2 * D + H) },
  { id: "55", kind: "delivered", orderId: orders[1].id, createdAt: iso(NOW - 6 * D), seenAt: iso(NOW - 6 * D + H) },
];
let seq = 100;

const unseen = () => notices.filter((n) => !n.seenAt).length;
function pushNotice(n: Omit<ShopNotice, "id" | "createdAt">) {
  notices = [{ ...n, id: String(++seq), createdAt: iso(Date.now()) }, ...notices].slice(0, 50);
  emit("shop-notices", { unseen: unseen(), items: clone(notices) });
}

/** Mock-only: `?shop=<scenario>` deep link for screenshots / tests. */
export const mockShop = {
  setScenario(s: string, freeze = false) {
    frozen = freeze;
    scenario = (["offline", "lowfunds", "locked", "empty", "disabled", "public", "live"].includes(s) ? s : "default") as Scenario;
    offers = clone(scenario === "live" ? LIVE_ALL : INITIAL);
    wallet = { ...wallet, dp: scenario === "lowfunds" ? 6 : 120, locked: scenario === "locked" };
  },
  /** Pretend the in-game delivery worker finished the newest paid order now. */
  deliverNow() {
    const o = orders.find((x) => x.state === "paid" || x.state === "delivering");
    if (o) deliver(o.id);
  },
};

function offline(): CommandError | null {
  return scenario === "offline" ? fail("api_unreachable", "The account server could not be reached (the request refused the connection).") : null;
}

function matches(o: ShopOffer, q: ShopQuery): boolean {
  if (q.cat && !lineage(o.categoryId).includes(CATEGORIES.find((c) => c.slug === q.cat)?.id ?? -1)) return false;
  if (q.q && !o.name.toLowerCase().includes(q.q.toLowerCase())) return false;
  if (q.owned !== undefined && !!o.owned !== q.owned) return false;
  if (q.new && !o.flags.includes("new")) return false;
  if (q.sale && !salePct(o)) return false;
  if (q.origin && o.origin !== q.origin) return false;
  if (q.min !== undefined && (o.priceDp ?? 0) < q.min) return false;
  if (q.max !== undefined && (o.priceDp ?? 0) > q.max) return false;
  return true;
}

const strip = ({ lines: _l, tooltip: _t, ...o }: ReturnType<typeof offer>): ShopOffer => o;

// ------------------------------------------------------------------ calls
export async function shopConfig(): Promise<ShopConfig> {
  await wait(80);
  if (scenario === "disabled") throw fail("not_found", "no route");
  return { enabled: true, testMode: true, provider: "mock", currencies: ["DP", "VP"], catalogVersion: "mock-1", mockCheckoutAllowed: scenario !== "public" };
}

export async function shopCatalog(query: ShopQuery = {}): Promise<ShopCatalog> {
  await wait(220);
  const q = cleanQuery(query);
  const all = scenario === "empty" ? [] : offers;
  let list = all.filter((o) => matches(o, q));
  const by: Record<string, (a: ShopOffer, b: ShopOffer) => number> = {
    newest: (a, b) => (b.createdAt ?? "").localeCompare(a.createdAt ?? ""),
    price_asc: (a, b) => (a.priceDp ?? 0) - (b.priceDp ?? 0),
    price_desc: (a, b) => (b.priceDp ?? 0) - (a.priceDp ?? 0),
    name: (a, b) => a.name.localeCompare(b.name),
    featured: (a, b) => Number(b.flags.includes("featured")) - Number(a.flags.includes("featured")),
  };
  list = [...list].sort(by[q.sort ?? "featured"]);
  const pageSize = 24;
  const page = q.page ?? 1;
  const res: ShopCatalog = {
    catalogVersion: "mock-1",
    page,
    pageSize,
    total: list.length,
    hasMore: list.length > page * pageSize,
    categories: CATEGORIES.map((c) => ({ ...c, count: all.filter((o) => lineage(o.categoryId).includes(c.id)).length })),
    offers: list.slice((page - 1) * pageSize, page * pageSize).map((o) => strip(clone(o))),
  };
  if (offline()) return { ...res, offline: true, cachedAt: iso(NOW - 3 * H) };
  return res;
}

export async function shopOffer(sku: string): Promise<ShopOfferDetail> {
  await wait(140);
  const o = offers.find((x) => x.sku === sku);
  if (!o) throw fail("not_found", "Unknown item.");
  const d: ShopOfferDetail = clone(o);
  d.preview = { kind: d.kind === "vanity" ? "model" : d.art ? "art" : "none", art: d.art ?? undefined };
  return d;
}

export async function shopSuggest(q: string): Promise<ShopSuggestion[]> {
  const t = q.trim().toLowerCase();
  if (t.length < 2 || offline()) return [];
  await wait(60);
  const cats = CATEGORIES.filter((c) => c.name.toLowerCase().includes(t)).map((c): ShopSuggestion => ({ kind: "category", slug: c.slug, name: c.name }));
  const os = offers
    .filter((o) => o.name.toLowerCase().includes(t))
    .sort((a, b) => Number(b.name.toLowerCase().startsWith(t)) - Number(a.name.toLowerCase().startsWith(t)))
    .map((o): ShopSuggestion => ({ kind: "offer", sku: o.sku, name: o.name, categoryName: CATEGORIES.find((c) => c.id === o.categoryId)?.name }));
  return [...cats, ...os].slice(0, 8);
}

export async function shopPacks(): Promise<ShopPacks> {
  await wait(120);
  if (offline()) throw offline();
  const tiers: [number, number][] = [[15, 3], [25, 5], [35, 7], [50, 10], [100, 25], [200, 55], [500, 145]];
  return { test: true, provider: "mock", packs: tiers.map(([usd, bonus]) => ({ sku: `pack-${usd}`, dp: usd, bonusDp: bonus, priceMinor: usd * 100, currency: "USD" })) };
}

export async function shopWallet(): Promise<ShopWallet> {
  await wait(90);
  if (offline()) throw offline();
  return clone(wallet);
}

export async function shopLedger(_page = 1): Promise<ShopList<ShopLedgerRow>> {
  await wait(120);
  return { page: 1, hasMore: false, items: clone(ledger) };
}

function addLedger(delta: number, reason: string, extra: Partial<ShopLedgerRow> = {}) {
  wallet.dp += delta;
  ledger = [{ id: ++seq, currency: "DP", delta, balanceAfter: wallet.dp, reason, createdAt: iso(Date.now()), note: "test", ...extra }, ...ledger];
}

function deliver(id: string) {
  const o = orders.find((x) => x.id === id);
  if (!o || (o.state !== "paid" && o.state !== "delivering")) return;
  const at = iso(Date.now());
  o.state = "delivered";
  o.deliveredAt = at;
  o.cancellableUntil = null;
  o.lines = o.lines.map((l) => ({ ...l, state: o.gift ? "mailed" : l.kind === "service" ? "delivered" : "delivered", deliveredAt: at, detail: o.gift ? `Sent by mail to ${o.gift.toCharacter}` : l.kind === "service" ? "Log out to apply" : "Added to your collection" }));
  wallet.pending = Math.max(0, wallet.pending - 1);
  if (!o.gift) for (const l of o.lines) offers = offers.map((x) => (x.sku === l.sku && x.kind !== "item" && x.kind !== "service" ? { ...x, owned: true, purchasable: false, lockedReason: "owned" } : x));
  pushNotice({ kind: "delivered", orderId: o.id });
}

export async function shopOrderCreate(n: NewShopOrder): Promise<ShopOrder> {
  await wait(450);
  if (offline()) throw offline();
  const dup = orders.find((o) => (o as ShopOrder & { _key?: string })._key === n.idemKey);
  if (dup) return clone(dup);
  if (wallet.locked) throw fail("wallet_locked", "Wallet locked.");
  const lines = n.lines.map((l) => offers.find((o) => o.sku === l.sku));
  if (lines.some((l) => !l)) throw fail("not_sold", "Unknown item.");
  const ls = lines as ShopOffer[];
  if (n.gift) {
    if (characters.some((c) => c.name.toLowerCase() === n.gift!.toCharacter.toLowerCase())) throw fail("gift_not_allowed", "Not to your own account.");
    if (/^nobody$/i.test(n.gift.toCharacter)) throw fail("invalid_input", "No such character.", "toCharacter");
    if (ls.some((l) => !l.flags.includes("gift_ok"))) throw fail("gift_not_allowed", "Not giftable.");
  } else if (ls.some((l) => l.owned)) throw fail("owned", "Already owned.");
  else if (ls.some((l) => !l.purchasable)) throw fail("not_sold", "Not purchasable.");
  const total = ls.reduce((a, l) => a + (l.priceDp ?? 0), 0);
  if (total > wallet.dp) throw fail("insufficient_funds", "Not enough Donation Points.");
  const now = Date.now();
  const target = n.target ? characters.find((c) => c.guid === n.target!.guid) : undefined;
  const o: ShopOrder & { _key?: string } = {
    id: `01JD${now.toString(36).toUpperCase().padStart(10, "0")}${String(++seq).padStart(8, "0")}`.slice(0, 26),
    state: "paid",
    surface: "launcher",
    createdAt: iso(now),
    paidAt: iso(now),
    totalDp: total,
    totalVp: 0,
    target: target ? { guid: target.guid, name: target.name } : null,
    gift: n.gift ? { toCharacter: n.gift.toCharacter, message: n.gift.message ?? null } : null,
    cancellableUntil: iso(now + 60_000),
    test: true,
    lines: ls.map((l, i) => ({ lineNo: i + 1, sku: l.sku, name: l.name, kind: l.kind, itemId: l.itemId ?? null, count: l.itemCount, priceDp: l.priceDp ?? 0, state: "pending" })),
    _key: n.idemKey,
  };
  orders = [o, ...orders];
  addLedger(-total, n.gift ? "gift_sent" : "purchase", { orderId: o.id });
  wallet.spentThisMonth = (wallet.spentThisMonth ?? 0) + total;
  wallet.pending += 1;
  if (!frozen) setTimeout(() => deliver(o.id), 2500);
  return clone(o);
}

export async function shopOrders(_page = 1): Promise<ShopList<ShopOrder>> {
  await wait(140);
  if (offline()) throw offline();
  return { page: 1, hasMore: false, items: clone(orders) };
}
export async function shopOrder(id: string): Promise<ShopOrder> {
  const o = orders.find((x) => x.id === id);
  if (!o) throw fail("not_found", "Unknown order.");
  return clone(o);
}
export async function shopOrderCancel(id: string): Promise<ShopOrder> {
  await wait(250);
  const o = orders.find((x) => x.id === id);
  if (!o) throw fail("not_found", "Unknown order.");
  if (o.state !== "paid" || !o.cancellableUntil || Date.parse(o.cancellableUntil) < Date.now()) throw fail("not_cancellable", "Too late.");
  o.state = "cancelled";
  o.cancellableUntil = null;
  o.lines = o.lines.map((l) => ({ ...l, state: "refunded" }));
  wallet.pending = Math.max(0, wallet.pending - 1);
  addLedger(o.totalDp, "refund", { orderId: o.id });
  return clone(o);
}
export async function shopRefundRequest(id: string, _reason: string, _lines?: number[]): Promise<ShopOrder> {
  await wait(300);
  const o = orders.find((x) => x.id === id);
  if (!o) throw fail("not_found", "Unknown order.");
  if (o.gift) throw fail("not_eligible", "Delivered gifts cannot be refunded.");
  if (Date.now() - Date.parse(o.createdAt) > 14 * D) throw fail("not_eligible", "Too late.");
  o.state = "refund_requested";
  return clone(o);
}

export async function shopWishlist(): Promise<{ items: ShopWishItem[] }> {
  await wait(80);
  return { items: clone(wish) };
}
export async function shopWishlistSet(sku: string, on: boolean, notifySale = true): Promise<void> {
  await wait(120);
  if (offline()) throw offline();
  wish = wish.filter((w) => w.sku !== sku);
  if (on) wish = [{ sku, addedAt: iso(Date.now()), notifySale }, ...wish];
  offers = offers.map((o) => (o.sku === sku ? { ...o, wishlisted: on } : o));
}

export async function shopNotices(): Promise<ShopNotices> {
  await wait(60);
  return { unseen: unseen(), items: clone(notices) };
}
export async function shopNoticesSeen(ids?: string[]): Promise<{ unseen: number }> {
  await wait(60);
  const at = iso(Date.now());
  notices = notices.map((n) => (!ids || ids.includes(n.id) ? { ...n, seenAt: n.seenAt ?? at } : n));
  emit("shop-notices", { unseen: unseen(), items: clone(notices) });
  return { unseen: unseen() };
}
export async function shopNoticesPoll(): Promise<void> {
  emit("shop-notices", { unseen: unseen(), items: clone(notices) });
}

export async function shopCheckout(packSku: string, _idemKey: string): Promise<ShopCheckout> {
  await wait(400);
  if (offline()) throw offline();
  if (scenario === "public") throw fail("payments_unavailable", "Payments are not available in this launcher build.");
  const usd = Number(packSku.replace("pack-", ""));
  const bonus = { 15: 3, 25: 5, 35: 7, 50: 10, 100: 25, 200: 55, 500: 145 }[usd] ?? 0;
  const p: ShopPayment = { id: `01JDPAY${String(++seq).padStart(19, "0")}`.slice(0, 26), packSku, amountMinor: usd * 100, currency: "USD", dp: usd, bonusDp: bonus, state: "pending", test: true, createdAt: iso(Date.now()) };
  payments = [p, ...payments];
  // the "browser" pays after a moment (the mock checkout page's "Pay (success)")
  if (!frozen)
    setTimeout(() => {
      p.state = "succeeded";
      addLedger(p.dp, "payment", { paymentId: p.id });
      addLedger(p.bonusDp, "pack_bonus", { paymentId: p.id });
    }, 3000);
  return { paymentId: p.id, checkoutUrl: `http://127.0.0.1:8095/v1/shop/mock/checkout/${p.id.toLowerCase()}`, test: true, opened: true };
}
export async function shopPayments(_page = 1): Promise<ShopList<ShopPayment>> {
  await wait(100);
  return { page: 1, hasMore: false, items: clone(payments) };
}
export async function shopPayment(id: string): Promise<ShopPayment> {
  await wait(80);
  const p = payments.find((x) => x.id === id);
  if (!p) throw fail("not_found", "Unknown payment.");
  return clone(p);
}
/** Mock: dev art comes from static/client-art (no runtime extraction). */
export async function shopArtEnsure(_icons: string[], _art: string[] = []): Promise<void> {}
export async function shopOrderResend(id: string): Promise<ShopOrder> {
  await wait(200);
  const o = orders.find((x) => x.id === id);
  if (!o) throw fail("not_found", "Unknown order.");
  return clone(o);
}
export async function shopPreviewInGame(sku: string): Promise<{ sku: string; queued: boolean }> {
  await wait(200);
  return { sku, queued: true };
}
