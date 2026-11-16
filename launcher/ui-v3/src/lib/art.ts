// Client-origin art (D-032): real WoW/Ascension images, never part of the app bundle.
// - Inside the app: the shell extracts them on first run from the player's own Standard profile into
//   %LOCALAPPDATA%\Bronzebeard\Launcher\client-art (src-tauri/src/art.rs) and serves that folder as
//   http://bbart.localhost/<name>.png (and, once the shell serves them, <name>.webm hero loops; see
//   launcher/IMPLEMENTATION-NOTES.md "ui-v3 premium pass: runtime art set"). The release build contains no client art.
// - Browser dev / mock builds: static/client-art/<name>.webp|.webm from launcher/tools/extract-client-art.py and
//   scripts/pack-art.mjs (private asset pack, launcher/tools/client-art-pack.list). Gitignored; `npm run build` strips it.
// Every <img> using these URLs carries `use:artFallback`: a missing file first tries its fallback key (e.g. a zone
// painting the runtime cache cannot stitch yet -> a loading screen), then hides itself so the solid surface shows.

const IN_APP = typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
const BASE = IN_APP ? "http://bbart.localhost/" : "/client-art/";
const EXT = IN_APP ? ".png" : ".webp";

// The engine facade (shared with ui-v2) names news art by ui-v2's old keys; map them onto client-art names.
const LEGACY: Record<string, string> = {
  hero: "realm-bronzebeard",
  forge: "ls-blackrock-depths",
  runes: "map-dunkazad",
  hall: "map-ironforge",
  aurora: "ls-snowgrave",
  village: "map-dunmorogh",
  ice: "ls-gnomeregan",
};

// Keys that only exist in some art sets: what to show instead (one step, then hide).
const FALLBACK: Record<string, string> = {
  "map-ironforge": "ls-deeprun-tram",
  "map-dunmorogh": "ls-snowgrave",
  "map-dunkazad": "ls-uldaman",
};
const HAS_SM = /^(ls-|realm-bronzebeard$)/;

/** Key art (loading screens, realm art, zone paintings); `small` picks the card-sized `-sm` variant when there is one. */
export function art(key: string, small = false): string {
  const k = LEGACY[key] ?? key;
  return `${BASE}${k}${small && HAS_SM.test(k) ? "-sm" : ""}${EXT}`;
}

// Card art the feed may repeat (every release gets the same key from the facade): rotate through these instead.
const CARD_POOL = ["map-ironforge", "ls-deeprun-tram", "map-dunmorogh", "ls-snowgrave", "ls-uldaman", "map-dunkazad", "ls-gnomeregan", "ls-blackrock-depths", "ls-blackwing-lair"];

/** Give every item in a list its own card art (first use of a key wins; repeats take the next unused pool key). */
export function distinctArt<T extends { image: string }>(items: T[]): T[] {
  const used = new Set<string>();
  return items.map((it) => {
    let k = LEGACY[it.image] ?? it.image;
    if (used.has(k)) {
      const free = CARD_POOL.filter((x) => !used.has(x));
      k = free[0] ?? k;
    }
    used.add(k);
    return k === it.image ? it : { ...it, image: k };
  });
}

/** 64x64 item/spell/zone icon (Interface\Icons). */
export function icon(key: string | undefined): string {
  return `${BASE}icon-${key ?? "unknown"}${EXT}`;
}

/** Class crest (Ascension character-card art) for one of the nine classes. */
export function crest(cls: string): string {
  return `${BASE}class-${cls}${EXT}`;
}

/** 64x64 class crest icon (Interface\Icons\crest_<class>). */
export function crestIcon(cls: string): string {
  return `${BASE}crest-${cls}${EXT}`;
}

/** Class-spec background painting (Character Advancement art), 512x360. */
export function specArt(cls: string): string {
  return `${BASE}spec-${cls}${EXT}`;
}

