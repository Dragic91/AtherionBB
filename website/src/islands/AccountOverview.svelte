<script lang="ts">
  import { onMount } from 'svelte';
  import { formatDate, t } from '../i18n/index.ts';
  import { errorText, request, requireSession } from './api.ts';
  import { toast } from './toast.ts';

  interface Account { id: number; name: string; email: string; emailVerified: boolean; createdAt: string; lastLogin: string | null; locked: boolean; banUntil?: string; rulesAcceptedVersion: string; currentRulesVersion?: string; armoryVisibility: string; deleteAfter?: string | null }
  interface Props { rulesVersion: string }
  let { rulesVersion }: Props = $props();
  let acc = $state<Account | null>(null);
  let chars = $state<Array<{ name: string; level: number; race: string; class: string; online: boolean }>>([]);
  let error = $state('');

  async function load() {
    try {
      acc = await request<Account>('GET', '/account');
      chars = await request('GET', '/account/characters');
    } catch (e) { error = errorText(e); }
  }
  onMount(async () => { if (await requireSession()) await load(); });

  async function acceptRules() {
    try { await request('POST', '/account/rules/accept', { version: rulesVersion }); toast('success', t('account.rules') + ': v' + rulesVersion); await load(); }
    catch (e) { toast('error', errorText(e)); }
  }
</script>

{#if error}<div class="notice notice--err"><p>{error}</p></div>
{:else if !acc}<p>{t('form.working')}</p>
{:else}
  {#if acc.locked || acc.banUntil}
    <div class="notice notice--err" role="alert" data-testid="suspended">
      <p>{acc.banUntil ? t('account.suspended', { date: formatDate(acc.banUntil) }) : t('account.suspendedPermanent')}</p>
    </div>
  {/if}
  {#if acc.rulesAcceptedVersion !== rulesVersion}
    <div class="notice notice--warn" data-testid="rules-outdated">
      <p>{t('account.rulesOutdated', { version: rulesVersion })} <a href="/rules/">{t('nav.rules')}</a></p>
      <button class="btn btn--primary btn--small" type="button" onclick={acceptRules}>{t('account.acceptRules', { version: rulesVersion })}</button>
    </div>
  {/if}
  {#if acc.deleteAfter}
    <div class="notice notice--warn"><p>{t('privacy.deleteScheduled', { date: formatDate(acc.deleteAfter) })} <a href="/account/privacy/">{t('privacy.deleteCancel')}</a></p></div>
  {/if}
  <dl class="kv" data-testid="account-overview">
    <dt>{t('account.name')}</dt><dd class="mono">{acc.name}</dd>
    <dt>{t('account.email')}</dt><dd>{acc.email}{#if acc.emailVerified} <span class="chip chip--ok">{t('account.emailVerified')}</span>{/if}</dd>
    <dt>{t('account.created')}</dt><dd>{formatDate(acc.createdAt)}</dd>
    <dt>{t('account.lastLogin')}</dt><dd>{acc.lastLogin ? formatDate(acc.lastLogin) : '—'}</dd>
    <dt>{t('account.rules')}</dt><dd>v{acc.rulesAcceptedVersion}</dd>
    <dt>{t('privacy.armory')}</dt><dd>{acc.armoryVisibility}</dd>
  </dl>
  <h2>{t('account.characters')}</h2>
  {#if chars.length === 0}<p class="muted">—</p>{:else}
    <table class="data-table">
      <thead><tr><th scope="col">Name</th><th scope="col">{t('armory.level')}</th><th scope="col">{t('armory.race')}</th><th scope="col">{t('armory.class')}</th></tr></thead>
      <tbody>{#each chars as c}<tr><td data-label="Name">{c.name}</td><td data-label={t('armory.level')} class="num">{c.level}</td><td data-label={t('armory.race')}>{c.race}</td><td data-label={t('armory.class')}>{c.class}</td></tr>{/each}</tbody>
    </table>
  {/if}
{/if}

<style>
  .kv { display: grid; grid-template-columns: max-content 1fr; gap: var(--bb-space-2) var(--bb-space-6); margin: var(--bb-space-6) 0; }
  .kv dt { color: var(--bb-surface-muted); }
  .kv dd { margin: 0; }
</style>
