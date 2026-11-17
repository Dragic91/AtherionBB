// Weapon enchant glows in the 3D viewer (docs/systems/ARMORY-3D.md "Enchant glows"). The shell puts the glow of an
// enchanted (or self-glowing) weapon on its GLB node as `extras.bbGlow` (bb-model `glow.rs`); GLTFLoader copies node
// extras into `userData`. We do not run the client's M2 particle systems: each glowing weapon gets an additive
// fresnel shell over its own geometry plus a few sprite sparks, both driven by one shared time uniform.
import type * as THREE from "three";

/** What bb-model writes (`Glow` in glow.rs). */
export interface BbGlow {
  color: [number, number, number];
  intensity: number;
  kind: "glow" | "flame";
  source?: string;
}

function readGlow(v: unknown): BbGlow | null {
  const g = v as Partial<BbGlow> | undefined;
  if (!g || !Array.isArray(g.color) || g.color.length !== 3 || !g.color.every((c) => Number.isFinite(c))) return null;
  const intensity = Number.isFinite(g.intensity) ? Math.min(1.5, Math.max(0.3, g.intensity as number)) : 1;
  return { color: g.color.map((c) => Math.min(1, Math.max(0, c))) as BbGlow["color"], intensity, kind: g.kind === "flame" ? "flame" : "glow" };
}

/** Uniforms every glow material shares: seconds, and pixels per world unit at distance 1 (sprite size). */
export interface GlowClock {
  time: { value: number };
  px: { value: number };
}

export function glowClock(): GlowClock {
  return { time: { value: 1.3 }, px: { value: 600 } };
}

const SHELL_VERT = /* glsl */ `
uniform float uPush;
varying vec3 vN;
varying vec3 vV;
varying vec3 vP;
void main() {
  vec4 mv = modelViewMatrix * vec4(position + normal * uPush, 1.0);
  vN = normalize(normalMatrix * normal);
  vV = normalize(-mv.xyz);
  vP = position;
  gl_Position = projectionMatrix * mv;
}`;

const SHELL_FRAG = /* glsl */ `
uniform vec3 uColor;
uniform float uTime;
uniform float uIntensity;
uniform float uFlame;
uniform vec3 uAxis;
varying vec3 vN;
varying vec3 vV;
varying vec3 vP;
void main() {
  float rim = pow(1.0 - abs(dot(normalize(vN), normalize(vV))), 2.2);
  float along = dot(vP, uAxis);
  float speed = 0.9 + uFlame * 1.8;
  float band = 0.5 + 0.5 * sin(along * 6.2832 - uTime * speed);
  float ripple = 0.5 + 0.5 * sin(along * 17.0 + vP.x * 11.0 + vP.z * 7.0 + uTime * 2.3);
  float pulse = 0.88 + 0.12 * sin(uTime * 1.9);
  float a = (0.16 + rim * 0.95) * (0.55 + 0.45 * band * mix(1.0, ripple, 0.6)) * pulse * uIntensity;
  gl_FragColor = vec4(uColor * a, a * 0.3);
}`;

const SPARK_VERT = /* glsl */ `
uniform float uTime;
uniform float uPx;
uniform float uSize;
uniform float uPush;
uniform float uRise;
attribute vec3 aNormal;
attribute vec3 aSeed;
varying float vA;
void main() {
  float life = fract(uTime * (0.25 + aSeed.y * 0.45) + aSeed.x);
  vec4 w = modelMatrix * vec4(position + aNormal * uPush * (1.0 + life * 3.0), 1.0);
  w.y += uRise * life;
  w.x += sin(uTime * 2.1 + aSeed.z * 40.0) * uPush * life;
  w.z += cos(uTime * 1.7 + aSeed.z * 30.0) * uPush * life;
  vec4 mv = viewMatrix * w;
  gl_Position = projectionMatrix * mv;
  vA = sin(life * 3.14159);
  gl_PointSize = max(1.0, uSize * uPx / max(0.001, -mv.z) * (1.0 - 0.45 * life));
}`;

const SPARK_FRAG = /* glsl */ `
uniform vec3 uColor;
uniform float uIntensity;
varying float vA;
void main() {
  vec2 c = gl_PointCoord - 0.5;
  float d = dot(c, c) * 4.0;
  if (d > 1.0) discard;
  float a = (1.0 - d) * (1.0 - d) * vA * uIntensity;
  gl_FragColor = vec4(mix(uColor, vec3(1.0), 0.5 * (1.0 - d)) * a, a * 0.3);
}`;

