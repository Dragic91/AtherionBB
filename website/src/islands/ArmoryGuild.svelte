<script lang="ts">
  import { onMount } from 'svelte';
  import { formatDate, t } from '../i18n/index.ts';
  import { ApiError, errorText, request } from './api.ts';

  interface Guild { name: string; createdAt: string; memberCount: number; roster: Array<{ name: string; level: number; class: string; rank: string }> }
  let g = $state<Guild | null>(null);
  let state = $state<'loading' | 'ok' | 'notfound' | 'error'>('loading');
  let error = $state('');

  onMount(async () => {
    const name = decodeURIComponent(location.pathname.split('/').filter(Boolean)[2] ?? '');
    if (!name) { state = 'notfound'; return; }
    try {
      g = await request<Guild>('GET', `/armory/guilds/${encodeURIComponent(name)}`);
      document.title = `${g.name} · Armory · Bronzebeard`;
      state = 'ok';
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) state = 'notfound';
      else { error = errorText(e); state = 'error'; }
    }
  });
</script>

{#if state === 'loading'}<p>{t('form.working')}</p>
{:else if state === 'notfound'}<div class="notice notice--warn" data-testid="armory-notfound"><p>{t('armory.notFound')}</p></div>
{:else if state === 'error'}<div class="notice notice--err"><p>{error}</p></div>
{:else if g}
  <article data-testid="armory-guild">
    <h2>&lt;{g.name}&gt;</h2>
    <p class="meta">{t('armory.created')} {formatDate(g.createdAt)} · {g.memberCount} {t('armory.members').toLowerCase()}</p>
    <h3>{t('armory.roster')}</h3>
    <table class="data-table" data-testid="guild-roster">
      <thead><tr><th scope="col">Name</th><th scope="col">{t('armory.level')}</th><th scope="col">{t('armory.class')}</th><th scope="col">{t('armory.rank')}</th></tr></thead>
      <tbody>{#each g.roster as m}<tr><td data-label="Name"><a href={`/armory/character/${encodeURIComponent(m.name)}/`}>{m.name}</a></td><td data-label={t('armory.level')} class="num">{m.level}</td><td data-label={t('armory.class')}>{m.class}</td><td data-label={t('armory.rank')}>{m.rank}</td></tr>{/each}</tbody>
    </table>
  </article>
{/if}
