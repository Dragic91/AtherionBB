<script lang="ts">
  // Checkout return (spec §9.1 step 3): only SHOWS the payment status (polls GET /shop/payments/{id}); the credit is
  // made by the provider's signed webhook, never by this page. Receipt with the DP credited and the new balance.
  import { onMount } from 'svelte';
  import { request } from '../api.ts';
  import { apiErr, boot, date, money, refreshWallet, STATE } from './shop.svelte.ts';

  interface Payment { id: string; packSku: string; amountMinor: number; currency: string; state: string; test: boolean; createdAt: string; dp: number; bonusDp: number; walletDp: number | null; otherAccount?: boolean; signedIn?: boolean;
    credited: { payment: number; bonus: number; promo: number; refunded: number; chargedBack: number } }
  let p = $state<Payment | null>(null);
  let error = $state('');
  let waited = $state(0);
  const terminal = (s: string) => !['created', 'pending'].includes(s);

  onMount(() => {
    const q = new URLSearchParams(location.search);
    const id = q.get('payment') ?? '';
    // r = the signed receipt token from the provider's return link: shows this payment's status even when this browser is
    // signed in to another account (a launcher purchase) or not at all; the wallet stays private to the paying account.
    const r = q.get('r');
    let t = 0;
    const poll = async () => {
      try { p = await request<Payment>('GET', `/shop/payments/${encodeURIComponent(id)}${r ? `?r=${encodeURIComponent(r)}` : ''}`); }
      catch (e) { error = apiErr(e); return; }
      if (terminal(p.state)) { if (!p.otherAccount) await refreshWallet(); return; }
      waited += 1;
      if (waited < 40) t = window.setTimeout(poll, 1500);
    };
    boot().then(poll);
    return () => clearTimeout(t);
  });
  const ok = $derived(p?.state === 'succeeded');
</script>

{#if error}<div class="notice notice--err" role="alert"><p>{error}</p></div>
{:else if !p}<p class="muted" aria-busy="true">Checking your payment…</p>
{:else}
  {#if p.test}<div class="test-banner" role="note"><strong>Test payment</strong><span>No real money was charged.</span></div>{/if}
  {#if p.otherAccount}<div class="notice" role="note" data-testid="other-account"><p>{p.signedIn ? 'This payment was made with another account (for example in the launcher), not the one signed in here.' : 'This payment was made with an account that is not signed in here (for example in the launcher).'} Its points went to that account.</p></div>{/if}
  <section class={`notice ${ok ? 'notice--ok' : terminal(p.state) ? 'notice--err' : ''}`} aria-live="polite" data-testid="payment-status" data-state={p.state}>
    <h2>{ok ? 'Payment received' : p.state === 'pending' ? 'Payment pending' : p.state === 'created' ? 'Waiting for the payment provider…' : STATE[p.state] ?? p.state}</h2>
    {#if ok}<p>{p.credited.payment + p.credited.bonus + p.credited.promo} Donation Points were added to {p.otherAccount ? 'the account that paid' : 'your balance'}.</p>
    {:else if p.state === 'pending'}<p>The provider has not confirmed the payment yet. Points are added as soon as it does; you can close this page.</p>
    {:else if p.state === 'failed'}<p>The payment failed. Nothing was charged and no points were added.</p>
    {:else if p.state === 'cancelled'}<p>The payment was cancelled. No points were added.</p>
    {:else if p.state === 'refunded'}<p>This payment was refunded; its Donation Points were taken back.</p>
    {:else if p.state === 'charged_back'}<p>This payment was charged back; its Donation Points were taken back and the wallet is locked until a Game Master reviews it.</p>{/if}
  </section>
  <dl class="kvs srow" data-testid="receipt">
    <dt>Receipt</dt><dd class="mono">{p.id}</dd>
    <dt>Date</dt><dd>{date(p.createdAt)}</dd>
    <dt>Pack</dt><dd>{p.packSku === 'custom' ? 'Your amount' : p.packSku}</dd>
    <dt>Amount</dt><dd>{money(p.amountMinor, p.currency)}{p.test ? ' (test)' : ''}</dd>
    <dt>Donation Points</dt><dd>{p.credited.payment || p.dp} DP{(p.credited.bonus || p.bonusDp) ? ` + ${p.credited.bonus || p.bonusDp} bonus` : ''}{p.credited.promo ? ` + ${p.credited.promo} event` : ''}</dd>
    {#if p.credited.refunded}<dt>Refunded</dt><dd>−{p.credited.refunded} DP</dd>{/if}
    {#if ok && !p.otherAccount}<dt>New balance</dt><dd>{p.walletDp} DP</dd>{/if}
  </dl>
  <div class="btn-row srow"><a class="btn btn--primary" href="/shop/">Back to the shop</a><a class="btn btn--small" href="/shop/orders/?tab=payments">All payments</a></div>
{/if}
