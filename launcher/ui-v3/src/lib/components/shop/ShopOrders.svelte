<script lang="ts">
  import * as et from "$lib/i18n/engine-text";
  import { dateTime } from "$lib/format";
  import { num, t, tk } from "$lib/i18n";
  // Orders & history (spec §13.5 #12-13, #20): orders with their live delivery state per line (refreshed while one is on
  // its way), Undo while the API allows it, refund requests (14 days, unused, not for delivered gifts: spec §8.6), the
  // Donation Points ledger and the point purchases, every test row marked TEST.
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { CommandError, ShopLedgerRow, ShopOrder, ShopPayment } from "$lib/engine";
  import { shop } from "$lib/shop.svelte";
  import { onMount } from "svelte";
  import Icon from "../Icon.svelte";
  import Modal from "../Modal.svelte";
  import Segmented from "../Segmented.svelte";

  let tab = $state<"orders" | "ledger" | "payments">("orders");
  let orders = $state<ShopOrder[] | null>(null);
  let ledger = $state<ShopLedgerRow[] | null>(null);
  let payments = $state<ShopPayment[] | null>(null);
  let err = $state("");
  let refundFor = $state<ShopOrder | null>(null);
  let reason = $state("");
  let refundErr = $state<CommandError | null>(null);

  async function load() {
    err = "";
    try {
      const [o, l, p] = await Promise.all([engine.shopOrders(), engine.shopLedger(), engine.shopPayments()]);
      orders = o.items;
      ledger = l.items;
      payments = p.items;
    } catch (e) {
      err = et.shopErrorText(e as CommandError);
    }
  }
  onMount(() => {
    void load();
    const timer = setInterval(() => {
      if (orders?.some((o) => ["created", "paid", "delivering"].includes(o.state))) void load();
    }, 3000);
    return () => clearInterval(timer);
  });
  const fmt = (iso?: string | null) => (iso ? dateTime(iso, true) : "");
  const reasonLabel = (r: string) => tk(`ledger.${r}`, r);
  const refundable = (o: ShopOrder) => !o.gift && ["delivered", "partially_delivered"].includes(o.state) && Date.now() - Date.parse(o.createdAt) < 14 * 86400_000;
  async function undo(o: ShopOrder) {
    try {
      await engine.shopOrderCancel(o.id);
      app.toast("info", t("co.cancelledToast"));
      void shop.refreshWallet();
      await load();
    } catch (e) {
      app.toast("error", et.shopErrorText(e as CommandError));
    }
  }
  async function resend(o: ShopOrder) {
    try {
      await engine.shopOrderResend(o.id);
      app.toast("success", t("orders.resent"));
      await load();
    } catch (e) {
      app.toast("error", et.shopErrorText(e as CommandError));
    }
  }
  async function sendRefund() {
    if (!refundFor) return;
    refundErr = null;
    try {
      await engine.shopRefundRequest(refundFor.id, reason.trim());
      app.toast("success", t("orders.refundRequested"));
      refundFor = null;
      reason = "";
      await load();
    } catch (e) {
      refundErr = e as CommandError;
    }
  }
  const w = $derived(shop.wallet);
</script>

