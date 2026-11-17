// `atherion://` deep links into the Atherion launcher (launcher/src-tauri/src/deeplink.rs validates the same rules and
// ignores anything else). null = the value would be rejected by the launcher, so the page shows no launcher button.

const NAME = /^[A-Za-z]{2,12}$/;
const SLUG = /^[a-z0-9-]{1,64}$/;

/** `atherion://armory/<name>`: opens the launcher's Armory on that character (3D view). */
export function armoryLink(name: string): string | null {
  return NAME.test(name) ? `atherion://armory/${name}` : null;
}

/** `atherion://shop/<sku>`: opens that offer in the launcher's Shop. */
export function shopLink(sku: string): string | null {
  return SLUG.test(sku) ? `atherion://shop/${sku}` : null;
}

/** `atherion://news/<id>`: opens that article in the launcher. */
export function newsLink(id: string): string | null {
  return SLUG.test(id) ? `atherion://news/${id}` : null;
}

export const PLAY_LINK = 'atherion://play';
