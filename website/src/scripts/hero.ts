// Home hero (P18.2c): WAI-ARIA tabs for the three "game version" panels, each with a cinematic loop.
// Video policy: the poster image is the LCP and stays when the visitor prefers reduced motion or saves data; otherwise
// the active panel's loop is attached after load on screens ≥ 768 px (phones keep the poster: cellular data, and the
// poster stays the LCP) — VP9 WebM, 1280 px below 1100 px viewport width, H.264 MP4 fallback —
// fades in once playing, and pauses while the hero is off screen or the tab is hidden.
const root = document.querySelector<HTMLElement>('[data-hero]');
if (root) {
  const tabs = [...root.querySelectorAll<HTMLButtonElement>('[data-hero-tab]')];
  const conn = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection;
  const motionOk = !matchMedia('(prefers-reduced-motion: reduce)').matches && !conn?.saveData && matchMedia('(min-width: 768px)').matches;
  let visible = true;
  const media = (key: string) => root.querySelector<HTMLElement>(`[data-hero-media="${key}"]`);
  const videoOf = (key: string) => media(key)?.querySelector<HTMLVideoElement>('video') ?? null;

  // posters of the other panels load only when their tab is first opened (keeps the first poster the only early image)
  function poster(key: string) {
    const img = media(key)?.querySelector<HTMLImageElement>('img[data-src]');
    if (!img) return;
    img.srcset = img.dataset.srcset ?? '';
    img.src = img.dataset.src ?? '';
    img.removeAttribute('data-src');
  }
  function start(key: string) {
    poster(key);
    const v = videoOf(key);
    if (!v || !motionOk) return;
    if (!v.dataset.loaded) {
      const small = window.innerWidth < 1100;
      for (const [src, type] of [[small ? v.dataset.webmSm : v.dataset.webm, 'video/webm'], [v.dataset.mp4, 'video/mp4']] as const) {
        if (!src) continue;
        const s = document.createElement('source');
        s.src = src; s.type = type;
        v.append(s);
      }
      v.dataset.loaded = '1';
      v.addEventListener('playing', () => v.classList.add('is-playing'), { once: true });
      v.load();
    }
    if (visible && document.visibilityState === 'visible') v.play().catch(() => { /* autoplay refused: poster stays */ });
  }
  const stop = (key: string) => videoOf(key)?.pause();
  const active = () => tabs.find((t) => t.getAttribute('aria-selected') === 'true')?.dataset.heroTab ?? 'reborn';

  function select(tab: HTMLButtonElement, focus = false) {
    const prev = active();
    const key = tab.dataset.heroTab!;
    tabs.forEach((t) => {
      const on = t === tab;
      t.setAttribute('aria-selected', String(on));
      t.tabIndex = on ? 0 : -1;
      const panel = document.getElementById(t.getAttribute('aria-controls') ?? '');
      if (panel) panel.hidden = !on;
      media(t.dataset.heroTab!)?.classList.toggle('is-active', on);
    });
    if (prev !== key) stop(prev);
    start(key);
    if (focus) tab.focus();
  }
  tabs.forEach((t, i) => {
    t.addEventListener('click', () => select(t));
    t.addEventListener('keydown', (e) => {
      const d = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
      if (e.key === 'Home' || e.key === 'End') { e.preventDefault(); select(tabs[e.key === 'Home' ? 0 : tabs.length - 1], true); return; }
      if (!d) return;
      e.preventDefault();
      select(tabs[(i + d + tabs.length) % tabs.length], true);
    });
  });
  new IntersectionObserver(([e]) => { visible = e.isIntersecting; if (visible) start(active()); else stop(active()); }).observe(root);
  document.addEventListener('visibilitychange', () => (document.visibilityState === 'visible' ? start(active()) : stop(active())));
  if (document.readyState === 'complete') start(active());
  else window.addEventListener('load', () => start(active()), { once: true });
}

// Below-the-fold loops ([data-lazy-video]): sources are attached only when the block comes near the viewport, and only
// when motion is welcome; playback pauses off screen.
const lazyMotionOk = !matchMedia('(prefers-reduced-motion: reduce)').matches && !(navigator as Navigator & { connection?: { saveData?: boolean } }).connection?.saveData && matchMedia('(min-width: 768px)').matches;
if (lazyMotionOk && 'IntersectionObserver' in window) {
  const io = new IntersectionObserver((entries) => entries.forEach((e) => {
    const v = e.target as HTMLVideoElement;
    if (!e.isIntersecting) { v.pause(); return; }
    if (!v.dataset.loaded) {
      for (const [src, type] of [[v.dataset.webm, 'video/webm'], [v.dataset.mp4, 'video/mp4']] as const) {
        if (!src) continue;
        const s = document.createElement('source');
        s.src = src; s.type = type;
        v.append(s);
      }
      v.dataset.loaded = '1';
      v.addEventListener('playing', () => v.classList.add('is-playing'), { once: true });
      v.load();
    }
    v.play().catch(() => { /* poster stays */ });
  }), { rootMargin: '200px 0px' });
  document.querySelectorAll<HTMLVideoElement>('video[data-lazy-video]').forEach((v) => io.observe(v));
}
