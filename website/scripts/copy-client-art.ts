// Fill the gitignored public/client-art/ (D-032/D-033b) from the owner's private asset pack
// (E:\Bronzebeard\assets-private, catalogued in its CATALOG.md; made by repo/tools/assets/ from the owner's own client).
// Every file is selected by name below, converted/resized to WebP with sharp (videos and posters are copied as they are),
// and recorded in public/client-art/manifest.json (key → pack path). Only `astro dev` and PRIVATE_ART=1 builds use it.
// Usage: npm run art [-- <pack dir>]   (default: $BB_ASSET_PACK or ../../assets-private)
import { copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { CLASSES } from '../src/lib/classes.ts';

const site = join(dirname(fileURLToPath(import.meta.url)), '..');
const pack = resolve(process.argv[2] ?? process.env.BB_ASSET_PACK ?? join(site, '../../assets-private'));
const out = join(site, 'public/client-art');
if (!existsSync(join(pack, 'CATALOG.md'))) {
  console.error(`[art] no asset pack at ${pack} (expected CATALOG.md); pass the folder as an argument or set BB_ASSET_PACK`);
  process.exit(1);
}
const sharp = (await import('sharp')).default;

/** key → [pack path, max width, options]. trim = cut transparent borders; cutTop = drop the top fraction (the wide loading screens carry the WoW logo banner there); keepTop = keep only the top fraction (the class-spec paintings fade to transparent below ~70 %). */
type Opt = { trim?: boolean; small?: number; quality?: number; keepTop?: number; cutTop?: number };
const IMAGES: Record<string, [string, number, Opt?]> = {
  // brand: the realm title lettering from the realm list (site logo in private builds) and the realm-card key art
  'brand-title': ['realm/title-bronzebeard.png', 720, { trim: true, quality: 90 }],
  'realm-art': ['realm/bronzebeard.webp', 1600, { small: 720 }],
  'logo-wow': ['logos/glues-wow-logo.png', 256, { trim: true, quality: 90 }],
  'logo-ascension': ['logos/ascensionlogo.png', 512, { trim: true, quality: 90, small: 300 }],
  'logo-wotlk': ['logos/glues-wow-wotlklogo.png', 512, { trim: true, quality: 90 }],
  'dwarf-crest': ['credits/dwarfcrest.webp', 512, { trim: true, quality: 90, small: 160 }],
  'alliance-crest': ['logos/alliancelogo.png', 256, { trim: true, quality: 90 }],
  'horde-crest': ['logos/hordelogo.png', 256, { trim: true, quality: 90 }],
  // world-map paintings
  'map-ironforge': ['maps/ironforge.webp', 1002, { small: 640 }],
  'map-dunmorogh': ['maps/dunmorogh.webp', 1002, { small: 640 }],
  'map-dunkazad': ['maps/dunkazad.webp', 1002, { small: 640 }],
  // concept art from the credits
  'art-iron-dwarf': ['credits/irondwarftga.webp', 512, { trim: true }],
  'art-dwarf-hunter': ['credits/dwarfhunter.webp', 512, { trim: true }],
  'art-shooting-dwarf': ['credits/shootingdwarf.webp', 512],
  'art-valgarde-forge': ['credits/valgardeforge.webp', 512],
  // wide loading screens (cards, bands, news covers)
  'ls-molten-core': ['loading/loadscreenmoltencorewide.webp', 1600, { small: 720, cutTop: 0.16 }],
  'ls-blackwing-lair': ['loading/loadscreenblackwinglairwide.webp', 1600, { small: 720, cutTop: 0.16 }],
  'ls-zulgurub': ['loading/loadscreenzulgurubwide.webp', 1600, { small: 720, cutTop: 0.16 }],
  'ls-blackrock-depths': ['loading/loadscreenblackrockdepthswide.webp', 1600, { small: 720, cutTop: 0.16 }],
  'ls-blackrock-spire': ['loading/loadscreenblackrockspirewide.webp', 1600, { small: 720, cutTop: 0.16 }],
  'ls-ahnqiraj': ['loading/loadscreenahnqiraj40manwide.webp', 1600, { small: 720, cutTop: 0.16 }],
  'ls-eastern-kingdoms': ['loading/loadscreeneasternkingdomwide.webp', 1600, { small: 720, cutTop: 0.16 }],
  'ls-kalimdor': ['loading/loadscreenkalimdorwide.webp', 1600, { small: 720, cutTop: 0.16 }],
  'ls-snowgrave': ['loading/loadscreensnowgravewide.webp', 1600, { small: 720, cutTop: 0.16 }],
  'ls-deeprun-tram': ['loading/loadscreendeepruntramwide.webp', 1600, { small: 720, cutTop: 0.16 }],
  'ls-gnomeregan': ['loading/loadscreengnomereganwide.webp', 1600, { small: 720, cutTop: 0.16 }],
  'ls-uldaman': ['loading/loadscreenuldamanwide.webp', 1600, { small: 720, cutTop: 0.16 }],
  'ls-warsong-gulch': ['loading/loadscreenwarsonggulchwide.webp', 1600, { small: 720, cutTop: 0.16 }],
  'ls-alterac-valley': ['loading/loadscreenpvpbattlegroundwide.webp', 1600, { small: 720, cutTop: 0.16 }],
  'ls-scholomance': ['loading/loadscreenscholomancewide.webp', 1600, { small: 720, cutTop: 0.16 }],
  'ls-naxxramas': ['loading/loadscreennaxxramaswide.webp', 1600, { small: 720, cutTop: 0.16 }],
  'ls-zulfarrak': ['loading/loadscreenzulfarrakwide.webp', 1600, { small: 720, cutTop: 0.16 }],
};
// P20 shop (spec §3, D-032/D-036): the client's DP coin + Store-tab category icons + item icons (asset-pack.list
// categories shop/shopicons), the live web shop's VP icon and mount promo tiles (assets-private/ascension-store,
// INDEX.tsv rows marked as usable; the realm/event cards are reference-only and never copied).
const STORE = 'ascension-store/web-20250410010446-spa-bundle';
IMAGES['shop-dp'] = ['shop/dp-icon.png', 64, { quality: 92 }];
IMAGES['shop-vp'] = [`${STORE}/currency/CurrencyVP.png`, 64, { quality: 92 }];
IMAGES['shop-promo'] = [`${STORE}/image/shop/Big_Center.webp`, 1280, { small: 640, quality: 82 }];
const ls = (d: string, re: RegExp) => (existsSync(join(pack, d)) ? readdirSync(join(pack, d)).filter((f) => re.test(f)) : []);
for (const f of ls('shop', /^category-icon-[a-z]+\.png$/)) IMAGES[`shop-cat-${f.slice(14, -4)}`] = [`shop/${f}`, 64, { quality: 90 }];
for (const f of ls('shopicons', /\.png$/)) IMAGES[`shop-icon-${f.slice(0, -4)}`] = [`shopicons/${f}`, 64, { quality: 90 }];
for (const f of ls(`${STORE}/image/shop/mounts`, /\.webp$/)) IMAGES[`shop-banner-${f.slice(0, -5).replace(/_/g, '-')}`] = [`${STORE}/image/shop/mounts/${f}`, 1280, { small: 640, quality: 82 }];
// P20 redesign: the captured Store sidebar's category cutouts (transparent renders; category tiles) and per-offer renders
// from the client models (assets-private/shop-renders/<sku>/{card,hero}.webp + model.glb, written by the P20 renders
// pipeline; optional: the shop falls back to mount renders / icon-over-painting until they exist).
for (const f of ls(`${STORE}/image/shop/sidebar`, /\.(webp|png)$/)) IMAGES[`shop-side-${f.replace(/\.(webp|png)$/, '')}`] = [`${STORE}/image/shop/sidebar/${f}`, 480, { trim: true, quality: 86 }];
// Files per offer come from shop-renders/index.json (offers[sku].files + variants.female, round 2: armor offers also on
// the female mannequin); without an index the folders are scanned for the default names. Female files get an -f suffix:
// shop-render-<sku>-card-f.webp, -hero-f, -cut-f, shop-render-<sku>-f.glb.
const RENDERS = 'shop-renders';
const MODELS: Array<[string, string]> = [];
type RenderFiles = { hero?: string; card?: string; cutout?: string; model?: string };
const renderIndex: Record<string, { files?: RenderFiles; variants?: { female?: RenderFiles } }> | null = existsSync(join(pack, RENDERS, 'index.json'))
  ? JSON.parse(readFileSync(join(pack, RENDERS, 'index.json'), 'utf8')).offers ?? null
  : null;
const addRender = (sku: string, f: RenderFiles, sfx: string) => {
  const has = (p?: string) => !!p && existsSync(join(pack, RENDERS, p));
  if (has(f.card)) IMAGES[`shop-render-${sku}-card${sfx}`] = [`${RENDERS}/${f.card}`, 720, { quality: 86 }];
  if (has(f.hero)) IMAGES[`shop-render-${sku}-hero${sfx}`] = [`${RENDERS}/${f.hero}`, 1920, { quality: 84, small: 960 }];
  if (has(f.cutout)) IMAGES[`shop-render-${sku}-cut${sfx}`] = [`${RENDERS}/${f.cutout}`, 1200, { quality: 86 }];
  if (has(f.model)) MODELS.push([`${RENDERS}/${f.model}`, `shop-render-${sku}${sfx}.glb`]);
};
const renderSkus = renderIndex ? Object.keys(renderIndex) : existsSync(join(pack, RENDERS)) ? readdirSync(join(pack, RENDERS)).filter((d) => statSync(join(pack, RENDERS, d)).isDirectory()) : [];
for (const sku of renderSkus.filter((d) => /^[a-z0-9-]+$/.test(d))) {
  const e = renderIndex?.[sku];
  addRender(sku, e?.files ?? { card: `${sku}/card.webp`, hero: `${sku}/hero.webp`, cutout: `${sku}/cutout.webp`, model: `${sku}/model.glb` }, '');
  const fem = e?.variants?.female ?? (renderIndex ? undefined : { card: `${sku}/card-female.webp`, hero: `${sku}/hero-female.webp`, cutout: `${sku}/cutout-female.webp`, model: `${sku}/model-female.glb` });
  if (fem) addRender(sku, fem, '-f');
}
for (const c of CLASSES) {
  IMAGES[`crest-${c.slug}`] = [`logos/class-crest-${c.slug}.webp`, 256, { trim: true, quality: 90 }];
  IMAGES[`crest-icon-${c.slug}`] = [`logos/crest-${c.slug}.png`, 64, { quality: 90 }];
  for (const s of c.specs) IMAGES[`spec-${c.slug}-${s.art}`] = [`ascui/2-bg-bg-${c.slug}-${s.art}.webp`, 512, { keepTop: 0.7, quality: 86 }];
}

/** Cinematic loops (CATALOG §1): poster WebP 1920/1280 + VP9 WebM 1920/1280 + H.264 MP4 1280, copied unchanged. */
export const VIDEOS = ['bb-dwarf-hunter', 'bb-horde-fire', 'bb-lichking-throne', 'bb-dunmorogh-ironforge'];
const VIDEO_FILES = (v: string) => [`${v}-poster-1920.webp`, `${v}-poster-1280.webp`, `${v}-1920.webm`, `${v}-1280.webm`, `${v}-1280.mp4`];

rmSync(out, { recursive: true, force: true });
mkdirSync(out, { recursive: true });
const manifest: Record<string, { source: string; width?: number; height?: number; bytes: number }> = {};
for (const [key, [src, width, opt = {}]] of Object.entries(IMAGES)) {
  const from = join(pack, src);
  if (!existsSync(from)) throw new Error(`[art] missing in pack: ${src}`);
  const make = async (w: number, file: string) => {
    let img = sharp(from);
    if (opt.trim) img = sharp(await img.trim({ threshold: 4 }).toBuffer());
    if (opt.cutTop) { const m = await img.metadata(); const top = Math.round(m.height! * opt.cutTop); img = sharp(await img.extract({ left: 0, top, width: m.width!, height: m.height! - top }).toBuffer()); }
    if (opt.keepTop) { const m = await img.metadata(); img = sharp(await img.extract({ left: 0, top: 0, width: m.width!, height: Math.round(m.height! * opt.keepTop) }).toBuffer()); }
    const info = await img.resize({ width: w, withoutEnlargement: true }).webp({ quality: opt.quality ?? 80, effort: 5 }).toFile(join(out, file));
    return info;
  };
  let info;
  try {
    info = await make(width, `${key}.webp`);
    if (opt.small) await make(opt.small, `${key}-sm.webp`);
  } catch (e) {
    // per-offer renders are optional and may be mid-write by the render pipeline: skip a bad one, never the whole pack
    if (!key.startsWith('shop-render-')) throw e;
    console.warn(`[art] skipped ${src}: ${(e as Error).message}`);
    continue;
  }
  manifest[key] = { source: src, width: info.width, height: info.height, bytes: info.size };
}
for (const v of VIDEOS) {
  for (const f of VIDEO_FILES(v)) {
    const from = join(pack, 'video', f);
    if (!existsSync(from)) throw new Error(`[art] missing in pack: video/${f}`);
    copyFileSync(from, join(out, f));
    manifest[f] = { source: `video/${f}`, bytes: statSync(from).size };
  }
}
for (const [src, file] of MODELS) {
  copyFileSync(join(pack, src), join(out, file)); // binary glTF for the shop's 3D viewer, copied unchanged
  manifest[file] = { source: src, bytes: statSync(join(pack, src)).size };
}
writeFileSync(join(out, 'manifest.json'), JSON.stringify({ origin: 'client', note: 'client-origin art (D-032): private builds only, never commit or publish', pack, files: manifest }, null, 1));
const total = readdirSync(out).reduce((s, f) => s + statSync(join(out, f)).size, 0);
console.log(`[art] ${Object.keys(manifest).length} client-art files (${(total / 1048576).toFixed(1)} MB) from ${pack} → public/client-art/ (gitignored; dev + PRIVATE_ART builds only)`);
