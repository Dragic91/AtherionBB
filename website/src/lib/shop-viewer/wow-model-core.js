// Shared rules for showing the P20 shop models (model.glb from tools/shop-renders) with three.js.
// Used by the interactive viewer (viewer.js / ModelViewer.svelte) AND by the headless renderer
// (tools/shop-renders/page/render.html), so the website preview and the product renders match.
// Framework-free and import-free: every function takes the THREE namespace as its first argument.
// This file is our code (may be in git); the .glb files it loads are client-origin (D-032) and never are.

/**
 * Additive (WoW blend 3/4, glows, fire cards, particle sprites): colour = src*srcAlpha + dst, destination alpha untouched.
 * three.js' AdditiveBlending also adds to the alpha channel, so on a transparent canvas or a transparent render every
 * dark additive card turned into a black patch (the 'dark wedges' on e.g. Reins of the Valorous Charger).
 */
export function wowAdditive(THREE, m) {
  m.transparent = true; m.depthWrite = false;
  m.blending = THREE.CustomBlending;
  m.blendEquation = THREE.AddEquation; m.blendSrc = THREE.SrcAlphaFactor; m.blendDst = THREE.OneFactor;
  m.blendEquationAlpha = THREE.AddEquation; m.blendSrcAlpha = THREE.ZeroFactor; m.blendDstAlpha = THREE.OneFactor;
}

/** WoW M2 blend modes (glTF material extras.wowBlend, set by tools/shop-renders/lib/gltf.mjs) -> three.js state. */
export function applyWowMaterials(THREE, root, { additiveIntensity = 1, solidBlend = false, solidAdditive = false, hide = [], outline = null } = {}) {
  root.traverse((o) => {
    if (!o.isMesh) return;
    const mats = Array.isArray(o.material) ? o.material : [o.material];
    // hide (per-model hint): static effect layers that read as flat planes in a still (UV-scrolled lightning / feather
    // cards are animated in game; three.js shows them frozen), matched by material name prefix
    if (hide.length && mats.some((m) => hide.some((h) => (m.name || '').startsWith(h)))) { o.visible = false; return; }
    for (let m of mats) {
      const x = m.userData || {};
      const blend = x.wowBlend ?? 0;
      // solidBlend (hint for 'ghost' bodies: celestial / spectral skins whose alpha-blended body texture reads as an empty
      // silhouette in a still): the alpha-blended body is drawn opaque, so the creature has a solid, readable body
      if (blend === 2 && !solidBlend) { m.transparent = true; m.depthWrite = false; }
      if (blend === 2 && solidBlend) {
        if (m.isMeshBasicMaterial) {
          // unlit body (celestial skins): lit + a little self-glow, so the solid body keeps its shape under the studio lights
          const lit = new THREE.MeshStandardMaterial({ map: m.map, roughness: 0.55, metalness: 0.15, emissive: 0xffffff, emissiveMap: m.map, emissiveIntensity: 0.55, side: m.side });
          lit.userData = m.userData; lit.name = m.name;
          if (Array.isArray(o.material)) o.material[o.material.indexOf(m)] = lit; else o.material = lit;
          m.dispose();
          m = lit;
        }
        m.transparent = false; m.depthWrite = true; m.alphaTest = 0; m.blending = THREE.NormalBlending;
        m.onBeforeCompile = (sh) => { sh.fragmentShader = sh.fragmentShader.replace('#include <dithering_fragment>', '#include <dithering_fragment>\n\tgl_FragColor.a = 1.0;'); };
        m.customProgramCacheKey = () => 'wow-solid';
      }
      // solidAdditive (hint for spectral creatures whose whole body is an additive glow): the body batches (large, many
      // triangles) are drawn as a solid, lit, self-glowing surface; small glow cards stay additive
      if ((blend === 3 || blend === 4) && solidAdditive && (o.geometry?.index?.count ?? 0) > 600) {
        const lit = new THREE.MeshStandardMaterial({ map: m.map, roughness: 0.5, metalness: 0.1, emissive: 0xffffff, emissiveMap: m.map, emissiveIntensity: 0.8, side: m.side });
        lit.userData = m.userData; lit.name = m.name;
        lit.onBeforeCompile = (sh) => { sh.fragmentShader = sh.fragmentShader.replace('#include <dithering_fragment>', '#include <dithering_fragment>\n\tgl_FragColor.a = 1.0;'); };
        lit.customProgramCacheKey = () => 'wow-solid-add';
        if (Array.isArray(o.material)) o.material[o.material.indexOf(m)] = lit; else o.material = lit;
        m.dispose();
        continue;
      }
      if (blend === 3 || blend === 4) {
        wowAdditive(THREE, m);
        if (additiveIntensity !== 1) m.opacity *= additiveIntensity;
      }
      if (blend === 5 || blend === 6) {
        m.transparent = true; m.depthWrite = false; m.blending = THREE.CustomBlending;
        m.blendSrc = THREE.DstColorFactor; m.blendDst = blend === 6 ? THREE.SrcColorFactor : THREE.ZeroFactor;
        m.blendSrcAlpha = THREE.ZeroFactor; m.blendDstAlpha = THREE.OneFactor; // modulate never changes coverage
      }
      if ((x.wowFlags ?? 0) & 0x10) m.depthWrite = false;
      if (m.map) { m.map.anisotropy = 8; }
      if (typeof x.renderOrder === 'number') o.renderOrder = x.renderOrder;
      m.needsUpdate = true;
    }
  });
  if (outline) addOutline(THREE, root, outline);
}

