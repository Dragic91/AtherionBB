// Composite product art (v3) for offers that have no model of their own, in the same studio look as the 3D renders
// (lib/renderer.mjs backdrop: charcoal, warm floor glow), never a loading-screen painting:
//   emblem  - services, icon-only items: the client icon as a large bevelled medallion with a glow in its own colour,
//             soft light rays and a floor shadow
//   tokens  - currency packs: the client store's token chest with a gold coin pile that grows with the pack size
//   bundle  - bundles / warchests: a showcase grid of the bundle's actual contents, each tile the content's own studio
//             render (lib/bundle-layout.mjs picks the layout; families of variants are one tile with a stacked edge)
// Every style writes hero.webp (1200x900), card.webp (600x600) and cutout.webp (transparent, hero framing).
import fs from 'node:fs';
import path from 'node:path';
import sharp from 'sharp';
import { SIZES, backdrop } from './renderer.mjs';
import { rgbaOf } from './model.mjs';
import { clientFS } from './common.mjs';

const STORE_SIDEBAR = 'ascension-store/web-20250410010446-spa-bundle/image/shop/sidebar';
const CATEGORY_ICON = { Mounts: 'mounts', Pets: 'pets', TamedPets: 'pets', Toys: 'toys', Armor: 'armor', Weapons: 'weapon', Misc: 'misc',
  Spells: 'illusions', Convenience: 'bag', services: 'services', guild: 'services', tomes: 'book', tokens: 'ticket', bundles: 'featured' };

export function storeArt(assets, name) {
  const p = path.join(assets, STORE_SIDEBAR, name);
  return fs.existsSync(p) ? p : null;
}

/** Client icon (64 px BLP) upscaled in two lanczos steps with a light unsharp mask; the Store category icon if none. */
async function iconPng(icon, size, category, assets) {
  if (icon) {
    const p = `Interface\\Icons\\${icon.replace(/\.blp$/i, '')}.blp`;
    if (clientFS().exists(p)) {
      const img = rgbaOf(p);
      const crop = Math.round(img.width * 0.06); // most icons carry a dark 1-2 px border
      const mid = await sharp(Buffer.from(img.rgba.buffer, img.rgba.byteOffset, img.rgba.byteLength), { raw: { width: img.width, height: img.height, channels: 4 } })
        .extract({ left: crop, top: crop, width: img.width - 2 * crop, height: img.height - 2 * crop }).resize(img.width * 3, img.width * 3, { kernel: 'mitchell' }).png().toBuffer();
      return { png: await sharp(mid).resize(size, size, { kernel: 'lanczos3' }).sharpen({ sigma: 1.1, m1: 0.5, m2: 1.6 }).png().toBuffer(), used: p };
    }
  }
  const p = assets && CATEGORY_ICON[category] && path.join(assets, 'shop', `category-icon-${CATEGORY_ICON[category]}.png`);
  if (p && fs.existsSync(p)) return { png: await sharp(p).resize(size, size, { kernel: 'lanczos3' }).png().toBuffer(), used: path.relative(assets, p).replace(/\\/g, '/') };
  return null;
}

const blank = (w, h) => sharp({ create: { width: w, height: h, channels: 4, background: { r: 0, g: 0, b: 0, alpha: 0 } } });
const rgb = (c) => `rgb(${c.r},${c.g},${c.b})`;

/** A glow colour from the icon: its dominant colour pushed to a clean, bright hue (dark / grey icons get warm gold). */
function glowColour(c) {
  const max = Math.max(c.r, c.g, c.b), min = Math.min(c.r, c.g, c.b);
  if (max < 40 || max - min < 28) return { r: 232, g: 168, b: 72 };
  const k = 235 / max;
  const sat = (v) => Math.round(Math.min(255, (v - min * 0.55) * k * 1.1));
  return { r: sat(c.r), g: sat(c.g), b: sat(c.b) };
}

