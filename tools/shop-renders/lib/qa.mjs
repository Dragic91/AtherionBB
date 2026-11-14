// Automatic render QA: near-black patches inside the model silhouette (the symptom of additive/alpha layers writing
// black into the image) and empty renders. Used by build.mjs after every render; results land in build-status.json.
import sharp from 'sharp';

/**
 * cutout: PNG/WebP buffer with alpha. Returns { opaque, dark, darkRatio, darkBlock } where darkRatio is the share of
 * opaque pixels (alpha >= 224) that are near-black (max(r,g,b) <= 10), and darkBlock the largest share of near-black
 * pixels inside any 32x32 cell that is mostly opaque (catches compact wedges that a global ratio hides).
 */
export async function darkPatchScore(cutout) {
  const { data, info } = await sharp(cutout).ensureAlpha().raw().toBuffer({ resolveWithObject: true });
  const { width: w, height: h } = info;
  let opaque = 0, dark = 0, darkBlock = 0;
  const C = 32;
  for (let by = 0; by < h; by += C) for (let bx = 0; bx < w; bx += C) {
    let o = 0, d = 0;
    for (let y = by; y < Math.min(h, by + C); y++) for (let x = bx; x < Math.min(w, bx + C); x++) {
      const i = (y * w + x) * 4;
      if (data[i + 3] < 224) continue;
      o++;
      if (Math.max(data[i], data[i + 1], data[i + 2]) <= 10) d++;
    }
    opaque += o; dark += d;
    if (o > C * C * 0.6) darkBlock = Math.max(darkBlock, d / o);
  }
  return { opaque, dark, darkRatio: opaque ? dark / opaque : 0, darkBlock };
}

/** Thresholds: flag when > 2 % of the silhouette is pure black, or some 32 px cell is > 85 % pure black. */
export function darkFlag(s) {
  return s.darkRatio > 0.02 || s.darkBlock > 0.85;
}

/**
 * Background-dependence check: the cutout composited over the studio backdrop must look like the hero render (which is
 * rendered over that backdrop). Pixels inside the silhouette that differ strongly are layers that wrote wrong colour or
 * alpha (black cards, missing textures shown as black, alpha-keyed holes). Returns the share of silhouette pixels with
 * a max channel difference > 48.
 */
export async function backgroundMismatch(cutout, hero, backdropPng) {
  const { data: h, info } = await sharp(hero).removeAlpha().raw().toBuffer({ resolveWithObject: true });
  const comp = await sharp(backdropPng).resize(info.width, info.height).composite([{ input: await sharp(cutout).resize(info.width, info.height).png().toBuffer() }]).removeAlpha().raw().toBuffer();
  const { data: a } = await sharp(cutout).resize(info.width, info.height).ensureAlpha().raw().toBuffer({ resolveWithObject: true });
  let n = 0, bad = 0;
  for (let p = 0, q = 0; q < a.length; p += 3, q += 4) {
    if (a[q + 3] < 224) continue;
    n++;
    if (Math.max(Math.abs(h[p] - comp[p]), Math.abs(h[p + 1] - comp[p + 1]), Math.abs(h[p + 2] - comp[p + 2])) > 48) bad++;
  }
  return n ? bad / n : 0;
}

/**
 * Blown-out check: share of the frame that is near-white saturated (min(r,g,b) >= 245), and the largest share inside
 * any 48x48 cell. Additive particles/cards piling up in a still (missile trails rendered at rest) saturate to white.
 */
export async function blowoutScore(hero) {
  const { data, info } = await sharp(hero).removeAlpha().raw().toBuffer({ resolveWithObject: true });
  const { width: w, height: h } = info;
  const C = 48;
  let white = 0, cellMax = 0, solid = 0;
  for (let by = 0; by < h; by += C) for (let bx = 0; bx < w; bx += C) {
    let n = 0, wn = 0, sn = 0;
    for (let y = by; y < Math.min(h, by + C); y++) for (let x = bx; x < Math.min(w, bx + C); x++) {
      const i = (y * w + x) * 3;
      n++;
      const m = Math.min(data[i], data[i + 1], data[i + 2]);
      if (m >= 245) wn++;
      // clipped: at least two channels at the ceiling (white, but also saturated yellow / cyan / magenta fire)
      const c = (data[i] >= 250) + (data[i + 1] >= 250) + (data[i + 2] >= 250);
      if (c >= 2) sn++;
    }
    white += wn;
    cellMax = Math.max(cellMax, wn / n);
    if (sn / n >= 0.95) solid++; // a cell that is (almost) entirely clipped white: no texture left = blown out
  }
  return { whiteRatio: white / (w * h), whiteCells: cellMax, solidCells: solid };
}

