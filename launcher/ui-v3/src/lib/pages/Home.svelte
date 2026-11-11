<script lang="ts">
  // Launcher home (Battle.net "Home" layout): key-art carousel with the game logo, headline, body and a blue CTA;
  // story cards overlapping its lower edge (the active one shows the auto-advance progress); then rows of news,
  // the development feed and realm status.
  import { art, artFallback } from "$lib/art";
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { DevFeedEntry } from "$lib/engine";
  import { duration, inFuture, shortDate } from "$lib/format";
  import { onMount } from "svelte";
  import { fade } from "svelte/transition";
  import Icon from "$lib/components/Icon.svelte";
  import Logo from "$lib/components/Logo.svelte";
  import NewsCard from "$lib/components/NewsCard.svelte";

  const ADVANCE_MS = 9000;
  let feed = $state<DevFeedEntry[] | null>(null);
  let paused = $state(false);
  let hover = $state(false);
  let newsPage = $state(0);
  onMount(() => {
    void engine.devFeedGet().then((f) => (feed = f));
    const t = setInterval(() => {
      if (!paused && !hover && !app.reducedMotion && !app.freeze && app.slides.length) app.slideIndex = (app.slideIndex + 1) % app.slides.length;
    }, ADVANCE_MS);
    return () => clearInterval(t);
  });
  const slide = $derived(app.slides[app.slideIndex % Math.max(1, app.slides.length)]);
  const go = (d: number) => (app.slideIndex = (app.slideIndex + d + app.slides.length) % app.slides.length);
  const r = $derived(app.realm);
  const running = $derived(!paused && !hover && !app.reducedMotion && !app.freeze);
  const PER = 4;
  const newsPages = $derived(Math.max(1, Math.ceil((app.news?.length ?? 0) / PER)));
  const playLabel = $derived(app.engine?.play === "Ready" ? "Play Now" : app.engine?.play === "UpdateAvailable" ? "Update Now" : app.engine?.play === "NoProfile" ? "Install Now" : "Open Game");
</script>

