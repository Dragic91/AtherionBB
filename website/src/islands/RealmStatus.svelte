<script lang="ts">
  // Status page island (WEBSITE §2.3.7): big beacon, players, uptime, build, last checked, 24 h / 7 d strip.
  import { onMount } from 'svelte';
  import { t } from '../i18n/index.ts';
  import { request } from './api.ts';
  import { beaconLabel, beaconState, formatUptime, type BeaconLabels, type BeaconState, type RealmStatus } from '../lib/status.ts';

  interface Props { maintenance: Array<{ title: string; href: string; start: string; end: string }> }
  let { maintenance }: Props = $props();
  const labels: BeaconLabels = { online: t('status.online'), loginOnly: t('status.loginOnly'), offline: t('status.offline'), unknown: t('status.unknown'), checking: t('status.checking'), players: t('status.players') };
  let status = $state<RealmStatus | null>(null);
  let state = $state<BeaconState>('checking');
  let checkedAt = $state<Date | null>(null);
  let range = $state<'24h' | '7d'>('24h');
  let hist = $state<{ step: number; points: Array<{ t: string; online: boolean; playersOnline: number }> } | null>(null);
  let histError = $state(false);
  const active = $derived(maintenance.filter((m) => Date.parse(m.end) > Date.now()));

  async function refresh() {
    try { status = await request<RealmStatus>('GET', '/realm/status'); } catch { status = null; }
    state = beaconState(status);
    checkedAt = new Date();
  }
  async function loadHistory() {
    try { hist = await request('GET', `/realm/status/history?range=${range}`); histError = false; } catch { hist = null; histError = true; }
  }
  onMount(() => {
    refresh();
    loadHistory();
    const id = setInterval(() => { if (document.visibilityState === 'visible') refresh(); }, 60_000);
    return () => clearInterval(id);
  });
  function setRange(r: '24h' | '7d') { range = r; loadHistory(); }
  function onTabKey(e: KeyboardEvent) {
    if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') { e.preventDefault(); const r = range === '24h' ? '7d' : '24h'; setRange(r); document.getElementById(`tab-${r}`)?.focus(); }
  }
  const pct = $derived(hist ? Math.round((100 * hist.points.filter((p) => p.online).length) / Math.max(1, hist.points.length)) : 0);
</script>

{#each active as m}
  <div class="notice notice--warn maint" role="note"><p><strong>Planned maintenance:</strong> <a href={m.href}>{m.title}</a> — {new Date(m.start).toLocaleString()} to {new Date(m.end).toLocaleString()}</p></div>
{/each}

<div class="status-hero" data-state={state} data-testid="status-hero">
  <div class="disc" aria-hidden="true"><span class="disc__core"></span></div>
  <div>
    <p class="status-label" role="status" aria-live="polite" data-testid="status-label">{beaconLabel(state, undefined, labels)}</p>
    {#if state === 'unknown'}<p class="muted">{t('status.apiDown')}</p>{/if}
    <dl class="kv">
      <dt>Players online</dt><dd class="num" data-testid="status-players">{state === 'online' ? status?.playersOnline : '—'}</dd>
      <dt>{t('status.uptime')}</dt><dd class="num">{state === 'online' && status ? formatUptime(status.uptimeSec) : '—'}</dd>
      <dt>{t('status.build')}</dt><dd class="num">{status?.build ?? 12340}</dd>
      <dt>Last checked</dt><dd>{checkedAt ? checkedAt.toLocaleTimeString() : '—'}</dd>
    </dl>
    <button class="btn btn--small btn--secondary" type="button" onclick={refresh}>Check now</button>
  </div>
</div>

<section class="history" aria-labelledby="hist-h">
  <h2 id="hist-h">Uptime history</h2>
  <div class="tabs__list" role="tablist" aria-label="History range">
    <button id="tab-24h" class="tabs__tab" role="tab" aria-selected={range === '24h'} aria-controls="hist-panel" tabindex={range === '24h' ? 0 : -1} onclick={() => setRange('24h')} onkeydown={onTabKey}>{t('status.history24h')}</button>
    <button id="tab-7d" class="tabs__tab" role="tab" aria-selected={range === '7d'} aria-controls="hist-panel" tabindex={range === '7d' ? 0 : -1} onclick={() => setRange('7d')} onkeydown={onTabKey}>{t('status.history7d')}</button>
  </div>
  <div id="hist-panel" role="tabpanel" aria-labelledby={`tab-${range}`}>
    {#if histError}<p class="muted">{t('status.historyUnavailable')}</p>
    {:else if hist}
      <p class="meta">{pct}% online · one bar per {hist.step >= 3600 ? 'hour' : '10 minutes'}</p>
      <svg class="strip" viewBox={`0 0 ${hist.points.length * 4} 32`} preserveAspectRatio="none" role="img" aria-label={`${pct}% online in the selected range`}>
        {#each hist.points as p, i}<rect x={i * 4} y="0" width="3" height="32" class={p.online ? 'up' : 'down'}><title>{new Date(p.t).toLocaleString()}: {p.online ? `${p.playersOnline} online` : 'offline'}</title></rect>{/each}
      </svg>
    {:else}<p>{t('form.working')}</p>{/if}
  </div>
</section>

<style>
  .status-hero { display: grid; gap: var(--bb-space-8); align-items: center; padding: var(--bb-space-8); background: var(--bb-surface-card); border: 1px solid var(--bb-surface-border); border-radius: var(--bb-radius-lg); }
  @media (min-width: 768px) { .status-hero { grid-template-columns: auto 1fr; } }
  .disc { width: 96px; height: 96px; border-radius: 50%; display: grid; place-items: center; background: radial-gradient(circle at 35% 30%, #3A3F45, #1A1C1F); border: 2px solid var(--bb-brand-bronze-400); }
  .disc__core { width: 36px; height: 36px; border-radius: 50%; background: var(--bb-surface-muted); }
  [data-state='online'] .disc__core { background: var(--bb-surface-ok); box-shadow: 0 0 0 6px rgb(167 240 232 / .2), 0 0 24px rgb(79 209 197 / .55); animation: bb-pulse 2.4s var(--bb-motion-ease) infinite; }
  [data-state='login-only'] .disc__core { background: var(--bb-surface-warn); }
  [data-state='unknown'] .disc, [data-state='checking'] .disc { border-style: dashed; }
  [data-state='unknown'] .disc__core, [data-state='checking'] .disc__core { background: transparent; border: 2px dashed var(--bb-surface-muted); }
  .status-label { font-family: var(--bb-font-heading); font-size: var(--bb-size-3xl); font-weight: 700; margin: 0 0 var(--bb-space-2); color: var(--bb-surface-text-2); }
  [data-state='online'] .status-label { color: var(--bb-surface-ok); }
  [data-state='login-only'] .status-label { color: var(--bb-surface-warn); }
  .kv { display: grid; grid-template-columns: max-content 1fr; gap: var(--bb-space-1) var(--bb-space-6); margin: var(--bb-space-4) 0; }
  .kv dt { color: var(--bb-surface-muted); }
  .kv dd { margin: 0; }
  .history { margin-top: var(--bb-space-12); }
  .strip { width: 100%; height: 32px; display: block; }
  .strip .up { fill: var(--bb-surface-ok); }
  .strip .down { fill: var(--bb-surface-err); }
  .maint { margin-bottom: var(--bb-space-6); }
</style>
