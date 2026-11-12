<script lang="ts">
  // Donation Points (spec §5.2, §9.1, §9.5): packs with the live bonus tiers, a free whole amount, active promotions
  // with their end dates, checkout through the provider, payment history. While the provider is the mock, a red TEST
  // banner is always shown; a PUBLIC_MODE build never follows a mock checkout ("Payments are not available").
  import { onMount } from 'svelte';
  import { request } from '../api.ts';
  import Coin from './Coin.svelte';
  import { apiErr, boot, date, idem, loginHref, money, num, shop, type ShopArt } from './shop.svelte.ts';

  interface Pack { sku: string; dp: number; bonusDp: number; promoDp: number; totalDp: number; priceMinor: number; currency: string; inferred: boolean }
  interface Promo { kind: string; value: number; label: string | null; endsAt: string | null; thresholdMinor: number | null; giftName: string | null }
  interface Packs { test: boolean; provider: string; paymentsAvailable: boolean; currency: string; packs: Pack[]; promos: Promo[]; custom: { min: number; max: number } | null; bonusTiers: Array<{ min: number; bonusDp: number }> }
  let { art = null, allowTest = true }: { art?: ShopArt | null; allowTest?: boolean } = $props();
  let p = $state<Packs | null>(null);
  let error = $state('');
  let busy = $state('');
  let amount = $state(30);
  const tierBonus = (n: number) => p?.bonusTiers.reduce((b, t) => (n >= t.min ? t.bonusDp : b), 0) ?? 0;
  // the pack with the highest bonus share gets the highlight (a fact from the tiers, no invented "popular" label)
  const bestSku = $derived(p?.packs.reduce<Pack | null>((b, k) => (k.bonusDp / k.dp > (b ? b.bonusDp / b.dp : 0) ? k : b), null)?.sku ?? '');
  const blocked = $derived(!!p && (!p.paymentsAvailable || (p.provider === 'mock' && !allowTest)));

  onMount(async () => {
    await boot();
    try { p = await request<Packs>('GET', '/shop/packs'); } catch (e) { error = apiErr(e); }
  });
  async function buy(body: { packSku?: string; customAmount?: number }, key: string) {
    if (!shop.session) { location.assign(loginHref()); return; }
    if (blocked) return;
    busy = key; error = '';
    try {
      const r = await request<{ checkoutUrl: string | null; paymentId: string }>('POST', '/shop/checkout', { ...body, idemKey: idem() });
      location.assign(r.checkoutUrl ?? `/shop/checkout/return/?payment=${r.paymentId}`);
    } catch (e) { error = apiErr(e); busy = ''; }
  }
</script>

{#if p?.test || shop.config?.test}
  <div class="test-banner" role="note" data-testid="test-banner"><strong>Test payment</strong><span>No real money is charged. Payments go to a mock provider until the owner connects a real one; test points are removed before the shop opens.</span></div>
{/if}
{#if blocked}<div class="notice notice--warn" role="status" data-testid="payments-unavailable"><p>Payments are not available.</p></div>{/if}
{#if error}<p class="field-error" role="alert">{error}</p>{/if}

{#if p}
  {#if p.promos.length}
    <div class="notice notice--ok">
      {#each p.promos as pr}<p><strong>{pr.label ?? pr.kind}</strong>{pr.kind === 'multiplier' ? ` — ${pr.value / 100}× the pack's Donation Points` : ''}{pr.kind === 'threshold_gift' && pr.thresholdMinor ? ` — with any payment of ${money(pr.thresholdMinor, p.currency)} or more${pr.giftName ? `: ${pr.giftName}` : ''}` : ''}{pr.endsAt ? ` · ends ${date(pr.endsAt)}` : ''}</p>{/each}
    </div>
  {/if}
  <div class="packs" data-testid="packs">
    {#each p.packs as k, i (k.sku)}
      {@const best = k.sku === bestSku}
      <div class="pack" class:pack--best={best} data-sku={k.sku} style={`--tier:${Math.min(i, 6)}`}>
        {#if best}<span class="pack__flag">Highest bonus · +{Math.round((k.bonusDp / k.dp) * 100)}%</span>{:else if k.bonusDp}<span class="pack__flag pack__flag--bonus">+{Math.round((k.bonusDp / k.dp) * 100)}% bonus</span>{/if}
        <div class="pack__coins" aria-hidden="true">{#each { length: Math.min(1 + Math.floor(i / 2), 4) } as _, j}<span style={`--j:${j}`}>{#if art?.dp}<img src={`${art.base}shop-dp.webp`} alt="" width="56" height="56" loading="lazy" />{:else}<span class="coin__disc">DP</span>{/if}</span>{/each}</div>
        <p class="pack__dp"><span class="pack__n">{num(k.totalDp)}</span> <span class="pack__u">Donation Points</span></p>
        <span class="meta">{k.dp} DP{k.bonusDp ? ` + ${k.bonusDp} bonus` : ''}{k.promoDp ? ` + ${k.promoDp} event` : ''}</span>
        <span class="pack__price">{money(k.priceMinor, k.currency)}</span>
        <button class={`btn ${best ? 'btn--primary' : 'btn--secondary'}`} type="button" disabled={blocked || busy !== ''} aria-busy={busy === k.sku} onclick={() => buy({ packSku: k.sku }, k.sku)}>Buy {k.totalDp} DP</button>
      </div>
    {/each}
    {#if p.custom}
      <div class="pack pack--custom">
        <span class="pack__flag pack__flag--plain">Any amount</span>
        <label class="label" for="pt-amt">Your amount ({p.currency})</label>
        <input id="pt-amt" class="input" type="number" min={p.custom.min} max={p.custom.max} step="1" bind:value={amount} />
        <span class="meta">{amount} DP{tierBonus(amount) ? ` + ${tierBonus(amount)} bonus` : ''}</span>
        <button class="btn btn--secondary" type="button" disabled={blocked || busy !== '' || amount < p.custom.min || amount > p.custom.max} onclick={() => buy({ customAmount: Math.floor(amount) }, 'custom')}>Buy {amount + tierBonus(amount)} DP</button>
      </div>
    {/if}
  </div>
  <section class="srow howdp" aria-labelledby="h-how">
    <h2 id="h-how">How Donation Points work</h2>
    <ul>
      <li>1 DP = 1 {p.currency}, the rate Ascension used. Bigger packs add the same bonus tiers: {p.bonusTiers.map((t) => `${money(t.min * 100, p!.currency)} +${t.bonusDp}`).join(' · ')}.</li>
      <li>Points are credited only when the payment provider confirms the payment, usually within seconds. The receipt page shows the status.</li>
      <li>Donation Points never expire. They buy cosmetics, convenience and character services — never power.</li>
      <li>Point packs are refunded only by a Game Master. Items bought with DP can be requested back as DP within {shop.config?.refundDays ?? 14} days while unused.</li>
    </ul>
    <p><a href="/shop/orders/?tab=payments">Your payments and receipts</a></p>
  </section>
{:else if !error}<p class="muted" aria-busy="true">Loading packs…</p>{/if}