<section class="orders" aria-labelledby="so-title">
  <div class="head">
    <div>
      <div class="eyebrow">{t("shop.yourShop")}</div>
      <h1 id="so-title" class="h-display">{t("orders.title")}</h1>
    </div>
    {#if w}
      <dl class="spend">
        <div><dt>{t("orders.balance")}</dt><dd class="num">{et.fmtDp(w.dp)}</dd></div>
        {#if w.spentThisMonth != null}<div><dt>{t("bal.spentMonth")}</dt><dd class="num">{et.fmtDp(w.spentThisMonth)}{w.monthlyLimit ? ` ${t("orders.ofLimit", { n: w.monthlyLimit })}` : ""}</dd></div>{/if}
        <div><dt>{t("bal.onTheWay")}</dt><dd class="num">{w.pending}</dd></div>
      </dl>
    {/if}
  </div>
  <Segmented label={t("orders.history")} value={tab} options={[{ value: "orders", label: t("orders.tabOrders") }, { value: "ledger", label: "Donation Points" }, { value: "payments", label: t("orders.tabPayments") }]} onchange={(v) => (tab = v)} />

  {#if err}
    <div class="empty" role="alert"><Icon name="alert" size={24} />{err}<button class="btn sm" onclick={load}>{t("common.tryAgain")}</button></div>
  {:else if tab === "orders"}
    {#if !orders}
      {#each [0, 1, 2] as _}<div class="skel osk"></div>{/each}
    {:else if !orders.length}
      <div class="empty"><Icon name="receipt" size={26} /><b>{t("orders.none")}</b><span>{t("orders.noneHint")}</span></div>
    {:else}
      <ul class="olist">
        {#each orders as o (o.id)}
          {@const s = et.orderState(o.state)}
          <li class="ord">
            <div class="oh">
              <span class="state"><span class="dot" class:ok={s.tone === "ok"} class:warn={s.tone === "warn"} class:err={s.tone === "err"}></span>{s.label}</span>
              {#if o.test}<span class="tt">{t("badge.test")}</span>{/if}
              <span class="grow"></span>
              <span class="dim num">{fmt(o.createdAt)}</span>
            </div>
            <div class="ob">
              <div class="ol">
                {#each o.lines as l (l.lineNo)}<div class="line"><span class="ln">{l.name}{l.count > 1 ? ` ×${l.count}` : ""}</span><span class="lst">{l.detail && l.detail.toLowerCase().startsWith((engine.LINE_STATE[l.state] ?? "").toLowerCase()) ? l.detail : `${et.lineState(l.state)}${l.detail ? ` · ${l.detail}` : ""}`}</span></div>{/each}
              </div>
              <div class="om">
                <b class="num">{et.fmtDp(o.totalDp)}</b>
                <span class="dim">{o.gift ? (o.gift.toCharacter ? t("orders.giftTo", { name: o.gift.toCharacter }) : o.gift.from ? t("orders.giftFrom", { name: o.gift.from }) : t("badge.gift")) : o.target ? t("orders.to", { name: o.target.name }) : t("orders.accountWide")} · {o.surface === "ingame" ? t("orders.inGame") : o.surface === "gm" ? t("orders.realmTeam") : o.surface === "launcher" ? t("orders.launcher") : o.surface === "web" ? t("orders.web") : o.surface}</span>
                {#if o.gift?.message}<span class="msg">“{o.gift.message}”</span>{/if}
              </div>
            </div>
            <div class="oa">
              <span class="dim num oid">{t("co.orderNo", { id: o.id })}</span>
              {#if o.state === "paid" && o.cancellableUntil && Date.parse(o.cancellableUntil) > app.now}<button class="btn sm" onclick={() => undo(o)}><Icon name="undo" size={14} />{t("orders.undo")}</button>{/if}
              {#if o.canResend}<button class="btn sm" onclick={() => resend(o)}><Icon name="refresh" size={14} />{t("orders.resend")}</button>{/if}
              {#if o.canRequestRefund ?? refundable(o)}<button class="btn sm ghost" onclick={() => { refundFor = o; reason = ""; refundErr = null; }}>{t("orders.refund")}</button>{/if}
            </div>
          </li>
        {/each}
      </ul>
    {/if}
  {:else if tab === "ledger"}
    {#if !ledger}<div class="skel osk"></div>
    {:else}
      <div class="panel tw">
        <table class="data">
          <caption class="sr-only">{t("orders.ledgerCaption")}</caption>
          <thead><tr><th scope="col">{t("orders.date")}</th><th scope="col">{t("orders.what")}</th><th scope="col" class="r">{t("orders.change")}</th><th scope="col" class="r">{t("orders.balance")}</th></tr></thead>
          <tbody>
            {#each ledger as r (r.id)}
              <tr><td class="num">{fmt(r.createdAt)}</td><td>{reasonLabel(r.reason)}{#if r.note?.startsWith("test")}<span class="tt">{t("badge.test")}</span>{/if}</td><td class="r num" class:pos={r.delta > 0}>{r.delta > 0 ? "+" : ""}{num(r.delta)} {r.currency === "VP" ? "LP" : "DP"}</td><td class="r num">{num(r.balanceAfter)}</td></tr>
            {:else}<tr><td colspan="4" class="dim">{t("orders.noChanges")}</td></tr>{/each}
          </tbody>
        </table>
      </div>
    {/if}
  {:else}
    {#if !payments}<div class="skel osk"></div>
    {:else}
      <div class="panel tw">
        <table class="data">
          <caption class="sr-only">{t("orders.tabPayments")}</caption>
          <thead><tr><th scope="col">{t("orders.date")}</th><th scope="col">{t("orders.pack")}</th><th scope="col" class="r">{t("orders.paid")}</th><th scope="col" class="r">{t("orders.points")}</th><th scope="col">{t("orders.state")}</th></tr></thead>
          <tbody>
            {#each payments as p (p.id)}
              <tr><td class="num">{fmt(p.createdAt)}</td><td>{et.fmtDp(p.dp)}{#if p.test}<span class="tt">{t("points.testPayment")}</span>{/if}</td><td class="r num">{et.fmtMoney(p.amountMinor, p.currency)}</td><td class="r num">{t("points.plusBonus", { dp: num(p.dp), bonus: num(p.bonusDp) })}</td><td>{tk(`payState.${p.state}`, p.state.replace("_", " "))}</td></tr>
            {:else}<tr><td colspan="5" class="dim">{t("orders.noPayments")}</td></tr>{/each}
          </tbody>
        </table>
      </div>
    {/if}
  {/if}
</section>

{#if refundFor}
  <Modal title={t("orders.refund")} eyebrow={t("co.orderNo", { id: refundFor.id })} onclose={() => (refundFor = null)} width={480}>
    <p>{t("orders.refundIntro")}</p>
    <div class="field">
      <label for="rf-r">{t("orders.why")}</label>
      <textarea id="rf-r" class="input ta" rows="3" maxlength="500" bind:value={reason}></textarea>
    </div>
    {#if refundErr}<p class="err" role="alert">{et.shopErrorText(refundErr)}</p>{/if}
    {#snippet actions()}
      <button class="btn ghost" onclick={() => (refundFor = null)}>{t("common.cancel")}</button>
      <button class="btn primary" disabled={!reason.trim()} onclick={sendRefund}>{t("orders.sendRequest")}</button>
    {/snippet}
  </Modal>
{/if}

<style>
  .orders { display: grid; gap: 14px; }
  .head { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; flex-wrap: wrap; }
  .head h1 { margin: 2px 0 0; font-size: 1.5rem; }
  .spend { display: flex; gap: 22px; margin: 0; }
  .spend dt { font-family: var(--f-head); font-size: 0.7rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; color: var(--text-3); }
  .spend dd { margin: 2px 0 0; font-weight: 600; color: var(--text); }
  .osk { height: 110px; }
  .olist { list-style: none; margin: 0; padding: 0; display: grid; gap: 10px; }
  .ord { padding: 12px 16px; border-radius: var(--r-s); background: var(--surface); display: grid; gap: 8px; }
  .oh { display: flex; align-items: center; gap: 10px; }
  .state { display: inline-flex; align-items: center; gap: 7px; font-weight: 600; color: var(--text); }
  .dot:not(.ok):not(.warn):not(.err) { background: var(--accent); }
  .grow { flex: 1; }
  .ob { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 16px; }
  .ol { display: grid; gap: 3px; min-width: 0; }
  .line { display: flex; gap: 10px; font-size: 0.9rem; min-width: 0; }
  .ln { color: var(--text); font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .lst { color: var(--text-3); white-space: nowrap; }
  .om { display: grid; justify-items: end; gap: 2px; font-size: 0.86rem; text-align: right; }
  .om b { color: var(--text); font-size: 1rem; }
  .msg { color: var(--text-2); font-style: normal; max-width: 260px; }
  .oa { display: flex; align-items: center; gap: 8px; justify-content: flex-end; }
  .oid { flex: 1; font-size: 0.76rem; }
  .tt { margin-left: 8px; padding: 1px 6px; border-radius: var(--r-xs); background: color-mix(in srgb, var(--warn) 18%, var(--bg-raised)); color: var(--warn); font-family: var(--f-head); font-size: 0.66rem; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; }
  .tw { padding: 4px 8px; overflow-x: auto; }
  .r { text-align: right; }
  .pos { color: var(--ok); }
  .empty { border-radius: var(--r-s); background: var(--surface); }
  .empty b { color: var(--text); }
  .ta { height: auto; padding: 8px 12px; resize: none; font: inherit; }
  .err { color: var(--err-text); }
</style>
