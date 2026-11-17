<script lang="ts">
  import * as et from "$lib/i18n/engine-text";
  import { num, t, tn } from "$lib/i18n";
  // Top-bar balance (spec §5.4: the same widget on every surface): the DP coin + balance; the panel adds Loyalty Points,
  // deliveries still on their way, this month's spending, "Buy points" and the purchase history. TEST while the API runs
  // the mock provider (spec §9.5).
  import { app } from "$lib/app.svelte";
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
  <Popover label={w.pending ? t("bal.labelPending", { dp: et.fmtDp(w.dp), n: w.pending }) : t("bal.label", { dp: et.fmtDp(w.dp) })} width={268} buttonClass="bal">
    {#snippet trigger()}
      <Price dp={w.dp} size="sm" />
      {#if w.pending}<span class="pend" aria-hidden="true">{w.pending}</span>{/if}
    {/snippet}
    {#snippet children(close)}
      <div class="panel-in">
        <div class="mi-head">{t("bal.yours")}{#if shop.testMode}<span class="test">{t("badge.test")}</span>{/if}</div>
        <div class="big"><Price dp={w.dp} size="lg" /></div>
        <dl>
          <div><dt>Donation Points</dt><dd class="num">{et.fmtDp(w.dp)}</dd></div>
          {#if w.vp > 0}<div><dt>Loyalty Points</dt><dd class="num">{num(w.vp)} LP</dd></div>{/if}
          <div><dt>{t("bal.onTheWay")}</dt><dd class="num">{w.pending ? tn("bal.orders", w.pending) : t("bal.nothingPending")}</dd></div>
          {#if w.spentThisMonth != null}<div><dt>{t("bal.spentMonth")}</dt><dd class="num">{et.fmtDp(w.spentThisMonth)}</dd></div>{/if}
          {#if w.locked}<div class="lock"><dt>{t("bal.wallet")}</dt><dd>{t("bal.locked")}</dd></div>{/if}
        </dl>
      </div>
      <div class="mi-sep"></div>
      <button class="mi" onclick={() => go("points", close)}><Icon name="plus" size={16} /><span class="grow">{t("bal.buyDp")}</span></button>
      <button class="mi" onclick={() => go("orders", close)}><Icon name="receipt" size={16} /><span class="grow">{t("bal.history")}</span></button>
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
