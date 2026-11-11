<script lang="ts">
  import { app } from "$lib/app.svelte";
  import { clock } from "$lib/format";
  import Icon from "./Icon.svelte";
  let dismissed = $state(false);
  const m = $derived(app.maintenance);
  const left = $derived(m ? Math.max(0, (m.startsAt - app.now) / 1000) : 0);
</script>

{#if m && !dismissed && !app.settings?.dismissedNotices.includes(m.id)}
  <div class="mb" role="status">
    <span class="ico"><Icon name="clock" size={16} /></span>
    <strong>{m.title}</strong>
    <span class="msg">{m.message} Downtime about {m.durationMin} min.</span>
    <span class="cd num">Restart in <b>{clock(left)}</b></span>
    <button class="icon-btn" aria-label="Dismiss maintenance notice" onclick={() => (dismissed = true)}><Icon name="close" size={14} /></button>
  </div>
{/if}

<style>
  .mb { position: relative; z-index: 25; display: flex; align-items: center; gap: 12px; height: 36px; padding: 0 8px 0 16px; font-size: 0.8rem; color: #fde8b8; background: linear-gradient(90deg, rgba(120, 72, 10, 0.92), rgba(70, 40, 8, 0.86) 60%, rgba(40, 24, 6, 0.8)); border-bottom: 1px solid rgba(240, 192, 79, 0.4); }
  .ico { color: var(--warn); display: grid; }
  strong { font-weight: 700; color: #fff1cc; white-space: nowrap; }
  .msg { color: #f0d8a6; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; flex: 1; min-width: 0; }
  .cd { white-space: nowrap; }
  .cd b { font-family: var(--f-mono); color: #fff; font-weight: 400; padding: 1px 6px; border-radius: 4px; background: rgba(0, 0, 0, 0.35); }
  .mb .icon-btn { width: 28px; height: 28px; color: #f0d8a6; }
</style>