/**
 * outline (per-model hint, e.g. the celestial pets): a thin lit contour around the solid body (an inverted hull pushed
 * out along the skinned normals), so a starry, glowing body reads as a deliberate look and not as a render fault.
 * { color: '#rrggbb', width: fraction of the model height }.
 */
function addOutline(THREE, root, { color = '#9fd8ff', width = 0.006 } = {}) {
  const box = new THREE.Box3().setFromObject(root);
  const t = (box.max.y - box.min.y) * width;
  const hulls = [];
  root.traverse((o) => {
    if (!o.isSkinnedMesh || !o.visible) return;
    const m = Array.isArray(o.material) ? o.material[0] : o.material;
    if (m.transparent || (o.geometry?.index?.count ?? 0) < 300) return; // the solid body only, not glow cards
    const mat = new THREE.MeshBasicMaterial({ color, side: THREE.BackSide });
    mat.onBeforeCompile = (sh) => { sh.vertexShader = sh.vertexShader.replace('#include <skinning_vertex>', `#include <skinning_vertex>
	transformed += normalize(objectNormal) * ${t.toFixed(6)};`); };
    mat.customProgramCacheKey = () => 'wow-outline-' + t.toFixed(6);
    const hull = new THREE.SkinnedMesh(o.geometry, mat);
    hull.bind(o.skeleton, o.bindMatrix);
    hull.position.copy(o.position); hull.quaternion.copy(o.quaternion); hull.scale.copy(o.scale);
    hull.frustumCulled = false;
    hull.renderOrder = (o.renderOrder || 0) - 1;
    hulls.push([o.parent, hull]);
  });
  for (const [p, h] of hulls) p.add(h);
}

/**
 * Per-model display hints written by tools/shop-renders into asset.extras when a render came out blown out (additive
 * particles / cards piling up in a still): { particleIntensity, additiveIntensity } in 0..1, default 1. The viewer and
 * the renderer both apply them, so the 3D view matches hero.webp.
 */
export function renderHints(gltf) {
  const x = gltf?.parser?.json?.asset?.extras || {};
  return { particleIntensity: x.particleIntensity ?? 1, additiveIntensity: x.additiveIntensity ?? 1, solidBlend: x.solidBlend ?? false, solidAdditive: x.solidAdditive ?? false, hide: x.hide ?? [], outline: x.outline ?? null };
}

/** Animation to show while idle: the named one, else "Stand", else the first clip. */
export function pickIdle(clips, name) {
  if (!clips || !clips.length) return null;
  return clips.find((c) => c.name === name) || clips.find((c) => c.name === 'Stand') || clips[0];
}

