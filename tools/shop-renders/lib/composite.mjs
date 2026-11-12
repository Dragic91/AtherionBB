// Composite product art for offers without a renderable model (services, tokens, bundles, icon-only items):
// the offer's client icon as a framed medallion, store cutout art (featured chest / gift box) for tokens, and bundles as a
// group shot of their lines' own renders. Same studio backdrop and sizes as the 3D renders.
import fs from 'node:fs';
import path from 'node:path';
import sharp from 'sharp';
import { SIZES, backdrop } from './renderer.mjs';
import { rgbaOf } from './model.mjs';
import { clientFS } from './common.mjs';

const STORE_SIDEBAR = 'ascension-store/web-20250410010446-spa-bundle/image/shop/sidebar';

const CATEGORY_ICON = { Mounts: 'mounts', Pets: 'pets', TamedPets: 'pets', Toys: 'toys', Armor: 'armor', Weapons: 'weapon', Misc: 'misc',
  Spells: 'illusions', Convenience: 'bag', services: 'services', guild: 'services', tomes: 'book', tokens: 'ticket', bundles: 'featured' };
let ASSETS = null;

async function iconPng(icon, size, category) {
  if (!icon) {
    // no client icon: the Store-tab category icon from the private pack (assets-private/shop/category-icon-*.png)
    const p = ASSETS && CATEGORY_ICON[category] && path.join(ASSETS, 'shop', `category-icon-${CATEGORY_ICON[category]}.png`);
    return p && fs.existsSync(p) ? sharp(p).resize(size, size, { kernel: 'lanczos3' }).png().toBuffer() : null;
  }
  const p = `Interface\\Icons\\${icon.replace(/\.blp$/i, '')}.blp`;
  if (!clientFS().exists(p)) return iconPng(null, size, category);
  const img = rgbaOf(p);
  // icons carry a dark 1-2 px border on most textures: trim 6% then upscale
  const crop = Math.round(img.width * 0.06);
  return sharp(Buffer.from(img.rgba.buffer, img.rgba.byteOffset, img.rgba.byteLength), { raw: { width: img.width, height: img.height, channels: 4 } })
    .extract({ left: crop, top: crop, width: img.width - 2 * crop, height: img.height - 2 * crop })
    .resize(size, size, { kernel: 'lanczos3' }).sharpen({ sigma: 0.8 }).png().toBuffer();
}

async function dominant(png) {
  const { dominant: d } = await sharp(png).stats();
  return d;
}

function medallionSVG(size, color) {
  const r = Math.round(size * 0.1), c = `rgb(${color.r},${color.g},${color.b})`;
  return Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${size * 2}" height="${size * 2}">
  <defs>
    <radialGradient id="glow" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="${c}" stop-opacity="0.55"/><stop offset="1" stop-color="${c}" stop-opacity="0"/></radialGradient>
    <linearGradient id="gold" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#f6d08a"/><stop offset="0.5" stop-color="#9c6a2a"/><stop offset="1" stop-color="#e9b45c"/></linearGradient>
  </defs>
  <circle cx="${size}" cy="${size}" r="${size}" fill="url(#glow)"/>
  <rect x="${size / 2 - 10}" y="${size / 2 - 10}" width="${size + 20}" height="${size + 20}" rx="${r + 6}" fill="#0c0a09" stroke="url(#gold)" stroke-width="7"/>
</svg>`);
}

function roundMask(size) {
  const r = Math.round(size * 0.1);
  return Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}"><rect width="${size}" height="${size}" rx="${r}" fill="#fff"/></svg>`);
}

// Transparent layer W x H with the icon medallion centred (optionally over store art).
async function iconLayer(icon, w, h, { art = null, category = null } = {}) {
  const size = Math.round(Math.min(w, h) * (art ? 0.26 : 0.4));
  const ic = await iconPng(icon, size, category);
  const comps = [];
  if (art) {
    const a = await sharp(art).resize(Math.round(w * 0.62), Math.round(h * 0.72), { fit: 'inside' }).png().toBuffer();
    const m = await sharp(a).metadata();
    comps.push({ input: a, left: Math.round((w - m.width) / 2), top: Math.round(h * 0.47 - m.height / 2) });
  }
  if (ic) {
    const col = await dominant(ic);
    const rounded = await sharp(ic).composite([{ input: roundMask(size), blend: 'dest-in' }]).png().toBuffer();
    const med = await sharp(medallionSVG(size, col)).png().toBuffer();
    const cx = art ? Math.round(w * 0.78) : Math.round(w / 2), cy = art ? Math.round(h * 0.74) : Math.round(h * 0.47);
    comps.push({ input: med, left: cx - size, top: cy - size });
    comps.push({ input: rounded, left: cx - size / 2, top: cy - size / 2 });
  }
  if (!comps.length) return null;
  return sharp({ create: { width: w, height: h, channels: 4, background: { r: 0, g: 0, b: 0, alpha: 0 } } }).composite(comps).png().toBuffer();
}


