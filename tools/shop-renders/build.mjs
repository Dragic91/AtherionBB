// Step 2: convert + render every resolved offer into <out>/<sku>/ (model.glb, hero.webp, card.webp, cutout.webp; armor also
// the -female variant). Models: M2 -> GLB (lib/gltf.mjs), rendered headless (lib/renderer.mjs), checked (lib/qa.mjs).
// Offers without a model, services, tokens and bundles get designed composite art (lib/composite.mjs).
// v3 art direction (docs/systems/P20-shop-renders.md section 7): mounts are kept (group 'mounts' is skipped unless
// --groups names it); armor and worn looks wear the neutral base outfit on every slot the offer leaves empty; 'ghost'
// bodies are re-rendered solid; bundles are a showcase grid of their contents.
// Incremental: an offer is redone only when its plan changed or --force.
//   node build.mjs [--only sku,sku] [--groups armor,pets,...] [--render creature,...] [--limit N] [--force] [--composites-only]
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { args, readJSON, writeJSON, mkdirp } from './lib/common.mjs';
import { applyCatalogFixes } from './lib/catalog-fixes.mjs';
import { creaturePart, gameObjectPart, itemPart, loadModel, resolveTextures, EXPORT_ANIMS } from './lib/model.mjs';
import { characterParts, outfitFor } from './lib/character.mjs';
import { groupOf } from './lib/groups.mjs';
import { buildGLB } from './lib/gltf.mjs';
import { Renderer, writeImages, backdrop, SIZES } from './lib/renderer.mjs';
import sharp from 'sharp';
import { writeComposite, MAX_TILES, bundleRects, emblemTile } from './lib/composite.mjs';
import { darkPatchScore, backgroundMismatch, blowoutScore, blowoutFlag, ghostScore, GHOST_LIMIT, frameFit } from './lib/qa.mjs';

// Blown-out stills (additive particles / cards piling up at rest, e.g. missile models): retry with dimmer particles, then
// without particles, then with dimmer additive cards; the chosen hints are written into the GLB (asset.extras) so the
// interactive viewer shows the same thing (wow-model-core.js renderHints).
const BLOWOUT_LADDER = [{ particleIntensity: 0.35 }, { particleIntensity: 0 }, { particleIntensity: 0, additiveIntensity: 0.4 }, { particleIntensity: 0, additiveIntensity: 0.15 }];
function patchGlbHints(file, hints) {
  const b = fs.readFileSync(file);
  const jlen = b.readUInt32LE(12);
  const j = JSON.parse(b.toString('utf8', 20, 20 + jlen));
  j.asset.extras = { ...(j.asset.extras || {}), ...hints };
  let json = Buffer.from(JSON.stringify(j), 'utf8');
  json = Buffer.concat([json, Buffer.alloc((4 - (json.length % 4)) % 4, 0x20)]);
  const rest = b.subarray(20 + jlen);
  const head = Buffer.alloc(20);
  head.write('glTF', 0, 'latin1'); head.writeUInt32LE(2, 4); head.writeUInt32LE(20 + json.length + rest.length, 8);
  head.writeUInt32LE(json.length, 12); head.write('JSON', 16, 'latin1');
  fs.writeFileSync(file, Buffer.concat([head, json, rest]));
}
// auto-fit (v3): wide wings, glow cards and particles reach past the vertex-based framing; widen the margins until the
// subject neither touches a frame edge (the bottom edge of 'band' shots is cut on purpose) nor spans > 84 % of the frame
async function fitted(file, view) {
  let v = { ...view };
  let shots = await renderer.render(file, v);
  for (let i = 0; i < 6; i++) {
    let ok = true;
    const pan = {};
    for (const k of ['hero', 'card']) {
      const [w, h] = SIZES[k];
      const f = await frameFit(shots[k], await backdrop(w, h));
      const e = f.edges;
      // a focus band may cut the body where the band ends (cutTop: the band stops below the head; cutBottom: above the feet)
      const cutTop = v.focusBand && v.focusBand[1] < 0.99, cutBottom = v.focusBand && v.focusBand[0] > 0.01;
      const clip = (e.top > 0.01 && !cutTop) || (e.bottom > 0.01 && !cutBottom) || e.left > 0.01 || e.right > 0.01;
      if (clip || (v.focusBand ? f.bw > 0.9 || (!cutTop && f.bh > 0.93) : f.cover > 0.84)) ok = false;
      // off-centre subjects (a kite's string, a long tail): pan the view so the subject's box is centred
      const prev = v.pan?.[k] || [0, 0];
      if (Math.abs(f.cx) > 0.06 || (!v.focusBand && Math.abs(f.cy) > 0.1)) { ok = false; pan[k] = [prev[0] + f.cx, v.focusBand ? prev[1] : prev[1] + f.cy]; } else pan[k] = prev;
    }
    if (ok) break;
    v = { ...v, pan, heroMargin: (v.heroMargin ?? 0.18) + 0.06, cardMargin: (v.cardMargin ?? 0.18) + 0.06 };
    // still too wide after three steps: big additive glow cards (water / light planes) are dimmed
    if (i >= 3) v.hints = { ...(v.hints || {}), additiveIntensity: 0.35 };
    shots = await renderer.render(file, v);
  }
  return { shots, view: v };
}