/** Sample world-space points of every (skinned) mesh: used for tight framing. */
export function samplePoints(THREE, root, max = 6000) {
  const pts = [];
  const v = new THREE.Vector3();
  root.updateMatrixWorld(true);
  root.traverse((o) => {
    if (!o.isMesh || !o.visible || !o.geometry?.attributes?.position) return;
    // primitives of one M2 share a vertex buffer: only the vertices this primitive's index uses belong to it
    const idx = o.geometry.index;
    const n = idx ? idx.count : o.geometry.attributes.position.count;
    const step = Math.max(1, Math.floor(n / (max / 4)));
    for (let i = 0; i < n; i += step) {
      o.getVertexPosition(idx ? idx.getX(i) : i, v); // SkinnedMesh applies the current bone pose here
      pts.push(v.clone().applyMatrix4(o.matrixWorld));
    }
  });
  return pts;
}

/**
 * Drop stray geometry far from the main mass (detached helper pieces, placeholder quads parked away from the model):
 * points farther from the per-axis median than `k` times the median distance.
 */
export function robustPoints(points, k = 5) {
  if (points.length < 50) return points;
  const med = (a) => { const s = [...a].sort((x, y) => x - y); return s[s.length >> 1]; };
  const c = { x: med(points.map((p) => p.x)), y: med(points.map((p) => p.y)), z: med(points.map((p) => p.z)) };
  const d = points.map((p) => Math.hypot(p.x - c.x, p.y - c.y, p.z - c.z));
  const dm = med(d) || 1e-6;
  const kept = points.filter((_, i) => d[i] <= k * dm);
  return kept.length > points.length * 0.9 ? kept : points;
}

/** Box3 of a point list. */
export function boxOf(THREE, points) {
  return new THREE.Box3().setFromPoints(points);
}

/**
 * Place a perspective camera at a 3/4 view (azimuth around +Y from the model's front (+X), elevation in degrees) and fit
 * the model's points into the frame with the given margin. Returns the look-at target.
 */
export function frameCamera(THREE, cam, box, { azimuth = 38, elevation = 14, margin = 0.08, root = null, points = null, roll = 0 } = {}) {
  const pts = points && points.length ? points : root ? samplePoints(THREE, root) : [];
  if (!pts.length) for (let i = 0; i < 8; i++) pts.push(new THREE.Vector3(i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y, i & 4 ? box.max.z : box.min.z));
  const az = (azimuth * Math.PI) / 180, el = (elevation * Math.PI) / 180;
  const dir = new THREE.Vector3(Math.cos(el) * Math.cos(az), Math.sin(el), Math.cos(el) * Math.sin(az)).normalize();
  cam.up.set(0, 1, 0).applyAxisAngle(dir, (roll * Math.PI) / 180);
  const target = box.getCenter(new THREE.Vector3());
  const size = box.getSize(new THREE.Vector3()).length() || 1;
  let dist = size * 1.6;
  const ndc = new THREE.Vector3();
  for (let it = 0; it < 8; it++) {
    cam.position.copy(target).addScaledVector(dir, dist);
    cam.lookAt(target);
    cam.updateMatrixWorld(true);
    cam.updateProjectionMatrix();
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    for (const p of pts) {
      ndc.copy(p).project(cam);
      x0 = Math.min(x0, ndc.x); x1 = Math.max(x1, ndc.x); y0 = Math.min(y0, ndc.y); y1 = Math.max(y1, ndc.y);
    }
    const ext = Math.max((x1 - x0) / 2, (y1 - y0) / 2) / (1 - margin);
    // shift the target so the projected box is centred, then scale the distance to fill the frame
    const right = new THREE.Vector3().setFromMatrixColumn(cam.matrixWorld, 0);
    const up = new THREE.Vector3().setFromMatrixColumn(cam.matrixWorld, 1);
    const halfH = Math.tan((cam.fov * Math.PI) / 360) * dist;
    target.addScaledVector(right, ((x0 + x1) / 2) * halfH * cam.aspect).addScaledVector(up, ((y0 + y1) / 2) * halfH);
    dist *= ext;
  }
  cam.position.copy(target).addScaledVector(dir, dist);
  cam.lookAt(target);
  cam.near = dist / 100; cam.far = dist * 100;
  cam.updateProjectionMatrix();
  return target;
}

/**
 * Screen-space angle (degrees, CCW from +x) of the main axis of the points as seen by the camera: used to show long
 * items (weapons) on the diagonal, the way store renders do.
 */