// ------------------------------------------------------------------------------------------------------------ emblem
function emblemSVG(w, h, S, col) {
  const cx = w / 2, cy = h * 0.46, m = Math.min(w, h);
  const pad = Math.round(S * 0.075), F = S + 2 * pad, r = Math.round(S * 0.13);
  const x0 = cx - F / 2, y0 = cy - F / 2;
  const rays = [];
  for (let i = 0; i < 18; i++) {
    const a0 = (i / 18) * Math.PI * 2, a1 = a0 + Math.PI / 30, R = m * 0.62;
    rays.push(`<path d="M${cx},${cy} L${cx + Math.cos(a0) * R},${cy + Math.sin(a0) * R} L${cx + Math.cos(a1) * R},${cy + Math.sin(a1) * R} Z"/>`);
  }
  return Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}"><defs>
    <radialGradient id="glow" cx="${cx}" cy="${cy}" r="${m * 0.5}" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="${rgb(col)}" stop-opacity="0.62"/><stop offset="0.45" stop-color="${rgb(col)}" stop-opacity="0.2"/><stop offset="1" stop-color="${rgb(col)}" stop-opacity="0"/></radialGradient>
    <radialGradient id="rayfade" cx="${cx}" cy="${cy}" r="${m * 0.6}" gradientUnits="userSpaceOnUse"><stop offset="0.15" stop-color="#fff" stop-opacity="1"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
    <mask id="rm"><rect width="100%" height="100%" fill="url(#rayfade)"/></mask>
    <radialGradient id="floor" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="#000" stop-opacity="0.6"/><stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient>
    <linearGradient id="gold" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fff0c4"/><stop offset="0.28" stop-color="#e2ac52"/><stop offset="0.55" stop-color="#8a5a22"/><stop offset="0.8" stop-color="#d9a24c"/><stop offset="1" stop-color="#fbe2a6"/></linearGradient>
    <linearGradient id="bevel" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2b2219"/><stop offset="1" stop-color="#0c0a08"/></linearGradient>
  </defs>
  <circle cx="${cx}" cy="${cy}" r="${m * 0.5}" fill="url(#glow)"/>
  <g mask="url(#rm)" fill="${rgb(col)}" fill-opacity="0.07">${rays.join('')}</g>
  <ellipse cx="${cx}" cy="${cy + F / 2 + m * 0.07}" rx="${F * 0.62}" ry="${m * 0.045}" fill="url(#floor)"/>
  <rect x="${x0 - 6}" y="${y0 - 2}" width="${F + 12}" height="${F + 16}" rx="${r + 10}" fill="#000" fill-opacity="0.5"/>
  <rect x="${x0}" y="${y0}" width="${F}" height="${F}" rx="${r + pad * 0.6}" fill="url(#bevel)" stroke="url(#gold)" stroke-width="${Math.max(5, S * 0.034)}"/>
  <rect x="${x0 + pad * 0.5}" y="${y0 + pad * 0.5}" width="${F - pad}" height="${F - pad}" rx="${r + pad * 0.2}" fill="none" stroke="#fbe2a6" stroke-opacity="0.32" stroke-width="2"/>
  </svg>`);
}
const gloss = (S, r) => Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${S}" height="${S}"><defs>
  <linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0.2"/><stop offset="0.45" stop-color="#fff" stop-opacity="0.04"/><stop offset="0.46" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>
  <rect width="${S}" height="${S}" rx="${r}" fill="url(#g)"/><rect x="1" y="1" width="${S - 2}" height="${S - 2}" rx="${r}" fill="none" stroke="#000" stroke-opacity="0.55" stroke-width="3"/></svg>`);
const roundMask = (S, r) => Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${S}" height="${S}"><rect width="${S}" height="${S}" rx="${r}" fill="#fff"/></svg>`);

