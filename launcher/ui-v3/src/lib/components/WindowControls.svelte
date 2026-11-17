<script lang="ts">
  import { t } from "$lib/i18n";
  // Small minimise / maximise / close glyphs in the top-right corner (as in the Battle.net app).
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import Icon from "./Icon.svelte";
  async function onClose() {
    if (app.settings?.closeBehavior === "ask") app.dialog = { kind: "close-prompt" };
    else await engine.windowAction("close");
  }
</script>

<div class="win" data-tauri-drag-region>
  <button class="wc" aria-label={t("win.minimize")} onclick={() => engine.windowAction("minimize")}><Icon name="minimize" size={13} /></button>
  <button class="wc" aria-label={app.maximized ? t("win.restore") : t("win.maximize")} title={app.maximized ? t("win.restore") : t("win.maximize")} onclick={() => engine.windowAction("toggleMaximize")}><Icon name={app.maximized ? "copy" : "maximize"} size={11} /></button>
  <button class="wc close" aria-label={t("win.close")} onclick={onClose}><Icon name="close" size={14} /></button>
</div>

<style>
  .win { position: fixed; top: 0; right: 0; z-index: 90; display: flex; height: 22px; }
  .wc { width: 38px; height: 22px; padding: 0; border: 0; background: none; color: var(--text-3); display: grid; place-items: center; }
  .wc:hover { background: rgba(255, 255, 255, 0.08); color: var(--text); }
  .wc.close:hover { background: #c42b1c; color: #fff; }
</style>