// the dressed base mannequin alone, rendered with a given view (cached): reference for 'is the worn look visible'
const mannequinRef = new Map();
async function diffFromMannequin(cardPng, view, refName = 'mannequin', make = async () => buildGLB((await characterParts(outfitFor([]), {})).parts, { animations: EXPORT_ANIMS }).glb) {
  const key = refName + JSON.stringify({ ...view, hints: undefined, pan: undefined });
  if (!mannequinRef.has(key)) {
    const dir = mkdirp(path.join(o.out, '_work', 'qa-reference', 'views'));
    const glb = path.join(dir, refName + ".glb");
    if (!fs.existsSync(glb)) fs.writeFileSync(glb, await make());
    const r = await renderer.render(glb, { ...view, pan: undefined });
    mannequinRef.set(key, await sharp(r.card).resize(...SIZES.card).removeAlpha().raw().toBuffer());
  }
  const ref = mannequinRef.get(key);
  const cur = await sharp(cardPng).resize(...SIZES.card).removeAlpha().raw().toBuffer();
  let n = 0;
  for (let i = 0; i < cur.length; i += 3) if (Math.max(Math.abs(cur[i] - ref[i]), Math.abs(cur[i + 1] - ref[i + 1]), Math.abs(cur[i + 2] - ref[i + 2])) > 40) n++;
  return n / (cur.length / 3);
}

async function renderChecked(dir, glbName, view, suffix, ghostCheck = false) {
  let { shots, view: fit } = await fitted(path.join(dir, glbName), view);
  view = fit;
  let img = await writeImages(dir, shots, suffix);
  // ghost body (alpha-blended celestial / spectral skin reads as an empty silhouette): draw the body solid
  let ghost = ghostCheck ? await ghostScore(fs.readFileSync(path.join(dir, `cutout${suffix}.webp`))) : 0;
  let solid = null;
  // ladder: alpha-blended body drawn solid, then (bodies that are one big additive glow) additive body batches solid too
  const from = ghost;
  for (const h of [{ solidBlend: true }, { solidBlend: true, solidAdditive: true }]) {
    if (ghost <= GHOST_LIMIT) break;
    if (h.solidAdditive && !['creature', 'mount'].includes(ghostCheck)) break; // additive bodies drawn solid: spectral pets and mounts
    solid = h;
    view = { ...view, hints: { ...(view.hints || {}), ...h } };
    shots = await renderer.render(path.join(dir, glbName), view);
    img = await writeImages(dir, shots, suffix);
    ghost = await ghostScore(fs.readFileSync(path.join(dir, `cutout${suffix}.webp`)));
  }
  if (solid) solid = { ...solid, from: +from.toFixed(3) };
  let bo = await blowoutScore(fs.readFileSync(path.join(dir, `hero${suffix}.webp`)));
  let hints = null;
  const first = bo;
  for (const h of BLOWOUT_LADDER) {
    if (!blowoutFlag(bo)) break;
    hints = h;
    shots = await renderer.render(path.join(dir, glbName), { ...view, hints: { ...(view.hints || {}), ...h } });
    img = await writeImages(dir, shots, suffix);
    bo = await blowoutScore(fs.readFileSync(path.join(dir, `hero${suffix}.webp`)));
  }
  const keep = { ...(view.hints?.hide ? { hide: view.hints.hide } : {}), ...(view.hints?.outline ? { outline: view.hints.outline } : {}), ...(view.hints?.additiveIntensity !== undefined ? { additiveIntensity: view.hints.additiveIntensity } : {}) };
  if (hints || solid || Object.keys(keep).length) { const { from: _f, ...sh } = solid || {}; patchGlbHints(path.join(dir, glbName), { ...keep, ...(hints || {}), ...sh }); }
  return { shots, img, view, ghost: { score: +ghost.toFixed(3), solidFrom: solid?.from }, blowout: { solidCells: bo.solidCells, whiteRatio: +bo.whiteRatio.toFixed(4), flag: blowoutFlag(bo) || undefined,
    fixedFrom: hints ? first.solidCells : undefined, hints: hints || undefined } };
}

