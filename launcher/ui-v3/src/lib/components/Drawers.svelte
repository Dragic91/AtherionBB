<script lang="ts">
  import { notConnectedText } from "$lib/i18n/engine-text";
  import { t } from "$lib/i18n";
  import Avatar from "$lib/components/Avatar.svelte";
  // Notifications drawer (bell) and the chat drawer (social panel → Chats).
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { ChatMessage, Friend } from "$lib/engine";
  import { ago } from "$lib/format";
  import { fly, fade } from "svelte/transition";
  import Icon from "./Icon.svelte";

  const icon = { info: "info", success: "check", warn: "alert", error: "xCircle" } as const;
  let msgs = $state<ChatMessage[]>([]);
  let peer = $state<Friend | null>(null);
  let draft = $state("");
  // Chat has no server part yet (engine.connected.social = false): the drawer says so instead of faking a conversation.
  const chatLive = engine.connected.social;
  $effect(() => {
    if (!app.chatOpen || !chatLive) return;
    void engine.friendsGet().then(async (fs) => {
      peer = fs.find((x) => x.presence !== "offline") ?? fs[0] ?? null;
      msgs = peer ? await engine.chatGet(peer.id) : [];
    });
  });
  async function send(e: SubmitEvent) {
    e.preventDefault();
    if (!draft.trim() || !chatLive || !peer) return;
    msgs = await engine.chatSend(peer.id, draft.trim());
    draft = "";
  }
  function key(e: KeyboardEvent) {
    if (e.key === "Escape") {
      app.notificationsOpen = false;
      app.chatOpen = false;
    }
  }
</script>

<svelte:window onkeydown={key} />

