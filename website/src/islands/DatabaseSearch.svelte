<script lang="ts">
  // World database search (bb-api GET /v1/db/search?type=&q=&page=): items, NPCs and quests from the realm's world DB,
  // spells and zones from the server DBCs. Read-only, paginated, rate-limited by the API.
  import { onMount } from 'svelte';
  import { errorText, request } from './api.ts';
  import { itemTip } from './itemtip.svelte.ts';
  import ItemTip from './ItemTip.svelte';

  type Kind = 'item' | 'npc' | 'quest' | 'spell' | 'zone';
  interface Row { id: number; name: string; quality?: number; itemLevel?: number; requiredLevel?: number; subname?: string | null; minLevel?: number; maxLevel?: number; level?: number; rank?: string | number | null; parent?: string | null }
  interface Page { type: Kind; q: string; page: number; pageSize: number; hasMore: boolean; results: Row[] }
  const KINDS: Array<[Kind, string]> = [['item', 'Items'], ['npc', 'NPCs'], ['quest', 'Quests'], ['spell', 'Spells'], ['zone', 'Zones']];

  let q = $state('');
  let kind = $state<Kind>('item');
  let page = $state(1);
  let data = $state<Page | null>(null);
  let error = $state('');
  let busy = $state(false);

  onMount(() => {
    const p = new URLSearchParams(location.search);
    q = p.get('q') ?? '';
    const k = p.get('type') as Kind | null;
    if (k && KINDS.some(([x]) => x === k)) kind = k;
    page = Math.max(1, Number(p.get('page')) || 1);
    if (q.trim().length >= 2) run();
  });

  async function run(nextPage = page) {
    error = '';
    if (q.trim().length < 2) { error = 'Enter at least 2 characters.'; data = null; return; }
    busy = true;
    page = nextPage;
    history.replaceState(null, '', `?q=${encodeURIComponent(q.trim())}&type=${kind}${page > 1 ? `&page=${page}` : ''}`);
    try { data = await request<Page>('GET', `/db/search?type=${kind}&q=${encodeURIComponent(q.trim())}&page=${page}`); }
    catch (e) { error = errorText(e); data = null; }
    finally { busy = false; }
  }
  function pick(k: Kind) { kind = k; if (q.trim().length >= 2) run(1); }
  const detail = (r: Row) => {
    if (kind === 'item') return [r.itemLevel ? `Item level ${r.itemLevel}` : '', r.requiredLevel ? `requires level ${r.requiredLevel}` : ''].filter(Boolean).join(', ');
    if (kind === 'npc') return [r.subname ?? '', r.minLevel ? `level ${r.minLevel === r.maxLevel ? r.minLevel : `${r.minLevel}–${r.maxLevel}`}` : ''].filter(Boolean).join(' · ');
    if (kind === 'quest') return [r.level && r.level > 0 ? `level ${r.level}` : '', r.minLevel ? `from level ${r.minLevel}` : ''].filter(Boolean).join(' · ');
    if (kind === 'spell') return r.rank ? String(r.rank) : '';
    return r.parent ? `in ${r.parent}` : '';
  };
</script>

<form class="db-form" role="search" novalidate onsubmit={(e) => { e.preventDefault(); run(1); }}>
  <div class="chips db-kinds" role="group" aria-label="What to search">
    {#each KINDS as [k, label]}
      <button type="button" class="btn btn--small" aria-pressed={kind === k} onclick={() => pick(k)}>{label}</button>
    {/each}
  </div>
  <div class="db-row">
    <div class="field">
      <label for="db-q">Name or ID</label>
      <input id="db-q" class="input" type="search" bind:value={q} minlength="2" autocomplete="off" aria-describedby={error ? 'db-err' : undefined} />
    </div>
    <button class="btn btn--primary" type="submit" disabled={busy} aria-busy={busy}>Search</button>
  </div>
</form>
{#if error}<p class="field-error" id="db-err" role="alert">{error}</p>{/if}

<div aria-live="polite">
  {#if data && data.results.length === 0}<p class="muted" data-testid="db-empty">Nothing found.</p>{/if}
  {#if data && data.results.length > 0}
    <table class="data-table" data-testid="db-results">
      <thead><tr><th scope="col">ID</th><th scope="col">Name</th><th scope="col">Details</th></tr></thead>
      <tbody>
        {#each data.results as r}
          <tr>
            <td data-label="ID" class="num">{r.id}</td>
            <td data-label="Name"><span class={kind === 'item' && r.quality !== undefined ? `q-${r.quality}` : ''} use:itemTip={kind === 'item' ? r.id : 0}>{r.name}</span></td>
            <td data-label="Details" class="muted">{detail(r) || '—'}</td>
          </tr>
        {/each}
      </tbody>
    </table>
    <nav class="db-pager" aria-label="Result pages">
      <button class="btn btn--small" type="button" disabled={busy || page <= 1} onclick={() => run(page - 1)}>Previous</button>
      <span class="meta">Page {page}</span>
      <button class="btn btn--small" type="button" disabled={busy || !data.hasMore} onclick={() => run(page + 1)}>Next</button>
    </nav>
  {/if}
</div>
<ItemTip />

<style>
  .db-form { display: grid; gap: var(--bb-space-4); margin-bottom: var(--bb-space-6); }
  .db-row { display: grid; gap: var(--bb-space-4); align-items: end; }
  @media (min-width: 768px) { .db-row { grid-template-columns: 1fr auto; } }
  .db-kinds :global(.btn) { text-transform: none; }
  .db-pager { display: flex; gap: var(--bb-space-4); align-items: center; justify-content: center; margin-top: var(--bb-space-6); }
</style>