const o = args();
const R = readJSON(path.join(o.out, '_work', 'resolve.json'));
applyCatalogFixes(R.offers); // lib/catalog-fixes.mjs (core rev_20261125_01)
// v3: services, guild services and currency packs always get designed art (the potion bottles of the service items are
// generic and read as a random model)
for (const x of R.offers) if (groupOf(x) === 'services' && x.plan.render !== 'composite') x.plan = { render: 'composite', reason: 'service / currency: designed art (v3)', was: x.plan.render };
// v3 manual resolutions (verified in the client DBCs): offers the resolver could not tie to a model
const OVERRIDES = {
  // vanity creature 357485 is in no creature source, but the client has the mount model: CreatureModelData 100225
  // Creatureoidelfhawkstridermount -> CreatureDisplayInfo 125987 (skins voidelfhawkstrider1/2)
  'v-558822': { render: 'mount', display: 125987, source: 'CreatureDisplayInfo by model (voidelfhawkstridermount)' },
  // vanity preview creatures missing from every creature source: the client's own model of the named creature
  // (CreatureModelData file name = the creature's name; skin by the colour in the offer name where the client has it).
  // UNVERIFIED against live screenshots: the exact skin of the Ascension vanity creature may differ.
  'v-1179006': { render: 'creature', display: 94473, source: 'client model abominationlord' },
  'v-1179079': { render: 'creature', display: 85445, source: 'client model drustvarbeastman (skin red)' },
  'v-1179011': { render: 'creature', display: 915, source: 'client model banshee' },
  'v-1179018': { render: 'creature', display: 43229, source: 'client model hoppingghost (skin white)' },
  'v-1179005': { render: 'creature', display: 84352, source: 'client model kingdazar' },
  'v-1179064': { render: 'creature', display: 95381, source: 'client model maldraxxusgladiator (skin bronze)' },
  'v-1179037': { render: 'creature', display: 96059, source: 'client model maldraxxusskeleton (armor blue)' },
  'v-1179019': { render: 'creature', display: 93157, source: 'client model mawshade' },
  'v-1178962': { render: 'creature', display: 98486, source: 'client model mawzombie' },
  'v-1179007': { render: 'creature', display: 88013, source: 'client model monkeyskeletoncaptain' },
  'v-499607': { render: 'creature', display: 48960, source: 'client model horsecostume_head' },
  'v-499606': { render: 'creature', display: 48961, source: 'client model horsecostume_back' },
  'v-101266': { render: 'creature', display: 48818, source: 'client model succubus2_fel' },
  'v-101265': { render: 'creature', display: 48814, source: 'client model succubus2' },
  'v-101267': { render: 'creature', display: 10070, source: 'client model succubus (pale blue skin)' },
  'v-320025': { render: 'creature', display: 68316, source: 'client model felstalker_pet' },
  'v-101263': { render: 'creature', display: 1130, source: 'client model voidwalker' },
};
for (const x of R.offers) if (OVERRIDES[x.sku]) x.plan = { ...OVERRIDES[x.sku], was: x.plan.render };
// per-model display hints (written into the GLB too, so the 3D viewer matches): static effect planes hidden
const HINTS = {
  'v-181261': { hide: ['ElectricEelViciousMount_6404134', 'electriceelviciousmount_red_3#b2', 'electriceelviciousmount_red_2#b4', 'electriceelviciousmount_red_1#b2'] }, // Horde Electro Eel: frozen lightning band
  'v-400018': { hide: ['t_vfx_borderfeathers'] }, // Seraph's Charger: frozen feather-light wing cards (white sheets)
  // celestial pets / form (alpha-blended starfield bodies, drawn solid by the ghost ladder): a lit contour and a softer
  // halo, so the starry body reads as the intended look rather than a ghosted render
  'v-98073': { outline: { color: '#a9dcff', width: 0.006 }, additiveIntensity: 0.7 },
  'v-54810': { outline: { color: '#a9dcff', width: 0.004 } },
  'v-97774': { outline: { color: '#a9dcff', width: 0.006 }, additiveIntensity: 0.7 },
  'v-680133': { hide: ['FX_cloth_dragonpvp_d_01_robe_blue'] }, // Set of the Azure Wing: frozen additive robe FX = a flat blue square
};
for (const x of R.offers) if (HINTS[x.sku]) x.plan = { ...x.plan, hints: HINTS[x.sku] };
// v3 designed art instead of a misleading model (verified on the round-3 contact sheets):
//  - the five Rune of Retreat hearthstones all resolved to the same summoned rock golem
//  - the two Gnomish Portable mail toys resolved to the same shapeless hood model
//  - weapon illusions: without an enchant visual they showed only the mannequin; on the showcase sword the enchant glow
//    is a few faint sparks, so eight illusions looked like the same plain sword (their own client icons tell them apart)
//  - the five arrow incarnations ('model' renders) are a faint streak of light: their client icon reads better
const EMBLEM = [/\bRune of Retreat\b/, /^Gnomish Portable /, /^Spiteful Apparition$/, /^Arcane Spheres$/, /^Wondrous Wisdomball$/, /^Pit Lord's Eye$/, /^Mark of the Naaru$/, /^Plaguethrower's Backpack /];
//  - Pit Lord's Eye: one huge frame-filling blob; Mark of the Naaru: a few sparks over a cut-off mannequin;
//    Plaguethrower's Backpacks: the pack floats above the mannequin's head (attachment offset)
//  - Wondrous Wisdomball: its crystal ball doodad renders as a featureless white sphere
//  - Arcane Spheres: its orbit models render as red smears behind the mannequin
//  - Spiteful Apparition: a skull drawn by one huge additive card that fills the frame with a flat blue plane
for (const x of R.offers) {
  if (x.plan.render === 'composite') continue;
  // creature 289612 is a generic invisible summon helper (ClockworkGiantHeart_NoAnim) shared by six unrelated toys
  if (x.plan.creature === 289612 || EMBLEM.some((re) => re.test(x.name)) || (/^Illusion:/.test(x.name) && ['spell-visual', 'illusion'].includes(x.plan.render)) || x.plan.render === 'model') x.plan = { render: 'composite', reason: 'designed art (v3: the resolved model misrepresents the product)', was: x.plan.render };
}
// emblem art: offers whose client icon is used by another offer too get a colour from their name (lib/composite.mjs)
const iconUse = {};
for (const x of R.offers) if (x.icon) iconUse[x.icon.toLowerCase()] = (iconUse[x.icon.toLowerCase()] || 0) + 1;
const iconMembers = {};
for (const x of R.offers) if (x.icon && iconUse[x.icon.toLowerCase()] > 1 && !['services', 'guild', 'tokens'].includes(x.category)) (iconMembers[x.icon.toLowerCase()] ||= []).push(x);
for (const list of Object.values(iconMembers)) [...list].sort((a, b) => a.name.localeCompare(b.name)).forEach((x, i) => { x.sharedIcon = true; x.variantIndex = i; });
let offers = R.offers;
if (o.only) { const s = new Set(String(o.only).split(',')); offers = offers.filter((x) => s.has(x.sku)); }
if (o.render) { const s = new Set(String(o.render).split(',')); offers = offers.filter((x) => s.has(x.plan.render)); }
// v3: mounts keep their round-2 renders unless asked for by --groups / --only (a mount that fails QA is redone by sku)
const groupsWanted = o.groups ? new Set(String(o.groups).split(',')) : null;
offers = offers.filter((x) => { const g = groupOf(x); return groupsWanted ? groupsWanted.has(g) : (o.only || g !== 'mounts' || x.plan.render === 'composite'); });
if (o.limit) offers = offers.slice(0, Number(o.limit));

