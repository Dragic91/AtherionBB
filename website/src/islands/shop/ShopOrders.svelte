<script lang="ts">
  // Orders area (spec §13.5 #12 #13 #20): purchase history with live delivery state (refreshes while something is on
  // its way), Undo, re-send of failed lines, refund request (reason + lines); payments/receipts; the points ledger;
  // gifts received; notices; spending this month and a self-set monthly limit. TEST rows are labelled.
  import { onMount, tick as nextTick } from 'svelte';
  import { request, requireSession } from '../api.ts';
  import { toast } from '../toast.ts';
  import Coin from './Coin.svelte';
  import SIcon from './SIcon.svelte';
  import { apiErr, boot, cancelOrder, clock, date, iconUrl, left, money, refreshWallet, shop, STATE, tick, type Order, type ShopArt } from './shop.svelte.ts';

  interface Payment { id: string; packSku: string; amountMinor: number; currency: string; state: string; test: boolean; createdAt: string; credited: { payment: number; bonus: number; promo: number; refunded: number } }
  interface Ledger { id: number; currency: 'DP' | 'VP'; delta: number; balanceAfter: number; reason: string; orderId: string | null; paymentId: string | null; test: boolean; at: string }
  interface Notice { id: number; kind: string; orderId: string | null; name: string | null; at: string; seen: boolean }
  const TABS: Array<[string, string]> = [['orders', 'Orders'], ['payments', 'Payments'], ['ledger', 'Points history'], ['gifts', 'Gifts received'], ['notices', 'Notices']];
  const REASON: Record<string, string> = { payment: 'Payment', pack_bonus: 'Pack bonus', promo: 'Event bonus', vote: 'Vote', gm_grant: 'Granted by a Game Master', purchase: 'Purchase', refund: 'Refund', chargeback: 'Chargeback', gift_sent: 'Gift sent', gift_received: 'Gift received', correction: 'Correction' };
  let { art = null }: { art?: ShopArt | null } = $props();
  let tab = $state('orders');
  let orders = $state<Order[]>([]);
  let gifts = $state<Order[]>([]);
  let payments = $state<Payment[]>([]);
  let ledger = $state<Ledger[]>([]);
  let notices = $state<Notice[]>([]);
  let spent = $state(0);
  let limit = $state('');
  let error = $state('');
  let loaded = $state(false);
  let refundFor = $state<Order | null>(null);
  let refundReason = $state('');
  let refundLines = $state<number[]>([]);
  let dlg: HTMLDialogElement | undefined = $state();
  let poll = 0;

  const stClass = (s: string) => (['delivered', 'mailed', 'succeeded'].includes(s) ? 'st st--ok' : ['failed', 'charged_back', 'cancelled', 'refunded'].includes(s) ? 'st st--err' : s === 'skipped_owned' ? 'st st--muted' : 'st');
  async function load() {
    try {
      if (tab === 'orders') { const r = await request<{ items: Order[]; spentThisMonth: number }>('GET', '/shop/orders'); orders = r.items; spent = r.spentThisMonth; }
      if (tab === 'payments') payments = (await request<{ items: Payment[] }>('GET', '/shop/payments')).items;
      if (tab === 'ledger') ledger = (await request<{ items: Ledger[] }>('GET', '/shop/ledger')).items;
      if (tab === 'gifts') gifts = (await request<{ items: Order[] }>('GET', '/shop/gifts')).items;
      if (tab === 'notices') {
        notices = (await request<{ items: Notice[] }>('GET', '/shop/notices')).items;
        if (notices.some((n) => !n.seen)) { await request('POST', '/shop/notices/seen', { all: true }); await refreshWallet(); }
      }
    } catch (e) { error = apiErr(e); }
    loaded = true;
    clearTimeout(poll);
    if (tab === 'orders' && orders.some((o) => ['paid', 'delivering'].includes(o.state))) poll = window.setTimeout(load, 5000);
  }
  onMount(async () => {
    tick();
    const t = new URLSearchParams(location.search).get('tab');
    if (t && TABS.some(([k]) => k === t)) tab = t;
    if (!(await requireSession())) return;
    await boot();
    limit = shop.wallet?.monthlyLimit ? String(shop.wallet.monthlyLimit) : '';
    await load();
    return () => clearTimeout(poll);
  });
  function show(t: string) { tab = t; loaded = false; error = ''; history.replaceState(null, '', `?tab=${t}`); load(); }
  async function undo(o: Order) {
    try { await cancelOrder(o.id); toast('success', 'Order cancelled. Your points are back.'); await load(); } catch (e) { toast('error', apiErr(e)); }
  }
  async function resend(o: Order) {
    try { await request('POST', `/shop/orders/${o.id}/resend`); toast('success', 'Delivery requested again.'); await load(); } catch (e) { toast('error', apiErr(e)); }
  }
  async function askRefund(o: Order) {
    refundFor = o; refundReason = ''; refundLines = o.lines.filter((l) => l.refundable && ['delivered', 'mailed'].includes(l.state)).map((l) => l.lineNo);
    await nextTick(); dlg?.showModal();
  }
  async function sendRefund(e: SubmitEvent) {
    e.preventDefault();
    if (!refundFor) return;
    try { await request('POST', `/shop/orders/${refundFor.id}/refund-request`, { reason: refundReason, lines: refundLines }); toast('success', 'Refund request sent. A Game Master decides; you get a notice.'); dlg?.close(); await load(); }
    catch (err) { toast('error', apiErr(err)); }
  }
  async function saveLimit(e: SubmitEvent) {
    e.preventDefault();
    try { await request('PATCH', '/shop/wallet', { monthlyLimit: limit ? Number(limit) : null }); await refreshWallet(); toast('success', limit ? `Monthly limit set to ${limit} DP.` : 'Monthly limit removed.'); }
    catch (err) { toast('error', apiErr(err)); }
  }
