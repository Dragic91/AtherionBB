<script lang="ts">
  import { onMount } from 'svelte';
  import { formatDate, t } from '../i18n/index.ts';
  import { errorText, request, requireSession } from './api.ts';
  import { toast } from './toast.ts';

  interface Entry { id: string; kind: 'web' | 'launcher'; deviceName: string; createdAt: string; lastSeenAt: string; ipPrefix: string; current: boolean }
  let list = $state<Entry[] | null>(null);
  let error = $state('');

  async function load() {
    try { list = await request<Entry[]>('GET', '/account/sessions'); } catch (e) { error = errorText(e); }
  }
  onMount(async () => { if (await requireSession()) await load(); });

  async function revoke(id: string) {
    try { await request('DELETE', `/account/sessions/${encodeURIComponent(id)}`); toast('success', t('sessions.revoked')); await load(); }
    catch (e) { toast('error', errorText(e)); }
  }
  async function revokeOthers() {
    try { await request('POST', '/account/sessions/revoke-others'); toast('success', t('sessions.othersRevoked')); await load(); }
    catch (e) { toast('error', errorText(e)); }
  }
  const dt = (s: string) => formatDate(s, 'en', { year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
</script>

{#if error}<div class="notice notice--err"><p>{error}</p></div>
{:else if !list}<p>{t('form.working')}</p>
{:else}
  <table class="data-table" data-testid="sessions-table">
    <thead><tr><th scope="col">{t('sessions.device')}</th><th scope="col">Type</th><th scope="col">{t('sessions.created')}</th><th scope="col">{t('sessions.lastSeen')}</th><th scope="col">{t('sessions.ip')}</th><th scope="col"><span class="visually-hidden">Actions</span></th></tr></thead>
    <tbody>
      {#each list as s (s.id)}
        <tr data-kind={s.kind}>
          <td data-label={t('sessions.device')}>{s.deviceName}{#if s.current} <span class="chip chip--rune">{t('sessions.current')}</span>{/if}</td>
          <td data-label="Type">{s.kind === 'web' ? t('sessions.kindWeb') : t('sessions.kindLauncher')}</td>
          <td data-label={t('sessions.created')}>{dt(s.createdAt)}</td>
          <td data-label={t('sessions.lastSeen')}>{dt(s.lastSeenAt)}</td>
          <td data-label={t('sessions.ip')} class="mono">{s.ipPrefix}</td>
          <td>{#if !s.current}<button class="btn btn--small btn--danger" type="button" onclick={() => revoke(s.id)} aria-label={`${t('sessions.revoke')} ${s.deviceName}`}>{t('sessions.revoke')}</button>{/if}</td>
        </tr>
      {/each}
    </tbody>
  </table>
  <p class="btn-row sessions-actions"><button class="btn btn--secondary" type="button" onclick={revokeOthers} disabled={list.every((s) => s.current)}>{t('sessions.revokeOthers')}</button></p>
{/if}

<style>
  .sessions-actions { margin-top: var(--bb-space-6); }
</style>