const statusFile = path.join(o.out, '_work', 'build-status.json');
const status = fs.existsSync(statusFile) ? readJSON(statusFile) : {};
const PIPELINE = 8; // 7 = v3 (base outfit, ghost fix, designed composites) // bump when the renderer/converter output changes for every offer
const planHash = (x) => crypto.createHash('sha1').update(JSON.stringify([x.plan, x.icon, x.lines || [], PIPELINE])).digest('hex').slice(0, 12);
const safe = (sku) => sku.replace(/[^a-z0-9._-]/gi, '_');

// per-render camera/pose choices
const VIEW = {
  mount: { azimuth: 38, elevation: 12 },
  creature: { azimuth: 38, elevation: 12 },
  gameobject: { azimuth: 35, elevation: 22 },
  'item-model': { azimuth: 35, elevation: 18 },
  weapon: { azimuth: 90, elevation: 0, ground: false, diagonal: true, heroMargin: 0.2, cardMargin: 0.2 },
  armor: { azimuth: 30, elevation: 8, allPoints: true },
  model: { azimuth: 70, elevation: 10, ground: false, diagonal: true, heroMargin: 0.2, cardMargin: 0.2 },
  'spell-visual': { azimuth: 30, elevation: 8, allPoints: true },
  illusion: { azimuth: 90, elevation: 0, ground: false, diagonal: true, heroMargin: 0.2, cardMargin: 0.2 },
};
// single armor pieces: frame the body band the piece covers (fractions of the character's height, bottom = 0)
// v3: never crop the head; head / shoulder pieces = bust, torso / hand / waist pieces = knees-up three-quarter shot, legs and
// feet = full body (the frame may cut the body only at the bottom edge)
// v3.1 (coordinator review): a single-slot offer is framed on its slot so the item, not the base outfit, is the subject:
// head = head-and-shoulders bust, shoulders = upper body, chest / shirt / robe = torso, tabard = torso to the hem,
// hands / wrists = forearms and hands, waist = mid-body, legs = hip to feet, feet = lower legs; cloaks: 3/4 back view.
// Fractions of the character's height (feet = 0); a band that stops short of the head or the feet cuts the frame there.
const BAND = { 1: [0.72, 1], 3: [0.56, 1], 5: [0.42, 0.9], 4: [0.42, 0.9], 20: [0.3, 0.9], 19: [0.3, 0.9],
  10: [0.36, 0.56], 9: [0.4, 0.6], 6: [0.44, 0.68], 7: [0, 0.6], 8: [0, 0.26] };