// Bundle: up to 3 line cutouts side by side (centre one larger), else the featured chest + icon.
async function bundleLayer(lineCutouts, w, h) {
  const pick = lineCutouts.slice(0, 3);
  const comps = [];
  const slots = pick.length === 1 ? [[0.5, 0.95]] : pick.length === 2 ? [[0.32, 0.72], [0.68, 0.72]] : [[0.24, 0.62], [0.76, 0.62], [0.5, 0.82]];
  for (let i = 0; i < pick.length; i++) {
    const [cx, s] = slots[i];
    const img = await sharp(pick[i]).trim({ threshold: 2 }).resize(Math.round(w * s * 0.62), Math.round(h * s * 0.86), { fit: 'inside' }).png().toBuffer();
    const m = await sharp(img).metadata();
    comps.push({ input: img, left: Math.max(0, Math.min(w - m.width, Math.round(w * cx - m.width / 2))), top: Math.max(0, Math.min(h - m.height, Math.round(h * 0.93 - m.height))) });
  }
  return sharp({ create: { width: w, height: h, channels: 4, background: { r: 0, g: 0, b: 0, alpha: 0 } } }).composite(comps).png().toBuffer();
}

export function storeArt(assets, name) {
  const p = path.join(assets, STORE_SIDEBAR, name);
  return fs.existsSync(p) ? p : null;
}

/** Writes hero.webp, card.webp, cutout.webp for a composite offer. Returns { style, used } or null. */
export async function writeComposite(dir, offer, { assets, lineCutouts = [] }) {
  const [hw, hh] = SIZES.hero, [cw, ch] = SIZES.card;
  let style, hero, card;
  const used = [];
  ASSETS = assets;
  if (offer.kind === 'bundle' && lineCutouts.length) {
    style = 'bundle-lines';
    hero = await bundleLayer(lineCutouts, hw, hh);
    card = await bundleLayer(lineCutouts, cw, ch);
  } else {
    let art = null;
    if (offer.kind === 'bundle' || offer.category === 'tokens' || /Warchest|War Cache|Battle Cache|Bundle|Coffer|Cache/i.test(offer.name)) { art = storeArt(assets, 'featured.webp'); style = 'store-art+icon'; }
    else if (/Hearthstone/i.test(offer.name)) { art = storeArt(assets, 'hearthstone.webp'); style = 'store-art+icon'; }
    else style = 'icon-medallion';
    if (art) used.push(path.relative(assets, art).replace(/\\/g, '/'));
    hero = await iconLayer(offer.icon, hw, hh, { art, category: offer.category });
    card = await iconLayer(offer.icon, cw, ch, { art, category: offer.category });
    if (!hero && art) { hero = await iconLayer(null, hw, hh, { art }); card = await iconLayer(null, cw, ch, { art }); }
  }
  if (!hero) return null;
  if (offer.icon) used.push(`Interface\\Icons\\${offer.icon.replace(/\.blp$/i, '')}.blp`);
  else if (style !== 'bundle-lines' && CATEGORY_ICON[offer.category]) used.push(`shop/category-icon-${CATEGORY_ICON[offer.category]}.png`);
  await sharp(await backdrop(hw, hh)).composite([{ input: hero }]).webp({ quality: 90 }).toFile(path.join(dir, 'hero.webp'));
  await sharp(await backdrop(cw, ch)).composite([{ input: card }]).webp({ quality: 88 }).toFile(path.join(dir, 'card.webp'));
  await sharp(hero).webp({ quality: 90, alphaQuality: 90 }).toFile(path.join(dir, 'cutout.webp'));
  return { style, used };
}
