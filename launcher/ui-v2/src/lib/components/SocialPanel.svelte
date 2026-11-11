<script lang="ts">
  // Right social column: own profile + presence, friend search, friends grouped by presence,
  // Discord community card (D-028a: counts + invite only, no widget), Chats.
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { Friend } from "$lib/engine";
  import { int } from "$lib/format";
  import { fly } from "svelte/transition";
  import Icon from "./Icon.svelte";
  import Popover from "./Popover.svelte";

  let friends = $state<Friend[] | null>(null);
  let q = $state("");
  let presence = $state<Friend["presence"]>("online");
  $effect(() => {
    void engine.friendsGet().then((f) => (friends = f));
  });
  const filtered = $derived((friends ?? []).filter((f) => f.name.toLowerCase().includes(q.toLowerCase())));
  const groups = $derived([
    { label: "Favourites", items: filtered.filter((f) => f.favorite) },
    { label: "Online", items: filtered.filter((f) => !f.favorite && f.presence !== "offline") },
    { label: "Offline", items: filtered.filter((f) => !f.favorite && f.presence === "offline") },
  ]);
  const onlineCount = $derived((friends ?? []).filter((f) => f.presence !== "offline").length);
  const presenceLabel: Record<Friend["presence"], string> = { online: "Online", away: "Away", dnd: "Do not disturb", playing: "Playing", offline: "Appear offline" };
  const playing = $derived(app.engine?.play === "GameRunning");
</script>

