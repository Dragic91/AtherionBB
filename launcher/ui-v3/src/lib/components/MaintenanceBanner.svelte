<script lang="ts">
  import { t } from "$lib/i18n";
  import { app } from "$lib/app.svelte";
  import { clock } from "$lib/format";
  import Icon from "./Icon.svelte";
  let dismissed = $state(false);
  const m = $derived(app.maintenance);
  const left = $derived(m ? Math.max(0, (m.startsAt - app.now) / 1000) : 0);
</script>

{#if m && !dismissed && !app.settings?.dismissedNotices.includes(m.id)}
  <div class="mb" role="status">
    <Icon name="clock" size={17} />
    <strong>{m.title}</strong>
    <span class="msg">{m.message} {t("maint.downtime", { n: m.durationMin })}</span>
    <span class="cd num">{t("maint.restartIn")} <b>{clock(left)}</b></span>
    <button class="icon-btn" aria-label={t("maint.dismiss")} onclick={() => (dismissed = true)}><Icon name="close" size={15} /></button>
  </div>
{/if}

<style>
  .mb { display: flex; align-items: center; gap: 12px; height: 38px; margin: 10px 12px 0 0; padding: 0 4px 0 14px; border-radius: var(--r-s); border-left: 3px solid var(--warn); background: var(--surface); font-size: 0.9rem; color: var(--text-2); flex: none; }
  .mb > :global(svg) { color: var(--warn); flex: none; }
  strong { font-weight: 600; color: var(--text); white-space: nowrap; }
  .msg { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; flex: 1; min-width: 0; }
  .cd { white-space: nowrap; }
  .cd b { color: var(--text); font-weight: 600; }
  .icon-btn { width: 30px; height: 30px; }
</style>
