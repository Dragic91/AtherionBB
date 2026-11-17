<script lang="ts">
  // Footer status line (Conquest-style layout): realm state and client version left, support and launcher version right.
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import { t, tn } from "$lib/i18n";
  import Icon from "./Icon.svelte";

  const r = $derived(app.realm);
  const state = $derived(!r ? "unknown" : r.online === "online" ? "online" : r.online === "offline" ? "offline" : "partial");
  const realmText = $derived(!r ? t("game.checkingRealm") : r.online === "online" ? (r.source === "tcp-probe" ? t("game.realmOnline") : `${t("game.realmOnline")} · ${tn("game.playing", r.playersOnline)}`) : r.online === "login-only" ? t("realm.loginOnly") : r.online === "offline" ? t("game.realmOffline") : t("game.realmUnknown"));
</script>

<section class="status" aria-label={t("shell.statusBar")}>
  <div class="side">
    <span class="dot {state}" aria-hidden="true"></span>
    <span>{realmText}</span>
    <span class="sep" aria-hidden="true">/</span>
    <span class="num">{t("play.version", { v: app.engine?.installedVersion ?? "—" })}</span>
  </div>
  <div class="side">
    <button class="lnk" onclick={() => engine.openExternal("support")}>{t("menu.support")} <Icon name="external" size={11} /></button>
    <span class="sep" aria-hidden="true">/</span>
    <span class="num">{t("common.launcherVersion", { v: app.boot?.version ?? "" })}</span>
  </div>
</section>

<style>
  .status { flex: none; display: flex; align-items: center; justify-content: space-between; gap: 12px; height: 32px; margin-right: 12px; border-top: 1px solid var(--line); color: var(--text-3); font-size: 0.76rem; }
  .side { display: flex; align-items: center; gap: 9px; min-width: 0; white-space: nowrap; }
  .sep { color: var(--text-4); }
  .dot { width: 6px; height: 6px; border-radius: 50%; background: var(--text-4); }
  .dot.online { background: var(--ok); box-shadow: 0 0 6px color-mix(in srgb, var(--ok) 50%, transparent); }
  .dot.partial { background: var(--warn); }
  .dot.offline { background: var(--err); }
  .lnk { display: inline-flex; align-items: center; gap: 5px; padding: 0; border: 0; background: none; color: var(--text-3); font-size: inherit; }
  .lnk:hover { color: var(--text); }
</style>
