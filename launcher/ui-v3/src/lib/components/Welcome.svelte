<script lang="ts">
  import { t, tn } from "$lib/i18n";
  import Avatar from "$lib/components/Avatar.svelte";
  // Welcome / sign-in / register (Kalibros parity, LAUNCHER.md addendum). Password is sent once
  // and never stored; saved accounts are DPAPI sessions, one click to continue.
  import { IRONFORGE_LOOP } from "$lib/art";
  import HeroVideo from "./HeroVideo.svelte";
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
  let remember = $state(app.settings?.rememberLogin ?? true);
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
      app.toast("success", t("welcome.back", { name: app.session.account.name }));
    } catch (err) {
      error = err as CommandError;
    } finally {
      busy = false;
    }
  }
  async function quick(name: string) {
    busy = true;
    error = null;
    try {
      app.session = await engine.accountSwitch(name);
    } catch (err) {
      error = err as CommandError;
      saved = await engine.accountsSaved();
    } finally {
      busy = false;
    }
  }
</script>

<div class="welcome">
  <div class="bg" aria-hidden="true"><HeroVideo loop={IRONFORGE_LOOP} position="60% 50%" /><div class="art-shade"></div></div>
  <header class="drag" data-tauri-drag-region></header>

  <main class="stage" id="main" tabindex="-1">
    <section class="card" aria-labelledby="wh" in:fly={{ y: 8, duration: app.reducedMotion ? 0 : 200 }}>
      <div class="brand"><Logo variant="emblem" size={124} align="center" /></div>
      <div class="tabs" role="tablist" aria-label={t("welcome.account")}>
        <button role="tab" aria-selected={mode === "signin"} onclick={() => { mode = "signin"; error = null; }}>{t("welcome.login")}</button>
        <button role="tab" aria-selected={mode === "register"} onclick={() => { mode = "register"; error = null; }}>{t("welcome.create")}</button>
      </div>
      <h1 id="wh" class="sr-only">{mode === "signin" ? t("welcome.login") : t("welcome.create")}</h1>

      {#if mode === "signin" && saved.length}
        <div class="saved">
          <div class="caps lbl">{t("welcome.continueAs")}</div>
          {#each saved.slice(0, 3) as s}
            <button class="sv" onclick={() => quick(s.name)} disabled={busy}>
              <span class="av"><Avatar size={18} /></span>
              <span class="svt"><b>{s.name}</b><span>{t("welcome.lastUsed", { ago: ago(s.lastUsed) })}</span></span>
              <Icon name="chevRight" size={18} />
            </button>
          {/each}
          <div class="or"><span>{t("welcome.orOther")}</span></div>
        </div>
      {/if}

      <form onsubmit={submit} novalidate>
        <div class="field">
          <label for="acc">{t("welcome.accountName")}</label>
          <input id="acc" class="input" autocomplete="username" bind:value={account} aria-invalid={error?.code === "BB-REG-NAME" || error?.code === "BB-AUTH-EMPTY"} />
        </div>
        {#if mode === "register"}
          <div class="field">
            <label for="em">{t("welcome.email")}</label>
            <input id="em" class="input" type="email" autocomplete="email" bind:value={email} aria-invalid={error?.code === "BB-REG-EMAIL"} />
          </div>
        {/if}
        <div class="field">
          <label for="pw">{t("welcome.password")}</label>
          <div class="pw">
            <input id="pw" class="input" type={showPw ? "text" : "password"} autocomplete={mode === "signin" ? "current-password" : "new-password"} bind:value={password} aria-invalid={error?.code === "BB-AUTH-401" || error?.code === "BB-REG-PASS"} />
            <button type="button" class="icon-btn eye" aria-label={showPw ? t("welcome.hidePw") : t("welcome.showPw")} aria-pressed={showPw} onclick={() => (showPw = !showPw)}><Icon name="eye" size={17} /></button>
          </div>
        </div>
        {#if mode === "register"}
          <div class="field">
            <label for="pw2">{t("welcome.confirmPw")}</label>
            <input id="pw2" class="input" type="password" autocomplete="new-password" bind:value={confirm} aria-invalid={error?.code === "BB-REG-MATCH"} />
          </div>
        {/if}
        {#if error}<p class="error-text" role="alert"><Icon name="alert" size={15} /> {error.message}</p>{/if}
        {#if mode === "signin"}
          <label class="chk"><input type="checkbox" bind:checked={remember} /> {t("welcome.keepLoggedIn")}</label>
        {/if}
        <button class="btn primary lg submit" disabled={busy}>{busy ? t("common.pleaseWait") : mode === "signin" ? t("play.login") : t("welcome.createBtn")}</button>
      </form>
      <div class="foot">
        <button class="lnk" onclick={() => engine.openExternal("support")}>{t("welcome.cantLogin")}</button>
        <button class="lnk" onclick={() => { app.session = { account: { id: 0, name: "OFFLINE" }, expiresAt: "", feedToken: { channels: ["stable"], expiresAt: "" }, deviceName: "", offline: true }; }}>{t("play.offlineAria")}</button>
      </div>
      <p class="fine">{t("welcome.fine")}<span class="ver num">{t("common.launcherVersion", { v: app.boot?.version ?? "" })}</span></p>
    </section>

    <aside class="art" aria-label={t("realm.status")}>
      {#if app.realm}
        <div class="realm-chip"><span class="dot" class:ok={app.realm.online === "online"} class:err={app.realm.online === "offline"}></span>{app.realm.name} · {app.realm.online === "online" ? (app.realm.source === "tcp-probe" ? t("realm.online") : tn("realm.playingNow", app.realm.playersOnline)) : t("realm.offline")}</div>
      {/if}
    </aside>
  </main>
</div>

<style>
  .welcome { position: relative; height: 100vh; display: flex; flex-direction: column; background: var(--ink-0); isolation: isolate; }
  .bg { position: absolute; inset: 0; z-index: -1; }
  .drag { position: absolute; inset: 0 120px auto 0; height: 22px; z-index: 2; }
  .stage { flex: 1; display: grid; grid-template-columns: 420px 1fr; min-height: 0; }
  .card { display: flex; flex-direction: column; gap: 16px; padding: 44px 40px 20px; overflow-y: auto; background: color-mix(in srgb, var(--bg) 96%, transparent); box-shadow: 1px 0 0 var(--line), 24px 0 48px rgba(0, 0, 0, 0.35); }
  .brand { margin-bottom: 8px; }
  .tabs { display: flex; gap: 24px; border-bottom: 1px solid var(--line-2); }
  .tabs button { position: relative; height: 38px; padding: 0; border: 0; background: none; color: var(--text-2); font-family: var(--f-head); font-weight: 600; font-size: 0.92rem; letter-spacing: 0.05em; text-transform: uppercase; }
  .tabs button:hover { color: var(--text); }
  .tabs button[aria-selected="true"] { color: var(--text); }
  .tabs button[aria-selected="true"]::after { content: ""; position: absolute; left: 0; right: 0; bottom: -1px; height: 2px; background: var(--accent); }
  .saved { display: grid; gap: 6px; }
  .lbl { color: var(--text-3); font-size: 0.76rem; }
  .sv { display: flex; align-items: center; gap: 12px; padding: 10px 12px; border: 0; border-radius: var(--r-xs); background: var(--surface); color: var(--text-2); text-align: left; }
  .sv:hover { background: var(--control); }
  .av { display: grid; place-items: center; width: 34px; height: 34px; border-radius: 50%; background: var(--avatar-bg); color: #fff; font-weight: 700; }
  .svt { flex: 1; display: grid; font-size: 0.82rem; color: var(--text-3); }
  .svt b { font-size: 0.98rem; color: var(--link); font-weight: 500; }
  .or { display: flex; align-items: center; gap: 10px; margin-top: 8px; font-size: 0.8rem; color: var(--text-3); }
  .or::before, .or::after { content: ""; flex: 1; height: 1px; background: var(--line-2); }
  form { display: grid; gap: 14px; }
  .input { height: 42px; }
  .pw { position: relative; }
  .pw .input { padding-right: 44px; }
  .eye { position: absolute; right: 5px; top: 5px; }
  .error-text { display: flex; align-items: center; gap: 6px; margin: 0; }
  .chk { display: flex; align-items: center; gap: 8px; font-size: 0.92rem; color: var(--text-2); }
  .chk input { accent-color: var(--primary); width: 16px; height: 16px; }
  .submit { width: 100%; --h: 46px; font-size: 1.05rem; }
  .foot { display: flex; justify-content: space-between; }
  .lnk { border: 0; background: none; color: var(--link); font-size: 0.92rem; padding: 0; }
  .lnk:hover { color: #fff; text-decoration: underline; }
  .fine { display: grid; gap: 6px; font-size: 0.78rem; margin: auto 0 0; padding-top: 8px; color: var(--text-3); }
  .art { position: relative; }
  .art-shade { position: absolute; inset: 0; background: linear-gradient(180deg, color-mix(in srgb, var(--scrim) 45%, transparent) 0%, transparent 22%, transparent 70%, color-mix(in srgb, var(--scrim) 65%, transparent) 100%); }

  .realm-chip { position: absolute; left: 24px; bottom: 24px; backdrop-filter: blur(6px); display: inline-flex; align-items: center; gap: 9px; padding: 7px 12px; border-radius: var(--r-xs); background: color-mix(in srgb, var(--scrim) 80%, transparent); font-size: 0.88rem; color: var(--text); }
  .ver { font-size: 0.72rem; color: var(--text-4); }
  @media (max-width: 1100px) { .stage { grid-template-columns: 380px 1fr; } .card { padding: 36px 30px 20px; } }
</style>
