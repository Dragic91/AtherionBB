// Composite product art for offers that truly have no model (services, tokens, bundles, icon-only items), made premium:
// a category banner painting (the client's own wide loading-screen art, darkened and graded) as the stage, then large
// art on top - the bundle's own line renders, the captured store cutout (featured chest / hearthstone) or the offer's
// client icon as a big framed medallion with a glow in its dominant colour. Same sizes as the 3D renders.
import fs from 'node:fs';
import path from 'node:path';
import sharp from 'sharp';
import { SIZES } from './renderer.mjs';
import { rgbaOf } from './model.mjs';
import { clientFS } from './common.mjs';

const STORE_SIDEBAR = 'ascension-store/web-20250410010446-spa-bundle/image/shop/sidebar';
// category -> banner paintings (assets-private/loading/*wide.webp, client loading screens); picked by a stable hash
const BANNERS = {
  Spells: ['loadscreenkarazhanwide', 'loadscreennexus70wide', 'loadingscreendreamlikedreamwide'],
  Misc: ['loadscreenazzarfairewide', 'loadscreenharvestislandwide'],
  Convenience: ['loadscreenharvestislandwide', 'loadscreenhousinghumanwide'],
  Toys: ['loadscreenazzarfairewide', 'loadscreenminigameswide'],
  Armor: ['loadscreenargentraidwide'], Weapons: ['loadscreenargentraidwide'],
  Mounts: ['loadscreenhyjalsummitwide'], Pets: ['loadscreenharvestislandwide'],
  TamedPets: ['loadingscreenthegrimmarshwide', 'loadscreenmaraudonwide'],
  services: ['loadingscreenlordaeronwide', 'loadscreenhousinghumanwide'], guild: ['loadingscreenlordaeronwide'],
  tomes: ['loadscreenkarazhanwide'], tokens: ['loadscreenazzareventwide'], bundles: ['loadscreenazzarfairewide', 'loadscreenazzareventwide'],
};
const CATEGORY_ICON = { Mounts: 'mounts', Pets: 'pets', TamedPets: 'pets', Toys: 'toys', Armor: 'armor', Weapons: 'weapon', Misc: 'misc',
  Spells: 'illusions', Convenience: 'bag', services: 'services', guild: 'services', tomes: 'book', tokens: 'ticket', bundles: 'featured' };
let ASSETS = null;

const hash = (s) => [...s].reduce((a, c) => (a * 31 + c.charCodeAt(0)) >>> 0, 7);

async function iconPng(icon, size, category) {
  if (icon) {
    const p = `Interface\\Icons\\${icon.replace(/\.blp$/i, '')}.blp`;
    if (clientFS().exists(p)) {
      const img = rgbaOf(p);
      const crop = Math.round(img.width * 0.06); // most icons carry a dark 1-2 px border
      // two-step upscale (lanczos to 2x, then to size) + unsharp: the client icons are 64 px
      const mid = await sharp(Buffer.from(img.rgba.buffer, img.rgba.byteOffset, img.rgba.byteLength), { raw: { width: img.width, height: img.height, channels: 4 } })
        .extract({ left: crop, top: crop, width: img.width - 2 * crop, height: img.height - 2 * crop }).resize(img.width * 2, img.width * 2, { kernel: 'lanczos3' }).png().toBuffer();
      return sharp(mid).resize(size, size, { kernel: 'lanczos3' }).sharpen({ sigma: 1.2, m1: 0.6, m2: 2 }).png().toBuffer();
    }
  }
  // no client icon: the Store-tab category icon from the private pack (assets-private/shop/category-icon-*.png)
  const p = ASSETS && CATEGORY_ICON[category] && path.join(ASSETS, 'shop', `category-icon-${CATEGORY_ICON[category]}.png`);
  return p && fs.existsSync(p) ? sharp(p).resize(size, size, { kernel: 'lanczos3' }).png().toBuffer() : null;
}