// hands / wrists: near-profile, so the near forearm and hand fill the crop instead of two small hands at the frame edges
const ANGLE = { 1: { azimuth: 35, elevation: 6 }, 10: { azimuth: 70, elevation: 4 }, 9: { azimuth: 70, elevation: 4 }, 8: { azimuth: 30, elevation: 10 } };
const HEAD_ATTACH = new Set([11, 20, 66, 67]);
const HAND_ATTACH = new Set([1, 2, 21, 22]);
// looks that read well worn by the mannequin (head, back, chest); anything else (shoulder pets, base auras, hand props)
// sits at odd offsets on our mannequin and is shown on its own
const WORN_ATTACH = new Set([11, 12, 15, 20, 34, 66, 67]);
const worn = (m) => m.attach !== null && WORN_ATTACH.has(m.attach);

function viewFor(x) {
  const p = x.plan;
  const v = { ...VIEW[p.render] };
  if (p.hints) v.hints = { ...p.hints };
  if (p.render === 'weapon' && p.inv === 14) v.azimuth = -90;
  if (p.render === 'armor' && p.items.length === 1) {
    const inv = p.items[0].inv;
    if (inv === 16) Object.assign(v, { azimuth: 215, focusBand: [0.3, 1] }); // cloak: 3/4 back view, knees up
    else if (BAND[inv]) Object.assign(v, { focusBand: BAND[inv] }, ANGLE[inv] || {});
  }
  if (p.render === 'spell-visual') {
    if (!p.models.some(worn)) Object.assign(v, { azimuth: 38, elevation: 14 });
    else if (p.models.some((m) => HEAD_ATTACH.has(m.attach))) Object.assign(v, { focusBand: [0.55, 1], azimuth: 35, elevation: 6 });
    else if (p.models.some((m) => m.attach === 12)) v.azimuth = 205;
  }
  return v;
}

async function standalone(file, name) {
  const m = loadModel(file);
  const tx = await resolveTextures(m, {});
  return { name, ...m, texture: (i) => tx[i] || null, visible: null };
}

async function buildModel(x, variant = null) {
  const p = x.plan;
  let parts, source = {};
  if (p.render === 'mount' || p.render === 'creature') {
    const part = await creaturePart(p.display);
    parts = [part];
    source = { creature: p.creature ?? null, creatureDisplay: p.display, model: part.info.model, spell: p.spell ?? null, via: p.source || p.role };
  } else if (p.render === 'gameobject') {
    const part = await gameObjectPart(p.display);
    parts = [part];
    source = { gameobject: p.gameobject, gameobjectDisplay: p.display, model: part.info.model, spell: p.spell };
  } else if (p.render === 'weapon' || p.render === 'item-model') {
    const part = await itemPart(p.display, 0, p.inv === 14 ? 'Shield' : null);
    parts = [part];
    source = { itemDisplay: p.display, model: part.info.model, via: p.source || 'item' };
  } else if (p.render === 'armor') {
    const items = p.items.map((i) => ({ inv: i.inv, display: i.display }));
    const outfit = outfitFor(items);
    const c = await characterParts([...outfit, ...items], { sex: variant === 'female' ? 1 : 0 });
    // an offer whose own textures / models are all missing (e.g. 'tabard_' templates the client fills in at run time)
    // would show only the base outfit: fail, so it gets designed art instead of a picture of something else
    if (!p.items.some((i) => c.info.hits[i.display])) throw new Error('the item shows nothing on the character (its textures/models are not in the client)');
    parts = c.parts;
    source = { itemDisplays: p.items.map((i) => i.display), items: p.items.map((i) => i.item), outfit: outfit.map((i) => i.display), mannequin: c.info.model, missing: c.info.missing, via: p.source || 'item' };
  } else if (p.render === 'illusion') {
    // stock showcase sword + the enchant's ItemVisualEffects models on the weapon's visual attachments (slot i -> id i)
    const sword = await itemPart(p.weaponDisplay, 0);
    parts = [sword];
    for (const fx of p.effects) {
      const m = await standalone(fx.path, 'fx' + fx.slot);
      parts.push({ ...m, attach: { part: 0, id: fx.slot } });
    }
    source = { enchant: p.enchant, itemVisual: p.itemVisual, effects: [...new Set(p.effects.map((f) => f.path))], weapon: sword.info.model, via: 'SpellItemEnchantment' };
  } else if (p.render === 'model') {
    parts = [await standalone(p.model, 'model')];
    source = { creature: p.creature, model: parts[0].path, via: 'reference creature model path' };
  } else if (p.render === 'spell-visual') {
    // body looks (horns, wings, back-packs, auras) are shown worn; hand-held props (potions, orbs) on their own
    const attached = p.models.filter(worn);
    if (attached.length) {
      const outfit = outfitFor([]);
      const c = await characterParts(outfit, { extra: attached.map((m) => ({ path: m.path, attach: m.attach })) });
      parts = c.parts;
      source = { spells: p.spells, models: attached.map((m) => m.path), attach: attached.map((m) => m.attach), outfit: outfit.map((i) => i.display), mannequin: c.info.model, missing: c.info.missing, via: p.source };
    } else {
      parts = [await standalone(p.models[0].path, 'effect')];
      source = { spells: p.spells, models: [parts[0].path], via: p.source };
    }
  } else throw new Error('no model plan');
  if (p.creatureSource) source.creatureSource = p.creatureSource;
  const { glb, stats } = buildGLB(parts, { animations: EXPORT_ANIMS });
  if (!stats.primitives && !stats.emitters) throw new Error('model has no textured geometry and no particle emitter');
  return { glb, stats, source, particles: parts.reduce((a, q) => a + (q.m2.particleCount || 0), 0) };
}