// Variant themes: several offers share one client icon (spell recolours such as Blink / Life Tap / Wind Shear, the Rune of
// Retreat hearthstones, Feather of Ancients). The variant word in the name sets the glow colour and tints the icon, so
// each variant reads as its own colour (Divine = gold, Druidic = green ...) instead of the same picture twice.
const THEMES = [
  [/\b(divine|holy|light|radiant|golden|sun|azeroth)\b/i, { r: 255, g: 200, b: 80 }], [/\b(druidic|nature|verdant|wild|grove)\b/i, { r: 90, g: 220, b: 110 }],
  [/\b(fel|tbc|outland|felfire)\b/i, { r: 130, g: 255, b: 60 }], [/\b(brutal|blood|crimson|bloody|scarlet)\b/i, { r: 235, g: 50, b: 45 }],
  [/\b(blazing|flaming|fire|infernal|ember|molten)\b/i, { r: 255, g: 120, b: 30 }], [/\b(frost|freezing|ice|icy|glacial|chillwind)\b/i, { r: 110, g: 205, b: 255 }],
  [/\b(adumbral|shadow|void|dark|dreadful|umbral)\b/i, { r: 150, g: 80, b: 240 }], [/\b(arcane|mystic|astral)\b/i, { r: 205, g: 110, b: 255 }],
  [/\b(celestial|cosmic|star)\b/i, { r: 80, g: 170, b: 255 }], [/\b(angelic|celestine|pure)\b/i, { r: 235, g: 240, b: 255 }],
  [/\b(tempestuous)\b/i, { r: 60, g: 225, b: 215 }], [/\b(storm|lightning|thunder|thundrous)\b/i, { r: 150, g: 175, b: 255 }], [/\b(earth|stone)\b/i, { r: 205, g: 150, b: 85 }],
  [/\b(polar|frigid)\b/i, { r: 170, g: 230, b: 255 }], [/\b(ghostly|spiritual|soul|spectral)\b/i, { r: 100, g: 235, b: 205 }],
  [/\b(frenzied)\b/i, { r: 255, g: 90, b: 60 }], [/\b(explosive)\b/i, { r: 255, g: 228, b: 120 }], [/\b(ethereal)\b/i, { r: 150, g: 120, b: 255 }],
  // plain colour words last (Blue / Red ... Mana-forged Barrier, '- Red' variants)
  [/\bgreen\b/i, { r: 80, g: 225, b: 90 }], [/\bred\b/i, { r: 235, g: 55, b: 50 }], [/\bblue\b/i, { r: 70, g: 140, b: 255 }],
  [/\b(yellow|gold)\b/i, { r: 255, g: 215, b: 60 }], [/\borange\b/i, { r: 255, g: 140, b: 40 }], [/\b(purple|violet)\b/i, { r: 165, g: 85, b: 245 }],
  [/\b(white|silver)\b/i, { r: 235, g: 235, b: 245 }], [/\bpink\b/i, { r: 255, g: 120, b: 190 }],
];
// offers that share their icon with another offer and have no theme word get a stable colour from their name
const SHARED = [{ r: 90, g: 200, b: 255 }, { r: 190, g: 110, b: 255 }, { r: 110, g: 230, b: 120 }, { r: 255, g: 95, b: 160 }, { r: 250, g: 220, b: 90 }, { r: 240, g: 240, b: 250 }, { r: 255, g: 150, b: 60 }];
const hashName = (s) => [...s].reduce((a, c) => (a * 31 + c.charCodeAt(0)) >>> 0, 7);
const themeOf = (name, shared = false, index = null) => THEMES.find(([re]) => re.test(name))?.[1] ?? (shared ? SHARED[(index ?? hashName(name)) % SHARED.length] : null);

// Character services (v3.1): each service its own picture from the client's icons, so Rename, Customization, Race Change
// and Faction Change are told apart at a glance: scroll + quill, the barber comb, four race portraits, the two crests.
const SERVICE_ART = {
  'svc-rename': { icons: ['INV_Inscription_Tradeskill01'], glow: { r: 245, g: 200, b: 110 } },
  'svc-customize': { icons: ['INV_Misc_Comb_02'], glow: { r: 215, g: 120, b: 235 } },
  'svc-race': { icons: ['Achievement_Character_Dwarf_Male', 'Achievement_Character_Bloodelf_Female', 'Achievement_Character_Human_Female', 'Achievement_Character_Orc_Male'], layout: 'grid', glow: { r: 120, g: 210, b: 150 } },
  'svc-faction': { icons: ['Achievement_PVP_A_A', 'Achievement_PVP_H_H'], layout: 'split', glow: { r: 200, g: 120, b: 210 } },
};
async function servicePng(spec, S) {
  const one = async (name, size) => (await iconPng(name, size, null, null))?.png;
  if (!spec.layout) return one(spec.icons[0], S);
  if (spec.layout === 'grid') {
    const g = Math.round(S * 0.03), q = Math.floor((S - g) / 2);
    const tiles = await Promise.all(spec.icons.map((n) => one(n, q)));
    return blank(S, S).composite(tiles.map((t, i) => ({ input: t, left: (i % 2) * (q + g), top: Math.floor(i / 2) * (q + g) }))).png().toBuffer();
  }
  // split: first icon on the upper-left half, second on the lower-right, a gold seam on the diagonal
  const [a, b] = await Promise.all(spec.icons.map((n) => one(n, S)));
  const tri = Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${S}" height="${S}"><path d="M${S},0 L${S},${S} L0,${S} Z" fill="#fff"/></svg>`);
  const lower = await sharp(b).composite([{ input: tri, blend: 'dest-in' }]).png().toBuffer();
  const seam = Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${S}" height="${S}"><path d="M${S},0 L0,${S}" stroke="#f3d38a" stroke-width="${Math.max(3, S * 0.022)}"/></svg>`);
  return sharp(a).composite([{ input: lower }, { input: seam }]).png().toBuffer();
}