/** Cinematic hero loops (silent, seamless; tools/assets/hero-loops.list), with the still to show while there is none. */
export const HERO_LOOPS = [
  // zoom: scale from the left edge so a centred subject moves right, clear of the headline column
  { id: "dwarf-hunter", still: "realm-bronzebeard", pos: "62% 35%", zoom: 1.22 },
  { id: "dunmorogh-ironforge", still: "ls-snowgrave", pos: "60% 45%", zoom: 1 },
  { id: "frostwyrm-icecrown", still: "ls-eastern-kingdoms", pos: "55% 40%", zoom: 1.12 },
  { id: "lichking-throne", still: "realm-bronzebeard", pos: "50% 40%", zoom: 1.12 },
  { id: "horde-fire", still: "ls-molten-core", pos: "50% 40%", zoom: 1.12 },
] as const;
export type HeroLoop = (typeof HERO_LOOPS)[number];
/** The loop for one place (game-page hero, welcome): the ride to the gates of Ironforge. */
export const IRONFORGE_LOOP: HeroLoop = HERO_LOOPS[1];

export function heroVideo(id: string): string {
  return `${BASE}hero-${id}.webm`;
}
export function heroPoster(id: string): string {
  return `${BASE}hero-${id}-poster${EXT}`;
}

const hidden = new Set<HTMLImageElement>();

/** The client-art cache just became ready: reload every image that failed before. */
export function retryArt() {
  const n = Date.now();
  for (const img of hidden) {
    delete img.dataset.alt;
    img.src = `${(img.dataset.orig ?? img.src).split("?")[0]}?r=${n}`;
  }
}

/** Svelte action: on a load error, try the key's fallback once, then hide the image (the parent's surface shows). */
export function artFallback(img: HTMLImageElement, alt?: string) {
  const fail = () => {
    const src = img.src.split("?")[0];
    const key = src.slice(src.lastIndexOf("/") + 1).replace(/(-sm)?\.(png|webp)$/, "");
    const next = alt ?? (FALLBACK[key] ? art(FALLBACK[key], /-sm\.(png|webp)$/.test(src)) : undefined);
    if (next && !img.dataset.alt && next !== src) {
      img.dataset.orig = img.dataset.orig ?? src;
      img.dataset.alt = "1";
      img.src = next;
      return;
    }
    img.dataset.missing = "";
    img.style.visibility = "hidden";
    hidden.add(img);
    // an art frame (not a small icon slot) shows the designed brand fallback (app.css [data-art-missing]: tinted surface + faded crest), one of
    // six tones picked from the art key so neighbouring tiles differ
    const frame = img.parentElement;
    if (frame && frame.clientWidth >= 64 && frame.clientHeight >= 48) {
      frame.dataset.artMissing = String([...key].reduce((h, ch) => (h * 31 + ch.charCodeAt(0)) >>> 0, 7) % 6);
    }
  };
  const ok = () => {
    delete img.dataset.missing;
    img.style.visibility = "";
    hidden.delete(img);
    if (img.parentElement) delete img.parentElement.dataset.artMissing;
  };
  if (img.complete && img.naturalWidth === 0 && img.src) fail();
  img.addEventListener("error", fail);
  img.addEventListener("load", ok);
  return {
    destroy() {
      hidden.delete(img);
      img.removeEventListener("error", fail);
      img.removeEventListener("load", ok);
    },
  };
}

// ------------------------------------------------------------------ shop (P20.16)
// Product icons / collection art come from the player's own client at run time (the shell extracts what the catalog
// names: src-tauri shop.rs shop_art_ensure -> shopicon-<name>.png / shopart-<name>.png); the DP coin and category icons
// are in tools/client-art.list (shop-dp, shop-cat-<x>); the web-captured store art (banner, category tiles, mount promos:
// shop-hero, shop-side-<x>, shop-promo-<x>) only reaches the app through the launcher-art sub-feed (D-036).

