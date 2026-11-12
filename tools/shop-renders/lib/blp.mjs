// BLP2 decoder (3.3.5a textures): palettized (alpha 0/1/4/8), DXT1/3/5, raw BGRA. Returns {width, height, rgba}.
function c565(c) {
  return [((c >> 11) & 31) * 255 / 31 | 0, ((c >> 5) & 63) * 255 / 63 | 0, (c & 31) * 255 / 31 | 0];
}

function decodeDXT(buf, off, w, h, type) {
  const out = new Uint8Array(w * h * 4);
  const bw = Math.max(1, (w + 3) >> 2), bh = Math.max(1, (h + 3) >> 2);
  const bsize = type === 1 ? 8 : 16;
  for (let by = 0; by < bh; by++) {
    for (let bx = 0; bx < bw; bx++) {
      let p = off + (by * bw + bx) * bsize;
      const alpha = new Uint8Array(16).fill(255);
      if (type === 3) {
        for (let i = 0; i < 8; i++) { const b = buf[p + i]; alpha[i * 2] = (b & 15) * 17; alpha[i * 2 + 1] = (b >> 4) * 17; }
        p += 8;
      } else if (type === 5) {
        const a0 = buf[p], a1 = buf[p + 1];
        const pal = [a0, a1];
        if (a0 > a1) for (let i = 1; i < 7; i++) pal.push(((7 - i) * a0 + i * a1) / 7 | 0);
        else { for (let i = 1; i < 5; i++) pal.push(((5 - i) * a0 + i * a1) / 5 | 0); pal.push(0, 255); }
        let bits = 0n;
        for (let i = 0; i < 6; i++) bits |= BigInt(buf[p + 2 + i]) << BigInt(8 * i);
        for (let i = 0; i < 16; i++) alpha[i] = pal[Number((bits >> BigInt(3 * i)) & 7n)];
        p += 8;
      }
      const c0 = buf[p] | (buf[p + 1] << 8), c1 = buf[p + 2] | (buf[p + 3] << 8);
      const k0 = c565(c0), k1 = c565(c1);
      const cols = [k0, k1];
      let punch = false;
      if (c0 > c1 || type !== 1) {
        cols.push(k0.map((v, i) => (2 * v + k1[i]) / 3 | 0), k0.map((v, i) => (v + 2 * k1[i]) / 3 | 0));
      } else {
        cols.push(k0.map((v, i) => (v + k1[i]) / 2 | 0), [0, 0, 0]);
        punch = true;
      }
      const idx = buf[p + 4] | (buf[p + 5] << 8) | (buf[p + 6] << 16) | (buf[p + 7] << 24);
      for (let i = 0; i < 16; i++) {
        const x = bx * 4 + (i & 3), y = by * 4 + (i >> 2);
        if (x >= w || y >= h) continue;
        const ci = (idx >>> (2 * i)) & 3;
        const o = (y * w + x) * 4;
        const c = cols[ci];
        out[o] = c[0]; out[o + 1] = c[1]; out[o + 2] = c[2];
        out[o + 3] = type === 1 ? (punch && ci === 3 ? 0 : 255) : alpha[i];
      }
    }
  }
  return out;
}

export function decodeBLP(buf) {
  if (!buf || buf.toString('latin1', 0, 4) !== 'BLP2') throw new Error('not BLP2');
  const compression = buf[8], alphaDepth = buf[9], alphaType = buf[10];
  const w = buf.readUInt32LE(12), h = buf.readUInt32LE(16);
  const off = buf.readUInt32LE(20);
  const size = buf.readUInt32LE(84);
  let rgba;
  if (compression === 2) {
    const t = alphaType === 7 ? 5 : alphaType === 1 ? 3 : 1; // BLP alphaType 0 = DXT1, 1 = DXT3, 7 = DXT5
    rgba = decodeDXT(buf, off, w, h, t);
    if (alphaDepth === 0) for (let i = 3; i < rgba.length; i += 4) rgba[i] = 255;
  } else if (compression === 1) {
    const pal = 148;
    rgba = new Uint8Array(w * h * 4);
    const n = w * h;
    for (let i = 0; i < n; i++) {
      const c = buf[off + i] * 4 + pal;
      rgba[i * 4] = buf[c + 2]; rgba[i * 4 + 1] = buf[c + 1]; rgba[i * 4 + 2] = buf[c];
      let a = 255;
      const ao = off + n;
      if (alphaDepth === 8) a = buf[ao + i];
      else if (alphaDepth === 1) a = (buf[ao + (i >> 3)] >> (i & 7)) & 1 ? 255 : 0;
      else if (alphaDepth === 4) a = ((buf[ao + (i >> 1)] >> ((i & 1) * 4)) & 15) * 17;
      rgba[i * 4 + 3] = a;
    }
  } else if (compression === 3) {
    rgba = new Uint8Array(w * h * 4);
    for (let i = 0; i < w * h; i++) {
      rgba[i * 4] = buf[off + i * 4 + 2]; rgba[i * 4 + 1] = buf[off + i * 4 + 1]; rgba[i * 4 + 2] = buf[off + i * 4]; rgba[i * 4 + 3] = buf[off + i * 4 + 3];
    }
  } else throw new Error('BLP compression ' + compression);
  void size;
  return { width: w, height: h, rgba };
}