function additive(T: typeof THREE, m: THREE.ShaderMaterial) {
  // colour adds onto whatever is behind (the model or the backdrop); a little alpha so a screenshot keeps it
  m.blending = T.CustomBlending;
  m.blendEquation = T.AddEquation;
  m.blendSrc = T.OneFactor;
  m.blendDst = T.OneFactor;
  m.blendSrcAlpha = T.OneFactor;
  m.blendDstAlpha = T.OneFactor;
  m.transparent = true;
  m.depthWrite = false;
  m.toneMapped = false;
  return m;
}

/** Adds the glow of every weapon node of `root` that carries `bbGlow`; returns how many weapons glow. */
export function addGlows(T: typeof THREE, root: THREE.Object3D, clock: GlowClock): number {
  const weapons: [THREE.Object3D, BbGlow][] = [];
  root.traverse((o) => {
    const g = readGlow((o.userData as { bbGlow?: unknown }).bbGlow);
    if (g) weapons.push([o, g]);
  });
  for (const [node, glow] of weapons) {
    const meshes: THREE.Mesh[] = [];
    node.traverse((o) => {
      if ((o as THREE.Mesh).isMesh && !o.userData.bbGlowFx) meshes.push(o as THREE.Mesh);
    });
    if (!meshes.length) continue;
    const box = new T.Box3();
    for (const m of meshes) {
      m.geometry.computeBoundingBox();
      if (m.geometry.boundingBox) box.union(m.geometry.boundingBox);
    }
    const size = box.getSize(new T.Vector3());
    const diag = Math.max(0.05, size.length());
    // the weapon's long axis, scaled so one shimmer band runs along the blade
    const axis = size.x >= size.y && size.x >= size.z ? new T.Vector3(1, 0, 0) : size.y >= size.z ? new T.Vector3(0, 1, 0) : new T.Vector3(0, 0, 1);
    axis.multiplyScalar(1.6 / Math.max(size.x, size.y, size.z, 0.05));
    const color = new T.Color(...glow.color);
    const flame = glow.kind === "flame" ? 1 : 0;
    const push = diag * 0.012;
    for (const m of meshes) {
      const shell = new T.Mesh(
        m.geometry,
        additive(
          T,
          new T.ShaderMaterial({
            vertexShader: SHELL_VERT,
            fragmentShader: SHELL_FRAG,
            uniforms: { uColor: { value: color }, uTime: clock.time, uIntensity: { value: glow.intensity }, uFlame: { value: flame }, uAxis: { value: axis }, uPush: { value: push } },
          }),
        ),
      );
      shell.userData.bbGlowFx = true;
      shell.userData.bbGlowShared = true; // geometry belongs to the weapon mesh
      shell.renderOrder = 10;
      m.add(shell);
    }
    // sparks on the largest sub-mesh, at random vertices
    const host = meshes.reduce((a, b) => (b.geometry.attributes.position.count > a.geometry.attributes.position.count ? b : a));
    const pos = host.geometry.attributes.position;
    const nor = host.geometry.attributes.normal;
    const n = Math.round((flame ? 46 : 30) * glow.intensity);
    const p = new Float32Array(n * 3);
    const nn = new Float32Array(n * 3);
    const seed = new Float32Array(n * 3);
    let r = 0x9e3779b9 ^ pos.count;
    const rand = () => ((r = (Math.imul(r ^ (r >>> 15), 0x2c1b3c6d) + 0x6d2b79f5) | 0), ((r >>> 0) % 100000) / 100000);
    for (let i = 0; i < n; i++) {
      const v = Math.floor(rand() * pos.count);
      p.set([pos.getX(v), pos.getY(v), pos.getZ(v)], i * 3);
      nn.set(nor ? [nor.getX(v), nor.getY(v), nor.getZ(v)] : [0, 1, 0], i * 3);
      seed.set([rand(), rand(), rand()], i * 3);
    }
    const geo = new T.BufferGeometry();
    geo.setAttribute("position", new T.BufferAttribute(p, 3));
    geo.setAttribute("aNormal", new T.BufferAttribute(nn, 3));
    geo.setAttribute("aSeed", new T.BufferAttribute(seed, 3));
    const sparks = new T.Points(
      geo,
      additive(
        T,
        new T.ShaderMaterial({
          vertexShader: SPARK_VERT,
          fragmentShader: SPARK_FRAG,
          uniforms: {
            uColor: { value: color },
            uTime: clock.time,
            uPx: clock.px,
            uIntensity: { value: glow.intensity },
            uSize: { value: diag * (flame ? 0.036 : 0.028) },
            uPush: { value: push * 1.5 },
            uRise: { value: diag * (flame ? 0.16 : 0.05) },
          },
        }),
      ),
    );
    sparks.userData.bbGlowFx = true;
    sparks.frustumCulled = false;
    sparks.renderOrder = 11;
    host.add(sparks);
  }
  return weapons.length;
}
