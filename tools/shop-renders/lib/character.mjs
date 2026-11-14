// Armor/transmog on a neutral character: the client's own character model (default: human male), body texture composited
// like the client does (CharSections skin/face/underwear + ItemDisplayInfo texture components per body region), item
// geosets from ItemDisplayInfo.GeosetGroup, helm/shoulder/weapon models attached at the M2 attachment points.
import sharp from 'sharp';
import { dbc, clientFS } from './common.mjs';
import { loadModel, resolveTextures, rgbaOf, findItemModel, dirOf } from './model.mjs';

export const RACES = { 1: ['Human', 'Hu'], 2: ['Orc', 'Or'], 3: ['Dwarf', 'Dw'], 4: ['NightElf', 'Ni'], 5: ['Scourge', 'Sc'], 6: ['Tauren', 'Ta'],
  7: ['Gnome', 'Gn'], 8: ['Troll', 'Tr'], 10: ['BloodElf', 'Be'], 11: ['Draenei', 'Dr'] };

// body texture regions on the 256x256 layout (x, y, w, h)
const REGION = { armUpper: [0, 0, 128, 64], armLower: [0, 64, 128, 64], hand: [0, 128, 128, 32], faceUpper: [0, 160, 128, 32],
  faceLower: [0, 192, 128, 64], torsoUpper: [128, 0, 128, 64], torsoLower: [128, 64, 128, 32], legUpper: [128, 96, 128, 64],
  legLower: [128, 160, 128, 64], foot: [128, 224, 128, 32] };
const IDI_REGIONS = [['armUpper', 'ArmUpperTexture'], ['armLower', 'ArmLowerTexture'], ['hand', 'HandTexture'], ['torsoUpper', 'TorsoUpperTexture'],
  ['torsoLower', 'TorsoLowerTexture'], ['legUpper', 'LegUpperTexture'], ['legLower', 'LegLowerTexture'], ['foot', 'FootTexture']];
// body texture layering order by inventory type (later wins)
const LAYER = { 4: 1, 7: 2, 8: 3, 5: 4, 20: 4, 9: 5, 10: 6, 6: 7, 19: 8 };
export const INV_NAME = { 1: 'head', 3: 'shoulder', 4: 'shirt', 5: 'chest', 6: 'waist', 7: 'legs', 8: 'feet', 9: 'wrist', 10: 'hands', 16: 'back',
  19: 'tabard', 20: 'robe', 13: 'one-hand', 14: 'shield', 15: 'ranged', 17: 'two-hand', 21: 'main-hand', 22: 'off-hand', 23: 'held', 25: 'thrown', 26: 'ranged', 28: 'relic' };

function charSection(race, sex, type, variation, color) {
  for (const r of dbc('CharSections').rows()) {
    if (r.u(1) === race && r.u(2) === sex && r.u(3) === type && r.u(8) === variation && r.u(9) === color) return [r.s(4), r.s(5), r.s(6)];
  }
  return null;
}

function hairGeoset(race, sex, style) {
  for (const r of dbc('CharHairGeosets').rows()) if (r.u(1) === race && r.u(2) === sex && r.u(3) === style) return r.u(4);
  return 0;
}

function componentPath(dir, name, sex) {
  const fs = clientFS();
  const base = `Item\\TextureComponents\\${dir}\\${name}`;
  for (const p of [`${base}_${sex ? 'F' : 'M'}.blp`, `${base}_U.blp`, `${base}.blp`]) if (fs.exists(p)) return p;
  return null;
}

async function regionPng(path, w, h) {
  const img = rgbaOf(path);
  if (!img) return null;
  return sharp(Buffer.from(img.rgba.buffer, img.rgba.byteOffset, img.rgba.byteLength), { raw: { width: img.width, height: img.height, channels: 4 } })
    .resize(w, h, { fit: 'fill' }).png().toBuffer();
}

// Neutral base outfit (v3 art direction: no bare mannequin under a single piece, a tabard or a worn look): the client's
// own Blackened Defias Armor / Leggings / Boots / Gloves displays - plain charcoal cloth and leather, full sleeves, on both
// genders. Only slots the offer leaves empty are filled; a shirt offer keeps its chest slot free, a robe its legs.
export const BASE_OUTFIT = { 5: 6371, 7: 22147, 8: 17001, 10: 22146 };
export function outfitFor(items) {
  const has = new Set(items.map((i) => i.inv));
  const add = [];
  if (!has.has(5) && !has.has(20) && !has.has(4)) add.push({ inv: 5, display: BASE_OUTFIT[5], base: true });
  if (!has.has(7) && !has.has(20)) add.push({ inv: 7, display: BASE_OUTFIT[7], base: true });
  if (!has.has(8)) add.push({ inv: 8, display: BASE_OUTFIT[8], base: true });
  if (!has.has(10)) add.push({ inv: 10, display: BASE_OUTFIT[10], base: true });
  return add;
}

/**
 * items: [{ inv, display }] ; returns { parts, info } for buildGLB (part 0 = the character).
 */
