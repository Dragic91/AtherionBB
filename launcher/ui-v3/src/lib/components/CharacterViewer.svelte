<script lang="ts">
  import { t } from "$lib/i18n";
  // Armory 3D view (docs/systems/ARMORY-3D.md). The shell builds the dressed character as a GLB from the player's
  // own client (src-tauri/src/model.rs, `http://bbmodel.localhost/look.glb?...`); nothing client-derived is bundled
  // or uploaded (D-032). three.js is imported on first use, so pages without a model never run it.
  import type * as THREE from "three";
  import type { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
  import type { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
  import { onMount, untrack } from "svelte";
  import * as engine from "$lib/engine";
  import type { ModelStatus } from "$lib/engine";
  import { app } from "$lib/app.svelte";
  import Icon from "$lib/components/Icon.svelte";
  import { art } from "$lib/art";
  import { addGlows, glowClock } from "$lib/enchant-glow";

  let { query, name }: { query: string | null; name: string } = $props();

  let host: HTMLDivElement;
  let canvas: HTMLCanvasElement;
  let st = $state<ModelStatus | null>(null);
  /** what the canvas shows: nothing yet, a GLB on its way, the model, or a failed build */
  let view = $state<"none" | "fetching" | "model" | "failed">("none");
  let failText = $state("");
  let destroyed = false;
  let pollTimer: ReturnType<typeof setTimeout> | undefined;

  // three.js objects (not reactive)
  let T: typeof THREE | undefined;
  let renderer: THREE.WebGLRenderer | undefined;
  let scene: THREE.Scene | undefined;
  let camera: THREE.PerspectiveCamera | undefined;
  let controls: OrbitControls | undefined;
  let loader: GLTFLoader | undefined;
  let model: THREE.Object3D | undefined;
  let home: { pos: THREE.Vector3; target: THREE.Vector3 } | undefined;
  let ro: ResizeObserver | undefined;
  let inflight = "";
  let shown = "";
  let failed = "";
  let abort: AbortController | undefined;
  // animation: the GLB carries one clip per animation (Stand first); the loop runs only while one plays
  let mixer: THREE.AnimationMixer | undefined;
  let clock: THREE.Clock | undefined;
  let actions = new Map<string, THREE.AnimationAction>();
  let raf = 0;
  let clips = $state<string[]>([]);
  // enchant glows (lib/enchant-glow.ts): animated while any weapon glows, frozen under prefers-reduced-motion
  const glow = glowClock();
  let glowing = false;
  let clip = $state("");
  let playing = $state(false);
  let spinning = $state(false);
  let full = $state(false);
  // lighting moods: hemisphere sky/ground, key, fill, rim (colour, intensity) and the reflection strength
  type Mood = { sky: number; ground: number; hemi: number; key: [number, number]; fill: [number, number]; rim: [number, number]; env: number; exposure: number };
  const MOODS: Record<string, Mood> = {
    studio: { sky: 0xdfe6ff, ground: 0x2a1d14, hemi: 0.9, key: [0xfff1e0, 2.0], fill: [0xbfd2ff, 0.7], rim: [0xffc98f, 1.3], env: 0.55, exposure: 1.05 },
    torch: { sky: 0xffd2a0, ground: 0x2a1408, hemi: 0.7, key: [0xffa860, 2.4], fill: [0x5a6aa0, 0.35], rim: [0xff7a2a, 1.8], env: 0.4, exposure: 1.0 },
    moon: { sky: 0x9fb4e0, ground: 0x0a0e18, hemi: 0.6, key: [0xb0c8ff, 1.7], fill: [0x304070, 0.5], rim: [0xd0e0ff, 2.0], env: 0.45, exposure: 1.0 },
    dramatic: { sky: 0xffffff, ground: 0x000000, hemi: 0.2, key: [0xfff1e0, 3.2], fill: [0x8090b0, 0.12], rim: [0xffffff, 2.6], env: 0.25, exposure: 1.1 },
  };
  const MOOD_LABELS = $derived<[string, string][]>([
    ["studio", t("viewer.lightStudio")],
    ["torch", t("viewer.lightTorch")],
    ["moon", t("viewer.lightMoon")],
    ["dramatic", t("viewer.lightDramatic")],
  ]);
  let mood = $state(readPref("bb:viewer-light", "studio"));
  let lights: { hemi: THREE.HemisphereLight; key: THREE.DirectionalLight; fill: THREE.DirectionalLight; rim: THREE.DirectionalLight } | undefined;
  function readPref(k: string, d: string): string {
    try {
      return localStorage.getItem(k) ?? d;
    } catch {
      return d;
    }
  }
  function applyMood() {
    const m = MOODS[mood] ?? MOODS.studio;
    if (!lights || !scene || !renderer) return;
    lights.hemi.color.setHex(m.sky);
    lights.hemi.groundColor.setHex(m.ground);
    lights.hemi.intensity = m.hemi;
    lights.key.color.setHex(m.key[0]);
    lights.key.intensity = m.key[1];
    lights.fill.color.setHex(m.fill[0]);
    lights.fill.intensity = m.fill[1];
    lights.rim.color.setHex(m.rim[0]);
    lights.rim.intensity = m.rim[1];
    scene.environmentIntensity = m.env;
    renderer.toneMappingExposure = m.exposure;
    render();
  }
  function setMood(k: string) {
    mood = MOODS[k] ? k : "studio";
    try {
      localStorage.setItem("bb:viewer-light", mood);
    } catch {
      /* storage blocked */
    }
    applyMood();
  }
  function setSpinning(on: boolean) {
    spinning = on;
    if (controls) controls.autoRotate = on;
    kick();
  }
  async function toggleFull() {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await host.requestFullscreen();
    } catch {
      /* fullscreen refused */
    }
  }
  // backdrops: the client's own loading screens from the local art cache (bbart, D-032), or the plain gradient
  const BACKDROPS = $derived<[string, string][]>([
    ["", t("viewer.plain")],
    ["ls-eastern-kingdoms", t("zone.easternKingdoms")],
    ["ls-snowgrave", "Snowgrave"],
    ["ls-molten-core", t("zone.moltenCore")],
    ["ls-blackwing-lair", t("zone.blackwingLair")],
    ["ls-blackrock-spire", t("zone.blackrockSpire")],
    ["ls-blackrock-depths", t("zone.blackrockDepths")],
    ["ls-zulgurub", t("zone.zulGurub")],
    ["ls-ahnqiraj", t("zone.ahnQiraj")],
    ["ls-gnomeregan", t("zone.gnomeregan")],
    ["ls-uldaman", t("zone.uldaman")],
    ["ls-deeprun-tram", t("zone.deeprunTram")],
  ]);
  let backdrop = $state(readBackdrop());
  let backdropFailed = $state(false);
  function readBackdrop(): string {
    try {
      return localStorage.getItem("bb:viewer-backdrop") ?? "";
    } catch {
      return "";
    }
  }
  function setBackdrop(key: string) {
    backdrop = key;
    backdropFailed = false;
    try {
      localStorage.setItem("bb:viewer-backdrop", key);
    } catch {
      /* storage blocked */
    }
  }
  const backdropUrl = $derived(backdrop && !backdropFailed ? art(backdrop) : "");
  const reduced = typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;

  async function poll(start = false) {
    clearTimeout(pollTimer);
    const s = await engine.modelStatus(start);
    if (destroyed) return;
    st = s;
    if (s.state === "loading") pollTimer = setTimeout(() => poll(), 1500);
  }

  onMount(() => {
    const onFull = () => {
      full = document.fullscreenElement === host;
      requestAnimationFrame(resize);
    };
    document.addEventListener("fullscreenchange", onFull);
    (async () => {
      const s = await engine.modelStatus(false);
      if (destroyed) return;
      st = s;
      if (s.state === "idle") void poll(true);
      else if (s.state === "loading") void poll();
    })();
    return () => {
      document.removeEventListener("fullscreenchange", onFull);
      dispose();
    };
  });

  // a new character, or the service became ready: fetch its look
  $effect(() => {
    const q = query;
    const s = st;
    untrack(() => {
      if (!q) {
        clearModel();
        return;
      }
      if (s?.baseUrl && (s.state === "ready" || s.state === "loading")) void show(q, s.baseUrl);
    });
  });

  async function init3d() {
    if (renderer) return;
    const [three, { GLTFLoader }, { OrbitControls }, { RoomEnvironment }] = await Promise.all([
      import("three"),
      import("three/examples/jsm/loaders/GLTFLoader.js"),
      import("three/examples/jsm/controls/OrbitControls.js"),
      import("three/examples/jsm/environments/RoomEnvironment.js"),
    ]);
    if (destroyed) return;
    T = three;
    renderer = new three.WebGLRenderer({ canvas, antialias: true, alpha: true, preserveDrawingBuffer: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.outputColorSpace = three.SRGBColorSpace;
    renderer.toneMapping = three.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.05;
    scene = new three.Scene();
    // soft studio reflections: metal parts (the client's reflection-map passes) shine instead of looking flat
    const pmrem = new three.PMREMGenerator(renderer);
    scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    scene.environmentIntensity = 0.55;
    pmrem.dispose();
    camera = new three.PerspectiveCamera(30, 1, 0.01, 100);
    // soft three-point light: warm key, cool fill, rim from behind, plus a dim sky/ground ambient
    const hemi = new three.HemisphereLight(0xdfe6ff, 0x2a1d14, 0.9);
    scene.add(hemi);
    const key = new three.DirectionalLight(0xfff1e0, 2.0);
    key.position.set(2.5, 3, 4);
    const fill = new three.DirectionalLight(0xbfd2ff, 0.7);
    fill.position.set(-3, 1.5, 2);
    const rim = new three.DirectionalLight(0xffc98f, 1.3);
    rim.position.set(0, 3, -4);
    scene.add(key, fill, rim);
    lights = { hemi, key, fill, rim };
    controls = new OrbitControls(camera, canvas);
    controls.enablePan = false;
    controls.minPolarAngle = 0.35;
    controls.maxPolarAngle = 1.95;
    controls.rotateSpeed = 0.7;
    controls.zoomSpeed = 0.8;
    controls.autoRotateSpeed = 1.6;
    controls.autoRotate = spinning;
    controls.addEventListener("change", render);
    controls.addEventListener("start", () => {
      if (spinning) setSpinning(false);
    });
    loader = new GLTFLoader();
    ro = new ResizeObserver(resize);
    ro.observe(host);
    resize();
    applyMood();
  }

  function resize() {
    if (!renderer || !camera) return;
    const w = Math.max(1, host.clientWidth);
    const h = Math.max(1, host.clientHeight);
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    // spark sprite size: drawing-buffer pixels per world unit at distance 1
    glow.px.value = (h * renderer.getPixelRatio()) / (2 * Math.tan((camera.fov * Math.PI) / 360));
    render();
  }

  function render() {
    if (renderer && scene && camera) renderer.render(scene, camera);
  }

  async function show(q: string, base: string) {
    if (q === inflight || (q === shown && view === "model") || q === failed) return;
    abort?.abort();
    const ac = new AbortController();
    abort = ac;
    inflight = q;
    view = "fetching";
    try {
      const res = await fetch(base + q, { signal: ac.signal });
      if (res.status === 503) {
        // the client is still opening: the next status poll asks again
        inflight = "";
        if (abort === ac) view = "none";
        return;
      }
      if (!res.ok) throw new Error((await res.text()) || `HTTP ${res.status}`);
      const buf = await res.arrayBuffer();
      await init3d();
      if (destroyed || abort !== ac || !loader || !scene) return;
      const gltf = await loader.parseAsync(buf, "");
      if (destroyed || abort !== ac) {
        disposeObject(gltf.scene);
        return;
      }
      clearModel();
      model = gltf.scene;
      scene.add(model);
      clock = new T!.Clock();
      setupAnimations(gltf.animations);
      frame();
      glowing = addGlows(T!, model, glow) > 0;
      if (glowing) {
        render();
        kick();
      }
      shown = q;
      view = "model";
    } catch (e) {
      if (ac.signal.aborted) return;
      failed = q;
      failText = e instanceof Error ? e.message : String(e);
      view = "failed";
    } finally {
      if (inflight === q) inflight = "";
    }
  }

  function setupAnimations(list: THREE.AnimationClip[]) {
    if (!T || !model) return;
    mixer = new T.AnimationMixer(model);
    actions = new Map(list.map((c) => [c.name, mixer!.clipAction(c)]));
    clips = list.map((c) => c.name);
    if (clips.length) selectClip(clips.includes("Stand") ? "Stand" : clips[0], !reduced);
  }

  function selectClip(name: string, play = true) {
    const next = actions.get(name);
    if (!next || !mixer) return;
    for (const [n, a] of actions) if (n !== name) a.stop();
    next.reset().play();
    clip = name;
    mixer.update(0);
    setPlaying(play);
    render();
  }

  function setPlaying(on: boolean) {
    playing = on && !!mixer;
    kick();
  }

  /** The render loop runs while an animation plays or a weapon glow shimmers (not under reduced motion). */
  const looping = () => playing || spinning || (glowing && !reduced);

  function kick() {
    cancelAnimationFrame(raf);
    clock?.getDelta();
    if (looping()) raf = requestAnimationFrame(tick);
  }

  function tick() {
    if (destroyed || !clock || !looping()) return;
    const dt = Math.min(clock.getDelta(), 0.1);
    if (playing && mixer) mixer.update(dt);
    if (glowing && !reduced) glow.time.value += dt;
    if (spinning) controls?.update(dt);
    render();
    raf = requestAnimationFrame(tick);
  }

  /** Fit the camera to the model (front view, a little above the waist) and limit the zoom around it. */
  function frame() {
    if (!T || !model || !camera || !controls) return;
    const box = new T.Box3().setFromObject(model);
    const size = box.getSize(new T.Vector3());
    const center = box.getCenter(new T.Vector3());
    const fit = (size.y / 2 / Math.tan(((camera.fov / 2) * Math.PI) / 180)) * 1.18 + size.z / 2;
    const target = new T.Vector3(center.x, center.y + size.y * 0.03, center.z);
    const pos = new T.Vector3(center.x + fit * 0.18, center.y + size.y * 0.08, center.z + fit);
    camera.near = fit / 100;
    camera.far = fit * 20;
    camera.updateProjectionMatrix();
    controls.minDistance = fit * 0.3;
    controls.maxDistance = fit * 1.7;
    home = { pos, target };
    resetView();
  }

  function resetView() {
    if (!home || !camera || !controls) return;
    camera.position.copy(home.pos);
    controls.target.copy(home.target);
    controls.update();
    render();
  }

  function disposeObject(o: THREE.Object3D) {
    o.traverse((n) => {
      const mesh = n as THREE.Mesh;
      if (!mesh.isMesh && !(n as THREE.Points).isPoints) return;
      // a glow shell draws the weapon's own geometry: the weapon mesh disposes it
      if (!n.userData.bbGlowShared) mesh.geometry?.dispose();
      for (const m of Array.isArray(mesh.material) ? mesh.material : [mesh.material]) {
        for (const v of Object.values(m)) if (v && typeof v === "object" && "isTexture" in v) (v as THREE.Texture).dispose();
        m.dispose();
      }
    });
  }

  function clearModel() {
    cancelAnimationFrame(raf);
    playing = false;
    mixer?.stopAllAction();
    mixer = undefined;
    glowing = false;
    actions = new Map();
    clips = [];
    clip = "";
    if (model) {
      scene?.remove(model);
      disposeObject(model);
      model = undefined;
      shown = "";
      render();
    }
    if (view === "model") view = "none";
  }

  function dispose() {
    destroyed = true;
    cancelAnimationFrame(raf);
    clearTimeout(pollTimer);
    abort?.abort();
    ro?.disconnect();
    if (model) disposeObject(model);
    controls?.dispose();
    renderer?.dispose();
    renderer?.forceContextLoss();
    renderer = undefined;
  }

  /** The current view as a PNG over the backdrop colours (local only: clipboard or a file the player saves). */
  async function snapshot(): Promise<Blob | null> {
    if (!renderer) return null;
    render();
    const out = document.createElement("canvas");
    out.width = canvas.width;
    out.height = canvas.height;
    const g = out.getContext("2d");
    if (!g) return null;
    const css = getComputedStyle(host);
    const grad = g.createRadialGradient(out.width / 2, out.height * 0.4, 0, out.width / 2, out.height * 0.4, Math.max(out.width, out.height) * 0.75);
    grad.addColorStop(0, css.getPropertyValue("--surface-2").trim() || "#2b2e36");
    grad.addColorStop(1, css.getPropertyValue("--bg").trim() || "#15171e");
    g.fillStyle = grad;
    g.fillRect(0, 0, out.width, out.height);
    const bg = host.querySelector<HTMLImageElement>("img.backdrop");
    if (bg && bg.complete && bg.naturalWidth > 0) {
      // object-fit: cover, like on screen
      const k = Math.max(out.width / bg.naturalWidth, out.height / bg.naturalHeight);
      const w = bg.naturalWidth * k;
      const h = bg.naturalHeight * k;
      g.drawImage(bg, (out.width - w) / 2, (out.height - h) / 2, w, h);
      g.fillStyle = "rgba(0, 0, 0, 0.35)";
      g.fillRect(0, 0, out.width, out.height);
    }
    g.drawImage(canvas, 0, 0);
    return new Promise((r) => out.toBlob(r, "image/png"));
  }

  function save(blob: Blob) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${name.toLowerCase().replace(/[^a-z0-9]+/g, "-") || "character"}-3d.png`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  }

  async function copyShot() {
    const blob = await snapshot();
    if (!blob) return;
    try {
      await navigator.clipboard.write([new ClipboardItem({ "image/png": blob })]);
      app.toast("success", t("viewer.copied"));
    } catch {
      save(blob);
    }
  }

  async function saveShot() {
    const blob = await snapshot();
    if (blob) save(blob);
  }

  const busy = $derived(view === "fetching" || (view === "none" && !!query && (st?.state === "loading" || st?.state === "idle" || st?.state === "ready")));
</script>

<div class="viewer" bind:this={host}>
  {#if backdropUrl && view === "model"}<img class="backdrop" src={backdropUrl} crossorigin="anonymous" alt="" onerror={() => (backdropFailed = true)} />{/if}
  <canvas bind:this={canvas} class:hidden={view !== "model"} aria-label={t("viewer.aria", { name })}></canvas>

  {#if view !== "model"}
    <div class="ph">
      <div class="msg" aria-live="polite">
        {#if !st}
          <span class="spin" aria-hidden="true"></span>
        {:else if st.state === "unavailable"}
          <Icon name="helm" size={22} />
          <b>{t("viewer.title")}</b>
          <span>{t("viewer.unavailableWeb")}</span>
        {:else if st.state === "noclient"}
          <Icon name="folder" size={22} />
          <b>{t("viewer.noClient")}</b>
          <span>{t("viewer.noClientHint")}</span>
        {:else if !query}
          <Icon name="helm" size={22} />
          <b>{t("viewer.noData")}</b>
        {:else if st.state === "error"}
          <Icon name="alert" size={22} />
          <b>{t("viewer.unavailable")}</b>
          <span class="small">{st.error}</span>
          <button class="btn sm grey" onclick={() => poll(true)}>{t("common.tryAgain")}</button>
        {:else if view === "failed"}
          <Icon name="alert" size={22} />
          <b>{t("viewer.failed")}</b>
          <span class="small">{failText}</span>
        {:else if busy}
          <span class="spin" aria-hidden="true"></span>
          {#if st.state === "ready" || view === "fetching"}
            <b>{t("viewer.dressing", { name })}</b>
          {:else}
            <b>{t("viewer.preparing")}</b>
            <span>{t("viewer.preparingHint")}</span>
          {/if}
        {/if}
      </div>
    </div>
  {/if}

  {#if view === "model"}
    <div class="tools">
      <select class="input sm bd" aria-label={t("viewer.backdrop")} value={backdrop} onchange={(e) => setBackdrop((e.currentTarget as HTMLSelectElement).value)}>
        {#each BACKDROPS as [k, l]}<option value={k}>{l}</option>{/each}
      </select>
      <select class="input sm bd" aria-label={t("viewer.lighting")} value={mood} onchange={(e) => setMood((e.currentTarget as HTMLSelectElement).value)}>
        {#each MOOD_LABELS as [k, l]}<option value={k}>{l}</option>{/each}
      </select>
      <button class="icon-btn" aria-pressed={spinning} onclick={() => setSpinning(!spinning)} title={t("viewer.turntable")} aria-label={t("viewer.turntable")}><Icon name="turntable" size={16} /></button>
      <button class="icon-btn" onclick={resetView} title={t("viewer.reset")} aria-label={t("viewer.reset")}><Icon name="undo" size={16} /></button>
      <button class="icon-btn" onclick={copyShot} title={t("viewer.copy")} aria-label={t("viewer.copy")}><Icon name="copy" size={16} /></button>
      <button class="icon-btn" onclick={saveShot} title={t("viewer.save")} aria-label={t("viewer.save")}><Icon name="download" size={16} /></button>
      <button class="icon-btn" onclick={toggleFull} title={full ? t("viewer.exitFullscreen") : t("viewer.fullscreen")} aria-label={full ? t("viewer.exitFullscreen") : t("viewer.fullscreen")}><Icon name={full ? "shrink" : "expand"} size={16} /></button>
    </div>
    {#if clips.length}
      <div class="anim">
        <button class="icon-btn" onclick={() => setPlaying(!playing)} title={playing ? t("play.pause") : t("play.play")} aria-label={playing ? t("viewer.pauseAnim") : t("viewer.playAnim")}><Icon name={playing ? "pause" : "play"} size={16} /></button>
        <select class="input sm" aria-label={t("viewer.animation")} value={clip} onchange={(e) => selectClip((e.currentTarget as HTMLSelectElement).value)}>
          {#each clips as c}<option value={c}>{c}</option>{/each}
        </select>
      </div>
    {/if}
    <div class="hint" aria-hidden="true">{t("viewer.hint")}</div>
  {/if}
</div>

<style>
  .viewer {
    position: relative;
    height: 100%;
    min-height: 320px;
    border-radius: var(--r-s);
    overflow: hidden;
    background:
      radial-gradient(ellipse 60% 18% at 50% 92%, rgba(0, 0, 0, 0.45), transparent 70%),
      radial-gradient(ellipse 85% 70% at 50% 40%, var(--surface-2), var(--bg) 78%);
    box-shadow: inset 0 0 0 1px var(--line);
  }
  .backdrop { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; filter: brightness(0.65) saturate(0.9); pointer-events: none; }
  .viewer:fullscreen { border-radius: 0; }
  .icon-btn[aria-pressed="true"] { color: var(--accent); background: var(--accent-tint); }
  .tools .bd { flex: 1 1 104px; max-width: 130px; min-width: 0; width: 118px; height: 28px; padding: 0 6px; font-size: 0.74rem; }
  canvas { position: relative; display: block; width: 100%; height: 100%; cursor: grab; touch-action: none; }
  canvas:active { cursor: grabbing; }
  canvas.hidden { position: absolute; visibility: hidden; }
  .ph { position: absolute; inset: 0; display: grid; place-items: center; padding: 20px; }
  .msg { position: relative; display: grid; justify-items: center; gap: 6px; max-width: 260px; text-align: center; color: var(--text-3); font-size: 0.86rem; line-height: 1.4; }
  .msg :global(svg) { color: var(--text-3); }
  .msg b { color: var(--text-2); font-weight: 600; font-size: 0.92rem; }
  .msg .small { font-size: 0.76rem; color: var(--text-4); overflow-wrap: anywhere; }
  .msg .btn { margin-top: 6px; }
  .spin { width: 22px; height: 22px; border-radius: 50%; border: 2px solid var(--line-2); border-top-color: var(--accent); animation: spin 0.9s linear infinite; }
  @keyframes spin { to { transform: rotate(360deg); } }
  @media (prefers-reduced-motion: reduce) { .spin { animation-duration: 2.4s; } }
  .tools { position: absolute; top: 8px; right: 8px; max-width: calc(100% - 16px); display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 2px; padding: 2px; border-radius: var(--r-s); background: color-mix(in srgb, var(--bg) 70%, transparent); }
  .anim { position: absolute; left: 8px; right: 8px; bottom: 28px; display: flex; align-items: center; gap: 4px; padding: 2px; border-radius: var(--r-s); background: color-mix(in srgb, var(--bg) 70%, transparent); }
  .anim select { flex: 1; min-width: 0; height: 28px; padding: 0 8px; font-size: 0.78rem; }
  .hint { position: absolute; left: 0; right: 0; bottom: 8px; text-align: center; font-size: 0.72rem; color: var(--text-4); pointer-events: none; }
</style>
