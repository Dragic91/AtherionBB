<script lang="ts">
  // Welcome / sign-in / register (Kalibros parity, LAUNCHER.md addendum). Password is sent once
  // and never stored; saved accounts are DPAPI sessions, one click to continue.
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { CommandError, SavedAccount } from "$lib/engine";
  import { ago } from "$lib/format";
  import { onMount } from "svelte";
  import { fly } from "svelte/transition";
  import Icon from "./Icon.svelte";
  import Logo from "./Logo.svelte";

  let mode = $state<"signin" | "register">("signin");
  let account = $state(app.settings?.lastAccountName ?? "");
  let password = $state("");
  let email = $state("");
  let confirm = $state("");
  let remember = $state(true);
  let busy = $state(false);
  let error = $state<CommandError | null>(null);
  let saved = $state<SavedAccount[]>([]);
  let showPw = $state(false);
  onMount(() => void engine.accountsSaved().then((a) => (saved = a)));

  async function submit(e: SubmitEvent) {
    e.preventDefault();
    busy = true;
    error = null;
    try {
      app.session = mode === "signin" ? await engine.authLogin(account, password, remember) : await engine.authRegister(account, email, password, confirm);
      password = "";
      confirm = "";
      app.toast("success", `Welcome back, ${app.session.account.name}`);
    } catch (err) {
      error = err as CommandError;
    } finally {
      busy = false;
    }
  }
  async function quick(name: string) {
    busy = true;
    app.session = await engine.accountSwitch(name);
    busy = false;
  }
</script>

