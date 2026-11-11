<script lang="ts">
  // Notifications drawer (bell) and the chat drawer (social panel → Chats).
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { ChatMessage } from "$lib/engine";
  import { ago } from "$lib/format";
  import { fly, fade } from "svelte/transition";
  import Icon from "./Icon.svelte";

  const icon = { info: "info", success: "check", warn: "alert", error: "xCircle" } as const;
  let msgs = $state<ChatMessage[]>([]);
  let draft = $state("");
  $effect(() => {
    if (app.chatOpen) void engine.chatGet("f1").then((m) => (msgs = m));
  });
  async function send(e: SubmitEvent) {
    e.preventDefault();
    if (!draft.trim()) return;
    msgs = await engine.chatSend("f1", draft.trim());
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
  <section class="drawer panel strong" aria-label="Notifications" transition:fly={{ x: 30, duration: 220 }}>
    <header>
      <h2 class="h-section">Notifications</h2>
      <button class="btn ghost sm" onclick={() => app.markNoticesRead()} disabled={!app.unread}>Mark all read</button>
      <button class="icon-btn" aria-label="Close notifications" onclick={() => (app.notificationsOpen = false)}><Icon name="close" /></button>
    </header>
    <div class="items">
      {#if app.launcherUpdate?.available}
        <button class="n act" onclick={() => { app.notificationsOpen = false; app.dialog = { kind: "launcher-update" }; }}>
          <span class="ni ember"><Icon name="spark" size={16} /></span>
          <span class="nt"><b>Launcher {app.launcherUpdate.version} is ready</b><span>Install now — takes a few seconds, then relaunches.</span></span>
        </button>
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
  <section class="chat panel strong" aria-label="Chat with Brannoc" transition:fly={{ y: 30, duration: 240 }}>
    <header>
      <span class="avatar">B</span>
      <div class="who"><b>Brannoc</b><span><i class="pres playing"></i>Playing · Lvl 60 Dwarf Hunter</span></div>
      <button class="icon-btn" aria-label="Close chat" onclick={() => (app.chatOpen = false)}><Icon name="close" /></button>
    </header>
    <div class="log" aria-live="polite">
      {#each msgs as m (m.id)}
        <div class="msg" class:mine={m.mine}><p>{m.text}</p><time>{ago(m.at, app.now)}</time></div>
      {/each}
    </div>
    <form class="compose" onsubmit={send}>
      <label class="sr-only" for="chatin">Message</label>
      <input id="chatin" class="input" placeholder="Message Brannoc…" bind:value={draft} autocomplete="off" />
      <button class="btn gold sm" aria-label="Send"><Icon name="send" size={15} /></button>
    </form>
  </section>
{/if}

<style>
  .veil { position: fixed; inset: 0; z-index: 70; }
  .drawer { background: rgba(13, 11, 9, 0.97); position: fixed; z-index: 80; top: 60px; right: 12px; width: 380px; max-height: calc(100vh - 110px); display: flex; flex-direction: column; border-radius: var(--radius-l); box-shadow: var(--shadow-2); }
  header { display: flex; align-items: center; gap: 10px; padding: 14px 14px 10px 18px; border-bottom: 1px solid var(--line); }
  header .h-section { flex: 1; }
  .items { overflow-y: auto; padding: 8px; display: grid; gap: 4px; }
  .n { display: flex; gap: 12px; padding: 10px; border-radius: 9px; text-align: left; border: 1px solid transparent; background: none; color: inherit; }
  .n.act:hover { border-color: var(--line-strong); background: rgba(255, 200, 120, 0.06); }
  .n.unread { background: rgba(255, 190, 110, 0.06); border-color: var(--line); }
  .ni { display: grid; place-items: center; width: 30px; height: 30px; border-radius: 8px; flex: none; background: rgba(156, 194, 212, 0.12); color: var(--frost-200); }
  .ni.success { background: rgba(127, 207, 142, 0.12); color: var(--ok); }
  .ni.warn { background: rgba(240, 192, 79, 0.12); color: var(--warn); }
  .ni.error { background: rgba(239, 106, 82, 0.14); color: var(--err); }
  .ni.ember { background: rgba(255, 138, 61, 0.16); color: var(--ember-300); }
  .nt { display: grid; gap: 2px; font-size: 0.8rem; color: var(--text-2); }
  .nt b { color: var(--text); font-weight: 650; font-size: 0.86rem; }
  time { font-size: 0.7rem; color: var(--text-3); }
  .chat { background: rgba(13, 11, 9, 0.97); position: fixed; z-index: 80; right: 20px; bottom: 44px; width: 360px; height: 460px; display: flex; flex-direction: column; box-shadow: var(--shadow-2); }
  .chat header { padding: 12px 12px 10px 14px; }
  .who { flex: 1; display: grid; font-size: 0.76rem; color: var(--text-3); }
  .who b { font-size: 0.9rem; color: var(--text); }
  .who span { display: flex; align-items: center; gap: 6px; }
  .log { flex: 1; overflow-y: auto; padding: 12px; display: flex; flex-direction: column; gap: 8px; }
  .msg { max-width: 80%; align-self: flex-start; }
  .msg p { margin: 0; padding: 8px 12px; border-radius: 12px 12px 12px 3px; background: rgba(255, 240, 220, 0.07); border: 1px solid var(--line); font-size: 0.84rem; color: var(--text); user-select: text; }
  .msg.mine { align-self: flex-end; text-align: right; }
  .msg.mine p { border-radius: 12px 12px 3px 12px; background: linear-gradient(180deg, rgba(207, 148, 67, 0.32), rgba(130, 82, 29, 0.32)); border-color: rgba(228, 178, 99, 0.4); }
  .compose { display: flex; gap: 8px; padding: 10px; border-top: 1px solid var(--line); }
  .compose .btn { --h: 38px; }
</style>
