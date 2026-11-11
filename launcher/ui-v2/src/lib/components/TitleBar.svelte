<script lang="ts">
  import { app, type Page } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import Icon from "./Icon.svelte";
  import Logo from "./Logo.svelte";
  import Popover from "./Popover.svelte";

  const tabs: { id: Page; label: string }[] = [
    { id: "home", label: "Home" },
    { id: "news", label: "News" },
    { id: "patchnotes", label: "Patch Notes" },
    { id: "armory", label: "Armory" },
    { id: "database", label: "Database" },
  ];

  let accounts = $state<engine.SavedAccount[]>([]);
  let accountOpen = $state(false);
  $effect(() => {
    if (accountOpen) void engine.accountsSaved().then((a) => (accounts = a));
  });

  const e = $derived(app.engine);
  const busy = $derived(e?.play === "Updating" || e?.play === "Checking");
  const pct = $derived(e?.progress && e.progress.bytesTotal ? e.progress.bytesDone / e.progress.bytesTotal : 0);

  async function onClose() {
    if (app.settings?.closeBehavior === "ask") app.dialog = { kind: "close-prompt" };
    else await engine.windowAction("close");
  }
  async function switchTo(name: string, close: () => void) {
    close();
    app.session = await engine.accountSwitch(name);
    app.toast("success", `Signed in as ${name}`);
  }
  function initials(n: string | undefined) {
    return (n ?? "?").slice(0, 1);
  }
</script>

