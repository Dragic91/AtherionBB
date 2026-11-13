// M2 parts -> one skinned, animated glTF 2.0 binary (GLB). WoW model space (X fwd, Y left, Z up) -> glTF (Y up):
// (x, y, z) -> (x, z, -y). Bones become joint nodes (translation = pivot - parentPivot + T(t), rotation R(t), scale S(t);
// inverse bind = T(-pivot)), attached parts (helms, shoulders, weapons) hang under the parent's bone node.
import { sampleTrack, perOf } from './m2.mjs';

export const conv = (v) => [v[0], v[2], -v[1]];
const convQ = (q) => [q[0], q[2], -q[1], q[3]];
const convS = (s) => [s[0], s[2], s[1]];

class Bin {
  constructor() { this.chunks = []; this.len = 0; this.views = []; this.accessors = []; }
  view(buf, target) {
    const pad = (4 - (this.len % 4)) % 4;
    if (pad) { this.chunks.push(Buffer.alloc(pad)); this.len += pad; }
    const v = { buffer: 0, byteOffset: this.len, byteLength: buf.length };
    if (target) v.target = target;
    this.chunks.push(buf); this.len += buf.length;
    this.views.push(v);
    return this.views.length - 1;
  }
  accessor(typed, type, componentType, opts = {}) {
    const buf = Buffer.from(typed.buffer, typed.byteOffset, typed.byteLength);
    const bv = this.view(buf, opts.target);
    const comps = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT4: 16 }[type];
    const a = { bufferView: bv, componentType, count: typed.length / comps, type, ...opts.extra };
    if (opts.minmax) {
      const min = Array(comps).fill(Infinity), max = Array(comps).fill(-Infinity);
      for (let i = 0; i < typed.length; i++) { const c = i % comps; if (typed[i] < min[c]) min[c] = typed[i]; if (typed[i] > max[c]) max[c] = typed[i]; }
      a.min = min; a.max = max;
    }
    this.accessors.push(a);
    return this.accessors.length - 1;
  }
}

const FLOAT = 5126, U16 = 5123, U32 = 5125, U8 = 5121;