/** Category banner painting, cover-cropped, darkened toward the edges, warm graded, with a floor fade. */
async function stage(offer, w, h) {
  const list = BANNERS[offer.category] || BANNERS.Misc;
  const name = list[hash(offer.sku) % list.length];
  const file = ASSETS && path.join(ASSETS, 'loading', name + '.webp');
  const vignette = Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}"><defs>
    <radialGradient id="v" cx="50%" cy="45%" r="72%"><stop offset="0" stop-color="#000" stop-opacity="0.05"/><stop offset="0.7" stop-color="#000" stop-opacity="0.45"/><stop offset="1" stop-color="#000" stop-opacity="0.8"/></radialGradient>
    <linearGradient id="f" x1="0" y1="0" x2="0" y2="1"><stop offset="0.6" stop-color="#0d0b0a" stop-opacity="0"/><stop offset="1" stop-color="#0d0b0a" stop-opacity="0.9"/></linearGradient>
    <radialGradient id="e" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="#e8731c" stop-opacity="0.18"/><stop offset="1" stop-color="#e8731c" stop-opacity="0"/></radialGradient></defs>
    <rect width="100%" height="100%" fill="url(#v)"/><rect width="100%" height="100%" fill="url(#f)"/>
    <ellipse cx="${w / 2}" cy="${h * 0.84}" rx="${w * 0.42}" ry="${h * 0.12}" fill="url(#e)"/></svg>`);
  let base;
  if (file && fs.existsSync(file)) {
    base = await sharp(file).resize(w, h, { fit: 'cover', position: 'centre' }).blur(2).modulate({ brightness: 0.78, saturation: 0.9 }).png().toBuffer();
  } else base = await sharp({ create: { width: w, height: h, channels: 4, background: '#1b1612' } }).png().toBuffer();
  return { png: await sharp(base).composite([{ input: vignette }]).png().toBuffer(), banner: file ? path.relative(ASSETS, file).replace(/\\/g, '/') : null };
}

function frameSVG(size, color) {
  const pad = Math.round(size * 0.07), r = Math.round(size * 0.12), s = size + pad * 2, c = `rgb(${color.r},${color.g},${color.b})`;
  return Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${s * 2}" height="${s * 2}"><defs>
    <radialGradient id="glow" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="${c}" stop-opacity="0.85"/><stop offset="0.6" stop-color="${c}" stop-opacity="0.3"/><stop offset="1" stop-color="${c}" stop-opacity="0"/></radialGradient>
    <linearGradient id="gold" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fbe2a6"/><stop offset="0.35" stop-color="#c58c3b"/><stop offset="0.65" stop-color="#7a4f1d"/><stop offset="1" stop-color="#f0c172"/></linearGradient>
    <linearGradient id="inner" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2a2018"/><stop offset="1" stop-color="#0b0908"/></linearGradient></defs>
    <circle cx="${s}" cy="${s}" r="${s}" fill="url(#glow)"/>
    <rect x="${s / 2 - 4}" y="${s / 2 - 4}" width="${s + 8}" height="${s + 8}" rx="${r + 8}" fill="#000" fill-opacity="0.55"/>
    <rect x="${s / 2}" y="${s / 2}" width="${s}" height="${s}" rx="${r + 4}" fill="url(#inner)" stroke="url(#gold)" stroke-width="${Math.max(6, size * 0.035)}"/>
    <rect x="${s / 2 + pad * 0.55}" y="${s / 2 + pad * 0.55}" width="${s - pad * 1.1}" height="${s - pad * 1.1}" rx="${r}" fill="none" stroke="#fbe2a6" stroke-opacity="0.35" stroke-width="2"/></svg>`);
}

const roundMask = (size) => Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}"><rect width="${size}" height="${size}" rx="${Math.round(size * 0.1)}" fill="#fff"/></svg>`);
const blank = (w, h) => sharp({ create: { width: w, height: h, channels: 4, background: { r: 0, g: 0, b: 0, alpha: 0 } } });

