// Client display records -> M2 parts (+ textures as PNG) ready for buildGLB.
import sharp from 'sharp';
import { parseM2, parseSkin } from './m2.mjs';
import { decodeBLP } from './blp.mjs';
import { clientFS, dbc, mdxToM2 } from './common.mjs';

// sequences exported to model.glb (AnimationData ids); external .anim files are read only for these
export const EXPORT_ANIMS = [{ id: 0, name: 'Stand' }, { id: 4, name: 'Walk' }, { id: 5, name: 'Run' }, { id: 94, name: 'MountSpecial' },
  { id: 135, name: 'Fly' }, { id: 60, name: 'EmoteTalk' }];

const pngCache = new Map();

export async function blpToPng(path, maxSize = 1024) {
  const key = path.toLowerCase();
  if (pngCache.has(key)) return pngCache.get(key);
  let res = null;
  const buf = clientFS().read(path);
  if (buf) {
    try {
      const img = decodeBLP(buf);
      let s = sharp(Buffer.from(img.rgba.buffer, img.rgba.byteOffset, img.rgba.byteLength), { raw: { width: img.width, height: img.height, channels: 4 } });
      if (Math.max(img.width, img.height) > maxSize) s = s.resize(maxSize, maxSize, { fit: 'inside' });
      res = { png: await s.png({ compressionLevel: 9 }).toBuffer(), key: path.replace(/^.*\\/, '').replace(/\.blp$/i, ''), width: img.width, height: img.height, path };
    } catch (e) {
      res = null;
    }
  }
  if (pngCache.size > 300) pngCache.clear();
  pngCache.set(key, res);
  return res;
}

export function rgbaOf(path) {
  const buf = clientFS().read(path);
  return buf ? decodeBLP(buf) : null;
}

export function dirOf(p) { return p.replace(/[^\\]+$/, ''); }

export function loadModel(path) {
  const fs = clientFS();
  path = mdxToM2(path.replace(/\//g, '\\'));
  const buf = fs.read(path);
  if (!buf) throw new Error('model not in client: ' + path);
  const base = path.replace(/\.m2$/i, '');
  const m2 = parseM2(buf, {
    loadAnim: (s) => EXPORT_ANIMS.some((a) => a.id === s.id) ? fs.read(`${base}${String(s.id).padStart(4, '0')}-${String(s.sub).padStart(2, '0')}.anim`) : null,
  });
  const skinBuf = fs.read(base + '00.skin');
  if (!skinBuf) throw new Error('skin missing: ' + base + '00.skin');
  return { path, m2, skin: parseSkin(skinBuf) };
}

// Pre-resolve every texture slot of a model: type 0 = file name in the M2, others via the replaceable map.
export async function resolveTextures(model, replace = {}) {
  const out = {};
  for (let i = 0; i < model.m2.textures.length; i++) {
    const t = model.m2.textures[i];
    let file = t.type === 0 ? t.file : replace[t.type];
    if (!file) continue;
    if (typeof file === 'object' && file.png) { out[i] = file; continue; }
    if (!/\.blp$/i.test(file)) file += '.blp';
    const png = await blpToPng(file);
    if (png) out[i] = png;
  }
  return out;
}

export function geosetFilter(geosetData) {
  if (!geosetData) return null;
  const sel = {};
  for (let g = 1; g <= 8; g++) { const n = (geosetData >>> ((g - 1) * 4)) & 15; if (n) sel[g] = g * 100 + n; }
  return (sm) => { const g = Math.floor(sm.id / 100); return sel[g] === undefined || sm.id === sel[g]; };
}

// CreatureDisplayInfo -> part (model, replaceable textures 11/12/13, baked NPC texture, geoset data)
export async function creaturePart(displayId) {
  const CDI = dbc('CreatureDisplayInfo'), CMD = dbc('CreatureModelData'), EXTRA = dbc('CreatureDisplayInfoExtra');
  const d = CDI.row(displayId);
  if (!d) throw new Error('CreatureDisplayInfo ' + displayId + ' missing');
  const md = CMD.row(d.u(1));
  if (!md) throw new Error('CreatureModelData ' + d.u(1) + ' missing');
  const modelPath = mdxToM2(md.s(2));
  const model = loadModel(modelPath);
  const dir = dirOf(model.path);
  const replace = {};
  [6, 7, 8].forEach((f, k) => { const v = d.s(f); if (v) replace[11 + k] = dir + v; });
  const extraId = d.u(3);
  let info = { model: model.path, modelData: d.u(1), scale: d.f(4), textures: Object.values(replace) };
  if (extraId) {
    const x = EXTRA.row(extraId);
    if (x && x.s(20)) { replace[1] = 'Textures\\BakedNpcTextures\\' + x.s(20); info.baked = replace[1]; }
    info.extra = extraId;
  }
  const textures = await resolveTextures(model, replace);
  return { name: 'creature', ...model, texture: (i) => textures[i] || null, visible: geosetFilter(d.u(14)), info, missingTextures: model.m2.textures.map((t, i) => (textures[i] ? null : t.type + ':' + (t.file || replace[t.type] || '?'))).filter(Boolean) };
}

export async function gameObjectPart(displayId) {
  const G = dbc('GameObjectDisplayInfo');
  const d = G.row(displayId);
  if (!d) throw new Error('GameObjectDisplayInfo ' + displayId + ' missing');
  const file = d.s(1);
  if (/\.wmo$/i.test(file)) throw new Error('gameobject is a WMO (not supported): ' + file);
  const model = loadModel(file);
  const textures = await resolveTextures(model, {});
  return { name: 'object', ...model, texture: (i) => textures[i] || null, visible: null, info: { model: model.path } };
}

const ITEM_DIRS = ['Weapon', 'Shield', 'Quiver', 'Ammo', 'Head', 'Shoulder', 'Pouch', 'Cape', 'Buckle', 'Lantern', 'Collections'];

export function findItemModel(name, sub) {
  const fs = clientFS();
  const m2 = mdxToM2(name);
  if (/\\/.test(m2) && fs.exists(m2)) return m2;
  for (const d of sub ? [sub, ...ITEM_DIRS] : ITEM_DIRS) {
    const p = `Item\\ObjectComponents\\${d}\\${m2}`;
    if (fs.exists(p)) return p;
  }
  return null;
}

// ItemDisplayInfo model slot k (0/1) as a standalone part (weapons, shields, off-hands, item models)
export async function itemPart(displayId, k = 0, sub = null) {
  const IDI = dbc('ItemDisplayInfo');
  const d = IDI.row(displayId);
  if (!d) throw new Error('ItemDisplayInfo ' + displayId + ' missing');
  if (k === 0 && !d.s(1) && d.s(2)) k = 1; // some displays carry their only model in slot 2 (ammo / off-hand style)
  const name = d.s(1 + k), tex = d.s(3 + k);
  if (!name) throw new Error('ItemDisplayInfo ' + displayId + ' has no model ' + k);
  const path = findItemModel(name, sub);
  if (!path) throw new Error('item model not found: ' + name);
  const model = loadModel(path);
  const replace = tex ? { 2: dirOf(path) + tex } : {};
  const textures = await resolveTextures(model, replace);
  return { name: 'item' + k, ...model, texture: (i) => textures[i] || null, visible: null, info: { model: path, texture: replace[2] || null } };
}
