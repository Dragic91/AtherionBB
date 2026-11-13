// M2 (WotLK, version 264) + .skin + .anim reader: geometry, materials, textures, bones, attachments, sequences.
// Format reference: wowdev.wiki M2 (WotLK layout). Particles/ribbons are not read (renders are mesh-only).

class R {
  constructor(buf) { this.b = buf; }
  u8(o) { return this.b[o]; }
  u16(o) { return this.b.readUInt16LE(o); }
  i16(o) { return this.b.readInt16LE(o); }
  u32(o) { return this.b.readUInt32LE(o); }
  i32(o) { return this.b.readInt32LE(o); }
  f(o) { return this.b.readFloatLE(o); }
  arr(o) { return { n: this.u32(o), off: this.u32(o + 4) }; }
  str(o) { const a = this.arr(o); if (!a.n) return ''; let e = a.off; while (e < a.off + a.n && this.b[e]) e++; return this.b.toString('latin1', a.off, e); }
}

const ELEM = {
  vec3: [12, (r, o) => [r.f(o), r.f(o + 4), r.f(o + 8)]],
  quat: [8, (r, o) => [r.i16(o), r.i16(o + 2), r.i16(o + 4), r.i16(o + 6)].map((s) => (s < 0 ? s + 32768 : s - 32767) / 32767)],
  fixed16: [2, (r, o) => r.i16(o) / 32767],
  float: [4, (r, o) => r.f(o)],
  u8: [1, (r, o) => r.u8(o)],
};

// M2Track (WotLK): interpolation u16, globalSeq i16, timestamps M2Array<M2Array<u32>>, values M2Array<M2Array<T>>
function readTrack(r, o, type, animFiles) {
  const interp = r.u16(o), gseq = r.i16(o + 2);
  const ts = r.arr(o + 4), vs = r.arr(o + 12);
  const [size, get] = ELEM[type];
  const stride = interp >= 2 ? 3 : 1; // bezier/hermite: value, in-tan, out-tan
  const per = [];
  for (let s = 0; s < ts.n; s++) {
    const ta = r.arr(ts.off + s * 8), va = r.arr(vs.off + s * 8);
    const src = animFiles && animFiles[s] !== undefined ? animFiles[s] : r; // external .anim data for this sequence
    if (!src) { per.push(null); continue; }
    if (ta.off + ta.n * 4 > src.b.length || va.off + va.n * size * stride > src.b.length) { per.push(null); continue; }
    const times = [], values = [];
    for (let k = 0; k < ta.n; k++) times.push(src.u32(ta.off + k * 4));
    const nv = Math.min(ta.n, va.n); // spline keys are {value, inTan, outTan} records (stride 3)
    for (let k = 0; k < nv; k++) values.push(get(src, va.off + k * size * stride));
    per.push({ times, values });
  }
  return { interp, gseq, per };
}

