// Interactive try-on viewer for P20 shop models (model.glb from tools/shop-renders; client-origin, private builds only).
// Framework-free: three.js modules are injected, so the website (ModelViewer.svelte), the launcher and the review demo
// (tools/shop-renders/page/viewer.html) share one implementation. Rotate (drag), zoom (wheel/pinch), auto-turn while idle,
// idle animation + the model's own M2 sequences (Stand/Walk/Run/Fly/MountSpecial/EmoteTalk) as glTF clips, and the M2
// particle emitters (extras.wowParticle) through the shared particle pass.
import { applyWowMaterials, boxOf, createParticles, frameCamera, pickIdle, renderHints, robustPoints, samplePoints, studioBackground, studioLights } from './wow-model-core.js';

export class ShopModelViewer {
  /**
   * @param {HTMLElement} container element that receives the canvas (sized by CSS)
   * @param {{ THREE: any, GLTFLoader: any, OrbitControls: any }} libs three.js namespace + addon classes
   * @param {{ autoRotate?: boolean, background?: number | null, reducedMotion?: boolean }} [opts]
   */
  constructor(container, libs, opts = {}) {
    const { THREE, OrbitControls } = libs;
    this.libs = libs;
    this.THREE = THREE;
    this.container = container;
    this.reducedMotion = opts.reducedMotion ?? (typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches);
    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: opts.background == null });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.15;
    if (opts.background != null) this.renderer.setClearColor(opts.background, 1);
    this.renderer.domElement.style.display = 'block';
    this.renderer.domElement.style.width = '100%';
    this.renderer.domElement.style.height = '100%';
    this.renderer.domElement.style.touchAction = 'none';
    container.appendChild(this.renderer.domElement);
    this.scene = new THREE.Scene();
    // same studio backdrop as the product renders (glows add onto it exactly like hero.webp); background: null = transparent
    if (opts.background === undefined) this.scene.background = studioBackground(THREE);
    this.camera = new THREE.PerspectiveCamera(30, 1, 0.01, 1000);
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.enablePan = false;
    this.controls.autoRotate = (opts.autoRotate ?? true) && !this.reducedMotion;
    this.controls.autoRotateSpeed = 0.8;
    this.controls.addEventListener('start', () => { this.controls.autoRotate = false; });
    this.clock = new THREE.Clock();
    this.mixer = null;
    this.clips = [];
    this.action = null;
    this._raf = 0;
    this._ro = typeof ResizeObserver === 'function' ? new ResizeObserver(() => this.resize()) : null;
    this._ro?.observe(container);
    this.resize();
    this._loop = this._loop.bind(this);
    this._raf = requestAnimationFrame(this._loop);
  }

  /** Load a model.glb; resolves with the clip names. Replaces any previous model. */
  async load(url) {
    const { THREE, GLTFLoader } = { THREE: this.THREE, GLTFLoader: this.libs.GLTFLoader };
    const gltf = await new GLTFLoader().loadAsync(url);
    this._clear();
    this.root = gltf.scene;
    const hints = renderHints(gltf);
    applyWowMaterials(THREE, this.root, hints);
    this.root.traverse((o) => { if (o.isMesh) o.frustumCulled = false; });
    this.scene.add(this.root);
    this.clips = gltf.animations || [];
    this.mixer = this.clips.length ? new THREE.AnimationMixer(this.root) : null;
    const idle = pickIdle(this.clips, 'Stand');
    if (idle) this.play(idle.name);
    this.mixer?.update(0);
    this.root.updateMatrixWorld(true);
    this.particles = hints.particleIntensity > 0 ? await createParticles(THREE, gltf, { seed: 7, alphaScale: hints.particleIntensity }) : null;
    if (this.particles) { this.scene.add(this.particles.group); this.particles.prewarm(2); }
    let points = robustPoints(samplePoints(THREE, this.root, 3000));
    if (!points.length && this.particles) points = robustPoints(this.particles.points());
    const box = boxOf(THREE, points);
    this.lights = studioLights(THREE, box);
    this.scene.add(this.lights);
    const target = frameCamera(THREE, this.camera, box, { azimuth: 38, elevation: 12, margin: 0.12, points });
    this.controls.target.copy(target);
    const d = this.camera.position.distanceTo(target);
    this.controls.minDistance = d * 0.35;
    this.controls.maxDistance = d * 2.5;
    this.controls.update();
    return this.clips.map((c) => c.name);
  }

  /** Cross-fade to a clip by name (e.g. "Run"); loops. */
  play(name) {
    if (!this.mixer) return false;
    const clip = this.clips.find((c) => c.name === name);
    if (!clip) return false;
    const next = this.mixer.clipAction(clip);
    next.reset().setLoop(this.THREE.LoopRepeat, Infinity).play();
    if (this.action && this.action !== next) this.action.crossFadeTo(next, 0.25, false);
    this.action = next;
    this.paused = false;
    return true;
  }

  setPaused(p) { this.paused = !!p; }

  resize() {
    const w = this.container.clientWidth || 1, h = this.container.clientHeight || 1;
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
  }

  _loop() {
    this._raf = requestAnimationFrame(this._loop);
    const dt = this.clock.getDelta();
    if (this.mixer && !this.paused && !this.reducedMotion) this.mixer.update(dt);
    if (this.particles && !this.reducedMotion) this.particles.update(Math.min(dt, 0.1));
    this.controls.update();
    this.particles?.draw(this.camera);
    this.renderer.render(this.scene, this.camera);
  }

  _clear() {
    if (this.root) {
      this.scene.remove(this.root);
      this.root.traverse((o) => {
        if (!o.isMesh) return;
        o.geometry?.dispose();
        for (const m of Array.isArray(o.material) ? o.material : [o.material]) { m.map?.dispose(); m.dispose(); }
      });
    }
    if (this.lights) this.scene.remove(this.lights);
    this.particles?.dispose();
    this.particles = null;
    this.mixer?.stopAllAction();
    this.root = null; this.mixer = null; this.action = null; this.clips = [];
  }

  dispose() {
    cancelAnimationFrame(this._raf);
    this._ro?.disconnect();
    this._clear();
    this.controls.dispose();
    this.renderer.dispose();
    this.renderer.domElement.remove();
  }
}