</script>

<div class="tabs__list" role="tablist" aria-label="Shop history">
  {#each TABS as [k, l]}<button class="tabs__tab" type="button" role="tab" id={`tab-${k}`} aria-selected={tab === k} aria-controls="shop-tab" onclick={() => show(k)}>{l}</button>{/each}
</div>
{#if shop.config?.test}<div class="test-banner" role="note"><strong>Test mode</strong><span>Payments and points marked TEST come from the mock provider (no real money).</span></div>{/if}
{#if error}<p class="field-error" role="alert">{error}</p>{/if}

<div id="shop-tab" role="tabpanel" aria-labelledby={`tab-${tab}`}>
{#if !loaded}<p class="muted" aria-busy="true">Loading…</p>
{:else if tab === 'orders'}
  <div class="admin-grid">
    <div class="pbuy"><span class="meta">Spent this month</span><Coin amount={spent} {art} big />{#if shop.wallet?.monthlyLimit}<span class="meta">of your {shop.wallet.monthlyLimit} DP limit</span>{/if}</div>
    <form class="pbuy" onsubmit={saveLimit}>
      <label class="label" for="lim">Monthly spending limit (DP, empty = none)</label>
      <div class="ftr__row"><input id="lim" class="input" type="number" min="1" inputmode="numeric" bind:value={limit} /><button class="btn btn--small" type="submit">Save</button></div>
    </form>
  </div>
  {#if orders.length === 0}<div class="notice srow"><p>No orders yet. <a href="/shop/browse/">Browse the shop</a>.</p></div>{/if}
  <div class="olist srow" data-testid="orders">
    {#each orders as o (o.id)}
      <details class="order" open={orders.length < 4} data-state={o.state}>
        <summary><strong>{date(o.createdAt)}</strong><span class={stClass(o.state)}>{STATE[o.state] ?? o.state}</span><span>{o.lines.length} {o.lines.length === 1 ? 'item' : 'items'}{o.gift ? ` · gift to ${o.gift.toCharacter}` : ''}{o.target?.name ? ` · ${o.target.name}` : ''}</span><span class="r"><Coin amount={o.totalDp} {art} /></span></summary>
        <div class="order__body">
          <ul class="lines">{#each o.lines as l (l.lineNo)}{@const li = iconUrl(art, l.icon)}<li class={`q-border-${l.quality ?? 1}`}>{#if li}<img src={li} alt="" width="40" height="40" loading="lazy" />{:else}<span class="lglyph"><SIcon name={l.kind === 'service' ? 'user' : l.kind === 'bundle' ? 'package' : 'star'} size={16} /></span>{/if}<span class={l.state === 'skipped_owned' ? 'owned' : l.quality !== null ? `q-${l.quality}` : ''}>{l.name}</span><span class={stClass(l.state)}>{STATE[l.state] ?? l.state}</span>{#if l.detail && l.state === 'pending'}<span class="meta">{l.detail}</span>{/if}<span class="r">{l.priceDp ? `${l.priceDp} DP` : l.priceVp ? `${l.priceVp} VP` : ''}</span></li>{/each}</ul>
          {#if o.gift?.message}<p class="meta">Message: “{o.gift.message}”</p>{/if}
          <p class="meta mono">Order {o.id} · {o.surface}</p>
          <div class="btn-row">
            {#if o.canCancel && o.cancelUntil && Date.parse(o.cancelUntil) > clock.now}<button class="btn btn--small" type="button" onclick={() => undo(o)}>Undo ({left(o.cancelUntil, clock.now)})</button>{/if}
            {#if o.canResend}<button class="btn btn--small" type="button" onclick={() => resend(o)}>Re-send failed items</button>{/if}
            {#if o.canRequestRefund}<button class="btn btn--small" type="button" onclick={() => askRefund(o)}>Request a refund</button>{/if}
          </div>
        </div>
      </details>
    {/each}
  </div>
{:else if tab === 'payments'}
  {#if payments.length === 0}<div class="notice"><p>No payments yet. <a href="/shop/points/">Get Donation Points</a>.</p></div>{:else}
  <table class="data-table" data-testid="payments">
    <thead><tr><th scope="col">Date</th><th scope="col">Pack</th><th scope="col">Amount</th><th scope="col">Points</th><th scope="col">State</th></tr></thead>
    <tbody>{#each payments as p (p.id)}<tr>
      <td data-label="Date"><a href={`/shop/checkout/return/?payment=${p.id}`}>{date(p.createdAt)}</a></td><td data-label="Pack">{p.packSku}</td>
      <td data-label="Amount">{money(p.amountMinor, p.currency)}{#if p.test} <span class="badge badge--err">Test</span>{/if}</td>
      <td data-label="Points" class="num">{p.credited.payment + p.credited.bonus + p.credited.promo - p.credited.refunded} DP</td>
      <td data-label="State"><span class={stClass(p.state)}>{STATE[p.state] ?? p.state}</span></td></tr>{/each}</tbody>
  </table>{/if}
{:else if tab === 'ledger'}
  {#if ledger.length === 0}<div class="notice"><p>No points movements yet.</p></div>{:else}
  <table class="data-table" data-testid="ledger">
    <thead><tr><th scope="col">Date</th><th scope="col">What</th><th scope="col">Change</th><th scope="col">Balance</th></tr></thead>
    <tbody>{#each ledger as l (l.id)}<tr><td data-label="Date">{date(l.at)}</td><td data-label="What">{REASON[l.reason] ?? l.reason}{#if l.test} <span class="badge badge--err">Test</span>{/if}</td>
      <td data-label="Change" class={`num ${l.delta < 0 ? 'st--err' : 'st--ok'}`}>{l.delta > 0 ? '+' : ''}{l.delta} {l.currency}</td><td data-label="Balance" class="num">{l.balanceAfter} {l.currency}</td></tr>{/each}</tbody>
  </table>{/if}
{:else if tab === 'gifts'}
  {#if gifts.length === 0}<div class="notice"><p>No gifts received yet.</p></div>{/if}
  <div class="olist">{#each gifts as g (g.id)}<div class="order"><div class="order__body srow"><p><strong>{g.lines.map((l) => l.name).join(', ')}</strong> from {g.gift?.from ?? 'a friend'} · {date(g.createdAt)} · <span class={stClass(g.state)}>{STATE[g.state] ?? g.state}</span></p>{#if g.gift?.message}<p>“{g.gift.message}”</p>{/if}</div></div>{/each}</div>
{:else if tab === 'notices'}
  {#if notices.length === 0}<div class="notice"><p>No notices.</p></div>{/if}
  <ul class="lines">{#each notices as n (n.id)}<li><span>{n.kind === 'sale' ? `On sale: ${n.name}` : n.kind === 'delivered' ? `Delivered${n.name ? `: ${n.name}` : ''}` : n.kind === 'refund' ? 'Refund to your balance' : n.kind === 'gift' ? `Gift received${n.name ? `: ${n.name}` : ''}` : n.kind === 'balance' ? 'Balance updated' : `Preview queued: ${n.name ?? ''}`}</span><span class="r meta">{date(n.at)}</span></li>{/each}</ul>
{/if}
</div>

{#if refundFor}
  <dialog class="sdlg" bind:this={dlg} onclose={() => (refundFor = null)} aria-labelledby="rf-h">
    <form onsubmit={sendRefund}>
      <h2 id="rf-h">Request a refund</h2>
      <p class="meta">Unused items can be refunded as Donation Points within {shop.config?.refundDays ?? 14} days. A Game Master checks the request.</p>
      <fieldset class="ftr"><legend class="label">Items</legend>
        {#each refundFor.lines.filter((l) => l.refundable && ['delivered', 'mailed'].includes(l.state)) as l (l.lineNo)}
          <label class="check"><input type="checkbox" value={l.lineNo} bind:group={refundLines} />{l.name} ({l.priceDp} DP)</label>
        {/each}
      </fieldset>
      <div class="field srow"><label for="rf-r">Why?</label><textarea id="rf-r" class="input" rows="3" maxlength="255" bind:value={refundReason} required minlength="3"></textarea></div>
      <div class="btn-row srow"><button class="btn btn--primary" type="submit" disabled={refundReason.trim().length < 3 || !refundLines.length}>Send request</button><button class="btn btn--small" type="button" onclick={() => dlg?.close()}>Cancel</button></div>
    </form>
  </dialog>
{/if}