<div class="home">
  <section class="hero" aria-roledescription="carousel" aria-label="Featured" onpointerenter={() => (hover = true)} onpointerleave={() => (hover = false)}>
    <div class="stage">
      {#if slide}
        {#key slide.id}
          <img class="art" src={art(slide.image)} use:artFallback alt="" in:fade={{ duration: app.reducedMotion ? 0 : 300 }} />
        {/key}
        <div class="shade" aria-hidden="true"></div>
        <div class="copy" aria-live="polite">
          <Logo variant="lockup" size={58} />
          <h1>{slide.title}</h1>
          <p>{slide.body}</p>
          <div class="cta">
            <button class="btn primary lg" onclick={() => app.go("game")}>{playLabel}</button>
            <button class="btn lg ghosted" onclick={() => app.go("news", slide.newsId)}>{slide.cta}</button>
          </div>
        </div>
        <button class="arrow l" aria-label="Previous story" onclick={() => go(-1)}><Icon name="chevLeft" size={18} /></button>
        <button class="arrow r" aria-label="Next story" onclick={() => go(1)}><Icon name="chevRight" size={18} /></button>
        <button class="pause" aria-label={paused ? "Play slideshow" : "Pause slideshow"} aria-pressed={paused} onclick={() => (paused = !paused)}><Icon name={paused ? "play" : "pause"} size={13} stroke={2.4} /></button>
      {:else}
        <div class="skel stage-skel"></div>
      {/if}
    </div>
    <div class="stories" role="tablist" aria-label="Stories">
      {#each app.slides as s, i (s.id)}
        <button class="story" role="tab" aria-selected={i === app.slideIndex} class:on={i === app.slideIndex} onclick={() => (app.slideIndex = i)}>
          <span class="s-img"><img src={art(s.image, true)} use:artFallback alt="" loading="lazy" /></span>
          <span class="s-bar" aria-hidden="true">{#if i === app.slideIndex}<span class="s-fill" class:run={running}></span>{/if}</span>
          <span class="s-txt">
            <span class="s-k"><Logo variant="mark" size={14} />{s.kicker}</span>
            <span class="s-t">{s.title}</span>
          </span>
        </button>
      {/each}
    </div>
  </section>

  <section class="row" aria-labelledby="latest">
    <div class="row-head">
      <h2 id="latest">Latest news</h2>
      <span class="grow"></span>
      <button class="btn sm" onclick={() => app.go("news")}>All news</button>
      <button class="pg" aria-label="Previous news" disabled={newsPage === 0} onclick={() => newsPage--}><Icon name="arrowLeft" size={18} /></button>
      <button class="pg" aria-label="Next news" disabled={newsPage >= newsPages - 1} onclick={() => newsPage++}><Icon name="arrowRight" size={18} /></button>
    </div>
    <div class="cards">
      {#if app.news}
        {#each app.news.slice(newsPage * PER, newsPage * PER + PER) as n (n.id)}
          <NewsCard item={n} onopen={() => app.go("news", n.id)} />
        {/each}
      {:else}
        {#each [0, 1, 2, 3] as _}<div class="skel card-skel"></div>{/each}
      {/if}
    </div>
  </section>

  <div class="lower">
    <section class="box" aria-labelledby="devfeed">
      <div class="box-head"><h2 id="devfeed">Development feed</h2><button class="btn sm" onclick={() => app.go("patchnotes")}>Patch notes</button></div>
      <ul>
        {#if feed}
          {#each feed as f}
            <li>
              <button onclick={() => app.go("patchnotes")}>
                <time class="num">{shortDate(f.date)}</time>
                <span class="ft">{f.title}</span>
                <span class="ver num">{f.version}</span>
              </button>
            </li>
          {/each}
        {:else}
          {#each [0, 1, 2, 3] as _}<li class="skel row-skel"></li>{/each}
        {/if}
      </ul>
    </section>

    <section class="box" aria-labelledby="realmh">
      <div class="box-head"><h2 id="realmh">Realm status</h2></div>
      {#if r}
        <div class="realm-name">
          <span class="dot" class:ok={r.online === "online"} class:warn={r.online === "login-only"} class:err={r.online === "offline"}></span>
          <span><b>{r.name}</b><span class="rs">{r.online === "online" ? "Online" : r.online === "login-only" ? "Login server only" : "Offline"}{r.source === "tcp-probe" ? " · ports 3724 / 8085" : ` · ${r.population} population`}</span></span>
        </div>
        <dl>
          <div><dt>Players</dt><dd class="num">{r.source === "tcp-probe" ? "—" : r.playersOnline}</dd></div>
          <div><dt>Uptime</dt><dd class="num">{r.online === "offline" || r.source === "tcp-probe" ? "—" : duration(r.uptimeSec)}</dd></div>
          <div><dt>Latency</dt><dd class="num">{r.latencyMs != null ? `${r.latencyMs} ms` : "—"}</dd></div>
          <div><dt>Endpoint</dt><dd>{r.endpoint.id.toUpperCase()}</dd></div>
        </dl>
        <div class="note" class:bad={!r.dbcMatch}><Icon name={r.dbcMatch ? "shield" : "alert"} size={15} />{r.source === "tcp-probe" ? "Players and uptime need the realm API (not reachable: only the ports were checked)" : r.dbcMatch ? "Client and server data match" : "Client and server data differ — update"}</div>
        {#if app.maintenance}
          <div class="note warn"><Icon name="clock" size={15} />Maintenance in {inFuture(app.maintenance.startsAt, app.now)}</div>
        {/if}
      {:else}
        <div class="skel h120"></div>
      {/if}
    </section>
  </div>
</div>

<style>
  .home { display: grid; gap: 28px; padding: 0 8px 28px 0; }
  /* carousel */
  .hero { position: relative; }
  .stage { position: relative; height: clamp(300px, 46vh, 430px); border-radius: var(--r-s); overflow: hidden; background: var(--ink-0); }
  .stage-skel { position: absolute; inset: 0; }
  .art { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; object-position: 70% 28%; }
  .shade { position: absolute; inset: 0; background: linear-gradient(90deg, color-mix(in srgb, var(--scrim) 94%, transparent) 0%, color-mix(in srgb, var(--scrim) 86%, transparent) 30%, color-mix(in srgb, var(--scrim) 25%, transparent) 58%, color-mix(in srgb, var(--scrim) 0%, transparent) 75%); }
  .copy { position: absolute; left: 0; top: 0; bottom: 0; width: min(44%, 460px); display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; padding: 0 28px 34px 56px; }
  h1 { margin: 22px 0 6px; font-size: 1.75rem; font-weight: 800; line-height: 1.12; color: #fff; }
  .copy p { margin: 0 0 18px; color: var(--text-2); font-size: 1.05rem; line-height: 1.45; display: -webkit-box; -webkit-line-clamp: 3; line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
  .cta { display: flex; gap: 10px; flex-wrap: wrap; justify-content: center; }
  .ghosted { border-color: rgba(255, 255, 255, 0.35); background: color-mix(in srgb, var(--scrim) 40%, transparent); }
  .arrow { position: absolute; top: 50%; transform: translateY(-50%); display: grid; place-items: center; width: 28px; height: 62px; padding: 0; border: 1px solid rgba(255, 255, 255, 0.55); border-radius: var(--r-s); background: color-mix(in srgb, var(--scrim) 55%, transparent); color: #fff; }
  .arrow:hover { background: color-mix(in srgb, var(--scrim) 80%, transparent); border-color: #fff; }
  .arrow.l { left: 20px; }
  .arrow.r { right: 20px; }
  .pause { position: absolute; left: 6px; bottom: 6px; display: grid; place-items: center; width: 24px; height: 24px; padding: 0; border: 1px solid rgba(255, 255, 255, 0.4); border-radius: var(--r-xs); background: color-mix(in srgb, var(--scrim) 60%, transparent); color: #fff; }
  .pause:hover { border-color: #fff; }
  /* story cards overlap the carousel's lower edge */
  .stories { position: relative; display: grid; grid-template-columns: repeat(4, minmax(0, 186px)); gap: 14px; margin: -26px 0 0 14%; }
  .story { display: flex; flex-direction: column; padding: 0; border: 0; border-radius: var(--r-xs); overflow: hidden; background: var(--control); text-align: left; color: var(--text); box-shadow: var(--shadow-1); }
  .story:hover { background: var(--control-hover); }
  .s-img { height: 96px; overflow: hidden; }
  .s-img img { width: 100%; height: 100%; object-fit: cover; }
  .s-bar { height: 3px; background: transparent; }
  .s-fill { display: block; height: 100%; width: 100%; background: var(--accent); transform-origin: left; }
  .s-fill.run { animation: fill 9s linear forwards; }
  @keyframes fill { from { transform: scaleX(0); } to { transform: scaleX(1); } }
  .s-txt { display: grid; gap: 4px; padding: 14px 16px 16px; }
  .s-k { display: flex; align-items: center; gap: 6px; font-family: var(--f-head); font-size: 0.8rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.01em; color: var(--text-2); }
  .s-t { font-family: var(--f-head); font-size: 0.95rem; font-weight: 800; line-height: 1.2; display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
  /* rows */
  .row-head { display: flex; align-items: center; gap: 10px; margin-bottom: 14px; }
  .row-head h2 { margin: 0; font-size: 1.45rem; font-weight: 800; color: var(--text); }
  .grow { flex: 1; }
  .pg { display: grid; place-items: center; width: 30px; height: 30px; padding: 0; border: 0; background: none; color: var(--text); border-radius: var(--r-xs); }
  .pg:hover:not(:disabled) { background: rgba(255, 255, 255, 0.06); }
  .pg:disabled { color: var(--text-4); cursor: default; }
  .cards { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; }
  .card-skel { height: 220px; }
  .lower { display: grid; grid-template-columns: minmax(0, 1.4fr) minmax(250px, 1fr); gap: 14px; }
  .box { padding: 18px 20px; border-radius: var(--r-s); background: var(--surface); }
  .box-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; }
  .box-head h2 { margin: 0; font-size: 1.02rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.01em; }
  .box ul { list-style: none; margin: 0; padding: 0; }
  .box li + li { border-top: 1px solid var(--line); }
  .box li button { display: flex; align-items: center; gap: 14px; width: 100%; padding: 10px 0; border: 0; background: none; text-align: left; color: var(--text); font-size: 0.95rem; }
  .box li button:hover .ft { color: var(--link); }
  time { width: 52px; flex: none; font-size: 0.84rem; color: var(--text-3); }
  .ft { flex: 1; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .ver { color: var(--text-3); font-size: 0.84rem; }
  .row-skel { height: 22px; margin: 10px 0; }
  .realm-name { display: flex; align-items: center; gap: 10px; margin-top: 4px; }
  .realm-name b { display: block; font-family: var(--f-head); font-size: 1rem; }
  .rs { font-size: 0.86rem; color: var(--text-2); }
  dl { display: grid; grid-template-columns: 1fr 1fr; gap: 10px 14px; margin: 14px 0 12px; }
  dt { font-family: var(--f-head); font-size: 0.74rem; font-weight: 700; text-transform: uppercase; color: var(--text-3); }
  dd { margin: 0; font-size: 1rem; font-weight: 600; }
  .note { display: flex; align-items: center; gap: 8px; font-size: 0.86rem; color: var(--text-2); }
  .note :global(svg) { color: var(--ok); }
  .note.bad :global(svg), .note.warn :global(svg) { color: var(--warn); }
  .note.warn { margin-top: 6px; }
  @container page (max-width: 820px) {
    .copy { width: 56%; padding-left: 50px; }
    .stories { margin-left: 56px; grid-template-columns: repeat(3, minmax(0, 1fr)); }
    .cards { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    .cards > :global(:nth-child(4)) { display: none; }
  }
  @container page (max-width: 700px) {
    .lower { grid-template-columns: 1fr; }
  }
</style>
