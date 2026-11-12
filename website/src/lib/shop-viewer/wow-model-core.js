// Shared rules for showing the P20 shop models (model.glb from tools/shop-renders) with three.js.
// Used by the interactive viewer (viewer.js / ModelViewer.svelte) AND by the headless renderer
// (tools/shop-renders/page/render.html), so the website preview and the product renders match.
// Framework-free and import-free: every function takes the THREE namespace as its first argument.
// This file is our code (may be in git); the .glb files it loads are client-origin (D-032) and never are.

/** WoW M2 blend modes (glTF material extras.wowBlend, set by tools/shop-renders/lib/gltf.mjs) -> three.js state. */
export function applyWowMaterials(THREE, root) {
  root.traverse((o) => {
    if (!o.isMesh) return;
    const mats = Array.isArray(o.material) ? o.material : [o.material];
    for (const m of mats) {
      const x = m.userData || {};
      const blend = x.wowBlend ?? 0;
      if (blend === 2) { m.transparent = true; m.depthWrite = false; }
      if (blend === 3 || blend === 4) {
        m.transparent = true; m.depthWrite = false; m.blending = THREE.AdditiveBlending;
      }
      if (blend === 5 || blend === 6) {
        m.transparent = true; m.depthWrite = false; m.blending = THREE.CustomBlending;
        m.blendSrc = THREE.DstColorFactor; m.blendDst = blend === 6 ? THREE.SrcColorFactor : THREE.ZeroFactor;
      }
      if ((x.wowFlags ?? 0) & 0x10) m.depthWrite = false;
      if (m.map) { m.map.anisotropy = 8; }
      if (typeof x.renderOrder === 'number') o.renderOrder = x.renderOrder;
      m.needsUpdate = true;
    }
  });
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
