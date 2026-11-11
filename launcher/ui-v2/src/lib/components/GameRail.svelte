<script lang="ts">
  // Left game rail (Battle.net-style): lockup, live realm status, quick links, progress, channel +
  // profile pickers, the primary button and the HD/location shortcuts.
  import { app, type Page } from "$lib/app.svelte";
  import { duration } from "$lib/format";
  import Icon, { type IconName } from "./Icon.svelte";
  import Logo from "./Logo.svelte";
  import PlayButton from "./PlayButton.svelte";
  import ProgressCard from "./ProgressCard.svelte";
  import Segmented from "./Segmented.svelte";
  import * as engine from "$lib/engine";
  import type { CharacterFull } from "$lib/engine";
  import { ago, cap } from "$lib/format";

  let last = $state<CharacterFull | null>(null);
  $effect(() => {
    void engine.charactersGet().then((c) => (last = [...c].sort((a, b) => b.lastSeen - a.lastSeen)[0] ?? null));
  });

  const links: { id: Page; label: string; icon: IconName }[] = [
    { id: "addons", label: "Add-ons", icon: "puzzle" },
    { id: "screenshots", label: "Screenshots", icon: "image" },
    { id: "stats", label: "Stats", icon: "chart" },
    { id: "account", label: "Characters", icon: "users" },
    { id: "diagnostics", label: "Tools & Diagnostics", icon: "wrench" },
  ];
  const r = $derived(app.realm);
  const e = $derived(app.engine);
  const locked = $derived(e?.play === "Updating" || e?.play === "GameRunning" || e?.play === "Launching");
  const realmText = $derived(!r ? "Checking realm…" : r.online === "online" ? "Realm online" : r.online === "login-only" ? "Login server only" : r.online === "offline" ? "Realm offline" : "Realm unknown");
</script>

