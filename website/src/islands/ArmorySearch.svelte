<script lang="ts">
  import { onMount } from 'svelte';
  import { t } from '../i18n/index.ts';
  import { errorText, request } from './api.ts';

  let q = $state('');
  let type = $state<'character' | 'guild'>('character');
  let results = $state<Array<{ name: string; level?: number; race?: string; class?: string; guild?: string; memberCount?: number }> | null>(null);
  let error = $state('');
  let busy = $state(false);

  onMount(() => {
    const p = new URLSearchParams(location.search);
    q = p.get('q') ?? '';
    type = p.get('type') === 'guild' ? 'guild' : 'character';
    if (q.trim().length >= 3) run();
  });

  async function run() {
    error = '';
    if (q.trim().length < 3) { error = t('armory.minChars'); results = null; return; }
    busy = true;
    history.replaceState(null, '', `?q=${encodeURIComponent(q.trim())}&type=${type}`);
    try { results = await request('GET', `/armory/search?q=${encodeURIComponent(q.trim())}&type=${type}`); }
    catch (e) { error = errorText(e); results = null; }
    finally { busy = false; }
  }
  const href = (name: string) => `/armory/${type === 'guild' ? 'guild' : 'character'}/${encodeURIComponent(name)}/`;
</script>

<form class="armory-form" role="search" novalidate onsubmit={(e) => { e.preventDefault(); run(); }}>
  <div class="field">
    <label for="armory-q">{t('armory.query')}</label>
    <input id="armory-q" class="input" type="search" bind:value={q} minlength="3" autocomplete="off" aria-describedby={error ? 'armory-err' : undefined} />
  </div>
  <div class="field">
    <label for="armory-type">{t('armory.type')}</label>
    <select id="armory-type" class="input" bind:value={type}>
      <option value="character">{t('armory.typeCharacter')}</option>
      <option value="guild">{t('armory.typeGuild')}</option>
    </select>
  </div>
  <button class="btn btn--primary" type="submit" disabled={busy} aria-busy={busy}>{t('armory.search')}</button>
</form>
{#if error}<p class="field-error" id="armory-err" role="alert">{error}</p>{/if}

<div aria-live="polite">
  {#if results && results.length === 0}<p class="muted" data-testid="armory-empty">{t('armory.noResults')}</p>{/if}
  {#if results && results.length > 0}
    <table class="data-table" data-testid="armory-results">
      <thead><tr><th scope="col">Name</th>{#if type === 'character'}<th scope="col">{t('armory.level')}</th><th scope="col">{t('armory.race')}</th><th scope="col">{t('armory.class')}</th><th scope="col">{t('armory.guild')}</th>{:else}<th scope="col">{t('armory.members')}</th>{/if}</tr></thead>
      <tbody>
        {#each results as r}
          <tr>
            <td data-label="Name"><a href={href(r.name)}>{r.name}</a></td>
            {#if type === 'character'}
              <td data-label={t('armory.level')} class="num">{r.level}</td><td data-label={t('armory.race')}>{r.race}</td><td data-label={t('armory.class')}>{r.class}</td>
              <td data-label={t('armory.guild')}>{#if r.guild}<a href={`/armory/guild/${encodeURIComponent(r.guild)}/`}>{r.guild}</a>{:else}—{/if}</td>
            {:else}<td data-label={t('armory.members')} class="num">{r.memberCount}</td>{/if}
          </tr>
        {/each}
      </tbody>
    </table>
  {/if}
</div>

<style>
  .armory-form { display: grid; gap: var(--bb-space-4); align-items: end; margin-bottom: var(--bb-space-6); }
  @media (min-width: 768px) { .armory-form { grid-template-columns: 2fr 1fr auto; } }
</style>