async function qa(dir, suffix = '') {
  const cut = fs.readFileSync(path.join(dir, `cutout${suffix}.webp`));
  const dark = await darkPatchScore(cut);
  const mismatch = await backgroundMismatch(cut, fs.readFileSync(path.join(dir, `hero${suffix}.webp`)), await backdrop(...SIZES.hero));
  return { darkRatio: +dark.darkRatio.toFixed(4), darkBlock: +dark.darkBlock.toFixed(3), mismatch: +mismatch.toFixed(4), flag: mismatch > 0.01 || undefined };
}

let done = 0, skipped = 0, failed = 0;
const t0 = Date.now();
const modelOffers = o['composites-only'] ? [] : offers.filter((x) => x.plan.render !== 'composite');
const compositeOffers = offers.filter((x) => x.plan.render === 'composite');

let renderer = modelOffers.length ? await new Renderer().start() : null;
if (renderer) console.log('WebGL:', renderer.gl);
for (const x of modelOffers) {
  const dir = mkdirp(path.join(o.out, safe(x.sku)));
  const h = planHash(x);
  if (!o.force && status[x.sku]?.hash === h && status[x.sku].ok && fs.existsSync(path.join(dir, 'hero.webp'))) { skipped++; continue; }
  const st = { hash: h, render: x.plan.render, at: new Date().toISOString() };
  for (const f of ['model-female.glb', 'hero-female.webp', 'card-female.webp', 'cutout-female.webp']) fs.rmSync(path.join(dir, f), { force: true });
  try {
    const t = Date.now();
    const m = await buildModel(x);
    fs.writeFileSync(path.join(dir, 'model.glb'), m.glb);
    const view = viewFor(x);
    // framing for QA: 'full', or 'band' with the edges the slot crop cuts on purpose
    st.framing = view.focusBand ? 'band' : 'full';
    st.cut = view.focusBand ? { top: view.focusBand[1] < 0.99, bottom: view.focusBand[0] > 0.01 } : undefined;
    // ghost bodies (> 0.5 see-through): creatures, objects and mounts (mounts: only the alpha-blend body is made solid)
    const ghostCheck = ['creature', 'mount', 'model', 'gameobject', 'item-model'].includes(x.plan.render) && x.plan.render;
    const { shots, img, blowout, ghost, view: used } = await renderChecked(dir, 'model.glb', view, '', ghostCheck);
    if (img.alphaMean < 1) throw new Error('render is empty');
    // worn looks (back-packs, orbs, auras on the dressed mannequin): the look must be visible, not just the mannequin
    if (x.plan.render === 'spell-visual' && m.source.mannequin) {
      const changed = await diffFromMannequin(shots.card, used);
      st.lookShare = +changed.toFixed(4);
      if (changed < 0.006) throw new Error(`the worn look is barely visible on the mannequin (${(changed * 100).toFixed(2)} % of the card differs)`);
    }
    // weapon illusions: the enchant glow must show on the showcase sword (else the picture is just a sword)
    if (x.plan.render === 'illusion') {
      const changed = await diffFromMannequin(shots.card, used, 'sword-' + x.plan.weaponDisplay, async () => buildGLB([await itemPart(x.plan.weaponDisplay, 0)], { animations: EXPORT_ANIMS }).glb);
      st.lookShare = +changed.toFixed(4);
      if (changed < 0.01) throw new Error(`the illusion glow is barely visible on the showcase sword (${(changed * 100).toFixed(2)} % of the card differs)`);
    }
    st.fit = { heroMargin: used.heroMargin, cardMargin: used.cardMargin, pan: used.pan, hints: used.hints };
    Object.assign(st, { ok: true, kind: 'model', source: m.source, stats: m.stats, particles: m.particles, emitters: m.stats.emitters, clip: shots.clip, qa: { ...(await qa(dir)), blowout, ghost } });
    // armor: a female mannequin variant too (model-female.glb + hero/card/cutout-female.webp)
    if (x.plan.render === 'armor') {
      const f = await buildModel(x, 'female');
      fs.writeFileSync(path.join(dir, 'model-female.glb'), f.glb);
      const fr = await renderChecked(dir, 'model-female.glb', view, '-female');
      st.variants = { female: { missing: f.source.missing, qa: { ...(await qa(dir, '-female')), blowout: fr.blowout } } };
    }
    st.ms = Date.now() - t;
    if (st.qa.flag || st.qa.blowout.flag || st.qa.blowout.hints) console.log('QA', x.sku, x.name, JSON.stringify(st.qa));
    done++;
  } catch (e) {
    st.ok = false; st.error = String(e.message || e);
    for (const f of ['model.glb', 'hero.webp', 'card.webp', 'cutout.webp']) fs.rmSync(path.join(dir, f), { force: true });
    failed++;
    console.log('FAIL', x.sku, x.name, '-', st.error);
  }
  status[x.sku] = st;
  if ((done + failed) % 25 === 0) { writeJSON(statusFile, status); console.log(`${done + failed}/${modelOffers.length} ok=${done} fail=${failed} skip=${skipped} ${Math.round((Date.now() - t0) / 1000)}s`); }
}
await renderer?.close();

