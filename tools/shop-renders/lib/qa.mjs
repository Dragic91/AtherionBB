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
 * Flag: at least 4 fully clipped 48 px cells (two channels at the ceiling in >= 95 % of the cell; ~0.8 % of a 1200x900
 * frame as one flat clipped area). Bright but textured
 * models (white fur, silver armour, lightning) keep detail and stay below; additive pile-ups do not.
 */
export function blowoutFlag(s) { return s.solidCells >= 4; }
