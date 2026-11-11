<script lang="ts">
  // Full-bleed cinematic world: graded photo (crossfades per page/slide) → drifting fog → light
  // shafts → ember video (home) → particle canvas (embers rise, snow falls) → vignette + grain.
  // Pointer parallax moves each layer a different distance. Everything pauses when the window is
  // hidden and collapses to a still image under reduced motion.
  import { onMount } from "svelte";

  let { art, reduced = false, video = false, frozen = false }: { art: string; reduced?: boolean; video?: boolean; frozen?: boolean } = $props();

  // two stacked image slots for a soft crossfade
  let slots = $state<{ key: string; id: number }[]>([]);
  let counter = 0;
  $effect(() => {
    const key = art;
    if (slots.at(-1)?.key === key) return;
    const next = [...slots, { key, id: ++counter }];
    slots = next.slice(-2);
  });

  let px = $state(0);
  let py = $state(0);
  let canvas: HTMLCanvasElement | undefined = $state();

  function onPointer(e: PointerEvent) {
    if (reduced) return;
    px = (e.clientX / window.innerWidth - 0.5) * 2;
    py = (e.clientY / window.innerHeight - 0.5) * 2;
  }

  onMount(() => {
    window.addEventListener("pointermove", onPointer, { passive: true });
    let raf = 0;
    let running = true;
    const ctx = canvas?.getContext("2d");
    type P = { x: number; y: number; vx: number; vy: number; r: number; life: number; max: number; kind: 0 | 1; tw: number };
    let parts: P[] = [];
    let w = 0;
    let h = 0;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const resize = () => {
      if (!canvas) return;
      w = canvas.clientWidth;
      h = canvas.clientHeight;
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      ctx?.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    const spawn = (kind: 0 | 1, initial = false): P => {
      if (kind === 0) {
        // ember: rises from the lower third, drifts right, flickers
        return { x: Math.random() * w, y: initial ? h * (0.3 + Math.random() * 0.7) : h + 10, vx: 0.15 + Math.random() * 0.35, vy: -(0.35 + Math.random() * 0.8), r: 0.7 + Math.random() * 1.8, life: 0, max: 280 + Math.random() * 380, kind, tw: Math.random() * 6 };
      }
      // snow: falls from the top, slow sway
      return { x: Math.random() * w, y: initial ? Math.random() * h : -8, vx: -0.1 + Math.random() * 0.25, vy: 0.25 + Math.random() * 0.55, r: 0.6 + Math.random() * 1.6, life: 0, max: 900, kind, tw: Math.random() * 6 };
    };
    const seed = () => {
      parts = [];
      const n = Math.round(Math.min(90, (w * h) / 16000));
      for (let i = 0; i < n; i++) parts.push(spawn(i % 3 === 0 ? 0 : 1, true));
    };
    const draw = () => {
      if (!ctx || !running) return;
      ctx.clearRect(0, 0, w, h);
      const ox = px * 6;
      const oy = py * 4;
      for (let i = 0; i < parts.length; i++) {
        const p = parts[i];
        p.life++;
        p.tw += 0.05;
        p.x += p.vx + (p.kind === 1 ? Math.sin(p.tw) * 0.25 : Math.sin(p.tw * 0.7) * 0.18);
        p.y += p.vy;
        const t = p.life / p.max;
        if (p.y < -12 || p.y > h + 12 || p.x > w + 12 || p.x < -12 || t >= 1) {
          parts[i] = spawn(p.kind);
          continue;
        }
        const x = p.x + ox * (p.r / 2);
        const y = p.y + oy * (p.r / 2);
        if (p.kind === 0) {
          const a = Math.sin(Math.PI * t) * (0.55 + 0.45 * Math.sin(p.tw * 3));
          const g = ctx.createRadialGradient(x, y, 0, x, y, p.r * 4);
          g.addColorStop(0, `rgba(255,214,150,${a})`);
          g.addColorStop(0.3, `rgba(255,140,60,${a * 0.7})`);
          g.addColorStop(1, "rgba(255,90,30,0)");
          ctx.fillStyle = g;
          ctx.beginPath();
          ctx.arc(x, y, p.r * 4, 0, Math.PI * 2);
          ctx.fill();
        } else {
          ctx.fillStyle = `rgba(235,242,248,${0.35 + 0.25 * Math.sin(p.tw)})`;
          ctx.beginPath();
          ctx.arc(x, y, p.r, 0, Math.PI * 2);
          ctx.fill();
        }
      }
      raf = requestAnimationFrame(draw);
    };
    const start = () => {
      cancelAnimationFrame(raf);
      running = !reduced && !frozen && !document.hidden;
      if (running) raf = requestAnimationFrame(draw);
      else if (ctx && frozen && !reduced) {
        // a single still frame so screenshots show the particle layer
        running = true;
        for (let k = 0; k < 2; k++) draw();
        cancelAnimationFrame(raf);
        running = false;
      } else ctx?.clearRect(0, 0, w, h);
    };
    resize();
    seed();
    start();
    const ro = new ResizeObserver(() => {
      resize();
      seed();
      if (!running) start();
    });
    if (canvas) ro.observe(canvas);
    const vis = () => start();
    document.addEventListener("visibilitychange", vis);
    return () => {
      running = false;
      cancelAnimationFrame(raf);
      ro.disconnect();
      document.removeEventListener("visibilitychange", vis);
      window.removeEventListener("pointermove", onPointer);
    };
  });
</script>

<div class="backdrop" class:reduced aria-hidden="true" style:--px={px} style:--py={py}>
  <div class="layer photo">
    {#each slots as s (s.id)}
      <img class="art" src={`/img/${s.key}.webp`} alt="" decoding="async" fetchpriority="high" />
    {/each}
  </div>
  <div class="layer grade"></div>
  <div class="layer deepen"></div>
  <div class="layer sun"></div>
  <div class="layer shafts"></div>
  <div class="layer fog f1"></div>
  <div class="layer fog f2"></div>
  {#if video && !reduced}
    <video class="layer embers" src="/video/embers.webm" poster="/video/embers-poster.webp" autoplay={!frozen} muted loop playsinline preload="metadata"></video>
  {/if}
  <canvas class="layer particles" bind:this={canvas}></canvas>
  <div class="layer vignette"></div>
  <div class="layer grain"></div>
</div>

<style>
  .backdrop { position: fixed; inset: 0; z-index: 0; overflow: hidden; background: #07080a; pointer-events: none; }
  .layer { position: absolute; inset: 0; }
  .photo { inset: -3%; transform: translate3d(calc(var(--px) * -14px), calc(var(--py) * -9px), 0) scale(1.02); transition: transform 1.2s var(--ease); will-change: transform; }
  .art {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
    object-position: 60% 40%;
    filter: saturate(1.05) contrast(1.12) brightness(0.78) sepia(0.1);
    animation: artIn 1.4s var(--ease) both, kenburns 60s ease-in-out infinite alternate;
  }
  @keyframes artIn { from { opacity: 0; transform: scale(1.04); } to { opacity: 1; transform: scale(1); } }
  @keyframes kenburns { from { scale: 1; } to { scale: 1.07; } }
  /* cinematic split-tone: cold teal shadows + amber highlights */
  .grade {
    background:
      linear-gradient(180deg, rgba(255, 160, 70, 0.16) 0%, rgba(0, 0, 0, 0) 45%, rgba(18, 40, 54, 0.35) 100%);
    mix-blend-mode: soft-light;
  }
  .deepen { background: linear-gradient(180deg, rgba(40, 22, 10, 0.5) 0%, rgba(60, 30, 10, 0.06) 45%, rgba(8, 12, 16, 0.42) 100%); mix-blend-mode: multiply; }
  /* low sun behind the peaks: warm bloom that breathes slowly */
  .sun { background: radial-gradient(42% 38% at 70% 44%, rgba(255, 176, 96, 0.38), rgba(255, 120, 50, 0.12) 55%, transparent 76%); mix-blend-mode: screen; transform: translate3d(calc(var(--px) * -10px), calc(var(--py) * -6px), 0); animation: sun 9s ease-in-out infinite alternate; }
  @keyframes sun { from { opacity: 0.75; } to { opacity: 1; } }
  .shafts {
    transform: translate3d(calc(var(--px) * -24px), 0, 0);
    background:
      linear-gradient(112deg, transparent 38%, rgba(255, 200, 130, 0.07) 44%, transparent 52%),
      linear-gradient(104deg, transparent 52%, rgba(255, 210, 150, 0.055) 57%, transparent 63%),
      linear-gradient(118deg, transparent 63%, rgba(255, 190, 120, 0.05) 67%, transparent 72%);
    mix-blend-mode: screen;
    animation: shafts 14s ease-in-out infinite alternate;
  }
  @keyframes shafts { from { opacity: 0.55; } to { opacity: 1; } }
  .fog {
    inset: auto -20% -10% -20%;
    height: 55%;
    background:
      radial-gradient(40% 50% at 20% 70%, rgba(200, 215, 225, 0.12), transparent 70%),
      radial-gradient(35% 45% at 60% 80%, rgba(220, 200, 180, 0.1), transparent 70%),
      radial-gradient(30% 40% at 90% 65%, rgba(200, 215, 225, 0.09), transparent 70%);
    filter: blur(10px);
  }
  .f1 { animation: drift 46s linear infinite alternate; transform: translate3d(calc(var(--px) * -30px), 0, 0); }
  .f2 { animation: drift 64s linear infinite alternate-reverse; opacity: 0.7; bottom: 20%; }
  @keyframes drift { from { translate: -6% 0; } to { translate: 6% 0; } }
  .embers { width: 100%; height: 100%; object-fit: cover; mix-blend-mode: screen; opacity: 0.32; mask-image: linear-gradient(0deg, #000 0%, #000 30%, transparent 75%); }
  .particles { width: 100%; height: 100%; }
  .vignette {
    background:
      radial-gradient(130% 100% at 58% 38%, transparent 48%, rgba(3, 3, 4, 0.7) 100%),
      linear-gradient(90deg, rgba(4, 4, 5, 0.62) 0%, rgba(4, 4, 5, 0.1) 32%, transparent 60%, rgba(4, 4, 5, 0.4) 100%),
      linear-gradient(0deg, rgba(4, 4, 5, 0.85) 0%, rgba(4, 4, 5, 0.2) 38%, transparent 60%),
      linear-gradient(180deg, rgba(4, 4, 5, 0.65) 0%, transparent 16%);
  }
  .grain { background-image: url("/img/grain.svg"); opacity: 0.09; mix-blend-mode: overlay; }
  .reduced .art { animation: artIn 150ms linear both; }
  .reduced .shafts, .reduced .fog, .reduced .sun { animation: none; }
</style>
