<script lang="ts">
  import { t, tn } from "$lib/i18n";
  import Avatar from "$lib/components/Avatar.svelte";
  // Right social column (Battle.net layout): own avatar + name + presence, pop-out, add friend / manage +
  // search, collapsible groups, friend rows, Discord community card (D-028a: counts + invite only, no widget),
  // "Chats and Groups" + collapse.
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { Friend } from "$lib/engine";
  import Icon from "./Icon.svelte";
  import Logo from "./Logo.svelte";
  import Popover from "./Popover.svelte";

  let friends = $state<Friend[] | null>(null);
  let q = $state("");
  let presence = $state<Friend["presence"]>("online");
  let open = $state<Record<string, boolean>>({ fav: true, friends: true });
  let accounts = $state<engine.SavedAccount[]>([]);
  let acctOpen = $state(false);
  $effect(() => {
    void engine.friendsGet().then((f) => (friends = f));
  });
  $effect(() => {
    if (acctOpen) void engine.accountsSaved().then((a) => (accounts = a));
  });
  const filtered = $derived((friends ?? []).filter((f) => f.name.toLowerCase().includes(q.toLowerCase())));
  const favs = $derived(filtered.filter((f) => f.favorite));
  const rest = $derived(filtered.filter((f) => !f.favorite).sort((a, b) => Number(a.presence === "offline") - Number(b.presence === "offline")));
  const onl = (l: Friend[]) => l.filter((f) => f.presence !== "offline").length;
  const presenceLabel = $derived<Record<Friend["presence"], string>>({ online: t("presence.online"), away: t("presence.away"), dnd: t("presence.dnd"), playing: t("presence.playing"), offline: t("presence.offline") });
  const playing = $derived(app.engine?.play === "GameRunning");
  const me = $derived(app.session?.account.name ?? t("social.guest"));

  async function switchTo(name: string, close: () => void) {
    close();
    app.session = await engine.accountSwitch(name);
    app.toast("success", t("social.loggedInAs", { name }));
  }
</script>

