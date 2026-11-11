// Client-origin art (D-032): real WoW/Ascension images extracted from the player's own client by
// launcher/tools/extract-client-art.py into static/client-art/ (gitignored, private feed only).
// A public build has no such folder: every <img> that uses these URLs carries `use:artFallback`, which hides
// the image when it fails to load, so the neutral surface behind it shows instead (no stock photo).

/** Key art (loading screens, realm art); `small` picks the card-sized `-sm` variant when there is one. */
export function art(key: string, small = false): string {
  return `/client-art/${key}${small ? "-sm" : ""}.webp`;
}

/** 64x64 item/spell/zone icon (Interface\Icons). */
export function icon(key: string | undefined): string {
  return `/client-art/icon-${key ?? "unknown"}.webp`;
}

/** Class crest for one of the nine classes. */
export function crest(cls: string): string {
  return `/client-art/class-${cls}.webp`;
}

/** Svelte action: on a load error, hide the image (keeps layout; the parent's solid surface shows). */
export function artFallback(img: HTMLImageElement) {
  const fail = () => {
    img.dataset.missing = "";
    img.style.visibility = "hidden";
  };
  const ok = () => {
    delete img.dataset.missing;
    img.style.visibility = "";
  };
  if (img.complete && img.naturalWidth === 0 && img.src) fail();
  img.addEventListener("error", fail);
  img.addEventListener("load", ok);
  return {
    destroy() {
      img.removeEventListener("error", fail);
      img.removeEventListener("load", ok);
    },
  };
}