export async function characterParts(items, { race = 1, sex = 0, skin = 0, face = 0, hairStyle = sex ? 4 : 5, hairColor = 0, extra = [], filler = 'charcoal' } = {}) {
  const [raceName, code] = RACES[race];
  const sexName = sex ? 'Female' : 'Male';
  const body = loadModel(`Character\\${raceName}\\${sexName}\\${raceName}${sexName}.m2`);
  const IDI = dbc('ItemDisplayInfo');
  const missing = [];

  // geosets
  const geo = { 1: 1, 2: 1, 3: 1, 4: 1, 5: 1, 7: 2, 8: 1, 9: 1, 10: 1, 11: 1, 12: 1, 13: 1, 14: 1, 15: 1, 16: 1, 17: 1, 18: 1, 19: 1, 20: 1 };
  let hair = hairGeoset(race, sex, hairStyle);
  const by = {};
  for (const it of items) by[it.inv] = it;
  const gg = (it) => { const r = IDI.row(it.display); return r ? [r.u(7), r.u(8), r.u(9)] : [0, 0, 0]; };
  for (const it of [...items].sort((a, b) => (LAYER[a.inv] || 0) - (LAYER[b.inv] || 0))) {
    const g = gg(it);
    switch (it.inv) {
      case 10: geo[4] = 1 + g[0]; break;
      case 8: geo[5] = 1 + g[0]; break;
      case 4: case 5: case 20: geo[8] = 1 + g[0]; if (g[2]) geo[13] = 1 + g[2]; break;
      case 7: geo[9] = 1 + g[1]; if (g[2]) geo[13] = 1 + g[2]; break;
      case 6: geo[18] = 1 + g[0]; break;
      case 16: geo[15] = 2 + g[0]; break; // 1501 = no cape; capes start at 1502
      case 19: geo[12] = 1 + g[0] || 2; break;
      case 1: { // helm: HelmetGeosetVisData (per gender) hides hair / ears for races whose bit is set
        const hv = dbc('HelmetGeosetVisData').row(IDI.row(it.display)?.u(13 + sex) || 0);
        if (!hv || (hv.i(1) >> race) & 1) hair = -1;
        if (hv && (hv.i(5) >> race) & 1) geo[7] = 1;
        break;
      }
      default: break;
    }
  }
  if (by[19]) geo[12] = Math.max(geo[12], 2);
  const visible = (sm) => {
    const id = sm.id;
    if (id === 0) return true;
    if (id < 100) return id === hair;
    const g = Math.floor(id / 100);
    return geo[g] !== undefined && id === g * 100 + geo[g];
  };

  // body texture
  const skinTex = charSection(race, sex, 0, 0, skin);
  const baseImg = rgbaOf(skinTex[0]);
  const S = baseImg.width; // 256 (classic) or 512 (HD)
  const k = S / 256;
  const layers = [];
  const hits = {}; // item display -> textures/models it actually contributed (an item that shows nothing = 0)
  const hit = (d) => { hits[d] = (hits[d] || 0) + 1; };
  const maskLayers = []; // the offered items' texture coverage, white on black (item-only mask pass, QA item coverage)
  const put = async (region, path, display, base = false) => {
    if (!path) return;
    const [x, y, w, h] = REGION[region];
    let png = await regionPng(path, w * k, h * k);
    // the base outfit is a plain neutral so the offered item stays the subject: charcoal under light items, a warm
    // light grey under dark ones (filler 'light', chosen by build.mjs from the measured item / filler contrast)
    if (png && base) {
      png = filler === 'light'
        ? await sharp(png).greyscale().linear(0.45, 92).tint({ r: 214, g: 200, b: 182 }).png().toBuffer()
        : await sharp(png).modulate({ saturation: 0.12, brightness: 0.72 }).png().toBuffer();
    }
    if (!png) { missing.push(path); return; }
    layers.push({ input: png, left: x * k, top: y * k });
    if (display) hit(display);
    if (display) {
      // item mask: offered item white, base outfit grey (QA measures the item against the filler), all else black
      const a = await sharp(png).ensureAlpha().extractChannel(3).png().toBuffer();
      const fill = await sharp({ create: { width: w * k, height: h * k, channels: 3, background: base ? '#808080' : '#ffffff' } }).joinChannel(a).png().toBuffer();
      maskLayers.push({ input: fill, left: x * k, top: y * k });
    }
  };
  const faceTex = charSection(race, sex, 1, face, skin);
  if (faceTex) { await put('faceLower', faceTex[0]); await put('faceUpper', faceTex[1]); }
  const under = charSection(race, sex, 4, 0, skin);
  if (under) { await put('legUpper', under[0]); if (under[1]) await put('torsoUpper', under[1]); }
  // the base outfit is painted first, so an offered piece (bracers over the outfit's glove cuffs, a belt) always shows
  const layerOf = (it) => (it.base ? -10 : 0) + (LAYER[it.inv] || 0);
  for (const it of [...items].sort((a, b) => layerOf(a) - layerOf(b))) {
    const r = IDI.row(it.display);
    if (!r) { missing.push('IDI ' + it.display); continue; }
    for (let i = 0; i < 8; i++) {
      const name = r.s(15 + i);
      if (!name) continue;
      const [region, dir] = IDI_REGIONS[i];
      const p = componentPath(dir, name, sex);
      if (p) await put(region, p, it.display, it.base); else missing.push(`${dir}\\${name}`);
    }
  }
  const bodyPng = await sharp(Buffer.from(baseImg.rgba.buffer, baseImg.rgba.byteOffset, baseImg.rgba.byteLength), { raw: { width: S, height: S, channels: 4 } })
    .composite(layers).png().toBuffer();
  const maskBody = await sharp({ create: { width: S, height: S, channels: 4, background: { r: 0, g: 0, b: 0, alpha: 1 } } }).composite(maskLayers).png().toBuffer();
  const replace = { 1: { png: bodyPng, key: 'body' } };
  const hairTex = charSection(race, sex, 3, hairStyle, hairColor);
  if (hairTex && hairTex[0]) replace[6] = hairTex[0];
  if (by[16]) {
    const r = IDI.row(by[16].display);
    const t = r && r.s(3);
    if (t) { replace[2] = `Item\\ObjectComponents\\Cape\\${t}`; hit(by[16].display); }
  }
  const textures = await resolveTextures(body, replace);
  const parts = [{ name: 'character', ...body, texture: (i) => textures[i] || null, visible, maskBody, capeOffered: !!by[16] && !by[16].base }];

  // attached models
  const attach = async (display, slot, dirName, attachId, suffix) => {
    const r = IDI.row(display);
    if (!r) return;
    const name = r.s(1 + slot), tex = r.s(3 + slot);
    if (!name) return;
    let file = name.replace(/\.(mdx|mdl|m2)$/i, '') + (suffix || '') + '.m2';
    const p = findItemModel(file, dirName);
    if (!p) { missing.push(dirName + '\\' + file); return; }
    const m = loadModel(p);
    const tx = await resolveTextures(m, tex ? { 2: dirOf(p) + tex } : {});
    parts.push({ name: `${dirName}${slot}`, ...m, texture: (i) => tx[i] || null, visible: null, attach: { part: 0, id: attachId } });
    hit(display);
  };
  if (by[1]) await attach(by[1].display, 0, 'Head', 11, '_' + code + (sex ? 'F' : 'M'));
  if (by[3]) { await attach(by[3].display, 0, 'Shoulder', 6); await attach(by[3].display, 1, 'Shoulder', 5); }
  const mh = by[21] || by[13] || by[17];
  if (mh) await attach(mh.display, 0, 'Weapon', 1);
  const oh = by[22] || by[23];
  if (oh) await attach(oh.display, 0, 'Weapon', 2);
  if (by[14]) await attach(by[14].display, 0, 'Shield', 0);
  if (by[15] || by[26]) await attach((by[15] || by[26]).display, 0, 'Weapon', 2);
  // extra models on attachment points (spell-visual looks: horns, wings, back-packs, auras); unknown ids fall back
  const has = (id) => body.m2.attachLookup[id] !== undefined && body.m2.attachLookup[id] >= 0;
  const FALLBACK = { 66: 11, 67: 11, 20: 11, 34: 15, 23: 12, 24: 12, 25: 12 };
  for (const x of extra) {
    const id = has(x.attach) ? x.attach : has(FALLBACK[x.attach]) ? FALLBACK[x.attach] : 19;
    try {
      const m = loadModel(x.path);
      const tx = await resolveTextures(m, {});
      parts.push({ name: 'extra' + parts.length, ...m, texture: (i) => tx[i] || null, visible: null, attach: { part: 0, id } });
    } catch (e) { missing.push(x.path + ': ' + e.message); }
  }
  return { parts, info: { model: body.path, race: raceName, sex: sexName, geosets: geo, hair, missing, hits } };
}

const flat = (hex) => sharp({ create: { width: 8, height: 8, channels: 4, background: hex } }).png().toBuffer();
/**
 * Item-only mask parts (v3.1): the same geometry with the offered items white and everything else (skin, hair, base
 * outfit) black, for the renderer's item mask pass (build.mjs -> page/render.html itemMask). Body texture: the white
 * coverage of the offered items' texture components; attached item models (helm, shoulders, weapons): white.
 */
export async function maskParts(parts) {
  const white = { png: await flat('#ffffff'), key: 'mask-white' }, black = { png: await flat('#000000'), key: 'mask-black' };
  return parts.map((p, n) => {
    if (n === 0) {
      return { ...p, texture: (i) => {
        const type = p.m2.textures[i]?.type;
        if (type === 1) return { png: p.maskBody, key: 'mask-body' };
        if (type === 2) return p.capeOffered ? white : black;
        return black;
      } };
    }
    return { ...p, texture: () => white };
  });
}