// composites (v3 styles, lib/composite.mjs): services / guild services / icon-only items and failed models -> emblem,
// currency packs -> tokens, bundles -> showcase grid of their lines (after every line is rendered)
const bySku = Object.fromEntries(R.offers.map((x) => [x.sku, x]));
const styleOf = (x) => (x.kind === 'bundle' || x.category === 'bundles' ? 'bundle' : x.category === 'tokens' ? 'tokens' : 'emblem');
const failedModels = offers.filter((x) => x.plan.render !== 'composite' && status[x.sku] && !status[x.sku].ok && status[x.sku].kind !== 'composite');
const comp = [...compositeOffers.filter((x) => styleOf(x) !== 'bundle'), ...failedModels, ...compositeOffers.filter((x) => styleOf(x) === 'bundle')];

// bundle showcase (v3): one tile per content, each rendered here from the content's own model.glb at the tile's size and
// aspect (lib/composite.mjs bundleRects), with the content's own camera rules (viewFor); single armor pieces with
// distinct slots are worn together as one set; variants of one family (same name before ':' / '(') are one tile; contents
// without a model are emblem tiles. Feature tile first (mount > set > pet > spell look > weapon > toy > service).
const RANK = { mounts: 0, armor: 1, pets: 2, spells: 3, weapons: 4, toys: 5, services: 6, bundles: 7 };
const family = (n) => n.replace(/\s*\([^)]*\)\s*$/, '').replace(/:.*$/, '').trim();
let renderer2 = null;
async function tileRenderer() {
  if (!renderer2) renderer2 = await new Renderer().start();
  return renderer2;
}
async function bundleTiles(x) {
  const lines = (x.lines || []).map((l) => bySku[l]).filter(Boolean);
  const tiles = [];
  const singles = lines.filter((l) => l.plan.render === 'armor' && l.plan.items.length === 1);
  const slots = singles.map((l) => l.plan.items[0].inv);
  let rest = lines;
  if (singles.length >= 2 && new Set(slots).size === slots.length) {
    const dir = mkdirp(path.join(o.out, '_work', 'bundle-parts', safe(x.sku) + '-set'));
    const set = { sku: x.sku + '--set', plan: { render: 'armor', items: singles.flatMap((l) => l.plan.items), source: 'bundle set' } };
    const glb = path.join(dir, 'model.glb');
    if (o.force || !fs.existsSync(glb)) fs.writeFileSync(glb, (await buildModel(set)).glb);
    tiles.push({ glb, view: VIEW.armor, rank: 1, ref: `_work/bundle-parts/${safe(x.sku)}-set/model.glb`, lines: singles.map((l) => l.sku) });
    rest = lines.filter((l) => !singles.includes(l));
  }
  const fams = new Map();
  for (const l of rest) {
    const k = groupOf(l) + '|' + family(l.name);
    if (!fams.has(k)) fams.set(k, []);
    fams.get(k).push(l);
  }
  for (const list of fams.values()) {
    const l = [...list].sort((a, b) => a.name.localeCompare(b.name))[0];
    const glb = path.join(o.out, safe(l.sku), 'model.glb');
    const t = { rank: RANK[groupOf(l)] ?? 6, lines: list.map((q) => q.sku) };
    if (status[l.sku]?.kind === 'model' && fs.existsSync(glb)) Object.assign(t, { glb, view: viewFor(l), ref: `${safe(l.sku)}/model.glb` });
    else Object.assign(t, { emblem: l, ref: `${safe(l.sku)} (emblem)` });
    tiles.push(t);
  }
  return tiles.sort((a, b) => a.rank - b.rank).slice(0, MAX_TILES);
}
async function renderTiles(tiles) {
  const wide = tiles[0].rank === 0; // a mount leads: wide feature row
  const H = bundleRects(tiles.length, ...SIZES.hero, wide), C = bundleRects(tiles.length, ...SIZES.card, wide);
  const out = { hero: [], card: [], refs: tiles.map((t) => t.ref), wide };
  for (let i = 0; i < tiles.length; i++) {
    const t = tiles[i], [, , hw, hh] = H[i], [, , cw, ch] = C[i];
    if (t.glb) {
      const r = await (await tileRenderer()).render(t.glb, { ...t.view, tiles: [{ name: 'h', w: hw, h: hh }, { name: 'c', w: cw, h: ch }] });
      out.hero.push(await sharp(r.h).resize(hw, hh, { kernel: 'lanczos3' }).flatten().png().toBuffer());
      out.card.push(await sharp(r.c).resize(cw, ch, { kernel: 'lanczos3' }).flatten().png().toBuffer());
    } else {
      out.hero.push(await emblemTile(t.emblem, hw, hh, o.assets));
      out.card.push(await emblemTile(t.emblem, cw, ch, o.assets));
    }
  }
  return out;
}

