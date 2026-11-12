<script lang="ts">
  // Checkout (spec §8.1, §13.5 #6-8): one confirmation. Review the lines, pick the character that receives them (no
  // realm step: one realm) or send them as a gift (recipient by character name + a 140-character message), see the total
  // and the balance after, confirm. The API prices everything again; one idempotency key per attempt makes a retry safe.
  // Afterwards the order's live delivery state, and Undo for as long as the API allows (60 s, spec §8.5).
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { CommandError, ShopOrder } from "$lib/engine";
  import { shop } from "$lib/shop.svelte";
  import { onMount } from "svelte";
  import Icon from "../Icon.svelte";
  import Modal from "../Modal.svelte";
  import Segmented from "../Segmented.svelte";
  import Price from "./Price.svelte";
  import ProductArt from "./ProductArt.svelte";
  import { qClass } from "./quality";

  const co = shop.checkout!;
  let lines = $state([...co.lines]);
  let mode = $state<"me" | "gift">(co.gift ? "gift" : "me");
  let guid = $state<number | null>(null);
  let to = $state("");
  let msg = $state("");
  let busy = $state(false);
  let error = $state<CommandError | null>(null);
  let order = $state<ShopOrder | null>(null);
  let idem = engine.newIdemKey();
  let poll: ReturnType<typeof setInterval> | undefined;
  let confirmBtn: HTMLButtonElement | undefined = $state();
  let focusedOnce = false;
  let keepBtn: HTMLButtonElement | undefined = $state();

  const giftable = $derived(lines.length > 0 && lines.every((l) => l.flags.includes("gift_ok")));
  const total = $derived(engine.cartTotal(lines));
  const balance = $derived(shop.wallet?.dp ?? 0);
  const after = $derived(balance - total);
  const chars = $derived([...shop.characters].sort((a, b) => b.lastSeen - a.lastSeen));
  const needsChar = $derived(mode === "me");
  const giftOk = $derived(engine.giftNameOk(to));
  const blocked = $derived.by(() => {
    if (!lines.length) return "Your cart is empty.";
    if (shop.offline) return engine.buyState(lines[0], { wallet: shop.wallet, signedIn: true, offline: true }).reason;
    if (shop.wallet?.locked) return engine.lockedText("wallet_locked");
    if (mode === "me" && lines.some((l) => l.owned)) return "Something in your order is already yours: remove it, or send the order as a gift.";
    if (mode === "me" && lines.some((l) => !l.purchasable)) return "Something in your order can't be bought right now.";
    if (mode === "gift" && !giftable) return "Not everything in your order can be sent as a gift.";
    if (after < 0) return `You need ${engine.fmtDp(-after)} more.`;
    if (needsChar && !guid) return "Pick the character that receives the order.";
    if (mode === "gift" && !giftOk) return "Type the recipient's character name.";
    if (mode === "gift" && chars.some((c) => c.name.toLowerCase() === to.trim().toLowerCase())) return engine.SHOP_UI_TEXT.own_account;
    return "";
  });
  // a changed order is a new attempt (new idempotency key); the same order retried keeps its key
  $effect(() => {
    void [lines.length, mode, guid, to, msg];
    if (!order) idem = engine.newIdemKey();
  });
  // keyboard / controller: once the order can be confirmed (characters loaded), the confirm button takes the focus,
  // unless the player is already working in one of the dialog's fields
  $effect(() => {
    if (blocked || focusedOnce || !confirmBtn) return;
    focusedOnce = true;
    const a = document.activeElement;
    const box = confirmBtn.closest("[role='dialog']");
    if (!a || !box?.contains(a) || a === box || a === confirmBtn) queueMicrotask(() => confirmBtn?.focus());
  });

  // after the order is placed the confirm button is gone: keep the focus in the dialog (Esc / Enter keep working)
  $effect(() => {
    if (order && keepBtn && !keepBtn.closest("[role='dialog']")?.contains(document.activeElement)) keepBtn.focus();
  });

  onMount(() => {
    if (!shop.characters.length) void engine.charactersGet().then((c) => (shop.characters = c));
    return () => clearInterval(poll);
  });
  $effect(() => {
    if (guid === null && chars.length) guid = (chars.find((c) => !c.online) ?? chars[0]).guid;
  });

  function close() {
    shop.checkout = null;
  }
  function remove(sku: string) {
    lines = lines.filter((l) => l.sku !== sku);
    if (co.fromCart) shop.removeFromCart(sku);
  }
  async function confirm() {
    if (blocked || busy) return;
    busy = true;
    error = null;
    try {
      order = await engine.shopOrderCreate({
        lines: lines.map((l) => ({ sku: l.sku })),
        target: mode === "me" && guid ? { guid } : undefined,
        gift: mode === "gift" ? { toCharacter: to.trim(), message: msg.trim() || undefined } : undefined,
        idemKey: idem,
      });
      if (co.fromCart) shop.clearCart();
      void shop.refreshWallet();
      void engine.shopNoticesPoll();
      poll = setInterval(follow, 1500);
    } catch (e) {
      error = e as CommandError;
      if (error.code === "login_required") app.session = null;
    } finally {
      busy = false;
    }
  }
  async function follow() {
    if (!order) return;
    try {
      order = await engine.shopOrder(order.id);
      if (!["created", "paid", "delivering"].includes(order.state)) {
        clearInterval(poll);
        void shop.refreshWallet();
      }
    } catch {
      /* keep the last state */
    }
  }
  const undoLeft = $derived(order?.cancellableUntil ? Math.min(60, Math.max(0, Math.ceil((Date.parse(order.cancellableUntil) - app.now) / 1000))) : 0);
  async function undo() {
    if (!order) return;
    try {
      order = await engine.shopOrderCancel(order.id);
      clearInterval(poll);
      void shop.refreshWallet();
      app.toast("info", "Order cancelled. The Donation Points are back in your wallet.");
    } catch (e) {
      error = e as CommandError;
    }
  }
  const st = $derived(order ? engine.ORDER_STATE[order.state] : null);
  const title = $derived(order ? (order.state === "cancelled" ? "Order cancelled" : mode === "gift" ? "Gift sent" : "Order placed") : mode === "gift" ? "Send as a gift" : "Checkout");