/**
 * Flag (v3: 2, was 4): at least 2 fully clipped 48 px cells (two channels at the ceiling in >= 95 % of the cell; ~0.4 % of a 1200x900
 * frame as one flat clipped area). Bright but textured
 * models (white fur, silver armour, lightning) keep detail and stay below; additive pile-ups do not.
 */
export function blowoutFlag(s) { return s.solidCells >= 2; }

/**
 * Ghost-body check (v3): share of the subject (alpha >= 16) that is only partly opaque (alpha 16..170). Opaque models
 * keep this to their anti-aliased edges (< ~12 %), wings / spectral accents on a solid body to < 50 %; celestial /
 * spectral skins drawn with an alpha-blended or additive body come out as an empty, see-through silhouette (> 50 %).
 */
export async function ghostScore(cutout) {
  const { data } = await sharp(cutout).ensureAlpha().raw().toBuffer({ resolveWithObject: true });
  let subj = 0, semi = 0;
  for (let i = 3; i < data.length; i += 4) {
    const a = data[i];
    if (a < 16) continue;
    subj++;
    if (a <= 170) semi++;
  }
  return subj ? semi / subj : 0;
}
// > 0.5: most of the subject is see-through (a ghost body); translucent wings / spectral accents on a solid body stay below
export const GHOST_LIMIT = 0.5;

/**
 * Framing check used while rendering (v3 auto-fit; the same rule as qa-v3.mjs coverage/clipping): subject = pixels that
 * differ from the studio backdrop by > 40 on a channel. Returns { cover, edges: { top, bottom, left, right } } where
 * cover is the larger relative side of the subject's bounding box and edges the share of each frame edge it touches.
 */
export async function frameFit(img, backdropPng) {
  // the final image size (the renders are supersampled): faint glows must count exactly as in qa-v3.mjs
  const W = (await sharp(backdropPng).metadata()).width;
  const { data, info } = await sharp(img).resize(W, null, { kernel: 'lanczos3' }).removeAlpha().raw().toBuffer({ resolveWithObject: true });
  const bg = await sharp(backdropPng).resize(info.width, info.height).removeAlpha().raw().toBuffer();
  const { width: w, height: h } = info;
  const m = new Uint8Array(w * h);
  const rows = new Uint32Array(h), cols = new Uint32Array(w);
  for (let p = 0, i = 0; p < w * h; p++, i += 3) {
    if (Math.max(Math.abs(data[i] - bg[i]), Math.abs(data[i + 1] - bg[i + 1]), Math.abs(data[i + 2] - bg[i + 2])) > 40) { m[p] = 1; rows[(p / w) | 0]++; cols[p % w]++; }
  }
  const minR = Math.max(1, w * 0.002), minC = Math.max(1, h * 0.002);
  let y0 = 0, y1 = h - 1, x0 = 0, x1 = w - 1;
  while (y0 < h && rows[y0] < minR) y0++;
  while (y1 > 0 && rows[y1] < minR) y1--;
  while (x0 < w && cols[x0] < minC) x0++;
  while (x1 > 0 && cols[x1] < minC) x1--;
  if (x1 < x0 || y1 < y0) return { cx: 0, cy: 0, cover: 0, edges: { top: 0, bottom: 0, left: 0, right: 0 } };
  const edge = (f, n) => { let c = 0; for (let i = 0; i < n; i++) if (f(i)) c++; return c / n; };
  return {
    cx: (x0 + x1 + 1) / 2 / w - 0.5, cy: (y0 + y1 + 1) / 2 / h - 0.5,
    bw: (x1 - x0 + 1) / w, bh: (y1 - y0 + 1) / h,
    cover: Math.max((x1 - x0 + 1) / w, (y1 - y0 + 1) / h),
    edges: { top: edge((x) => m[x], w), bottom: edge((x) => m[(h - 1) * w + x], w), left: edge((y) => m[y * w], h), right: edge((y) => m[y * w + w - 1], h) },
  };
}