{#if app.notificationsOpen}
  <div class="veil" transition:fade={{ duration: 150 }} onpointerdown={() => (app.notificationsOpen = false)} role="presentation"></div>
  <section class="drawer" class:narrow={app.socialCollapsed} aria-label={t("notif.title")} transition:fly={{ y: -6, duration: 140 }}>
    <header>
      <h2 class="h-section">{t("notif.title")}</h2>
      <button class="btn ghost sm" onclick={() => app.markNoticesRead()} disabled={!app.unread}>{t("notif.markRead")}</button>
      <button class="icon-btn" aria-label={t("notif.close")} onclick={() => (app.notificationsOpen = false)}><Icon name="close" /></button>
    </header>
    <div class="items">
      {#if app.launcherUpdate?.available}
        <button class="n act" onclick={() => { app.notificationsOpen = false; app.dialog = { kind: "launcher-update" }; }}>
          <span class="ni ember"><Icon name="spark" size={16} /></span>
          <span class="nt"><b>{t("launcher.ready", { v: app.launcherUpdate.version ?? "" })}</b><span>{t("notif.launcherInstall")}</span></span>
        </button>
      {/if}
      {#if !engine.connected.launcherUpdate}
        <div class="n">
          <span class="ni"><Icon name="info" size={16} /></span>
          <span class="nt"><b>{t("nc.short")}</b><span>{notConnectedText("launcherUpdate")} {t("notif.maintLater")}</span></span>
        </div>
      {/if}
      {#if app.maintenance}
        <div class="n">
          <span class="ni warn"><Icon name="clock" size={16} /></span>
          <span class="nt"><b>{app.maintenance.title}</b><span>{app.maintenance.message}</span></span>
        </div>
      {/if}
      {#each app.notices as n (n.id)}
        <div class="n" class:unread={!n.read}>
          <span class="ni {n.level}"><Icon name={icon[n.level]} size={16} /></span>
          <span class="nt"><b>{n.title}</b><span>{n.body}</span><time>{ago(n.at, app.now)}</time></span>
        </div>
      {/each}
    </div>
  </section>
{/if}

{#if app.chatOpen}
  <section class="chat" class:narrow={app.socialCollapsed} aria-label={peer ? t("chat.with", { name: peer.name }) : t("chat.label")} transition:fly={{ y: 8, duration: 160 }}>
    <header>
      {#if chatLive && peer}
        <span class="avatar"><Avatar size={18} /></span>
        <div class="who"><b>{peer.name}</b><span><i class="pres {peer.presence}"></i>{peer.status}</span></div>
      {:else}
        <div class="who"><b>{t("social.chats")}</b><span>{t("nc.short")}</span></div>
      {/if}
      <button class="icon-btn" aria-label={t("chat.close")} onclick={() => (app.chatOpen = false)}><Icon name="close" /></button>
    </header>
    <div class="log" aria-live="polite">
      {#if !chatLive}<p class="nc" role="note"><b>{t("nc.title")}</b> {notConnectedText("social")}</p>{/if}
      {#each msgs as m (m.id)}
        <div class="msg" class:mine={m.mine}><p>{m.text}</p><time>{ago(m.at, app.now)}</time></div>
      {/each}
    </div>
    <form class="compose" onsubmit={send}>
      <label class="sr-only" for="chatin">{t("chat.message")}</label>
      <input id="chatin" class="input" placeholder={chatLive ? (peer ? t("chat.messageTo", { name: peer.name }) : t("chat.noFriends")) : t("chat.nc")} bind:value={draft} autocomplete="off" disabled={!chatLive} />
      <button class="btn gold sm" aria-label={t("chat.send")} disabled={!chatLive}><Icon name="send" size={15} /></button>
    </form>
  </section>
{/if}

<style>
  .nc { margin: 8px; padding: 10px 12px; border-radius: var(--r-s); border: 1px solid var(--line); color: var(--text-2); font-size: 0.86rem; }
  .nc b { color: var(--text); }
  .veil { position: fixed; inset: 0; z-index: 70; }
  .drawer { position: fixed; z-index: 80; top: 66px; right: 310px; width: 380px; max-height: calc(100vh - 110px); display: flex; flex-direction: column; border-radius: var(--r-s); background: var(--surface); border: 1px solid var(--line); box-shadow: var(--shadow-2); }
  header { display: flex; align-items: center; gap: 10px; padding: 14px 12px 12px 18px; border-bottom: 1px solid var(--line-2); }
  header .h-section { flex: 1; font-size: 1rem; }
  .items { overflow-y: auto; padding: 6px 0; display: grid; }
  .n { display: flex; gap: 12px; padding: 12px 18px; text-align: left; border: 0; background: none; color: inherit; }
  .n.act:hover { background: rgba(255, 255, 255, 0.05); }
  .n.unread { box-shadow: inset 3px 0 0 var(--accent); }
  .ni { display: grid; place-items: center; width: 32px; height: 32px; border-radius: 50%; flex: none; background: var(--control); color: var(--accent); }
  .ni.success { color: var(--ok); }
  .ni.warn { color: var(--warn); }
  .ni.error { color: var(--err); }
  .ni.ember { color: var(--warn); }
  .nt { display: grid; gap: 2px; font-size: 0.86rem; color: var(--text-2); }
  .nt b { color: var(--text); font-weight: 600; font-size: 0.94rem; }
  time { font-size: 0.78rem; color: var(--text-3); }
  .chat { position: fixed; z-index: 80; right: 310px; bottom: 16px; width: 360px; height: 470px; display: flex; flex-direction: column; border-radius: var(--r-s); background: var(--surface); border: 1px solid var(--line); box-shadow: var(--shadow-2); }
  .chat header { padding: 12px 10px 10px 14px; }
  .who { flex: 1; display: grid; font-size: 0.82rem; color: var(--text-2); }
  .who b { font-size: 0.98rem; color: var(--link); font-weight: 500; }
  .who span { display: flex; align-items: center; gap: 6px; }
  .log { flex: 1; overflow-y: auto; padding: 12px; display: flex; flex-direction: column; gap: 8px; background: var(--bg-raised); }
  .msg { max-width: 80%; align-self: flex-start; }
  .msg p { margin: 0; padding: 8px 12px; border-radius: var(--r-s); background: var(--control); font-size: 0.9rem; color: var(--text); user-select: text; }
  .msg.mine { align-self: flex-end; text-align: right; }
  .msg.mine p { background: var(--primary); color: var(--on-primary); }
  .compose { display: flex; gap: 8px; padding: 10px; border-top: 1px solid var(--line-2); }
  .compose .btn { --h: 36px; }
  .drawer.narrow, .chat.narrow { right: 72px; }
</style>