<aside class="rail" aria-label="Game">
  <div class="lockup">
    <Logo width={244} animate={!app.reducedMotion && !app.freeze} />
  </div>

  <div class="realm">
    <div class="r1">
      <span class="dot" class:ok={r?.online === "online"} class:warn={r?.online === "login-only"} class:err={r?.online === "offline"} class:pulse={r?.online === "online"}></span>
      <span class="rt">{realmText}</span>
      {#if r?.online === "online" && r.source !== "tcp-probe"}<span class="pl num">{r.playersOnline} playing</span>{/if}
    </div>
    <div class="r2 num">
      <span class="live">{e?.channel === "test" ? "PTR" : "LIVE"}</span>
      {e?.installedVersion ?? "—"} · build {r?.build ?? 12340}
      {#if r?.online === "online" && r.source !== "tcp-probe"} · up {duration(r.uptimeSec)}{/if}
    </div>
    {#if r && !r.dbcMatch}
      <div class="r3"><Icon name="alert" size={14} /> Client and server data differ — update</div>
    {/if}
  </div>

  <nav class="links" aria-label="Game shortcuts">
    {#each links as l}
      <button class="lk" title={l.label} class:active={app.page === l.id} aria-current={app.page === l.id ? "page" : undefined} onclick={() => app.go(l.id)}>
        <span class="ico"><Icon name={l.icon} size={17} /></span>{l.label}
      </button>
    {/each}
  </nav>

  {#if last}
    <button class="lastchar cls-{last.cls}" onclick={() => app.go("account")}>
      <span class="lc-crest" aria-hidden="true">{last.name[0]}</span>
      <span class="lc-t"><span class="lc-k">Last played</span><b>{last.name}</b><span>{last.level} {last.race} {cap(last.cls)} · {last.zone}</span></span>
      <span class="lc-ago" class:on={last.online}>{last.online ? "online" : ago(last.lastSeen, app.now)}</span>
    </button>
  {/if}

  <div class="foot">
    <ProgressCard />

    <div class="pickers">
      <div class="pk">
        <label class="pk-l" for="channel">Game version</label>
        <select id="channel" class="input sm" value={app.settings?.channel ?? "stable"} disabled={locked} onchange={(ev) => app.switchChannel((ev.currentTarget as HTMLSelectElement).value as "stable" | "test")}>
          <option value="stable">Bronzebeard Live · 3.3.5a</option>
          <option value="test">Bronzebeard PTR · test channel</option>
        </select>
      </div>
      <Segmented
        label="Client profile"
        size="sm"
        disabled={locked}
        value={app.settings?.activeProfile ?? "pristine"}
        options={[{ value: "pristine", label: "Standard", title: "Standard profile" }, { value: "hd", label: "Ultra-HD", title: "Ultra-HD profile: HD textures, models, DXVK" }]}
        onchange={(v) => app.switchProfile(v)}
      />
    </div>

    <PlayButton />

    <div class="meta">
      <button class="mini" onclick={() => app.patchSettings({ ascensionHdPatches: !app.settings?.ascensionHdPatches })} role="switch" aria-checked={app.settings?.ascensionHdPatches ?? true}>
        <span class="box" aria-hidden="true">{#if app.settings?.ascensionHdPatches}<Icon name="check" size={11} stroke={3} />{/if}</span>
        HD patches
      </button>
      <button class="mini" onclick={() => (app.wizardOpen = true)}><Icon name="folder" size={13} />Game location</button>
    </div>
  </div>
</aside>

<style>
  .rail {
    position: relative;
    display: flex;
    flex-direction: column;
    width: 300px;
    flex: none;
    padding: 6px 18px 14px;
    background: linear-gradient(90deg, rgba(5, 5, 6, 0.78), rgba(5, 5, 6, 0.55));
    border-right: 1px solid var(--line);
    backdrop-filter: blur(14px) saturate(1.1);
    min-height: 0;
  }
  .rail::after {
    content: "";
    position: absolute;
    top: 0;
    bottom: 0;
    right: -1px;
    width: 1px;
    background: linear-gradient(180deg, transparent, rgba(255, 190, 110, 0.5) 40%, transparent);
  }
  .lockup { display: grid; place-items: center; margin: 0 -8px; padding-top: 4px; filter: drop-shadow(0 10px 18px rgba(0, 0, 0, 0.6)); }
  .realm { margin: 6px 2px 4px; display: grid; gap: 3px; }
  .r1 { display: flex; align-items: center; gap: 8px; font-size: 0.86rem; font-weight: 650; }
  .rt { color: var(--text); }
  .pl { margin-left: auto; font-size: 0.76rem; color: var(--text-2); font-weight: 550; }
  .r2 { font-size: 0.72rem; color: var(--text-3); letter-spacing: 0.02em; }
  .live { display: inline-block; padding: 0 5px; margin-right: 4px; border-radius: 3px; font-size: 0.62rem; font-weight: 800; letter-spacing: 0.12em; color: var(--ok); border: 1px solid rgba(127, 207, 142, 0.35); }
  .r3 { display: flex; align-items: center; gap: 6px; font-size: 0.74rem; color: var(--warn); }
  .links { display: grid; gap: 2px; margin: 10px -8px 0; padding: 0 2px; overflow-y: auto; min-height: 0; flex: 1 1 0; align-content: start; grid-auto-rows: max-content; }
  .lk {
    display: flex;
    align-items: center;
    gap: 12px;
    height: 36px;
    padding: 0 10px;
    border: 1px solid transparent;
    border-radius: 7px;
    background: none;
    color: var(--text-2);
    font-size: 0.9rem;
    font-weight: 550;
    text-align: left;
    transition: all var(--t-fast);
  }
  .ico { display: grid; place-items: center; width: 22px; color: var(--gold-400); }
  .lk:hover { color: var(--gold-50); background: rgba(255, 220, 160, 0.06); }
  .lk.active { color: var(--gold-50); background: linear-gradient(90deg, rgba(255, 180, 90, 0.16), rgba(255, 180, 90, 0.02)); border-color: var(--line); }
  .lk.active .ico { color: var(--gold-200); filter: drop-shadow(0 0 5px rgba(255, 170, 80, 0.8)); }
  .lastchar { flex: none; display: flex; align-items: center; gap: 12px; margin-top: 10px; padding: 10px 12px; border-radius: 10px; border: 1px solid var(--line); border-left: 2px solid var(--cls); background: linear-gradient(90deg, color-mix(in oklab, var(--cls) 12%, rgba(0, 0, 0, 0.4)), rgba(0, 0, 0, 0.25)); text-align: left; color: var(--text-2); }
  .lastchar:hover { border-color: var(--line-strong); border-left-color: var(--cls); }
  .lc-crest { position: relative; display: grid; place-items: center; width: 34px; height: 34px; flex: none; color: var(--cls); font-family: var(--f-display); font-weight: 800; z-index: 0; }
  .lc-crest::before { content: ""; position: absolute; inset: 5px; transform: rotate(45deg); border: 1.5px solid var(--cls); border-radius: 4px; background: rgba(0, 0, 0, 0.5); z-index: -1; }
  .lc-t { flex: 1; display: grid; min-width: 0; font-size: 0.72rem; }
  .lc-t b { color: var(--cls); font-size: 0.9rem; font-family: var(--f-display); }
  .lc-t span:last-child { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .lc-k { font-size: 0.58rem; font-weight: 750; letter-spacing: 0.18em; text-transform: uppercase; color: var(--text-3); }
  .lc-ago { font-size: 0.66rem; color: var(--text-3); align-self: flex-start; }
  .lc-ago.on { color: var(--ok); }
  .foot { display: flex; flex-direction: column; gap: 10px; margin-top: 10px; flex-shrink: 0; }
  .pickers { display: grid; gap: 8px; }
  .pk { display: grid; gap: 4px; }
  .pk-l { font-size: 0.64rem; font-weight: 750; letter-spacing: 0.18em; text-transform: uppercase; color: var(--text-3); }
  .input.sm { height: 34px; font-size: 0.84rem; font-weight: 550; }
  .meta { display: flex; justify-content: space-between; gap: 8px; }
  .mini { display: inline-flex; align-items: center; gap: 6px; border: 0; background: none; color: var(--text-2); font-size: 0.75rem; padding: 2px 0; }
  .mini:hover { color: var(--gold-100); text-decoration: underline; text-underline-offset: 3px; }
  .box { display: grid; place-items: center; width: 14px; height: 14px; border-radius: 3px; border: 1px solid var(--gold-400); background: rgba(0, 0, 0, 0.4); color: var(--gold-100); }
  @media (max-width: 1180px) {
    .rail { width: 268px; padding: 6px 14px 12px; }
  }
  /* short windows: shortcuts become a row of icon buttons (names stay as accessible text) */
  @media (max-height: 760px) {
    .lockup :global(svg) { width: 210px; height: auto; }
    .links { display: flex; flex: none; justify-content: space-between; margin: 8px -4px 0; overflow: visible; }
    .lk { width: 42px; height: 38px; padding: 0; justify-content: center; font-size: 0; gap: 0; border-color: var(--line); background: rgba(255, 230, 180, 0.03); }
    .ico { width: auto; }
    .foot { margin-top: auto; }
    .lastchar { display: none; }
  }
</style>