export function parseM2(buf, opts = {}) {
  if (buf.toString('latin1', 0, 4) === 'MD21') buf = buf.subarray(8); // chunked (not expected in 3.3.5)
  const r = new R(buf);
  if (r.b.toString('latin1', 0, 4) !== 'MD20') throw new Error('not MD20');
  const version = r.u32(4);
  if (version < 264 || version > 264) throw new Error('unsupported M2 version ' + version);
  const m = { version, name: r.str(8), flags: r.u32(16) };
  const gl = r.arr(20);
  m.globalLoops = []; for (let i = 0; i < gl.n; i++) m.globalLoops.push(r.u32(gl.off + i * 4));
  const sq = r.arr(28);
  m.sequences = [];
  for (let i = 0; i < sq.n; i++) {
    const o = sq.off + i * 64;
    m.sequences.push({ index: i, id: r.u16(o), sub: r.u16(o + 2), duration: r.u32(o + 4), speed: r.f(o + 8), flags: r.u32(o + 12),
      frequency: r.i16(o + 16), blend: r.u32(o + 28), variationNext: r.i16(o + 60), aliasNext: r.u16(o + 62),
      bbox: [r.f(o + 32), r.f(o + 36), r.f(o + 40), r.f(o + 44), r.f(o + 48), r.f(o + 52)] });
  }
  // external .anim buffers per sequence index (flag 0x20 = data inside the M2)
  const animFiles = opts.loadAnim ? m.sequences.map((s) => {
    if (s.flags & 0x20) return undefined;
    const b = opts.loadAnim(s);
    return b ? new R(b) : null;
  }) : null;

  const vb = r.arr(60);
  m.vertices = [];
  for (let i = 0; i < vb.n; i++) {
    const o = vb.off + i * 48;
    m.vertices.push({ pos: [r.f(o), r.f(o + 4), r.f(o + 8)], w: [r.u8(o + 12), r.u8(o + 13), r.u8(o + 14), r.u8(o + 15)],
      b: [r.u8(o + 16), r.u8(o + 17), r.u8(o + 18), r.u8(o + 19)], n: [r.f(o + 20), r.f(o + 24), r.f(o + 28)],
      uv: [r.f(o + 32), r.f(o + 36)], uv2: [r.f(o + 40), r.f(o + 44)] });
  }
  m.numSkins = r.u32(68);
  const bo = r.arr(44);
  m.bones = [];
  for (let i = 0; i < bo.n; i++) {
    const o = bo.off + i * 88;
    m.bones.push({ key: r.i32(o), flags: r.u32(o + 4), parent: r.i16(o + 8), pivot: [r.f(o + 76), r.f(o + 80), r.f(o + 84)],
      t: readTrack(r, o + 16, 'vec3', animFiles), q: readTrack(r, o + 36, 'quat', animFiles), s: readTrack(r, o + 56, 'vec3', animFiles) });
  }
  const co = r.arr(72);
  m.colors = [];
  for (let i = 0; i < co.n; i++) m.colors.push({ color: readTrack(r, co.off + i * 40, 'vec3'), alpha: readTrack(r, co.off + i * 40 + 20, 'fixed16') });
  const tx = r.arr(80);
  m.textures = [];
  for (let i = 0; i < tx.n; i++) {
    const o = tx.off + i * 16;
    m.textures.push({ type: r.u32(o), flags: r.u32(o + 4), file: r.str(o + 8) });
  }
  const tw = r.arr(88);
  m.texWeights = [];
  for (let i = 0; i < tw.n; i++) m.texWeights.push(readTrack(r, tw.off + i * 20, 'fixed16'));
  const lut = (o, sz = 2) => { const a = r.arr(o); const v = []; for (let i = 0; i < a.n; i++) v.push(sz === 2 ? r.i16(a.off + i * 2) : r.u32(a.off + i * 4)); return v; };
  m.replaceableLookup = lut(104);
  const ma = r.arr(112);
  m.materials = [];
  for (let i = 0; i < ma.n; i++) m.materials.push({ flags: r.u16(ma.off + i * 4), blend: r.u16(ma.off + i * 4 + 2) });
  m.boneLookup = lut(120);
  m.texLookup = lut(128);
  m.transLookup = lut(144);
  m.bbox = [r.f(160), r.f(164), r.f(168), r.f(172), r.f(176), r.f(180)];
  const at = r.arr(240);
  m.attachments = [];
  for (let i = 0; i < at.n; i++) {
    const o = at.off + i * 40;
    m.attachments.push({ id: r.u32(o), bone: r.u16(o + 4), pos: [r.f(o + 8), r.f(o + 12), r.f(o + 16)] });
  }
  m.attachLookup = lut(248);
  const pe = r.arr(296);
  m.particleCount = pe.n;
  m.particles = [];
  for (let i = 0; i < pe.n; i++) m.particles.push(readParticle(r, pe.off + i * 476, animFiles));
  m.ribbonCount = r.arr(288).n;
  return m;
}

// M2 particle emitter, WotLK record = 476 bytes (offsets verified against client models, see docs §3).
// Fake tracks (colour/alpha/scale/cells over the particle's life): M2Array<fixed16 time> + M2Array<T>.
function fakeTrack(r, o, kind) {
  const ts = r.arr(o), vs = r.arr(o + 8);
  const t = [], v = [];
  for (let i = 0; i < ts.n; i++) t.push(r.u16(ts.off + i * 2) / 32767);
  for (let i = 0; i < vs.n; i++) {
    const p = vs.off;
    if (kind === 'vec3') v.push([r.f(p + i * 12), r.f(p + i * 12 + 4), r.f(p + i * 12 + 8)]);
    else if (kind === 'vec2') v.push([r.f(p + i * 8), r.f(p + i * 8 + 4)]);
    else if (kind === 'fixed16') v.push(r.i16(p + i * 2) / 32767);
    else v.push(r.u16(p + i * 2));
  }
  return { t, v };
}

