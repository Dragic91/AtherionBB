<script lang="ts">
  // Staff page (spec §11 "A", §12): the website twin of the `.shop` GM commands — integrity, refund requests, orders
  // (refund keep/deny, redeliver), payments (money refund via the provider; chargeback simulation with the mock),
  // wallets (lookup, grant/correction, lock), sales and promotions (end time required), wipe of test DP. bb-api
  // refuses everything here for non-staff accounts; every action needs a reason and is audited.
  import { onMount } from 'svelte';
  import { request, requireSession } from '../api.ts';
  import { toast } from '../toast.ts';
  import { apiErr, boot, date, money } from './shop.svelte.ts';

  type Row = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
  const TABS: Array<[string, string]> = [['overview', 'Overview'], ['orders', 'Orders'], ['payments', 'Payments'], ['wallets', 'Wallets'], ['sales', 'Sales & promotions'], ['test', 'Test data']];
  let tab = $state('overview');
  let denied = $state(false);
  let error = $state('');
  let integrity = $state<Row | null>(null);
  let orders = $state<Row[]>([]);
  let requests = $state(0);
  let payments = $state<Row[]>([]);
  let wallet = $state<Row | null>(null);
  let rules = $state<Row | null>(null);
  let who = $state('');
  let reason = $state('');
  let amount = $state('');
  let filter = $state('');
  let rule = $state({ scope: 'offer', ref: '', pct: '20', days: '3', label: '' });

  async function call<T = Row>(method: string, path: string, body?: unknown): Promise<T | null> {
    try { return await request<T>(method, `/shop/admin${path}`, body); }
    catch (e) { if ((e as { status?: number }).status === 403) denied = true; else toast('error', apiErr(e)); return null; }
  }
  async function load() {
    if (tab === 'overview') { integrity = await call('GET', '/integrity'); const o = await call('GET', '/orders?state=refund_requested'); orders = o?.items ?? []; requests = o?.refundRequests ?? 0; }
    if (tab === 'orders') { const o = await call('GET', `/orders${filter ? `?state=${encodeURIComponent(filter)}` : ''}`); orders = o?.items ?? []; }
    if (tab === 'payments') payments = (await call('GET', '/payments'))?.items ?? [];
    if (tab === 'sales') rules = await call('GET', '/rules');
  }
  onMount(async () => { if (!(await requireSession())) return; await boot(); await load(); });
  function show(t: string) { tab = t; load(); }
  const need = () => { if (reason.trim().length < 3) { toast('warn', 'Enter a reason (it goes into the audit log).'); return false; } return true; };
  async function refund(id: string, deny = false) { if (!need()) return; if (await call('POST', `/orders/${id}/refund`, { mode: 'keep', deny, reason })) { toast('success', deny ? 'Refund denied.' : 'Refunded as DP (items kept; revoke in game with .shop refund).'); load(); } }
  async function redeliver(id: string) { if (await call('POST', `/orders/${id}/redeliver`, { reason })) { toast('success', 'Requeued for delivery.'); load(); } }
  async function payRefund(id: string) { if (!need()) return; if (await call('POST', `/payments/${id}/refund`, { reason })) { toast('success', 'Refund sent to the provider.'); load(); } }
  async function chargeback(id: string) { if (!need()) return; if (await call('POST', `/payments/${id}/chargeback`, { reason })) { toast('success', 'Chargeback simulated (mock).'); load(); } }
  async function lookup(e: SubmitEvent) { e.preventDefault(); wallet = await call('GET', `/wallets?account=${encodeURIComponent(who)}`); }
  async function grant() { if (!need()) return; if (await call('POST', '/grant', { account: who, dp: Number(amount), reason })) { toast('success', 'Done.'); wallet = await call('GET', `/wallets?account=${encodeURIComponent(who)}`); } }
  async function lock(on: boolean) { if (!need()) return; if (await call('POST', `/wallets/${encodeURIComponent(who)}/${on ? 'lock' : 'unlock'}`, { reason })) wallet = await call('GET', `/wallets?account=${encodeURIComponent(who)}`); }
  async function addRule(e: SubmitEvent) {
    e.preventDefault();
    const now = Math.floor(Date.now() / 1000);
    if (await call('POST', '/rules', { scope: rule.scope, ref: rule.scope === 'all' ? null : rule.ref, pct: Number(rule.pct), endsAt: now + Number(rule.days) * 86400, label: rule.label || null })) { toast('success', 'Sale added.'); load(); }
  }
  async function promo(id: number, on: boolean) {
    if (!need()) return;
    const endsAt = on ? Math.floor(Date.now() / 1000) + Number(rule.days) * 86400 : undefined;
    if (await call('PATCH', `/promos/${id}`, { enabled: on, endsAt, reason })) { toast('success', on ? `Promotion on for ${rule.days} days.` : 'Promotion off.'); load(); }
  }
  async function wipe() { if (!confirm('Remove every test-mode DP from all wallets?')) return; const r = await call('POST', '/wipe-test', { confirm: 'wipe-test' }); if (r) toast('success', `Test DP removed from ${r.accounts.length} accounts.`); }
