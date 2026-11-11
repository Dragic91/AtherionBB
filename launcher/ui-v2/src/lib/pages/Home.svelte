<script lang="ts">
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { DevFeedEntry } from "$lib/engine";
  import { duration, inFuture, shortDate } from "$lib/format";
  import { onMount } from "svelte";
  import { fly, fade } from "svelte/transition";
  import Icon from "$lib/components/Icon.svelte";
  import NewsCard from "$lib/components/NewsCard.svelte";

  let feed = $state<DevFeedEntry[] | null>(null);
  let paused = $state(false);
  onMount(() => {
    void engine.devFeedGet().then((f) => (feed = f));
    const t = setInterval(() => {
      if (!paused && !app.reducedMotion && !app.freeze && app.slides.length) app.slideIndex = (app.slideIndex + 1) % app.slides.length;
    }, 9000);
    return () => clearInterval(t);
  });
  const slide = $derived(app.slides[app.slideIndex % Math.max(1, app.slides.length)]);
  const go = (d: number) => (app.slideIndex = (app.slideIndex + d + app.slides.length) % app.slides.length);
  const r = $derived(app.realm);
</script>

<div class="home">
  <section class="hero" aria-roledescription="carousel" aria-label="Featured" onpointerenter={() => (paused = true)} onpointerleave={() => (paused = false)}>
    {#if slide}
      {#key slide.id}
        <div class="copy" in:fly={{ y: 14, duration: app.reducedMotion ? 0 : 520, delay: 80 }} aria-live="polite">
          <div class="kicker"><span class="line"></span>{slide.kicker}</div>
          <h1 class="h-display">{slide.title}</h1>
          <p class="body">{slide.body}</p>
          <div class="cta">
            <button class="btn gold lg" onclick={() => app.go("news", slide.newsId)}>{slide.cta}<Icon name="chevRight" size={16} /></button>
            <button class="btn lg" onclick={() => app.go("patchnotes")}>Patch notes</button>
          </div>
        </div>
      {/key}
      <div class="nav">
        <button class="arrow" aria-label="Previous story" onclick={() => go(-1)}><Icon name="chevLeft" size={16} /></button>
        {#each app.slides as s, i}
          <button class="pip" class:on={i === app.slideIndex} aria-label={`Story ${i + 1}: ${s.title}`} aria-current={i === app.slideIndex} onclick={() => (app.slideIndex = i)}>
            {#if i === app.slideIndex && !app.reducedMotion && !app.freeze && !paused}<span class="fill"></span>{/if}
          </button>
        {/each}
        <button class="arrow" aria-label="Next story" onclick={() => go(1)}><Icon name="chevRight" size={16} /></button>
      </div>
    {/if}
  </section>

  <section class="block" aria-labelledby="latest">
    <div class="section-head">
      <h2 class="h-section" id="latest">Latest from Bronzebeard</h2>
      <div class="rule-flex"></div>
      <button class="more" onclick={() => app.go("news")}>View all news <Icon name="chevRight" size={14} /></button>
    </div>
    <div class="cards">
      {#if app.news}
        {#each app.news.slice(0, 3) as n (n.id)}
          <div in:fade={{ duration: 300 }}><NewsCard item={n} onopen={() => app.go("news", n.id)} /></div>
        {/each}
      {:else}
        {#each [0, 1, 2] as _}<div class="skel card-skel"></div>{/each}
      {/if}
    </div>
  </section>

  <div class="lower">
    <section class="block feed panel" aria-labelledby="devfeed">
      <div class="section-head">
        <h2 class="h-section" id="devfeed">Development feed</h2>
        <div class="rule-flex"></div>
      </div>
      <ul>
        {#if feed}
          {#each feed as f}
            <li>
              <button onclick={() => app.go("patchnotes")}>
                <time class="num">{shortDate(f.date)}</time>
                <span class="ft">{f.title}</span>
                <span class="ver mono">{f.version}</span>
                <Icon name="chevRight" size={14} />
              </button>
            </li>
          {/each}
        {:else}
          {#each [0, 1, 2, 3] as _}<li class="skel row-skel"></li>{/each}
        {/if}
      </ul>
    </section>

    <section class="block realm panel ornate" aria-labelledby="realmh">
      <div class="section-head">
        <h2 class="h-section" id="realmh">Realm</h2>
        <div class="rule-flex"></div>
      </div>
      {#if r}
        <div class="beacon" class:on={r.online === "online"} class:half={r.online === "login-only"}>
          <span class="flame" aria-hidden="true"></span>
          <div>
            <div class="rn">{r.name}</div>
            <div class="rs">{r.online === "online" ? "Online" : r.online === "login-only" ? "Login server only" : "Offline"}{r.source === "tcp-probe" ? " · ports 3724 / 8085" : ` · ${r.population} population`}</div>
          </div>
        </div>
        <dl>
          <div><dt>Players</dt><dd class="num">{r.source === "tcp-probe" ? "—" : r.playersOnline}</dd></div>
          <div><dt>Uptime</dt><dd class="num">{r.online === "offline" || r.source === "tcp-probe" ? "—" : duration(r.uptimeSec)}</dd></div>
          <div><dt>Latency</dt><dd class="num">{r.latencyMs != null ? `${r.latencyMs} ms` : "—"}</dd></div>
          <div><dt>Endpoint</dt><dd>{r.endpoint.id.toUpperCase()}</dd></div>
        </dl>
        <div class="dbc" class:bad={!r.dbcMatch}><Icon name={r.dbcMatch ? "shield" : "alert"} size={14} />{r.source === "tcp-probe" ? "Players, uptime and the data check arrive with the realm API (P16.5)" : r.dbcMatch ? "Client and server data match" : "Client and server data differ"}</div>
        {#if app.maintenance}
          <div class="maint"><Icon name="clock" size={14} />Maintenance in {inFuture(app.maintenance.startsAt, app.now)}</div>
        {/if}
      {:else}
        <div class="skel h120"></div>
      {/if}
    </section>
  </div>
</div>

<style>
  .home { display: grid; gap: 26px; padding: 0 32px 30px; }
  .hero { position: relative; min-height: clamp(270px, 42vh, 380px); display: flex; flex-direction: column; justify-content: flex-end; padding: 26px 0 6px; }
  .copy { position: relative; max-width: 560px; }
  .copy::before { content: ""; position: absolute; inset: -60px -120px -50px -80px; z-index: -1; background: radial-gradient(closest-side, rgba(6, 4, 3, 0.55), transparent); pointer-events: none; }
  .cta .btn:not(.gold) { background: rgba(10, 8, 6, 0.62); backdrop-filter: blur(6px); }
  .kicker { display: flex; align-items: center; gap: 12px; font-size: 0.74rem; font-weight: 700; letter-spacing: 0.26em; text-transform: uppercase; color: var(--gold-200); }
  .kicker .line { width: 34px; height: 1px; background: linear-gradient(90deg, transparent, var(--gold-300)); }
  h1 { margin: 10px 0 10px; font-size: clamp(2.3rem, 4.2vw, 3.5rem); }
  .body { margin: 0 0 20px; max-width: 470px; font-family: var(--f-serif); font-style: italic; font-weight: 500; font-size: 1.28rem; line-height: 1.45; color: #e9dcc6; text-shadow: 0 2px 10px rgba(0, 0, 0, 0.9); }
  .cta { display: flex; gap: 10px; flex-wrap: wrap; }
  .nav { display: flex; align-items: center; gap: 8px; margin-top: 22px; }
  .arrow { display: grid; place-items: center; width: 28px; height: 28px; border-radius: 50%; border: 1px solid var(--line); background: rgba(0, 0, 0, 0.35); color: var(--gold-100); }
  .arrow:hover { border-color: var(--gold-300); }
  .pip { position: relative; width: 34px; height: 4px; padding: 0; border: 0; border-radius: 2px; background: rgba(255, 230, 190, 0.22); overflow: hidden; }
  .pip.on { background: rgba(255, 230, 190, 0.35); }
  .pip.on:not(:has(.fill)) { background: var(--gold-300); }
  .pip::before { content: ""; position: absolute; inset: -8px -2px; }
  .fill { position: absolute; inset: 0; background: var(--metal-gold); transform-origin: left; animation: fillbar 9s linear forwards; }
  @keyframes fillbar { from { transform: scaleX(0); } to { transform: scaleX(1); } }
  .more { display: inline-flex; align-items: center; gap: 4px; border: 0; background: none; color: var(--gold-200); font-size: 0.8rem; font-weight: 600; white-space: nowrap; }
  .more:hover { color: var(--gold-50); }
  .cards { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }
  .card-skel { height: 214px; border-radius: var(--radius-l); }
  .lower { display: grid; grid-template-columns: minmax(0, 1.5fr) minmax(250px, 1fr); gap: 16px; }
  .feed, .realm { padding: 16px 18px; }
  .feed ul { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: minmax(0, 1fr); }
  .feed li { min-width: 0; }
  .feed li + li { border-top: 1px solid var(--line-cold); }
  .feed li button { display: flex; align-items: center; gap: 14px; width: 100%; padding: 10px 4px; border: 0; background: none; text-align: left; color: var(--text-2); font-size: 0.86rem; }
  .feed li button:hover { color: var(--gold-50); }
  .feed time { width: 46px; flex: none; font-size: 0.74rem; color: var(--text-3); }
  .ft { flex: 1; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; color: var(--text); }
  .ver { color: var(--gold-300); font-size: 0.72rem; }
  .row-skel { height: 22px; margin: 10px 0; }
  .beacon { display: flex; align-items: center; gap: 14px; }
  .flame { width: 34px; height: 34px; border-radius: 50%; flex: none; background: radial-gradient(circle at 50% 60%, #555 0%, #222 60%); border: 1px solid var(--line); }
  .beacon.on .flame { background: radial-gradient(circle at 50% 60%, #fff3c4 0%, #ffb257 30%, #e8632a 60%, rgba(120, 40, 10, 0.4) 100%); box-shadow: 0 0 24px rgba(255, 140, 60, 0.75); animation: flick 2.2s ease-in-out infinite; }
  .beacon.half .flame { background: radial-gradient(circle, #f0c04f, #7a5a10); }
  @keyframes flick { 50% { box-shadow: 0 0 34px rgba(255, 150, 60, 0.95); transform: scale(1.04); } }
  .rn { font-family: var(--f-display); font-weight: 700; color: var(--gold-50); font-size: 0.95rem; }
  .rs { font-size: 0.78rem; color: var(--text-2); }
  dl { display: grid; grid-template-columns: 1fr 1fr; gap: 10px 14px; margin: 14px 0 12px; }
  dt { font-size: 0.64rem; font-weight: 750; letter-spacing: 0.16em; text-transform: uppercase; color: var(--text-3); }
  dd { margin: 0; font-size: 0.96rem; color: var(--text); font-weight: 600; }
  .dbc, .maint { display: flex; align-items: center; gap: 7px; font-size: 0.76rem; color: #bfe8c6; }
  .dbc.bad { color: var(--warn); }
  .maint { color: #f6d68c; margin-top: 6px; }
  @container page (max-width: 760px) {
    .home { padding: 0 24px 26px; }
  }
  @container page (max-width: 640px) {
    .cards { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .cards > :nth-child(3) { display: none; }
    .lower { grid-template-columns: 1fr; }
  }
</style>
