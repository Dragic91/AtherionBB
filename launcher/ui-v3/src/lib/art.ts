// Client-origin art (D-032): real WoW/Ascension images, never part of the app bundle.
// - Inside the app: the shell extracts them on first run from the player's own Standard profile into
//   %LOCALAPPDATA%\Bronzebeard\Launcher\client-art (src-tauri/src/art.rs) and serves that folder as
//   http://bbart.localhost/<name>.png. The release build contains no client art (src-tauri test).
// - Browser dev / mock builds: static/client-art/<name>.webp from launcher/tools/extract-client-art.py
//   (gitignored; `npm run build` strips it from build/).
// Every <img> using these URLs carries `use:artFallback`: a missing file hides the image so the solid
// surface behind it shows (no stock photo); `retryArt()` reloads them once the cache is ready.

const IN_APP = typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
const BASE = IN_APP ? "http://bbart.localhost/" : "/client-art/";
const EXT = IN_APP ? ".png" : ".webp";

// The engine facade (shared with ui-v2) still names news/carousel art by ui-v2's old keys; map them onto
// client-art names (launcher/tools/client-art.list).
const LEGACY: Record<string, string> = {
  hero: "realm-bronzebeard",
  forge: "ls-blackrock-depths",
  runes: "ls-uldaman",
  hall: "ls-deeprun-tram",
  aurora: "ls-snowgrave",
  village: "ls-eastern-kingdoms",
  ice: "ls-gnomeregan",
};

/** Key art (loading screens, realm art); `small` picks the card-sized `-sm` variant when there is one. */
export function art(key: string, small = false): string {
  return `${BASE}${LEGACY[key] ?? key}${small ? "-sm" : ""}${EXT}`;
}

/** 64x64 item/spell/zone icon (Interface\Icons). */
export function icon(key: string | undefined): string {
  return `${BASE}icon-${key ?? "unknown"}${EXT}`;
}

/** Class crest for one of the nine classes. */
export function crest(cls: string): string {
  return `${BASE}class-${cls}${EXT}`;
}

const hidden = new Set<HTMLImageElement>();

/** The client-art cache just became ready: reload every image that failed before. */
export function retryArt() {
  const n = Date.now();
  for (const img of hidden) img.src = `${img.src.split("?")[0]}?r=${n}`;
}

/** Svelte action: on a load error, hide the image (keeps layout; the parent's solid surface shows). */
export function artFallback(img: HTMLImageElement) {
  const fail = () => {
    img.dataset.missing = "";
    img.style.visibility = "hidden";
    hidden.add(img);
  };
  const ok = () => {
    delete img.dataset.missing;
    img.style.visibility = "";
    hidden.delete(img);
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