async function emblemLayer(offer, w, h, assets) {
  const S = Math.round(Math.min(w, h) * 0.46);
  const svc = SERVICE_ART[offer.sku];
  const ic = svc ? { png: await servicePng(svc, S), used: svc.icons.map((n) => `Interface/Icons/${n}.blp`).join(' + ') } : await iconPng(offer.icon, S, offer.category, assets);
  if (!ic?.png) return null;
  const theme = svc ? null : themeOf(offer.name, offer.sharedIcon, offer.variantIndex);
  const col = svc?.glow ?? theme ?? glowColour((await sharp(ic.png).stats()).dominant);
  const r = Math.round(S * 0.13);
  // tint: the icon in greyscale-ish luminance, coloured by the theme (soft light keeps the icon's detail)
  let base = ic.png;
  if (theme) {
    const tint = await sharp({ create: { width: S, height: S, channels: 4, background: { ...theme, alpha: 0.85 } } }).png().toBuffer();
    base = await sharp(await sharp(ic.png).modulate({ saturation: 0.25 }).png().toBuffer()).composite([{ input: tint, blend: 'soft-light' }, { input: tint, blend: 'multiply' }]).png().toBuffer();
    base = await sharp(base).modulate({ brightness: 1.15, saturation: 1.3 }).png().toBuffer();
  }
  const icon = await sharp(base).composite([{ input: roundMask(S, r), blend: 'dest-in' }, { input: gloss(S, r) }]).png().toBuffer();
  const layer = await blank(w, h).composite([{ input: await sharp(emblemSVG(w, h, S, col)).png().toBuffer() },
    { input: icon, left: Math.round(w / 2 - S / 2), top: Math.round(h * 0.46 - S / 2) }]).png().toBuffer();
  return { layer, used: [ic.used] };
}

