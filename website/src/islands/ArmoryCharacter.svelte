<script lang="ts">
  import { onMount } from 'svelte';
  import { t, type MessageKey } from '../i18n/index.ts';
  import { ApiError, errorText, request } from './api.ts';
  import { armoryLink } from '../lib/launcher-link.ts';
  import { CLASS_ICONS } from '../lib/class-icons.ts';
  // class colours as in lib/classes.ts (kept here so the island does not pull the class pages' texts)
  const CLASS_COLOR: Record<string, string> = { warrior: '#C79C6E', paladin: '#F58CBA', hunter: '#ABD473', rogue: '#FFF569', priest: '#FFFFFF', shaman: '#0070DE', mage: '#69CCF0', warlock: '#9482C9', druid: '#FF7D0A' };
  const avgItemLevel = (eq: Array<{ slot: string; itemLevel: number }>) => {
    const worn = eq.filter((i) => i.slot !== 'Shirt' && i.slot !== 'Tabard' && i.itemLevel > 0);
    return worn.length ? Math.round(worn.reduce((a, i) => a + i.itemLevel, 0) / worn.length) : 0;
  };
  import { itemTip } from './itemtip.svelte.ts';
  import ItemTip from './ItemTip.svelte';

  interface Props { publicMode?: boolean }
  let { publicMode = false }: Props = $props();

  interface Char { name: string; level: number; race: string; class: string; gender: string; guild?: string; lastSeen: 'today' | 'week' | 'earlier'; equipment: Array<{ slot: string; itemId: number; name: string; quality: number; itemLevel: number; displayId?: number; enchantId?: number }>; appearance?: { skin: number; face: number; hairStyle: number; hairColor: number; facialStyle: number }; professions: Array<{ name: string; skill: number; max: number }>; achievementPoints: number; honorKills: number; badges: string[] }
  let c = $state<Char | null>(null);
  let state = $state<'loading' | 'ok' | 'notfound' | 'error'>('loading');
  let error = $state('');

  onMount(async () => {
    const name = decodeURIComponent(location.pathname.split('/').filter(Boolean)[2] ?? '');
    if (!name) { state = 'notfound'; return; }
    try {
      c = await request<Char>('GET', `/armory/characters/${encodeURIComponent(name)}`);
      document.title = `${c.name} · Armory · Atherion`;
      state = 'ok';
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) state = 'notfound';
      else { error = errorText(e); state = 'error'; }
    }
  });
</script>

