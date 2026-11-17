<script lang="ts">
  import { className } from "$lib/i18n/engine-text";
  import { t, tn } from "$lib/i18n";
  // Game page (Battle.net game-tab layout): a game-tinted rounded panel with the key art, the logo top-left and
  // "View less"; on the right "Game version & account" with the version picker, the blue Play button + gear and the
  // version line; a title row with outlined shortcut buttons; then a lighter "Featured" panel with large cards.
  import { IRONFORGE_LOOP } from "$lib/art";
  import { fade } from "svelte/transition";
  import HeroVideo from "$lib/components/HeroVideo.svelte";
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { CharacterFull, DevFeedEntry } from "$lib/engine";
  import { ago, duration, shortDate } from "$lib/format";
  import { onMount } from "svelte";
  import Icon, { type IconName } from "$lib/components/Icon.svelte";
  import Logo from "$lib/components/Logo.svelte";
  import NewsCard from "$lib/components/NewsCard.svelte";
  import PlayButton from "$lib/components/PlayButton.svelte";
  import PreDownload from "$lib/components/PreDownload.svelte";
  import Popover from "$lib/components/Popover.svelte";
  import type { Page } from "$lib/app.svelte";

  let feed = $state<DevFeedEntry[] | null>(null);
  let last = $state<CharacterFull | null>(null);
  onMount(() => {
    void engine.devFeedGet().then((f) => (feed = f));
    void engine.charactersGet().then((c) => (last = [...c].sort((a, b) => b.lastSeen - a.lastSeen)[0] ?? null));
  });

  const e = $derived(app.engine);
  const r = $derived(app.realm);
  const locked = $derived(e?.play === "Updating" || e?.play === "GameRunning" || e?.play === "Launching");
  const channel = $derived(app.settings?.channel ?? "stable");
  const profile = $derived(app.settings?.activeProfile ?? "pristine");
  const realmText = $derived(!r ? t("game.checkingRealm") : r.online === "online" ? (r.source === "tcp-probe" ? t("game.realmOnline") : `${t("game.realmOnline")} · ${tn("game.playing", r.playersOnline)}`) : r.online === "login-only" ? t("realm.loginOnly") : r.online === "offline" ? t("game.realmOffline") : t("game.realmUnknown"));

  const shortcuts = $derived<{ id: Page; label: string; icon: IconName }[]>([
    { id: "patchnotes", label: t("page.patchnotes"), icon: "scroll" },
    { id: "addons", label: t("page.addons"), icon: "puzzle" },
    { id: "account", label: t("game.characters"), icon: "users" },
    { id: "screenshots", label: t("page.screenshots"), icon: "image" },
  ]);
</script>