// ------------------------------------------------------------------------------------------------------------ tokens
const TOKEN_TIERS = [25, 50, 100, 321, 500, 560, 1000, 2000, 2800];
function coinPileSVG(w, h, coins, cx, baseY, R) {
  // stacks of coins (ellipses seen from 3/4 above), tallest in the middle, arranged left/right of the centre
  const stacks = Math.min(7, Math.max(1, Math.ceil(coins / 5)));
  const per = [];
  let left = coins;
  for (let i = 0; i < stacks; i++) { const n = Math.ceil(left / (stacks - i)); per.push(n); left -= n; }
  per.sort((a, b) => b - a);
  const order = [];
  per.forEach((n, i) => order.push(i % 2 ? -Math.ceil(i / 2) : Math.ceil(i / 2))); // 0, -1, 1, -2, 2 ...
  const dy = R * 0.2, ry = R * 0.36;
  const parts = [];
  const slots = per.map((n, i) => ({ n, off: order[i] })).sort((a, b) => Math.abs(b.off) - Math.abs(a.off) || a.off - b.off);
  for (const s of slots) {
    const x = cx + s.off * R * 1.55, yb = baseY + Math.abs(s.off) * R * 0.18;
    for (let k = 0; k < s.n; k++) {
      const y = yb - k * dy;
      parts.push(`<ellipse cx="${x}" cy="${y + dy * 0.55}" rx="${R}" ry="${ry}" fill="#6b4413"/>`);
      parts.push(`<rect x="${x - R}" y="${y}" width="${2 * R}" height="${dy * 0.55}" fill="url(#edge)"/>`);
      parts.push(`<ellipse cx="${x}" cy="${y}" rx="${R}" ry="${ry}" fill="url(#face)" stroke="#8a5a1c" stroke-width="1.2"/>`);
      parts.push(`<ellipse cx="${x}" cy="${y}" rx="${R * 0.72}" ry="${ry * 0.72}" fill="none" stroke="#fff3c8" stroke-opacity="0.55" stroke-width="${Math.max(1.2, R * 0.06)}"/>`);
    }
  }
  return Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}"><defs>
    <linearGradient id="face" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fff2c2"/><stop offset="0.4" stop-color="#f0c35a"/><stop offset="1" stop-color="#b47a26"/></linearGradient>
    <linearGradient id="edge" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#7a4d16"/><stop offset="0.5" stop-color="#d9a13f"/><stop offset="1" stop-color="#6b4413"/></linearGradient>
    <radialGradient id="sh" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="#000" stop-opacity="0.55"/><stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient></defs>
    <ellipse cx="${cx}" cy="${baseY + R * 0.9}" rx="${R * (2 + stacks * 1.2)}" ry="${R * 0.55}" fill="url(#sh)"/>${parts.join('')}</svg>`);
}
async function tokensLayer(offer, w, h, assets) {
  const chest = storeArt(assets, 'featured.webp');
  if (!chest) return null;
  const amount = Number((offer.name.match(/\d+/) || [0])[0]);
  const tier = Math.max(0, TOKEN_TIERS.findIndex((t) => t >= amount));
  const coins = [3, 5, 8, 11, 14, 17, 21, 27, 34][tier];
  const m = Math.min(w, h);
  const art = await sharp(chest).trim({ threshold: 4 }).resize(Math.round(w * 0.6), Math.round(h * 0.56), { fit: 'inside', kernel: 'lanczos3' }).png().toBuffer();
  const am = await sharp(art).metadata();
  const top = Math.round(h * 0.43 - am.height / 2);
  const glow = Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}"><defs><radialGradient id="g" cx="${w / 2}" cy="${h * 0.45}" r="${m * 0.52}" gradientUnits="userSpaceOnUse">
    <stop offset="0" stop-color="#f5c35a" stop-opacity="0.5"/><stop offset="0.5" stop-color="#e8731c" stop-opacity="0.16"/><stop offset="1" stop-color="#e8731c" stop-opacity="0"/></radialGradient></defs>
    <circle cx="${w / 2}" cy="${h * 0.45}" r="${m * 0.52}" fill="url(#g)"/></svg>`);
  const pile = coinPileSVG(w, h, coins, w / 2, top + am.height + m * 0.06, m * 0.068);
  const layer = await blank(w, h).composite([{ input: glow }, { input: art, left: Math.round((w - am.width) / 2), top }, { input: pile }]).png().toBuffer();
  return { layer, used: [path.relative(assets, chest).replace(/\\/g, '/')] };
}

// ------------------------------------------------------------------------------------------------------------ bundle
export const MAX_TILES = 6;
/**
 * Tile rectangles of the bundle showcase for n contents on a w x h frame (feature tile first):
 * 1 full | 2 two columns | 3 feature column + 2 stacked | 4 2x2 | 5 feature column + 2x2 | 6 3x2. wide (the feature is a
 * wide subject such as a mount): 2 / 3 / 5 put the feature across the top row and the rest in one row below.
 */
export function bundleRects(n, w, h, wide = false) {
  // the grid spans 84 % of the frame on both axes (QA coverage band 35-85 %), centred
  const m = Math.min(w, h), px = Math.round(w * 0.08), py = Math.round(h * 0.08), gap = Math.round(m * 0.022);
  const X = px, Y = py, W = w - 2 * px, H = h - 2 * py;
  const cols = (x, y, ww, hh, c, r) => {
    const out = [], cw = (ww - (c - 1) * gap) / c, ch = (hh - (r - 1) * gap) / r;
    for (let j = 0; j < r; j++) for (let i = 0; i < c; i++) out.push([x + i * (cw + gap), y + j * (ch + gap), cw, ch]);
    return out;
  };
  const half = (W - gap) / 2;
  let rects;
  const top = (H - gap) * 0.56;
  if (n <= 1) rects = [[X, Y, W, H]];
  else if (wide && [2, 3, 5].includes(n)) rects = [[X, Y, W, top], ...cols(X, Y + top + gap, W, H - top - gap, n - 1, 1)];
  else if (n === 2) rects = cols(X, Y, W, H, 2, 1);
  else if (n === 3) rects = [[X, Y, half, H], ...cols(X + half + gap, Y, half, H, 1, 2)];
  else if (n === 4) rects = cols(X, Y, W, H, 2, 2);
  else if (n === 5) rects = [[X, Y, half, H], ...cols(X + half + gap, Y, half, H, 2, 2)];
  else rects = cols(X, Y, W, H, 3, 2);
  return rects.map((r) => r.map((v) => Math.round(v)));
}