function readParticle(r, o, animFiles) {
  const tr = (x, type = 'f') => readTrack(r, o + x, type === 'f' ? 'float' : type, animFiles);
  return {
    id: r.i32(o), flags: r.u32(o + 4), pos: [r.f(o + 8), r.f(o + 12), r.f(o + 16)], bone: r.u16(o + 0x14), texture: r.u16(o + 0x16),
    blend: r.u8(o + 0x28), emitterType: r.u8(o + 0x29), particleType: r.u8(o + 0x2c), headOrTail: r.u8(o + 0x2d),
    rows: r.u16(o + 0x30) || 1, cols: r.u16(o + 0x32) || 1,
    speed: tr(0x34), speedVar: tr(0x48), vRange: tr(0x5c), hRange: tr(0x70), gravity: tr(0x84), lifespan: tr(0x98),
    lifespanVary: r.f(o + 0xac), rate: tr(0xb0), rateVary: r.f(o + 0xc4), areaL: tr(0xc8), areaW: tr(0xdc), zSource: tr(0xf0),
    color: fakeTrack(r, o + 0x104, 'vec3'), alpha: fakeTrack(r, o + 0x114, 'fixed16'), scale: fakeTrack(r, o + 0x124, 'vec2'),
    scaleVary: [r.f(o + 0x134), r.f(o + 0x138)], headCell: fakeTrack(r, o + 0x13c, 'u16'), tailLength: r.f(o + 0x15c),
    burst: r.f(o + 0x170), drag: r.f(o + 0x174), spin: r.f(o + 0x180), spinVary: r.f(o + 0x184),
    wind: [r.f(o + 0x1a0), r.f(o + 0x1a4), r.f(o + 0x1a8)], enabled: tr(0x1c8, 'u8'),
  };
}

export function parseSkin(buf) {
  const r = new R(buf);
  if (r.b.toString('latin1', 0, 4) !== 'SKIN') throw new Error('not SKIN');
  const vi = r.arr(4), ii = r.arr(12), sm = r.arr(28), bt = r.arr(36);
  const s = { vertices: [], indices: [], submeshes: [], batches: [] };
  for (let i = 0; i < vi.n; i++) s.vertices.push(r.u16(vi.off + i * 2));
  for (let i = 0; i < ii.n; i++) s.indices.push(r.u16(ii.off + i * 2));
  for (let i = 0; i < sm.n; i++) {
    const o = sm.off + i * 48;
    const level = r.u16(o + 2);
    s.submeshes.push({ id: r.u16(o), vertexStart: r.u16(o + 4) + (level << 16), vertexCount: r.u16(o + 6), indexStart: r.u16(o + 8) + (level << 16),
      indexCount: r.u16(o + 10), center: [r.f(o + 24), r.f(o + 28), r.f(o + 32)] });
  }
  for (let i = 0; i < bt.n; i++) {
    const o = bt.off + i * 24;
    s.batches.push({ flags: r.u8(o), priority: r.b.readInt8(o + 1), shader: r.u16(o + 2), submesh: r.u16(o + 4), geosetIndex: r.u16(o + 6),
      color: r.i16(o + 8), material: r.u16(o + 10), layer: r.u16(o + 12), texCount: r.u16(o + 14), texCombo: r.u16(o + 16),
      uvCombo: r.u16(o + 18), weightCombo: r.u16(o + 20), transformCombo: r.u16(o + 22) });
  }
  return s;
}

// Value of a track at time t (ms) within sequence index seq (global sequences use their own loop).
export function sampleTrack(track, seq, t, globalLoops, kind, fallback) {
  let per, time = t;
  if (track.gseq >= 0) {
    per = track.per[0];
    const len = globalLoops[track.gseq] || 0;
    time = len ? t % len : 0;
  } else per = perOf(track, seq);
  if (!per || !per.values.length) return fallback;
  const { times, values } = per;
  if (values.length === 1 || time <= times[0]) return values[0];
  if (time >= times[times.length - 1]) return values[values.length - 1];
  let k = 1;
  while (k < times.length && times[k] < time) k++;
  if (k >= values.length) return values[values.length - 1];
  const t0 = times[k - 1], t1 = times[k];
  const a = t1 > t0 ? (time - t0) / (t1 - t0) : 0;
  if (track.interp === 0) return values[k - 1];
  const v0 = values[k - 1], v1 = values[k];
  if (kind === 'quat') return slerp(v0, v1, a);
  if (Array.isArray(v0)) return v0.map((x, i) => x + (v1[i] - x) * a);
  return v0 + (v1 - v0) * a;
}

// a track with a single sub-array holds one value set for every sequence (common in particle emitters)
export function perOf(track, seq) {
  if (!track) return null;
  if (track.gseq >= 0) return track.per[0];
  return track.per.length === 1 ? track.per[0] : track.per[seq];
}

export function trackAnimated(track, seq) {
  const per = perOf(track, seq);
  return !!per && per.values.length > 1;
}

function slerp(a, b, t) {
  let d = a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3];
  let bb = b;
  if (d < 0) { d = -d; bb = b.map((x) => -x); }
  let k0, k1;
  if (d > 0.9995) { k0 = 1 - t; k1 = t; } else {
    const th = Math.acos(d), s = Math.sin(th);
    k0 = Math.sin((1 - t) * th) / s; k1 = Math.sin(t * th) / s;
  }
  const q = a.map((x, i) => x * k0 + bb[i] * k1);
  const l = Math.hypot(...q) || 1;
  return q.map((x) => x / l);
}
