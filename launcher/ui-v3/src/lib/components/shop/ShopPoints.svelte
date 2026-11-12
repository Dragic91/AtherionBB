<script lang="ts">
  // Buy Donation Points (spec §5.2 packs with the live bonus tiers, §9.1 flow): the pack opens the provider's checkout in
  // the system browser (never an embedded page); this view follows the payment until the webhook credits it. While the
  // API runs the mock provider every step says TEST PAYMENT (spec §9.3/§9.5); a public launcher build has no mock route.
  // Real-money amounts appear only here (spec §13.5 #19).
  import { app } from "$lib/app.svelte";
  import { artFallback, shopDp } from "$lib/art";
  import * as engine from "$lib/engine";
  import type { CommandError, ShopPack, ShopPacks, ShopPayment } from "$lib/engine";
  import { shop } from "$lib/shop.svelte";
  import { onMount } from "svelte";
  import Icon from "../Icon.svelte";

  let packs = $state<ShopPacks | null>(null);
  let err = $state("");
  let pay = $state<ShopPayment | null>(null);
  let opening = $state<string | null>(null);
  let checkoutUrl = $state("");
  let poll: ReturnType<typeof setInterval> | undefined;
  onMount(() => {
    engine
      .shopPacks()
      .then((p) => (packs = p))
      .catch((e) => (err = engine.shopErrorText(e)));
    return () => clearInterval(poll);
  });
  const test = $derived(!!packs?.test || shop.testMode);
  const can = $derived(shop.signedIn && !shop.offline && shop.paymentsAvailable);
  const best = $derived(packs ? packs.packs.reduce((a, p) => (p.bonusDp / p.dp > a.bonusDp / a.dp ? p : a), packs.packs[0]) : null);

  async function buy(p: ShopPack) {
    if (!can || opening) return;
    opening = p.sku;
    err = "";
    try {
      const c = await engine.shopCheckout(p.sku, engine.newIdemKey());
      checkoutUrl = c.checkoutUrl;
      pay = await engine.shopPayment(c.paymentId).catch(() => ({ id: c.paymentId, packSku: p.sku, amountMinor: p.priceMinor, currency: p.currency, dp: p.dp, bonusDp: p.bonusDp, state: "created", test: c.test, createdAt: new Date().toISOString() }) as ShopPayment);
      clearInterval(poll);
      const started = Date.now();
      poll = setInterval(async () => {
        if (!pay || Date.now() - started > 15 * 60_000) return clearInterval(poll);
        pay = await engine.shopPayment(pay.id).catch(() => pay);
        if (pay && !["created", "pending"].includes(pay.state)) {
          clearInterval(poll);
          void shop.refreshWallet();
          if (pay.state === "succeeded") app.toast("success", `${pay.dp + pay.bonusDp} Donation Points added${pay.test ? " (test)" : ""}`);
        }
      }, 2000);
    } catch (e) {
      err = engine.shopErrorText(e as CommandError);
    } finally {
      opening = null;
    }
  }
  const STATE: Record<string, string> = { created: "Waiting for the payment page", pending: "Waiting for the payment", succeeded: "Paid: the points are in your wallet", failed: "The payment failed: nothing was charged", cancelled: "The payment was cancelled", refunded: "Refunded", charged_back: "Charged back" };
</script>