<header class="bar" data-tauri-drag-region>
  <button class="brand" onclick={() => app.go("home")} aria-label="Bronzebeard home">
    <Logo variant="mark" width={30} animate={false} />
    <span class="wm">Bronzebeard</span>
  </button>

  <nav class="tabs" aria-label="Main">
    {#each tabs as t}
      <button class="tab" class:active={app.page === t.id} aria-current={app.page === t.id ? "page" : undefined} onclick={() => app.go(t.id)}>
        {t.label}
      </button>
    {/each}
  </nav>

  <div class="spacer" data-tauri-drag-region></div>

  <div class="tools">
    <button class="icon-btn" aria-label="Check for updates" title="Check for updates" disabled={busy} onclick={() => engine.engineCheck()}>
      <Icon name="refresh" />
    </button>
    <button class="icon-btn dl" aria-label={busy ? `Downloads ${Math.round(pct * 100)} percent` : "Downloads"} title="Downloads" onclick={() => app.go("home")}>
      {#if e?.play === "Updating" || e?.play === "Paused"}
        <svg class="ring" viewBox="0 0 36 36" aria-hidden="true">
          <circle cx="18" cy="18" r="15" class="track" />
          <circle cx="18" cy="18" r="15" class="val" style:stroke-dashoffset={94.2 * (1 - pct)} />
        </svg>
      {/if}
      <Icon name="download" />
    </button>
    <button
      class="icon-btn"
      aria-label={`Notifications${app.unread ? `, ${app.unread} unread` : ""}`}
      title="Notifications"
      aria-expanded={app.notificationsOpen}
      onclick={() => (app.notificationsOpen = !app.notificationsOpen)}
    >
      <Icon name="bell" />
      {#if app.unread}<span class="badge-dot">{app.unread}</span>{/if}
    </button>
    <Popover label="Language" width={200}>
      {#snippet trigger()}<Icon name="globe" />{/snippet}
      {#snippet children(close)}
        <div class="mi-head">Language</div>
        <button class="mi" role="menuitemradio" aria-checked="true" onclick={close}><span class="grow">English</span><Icon name="check" size={16} /></button>
        <div class="mi dim" aria-disabled="true">More languages with 1.3</div>
      {/snippet}
    </Popover>
    <button class="icon-btn" aria-label="Settings" title="Settings" aria-pressed={app.page === "settings"} onclick={() => app.go("settings")}>
      <Icon name="gear" />
    </button>
    <Popover label="Account menu" textTrigger width={268} bind:open={accountOpen} buttonClass="acct">
      {#snippet trigger()}
        <span class="avatar">{initials(app.session?.account.name)}</span>
        <span class="acct-name">{app.session?.account.name ?? "Sign in"}</span>
        <Icon name="chevDown" size={14} />
      {/snippet}
      {#snippet children(close)}
        <div class="mi-head">Saved accounts</div>
        {#each accounts as a}
          <button class="mi" role="menuitemradio" aria-checked={a.name === app.session?.account.name} onclick={() => switchTo(a.name, close)}>
            <span class="avatar sm">{a.avatar}</span><span class="grow">{a.name}</span>
            {#if a.name === app.session?.account.name}<Icon name="check" size={16} />{/if}
          </button>
        {/each}
        <button class="mi" onclick={() => { close(); app.session = null; }}><Icon name="plus" size={16} /><span class="grow">Add another account</span></button>
        <div class="mi-sep"></div>
        <button class="mi" onclick={() => { close(); app.go("account"); }}><Icon name="user" size={16} /><span class="grow">Account & characters</span></button>
        <button class="mi" onclick={() => { close(); app.go("stats"); }}><Icon name="chart" size={16} /><span class="grow">Stats</span></button>
        <div class="mi-sep"></div>
        <button class="mi" onclick={async () => { close(); await engine.authLogout(); app.session = null; }}><Icon name="logout" size={16} /><span class="grow">Sign out</span></button>
      {/snippet}
    </Popover>
  </div>

  <div class="win">
    <button class="wc" aria-label="Minimize" onclick={() => engine.windowAction("minimize")}><Icon name="minimize" size={14} /></button>
    <button class="wc" aria-label="Maximize" onclick={() => engine.windowAction("toggleMaximize")}><Icon name="maximize" size={12} /></button>
    <button class="wc close" aria-label="Close" onclick={onClose}><Icon name="close" size={14} /></button>
  </div>
</header>

<style>
  .bar {
    position: relative;
    z-index: 30;
    display: flex;
    align-items: center;
    gap: 6px;
    height: 52px;
    padding-left: 14px;
    background: linear-gradient(180deg, rgba(6, 6, 7, 0.86), rgba(6, 6, 7, 0.55));
    border-bottom: 1px solid var(--line);
    backdrop-filter: blur(12px);
  }
  .bar::after {
    content: "";
    position: absolute;
    left: 0;
    right: 0;
    bottom: -1px;
    height: 1px;
    background: linear-gradient(90deg, transparent, rgba(255, 190, 110, 0.55) 30%, rgba(255, 190, 110, 0.55) 70%, transparent);
    opacity: 0.5;
  }
  .brand { display: flex; align-items: center; gap: 10px; padding: 4px 10px 4px 0; border: 0; background: none; color: var(--gold-100); }
  .wm { font-family: var(--f-display); font-weight: 800; font-size: 0.95rem; letter-spacing: 0.2em; text-transform: uppercase; color: var(--gold-100); }
  .tabs { display: flex; height: 100%; margin-left: 18px; }
  .tab {
    position: relative;
    padding: 0 15px;
    border: 0;
    background: none;
    color: var(--text-2);
    font-family: var(--f-display);
    font-weight: 700;
    font-size: 0.8rem;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    transition: color var(--t-fast);
  }
  .tab:hover { color: var(--gold-50); }
  .tab::after {
    content: "";
    position: absolute;
    left: 50%;
    right: 50%;
    bottom: 0;
    height: 2px;
    background: var(--metal-gold);
    box-shadow: 0 0 12px rgba(255, 170, 80, 0.8);
    transition: left var(--t) var(--ease), right var(--t) var(--ease);
  }
  .tab.active { color: var(--gold-50); }
  .tab.active::after { left: 14px; right: 14px; }
  .tab.active::before {
    content: "";
    position: absolute;
    left: 50%;
    bottom: -4px;
    width: 7px;
    height: 7px;
    transform: translateX(-50%) rotate(45deg);
    background: var(--gold-200);
    box-shadow: 0 0 10px rgba(255, 170, 80, 0.9);
  }
  .spacer { flex: 1; align-self: stretch; }
  .tools { display: flex; align-items: center; gap: 2px; }
  .dl { position: relative; }
  .ring { position: absolute; inset: 0; width: 34px; height: 34px; transform: rotate(-90deg); }
  .ring circle { fill: none; stroke-width: 2.2; }
  .ring .track { stroke: rgba(255, 220, 160, 0.12); }
  .ring .val { stroke: var(--ember-400); stroke-dasharray: 94.2; stroke-linecap: round; transition: stroke-dashoffset 0.3s; filter: drop-shadow(0 0 3px rgba(255, 140, 60, 0.9)); }
  :global(.acct) {
    display: flex;
    align-items: center;
    gap: 8px;
    margin-left: 6px;
    padding: 3px 10px 3px 3px;
    border: 1px solid var(--line);
    border-radius: 999px;
    background: rgba(255, 230, 180, 0.04);
    color: var(--text);
    font-size: 0.82rem;
    font-weight: 600;
  }
  :global(.acct:hover) { border-color: var(--line-strong); background: rgba(255, 230, 180, 0.08); }
  .acct-name { max-width: 110px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  :global(.avatar) {
    display: inline-grid;
    place-items: center;
    width: 28px;
    height: 28px;
    border-radius: 50%;
    background: radial-gradient(circle at 35% 30%, #6a3b15, #23140a);
    border: 1.5px solid var(--gold-400);
    color: var(--gold-100);
    font-family: var(--f-display);
    font-weight: 800;
    font-size: 0.8rem;
    flex: none;
  }
  :global(.avatar.sm) { width: 22px; height: 22px; font-size: 0.7rem; }
  .win { display: flex; align-self: stretch; margin-left: 10px; border-left: 1px solid var(--line); }
  .wc { width: 44px; border: 0; background: none; color: var(--text-2); display: grid; place-items: center; transition: background var(--t-fast), color var(--t-fast); }
  .wc:hover { background: rgba(255, 255, 255, 0.07); color: var(--text); }
  .wc.close:hover { background: #b3261e; color: #fff; }
  @media (max-width: 1180px) {
    .tab { padding: 0 10px; letter-spacing: 0.1em; }
    .acct-name { display: none; }
    .wm { display: none; }
  }
</style>
