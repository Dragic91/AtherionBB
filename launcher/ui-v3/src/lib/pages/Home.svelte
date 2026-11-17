<script lang="ts">
  import { slideCta, slideKicker } from "$lib/i18n/engine-text";
  import { t, tk } from "$lib/i18n";
  // Launcher home (Battle.net "Home" layout): a cinematic carousel (silent hero loops cut from the client's own intro
  // cinematics, poster first) with the realm title, headline, body and the primary CTA; story cards overlapping its
  // lower edge (the active one shows the auto-advance progress); then rows of news, the development feed and realm status.
  // Slides come from the news feed (engine.carouselGet); with no news there is one honest welcome slide.
  import { art, artFallback, HERO_LOOPS, heroPoster } from "$lib/art";
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { DevFeedEntry } from "$lib/engine";
  import { duration, inFuture, shortDate } from "$lib/format";
  import { onMount } from "svelte";
  import { fade } from "svelte/transition";
  import Icon from "$lib/components/Icon.svelte";
  import Logo from "$lib/components/Logo.svelte";
  import NewsCard from "$lib/components/NewsCard.svelte";
  import HeroVideo from "$lib/components/HeroVideo.svelte";

  const ADVANCE_MS = 9000;
  let feed = $state<DevFeedEntry[] | null>(null);
  let paused = $state(false);
  let hover = $state(false);
  let newsPage = $state(0);
  onMount(() => {
    void engine.devFeedGet().then((f) => (feed = f));
    const timer = setInterval(() => {
      if (document.visibilityState !== "visible") return;
      if (!paused && !hover && !app.reducedMotion && !app.freeze && app.slides.length > 1) app.slideIndex = (app.slideIndex + 1) % app.slides.length;
    }, ADVANCE_MS);
    return () => clearInterval(timer);
  });
  const slide = $derived(app.slides[app.slideIndex % Math.max(1, app.slides.length)]);
  const loopFor = (i: number) => HERO_LOOPS[i % HERO_LOOPS.length];
  const go = (d: number) => (app.slideIndex = (app.slideIndex + d + app.slides.length) % app.slides.length);
  const r = $derived(app.realm);
  const running = $derived(!paused && !hover && !app.reducedMotion && !app.freeze);
  const multi = $derived(app.slides.length > 1);
  const PER = 4;
  const newsPages = $derived(Math.max(1, Math.ceil((app.news?.length ?? 0) / PER)));
  const playLabel = $derived(app.engine?.play === "Ready" ? t("home.playNow") : app.engine?.play === "UpdateAvailable" ? t("home.updateNow") : app.engine?.play === "NoProfile" ? t("home.installNow") : t("home.openGame"));
</script>