</script>

<Modal {title} eyebrow={shop.testMode ? "Test mode · no real money" : "Bronzebeard Shop"} onclose={close} width={560}>
  {#if !order}
    <ul class="lines" aria-label="Items">
      {#each lines as l (l.sku)}
        <li>
          <ProductArt offer={l} size="thumb" />
          <span class="nm {qClass(l.quality)}">{l.name}</span>
          <Price dp={l.priceDp} list={l.listPriceDp} size="sm" />
          {#if lines.length > 1 || co.fromCart}<button class="icon-btn" aria-label={`Remove ${l.name}`} onclick={() => remove(l.sku)}><Icon name="close" size={16} /></button>{/if}
        </li>
      {:else}
        <li class="emptyl"><Icon name="cart" size={18} />Your cart is empty. Add items with “Add to cart”.</li>
      {/each}
    </ul>

    {#if lines.length}
      <div class="who">
        <Segmented label="Who is it for" value={mode} options={[{ value: "me", label: "For me" }, { value: "gift", label: "As a gift", title: giftable ? "" : "Not everything here can be gifted" }]} onchange={(v) => (mode = v)} />
      </div>
      {#if mode === "me"}
        <div class="field">
          <label for="co-char">Deliver to</label>
          <select id="co-char" class="input" bind:value={guid} aria-describedby="co-char-h">
            {#each chars as c (c.guid)}<option value={c.guid}>{c.name} · level {c.level} {c.race} {c.cls[0].toUpperCase() + c.cls.slice(1)}{c.online ? " (online)" : ""}</option>{/each}
          </select>
          <span class="hint" id="co-char-h">{lines.some((l) => l.flags.includes("account_unlock")) ? "Collection items unlock for all your characters; items and services go to this one." : "Items go to this character's bags, or by mail when it is offline. Services apply at its next login."}</span>
        </div>
      {:else}
        <div class="field">
          <label for="co-to">Recipient (character name on Bronzebeard)</label>
          <input id="co-to" class="input" autocomplete="off" maxlength="24" bind:value={to} aria-invalid={to.length > 0 && !giftOk} aria-describedby="co-to-h" />
          <span class="hint" id="co-to-h">Delivered by in-game mail with your message. The recipient never sees your account name.</span>
        </div>
        <div class="field">
          <label for="co-msg">Message <span class="dim">(optional)</span></label>
          <textarea id="co-msg" class="input ta" maxlength={engine.GIFT_MESSAGE_MAX} rows="2" bind:value={msg} aria-describedby="co-msg-h"></textarea>
          <span class="hint num" id="co-msg-h" aria-live="polite">{msg.length} / {engine.GIFT_MESSAGE_MAX}</span>
        </div>
      {/if}

      <dl class="sum">
        <div><dt>Total</dt><dd><Price dp={total} size="sm" /></dd></div>
        <div><dt>Your balance</dt><dd class="num">{engine.fmtDp(balance)}</dd></div>
        <div class="after" class:neg={after < 0}><dt>After this order</dt><dd class="num">{engine.fmtDp(after)}</dd></div>
      </dl>
    {/if}
    {#if error}<p class="err" role="alert"><Icon name="xCircle" size={16} />{engine.shopErrorText(error)}</p>{:else if blocked && lines.length}<p class="why" role="note"><Icon name="info" size={15} />{blocked}</p>{/if}
  {:else}
    <div class="done" aria-live="polite">
      <span class="ok-ic" class:cx={order.state === "cancelled"}><Icon name={order.state === "cancelled" ? "undo" : "checkCircle"} size={28} /></span>
      <div>
        <b>{order.state === "cancelled" ? "Nothing was charged." : mode === "gift" ? `On its way to ${order.gift?.toCharacter}.` : `On its way to ${order.target?.name ?? "your account"}.`}</b>
        <span class="state"><span class="dot" class:ok={st?.tone === "ok"} class:warn={st?.tone === "warn"} class:err={st?.tone === "err"}></span>{st?.label}</span>
        <span class="dim num">Order {order.id} · {engine.fmtDp(order.totalDp)}</span>
      </div>
    </div>
    <ul class="lines small">
      {#each order.lines as l (l.lineNo)}<li><span class="nm">{l.name}</span><span class="ls">{engine.LINE_STATE[l.state]}{l.detail ? ` · ${l.detail}` : ""}</span></li>{/each}
    </ul>
    {#if error}<p class="err" role="alert"><Icon name="xCircle" size={16} />{engine.shopErrorText(error)}</p>{/if}
  {/if}

  {#snippet actions()}
    {#if !order}
      <button class="btn ghost" onclick={close}>Cancel</button>
      <button class="btn primary" bind:this={confirmBtn} disabled={!!blocked || busy} onclick={confirm} data-autofocus>
        {#if busy}Placing order…{:else}{mode === "gift" ? "Send gift" : "Buy"} for {engine.fmtDp(total)}{/if}
      </button>
    {:else}
      {#if undoLeft > 0 && order.state === "paid"}<button class="btn" onclick={undo}><Icon name="undo" size={16} />Undo ({undoLeft} s)</button>{/if}
      <button class="btn" onclick={() => { close(); shop.open("orders"); }}>View order</button>
      <button class="btn primary" bind:this={keepBtn} onclick={close} data-autofocus>Keep shopping</button>
    {/if}
  {/snippet}
</Modal>

<style>
  .lines { list-style: none; margin: 4px 0 14px; padding: 0; display: grid; gap: 6px; }
  .lines li { display: flex; align-items: center; gap: 10px; padding: 8px 10px; border-radius: var(--r-xs); background: var(--surface); }
  .lines.small li { padding: 6px 10px; font-size: 0.86rem; }
  .emptyl { color: var(--text-2); }
  .nm { flex: 1; min-width: 0; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .ls { color: var(--text-2); font-size: 0.82rem; }
  .lines :global(.q-epic) { color: #c58aff; }
  .who { margin-bottom: 12px; }
  .field { margin-bottom: 12px; }
  .ta { height: auto; padding: 8px 12px; resize: none; font: inherit; }
  .sum { display: grid; gap: 6px; margin: 6px 0 0; padding: 12px 14px; border-radius: var(--r-s); background: var(--bg); }
  .sum div { display: flex; justify-content: space-between; align-items: center; font-size: 0.9rem; }
  dt { color: var(--text-2); }
  dd { margin: 0; color: var(--text); font-weight: 600; }
  .after { border-top: 1px solid var(--line); padding-top: 6px; }
  .after.neg dd { color: var(--err-text); }
  .why, .err { display: flex; align-items: center; gap: 8px; margin: 12px 0 0; font-size: 0.88rem; }
  .why :global(svg) { color: var(--warn); flex: none; }
  .err { color: var(--err-text); }
  .done { display: flex; gap: 14px; align-items: flex-start; margin: 6px 0 12px; }
  .done > div { display: grid; gap: 3px; }
  .done b { color: var(--text); font-size: 1.02rem; }
  .ok-ic { color: var(--ok); }
  .ok-ic.cx { color: var(--text-2); }
  .state { display: inline-flex; align-items: center; gap: 7px; color: var(--text); font-weight: 500; }
  .dot:not(.ok):not(.warn):not(.err) { background: var(--accent); }
</style>