</script>

{#if denied}<div class="notice notice--err" role="alert"><p>This page is for Game Masters only.</p></div>
{:else}
<div class="tabs__list" role="tablist" aria-label="Shop admin">
  {#each TABS as [k, l]}<button class="tabs__tab" type="button" role="tab" aria-selected={tab === k} onclick={() => show(k)}>{l}</button>{/each}
</div>
<div class="field"><label for="ad-reason">Reason for the audit log (needed for every change)</label><input id="ad-reason" class="input" bind:value={reason} maxlength="200" /></div>
{#if error}<p class="field-error" role="alert">{error}</p>{/if}

{#if tab === 'overview'}
  <div class="admin-grid srow">
    <div class="pbuy" data-testid="integrity"><h2>Integrity</h2>{#if integrity}<p class={integrity.ok ? 'st st--ok' : 'st st--err'}>{integrity.ok ? 'Ledger and wallets agree' : 'Mismatch found'}</p>
      <p class="meta">{integrity.wallets} wallets · {integrity.walletMismatches.length} mismatches · {integrity.stuckOrders.length} stuck orders · {integrity.uncreditedPayments.length} uncredited payments · {date(integrity.checkedAt)}</p>{/if}</div>
    <div class="pbuy"><h2>Refund requests</h2><p class="coin coin--big">{requests}</p></div>
  </div>
  {#if orders.length}<h2 class="srow">Waiting for a decision</h2>{/if}
  <div class="olist srow">{#each orders as o (o.id)}<div class="order"><div class="order__body srow"><p class="mono">{o.id} · account {o.accountId} · {o.totalDp} DP · {date(o.createdAt)}</p><div class="btn-row"><button class="btn btn--small" type="button" onclick={() => refund(o.id)}>Refund (keep items)</button><button class="btn btn--small btn--danger" type="button" onclick={() => refund(o.id, true)}>Deny</button></div></div></div>{/each}</div>
{:else if tab === 'orders'}
  <div class="field srow"><label for="ad-st">State</label><select id="ad-st" class="input" bind:value={filter} onchange={load}><option value="">All</option>{#each ['paid', 'delivering', 'delivered', 'partially_delivered', 'failed', 'refund_requested', 'refunded', 'cancelled'] as s}<option>{s}</option>{/each}</select></div>
  <table class="data-table srow"><thead><tr><th scope="col">Order</th><th scope="col">Account</th><th scope="col">State</th><th scope="col">DP</th><th scope="col">Actions</th></tr></thead>
    <tbody>{#each orders as o (o.id)}<tr><td data-label="Order" class="mono">{o.id}</td><td data-label="Account">{o.accountId}</td><td data-label="State">{o.state}</td><td data-label="DP" class="num">{o.totalDp}</td>
      <td data-label="Actions"><button class="btn btn--small" type="button" onclick={() => redeliver(o.id)}>Redeliver</button> <button class="btn btn--small" type="button" onclick={() => refund(o.id)}>Refund</button></td></tr>{/each}</tbody></table>
{:else if tab === 'payments'}
  <table class="data-table srow"><thead><tr><th scope="col">Payment</th><th scope="col">Account</th><th scope="col">Amount</th><th scope="col">State</th><th scope="col">Actions</th></tr></thead>
    <tbody>{#each payments as p (p.id)}<tr><td data-label="Payment" class="mono">{p.id}</td><td data-label="Account">{p.accountId}</td><td data-label="Amount">{money(p.amountMinor, p.currency)}{p.test ? ' (test)' : ''}</td><td data-label="State">{p.state}</td>
      <td data-label="Actions">{#if ['succeeded', 'refunded'].includes(p.state)}<button class="btn btn--small" type="button" onclick={() => payRefund(p.id)}>Refund money</button> {#if p.provider === 'mock'}<button class="btn btn--small btn--danger" type="button" onclick={() => chargeback(p.id)}>Simulate chargeback</button>{/if}{/if}</td></tr>{/each}</tbody></table>
{:else if tab === 'wallets'}
  <form class="toolbar srow" onsubmit={lookup}><div class="field"><label for="ad-who">Account name, id or character</label><input id="ad-who" class="input" bind:value={who} /></div><button class="btn btn--small" type="submit">Look up</button></form>
  {#if wallet}
    <div class="pbuy"><p>Account {wallet.accountId}: <strong>{wallet.dp} DP</strong> · {wallet.vp} VP · promo {wallet.promoDp}{wallet.locked ? ' · LOCKED' : ''}</p>
      <div class="toolbar"><div class="field"><label for="ad-amt">Grant DP (negative = correction)</label><input id="ad-amt" class="input" type="number" bind:value={amount} /></div><button class="btn btn--small" type="button" onclick={grant}>Apply</button>
        <button class="btn btn--small" type="button" onclick={() => lock(!wallet!.locked)}>{wallet.locked ? 'Unlock wallet' : 'Lock wallet'}</button></div>
      <ul class="lines">{#each wallet.ledger as l (l.id)}<li><span>{l.reason}</span><span class="meta">{l.actor}</span><span class="r num">{l.delta > 0 ? '+' : ''}{l.delta} {l.currency} → {l.balanceAfter}</span></li>{/each}</ul></div>
  {/if}
{:else if tab === 'sales'}
  <form class="pbuy srow" onsubmit={addRule}>
    <h2>New sale (always with an end)</h2>
    <div class="toolbar">
      <div class="field"><label for="r-scope">Scope</label><select id="r-scope" class="input" bind:value={rule.scope}><option value="offer">One offer (SKU)</option><option value="category">Category (slug)</option><option value="all">Everything</option></select></div>
      <div class="field"><label for="r-ref">SKU / category</label><input id="r-ref" class="input" bind:value={rule.ref} disabled={rule.scope === 'all'} /></div>
      <div class="field"><label for="r-pct">Percent off</label><input id="r-pct" class="input" type="number" min="1" max="90" bind:value={rule.pct} /></div>
      <div class="field"><label for="r-days">Days</label><input id="r-days" class="input" type="number" min="1" max="62" bind:value={rule.days} /></div>
      <div class="field"><label for="r-label">Label</label><input id="r-label" class="input" bind:value={rule.label} maxlength="64" /></div>
    </div>
    <div class="btn-row"><button class="btn btn--small btn--buy" type="submit">Add sale</button></div>
  </form>
  {#if rules}
    <h2 class="srow">Promotions (off by default)</h2>
    <ul class="lines">{#each rules.promos as p (p.id)}<li><span>{p.label ?? p.kind}</span><span class="meta">{p.evidence}</span><span class="r"><button class="btn btn--small" type="button" onclick={() => promo(p.id, !p.enabled)}>{p.enabled ? 'Turn off' : `Turn on for ${rule.days} days`}</button></span></li>{/each}</ul>
    <h2 class="srow">Sales</h2>
    <ul class="lines">{#each rules.rules as r (r.id)}<li><span>{r.label ?? 'Sale'}: {r.scope} {r.ref ?? ''} {r.pct ? `−${r.pct}%` : `${r.priceDp} DP`}</span><span class="r meta">{r.active ? 'active' : 'inactive'} · ends {date(r.endsAt)}</span></li>{/each}</ul>
  {/if}
{:else if tab === 'test'}
  <div class="pbuy srow"><h2>Remove test-mode DP</h2><p>Before the shop goes live, remove every Donation Point that came from mock (test) payments. Nothing is deleted: correction rows are written and audited.</p><div class="btn-row"><button class="btn btn--danger" type="button" onclick={wipe}>Wipe test DP</button></div></div>
{/if}
{/if}
