<script lang="ts">
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import { ago } from "$lib/format";
  import Icon from "./Icon.svelte";
  const e = $derived(app.engine);
  const op = $derived(
    e?.play === "Updating" ? "Updating client" :
    e?.play === "Paused" ? "Update paused" :
    e?.play === "Checking" ? "Checking files" :
    e?.play === "GameRunning" ? "Game running" :
    e?.play === "Error" ? "Last operation failed" :
    e?.play === "UpdateAvailable" ? "Update available" : "Idle",
  );
</script>

<footer class="sf">
  <span class="it"><span class="dot" class:ok={!!app.session && !app.session.offline} class:warn={!app.session}></span>{app.session ? (app.session.offline ? "Offline mode" : "Feed connected · LAN") : "Signed out"}</span>
  <span class="sl">/</span>
  <span class="it">{op}</span>
  <span class="sl hide-s">/</span>
  <span class="it dim hide-s">{e?.channel === "test" ? "PTR" : "Live"} · {e?.profile === "hd" ? "Ultra-HD" : "Standard"}{#if e?.lastVerifiedAt} · verified {ago(e.lastVerifiedAt, app.now)}{/if}</span>
  <span class="grow"></span>
  {#if app.launcherUpdate?.available}
    <button class="lnk upd" onclick={() => (app.dialog = { kind: "launcher-update" })}><Icon name="spark" size={13} />Launcher {app.launcherUpdate.version} ready</button>
    <span class="sl">/</span>
  {/if}
  <button class="lnk" onclick={() => engine.openExternal("support")}>Support <Icon name="external" size={12} /></button>
  <span class="sl">/</span>
  <span class="it dim num">v{app.boot?.version ?? "0.2.0"}</span>
</footer>

<style>
  .sf { position: relative; z-index: 20; display: flex; align-items: center; gap: 10px; height: 30px; padding: 0 16px; font-size: 0.74rem; color: var(--text-2); background: rgba(4, 4, 5, 0.86); border-top: 1px solid var(--line); }
  .it { display: inline-flex; align-items: center; gap: 7px; white-space: nowrap; }
  .dim { color: var(--text-3); }
  .sl { color: var(--text-4); }
  .grow { flex: 1; }
  .lnk { display: inline-flex; align-items: center; gap: 5px; border: 0; background: none; color: var(--text-2); font-size: 0.74rem; padding: 0; }
  .lnk:hover { color: var(--gold-100); }
  .upd { color: var(--ember-200); }
  @media (max-width: 1100px) { .hide-s { display: none; } }
</style>