for (const x of comp) {
  const dir = mkdirp(path.join(o.out, safe(x.sku)));
  const prev = status[x.sku];
  const fallback = x.plan.render !== 'composite';
  const style = styleOf(x);
  const tiles = style === 'bundle' ? await bundleTiles(x) : [];
  const h = planHash(x) + (fallback ? '-fb' : '') + style + tiles.map((t) => t.ref).join(',');
  if (!o.force && prev?.hash === h && prev.ok && fs.existsSync(path.join(dir, 'hero.webp'))) { skipped++; continue; }
  for (const f of ['model.glb', 'model-female.glb', 'hero-female.webp', 'card-female.webp', 'cutout-female.webp']) fs.rmSync(path.join(dir, f), { force: true });
  try {
    const r = await writeComposite(dir, x, { assets: o.assets, style, tiles: style === 'bundle' ? await renderTiles(tiles) : null });
    if (!r) throw new Error('no art for a composite (no icon, no store art, no rendered bundle line)');
    status[x.sku] = { hash: h, ok: true, kind: 'composite', render: 'composite', style: r.style, used: r.used,
      reason: fallback ? `model failed: ${prev?.error}` : x.plan.reason, modelError: fallback ? prev?.error : undefined,
      tiles: style === 'bundle' ? tiles.map((t) => ({ ref: t.ref, lines: t.lines })) : undefined, at: new Date().toISOString() };
    if (fallback) status[x.sku].modelPlan = x.plan.render;
    done++;
  } catch (e) {
    status[x.sku] = { hash: h, ok: false, kind: 'failed', render: x.plan.render, error: String(e.message || e), reason: x.plan.reason || prev?.error, at: new Date().toISOString() };
    failed++;
    console.log('FAIL composite', x.sku, x.name, '-', e.message);
  }
}
await renderer2?.close();
writeJSON(statusFile, status);
console.log(`done=${done} failed=${failed} skipped=${skipped} in ${Math.round((Date.now() - t0) / 1000)}s`);

// QA reference (qa-v3.mjs 'bare-mannequin'): the base-outfit mannequin with no product, card framing
const refDir = mkdirp(path.join(o.out, '_work', 'qa-reference'));
if (!fs.existsSync(path.join(refDir, 'base-mannequin-card.webp'))) {
  const r = await new Renderer().start();
  const c = await characterParts(outfitFor([]), {});
  fs.writeFileSync(path.join(refDir, 'model.glb'), buildGLB(c.parts, { animations: EXPORT_ANIMS }).glb);
  await writeImages(refDir, await r.render(path.join(refDir, 'model.glb'), VIEW.armor), '');
  fs.copyFileSync(path.join(refDir, 'card.webp'), path.join(refDir, 'base-mannequin-card.webp'));
  await r.close();
}