<section class="points" aria-labelledby="sp-title">
  <div class="head">
    <div>
      <div class="eyebrow">Your shop</div>
      <h1 id="sp-title" class="h-display">Buy Donation Points</h1>
      <p class="sub">1 Donation Point = 1 US dollar, with the live bonus on bigger packs. Points never expire.</p>
    </div>
    {#if shop.wallet}<div class="have"><span class="dim">You have</span><b class="num">{engine.fmtDp(shop.wallet.dp)}</b></div>{/if}
  </div>

  {#if test}
    <div class="testbar" role="note"><Icon name="alert" size={18} /><span><b>TEST PAYMENT</b> — no real money is charged. The account server runs the mock payment provider; test points can be wiped before the shop goes live.</span></div>
  {/if}
  {#if !shop.paymentsAvailable && shop.config}
    <p class="na" role="status"><Icon name="lock" size={16} />Payments are not available{shop.config.provider === "mock" ? " in this launcher build" : " on this server"}. Points can still be granted by the realm team.</p>
  {/if}

  {#if pay}
    <div class="wait" aria-live="polite">
      <span class="wi" class:ok={pay.state === "succeeded"} class:bad={["failed", "cancelled"].includes(pay.state)}><Icon name={pay.state === "succeeded" ? "checkCircle" : ["failed", "cancelled"].includes(pay.state) ? "xCircle" : "external"} size={26} /></span>
      <div class="wt">
        <b>{STATE[pay.state] ?? pay.state}</b>
        <span>{pay.dp} DP + {pay.bonusDp} bonus · {engine.fmtMoney(pay.amountMinor, pay.currency)}{pay.test ? " · test payment" : ""}</span>
        {#if ["created", "pending"].includes(pay.state)}<span class="dim">Finish the {pay.test ? "test " : ""}payment in the browser window that just opened. This page updates by itself.</span><span class="url mono">{checkoutUrl}</span>{/if}
      </div>
      {#if !["created", "pending"].includes(pay.state)}<button class="btn sm" onclick={() => (pay = null)}>Done</button>{/if}
    </div>
  {/if}

  {#if err}<p class="err" role="alert"><Icon name="xCircle" size={16} />{err}</p>{/if}

  {#if !packs && !err}
    <div class="grid">{#each Array(7) as _}<div class="skel psk"></div>{/each}</div>
  {:else if packs}
    <ul class="grid" aria-label="Point packs">
      {#each packs.packs as p (p.sku)}
        <li class="pack" class:best={best?.sku === p.sku}>
          {#if best?.sku === p.sku}<span class="flag">Best bonus</span>{/if}
          <span class="coin" aria-hidden="true"><img src={shopDp()} use:artFallback alt="" /></span>
          <span class="dp num">{p.dp.toLocaleString("en-US")} <small>DP</small></span>
          <span class="bonus num">{p.bonusDp ? `+ ${p.bonusDp} bonus DP` : "no bonus"}</span>
          <button class="btn primary" disabled={!can || !!opening} aria-label={`Buy ${p.dp} Donation Points plus ${p.bonusDp} bonus for ${engine.fmtMoney(p.priceMinor, p.currency)}${test ? ", test payment" : ""}`} onclick={() => buy(p)}>
            {opening === p.sku ? "Opening…" : engine.fmtMoney(p.priceMinor, p.currency)}
          </button>
          {#if test}<span class="tl">Test payment</span>{/if}
        </li>
      {/each}
    </ul>
  {/if}
  <p class="fine">Donation Points cannot be exchanged back into money. Point packs are refunded only by the realm team. Every purchase is listed under Orders &amp; history.</p>
</section>

<style>
  .points { display: grid; gap: 14px; }
  .head { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; flex-wrap: wrap; }
  .head h1 { margin: 2px 0 0; font-size: 1.5rem; }
  .sub { margin: 4px 0 0; color: var(--text-2); font-size: 0.92rem; }
  .have { display: grid; justify-items: end; }
  .have b { font-family: var(--f-head); font-size: 1.3rem; color: var(--text); }
  .testbar { display: flex; align-items: center; gap: 12px; padding: 12px 16px; border-radius: var(--r-s); background: color-mix(in srgb, var(--err) 16%, var(--surface)); border: 1px solid var(--err-line); color: var(--text); font-size: 0.9rem; }
  .testbar :global(svg) { color: var(--err); flex: none; }
  .testbar b { color: var(--err-text); letter-spacing: 0.04em; }
  .na { display: flex; align-items: center; gap: 8px; margin: 0; padding: 10px 14px; border-radius: var(--r-s); background: var(--surface); color: var(--text-2); }
  .grid { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 12px; }
  .psk { height: 200px; }
  .pack { position: relative; display: grid; justify-items: center; gap: 6px; padding: 18px 12px 14px; border-radius: var(--r-s); background: var(--surface); text-align: center; }
  .pack.best { box-shadow: inset 0 0 0 1px var(--accent); }
  .flag { position: absolute; top: 8px; left: 50%; transform: translateX(-50%); padding: 1px 7px; border-radius: var(--r-xs); background: var(--primary); color: var(--on-primary); font-family: var(--f-head); font-size: 0.64rem; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; white-space: nowrap; }
  .coin { position: relative; width: 52px; height: 52px; margin-top: 8px; border-radius: 50%; overflow: hidden; background: radial-gradient(circle at 35% 30%, #ffe08a, #e0a526 60%, #9c6a10); box-shadow: 0 6px 16px rgba(0, 0, 0, 0.45); }
  .coin img { position: absolute; inset: -4px; width: calc(100% + 8px); height: calc(100% + 8px); }
  .dp { font-family: var(--f-head); font-weight: 700; font-size: 1.4rem; color: var(--text); }
  .dp small { font-size: 0.8rem; color: var(--text-2); }
  .bonus { font-size: 0.84rem; color: var(--accent); font-weight: 600; min-height: 1.2em; }
  .pack .btn { width: 100%; margin-top: 4px; }
  .tl { font-size: 0.7rem; color: var(--warn); font-family: var(--f-head); font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; }
  .wait { display: flex; align-items: center; gap: 14px; padding: 14px 16px; border-radius: var(--r-s); background: var(--surface); }
  .wi { color: var(--accent); }
  .wi.ok { color: var(--ok); }
  .wi.bad { color: var(--err); }
  .wt { flex: 1; display: grid; gap: 2px; font-size: 0.88rem; color: var(--text-2); min-width: 0; }
  .wt b { color: var(--text); font-size: 0.98rem; }
  .url { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; color: var(--text-3); user-select: text; }
  .err { display: flex; align-items: center; gap: 8px; margin: 0; color: var(--err-text); }
  .fine { margin: 4px 0 0; font-size: 0.8rem; color: var(--text-3); }
</style>
