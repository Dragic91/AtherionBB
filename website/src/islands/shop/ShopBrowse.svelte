<script lang="ts">
  // Catalog browser (spec §13.5 #4, #10, #11): categories, filters (owned/unowned, sale, new, giftable, origin, class,
  // price range), sorting, search with suggestions (combobox), paging, compare 2-3 offers. The URL query holds the view
  // so it can be shared and survives a reload. Phones get the filters in a full-screen drawer.
  import { onMount, tick as nextTick } from 'svelte';
  import { request } from '../api.ts';
  import Coin from './Coin.svelte';
  import ProductCard from './ProductCard.svelte';
  import SIcon from './SIcon.svelte';
  import { apiErr, boot, CLASS_NAMES, iconUrl, KIND, ORIGIN, shop, type Catalog, type Offer, type ShopArt } from './shop.svelte.ts';

  let { art = null }: { art?: ShopArt | null } = $props();
  const SORTS: Array<[string, string]> = [['featured', 'Featured'], ['newest', 'Newest'], ['price_asc', 'Price: low to high'], ['price_desc', 'Price: high to low'], ['name', 'Name'], ['discount', 'Biggest discount']];
  let f = $state({ cat: '', q: '', sort: 'featured', owned: '', sale: false, isNew: false, giftable: false, origin: '', cls: '', minDp: '', maxDp: '' });
  let page = $state(1);
  let data = $state<Catalog | null>(null);
  let offers = $state<Offer[]>([]);
  let busy = $state(false);
  let error = $state('');
  let drawer = $state(false);
  let cmp = $state<Offer[]>([]);
  let cmpOpen = $state(false);
  let dlg: HTMLDialogElement | undefined = $state();
  // suggestions
  let sugg = $state<Array<{ type: string; sku?: string; slug?: string; name: string; icon?: string | null; quality?: number; category?: string | null }>>([]);
  let active = $state(-1);
  let open = $state(false);
  let timer = 0;

  // address-bar names for the API's origin values (the API enum keeps its internal names)
  const ORIGIN_IN_URL: Record<string, string> = { 'ascension-custom': 'custom', 'blizzard-model': 'blizzard', bronzebeard: 'original' };
  const originFromUrl = (v: string | null) => Object.keys(ORIGIN_IN_URL).find((k) => ORIGIN_IN_URL[k] === v) ?? v ?? '';
  function query(p = page) {
    const u = new URLSearchParams();
    if (f.cat) u.set('cat', f.cat);
    if (f.q.trim()) u.set('q', f.q.trim());
    if (f.sort !== 'featured') u.set('sort', f.sort);
    if (f.owned) u.set('owned', f.owned);
    if (f.sale) u.set('sale', '1');
    if (f.isNew) u.set('new', '1');
    if (f.giftable) u.set('giftable', '1');
    if (f.origin) u.set('origin', ORIGIN_IN_URL[f.origin] ?? f.origin);
    if (f.cls) u.set('cls', f.cls);
    if (f.minDp) u.set('minDp', f.minDp);
    if (f.maxDp) u.set('maxDp', f.maxDp);
    history.replaceState(null, '', `?${u}`);
    if (f.origin) u.set('origin', f.origin);
    if (p > 1) u.set('page', String(p));
    u.set('pageSize', '24');
    return u.toString();
  }
  async function load(more = false) {
    busy = true; error = '';
    const p = more ? page + 1 : 1;
    try {
      const c = await request<Catalog>('GET', `/shop/catalog?${query(p)}`);
      data = c; page = p;
      offers = more ? [...offers, ...c.offers] : c.offers;
    } catch (e) { error = apiErr(e); }
    finally { busy = false; }
  }
  onMount(async () => {
    const u = new URLSearchParams(location.search);
    f = { cat: u.get('cat') ?? '', q: u.get('q') ?? '', sort: u.get('sort') ?? 'featured', owned: u.get('owned') ?? '', sale: u.get('sale') === '1', isNew: u.get('new') === '1', giftable: u.get('giftable') === '1', origin: originFromUrl(u.get('origin')), cls: u.get('cls') ?? '', minDp: u.get('minDp') ?? '', maxDp: u.get('maxDp') ?? '' };
    await boot();
    if (shop.config && !shop.config.enabled) { error = 'The shop is not open on this realm yet.'; return; }
    load();
  });
  const set = (patch: Partial<typeof f>) => { f = { ...f, ...patch }; load(); };
  const reset = () => set({ cat: '', q: '', owned: '', sale: false, isNew: false, giftable: false, origin: '', cls: '', minDp: '', maxDp: '' });
  const tops = $derived((data?.categories ?? []).filter((c) => !c.parent));
  const kids = (slug: string) => (data?.categories ?? []).filter((c) => c.parent === slug);
  const catName = $derived(data?.categories.find((c) => c.slug === f.cat)?.name ?? 'All offers');

  function onInput() {
    clearTimeout(timer);
    const q = f.q.trim();
    if (q.length < 2) { sugg = []; open = false; return; }
    timer = window.setTimeout(async () => {
      try {
        const r = await request<{ suggestions: typeof sugg }>('GET', `/shop/search/suggest?q=${encodeURIComponent(q)}`);
        sugg = r.suggestions; active = -1; open = sugg.length > 0;
      } catch { sugg = []; open = false; }
    }, 180);
  }
  function choose(i: number) {
    const s = sugg[i];
    open = false;
    if (!s) return;
    if (s.type === 'category' && s.slug) set({ cat: s.slug, q: '' });
    else if (s.sku) location.assign(`/shop/item/?sku=${encodeURIComponent(s.sku)}`);
  }
  function onKey(e: KeyboardEvent) {
    if (!open) return;
    if (e.key === 'ArrowDown') { e.preventDefault(); active = (active + 1) % sugg.length; }
    else if (e.key === 'ArrowUp') { e.preventDefault(); active = (active - 1 + sugg.length) % sugg.length; }
    else if (e.key === 'Enter' && active >= 0) { e.preventDefault(); choose(active); }
    else if (e.key === 'Escape') { open = false; }
  }
  function toggleCmp(o: Offer) {
    cmp = cmp.some((c) => c.sku === o.sku) ? cmp.filter((c) => c.sku !== o.sku) : cmp.length >= 3 ? cmp : [...cmp, o];
  }
  async function showCmp() { cmpOpen = true; await nextTick(); dlg?.showModal(); }
  // grid keyboard navigation: arrow keys move between cards (spec §13.5 #16)
  function gridKey(e: KeyboardEvent) {
    if (!['ArrowRight', 'ArrowLeft', 'ArrowDown', 'ArrowUp'].includes(e.key)) return;
    const t = e.target as HTMLElement;
    if (!t.matches('.pcard__name a')) return;
    const links = [...(e.currentTarget as HTMLElement).querySelectorAll<HTMLElement>('.pcard__name a')];
    const i = links.indexOf(t);
    const cols = Math.max(1, Math.round((e.currentTarget as HTMLElement).clientWidth / 272));
    const d = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : e.key === 'ArrowDown' ? cols : -cols;
    links[Math.min(links.length - 1, Math.max(0, i + d))]?.focus();
    e.preventDefault();
  }
