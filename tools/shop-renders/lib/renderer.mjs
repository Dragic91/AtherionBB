// Headless WebGL renderer (Playwright Chromium + three.js) for model.glb -> hero/card/cutout images.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import sharp from 'sharp';
import { chromium } from 'playwright-core';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..');
const VIEWER = path.resolve(ROOT, '..', '..', 'website', 'src', 'lib', 'shop-viewer');
const MIME = { '.js': 'text/javascript', '.html': 'text/html', '.glb': 'model/gltf-binary', '.png': 'image/png', '.json': 'application/json' };

export const SIZES = { hero: [1200, 900], card: [600, 600] };
export const SS = 2; // supersampling factor

export class Renderer {
  async start() {
    this.browser = await chromium.launch({ headless: true, args: ['--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
    this.page = await this.browser.newPage({ viewport: { width: 800, height: 600 } });
    this.models = new Map();
    await this.page.route('http://render.local/**', async (route) => {
      const u = new URL(route.request().url());
      let file = null;
      if (u.pathname.startsWith('/three/')) file = path.join(ROOT, 'node_modules', 'three', u.pathname.slice(7));
      else if (u.pathname.startsWith('/viewer/')) file = path.join(VIEWER, u.pathname.slice(8));
      else if (u.pathname.startsWith('/page/')) file = path.join(ROOT, 'page', u.pathname.slice(6));
      else if (u.pathname.startsWith('/model/')) file = this.models.get(decodeURIComponent(u.pathname.slice(7)));
      if (!file || !fs.existsSync(file)) return route.fulfill({ status: 404, body: 'nf' });
      return route.fulfill({ status: 200, body: fs.readFileSync(file), headers: { 'content-type': MIME[path.extname(file)] || 'application/octet-stream' } });
    });
    this.page.on('pageerror', (e) => console.error('[page]', e.message));
    await this.page.goto('http://render.local/page/render.html');
    await this.page.waitForFunction(() => window.ready === true);
    this.gl = await this.page.evaluate(() => {
      const c = document.createElement('canvas').getContext('webgl2');
      const ext = c && c.getExtension('WEBGL_debug_renderer_info');
      return ext ? c.getParameter(ext.UNMASKED_RENDERER_WEBGL) : 'unknown';
    });
    return this;
  }

  async render(glbFile, opts = {}) {
    const key = 'm' + this.models.size;
    this.models.set(key, glbFile);
    if (opts.itemMask) this.models.set(key + 'i', opts.itemMask);
    // hero/card are rendered over the studio backdrop (additive glows and particles blend onto it exactly as in game);
    // the cutout is a transparent pass with the hero framing (additive layers do not write alpha there)
    const bg = async (w, h) => 'data:image/png;base64,' + (await backdrop(w, h)).toString('base64');
    const [hw, hh] = [SIZES.hero[0] * SS, SIZES.hero[1] * SS], [cw, ch] = [SIZES.card[0] * SS, SIZES.card[1] * SS];
    const shots = opts.tiles
      // bundle tiles (v3): backdrop shots at arbitrary sizes, [{ name, w, h }] in output pixels
      ? await Promise.all(opts.tiles.map(async (t) => ({ name: t.name, w: t.w * SS, h: t.h * SS, margin: 0.14, fov: 26, bg: await bg(t.w * SS, t.h * SS) })))
      : [
        { name: 'hero', w: hw, h: hh, margin: opts.heroMargin ?? 0.18, fov: 26, bg: await bg(hw, hh) },
        { name: 'cutout', w: hw, h: hh, margin: opts.heroMargin ?? 0.18, fov: 26 },
        { name: 'card', w: cw, h: ch, margin: opts.cardMargin ?? 0.18, fov: 26, bg: await bg(cw, ch) },
        { name: 'mask', w: hw / SS, h: hh / SS, margin: opts.heroMargin ?? 0.18, fov: 26, mask: true },
      ];
    const r = await this.page.evaluate((o) => window.renderModel(o), { url: '/model/' + key, shots, anim: opts.anim || 'Stand', animTime: opts.animTime ?? 0,
      azimuth: opts.azimuth, elevation: opts.elevation, ground: opts.ground, focusBand: opts.focusBand, diagonal: opts.diagonal, allPoints: opts.allPoints, pan: opts.pan, crop: opts.crop, hints: opts.hints,
      itemMaskUrl: opts.itemMask ? '/model/' + key + 'i' : undefined });
    this.models.delete(key); this.models.delete(key + 'i');
    const png = (d) => Buffer.from(d.split(',')[1], 'base64');
    if (opts.tiles) return Object.fromEntries(opts.tiles.map((t) => [t.name, png(r[t.name])]));
    return { hero: png(r.hero), card: png(r.card), cutout: png(r.cutout), mask: png(r.mask), itemHero: r.item_hero ? png(r.item_hero) : null, itemCard: r.item_card ? png(r.item_card) : null, box: r.box, clip: r.clip, emitters: r.emitters };
  }

  async close() { await this.browser?.close(); }
}

function backdropSVG(w, h) {
  return Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}">
  <defs>
    <radialGradient id="g" cx="50%" cy="44%" r="75%">
      <stop offset="0" stop-color="#3a2b20"/><stop offset="0.45" stop-color="#211a15"/><stop offset="1" stop-color="#0d0b0a"/>
    </radialGradient>
    <radialGradient id="f" cx="50%" cy="50%" r="50%">
      <stop offset="0" stop-color="#e8731c" stop-opacity="0.16"/><stop offset="1" stop-color="#e8731c" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="t" cx="50%" cy="0%" r="70%">
      <stop offset="0" stop-color="#bcd2ff" stop-opacity="0.07"/><stop offset="1" stop-color="#bcd2ff" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect width="100%" height="100%" fill="url(#g)"/>
  <rect width="100%" height="100%" fill="url(#t)"/>
  <ellipse cx="${w / 2}" cy="${h * 0.86}" rx="${w * 0.46}" ry="${h * 0.13}" fill="url(#f)"/>
</svg>`);
}

const bgCache = new Map();
async function backdrop(w, h) {
  const k = w + 'x' + h;
  if (!bgCache.has(k)) bgCache.set(k, await sharp(backdropSVG(w, h)).png().toBuffer());
  return bgCache.get(k);
}

// Downsample the supersampled renders and write hero.webp + card.webp (rendered over the backdrop) and cutout.webp.
export async function writeImages(dir, shots, suffix = '') {
  const [hw, hh] = SIZES.hero, [cw, ch] = SIZES.card;
  await sharp(shots.hero).resize(hw, hh, { kernel: 'lanczos3' }).flatten().webp({ quality: 90 }).toFile(path.join(dir, `hero${suffix}.webp`));
  await sharp(shots.card).resize(cw, ch, { kernel: 'lanczos3' }).flatten().webp({ quality: 88 }).toFile(path.join(dir, `card${suffix}.webp`));
  const cut = await sharp(shots.cutout).resize(hw, hh, { kernel: 'lanczos3' }).png().toBuffer();
  await sharp(cut).webp({ quality: 90, alphaQuality: 90 }).toFile(path.join(dir, `cutout${suffix}.webp`));
  // QA geometry mask (hero framing, 1200x900, alpha = solid geometry): kept out of the published files
  if (shots.mask && !/[\\/]_work[\\/]/.test(dir)) {
    const qd = path.join(dir, '..', '_work', 'qa-masks');
    fs.mkdirSync(qd, { recursive: true });
    await sharp(shots.mask).resize(hw, hh).extractChannel(3).png({ compressionLevel: 9 }).toFile(path.join(qd, `${path.basename(dir)}${suffix}.png`));
  }
  // empty = the hero differs from the bare backdrop nowhere (additive-only models leave no alpha in the cutout)
  const heroRaw = await sharp(shots.hero).resize(hw, hh).removeAlpha().raw().toBuffer();
  const bgRaw = await sharp(await backdrop(hw, hh)).removeAlpha().raw().toBuffer();
  let changed = 0;
  for (let i = 0; i < heroRaw.length; i += 3) if (Math.abs(heroRaw[i] - bgRaw[i]) + Math.abs(heroRaw[i + 1] - bgRaw[i + 1]) + Math.abs(heroRaw[i + 2] - bgRaw[i + 2]) > 24) changed++;
  const st = await sharp(cut).stats();
  return { alphaMean: Math.max(st.channels[3]?.mean ?? 0, (changed / (hw * hh)) * 255) };
}

export { backdrop };