<div class="home">
  <section class="hero" class:multi aria-roledescription={t("home.carousel")} aria-label={t("home.featured")} onpointerenter={() => (hover = true)} onpointerleave={() => (hover = false)}>
    <div class="stage">
      {#if slide}
        {#key slide.id}
          <div class="art" in:fade={{ duration: app.reducedMotion ? 0 : 420 }}><HeroVideo loop={loopFor(app.slideIndex)} zoom={loopFor(app.slideIndex).zoom} /></div>
        {/key}
        <div class="shade" aria-hidden="true"></div>
        <div class="copy" aria-live="polite">
          <Logo variant="emblem" size={104} align="center" />
          <h1>{slide.title}</h1>
          <p>{slide.body}</p>
          <div class="cta">
            <button class="btn primary lg" onclick={() => app.go("game")}>{playLabel}</button>
            {#if slide.cta && slide.newsId}<button class="btn lg ghosted" onclick={() => app.go("news", slide.newsId)}>{slideCta(slide.cta)}</button>{/if}
          </div>
        </div>
        {#if multi}
          <button class="arrow l" aria-label={t("home.prevStory")} onclick={() => go(-1)}><Icon name="chevLeft" size={18} /></button>
          <button class="arrow r" aria-label={t("home.nextStory")} onclick={() => go(1)}><Icon name="chevRight" size={18} /></button>
          <button class="pause" aria-label={paused ? t("home.playSlides") : t("home.pauseSlides")} aria-pressed={paused} onclick={() => (paused = !paused)}><Icon name={paused ? "play" : "pause"} size={13} stroke={2.4} /></button>
        {/if}
      {:else}
        <div class="skel stage-skel"></div>
      {/if}
    </div>
    {#if multi}
      <div class="stories" role="tablist" aria-label={t("home.stories")}>
        {#each app.slides as s, i (s.id)}
          <button class="story" role="tab" aria-selected={i === app.slideIndex} class:on={i === app.slideIndex} onclick={() => (app.slideIndex = i)}>
            <span class="s-img"><img src={heroPoster(loopFor(i).id)} use:artFallback={art(loopFor(i).still, true)} alt="" loading="lazy" /></span>
            <span class="s-bar" aria-hidden="true">{#if i === app.slideIndex}<span class="s-fill" class:run={running}></span>{/if}</span>
            <span class="s-txt">
              <span class="s-k"><Logo variant="mark" size={14} />{slideKicker(s.kicker)}</span>
              <span class="s-t">{s.title}</span>
            </span>
          </button>
        {/each}
      </div>
    {/if}
  </section>

  <section class="row" aria-labelledby="latest">
    <div class="row-head">
      <h2 id="latest">{t("home.latest")}</h2>
      <span class="grow"></span>
      <button class="btn sm" onclick={() => app.go("news")}>{t("home.allNews")}</button>
      <button class="pg" aria-label={t("home.prevNews")} disabled={newsPage === 0} onclick={() => newsPage--}><Icon name="arrowLeft" size={18} /></button>
      <button class="pg" aria-label={t("home.nextNews")} disabled={newsPage >= newsPages - 1} onclick={() => newsPage++}><Icon name="arrowRight" size={18} /></button>
    </div>
    <div class="cards">
      {#if app.news && !app.news.length}
        <div class="empty-row"><Icon name="news" size={20} /><span><b>{t("home.noNews")}</b> {t("home.noNewsHint")}</span></div>
      {:else if app.news}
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
      <div class="box-head"><h2 id="devfeed">{t("home.devFeed")}</h2><button class="btn sm" onclick={() => app.go("patchnotes")}>{t("page.patchnotes")}</button></div>
      <ul>
        {#if feed && !feed.length}
          <li class="empty-li">{t("home.noDev")}</li>
        {:else if feed}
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
      <div class="box-head"><h2 id="realmh">{t("realm.status")}</h2></div>
      {#if r}
        <div class="realm-name">
          <span class="dot" class:ok={r.online === "online"} class:warn={r.online === "login-only"} class:err={r.online === "offline"}></span>
          <span><b>{r.name}</b><span class="rs">{r.online === "online" ? t("realm.onlineCap") : r.online === "login-only" ? t("realm.loginOnly") : t("realm.offlineCap")}{r.source === "tcp-probe" ? ` · ${t("realm.ports")}` : ` · ${t("realm.population", { p: tk(`pop.${String(r.population).toLowerCase()}`, String(r.population)) })}`}</span></span>
        </div>
        <dl>
          <div><dt>{t("realm.players")}</dt><dd class="num">{r.source === "tcp-probe" ? "—" : r.playersOnline}</dd></div>
          <div><dt>{t("realm.uptime")}</dt><dd class="num">{r.online === "offline" || r.source === "tcp-probe" ? "—" : duration(r.uptimeSec)}</dd></div>
          <div><dt>{t("realm.latency")}</dt><dd class="num">{r.latencyMs != null ? `${r.latencyMs} ms` : "—"}</dd></div>
          <div><dt>{t("realm.endpoint")}</dt><dd>{r.endpoint.id.toUpperCase()}</dd></div>
        </dl>
        <div class="note" class:bad={!r.dbcMatch}><Icon name={r.dbcMatch ? "shield" : "alert"} size={15} />{r.source === "tcp-probe" ? t("realm.probeNote") : r.dbcMatch ? t("realm.dbcMatch") : t("realm.dbcDiffer")}</div>
        {#if app.maintenance}
          <div class="note warn"><Icon name="clock" size={15} />{t("realm.maintIn", { t: inFuture(app.maintenance.startsAt, app.now) })}</div>
        {/if}
      {:else}
        <div class="skel h120"></div>
      {/if}
    </section>
  </div>
</div>

<style>
  .home { display: grid; gap: 32px; padding: 0 8px 32px 0; }
  /* carousel */
  .hero { position: relative; }
  .stage { position: relative; height: clamp(300px, 50vh, 440px); border-radius: var(--r-s); overflow: hidden; background: var(--ink-0); isolation: isolate; }
  .stage-skel { position: absolute; inset: 0; }
  .art { position: absolute; inset: 0; }
  .shade {
    position: absolute;
    inset: 0;
    background:
      linear-gradient(90deg, color-mix(in srgb, color-mix(in srgb, var(--panel-game) 45%, var(--scrim)) 92%, transparent) 0%, color-mix(in srgb, color-mix(in srgb, var(--panel-game) 45%, var(--scrim)) 80%, transparent) 28%, color-mix(in srgb, var(--panel-game) 30%, transparent) 54%, transparent 72%),
      linear-gradient(0deg, color-mix(in srgb, var(--scrim) 55%, transparent) 0%, transparent 30%);
  }
  .copy { position: absolute; left: 0; top: 0; bottom: 0; width: min(46%, 470px); display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; padding: 0 32px 8px 64px; }
  .multi .copy { padding-bottom: 32px; }
  h1 { margin: 20px 0 8px; font-size: 1.66rem; font-weight: 700; line-height: 1.14; letter-spacing: 0.02em; text-transform: uppercase; color: var(--text); text-wrap: balance; text-shadow: 0 2px 2px #150a06, 0 4px 10px rgba(0, 0, 0, 0.8); }
  .copy p { margin: 0 0 20px; color: rgba(255, 255, 255, 0.86); font-size: 1rem; line-height: 1.5; text-wrap: pretty; display: -webkit-box; -webkit-line-clamp: 3; line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; text-shadow: 0 1px 8px rgba(0, 0, 0, 0.6); }
  .cta { display: flex; gap: 10px; flex-wrap: wrap; justify-content: center; }
  .cta .btn { min-width: 132px; }
  .ghosted { border-color: rgba(255, 255, 255, 0.4); background: color-mix(in srgb, var(--scrim) 45%, transparent); }
  .ghosted:hover { border-color: #fff; background: color-mix(in srgb, var(--scrim) 65%, transparent); }
  .arrow { position: absolute; top: 50%; transform: translateY(-50%); display: grid; place-items: center; width: 28px; height: 62px; padding: 0; border: 1px solid rgba(255, 255, 255, 0.5); border-radius: var(--r-s); background: color-mix(in srgb, var(--scrim) 50%, transparent); color: #fff; transition: background var(--t-fast), border-color var(--t-fast); }
  .arrow:hover { background: color-mix(in srgb, var(--scrim) 80%, transparent); border-color: #fff; }
  .arrow:active { transform: translateY(-50%) scale(0.96); }
  .arrow.l { left: 20px; }
  .arrow.r { right: 20px; }
  .pause { position: absolute; left: 8px; bottom: 8px; display: grid; place-items: center; width: 24px; height: 24px; padding: 0; border: 1px solid rgba(255, 255, 255, 0.45); border-radius: var(--r-xs); background: color-mix(in srgb, var(--scrim) 60%, transparent); color: #fff; }
  .pause:hover { border-color: #fff; }
  /* story cards overlap the carousel's lower edge */
  .stories { position: relative; display: grid; grid-template-columns: repeat(4, minmax(0, 188px)); gap: 16px; margin: -28px 0 0 14%; }
  .story { display: flex; flex-direction: column; padding: 0; border: 0; border-radius: var(--r-xs); overflow: hidden; background: var(--control); text-align: left; color: var(--text); box-shadow: var(--shadow-1); transition: background var(--t-fast), transform var(--t) var(--ease); }
  .story:hover { background: var(--control-hover); transform: translateY(-2px); }
  .story:active { transform: none; }
  .s-img { height: 100px; overflow: hidden; background: var(--surface); }
  .s-img img { width: 100%; height: 100%; object-fit: cover; }
  .s-bar { height: 3px; background: transparent; }
  .s-fill { display: block; height: 100%; width: 100%; background: var(--accent); transform-origin: left; }
  .s-fill.run { animation: fill 9s linear forwards; }
  @keyframes fill { from { transform: scaleX(0); } to { transform: scaleX(1); } }
  .s-txt { display: grid; gap: 6px; padding: 12px 16px 16px; }
  .s-k { display: flex; align-items: center; gap: 7px; font-family: var(--f-head); font-size: 0.72rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.06em; color: var(--text-2); }
  .s-t { font-family: var(--f-head); font-size: 0.92rem; font-weight: 700; line-height: 1.25; display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
  /* rows */
  .row-head { display: flex; align-items: center; gap: 8px; margin-bottom: 16px; }
  .row-head h2 { margin: 0; font-size: 1.36rem; font-weight: 700; color: var(--text); }
  .grow { flex: 1; }
  .pg { display: grid; place-items: center; width: 32px; height: 32px; padding: 0; border: 0; background: none; color: var(--text); border-radius: var(--r-xs); }
  .pg:hover:not(:disabled) { background: rgba(255, 255, 255, 0.06); }
  .pg:disabled { color: var(--text-4); cursor: default; }
  .cards { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px; }
  .card-skel { height: 232px; }
  .empty-row { grid-column: 1 / -1; display: flex; align-items: center; gap: 12px; padding: 20px; border-radius: var(--r-s); border: 1px dashed var(--line-2); color: var(--text-2); font-size: 0.92rem; }
  .empty-row b { color: var(--text); font-weight: 500; }
  .lower { display: grid; grid-template-columns: minmax(0, 1.4fr) minmax(260px, 1fr); gap: 16px; }
  .box { padding: 20px 24px; border-radius: var(--r-s); background: var(--surface); }
  .box-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; min-height: 26px; }
  .box-head h2 { margin: 0; font-size: 0.86rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.06em; color: var(--text-2); }
  .box ul { list-style: none; margin: 0; padding: 0; }
  .box li + li { border-top: 1px solid var(--line); }
  .box li button { display: flex; align-items: center; gap: 16px; width: 100%; padding: 11px 0; border: 0; background: none; text-align: left; color: var(--text); font-size: 0.94rem; }
  .box li button:hover .ft { color: var(--link); }
  .empty-li { padding: 12px 0; color: var(--text-3); font-size: 0.9rem; }
  time { width: 52px; flex: none; font-size: 0.84rem; color: var(--text-3); }
  .ft { flex: 1; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; transition: color var(--t-fast); }
  .ver { color: var(--text-3); font-size: 0.84rem; }
  .row-skel { height: 22px; margin: 11px 0; }
  .realm-name { display: flex; align-items: center; gap: 10px; margin-top: 6px; }
  .realm-name b { display: block; font-family: var(--f-head); font-weight: 700; font-size: 0.98rem; }
  .rs { font-size: 0.86rem; color: var(--text-2); }
  dl { display: grid; grid-template-columns: 1fr 1fr; gap: 12px 16px; margin: 16px 0 14px; }
  dt { font-family: var(--f-head); font-size: 0.7rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; color: var(--text-3); }
  dd { margin: 2px 0 0; font-size: 1rem; font-weight: 500; }
  .note { display: flex; align-items: center; gap: 8px; font-size: 0.86rem; color: var(--text-2); }
  .note :global(svg) { color: var(--ok); flex: none; }
  .note.bad :global(svg), .note.warn :global(svg) { color: var(--warn); }
  .note.warn { margin-top: 6px; }
  @container page (max-width: 820px) {
    .copy { width: 58%; padding-left: 56px; }
    .stories { margin-left: 56px; grid-template-columns: repeat(3, minmax(0, 1fr)); }
    .stories > :global(:nth-child(4)) { display: none; }
    .cards { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    .cards > :global(:nth-child(4)) { display: none; }
  }
  @container page (max-width: 700px) {
    .lower { grid-template-columns: 1fr; }
  }
</style>