/** Same slug rule as shop.rs `slugify` (lowercase, every other run of characters -> one '-'). */
export function artSlug(s: string): string {
  return s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 80);
}
/** Item icon (Interface\Icons file name). */
export function shopIcon(icon: string | null | undefined): string {
  return icon ? `${BASE}shopicon-${artSlug(icon)}${EXT}` : `${BASE}icon-unknown${EXT}`;
}
/** Collection artwork (client texture path) -> its file stem. */
export function shopArt(path: string | null | undefined): string | null {
  if (!path) return null;
  const stem = path.replace(/\//g, "\\").split("\\").pop()!.replace(/\.blp$/i, "");
  return `${BASE}shopart-${artSlug(stem)}${EXT}`;
}
/** Short name of a category icon: the catalog sends the client texture path
 *  (`Interface\AddOns\AwAddons\Textures\Collections\category-icon-hot`), the art list names it `shop-cat-hot`. */
export function shopCatKey(icon: string | null | undefined): string {
  const stem = (icon ?? "").replace(/\//g, "\\").split("\\").pop()!.replace(/\.blp$/i, "").replace(/^category-icon-/i, "");
  return artSlug(stem) || "featured";
}
/** VanityStore category icon (64x64); a category without one shows the Featured star, never the "?" placeholder. */
export const shopCat = (icon: string | null | undefined) => `${BASE}shop-cat-${shopCatKey(icon)}${EXT}`;
/** The Donation Points coin. */
export const shopDp = () => `${BASE}shop-dp${EXT}`;
/** Web store art (launcher-art sub-feed in the app). */
export const shopWebArt = (name: string) => `${BASE}shop-${artSlug(name)}${EXT}`;

/** Per-offer render made for the shop (`assets-private/shop-renders/<sku>/{card,hero}.webp`, launcher-art sub-feed). */
export function shopRender(sku: string, kind: "card" | "hero"): string {
  return `${BASE}shoprender-${artSlug(sku)}-${kind}${EXT}`;
}
/** The store's own category render (sidebar art, transparent) for a category slug or its parent. */
const SIDE: Record<string, string> = {
  mounts: "mount", pets: "pet", toys: "toy", appearances: "vanity", weapons: "vanity", armor: "vanity", convenience: "item",
  services: "hearthstone", guild: "hearthstone", bundles: "special", "bazaar-tokens": "featured",
  // bb-api's live slugs (sub-categories also fall back to their parent)
  "character-services": "hearthstone", "guild-services": "hearthstone", "spell-visuals": "vanity", "misc-appearances": "vanity",
  "scrolls-and-tomes": "item", "lp-items": "item",
};
export function shopSide(slug: string | null | undefined, parent?: string | null): string {
  return shopWebArt(`side-${SIDE[slug ?? ""] ?? SIDE[parent ?? ""] ?? "featured"}`);
}
/** Client key art behind a category when no web art is installed (loading screens, D-032). */
const CAT_KEY: Record<string, string> = {
  mounts: "ls-eastern-kingdoms", pets: "map-dunmorogh", toys: "ls-gnomeregan", appearances: "ls-blackrock-spire", weapons: "ls-blackrock-spire",
  armor: "ls-blackrock-spire", convenience: "map-ironforge", services: "ls-deeprun-tram", guild: "map-ironforge", bundles: "realm-bronzebeard",
  "bazaar-tokens": "ls-uldaman", "character-services": "ls-deeprun-tram", "guild-services": "map-ironforge", "spell-visuals": "ls-blackrock-spire",
  "misc-appearances": "ls-blackrock-spire", "scrolls-and-tomes": "map-ironforge", "lp-items": "map-ironforge",
};
export function shopKeyArt(slug: string | null | undefined, parent?: string | null): string {
  return art(CAT_KEY[slug ?? ""] ?? CAT_KEY[parent ?? ""] ?? "ls-snowgrave", true);
}
/** Event art for a sale label (captured store news art), else the store banner. */
export function shopEventArt(label: string | null | undefined): string {
  const l = (label ?? "").toLowerCase();
  if (/winter ?veil/.test(l)) return shopWebArt("event-winterveil");
  if (/hallow/.test(l)) return shopWebArt("event-hallowsend");
  if (/pilgrim/.test(l)) return shopWebArt("event-pilgrim");
  return shopWebArt("hero");
}
/** Mount renders captured from the store, by offer name. */
const PROMO = ["swift-spectral-tiger", "big-battle-bear", "riding-turtle", "savage-raptor", "celestial-charger"];
export function shopPromo(name: string): string | null {
  const k = artSlug(name.replace(/^(reins|keys) (of|to) the /i, ""));
  return PROMO.includes(k) ? shopWebArt(`promo-${k}`) : null;
}