{#if state === 'loading'}<p>{t('form.working')}</p>
{:else if state === 'notfound'}<div class="notice notice--warn" data-testid="armory-notfound"><p>{t('armory.notFound')}</p><p><a href="/armory/">{t('armory.search')}</a></p></div>
{:else if state === 'error'}<div class="notice notice--err"><p>{error}</p></div>
{:else if c}
  <article data-testid="armory-character">
    <header class="char-head" style="--cls: {CLASS_COLOR[c.class.toLowerCase()] ?? 'var(--bb-color-accent)'}">
      {#if CLASS_ICONS[c.class.toLowerCase()]}<svg class="char-crest" viewBox="0 0 512 512" aria-hidden="true"><path d={CLASS_ICONS[c.class.toLowerCase()].d} /></svg>{/if}
      <div>
        <h2 class="char-name">{c.name}</h2>
        <p class="lead">{t('armory.level')} {c.level} {c.race} {c.class}{#if c.guild}{' · '}<a href={`/armory/guild/${encodeURIComponent(c.guild)}/`}>&lt;{c.guild}&gt;</a>{/if}</p>
      </div>
    </header>
    <ul class="char-stats">
      <li><span>{t('armory.level')}</span><b>{c.level}</b></li>
      <li><span>{t('armory.itemLevel')}</span><b>{avgItemLevel(c.equipment) || '—'}</b></li>
      <li><span>Achievement points</span><b>{c.achievementPoints}</b></li>
      <li><span>Honorable kills</span><b>{c.honorKills}</b></li>
    </ul>
    <p class="meta">{t(`armory.lastSeen.${c.lastSeen}` as MessageKey)}{#each c.badges as b}{' '}<span class="chip">{b}</span>{/each}</p>
    {#if armoryLink(c.name)}
      <div class="launcher-cta">
        <a class="btn btn--primary" href={armoryLink(c.name)} data-testid="armory-launcher">{t('armory.openLauncher')}</a>
        <p class="meta">{t('launcher.missing')} <a href={publicMode ? '/download/' : '/connect/'} data-testid="armory-launcher-fallback">{publicMode ? t('nav.download') : t('nav.connect')}</a></p>
      </div>
    {/if}
    <div class="grid grid--2 char-grid">
      <section class="card" aria-labelledby="eq-h">
        <h3 id="eq-h">{t('armory.equipment')}</h3>
        {#if c.equipment.length === 0}<p class="muted">—</p>{:else}
          <table class="data-table"><thead><tr><th scope="col">{t('armory.slot')}</th><th scope="col">{t('armory.item')}</th><th scope="col">{t('armory.itemLevel')}</th></tr></thead>
            <tbody>{#each c.equipment as i}<tr><td data-label={t('armory.slot')}>{i.slot}</td><td data-label={t('armory.item')} class={`q-${i.quality}`}><span tabindex="0" role="button" class="itip-anchor" use:itemTip={i.itemId}>{i.name}</span></td><td data-label={t('armory.itemLevel')} class="num">{i.itemLevel}</td></tr>{/each}</tbody></table>
        {/if}
      </section>
      <section class="card" aria-labelledby="prof-h">
        <h3 id="prof-h">{t('armory.professions')}</h3>
        {#if c.professions.length === 0}<p class="muted">—</p>{:else}
          <ul class="profs">{#each c.professions as p}<li><span>{p.name}</span> <span class="num">{p.skill} / {p.max}</span></li>{/each}</ul>
        {/if}
        <dl class="kv">
          <dt>{t('armory.achievementPoints')}</dt><dd class="num">{c.achievementPoints}</dd>
          <dt>{t('armory.honorKills')}</dt><dd class="num">{c.honorKills}</dd>
        </dl>
      </section>
    </div>
  </article>
{/if}
<ItemTip />

<style>
  .char-name { font-size: var(--bb-size-3xl); margin-bottom: var(--bb-space-1); color: var(--cls); }
  .char-head { display: flex; align-items: center; gap: var(--bb-space-4); }
  .char-head .lead { margin: 0; }
  .char-crest { flex: none; width: 64px; height: 64px; padding: 10px; border-radius: 50%; fill: var(--cls); background: radial-gradient(circle, color-mix(in srgb, var(--cls) 22%, transparent), transparent 70%); border: 1px solid color-mix(in srgb, var(--cls) 45%, transparent); }
  .char-stats { list-style: none; padding: 0; margin: var(--bb-space-4) 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: var(--bb-space-2); }
  .char-stats li { padding: var(--bb-space-3); border: 1px solid var(--bb-color-border, rgba(255,255,255,.1)); border-radius: 8px; background: var(--bb-color-surface, rgba(255,255,255,.03)); }
  .char-stats span { display: block; font-size: var(--bb-size-xs, .75rem); text-transform: uppercase; letter-spacing: .06em; opacity: .7; }
  .char-stats b { font-size: var(--bb-size-xl, 1.25rem); }
  .char-grid { margin-top: var(--bb-space-6); }
  .launcher-cta { display: flex; flex-wrap: wrap; align-items: center; gap: var(--bb-space-2) var(--bb-space-4); margin-top: var(--bb-space-4); }
  .launcher-cta .meta { margin: 0; }
  @media (max-width: 480px) { .launcher-cta .btn { width: 100%; white-space: normal; text-align: center; } }
  .profs { list-style: none; padding: 0; margin: 0 0 var(--bb-space-4); display: grid; gap: var(--bb-space-1); }
  .profs li { display: flex; justify-content: space-between; }
  .kv { display: grid; grid-template-columns: 1fr auto; gap: var(--bb-space-1) var(--bb-space-4); margin: 0; }
  .kv dt { color: var(--bb-surface-muted); }
  .kv dd { margin: 0; }
</style>