{#snippet avatar(cls: string | undefined, pres: Friend["presence"] | null, big = false)}
  <span class="av" class:big><span class="av-img" aria-hidden="true"><Avatar {cls} size={big ? 28 : 20} /></span>{#if pres}<i class="pres {pres}"></i>{/if}</span>
{/snippet}

{#snippet group(id: string, label: string, icon: "star" | "users", list: Friend[])}
  <button class="g-head" aria-expanded={open[id]} onclick={() => (open[id] = !open[id])}>
    <span class="tri" class:closed={!open[id]} aria-hidden="true"></span>
    <Icon name={icon} size={14} stroke={2} />
    <span>{label} - {onl(list)}/{list.length}</span>
  </button>
  {#if open[id]}
    {#each list as f (f.id)}
      <button class="friend" class:off={f.presence === "offline"} onclick={() => (app.chatOpen = true)}>
        {@render avatar(f.cls, f.presence)}
        <span class="ft"><span class="fn">{f.name}<span class="sr-only">, {presenceLabel[f.presence]}.</span></span><span class="fs">{f.status}</span></span>
        {#if f.presence === "playing"}<span class="game" title={t("social.playingAtherion")}><Logo variant="mark" size={22} /></span>{/if}
      </button>
    {/each}
  {/if}
{/snippet}

<aside class="social" class:collapsed={app.socialCollapsed} aria-label={t("social.panel")}>
  {#if app.socialCollapsed}
    <div class="strip">
      <button class="self" aria-label={t("social.openPanel", { name: me })} onclick={() => (app.socialCollapsed = false)}>{@render avatar(undefined, playing ? "playing" : presence)}</button>
      <span class="sep"></span>
      {#each (friends ?? []).filter((f) => f.presence !== "offline") as f}
        <button class="self" title={`${f.name} — ${f.status}`} aria-label={`${f.name}, ${presenceLabel[f.presence]}`} onclick={() => (app.socialCollapsed = false)}>{@render avatar(f.cls, f.presence)}</button>
      {/each}
      <span class="grow"></span>
      <button class="icon-btn" aria-label={t("social.chats")} title={t("social.chats")} onclick={() => (app.chatOpen = true)}><Icon name="chats" size={18} /></button>
      <button class="icon-btn" aria-label={t("social.expand")} title={t("social.expandShort")} onclick={() => (app.socialCollapsed = false)}><Icon name="panelOpen" size={18} /></button>
    </div>
  {:else}
    <div class="inner">
      <div class="me">
        {@render avatar(undefined, playing ? "playing" : presence, true)}
        <div class="who">
          <Popover label={t("welcome.account")} textTrigger width={240} align="left" buttonClass="name-btn" bind:open={acctOpen}>
            {#snippet trigger()}<span class="name">{me}</span><Icon name="chevDown" size={14} stroke={2} />{/snippet}
            {#snippet children(close)}
              <div class="mi-head">{t("social.presence")}</div>
              {#each ["online", "away", "dnd", "offline"] as const as p}
                <button class="mi" role="menuitemradio" aria-checked={presence === p} onclick={() => { presence = p; engine.presenceSet(p); close(); }}><i class="pres {p} inline"></i><span class="grow">{presenceLabel[p]}</span>{#if presence === p}<Icon name="check" size={15} />{/if}</button>
              {/each}
              <div class="mi-sep"></div>
              <div class="mi-head">{t("social.accounts")}</div>
              {#each accounts as a}
                <button class="mi" role="menuitemradio" aria-checked={a.name === me} onclick={() => switchTo(a.name, close)}><Icon name="user" size={15} /><span class="grow">{a.name}</span>{#if a.name === me}<Icon name="check" size={15} />{/if}</button>
              {/each}
              <button class="mi" onclick={() => { close(); app.session = null; }}><Icon name="plus" size={15} /><span class="grow">{t("social.addAccount")}</span></button>
              <div class="mi-sep"></div>
              <button class="mi" onclick={() => { close(); app.go("account"); }}><Icon name="users" size={15} /><span class="grow">{t("social.accountChars")}</span></button>
              <button class="mi" onclick={async () => { close(); await engine.authLogout(); app.session = null; }}><Icon name="logout" size={15} /><span class="grow">{t("menu.logout")}</span></button>
            {/snippet}
          </Popover>
          <span class="status">{playing ? t("social.playingAtherion") : presenceLabel[presence]}</span>
        </div>
        <button class="icon-btn pop-out" aria-label={t("social.popout")} title={t("social.popoutShort")} onclick={() => app.toast("info", t("social.popoutLater"))}><Icon name="popout" size={18} /></button>
      </div>

      <div class="tools">
        <button class="icon-btn solid big" aria-label={t("social.addFriend")} title={t("social.addFriend")} onclick={() => app.toast("info", t("social.addFriendNc"))}><Icon name="userPlus" size={19} /></button>
        <button class="icon-btn solid big" aria-label={t("social.manage")} title={t("social.manage")} onclick={() => app.go("account")}><Icon name="userCog" size={19} /></button>
        <div class="search">
          <label class="sr-only" for="fsearch">{t("social.search")}</label>
          <input id="fsearch" class="input" bind:value={q} />
          <Icon name="search" size={17} />
        </div>
      </div>

      <div class="list" aria-live="polite">
        {#if !friends}
          {#each [0, 1, 2, 3] as _}<div class="skel fr-skel"></div>{/each}
        {:else if friends.length === 0}
          <div class="empty-friends">
            <Icon name="users" size={28} />
            <b>{t("social.noFriends")}</b>
            <span>{t("social.noFriendsHint")}</span>
          </div>
        {:else}
          {@render group("fav", t("fav.label"), "star", favs)}
          {@render group("friends", t("social.friends"), "users", rest)}
        {/if}
      </div>

      {#if app.discord?.inviteUrl}
        <section class="discord" aria-label={t("social.discord")}>
          <span class="d-ico"><Icon name="discord" size={20} /></span>
          <span class="d-txt">
            <span class="d-name">{app.discord.name}</span>
            {#if app.discord.members}<span class="d-meta num"><i class="pres online inline"></i>{tn("social.online", app.discord.online)} · {tn("social.members", app.discord.members)}</span>{:else}<span class="d-meta">{t("social.community")}</span>{/if}
          </span>
          <button class="btn sm" onclick={() => engine.openExternal("discord")} aria-label={t("social.joinAria")}>{t("social.join")}</button>
        </section>
      {/if}

      <div class="foot">
        <button class="chats" onclick={() => (app.chatOpen = true)}>{t("social.chats")}</button>
        <button class="icon-btn" aria-label={t("social.collapse")} title={t("social.collapseShort")} onclick={() => (app.socialCollapsed = true)}><Icon name="panelClose" size={19} /></button>
      </div>
    </div>
  {/if}
</aside>

<style>
  .social { width: 296px; flex: none; display: flex; min-height: 0; background: var(--bg); }
  .social.collapsed { width: 60px; border-left: 1px solid var(--line); }
  .inner { display: flex; flex-direction: column; width: 100%; min-height: 0; padding: 28px 22px 20px 22px; }
  .me { display: flex; align-items: center; gap: 12px; }
  .who { display: grid; min-width: 0; flex: 1; }
  :global(.name-btn) { display: inline-flex; align-items: center; gap: 6px; max-width: 100%; padding: 0; border: 0; background: none; color: var(--link); }
  :global(.name-btn:hover) { color: #fff; }
  .name { font-size: 1.12rem; font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .status { font-size: 0.98rem; color: var(--text-2); }
  .pop-out { align-self: flex-start; margin-top: 2px; }
  .av { position: relative; display: inline-block; flex: none; }
  .av-img {
    display: grid;
    place-items: center;
    width: 40px;
    height: 40px;
    border-radius: 50%;
    background: var(--avatar-bg);
    color: var(--text);
    font-family: var(--f-head);
    font-weight: 700;
    font-size: 1rem;
  }
  .av.big .av-img { width: 48px; height: 48px; font-size: 1.2rem; background: var(--avatar-me); color: #fff; }
  .pres { position: absolute; right: -1px; bottom: -1px; width: 12px; height: 12px; border-radius: 50%; border: 2px solid var(--bg); background: var(--bg); box-shadow: inset 0 0 0 2px var(--text-3); }
  .av.big .pres { width: 15px; height: 15px; }
  .pres.online, .pres.playing { background: var(--ok); box-shadow: none; }
  .pres.away { background: var(--warn); box-shadow: none; }
  .pres.dnd { background: var(--err); box-shadow: none; }
  .pres.inline { position: static; display: inline-block; width: 9px; height: 9px; border: 0; flex: none; }
  .tools { display: flex; gap: 8px; margin-top: 22px; }
  .icon-btn.big { width: 40px; height: 40px; }
  .search { position: relative; flex: 1; min-width: 0; }
  .search .input { height: 40px; padding-right: 36px; }
  .search :global(svg) { position: absolute; right: 11px; top: 11px; color: var(--text-2); pointer-events: none; }
  .list { flex: 1; overflow-y: auto; min-height: 0; margin: 16px -10px 0; padding: 0 10px; }
  .g-head { display: flex; align-items: center; gap: 8px; width: 100%; height: 36px; padding: 0; border: 0; background: none; color: var(--text-2); font-size: 0.98rem; text-align: left; }
  .g-head:hover { color: var(--text); }
  .tri { width: 0; height: 0; margin: 0 4px 0 2px; border-left: 5px solid transparent; border-right: 5px solid transparent; border-top: 6px solid currentColor; transition: transform var(--t-fast); }
  .tri.closed { transform: rotate(-90deg); }
  .friend { display: flex; align-items: center; gap: 12px; width: calc(100% + 12px); margin: 0 -6px; padding: 7px 6px; border: 0; border-radius: var(--r-xs); background: none; text-align: left; }
  .friend:hover { background: rgba(255, 255, 255, 0.05); }
  .ft { display: grid; grid-template-columns: minmax(0, 1fr); min-width: 0; flex: 1; }
  .fn { font-size: 0.98rem; color: var(--link); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .off .fn { color: var(--text-3); }
  .off .av-img { opacity: 0.6; }
  .empty-friends { display: grid; justify-items: center; gap: 6px; padding: 28px 18px; text-align: center; color: var(--text-3); }
  .empty-friends b { color: var(--text-2); font-weight: 600; }
  .empty-friends span { font-size: 0.86rem; line-height: 1.4; }
  .fs { font-size: 0.86rem; color: var(--text-2); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .off .fs { color: var(--text-3); }
  .game { flex: none; opacity: 0.9; }
  .fr-skel { height: 44px; margin: 8px 0; }
  .discord { display: flex; align-items: center; gap: 10px; margin-top: 12px; padding: 10px 12px; border-radius: var(--r-s); background: var(--surface); }
  .d-ico { display: grid; place-items: center; width: 34px; height: 34px; border-radius: 50%; background: #5865f2; color: #fff; flex: none; }
  .d-txt { display: grid; grid-template-columns: minmax(0, 1fr); min-width: 0; flex: 1; }
  .d-name { font-size: 0.9rem; font-weight: 600; color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .d-meta { display: block; font-size: 0.78rem; color: var(--text-2); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .d-meta .pres { margin-right: 5px; vertical-align: 1px; }
  .foot { display: flex; align-items: center; gap: 10px; margin-top: 12px; }
  .chats {
    flex: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    height: 40px;
    border: 0;
    border-radius: var(--r-xs);
    background: var(--control);
    color: var(--text);
    font-family: var(--f-head);
    font-weight: 700;
    font-size: 1.04rem;
  }
  .chats:hover { background: var(--control-hover); }
  .badge-inline { min-width: 18px; height: 18px; padding: 0 5px; border-radius: 9px; background: var(--primary); color: var(--on-primary); font-size: 0.72rem; line-height: 18px; }
  .strip { display: flex; flex-direction: column; align-items: center; gap: 10px; width: 100%; padding: 28px 0 16px; }
  .self { padding: 0; border: 0; background: none; border-radius: 50%; }
  .sep { width: 28px; height: 1px; background: var(--line-2); }
  .grow { flex: 1; }
  @media (max-width: 1340px) {
    .social:not(.collapsed) { width: 268px; }
    .inner { padding: 28px 16px 16px; }
  }
</style>