</script>

<div class="browse">
  <aside class="browse__side" id="shop-filters" data-open={drawer ? '' : undefined} aria-label="Categories and filters">
    <div class="btn-row browse__close"><button class="btn btn--small" type="button" onclick={() => (drawer = false)}><SIcon name="x" />Close filters</button></div>
    <div>
      <h2>Categories</h2>
      <ul class="catlist">
        <li><a href="?" aria-current={f.cat === ''} onclick={(e) => { e.preventDefault(); set({ cat: '' }); }}>All offers</a></li>
        {#each tops as c (c.slug)}
          <li><a href={`?cat=${c.slug}`} aria-current={f.cat === c.slug} onclick={(e) => { e.preventDefault(); set({ cat: c.slug }); }}>{c.name}<span>{c.count}</span></a></li>
          {#each kids(c.slug) as k (k.slug)}<li class="sub"><a href={`?cat=${k.slug}`} aria-current={f.cat === k.slug} onclick={(e) => { e.preventDefault(); set({ cat: k.slug }); }}>{k.name}<span>{k.count}</span></a></li>{/each}
        {/each}
      </ul>
    </div>
    <fieldset class="ftr">
      <legend class="label">Show</legend>
      {#if shop.session}
        <label class="check"><input type="radio" name="owned" checked={f.owned === ''} onchange={() => set({ owned: '' })} />Everything</label>
        <label class="check"><input type="radio" name="owned" checked={f.owned === 'unowned'} onchange={() => set({ owned: 'unowned' })} />Not owned yet</label>
        <label class="check"><input type="radio" name="owned" checked={f.owned === 'owned'} onchange={() => set({ owned: 'owned' })} />Owned</label>
      {/if}
      <label class="check"><input type="checkbox" checked={f.sale} onchange={(e) => set({ sale: e.currentTarget.checked })} />On sale</label>
      <label class="check"><input type="checkbox" checked={f.isNew} onchange={(e) => set({ isNew: e.currentTarget.checked })} />New</label>
      <label class="check"><input type="checkbox" checked={f.giftable} onchange={(e) => set({ giftable: e.currentTarget.checked })} />Can be gifted</label>
    </fieldset>
    <div class="field">
      <label for="f-origin">Model origin</label>
      <select id="f-origin" class="input" value={f.origin} onchange={(e) => set({ origin: e.currentTarget.value })}>
        <option value="">Any</option>{#each Object.entries(ORIGIN) as [v, l]}<option value={v}>{l}</option>{/each}
      </select>
    </div>
    <div class="field">
      <label for="f-cls">Usable by class</label>
      <select id="f-cls" class="input" value={f.cls} onchange={(e) => set({ cls: e.currentTarget.value })}>
        <option value="">Any class</option>{#each CLASS_NAMES as n, i}{#if n && i !== 5}<option value={String(i + 1)}>{n}</option>{/if}{/each}
      </select>
    </div>
    <fieldset class="ftr">
      <legend class="label">Price (DP)</legend>
      <div class="ftr__row">
        <input class="input" type="number" min="0" inputmode="numeric" placeholder="Min" aria-label="Minimum price in DP" value={f.minDp} onchange={(e) => set({ minDp: e.currentTarget.value })} />
        <input class="input" type="number" min="0" inputmode="numeric" placeholder="Max" aria-label="Maximum price in DP" value={f.maxDp} onchange={(e) => set({ maxDp: e.currentTarget.value })} />
      </div>
    </fieldset>
    <button class="btn btn--small" type="button" onclick={reset}>Clear filters</button>
  </aside>

  <div>
    <div class="toolbar">
      <div class="field combo">
        <label for="shop-q">Search the shop</label>
        <input id="shop-q" class="input" type="search" autocomplete="off" role="combobox" aria-expanded={open} aria-controls="shop-q-list" aria-autocomplete="list"
          aria-activedescendant={active >= 0 ? `sg-${active}` : undefined} bind:value={f.q} oninput={onInput} onkeydown={onKey}
          onchange={() => { if (!open) load(); }} onblur={() => setTimeout(() => (open = false), 150)} placeholder="Mount, pet, potion…" />
        {#if open}
          <ul class="combo__list" id="shop-q-list" role="listbox" aria-label="Suggestions">
            {#each sugg as s, i}
              {@const ic = iconUrl(art, s.icon ?? null)}
              <li id={`sg-${i}`} role="option" aria-selected={i === active} onmousedown={(e) => { e.preventDefault(); choose(i); }}>
                {#if ic}<img src={ic} alt="" width="24" height="24" />{:else}<SIcon name={s.type === 'category' ? 'grid' : 'search'} />{/if}
                <span class={s.quality !== undefined ? `q-${s.quality}` : ''}>{s.name}</span><small>{s.type === 'category' ? 'Category' : s.category ?? ''}</small>
              </li>
            {/each}
          </ul>
        {/if}
      </div>
      <div class="field">
        <label for="shop-sort">Sort by</label>
        <select id="shop-sort" class="input" value={f.sort} onchange={(e) => set({ sort: e.currentTarget.value })}>{#each SORTS as [v, l]}<option value={v}>{l}</option>{/each}</select>
      </div>
      <button class="btn btn--small drawer-btn" type="button" aria-controls="shop-filters" aria-expanded={drawer} onclick={() => (drawer = true)}><SIcon name="filter" />Filters</button>
    </div>
    {#if error}<p class="field-error" role="alert">{error}</p>{/if}
    <p class="results-meta" aria-live="polite">{#if data}<strong>{catName}</strong> · {data.total} {data.total === 1 ? 'offer' : 'offers'}{f.q.trim() ? ` for “${f.q.trim()}”` : ''}{:else if busy}Loading…{/if}</p>
    {#if data && offers.length === 0}<div class="notice"><p>Nothing matches these filters. <button class="btn btn--tertiary" type="button" onclick={reset}>Clear filters</button></p></div>{/if}
    <h2 class="visually-hidden">Offers</h2>
    <!-- svelte-ignore a11y_no_static_element_interactions -->
    <div class="pgrid" data-testid="shop-grid" onkeydown={gridKey}>
      {#each offers as o (o.sku)}<ProductCard offer={o} {art} compare={cmp.some((c) => c.sku === o.sku)} oncompare={toggleCmp} />{/each}
    </div>
    {#if data?.hasMore}<div class="btn-row srow"><button class="btn btn--secondary" type="button" disabled={busy} onclick={() => load(true)}>Show more</button></div>{/if}
    {#if cmp.length}
      <div class="cmpbar" role="region" aria-label="Compare">
        <span><SIcon name="columns" /> {cmp.length} of 3 selected: {cmp.map((c) => c.name).join(', ')}</span>
        <span class="btn-row"><button class="btn btn--small" type="button" onclick={() => (cmp = [])}>Clear</button><button class="btn btn--small btn--buy" type="button" disabled={cmp.length < 2} onclick={showCmp}>Compare</button></span>
      </div>
    {/if}
  </div>
</div>

{#if cmpOpen}
  <dialog class="sdlg" bind:this={dlg} onclose={() => (cmpOpen = false)} aria-labelledby="cmp-h">
    <h2 id="cmp-h">Compare</h2>
    <table class="cmp">
      <thead><tr><th scope="col"><span class="visually-hidden">Property</span></th>{#each cmp as c}<th scope="col" class={`q-${c.quality}`}>{c.name}</th>{/each}</tr></thead>
      <tbody>
        <tr><th scope="row">Price</th>{#each cmp as c}<td>{#if c.finalPriceDp !== null}<Coin amount={c.finalPriceDp} {art} />{:else}—{/if}</td>{/each}</tr>
        <tr><th scope="row">Type</th>{#each cmp as c}<td>{KIND[c.kind]}</td>{/each}</tr>
        <tr><th scope="row">Category</th>{#each cmp as c}<td>{c.categoryName}</td>{/each}</tr>
        <tr><th scope="row">Model</th>{#each cmp as c}<td>{ORIGIN[c.origin] ?? c.origin}</td>{/each}</tr>
        <tr><th scope="row">Account-wide</th>{#each cmp as c}<td>{c.traits.accountUnlock ? 'Yes, all characters' : 'No'}</td>{/each}</tr>
        <tr><th scope="row">Gift</th>{#each cmp as c}<td>{c.traits.giftable ? 'Can be gifted' : 'No'}</td>{/each}</tr>
        <tr><th scope="row">Sale</th>{#each cmp as c}<td>{c.discountPct ? `−${c.discountPct}%` : '—'}</td>{/each}</tr>
        {#if shop.session}<tr><th scope="row">Owned</th>{#each cmp as c}<td>{c.owned ? 'Yes' : 'No'}</td>{/each}</tr>{/if}
      </tbody>
    </table>
    <div class="btn-row srow"><button class="btn btn--secondary" type="button" onclick={() => dlg?.close()}>Close</button></div>
  </dialog>
{/if}