const tileBorder = (w, h, r) => Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}"><defs>
  <linearGradient id="b" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#f6d58e"/><stop offset="0.5" stop-color="#9c6a2c"/><stop offset="1" stop-color="#e6b766"/></linearGradient>
  <linearGradient id="v" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0.05"/><stop offset="0.2" stop-color="#fff" stop-opacity="0"/><stop offset="0.75" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity="0.22"/></linearGradient></defs>
  <rect width="${w}" height="${h}" rx="${r}" fill="url(#v)"/>
  <rect x="1.5" y="1.5" width="${w - 3}" height="${h - 3}" rx="${r}" fill="none" stroke="url(#b)" stroke-opacity="0.8" stroke-width="${Math.max(2, Math.min(w, h) * 0.008)}"/></svg>`);
const rectMask = (w, h, r) => Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}"><rect width="${w}" height="${h}" rx="${r}" fill="#fff"/></svg>`);

/** Emblem art of a content without a model (icon-only line) at a tile size, on the studio backdrop. */
export async function emblemTile(offer, w, h, assets) {
  const e = await emblemLayer(offer, w, h, assets);
  if (!e) return null;
  return sharp(await backdrop(w, h)).composite([{ input: e.layer }]).flatten().png().toBuffer();
}

/** imgs: PNG buffers, one per rect (each already the rect's size). */
async function bundleLayer(imgs, rects, w, h) {
  const comps = [];
  for (let i = 0; i < rects.length; i++) {
    const [x, y, tw, th] = rects[i];
    const rad = Math.round(Math.min(tw, th) * 0.045);
    const img = await sharp(imgs[i]).resize(tw, th, { fit: 'cover' }).composite([{ input: rectMask(tw, th, rad), blend: 'dest-in' }, { input: tileBorder(tw, th, rad) }]).png().toBuffer();
    comps.push({ input: img, left: x, top: y });
  }
  return blank(w, h).composite(comps).png().toBuffer();
}

/**
 * Writes hero.webp, card.webp, cutout.webp. style: 'emblem' | 'tokens' | 'bundle'. Returns { style, used } or null.
 */
export async function writeComposite(dir, offer, { assets, style, tiles = null }) {
  const [hw, hh] = SIZES.hero, [cw, ch] = SIZES.card;
  let hero, card, used = [];
  if (style === 'bundle') {
    // tiles: { hero: [png per rect], card: [png per rect], refs } rendered by build.mjs for bundleRects(n, ...)
    if (!tiles.hero?.length) return null;
    hero = await bundleLayer(tiles.hero, bundleRects(tiles.hero.length, hw, hh, tiles.wide), hw, hh);
    card = await bundleLayer(tiles.card, bundleRects(tiles.card.length, cw, ch, tiles.wide), cw, ch);
    used = tiles.refs;
  } else {
    const fn = style === 'tokens' ? tokensLayer : emblemLayer;
    const a = await fn(offer, hw, hh, assets), b = await fn(offer, cw, ch, assets);
    if (!a || !b) return null;
    hero = a.layer; card = b.layer; used = a.used;
  }
  await sharp(await backdrop(hw, hh)).composite([{ input: hero }]).flatten().webp({ quality: 90 }).toFile(path.join(dir, 'hero.webp'));
  await sharp(await backdrop(cw, ch)).composite([{ input: card }]).flatten().webp({ quality: 88 }).toFile(path.join(dir, 'card.webp'));
  await sharp(hero).webp({ quality: 90, alphaQuality: 90 }).toFile(path.join(dir, 'cutout.webp'));
  return { style, used };
}
