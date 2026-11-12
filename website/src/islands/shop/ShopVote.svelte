<script lang="ts">
  // Vote points (P20 spec §5.3, plan P20.17): enabled vote sites with this account's cooldown and the VP balance.
  // Start opens the site with a signed one-time token; Loyalty Points arrive only when the site's verified postback
  // reaches bb-api (no honour-system credit). Every site is disabled until the owner opens the realm (P17.6), so this
  // normally says "No vote sites yet". Visitors see nothing (status needs a session).
  import { onMount } from 'svelte';
  import { request } from '../api.ts';
  import { apiErr, boot, clock, left, num, shop, tick } from './shop.svelte.ts';

  interface Site { id: string; name: string; vpReward: number; cooldownHours: number; ready: boolean; nextAt: string | null; secondsLeft: number }
  let v = $state<{ sites: Site[]; vp: number } | null>(null);
  let error = $state('');
  let busy = $state('');
  let opened = $state('');

  async function load() {
    try { v = await request<{ sites: Site[]; vp: number }>('GET', '/shop/vote'); } catch (e) { error = apiErr(e); }
  }
  onMount(async () => {
    await boot();
    if (!shop.session) return;
    await load();
    tick();
  });
  const waiting = (s: Site) => !!s.nextAt && Date.parse(s.nextAt) > clock.now;

  async function vote(s: Site) {
    busy = s.id; error = '';
    try {
      const r = await request<{ url: string }>('POST', `/shop/vote/${encodeURIComponent(s.id)}/start`, {});
      window.open(r.url, '_blank', 'noopener');
      opened = s.name;
    } catch (e) { error = apiErr(e); }
    busy = '';
  }
</script>

{#if shop.session && (v || error)}
  <section class="srow" aria-labelledby="h-vote" data-testid="vote">
    <h2 id="h-vote">Vote</h2>
    {#if error}<p class="field-error" role="alert">{error}</p>{/if}
    {#if v}
      <p>Loyalty Points: <strong data-testid="vote-vp">{num(v.vp)} VP</strong></p>
      {#if !v.sites.length}
        <p class="muted" data-testid="vote-none">No vote sites yet.</p>
      {:else}
        <div class="packs">
          {#each v.sites as s (s.id)}
            <div class="pack" data-site={s.id}>
              <strong>{s.name}</strong>
              <span class="meta">+{s.vpReward} VP · every {s.cooldownHours} h</span>
              {#if waiting(s)}
                <span class="meta" data-testid="vote-cooldown">Vote again in {left(s.nextAt!, clock.now)}</span>
              {/if}
              <button class="btn btn--primary btn--small" type="button" disabled={waiting(s) || busy !== ''} aria-busy={busy === s.id} onclick={() => vote(s)}>Vote on {s.name}</button>
            </div>
          {/each}
        </div>
        {#if opened}<p role="status">{opened} opened in a new tab. Points arrive when the site confirms your vote. <button class="btn btn--secondary btn--small" type="button" onclick={load}>Refresh</button></p>{/if}
      {/if}
    {/if}
  </section>
{/if}