// Foreground layer (transparent, W x H): big framed icon, optionally with large store cutout art behind/beside it.
async function iconLayer(offer, w, h, art) {
  const comps = [];
  if (art) {
    const a = await sharp(art).trim({ threshold: 4 }).resize(Math.round(w * 0.7), Math.round(h * 0.8), { fit: 'inside' }).png().toBuffer();
    const m = await sharp(a).metadata();
    comps.push({ input: a, left: Math.round((w - m.width) / 2), top: Math.round(h * 0.5 - m.height / 2) });
  }
  const size = Math.round(Math.min(w, h) * (art ? 0.24 : 0.38));
  const ic = await iconPng(offer.icon, size, offer.category);
  if (ic) {
    const col = await sharp(ic).stats().then((s) => s.dominant);
    const rounded = await sharp(ic).composite([{ input: roundMask(size), blend: 'dest-in' }]).png().toBuffer();
    const pad = Math.round(size * 0.07), s = size + pad * 2;
    const frame = await sharp(frameSVG(size, col)).png().toBuffer();
    const cx = art ? Math.round(w * 0.8) : Math.round(w / 2), cy = art ? Math.round(h * 0.76) : Math.round(h * 0.47);
    comps.push({ input: frame, left: cx - s, top: cy - s });
    comps.push({ input: rounded, left: Math.round(cx - size / 2), top: Math.round(cy - size / 2) });
  }
  if (!comps.length) return null;
  // compose on a padded canvas so the glow may run past the edges, then crop back to W x H
  const P = Math.max(w, h);
  const big = await blank(w + 2 * P, h + 2 * P).composite(comps.map((x) => ({ ...x, left: x.left + P, top: x.top + P }))).png().toBuffer();
  return sharp(big).extract({ left: P, top: P, width: w, height: h }).png().toBuffer();
}

// Bundle: up to 3 line cutouts side by side (centre one larger)
async function bundleLayer(lineCutouts, w, h) {
  const pick = lineCutouts.slice(0, 3);
  const comps = [];
  const slots = pick.length === 1 ? [[0.5, 0.95]] : pick.length === 2 ? [[0.32, 0.74], [0.68, 0.74]] : [[0.24, 0.64], [0.76, 0.64], [0.5, 0.84]];
  for (let i = 0; i < pick.length; i++) {
    const [cx, s] = slots[i];
    const img = await sharp(pick[i]).trim({ threshold: 2 }).resize(Math.round(w * s * 0.62), Math.round(h * s * 0.86), { fit: 'inside' }).png().toBuffer();
    const m = await sharp(img).metadata();
    comps.push({ input: img, left: Math.max(0, Math.min(w - m.width, Math.round(w * cx - m.width / 2))), top: Math.max(0, Math.min(h - m.height, Math.round(h * 0.93 - m.height))) });
  }
  return blank(w, h).composite(comps).png().toBuffer();
}

export function storeArt(assets, name) {
  const p = path.join(assets, STORE_SIDEBAR, name);
  return fs.existsSync(p) ? p : null;
}

/** Writes hero.webp, card.webp, cutout.webp for a composite offer. Returns { style, used } or null. */
export async function writeComposite(dir, offer, { assets, lineCutouts = [] }) {
  ASSETS = assets;
  const [hw, hh] = SIZES.hero, [cw, ch] = SIZES.card;
  const used = [];
  let style, hero, card;
  if (offer.kind === 'bundle' && lineCutouts.length) {
    style = 'bundle-lines';
    hero = await bundleLayer(lineCutouts, hw, hh);
    card = await bundleLayer(lineCutouts, cw, ch);
  } else {
    let art = null;
    if (offer.kind === 'bundle' || offer.category === 'tokens' || /Warchest|War Cache|Battle Cache|Bundle|Coffer|Cache/i.test(offer.name)) art = storeArt(assets, 'featured.webp');
    else if (/Hearthstone|Rune of Retreat/i.test(offer.name)) art = storeArt(assets, 'hearthstone.webp');
    else if (/Backpack|Bag|Satchel|Pack\b/i.test(offer.name)) art = storeArt(assets, 'progressionbag.png');
    style = art ? 'premium-store-art' : 'premium-icon';
    if (art) used.push(path.relative(assets, art).replace(/\\/g, '/'));
    hero = await iconLayer(offer, hw, hh, art);
    card = await iconLayer(offer, cw, ch, art);
    if (offer.icon) used.push(`Interface\\Icons\\${offer.icon.replace(/\.blp$/i, '')}.blp`);
    else if (CATEGORY_ICON[offer.category]) used.push(`shop/category-icon-${CATEGORY_ICON[offer.category]}.png`);
  }
  if (!hero) return null;
  const sh = await stage(offer, hw, hh), sc = await stage(offer, cw, ch);
  if (sh.banner) used.push(sh.banner);
  await sharp(sh.png).composite([{ input: hero }]).webp({ quality: 90 }).toFile(path.join(dir, 'hero.webp'));
  await sharp(sc.png).composite([{ input: card }]).webp({ quality: 88 }).toFile(path.join(dir, 'card.webp'));
  await sharp(hero).webp({ quality: 90, alphaQuality: 90 }).toFile(path.join(dir, 'cutout.webp'));
  return { style, used };
}