<div class="game">
  <section class="outer" aria-label="Atherion">
    <div class="hero" class:less={app.heroCollapsed}>
      {#if !app.heroCollapsed}
        <div class="art" transition:fade={{ duration: app.reducedMotion ? 0 : 220 }}><HeroVideo loop={IRONFORGE_LOOP} position="62% 42%" /></div>
        <div class="shade" aria-hidden="true" transition:fade={{ duration: app.reducedMotion ? 0 : 220 }}></div>
      {/if}
      <div class="left">
        <Logo variant="lockup" size={app.heroCollapsed ? 26 : 40} />
        {#if !app.heroCollapsed}
          <div class="chips">
            <span class="chip-s"><span class="dot" class:ok={r?.online === "online"} class:warn={r?.online === "login-only"} class:err={r?.online === "offline"}></span>{realmText}{#if r?.online === "online" && r.source !== "tcp-probe"}{" · "}{t("game.up", { t: duration(r.uptimeSec) })}{/if}</span>
            {#if r && !r.dbcMatch}<span class="chip-s warn"><Icon name="alert" size={14} />{t("realm.dbcDiffer")}</span>{/if}
            {#if last}
              <button class="chip-s link cls-{last.cls}" onclick={() => app.go("account")}><i class="cdot"></i>{t("game.lastPlayed")} <b>{last.name}</b> · {last.level} {className(last.cls)} · {last.online ? t("realm.online") : ago(last.lastSeen, app.now)}</button>
            {/if}
          </div>
        {/if}
        <button class="less-btn" aria-expanded={!app.heroCollapsed} onclick={() => (app.heroCollapsed = !app.heroCollapsed)}>
          <span class="tri" class:down={app.heroCollapsed} aria-hidden="true"></span>{app.heroCollapsed ? t("game.viewMore") : t("game.viewLess")}
        </button>
      </div>

      <div class="right">
        <div class="caps gv">{t("game.versionAccount")}</div>
        <Popover label={t("game.versionProfile")} textTrigger width={300} buttonClass={`ver-card${locked ? " locked" : ""}`}>
          {#snippet trigger()}
            <Logo variant="mark" size={34} />
            <span class="vc-t">
              <span class="vc-n">Atherion {channel === "test" ? "PTR" : "Live"}</span>
              <span class="vc-s">{#if e?.installedChannel && e.installedChannel !== channel}{t("game.buildInstalled", { channel: e.installedChannel === "test" ? "PTR" : "Live" })}{:else}{profile === "hd" ? t("profile.hd") : t("profile.std")} · {app.session?.account.name ?? "—"}{/if}</span>
            </span>
            <Icon name="chevRight" size={22} stroke={2} />
          {/snippet}
          {#snippet children(close)}
            <div class="mi-head">{t("game.version")}</div>
            {#each [["stable", "Atherion Live", t("game.liveSub")], ["test", "Atherion PTR", t("game.ptrSub")]] as [v, n, s]}
              <button class="mi" role="menuitemradio" aria-checked={channel === v} disabled={locked} onclick={() => { close(); app.switchChannel(v as "stable" | "test", "version-menu"); }}>
                <Logo variant="mark" size={22} /><span class="grow"><b>{n}</b><br /><span class="dim">{s}</span></span>{#if channel === v}<Icon name="check" size={16} />{/if}
              </button>
            {/each}
            <div class="mi-sep"></div>
            <div class="mi-head">{t("game.clientProfile")}</div>
            {#each [["pristine", t("profile.std"), t("game.stdSub")], ["hd", t("profile.hd"), t("game.hdSub")]] as [v, n, s]}
              <button class="mi" role="menuitemradio" aria-checked={profile === v} disabled={locked} onclick={() => { close(); app.switchProfile(v as "pristine" | "hd"); }}>
                <Icon name={v === "hd" ? "spark" : "mountain"} size={16} /><span class="grow"><b>{n}</b><br /><span class="dim">{s}</span></span>{#if profile === v}<Icon name="check" size={16} />{/if}
              </button>
            {/each}
            {#if locked}<div class="mi-head">{t("game.locked")}</div>{/if}
          {/snippet}
        </Popover>
        <PlayButton />
        <PreDownload />
      </div>
    </div>

    <div class="title-row">
      <h1>Atherion — Warcraft Reborn</h1>
      <div class="sc">
        {#each shortcuts as s}
          <button class="btn sm tinted" onclick={() => app.go(s.id)}><Icon name={s.icon} size={15} />{s.label}</button>
        {/each}
        <Popover label={t("common.more")} width={240} buttonClass="btn sm tinted dots">
          {#snippet trigger()}<Icon name="dots" size={16} stroke={2.4} />{/snippet}
          {#snippet children(close)}
            <button class="mi" onclick={() => { close(); app.go("stats"); }}><Icon name="chart" size={16} /><span class="grow">{t("page.stats")}</span></button>
            <button class="mi" onclick={() => { close(); app.go("diagnostics"); }}><Icon name="wrench" size={16} /><span class="grow">{t("menu.tools")}</span></button>
            <button class="mi" onclick={() => { close(); app.go("armory"); }}><Icon name="helm" size={16} /><span class="grow">{t("page.armory")}</span></button>
            <button class="mi" onclick={() => { close(); app.go("database"); }}><Icon name="book" size={16} /><span class="grow">{t("game.worldDb")}</span></button>
            <div class="mi-sep"></div>
            <button class="mi" onclick={() => { close(); engine.openExternal("website"); }}><Icon name="external" size={16} /><span class="grow">{t("game.website")}</span></button>
            <button class="mi" onclick={() => { close(); engine.openFolder("screenshots"); }}><Icon name="folder" size={16} /><span class="grow">{t("game.openShots")}</span></button>
          {/snippet}
        </Popover>
      </div>
    </div>

    <section class="featured" aria-labelledby="feat">
      <div class="f-head"><h2 id="feat" class="caps">{t("home.featured")}</h2><button class="btn sm" onclick={() => app.go("news")}>{t("common.more")}</button></div>
      <div class="f-cards">
        {#if app.news}
          {#each app.news.slice(0, 3) as n (n.id)}
            <NewsCard item={n} size="lg" tinted onopen={() => app.go("news", n.id)} />
          {/each}
        {:else}
          {#each [0, 1, 2] as _}<div class="skel f-skel"></div>{/each}
        {/if}
      </div>
    </section>

    <section class="featured" aria-labelledby="upd">
      <div class="f-head"><h2 id="upd" class="caps">{t("home.devFeed")}</h2><button class="btn sm" onclick={() => app.go("patchnotes")}>{t("page.patchnotes")}</button></div>
      <ul class="feed">
        {#if feed}
          {#each feed as f}
            <li><button onclick={() => app.go("patchnotes")}><time class="num">{shortDate(f.date)}</time><span class="ft">{f.title}</span><span class="v num">{f.version}</span><Icon name="chevRight" size={16} /></button></li>
          {/each}
        {:else}
          {#each [0, 1, 2] as _}<li class="skel row-skel"></li>{/each}
        {/if}
      </ul>
    </section>
  </section>
</div>

<style>
  .game { padding: 0 8px 28px 0; }
  .outer { border-radius: var(--r); background: var(--tint-hero); padding-bottom: 24px; overflow: hidden; }
  .hero { position: relative; display: flex; justify-content: space-between; gap: 24px; min-height: 264px; padding: 28px 28px 18px 32px; isolation: isolate; transition: min-height var(--t-slow) var(--ease); }
  .hero.less { min-height: 0; padding-top: 22px; padding-bottom: 10px; align-items: center; }
  .art { position: absolute; inset: 0; z-index: -2; }
  .shade {
    position: absolute;
    inset: 0;
    z-index: -1;
    background:
      linear-gradient(90deg, color-mix(in srgb, var(--scrim) 78%, transparent) 0%, color-mix(in srgb, var(--scrim) 40%, transparent) 30%, transparent 52%, color-mix(in srgb, var(--scrim) 30%, transparent) 70%, color-mix(in srgb, var(--scrim) 80%, transparent) 92%),
      linear-gradient(180deg, transparent 0%, transparent 52%, color-mix(in srgb, var(--tint-hero) 70%, transparent) 80%, var(--tint-hero) 100%);
  }
  .left { display: flex; flex-direction: column; align-items: flex-start; gap: 16px; min-width: 0; }
  .chips { display: grid; gap: 6px; }
  .chip-s { display: inline-flex; align-items: center; gap: 8px; width: fit-content; min-height: 26px; padding: 3px 10px; border: 0; border-radius: var(--r-xs); background: color-mix(in srgb, var(--scrim) 68%, transparent); color: var(--text); font-size: 0.86rem; text-align: left; backdrop-filter: blur(6px); }
  .chip-s.warn { color: var(--warn); }
  .chip-s.link:hover { background: color-mix(in srgb, var(--scrim) 75%, transparent); }
  .chip-s b { color: var(--cls); font-weight: 700; }
  .cdot { width: 8px; height: 8px; border-radius: 50%; background: var(--cls); }
  .less-btn { display: inline-flex; align-items: center; gap: 10px; margin-top: auto; padding: 4px 0; border: 0; background: none; color: var(--text-2); font-size: 0.95rem; }
  .hero.less .less-btn { margin-top: 0; }
  .less-btn:hover { color: #fff; }
  .tri { width: 0; height: 0; border-left: 5px solid transparent; border-right: 5px solid transparent; border-bottom: 6px solid currentColor; }
  .tri.down { transform: rotate(180deg); }
  .right { width: 272px; flex: none; display: grid; gap: 10px; align-content: start; }
  .hero.less .right { align-self: start; }
  .gv { color: var(--text-2); }
  .right :global(.ver-card) {
    display: flex;
    align-items: center;
    gap: 12px;
    width: 100%;
    height: 56px;
    padding: 0 10px 0 12px;
    border: 1px solid rgba(255, 255, 255, 0.2);
    border-radius: var(--r-s);
    background: color-mix(in srgb, var(--scrim) 78%, transparent);
    color: var(--text);
    text-align: left;
  }
  .right :global(.ver-card:hover) { border-color: rgba(255, 255, 255, 0.45); }
  .vc-t { display: grid; flex: 1; min-width: 0; }
  .vc-n { font-family: var(--f-head); font-weight: 700; font-size: 1rem; }
  .vc-s { font-size: 0.88rem; color: var(--text-2); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .right :global(.mi b) { font-weight: 600; }
  .right :global(.mi .dim) { font-size: 0.82rem; }
  .right :global(.mi:disabled) { opacity: 0.5; cursor: not-allowed; }
  .title-row { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 10px 24px 14px 24px; flex-wrap: wrap; }
  h1 { margin: 0; font-size: 1.32rem; font-weight: 700; }
  .sc { display: flex; gap: 8px; flex-wrap: wrap; }
  .sc :global(.btn.tinted) { --h: 28px; padding: 0 12px; font-size: 0.86rem; }
  .sc :global(.dots) { width: 28px; padding: 0 !important; }
  .featured { margin: 0 24px; padding: 22px 24px 26px; border-radius: var(--r-s); background: var(--tint-panel); }
  .featured + .featured { margin-top: 16px; }
  .f-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 16px; }
  .f-head h2 { margin: 0; font-size: 1.08rem; color: var(--text-2); }
  .f-cards { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }
  .f-skel { height: 260px; }
  .feed { list-style: none; margin: 0; padding: 0; }
  .feed li + li { border-top: 1px solid var(--tint-line); }
  .feed button { display: flex; align-items: center; gap: 14px; width: 100%; padding: 10px 0; border: 0; background: none; color: var(--text); text-align: left; font-size: 0.95rem; }
  .feed button:hover .ft { color: var(--link); }
  .feed time { width: 52px; flex: none; color: var(--text-2); font-size: 0.86rem; }
  .ft { flex: 1; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .v { color: var(--text-2); font-size: 0.86rem; }
  .row-skel { height: 22px; margin: 10px 0; }
  @container page (max-width: 820px) {
    .right { width: 240px; }
    .f-cards { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .f-cards > :global(:nth-child(3)) { display: none; }
  }
</style>