<div class="welcome">
  <header class="drag" data-tauri-drag-region>
    <span class="dim small">Bronzebeard Launcher {app.boot?.version}</span>
    <span class="grow"></span>
    <button class="wc" aria-label="Minimize" onclick={() => engine.windowAction("minimize")}><Icon name="minimize" size={14} /></button>
    <button class="wc close" aria-label="Close" onclick={() => engine.windowAction("close")}><Icon name="close" size={14} /></button>
  </header>

  <main class="stage" id="main" tabindex="-1">
    <div class="hero" in:fly={{ y: 20, duration: 700 }}>
      <Logo width={520} animate={!app.reducedMotion && !app.freeze} />
      <p class="tagline serif-tag">The forge is lit. The mountain remembers.</p>
      {#if app.realm}
        <div class="realm-chip"><span class="dot" class:ok={app.realm.online === "online"} class:err={app.realm.online === "offline"} class:pulse={app.realm.online === "online"}></span>{app.realm.name} · {app.realm.online === "online" ? `${app.realm.playersOnline} adventurers online` : "offline"}</div>
      {/if}
    </div>

    <section class="card panel strong ornate" aria-labelledby="wh" in:fly={{ y: 24, duration: 600, delay: 150 }}>
      <div class="tabs" role="tablist" aria-label="Account">
        <button role="tab" aria-selected={mode === "signin"} onclick={() => { mode = "signin"; error = null; }}>Sign in</button>
        <button role="tab" aria-selected={mode === "register"} onclick={() => { mode = "register"; error = null; }}>Create account</button>
      </div>
      <h1 id="wh" class="sr-only">{mode === "signin" ? "Sign in" : "Create account"}</h1>

      {#if mode === "signin" && saved.length}
        <div class="saved">
          <div class="pk-l">Continue as</div>
          {#each saved.slice(0, 3) as s}
            <button class="sv" onclick={() => quick(s.name)} disabled={busy}>
              <span class="avatar">{s.avatar}</span>
              <span class="svt"><b>{s.name}</b><span>Last used {ago(s.lastUsed)}</span></span>
              <Icon name="chevRight" size={16} />
            </button>
          {/each}
          <div class="or"><span>or sign in with another account</span></div>
        </div>
      {/if}

      <form onsubmit={submit} novalidate>
        <div class="field">
          <label for="acc">Account name</label>
          <input id="acc" class="input" autocomplete="username" bind:value={account} aria-invalid={error?.code === "BB-REG-NAME" || error?.code === "BB-AUTH-EMPTY"} />
        </div>
        {#if mode === "register"}
          <div class="field">
            <label for="em">Email</label>
            <input id="em" class="input" type="email" autocomplete="email" bind:value={email} aria-invalid={error?.code === "BB-REG-EMAIL"} />
          </div>
        {/if}
        <div class="field">
          <label for="pw">Password</label>
          <div class="pw">
            <input id="pw" class="input" type={showPw ? "text" : "password"} autocomplete={mode === "signin" ? "current-password" : "new-password"} bind:value={password} aria-invalid={error?.code === "BB-AUTH-401" || error?.code === "BB-REG-PASS"} />
            <button type="button" class="icon-btn" aria-label={showPw ? "Hide password" : "Show password"} aria-pressed={showPw} onclick={() => (showPw = !showPw)}><Icon name="eye" size={16} /></button>
          </div>
        </div>
        {#if mode === "register"}
          <div class="field">
            <label for="pw2">Confirm password</label>
            <input id="pw2" class="input" type="password" autocomplete="new-password" bind:value={confirm} aria-invalid={error?.code === "BB-REG-MATCH"} />
          </div>
        {/if}
        {#if error}<p class="error-text" role="alert"><Icon name="alert" size={14} /> {error.message}</p>{/if}
        {#if mode === "signin"}
          <label class="chk"><input type="checkbox" bind:checked={remember} /> Keep me signed in on this PC</label>
        {/if}
        <button class="btn gold lg submit" disabled={busy}>{busy ? "Please wait…" : mode === "signin" ? "Sign in" : "Create account"}</button>
        <p class="fine dim">Your password is sent once over TLS and never stored. Sessions are protected with Windows DPAPI.</p>
      </form>
      <div class="foot">
        <button class="lnk" onclick={() => engine.openExternal("support")}>Forgot password?</button>
        <button class="lnk" onclick={() => { app.session = { account: { id: 0, name: "OFFLINE" }, expiresAt: "", feedToken: { channels: ["stable"], expiresAt: "" }, deviceName: "", offline: true }; }}>Play offline</button>
      </div>
    </section>
  </main>
</div>

<style>
  .welcome { position: relative; z-index: 1; height: 100vh; display: flex; flex-direction: column; }
  .drag { display: flex; align-items: center; height: 40px; padding-left: 16px; }
  .small { font-size: 0.74rem; }
  .grow { flex: 1; }
  .wc { width: 44px; height: 40px; border: 0; background: none; color: var(--text-2); display: grid; place-items: center; }
  .wc:hover { background: rgba(255, 255, 255, 0.07); color: var(--text); }
  .wc.close:hover { background: #b3261e; color: #fff; }
  .stage { flex: 1; display: grid; grid-template-columns: 1fr 400px; align-items: center; gap: 40px; padding: 0 64px 40px; min-height: 0; }
  .hero { display: grid; justify-items: center; gap: 8px; filter: drop-shadow(0 20px 40px rgba(0, 0, 0, 0.7)); }
  .hero :global(svg) { max-width: 100%; height: auto; }
  .tagline { font-size: 1.5rem; color: #eadcc4; text-shadow: 0 2px 12px rgba(0, 0, 0, 0.9); margin: 0; }
  .realm-chip { display: inline-flex; align-items: center; gap: 9px; margin-top: 10px; padding: 7px 14px; border-radius: 999px; background: rgba(0, 0, 0, 0.5); border: 1px solid var(--line); font-size: 0.8rem; color: var(--text-2); backdrop-filter: blur(6px); }
  .card { padding: 22px 24px 18px; display: grid; gap: 14px; max-height: calc(100vh - 80px); overflow-y: auto; }
  .tabs { display: flex; gap: 4px; padding: 3px; border-radius: 9px; background: rgba(0, 0, 0, 0.4); border: 1px solid var(--line); }
  .tabs button { flex: 1; height: 34px; border: 0; border-radius: 7px; background: none; color: var(--text-2); font-family: var(--f-display); font-weight: 700; letter-spacing: 0.1em; text-transform: uppercase; font-size: 0.78rem; }
  .tabs button[aria-selected="true"] { background: rgba(255, 220, 160, 0.12); color: var(--gold-50); box-shadow: inset 0 0 0 1px var(--line-strong); }
  .saved { display: grid; gap: 6px; }
  .pk-l { font-size: 0.64rem; font-weight: 750; letter-spacing: 0.18em; text-transform: uppercase; color: var(--text-3); }
  .sv { display: flex; align-items: center; gap: 12px; padding: 8px 10px; border-radius: 9px; border: 1px solid var(--line); background: rgba(255, 230, 180, 0.03); color: var(--text-2); text-align: left; }
  .sv:hover { border-color: var(--gold-300); background: rgba(255, 220, 160, 0.07); }
  .svt { flex: 1; display: grid; font-size: 0.74rem; color: var(--text-3); }
  .svt b { font-size: 0.9rem; color: var(--text); }
  .or { display: flex; align-items: center; gap: 10px; margin-top: 6px; font-size: 0.72rem; color: var(--text-3); }
  .or::before, .or::after { content: ""; flex: 1; height: 1px; background: var(--line); }
  form { display: grid; gap: 12px; }
  .pw { display: flex; gap: 6px; }
  .pw .icon-btn { border-color: var(--line); height: 38px; width: 38px; flex: none; }
  .error-text { display: flex; align-items: center; gap: 6px; margin: 0; }
  .chk { display: flex; align-items: center; gap: 8px; font-size: 0.84rem; color: var(--text-2); }
  .chk input { accent-color: var(--gold-400); width: 16px; height: 16px; }
  .submit { width: 100%; --h: 48px; font-size: 1rem; }
  .fine { font-size: 0.72rem; margin: 0; text-align: center; }
  .foot { display: flex; justify-content: space-between; border-top: 1px solid var(--line); padding-top: 12px; }
  .lnk { border: 0; background: none; color: var(--gold-200); font-size: 0.8rem; padding: 0; }
  .lnk:hover { color: var(--gold-50); text-decoration: underline; text-underline-offset: 3px; }
  @media (max-width: 1180px) {
    .stage { grid-template-columns: 1fr 360px; padding: 0 36px 30px; gap: 24px; }
    .tagline { font-size: 1.25rem; }
  }
</style>