<aside class="social" class:collapsed={app.socialCollapsed} aria-label="Friends and community">
  <button class="tab" aria-label={app.socialCollapsed ? "Expand friends panel" : "Collapse friends panel"} aria-expanded={!app.socialCollapsed} onclick={() => (app.socialCollapsed = !app.socialCollapsed)}>
    <Icon name={app.socialCollapsed ? "chevLeft" : "chevRight"} size={14} />
  </button>

  {#if app.socialCollapsed}
    <div class="strip">
      <span class="avatar self">{app.session?.account.name[0] ?? "?"}</span>
      <span class="sep"></span>
      {#each (friends ?? []).filter((f) => f.presence !== "offline") as f}
        <button class="avatar-btn" title={`${f.name} — ${f.status}`} aria-label={`${f.name}, ${presenceLabel[f.presence]}`} onclick={() => { app.socialCollapsed = false; }}>
          <span class="avatar">{f.avatar}</span><i class="pres {f.presence}"></i>
        </button>
      {/each}
      <button class="icon-btn chat-mini" aria-label="Chats" onclick={() => (app.chatOpen = true)}><Icon name="chat" /></button>
    </div>
  {:else}
    <div class="inner" in:fly={{ x: 20, duration: 220 }}>
      <div class="me">
        <span class="avatar lg">{app.session?.account.name[0] ?? "?"}</span>
        <div class="who">
          <button class="name" onclick={() => app.go("account")}>{app.session?.account.name ?? "Guest"}</button>
          <Popover label="Set presence" textTrigger width={190} align="left" buttonClass="pres-btn">
            {#snippet trigger()}<i class="pres {playing ? 'playing' : presence}"></i>{playing ? "Playing Bronzebeard" : presenceLabel[presence]}<Icon name="chevDown" size={12} />{/snippet}
            {#snippet children(close)}
              {#each ["online", "away", "dnd", "offline"] as const as p}
                <button class="mi" role="menuitemradio" aria-checked={presence === p} onclick={() => { presence = p; engine.presenceSet(p); close(); }}><i class="pres {p}"></i><span class="grow">{presenceLabel[p]}</span></button>
              {/each}
            {/snippet}
          </Popover>
        </div>
      </div>

      <div class="search">
        <button class="icon-btn" aria-label="Add friend" title="Add friend" onclick={() => app.toast("info", "Friend requests open with the social service (P16.5)")}><Icon name="plus" /></button>
        <label class="sr-only" for="fsearch">Search friends</label>
        <input id="fsearch" class="input" placeholder="Search friends" bind:value={q} />
      </div>

      <div class="list" aria-live="polite">
        <div class="count">Friends · {onlineCount}/{friends?.length ?? 0} online</div>
        {#if !friends}
          {#each [0, 1, 2, 3] as _}<div class="skel fr-skel"></div>{/each}
        {:else}
          {#each groups as g}
            {#if g.items.length}
              <div class="glabel">{g.label}</div>
              {#each g.items as f}
                <button class="friend" class:off={f.presence === "offline"} onclick={() => (app.chatOpen = true)}>
                  <span class="av"><span class="avatar">{f.avatar}</span><i class="pres {f.presence}"></i></span>
                  <span class="ft"><span class="fn">{f.name}</span><span class="fs">{f.status}</span></span>
                </button>
              {/each}
            {/if}
          {/each}
        {/if}
      </div>

      {#if app.discord}
        <section class="discord" aria-label="Discord community">
          <div class="d-ico"><Icon name="discord" size={22} /></div>
          <div class="d-txt">
            <span class="d-name">{app.discord.name}</span>
            <span class="d-meta num"><i class="pres online"></i>{int(app.discord.online)} online · {int(app.discord.members)} members</span>
          </div>
          <button class="icon-btn join" onclick={() => engine.openExternal("discord")} aria-label="Join the Discord (opens in your browser)" title="Join the Discord"><Icon name="external" size={16} /></button>
        </section>
      {/if}

      <button class="btn chats" onclick={() => (app.chatOpen = true)}><Icon name="chat" size={16} />Chats<span class="badge-inline">1</span></button>
    </div>
  {/if}
</aside>

<style>
  .social {
    position: relative;
    width: 272px;
    flex: none;
    display: flex;
    background: linear-gradient(270deg, rgba(5, 5, 6, 0.78), rgba(5, 5, 6, 0.55));
    border-left: 1px solid var(--line);
    backdrop-filter: blur(14px);
    transition: width var(--t) var(--ease);
    min-height: 0;
  }
  .social.collapsed { width: 56px; }
  .tab {
    position: absolute;
    left: -13px;
    top: 50%;
    width: 13px;
    height: 54px;
    transform: translateY(-50%);
    border: 1px solid var(--line);
    border-right: 0;
    border-radius: 6px 0 0 6px;
    background: rgba(8, 7, 6, 0.85);
    color: var(--gold-200);
    display: grid;
    place-items: center;
    padding: 0;
    z-index: 3;
  }
  .tab:hover { color: var(--gold-50); background: rgba(40, 26, 12, 0.95); }
  .inner { display: flex; flex-direction: column; gap: 12px; padding: 16px 14px 14px; width: 100%; min-height: 0; }
  .me { display: flex; align-items: center; gap: 12px; }
  .avatar.lg { width: 44px; height: 44px; font-size: 1.1rem; border-width: 2px; box-shadow: 0 0 0 3px rgba(0, 0, 0, 0.5), 0 0 16px rgba(255, 160, 70, 0.3); }
  .who { display: grid; min-width: 0; }
  .name { border: 0; background: none; padding: 0; text-align: left; font-family: var(--f-display); font-weight: 800; font-size: 0.98rem; letter-spacing: 0.06em; color: var(--gold-50); }
  .name:hover { text-decoration: underline; text-underline-offset: 3px; }
  :global(.pres-btn) { display: inline-flex; align-items: center; gap: 6px; border: 0; background: none; padding: 0; color: var(--text-2); font-size: 0.76rem; }
  :global(.pres-btn:hover) { color: var(--gold-100); }
  :global(.pres) { display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: var(--text-4); flex: none; }
  :global(.pres.online) { background: var(--ok); box-shadow: 0 0 6px rgba(127, 207, 142, 0.8); }
  :global(.pres.playing) { background: var(--frost-300); box-shadow: 0 0 6px rgba(156, 194, 212, 0.9); }
  :global(.pres.away) { background: var(--warn); }
  :global(.pres.dnd) { background: var(--err); }
  .search { display: flex; gap: 6px; }
  .search .icon-btn { border-color: var(--line); flex: none; }
  .search .input { height: 34px; font-size: 0.84rem; }
  .list { flex: 1; overflow-y: auto; min-height: 0; margin: 0 -6px; padding: 0 6px; }
  .count { font-size: 0.74rem; color: var(--text-3); margin-bottom: 4px; }
  .glabel { margin: 10px 0 4px; font-size: 0.64rem; font-weight: 750; letter-spacing: 0.18em; text-transform: uppercase; color: var(--gold-400); }
  .friend { display: flex; align-items: center; gap: 10px; width: 100%; padding: 6px; border: 0; border-radius: 8px; background: none; text-align: left; }
  .friend:hover { background: rgba(255, 220, 160, 0.06); }
  .friend.off { opacity: 0.55; }
  .av { position: relative; flex: none; }
  .av .pres { position: absolute; right: -1px; bottom: -1px; box-shadow: 0 0 0 2px #0b0a09; }
  .ft { display: grid; min-width: 0; }
  .fn { font-size: 0.86rem; font-weight: 650; color: var(--text); }
  .fs { font-size: 0.72rem; color: var(--text-3); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .fr-skel { height: 40px; margin: 6px 0; }
  .discord {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 10px 10px;
    border-radius: var(--radius);
    background: linear-gradient(135deg, rgba(88, 101, 242, 0.16), rgba(10, 9, 8, 0.6));
    border: 1px solid rgba(140, 150, 255, 0.25);
  }
  .d-ico { display: grid; place-items: center; width: 36px; height: 36px; border-radius: 10px; background: rgba(88, 101, 242, 0.3); color: #e3e6ff; flex: none; }
  .d-txt { display: grid; min-width: 0; flex: 1; }
  .d-name { font-size: 0.8rem; font-weight: 700; color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .d-meta { display: flex; align-items: center; gap: 5px; font-size: 0.68rem; color: var(--text-3); white-space: nowrap; }
  .join { flex: none; border-color: rgba(140, 150, 255, 0.35); color: #e3e6ff; }
  .chats { width: 100%; justify-content: center; --h: 40px; letter-spacing: 0.18em; text-transform: uppercase; font-size: 0.76rem; }
  .badge-inline { margin-left: 4px; min-width: 18px; height: 18px; border-radius: 9px; background: var(--ember-500); color: #fff; font-size: 0.66rem; line-height: 18px; letter-spacing: 0; }
  .strip { display: flex; flex-direction: column; align-items: center; gap: 10px; width: 100%; padding: 16px 0; }
  .avatar.self { width: 34px; height: 34px; }
  .sep { width: 24px; height: 1px; background: var(--line); }
  .avatar-btn { position: relative; border: 0; background: none; padding: 0; }
  .avatar-btn .pres { position: absolute; right: -1px; bottom: -1px; box-shadow: 0 0 0 2px #0b0a09; }
  .chat-mini { margin-top: auto; }
</style>
