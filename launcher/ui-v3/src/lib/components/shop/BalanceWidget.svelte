<script lang="ts">
  // Top-bar balance (spec §5.4: the same widget on every surface): the DP coin + balance; the panel adds Loyalty Points,
  // deliveries still on their way, this month's spending, "Buy points" and the purchase history. TEST while the API runs
  // the mock provider (spec §9.5).
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import { shop } from "$lib/shop.svelte";
  import Icon from "../Icon.svelte";
  import Popover from "../Popover.svelte";
  import Price from "./Price.svelte";

  const w = $derived(shop.wallet);
  function go(view: typeof shop.view, close: () => void) {
    close();
    shop.open(view);
    app.go("shop");
  }
</script>

{#if shop.signedIn && shop.available && w}
  <Popover label={`${w.dp} DP${w.pending ? ` ${w.pending} on the way` : " balance"}`} width={268} buttonClass="bal">
    {#snippet trigger()}
      <Price dp={w.dp} size="sm" />
      {#if w.pending}<span class="pend" aria-hidden="true">{w.pending}</span>{/if}
    {/snippet}
    {#snippet children(close)}
      <div class="panel-in">
        <div class="mi-head">Your balance{#if shop.testMode}<span class="test">Test</span>{/if}</div>
        <div class="big"><Price dp={w.dp} size="lg" /></div>
        <dl>
          <div><dt>Donation Points</dt><dd class="num">{engine.fmtDp(w.dp)}</dd></div>
          {#if w.vp > 0}<div><dt>Loyalty Points</dt><dd class="num">{w.vp} LP</dd></div>{/if}
          <div><dt>On the way</dt><dd class="num">{w.pending ? `${w.pending} order${w.pending > 1 ? "s" : ""}` : "nothing pending"}</dd></div>
          {#if w.spentThisMonth != null}<div><dt>Spent this month</dt><dd class="num">{engine.fmtDp(w.spentThisMonth)}</dd></div>{/if}
          {#if w.locked}<div class="lock"><dt>Wallet</dt><dd>Locked: contact the realm team</dd></div>{/if}
        </dl>
      </div>
      <div class="mi-sep"></div>
      <button class="mi" onclick={() => go("points", close)}><Icon name="plus" size={16} /><span class="grow">Buy Donation Points</span></button>
      <button class="mi" onclick={() => go("orders", close)}><Icon name="receipt" size={16} /><span class="grow">Purchase history</span></button>
    {/snippet}
  </Popover>
{/if}

<style>
  :global(.bal) { position: relative; display: flex; align-items: center; gap: 6px; height: 30px; padding: 0 10px; border: 1px solid var(--line-2); border-radius: var(--r-xs); background: var(--surface); color: var(--text); }
  :global(.bal:hover), :global(.bal[aria-expanded="true"]) { background: var(--control); border-color: var(--outline); }
  .pend { min-width: 16px; height: 16px; padding: 0 4px; border-radius: 8px; background: var(--control-active); color: var(--text); font-size: 10px; font-weight: 700; line-height: 16px; text-align: center; }
  .panel-in { padding: 4px 0 8px; }
  .mi-head { display: flex; align-items: center; justify-content: space-between; }
  .test { padding: 1px 6px; border-radius: var(--r-xs); background: var(--warn); color: var(--ink-0); font-size: 0.66rem; letter-spacing: 0.06em; }
  .big { padding: 4px 12px 8px; }
  dl { display: grid; gap: 6px; margin: 0; padding: 0 12px; }
  dl div { display: flex; justify-content: space-between; gap: 10px; font-size: 0.86rem; }
  dt { color: var(--text-3); }
  dd { margin: 0; color: var(--text); font-weight: 500; }
  .lock dd { color: var(--err-text); }
</style>