// parts: [{ name, m2, skin, texture(i) -> {png, key} | null, visible(submesh) -> bool, attach: {part, id} | null }]
// opts: { animations: [{ id, name }], fps }
export function buildGLB(parts, opts = {}) {
  const fps = opts.fps || 30;
  const bin = new Bin();
  const gltf = { asset: { version: '2.0', generator: 'bronzebeard shop-renders (private)' }, scene: 0, scenes: [{ nodes: [] }], nodes: [], meshes: [],
    skins: [], materials: [], textures: [], images: [], samplers: [], animations: [], extensionsUsed: [] };
  const imageByKey = new Map(), samplerByKey = new Map();
  const partInfo = [];

  const restSeq = (m2) => {
    const i = m2.sequences.findIndex((s) => s.id === 0 && s.sub === 0);
    return i >= 0 ? i : (m2.sequences.length ? 0 : -1);
  };

  const boneTRS = (m2, b, seq, t) => {
    const bone = m2.bones[b];
    const par = bone.parent >= 0 ? m2.bones[bone.parent].pivot : [0, 0, 0];
    const tr = seq >= 0 ? sampleTrack(bone.t, seq, t, m2.globalLoops, 'vec3', [0, 0, 0]) : [0, 0, 0];
    const q = seq >= 0 ? sampleTrack(bone.q, seq, t, m2.globalLoops, 'quat', [0, 0, 0, 1]) : [0, 0, 0, 1];
    const s = seq >= 0 ? sampleTrack(bone.s, seq, t, m2.globalLoops, 'vec3', [1, 1, 1]) : [1, 1, 1];
    const T = conv([bone.pivot[0] - par[0] + tr[0], bone.pivot[1] - par[1] + tr[1], bone.pivot[2] - par[2] + tr[2]]);
    const ql = Math.hypot(...q);
    return { T, R: convQ(ql > 1e-6 ? q.map((x) => x / ql) : [0, 0, 0, 1]), S: convS(s) };
  };

  parts.forEach((p, pi) => {
    const { m2, skin } = p;
    const rest = restSeq(m2);
    const rootNode = gltf.nodes.push({ name: p.name || 'part' + pi, children: [] }) - 1;
    if (p.attach) {
      const parent = partInfo[p.attach.part];
      const pm2 = parts[p.attach.part].m2;
      const li = pm2.attachLookup[p.attach.id];
      const att = li !== undefined && li >= 0 ? pm2.attachments[li] : pm2.attachments.find((a) => a.id === p.attach.id);
      if (att) {
        const bp = pm2.bones[att.bone]?.pivot || [0, 0, 0];
        gltf.nodes[rootNode].translation = conv([att.pos[0] - bp[0], att.pos[1] - bp[1], att.pos[2] - bp[2]]);
        gltf.nodes[parent.boneNodes[att.bone]].children = [...(gltf.nodes[parent.boneNodes[att.bone]].children || []), rootNode];
      } else gltf.scenes[0].nodes.push(rootNode);
    } else gltf.scenes[0].nodes.push(rootNode);
    if (p.scale) gltf.nodes[rootNode].scale = [p.scale, p.scale, p.scale];

    // joints
    const boneNodes = m2.bones.map((b, i) => {
      const { T, R, S } = boneTRS(m2, i, rest, 0);
      return gltf.nodes.push({ name: `${p.name || 'p' + pi}_bone${i}`, translation: T, rotation: R, scale: S }) - 1;
    });
    m2.bones.forEach((b, i) => {
      const parentNode = b.parent >= 0 ? boneNodes[b.parent] : rootNode;
      const n = gltf.nodes[parentNode];
      (n.children ||= []).push(boneNodes[i]);
    });
    const ibm = new Float32Array(m2.bones.length * 16);
    m2.bones.forEach((b, i) => {
      const pv = conv(b.pivot);
      ibm.set([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, -pv[0], -pv[1], -pv[2], 1], i * 16);
    });
    const skinIdx = gltf.skins.push({ joints: boneNodes, inverseBindMatrices: bin.accessor(ibm, 'MAT4', FLOAT), skeleton: rootNode }) - 1;

    // vertex buffers (skin-local vertex list)
    const nv = skin.vertices.length;
    const pos = new Float32Array(nv * 3), nor = new Float32Array(nv * 3), uv = new Float32Array(nv * 2);
    const jnt = new Uint16Array(nv * 4), wts = new Float32Array(nv * 4);
    skin.vertices.forEach((gi, li) => {
      const v = m2.vertices[gi];
      pos.set(conv(v.pos), li * 3);
      const n = conv(v.n); const nl = Math.hypot(...n);
      nor.set(nl > 1e-6 ? n.map((x) => x / nl) : [0, 1, 0], li * 3);
      uv.set(v.uv, li * 2);
      // merge duplicate bone indices, drop zero weights, normalise (glTF: unique joints, zero weight -> joint 0)
      const acc = new Map();
      for (let k = 0; k < 4; k++) if (v.w[k]) { const b = Math.min(v.b[k], m2.bones.length - 1); acc.set(b, (acc.get(b) || 0) + v.w[k]); }
      if (!acc.size) acc.set(Math.min(v.b[0], m2.bones.length - 1), 1);
      const ent = [...acc.entries()].sort((a, b) => b[1] - a[1]).slice(0, 4);
      const sum = ent.reduce((a, e) => a + e[1], 0);
      const j4 = [0, 0, 0, 0], w4 = [0, 0, 0, 0];
      ent.forEach(([b, w], k) => { j4[k] = b; w4[k] = w / sum; });
      w4[0] = 1 - (w4[1] + w4[2] + w4[3]);
      jnt.set(j4, li * 4); wts.set(w4, li * 4);
    });
    // particle-only models (spell effects) have no vertices: no vertex accessors (glTF forbids count 0)
    const acc = nv ? [bin.accessor(pos, 'VEC3', FLOAT, { minmax: true, target: 34962 }), bin.accessor(nor, 'VEC3', FLOAT, { target: 34962 }),
      bin.accessor(uv, 'VEC2', FLOAT, { target: 34962 }), bin.accessor(jnt, 'VEC4', U16, { target: 34962 }), bin.accessor(wts, 'VEC4', FLOAT, { target: 34962 })] : [];
    const [aPos, aNor, aUv, aJ, aW] = acc;

    const prims = [];
    const sorted = (nv ? skin.batches : []).map((b, i) => ({ b, i })).sort((x, y) => (x.b.priority - y.b.priority) || (x.b.layer - y.b.layer) || (x.i - y.i));
    for (const { b } of sorted) {
      const sm = skin.submeshes[b.submesh];
      if (!sm || !sm.indexCount) continue;
      if (p.visible && !p.visible(sm)) continue;
      // static alpha at rest (color alpha x texture weight)
      let alpha = 1;
      if (b.color >= 0 && m2.colors[b.color]) alpha *= sampleTrack(m2.colors[b.color].alpha, rest, 0, m2.globalLoops, 'f', 1);
      const twi = m2.transLookup[b.weightCombo];
      if (twi !== undefined && twi >= 0 && m2.texWeights[twi]) alpha *= sampleTrack(m2.texWeights[twi], rest, 0, m2.globalLoops, 'f', 1);
      if (alpha < 0.02) continue;
      const texIdx = m2.texLookup[b.texCombo];
      const tex = texIdx !== undefined && texIdx >= 0 ? p.texture(texIdx) : null;
      if (!tex) continue; // untextured batch (missing replaceable): skip rather than render white
      const mat = m2.materials[b.material] || { flags: 0, blend: 0 };
      const idx = skin.indices.slice(sm.indexStart, sm.indexStart + sm.indexCount);
      const typed = nv > 65535 ? new Uint32Array(idx) : new Uint16Array(idx);
      const aIdx = bin.accessor(typed, 'SCALAR', nv > 65535 ? U32 : U16, { target: 34963 });
      const matIdx = material(tex, mat, alpha, m2.textures[texIdx].flags, b.priority * 16 + b.layer);
      prims.push({ attributes: { POSITION: aPos, NORMAL: aNor, TEXCOORD_0: aUv, JOINTS_0: aJ, WEIGHTS_0: aW }, indices: aIdx, material: matIdx,
        extras: { submesh: sm.id } });
    }
    if (prims.length) {
      const mesh = gltf.meshes.push({ name: p.name || 'part' + pi, primitives: prims }) - 1;
      const meshNode = gltf.nodes.push({ name: (p.name || 'part' + pi) + '_mesh', mesh, skin: skinIdx }) - 1;
      gltf.scenes[0].nodes.push(meshNode); // skinned meshes are placed by their joints
    }
    // particle emitters: a node under the emitter's bone carries the parameters (extras.wowParticle) for the shared
    // three.js particle pass (website/src/lib/shop-viewer/wow-model-core.js); the texture is a glTF texture.
    let emitters = 0;
    for (const pe of m2.particles || []) {
      if (opts.particles === false || emitters >= 24) break;
      const at = (tr, fb = 0) => (tr ? sampleTrack(tr, rest, 0, m2.globalLoops, 'f', fb) : fb);
      const maxOf = (tr) => { const per = perOf(tr, rest); return per && per.values.length ? Math.max(...per.values) : 0; };
      if (perOf(pe.enabled, rest)?.values.length && !maxOf(pe.enabled)) continue;
      const rate = at(pe.rate) || maxOf(pe.rate);
      const life = at(pe.lifespan) || maxOf(pe.lifespan);
      if (!(rate > 0) || !(life > 0) || pe.headOrTail === 1) continue;
      const tex = p.texture(pe.texture);
      if (!tex || !m2.bones[pe.bone]) continue;
      const texture = particleTexture(tex);
      const bp = m2.bones[pe.bone].pivot;
      const node = gltf.nodes.push({ name: `${p.name || 'p' + pi}_particle${emitters}`, translation: conv([pe.pos[0] - bp[0], pe.pos[1] - bp[1], pe.pos[2] - bp[2]]),
        extras: { wowParticle: { texture, blend: pe.blend, emitterType: pe.emitterType, flags: pe.flags, rows: pe.rows, cols: pe.cols,
          speed: at(pe.speed), speedVar: at(pe.speedVar), vRange: at(pe.vRange), hRange: at(pe.hRange), gravity: at(pe.gravity), lifespan: life,
          lifespanVary: pe.lifespanVary || 0, rate: Math.min(rate, 400), areaL: at(pe.areaL), areaW: at(pe.areaW), zSource: at(pe.zSource),
          color: pe.color, alpha: pe.alpha, scale: pe.scale, scaleVary: pe.scaleVary, cell: pe.headCell, drag: pe.drag || 0,
          spin: pe.spin || 0, spinVary: pe.spinVary || 0, wind: conv(pe.wind) } } }) - 1;
      (gltf.nodes[boneNodes[pe.bone]].children ||= []).push(node);
      emitters++;
    }
    partInfo.push({ rootNode, boneNodes, rest, emitters });
  });

  function particleTexture(tex) {
    let img = imageByKey.get(tex.key);
    if (img === undefined) {
      img = gltf.images.push({ mimeType: 'image/png', bufferView: bin.view(tex.png), name: tex.key }) - 1;
      imageByKey.set(tex.key, img);
    }
    let smp = samplerByKey.get('00');
    if (smp === undefined) { smp = gltf.samplers.push({ magFilter: 9729, minFilter: 9729, wrapS: 33071, wrapT: 33071 }) - 1; samplerByKey.set('00', smp); }
    return gltf.textures.push({ source: img, sampler: smp }) - 1;
  }

  function material(tex, mat, alpha, texFlags, order) {
    let img = imageByKey.get(tex.key);
    if (img === undefined) {
      img = gltf.images.push({ mimeType: 'image/png', bufferView: bin.view(tex.png), name: tex.key }) - 1;
      imageByKey.set(tex.key, img);
    }
    const sk = `${texFlags & 1}${texFlags & 2}`;
    let smp = samplerByKey.get(sk);
    if (smp === undefined) {
      smp = gltf.samplers.push({ magFilter: 9729, minFilter: 9987, wrapS: texFlags & 1 ? 10497 : 33071, wrapT: texFlags & 2 ? 10497 : 33071 }) - 1;
      samplerByKey.set(sk, smp);
    }
    const texture = gltf.textures.push({ source: img, sampler: smp }) - 1;
    const blend = mat.blend;
    const m = { name: `${tex.key}#b${blend}`, pbrMetallicRoughness: { baseColorTexture: { index: texture }, metallicFactor: 0, roughnessFactor: 0.85,
      baseColorFactor: [1, 1, 1, alpha] }, doubleSided: !!(mat.flags & 0x4), extras: { wowBlend: blend, wowFlags: mat.flags, renderOrder: order } };
    if (blend === 0 && alpha >= 0.999) m.alphaMode = 'OPAQUE';
    else if (blend === 1 && alpha >= 0.999) { m.alphaMode = 'MASK'; m.alphaCutoff = 0.5; } else m.alphaMode = 'BLEND';
    if (mat.flags & 0x1 || blend >= 3) {
      m.extensions = { KHR_materials_unlit: {} };
      if (!gltf.extensionsUsed.includes('KHR_materials_unlit')) gltf.extensionsUsed.push('KHR_materials_unlit');
    }
    return gltf.materials.push(m) - 1;
  }

  // animations
  for (const anim of opts.animations || []) {
    const channels = [], samplers = [];
    let any = false, maxDur = 0;
    parts.forEach((p, pi) => {
      const m2 = p.m2;
      let seq = m2.sequences.findIndex((s) => s.id === anim.id && s.sub === 0);
      if (seq < 0 && pi > 0) seq = partInfo[pi].rest; // attachments keep their idle
      if (seq < 0) return;
      let guard = 0;
      while (m2.sequences[seq].flags & 0x40 && guard++ < 8) seq = m2.sequences[seq].aliasNext;
      if (pi === 0) any = true;
      const dur = Math.max(m2.sequences[seq].duration, 34);
      if (pi === 0) maxDur = dur;
      const frames = Math.max(2, Math.round((dur / 1000) * fps) + 1);
      const times = new Float32Array(frames);
      for (let f = 0; f < frames; f++) times[f] = Math.min(f / fps, dur / 1000);
      let aTime = null;
      m2.bones.forEach((bone, bi) => {
        const node = partInfo[pi].boneNodes[bi];
        const T = new Float32Array(frames * 3), Rq = new Float32Array(frames * 4), S = new Float32Array(frames * 3);
        for (let f = 0; f < frames; f++) {
          const trs = boneTRS(m2, bi, seq, times[f] * 1000);
          T.set(trs.T, f * 3); Rq.set(trs.R, f * 4); S.set(trs.S, f * 3);
        }
        const def = gltf.nodes[node];
        for (const [path, data, n, d] of [['translation', T, 3, def.translation], ['rotation', Rq, 4, def.rotation], ['scale', S, 3, def.scale]]) {
          let constant = true, same = true;
          for (let f = 0; f < frames && (constant || same); f++) for (let c = 0; c < n; c++) {
            if (Math.abs(data[f * n + c] - data[c]) > 1e-5) constant = false;
            if (Math.abs(data[f * n + c] - d[c]) > 1e-5) same = false;
          }
          if (same) continue;
          if (!aTime) aTime = bin.accessor(times, 'SCALAR', FLOAT, { minmax: true });
          let input = aTime, output;
          if (constant) {
            input = bin.accessor(new Float32Array([0, times[frames - 1]]), 'SCALAR', FLOAT, { minmax: true });
            output = bin.accessor(new Float32Array([...data.subarray(0, n), ...data.subarray(0, n)]), n === 4 ? 'VEC4' : 'VEC3', FLOAT);
          } else output = bin.accessor(data, n === 4 ? 'VEC4' : 'VEC3', FLOAT);
          const si = samplers.push({ input, output, interpolation: 'LINEAR' }) - 1;
          channels.push({ sampler: si, target: { node, path } });
        }
      });
    });
    if (any) gltf.animations.push({ name: anim.name, channels: channels.length ? channels : undefined, samplers, extras: { wowAnimId: anim.id, durationMs: maxDur } });
  }
  gltf.animations = gltf.animations.filter((a) => a.channels);

  for (const k of ['animations', 'skins', 'materials', 'textures', 'images', 'samplers', 'extensionsUsed', 'meshes']) if (!gltf[k].length) delete gltf[k];
  gltf.bufferViews = bin.views;
  gltf.accessors = bin.accessors;
  const body = Buffer.concat(bin.chunks);
  const padded = Buffer.concat([body, Buffer.alloc((4 - (body.length % 4)) % 4)]);
  gltf.buffers = [{ byteLength: padded.length }];
  let json = Buffer.from(JSON.stringify(gltf), 'utf8');
  json = Buffer.concat([json, Buffer.alloc((4 - (json.length % 4)) % 4, 0x20)]);
  const header = Buffer.alloc(12);
  header.write('glTF', 0, 'latin1'); header.writeUInt32LE(2, 4); header.writeUInt32LE(12 + 8 + json.length + 8 + padded.length, 8);
  const jh = Buffer.alloc(8); jh.writeUInt32LE(json.length, 0); jh.write('JSON', 4, 'latin1');
  const bh = Buffer.alloc(8); bh.writeUInt32LE(padded.length, 0); bh.write('BIN\0', 4, 'latin1');
  return { glb: Buffer.concat([header, jh, json, bh, padded]), stats: { meshes: gltf.meshes?.length || 0, primitives: (gltf.meshes || []).reduce((a, m) => a + m.primitives.length, 0), animations: gltf.animations?.length || 0, images: gltf.images?.length || 0,
    emitters: partInfo.reduce((a, q) => a + q.emitters, 0) } };
}