export function screenAxisAngle(THREE, cam, points) {
  const v = new THREE.Vector3();
  let mx = 0, my = 0;
  const p2 = points.map((p) => { v.copy(p).project(cam); return [v.x * cam.aspect, v.y]; });
  for (const [x, y] of p2) { mx += x; my += y; }
  mx /= p2.length; my /= p2.length;
  let sxx = 0, syy = 0, sxy = 0;
  for (const [x, y] of p2) { sxx += (x - mx) ** 2; syy += (y - my) ** 2; sxy += (x - mx) * (y - my); }
  return (0.5 * Math.atan2(2 * sxy, sxx - syy) * 180) / Math.PI;
}

/**
 * The studio backdrop of the product renders (tools/shop-renders/lib/renderer.mjs backdropSVG) as a canvas texture, so
 * the interactive viewer composites glows on the same background as hero.webp / card.webp. Browser only.
 */
export function studioBackground(THREE, w = 1024, h = 768) {
  const c = document.createElement('canvas');
  c.width = w; c.height = h;
  const g = c.getContext('2d');
  const r = Math.hypot(w, h) * 0.53;
  let grd = g.createRadialGradient(w / 2, h * 0.44, 0, w / 2, h * 0.44, r);
  grd.addColorStop(0, '#3a2b20'); grd.addColorStop(0.45, '#211a15'); grd.addColorStop(1, '#0d0b0a');
  g.fillStyle = grd; g.fillRect(0, 0, w, h);
  grd = g.createRadialGradient(w / 2, 0, 0, w / 2, 0, r);
  grd.addColorStop(0, 'rgba(188,210,255,0.07)'); grd.addColorStop(1, 'rgba(188,210,255,0)');
  g.fillStyle = grd; g.fillRect(0, 0, w, h);
  g.save(); g.translate(w / 2, h * 0.86); g.scale(1, (h * 0.13) / (w * 0.46));
  grd = g.createRadialGradient(0, 0, 0, 0, 0, w * 0.46);
  grd.addColorStop(0, 'rgba(232,115,28,0.16)'); grd.addColorStop(1, 'rgba(232,115,28,0)');
  g.fillStyle = grd; g.beginPath(); g.arc(0, 0, w * 0.46, 0, Math.PI * 2); g.fill(); g.restore();
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

/** Studio lighting: warm key, cool rim, soft fill + hemisphere; key casts the contact shadow. */
export function studioLights(THREE, box, { shadows = false } = {}) {
  const g = new THREE.Group();
  const c = box.getCenter(new THREE.Vector3());
  const r = box.getSize(new THREE.Vector3()).length() || 1;
  g.add(new THREE.HemisphereLight(0xe6ecff, 0x3b2d22, 1.25));
  const key = new THREE.DirectionalLight(0xfff0dc, 2.7);
  key.position.copy(c).add(new THREE.Vector3(1.0, 1.5, 0.75).multiplyScalar(r));
  key.target.position.copy(c);
  if (shadows) {
    key.castShadow = true;
    key.shadow.mapSize.set(2048, 2048);
    const s = key.shadow.camera;
    s.left = -r; s.right = r; s.top = r; s.bottom = -r; s.near = r * 0.05; s.far = r * 5;
    key.shadow.radius = 6;
    key.shadow.bias = -0.0005;
  }
  g.add(key, key.target);
  const fill = new THREE.DirectionalLight(0xcfd8ff, 0.8);
  fill.position.copy(c).add(new THREE.Vector3(0.2, 0.4, 1.4).multiplyScalar(r));
  fill.target.position.copy(c);
  g.add(fill, fill.target);
  const rim = new THREE.DirectionalLight(0x9fc4ff, 2.2);
  rim.position.copy(c).add(new THREE.Vector3(-1.3, 0.9, -0.9).multiplyScalar(r));
  rim.target.position.copy(c);
  g.add(rim, rim.target);
  const front = new THREE.DirectionalLight(0xffffff, 0.5);
  front.position.copy(c).add(new THREE.Vector3(1.5, 0.2, 0.2).multiplyScalar(r));
  front.target.position.copy(c);
  g.add(front, front.target);
  return g;
}

// ---------------------------------------------------------------------------------------------------------------------
// M2 particle emitters (glows, sparks, flames). tools/shop-renders writes each emitter as a node under its bone with
// extras.wowParticle (static rest-pose parameters + per-life colour/alpha/scale/cell keys) and a glTF texture. This is a
// small CPU particle pass: camera-facing quads, world space, deterministic seed (identical renders on every run).

function mulberry32(seed) {
  let a = seed >>> 0;
  return () => { a = (a + 0x6d2b79f5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}

function lifeKey(track, t, dim, fallback) {
  if (!track || !track.v || !track.v.length) return fallback;
  const { t: ts, v } = track;
  if (v.length === 1 || !ts.length) return v[0];
  let k = 1;
  while (k < ts.length - 1 && ts[k] < t) k++;
  const t0 = ts[k - 1], t1 = ts[k];
  const a = t1 > t0 ? Math.min(1, Math.max(0, (t - t0) / (t1 - t0))) : 0;
  const v0 = v[k - 1], v1 = v[Math.min(k, v.length - 1)];
  if (dim === 1) return v0 + (v1 - v0) * a;
  return v0.map((x, i) => x + (v1[i] - x) * a);
}

/**
 * Build the particle pass for a loaded glTF (needs gltf.parser for the textures). Returns null when the model has no
 * emitters. Call update(dt) every frame (or prewarm(seconds) once for a still), then draw(camera) before rendering.
 */
export async function createParticles(THREE, gltf, { seed = 1, maxPerEmitter = 500, alphaScale = 1 } = {}) {
  const emitters = [];
  const nodes = [];
  gltf.scene.traverse((o) => { if (o.userData && o.userData.wowParticle) nodes.push(o); });
  if (!nodes.length) return null;
  const group = new THREE.Group();
  group.name = 'wow-particles';
  const rnd = mulberry32(seed);
  for (const node of nodes) {
    const p = node.userData.wowParticle;
    const map = await gltf.parser.getDependency('texture', p.texture);
    const additive = p.blend === 3 || p.blend === 4;
    const mat = new THREE.MeshBasicMaterial({ map, vertexColors: true, transparent: true, depthWrite: false, side: THREE.DoubleSide,
      blending: THREE.NormalBlending, alphaTest: p.blend <= 1 ? 0.3 : 0, toneMapped: false });
    if (additive) wowAdditive(THREE, mat);
    const geo = new THREE.BufferGeometry();
    const n = maxPerEmitter;
    geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(n * 4 * 3), 3).setUsage(THREE.DynamicDrawUsage));
    geo.setAttribute('color', new THREE.BufferAttribute(new Float32Array(n * 4 * 4), 4).setUsage(THREE.DynamicDrawUsage));
    geo.setAttribute('uv', new THREE.BufferAttribute(new Float32Array(n * 4 * 2), 2).setUsage(THREE.DynamicDrawUsage));
    const idx = new Uint32Array(n * 6);
    for (let i = 0; i < n; i++) idx.set([i * 4, i * 4 + 1, i * 4 + 2, i * 4, i * 4 + 2, i * 4 + 3], i * 6);
    geo.setIndex(new THREE.BufferAttribute(idx, 1));
    geo.setDrawRange(0, 0);
    const mesh = new THREE.Mesh(geo, mat);
    mesh.frustumCulled = false;
    mesh.renderOrder = 1000;
    group.add(mesh);
    emitters.push({ node, p, mesh, list: [], acc: 0, n });
  }
  const tmpQ = new THREE.Quaternion(), tmpS = new THREE.Vector3(), tmpP = new THREE.Vector3();

  function spawn(e) {
    const p = e.p;
    e.node.updateWorldMatrix(true, false);
    e.node.matrixWorld.decompose(tmpP, tmpQ, tmpS);
    const s = tmpS.x || 1;
    let pos, dir;
    if (p.emitterType === 2) {
      const r = (p.areaL + rnd() * Math.max(0, p.areaW - p.areaL));
      dir = new THREE.Vector3(rnd() * 2 - 1, rnd() * 2 - 1, rnd() * 2 - 1).normalize();
      pos = dir.clone().multiplyScalar(r);
    } else {
      pos = new THREE.Vector3((rnd() - 0.5) * p.areaL, 0, (rnd() - 0.5) * p.areaW);
      const polar = (rnd() * 2 - 1) * p.vRange;
      const az = p.hRange ? (rnd() * 2 - 1) * p.hRange : rnd() * Math.PI * 2;
      dir = new THREE.Vector3(Math.sin(polar) * Math.cos(az), Math.cos(polar), Math.sin(polar) * Math.sin(az));
    }
    const speed = p.speed * (1 + (rnd() * 2 - 1) * (p.speedVar || 0));
    const world = pos.multiplyScalar(s).applyQuaternion(tmpQ).add(tmpP);
    const vel = dir.applyQuaternion(tmpQ).multiplyScalar(speed * s);
    const life = Math.max(0.05, p.lifespan + (rnd() * 2 - 1) * (p.lifespanVary || 0));
    const sv = 1 + (rnd() * 2 - 1) * (p.scaleVary?.[0] || 0);
    e.list.push({ pos: world, vel, age: 0, life, sv, rot: rnd() * Math.PI * 2, spin: (p.spin || 0) + (rnd() * 2 - 1) * (p.spinVary || 0), scale: s });
  }

  function update(dt) {
    for (const e of emitters) {
      const p = e.p;
      for (const q of e.list) {
        q.age += dt;
        q.vel.y -= (p.gravity || 0) * q.scale * dt;
        if (p.drag) q.vel.multiplyScalar(Math.max(0, 1 - p.drag * dt));
        q.pos.addScaledVector(q.vel, dt);
        q.rot += q.spin * dt;
      }
      e.list = e.list.filter((q) => q.age < q.life);
      e.acc += p.rate * dt;
      while (e.acc >= 1) { e.acc -= 1; if (e.list.length < e.n) spawn(e); }
    }
  }

  function prewarm(seconds = 2, step = 1 / 30) {
    const t = Math.min(seconds, Math.max(...emitters.map((e) => e.p.lifespan * 1.2), 0.5), 4);
    for (let x = 0; x < t; x += step) update(step);
  }

  const right = new THREE.Vector3(), upv = new THREE.Vector3(), c = new THREE.Vector3();
  function draw(camera) {
    camera.updateMatrixWorld();
    right.setFromMatrixColumn(camera.matrixWorld, 0);
    upv.setFromMatrixColumn(camera.matrixWorld, 1);
    for (const e of emitters) {
      const p = e.p, geo = e.mesh.geometry;
      const P = geo.attributes.position.array, C = geo.attributes.color.array, U = geo.attributes.uv.array;
      let i = 0;
      for (const q of e.list) {
        if (i >= e.n) break;
        const t = q.age / q.life;
        const col = lifeKey(p.color, t, 3, [255, 255, 255]);
        const alpha = lifeKey(p.alpha, t, 1, 1);
        const sc = lifeKey(p.scale, t, 2, [1, 1]);
        const half = Math.max(0.001, sc[0] * q.sv * q.scale * 0.5);
        const cells = Math.max(1, p.rows * p.cols);
        const cell = Math.min(cells - 1, Math.max(0, Math.floor(lifeKey(p.cell, t, 1, 0)))) || 0;
        const cu = (cell % p.cols) / p.cols, cv = Math.floor(cell / p.cols) / p.rows, du = 1 / p.cols, dv = 1 / p.rows;
        const cs = Math.cos(q.rot) * half, sn = Math.sin(q.rot) * half;
        const corners = [[-1, -1], [1, -1], [1, 1], [-1, 1]];
        corners.forEach(([x, y], k) => {
          const rx = x * cs - y * sn, ry = x * sn + y * cs;
          c.copy(q.pos).addScaledVector(right, rx).addScaledVector(upv, ry);
          P.set([c.x, c.y, c.z], (i * 4 + k) * 3);
          C.set([col[0] / 255, col[1] / 255, col[2] / 255, Math.max(0, Math.min(1, alpha * alphaScale))], (i * 4 + k) * 4);
          U.set([cu + (x > 0 ? du : 0), cv + (y > 0 ? 0 : dv)], (i * 4 + k) * 2);
        });
        i++;
      }
      geo.setDrawRange(0, i * 6);
      geo.attributes.position.needsUpdate = true; geo.attributes.color.needsUpdate = true; geo.attributes.uv.needsUpdate = true;
    }
  }

  /** World positions of live particles (framing of particle-only models). */
  function points() { return emitters.flatMap((e) => e.list.map((q) => q.pos.clone())); }

  function dispose() {
    for (const e of emitters) { e.mesh.geometry.dispose(); e.mesh.material.dispose(); }
    group.removeFromParent();
  }
  return { group, update, prewarm, draw, points, dispose, count: emitters.length };
}
