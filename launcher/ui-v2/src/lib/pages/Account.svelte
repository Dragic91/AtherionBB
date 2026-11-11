<script lang="ts">
  // Account: characters (search, filters, sort, card/list, services, soft delete/restore),
  // profile & security, saved accounts quick-switch.
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { CharacterFull, CharService, ClassId, CommandError, DeletedCharacter, SavedAccount } from "$lib/engine";
  import { ago, cap, date } from "$lib/format";
  import { onMount } from "svelte";
  import Icon from "$lib/components/Icon.svelte";
  import Popover from "$lib/components/Popover.svelte";
  import Segmented from "$lib/components/Segmented.svelte";

  let tab = $state<"characters" | "security" | "accounts">("characters");
  let chars = $state<CharacterFull[] | null>(null);
  let deleted = $state<DeletedCharacter[]>([]);
  let saved = $state<SavedAccount[]>([]);
  let q = $state("");
  let cls = $state<ClassId | "all">("all");
  let filter = $state<"all" | "online" | "max" | "leveling" | "service" | "guild" | "idle">("all");
  let sort = $state<"level" | "name" | "cls" | "zone" | "oldest">("level");
  let view = $state<"cards" | "list">("cards");
  let confirmDelete = $state<number | null>(null);
  const IDLE = 30 * 86_400_000;

  async function load() {
    [chars, deleted, saved] = await Promise.all([engine.charactersGet(), engine.deletedCharactersGet(), engine.accountsSaved()]);
  }
  onMount(load);

  const shown = $derived(
    (chars ?? [])
      .filter((c) => !q || [c.name, c.race, c.cls, c.zone, c.guild ?? ""].some((v) => v.toLowerCase().includes(q.toLowerCase())))
      .filter((c) => cls === "all" || c.cls === cls)
      .filter((c) =>
        filter === "online" ? c.online : filter === "max" ? c.level === 60 : filter === "leveling" ? c.level < 60 : filter === "service" ? !!c.pendingService : filter === "guild" ? !!c.guild : filter === "idle" ? app.now - c.lastSeen > IDLE : true,
      )
      .sort((a, b) => (sort === "level" ? b.level - a.level : sort === "name" ? a.name.localeCompare(b.name) : sort === "cls" ? a.cls.localeCompare(b.cls) : sort === "zone" ? a.zone.localeCompare(b.zone) : a.lastSeen - b.lastSeen)),
  );
  const svcLabel: Record<CharService, string> = { rename: "Rename", faction: "Faction change", race: "Race change", customize: "Re-customize" };

  async function service(c: CharacterFull, s: CharService, close: () => void) {
    close();
    try {
      chars = await engine.characterService(c.guid, s);
      app.toast("success", `${svcLabel[s]} queued for ${c.name} — finish it at the character screen`);
    } catch (e) {
      app.toast("warn", (e as CommandError).message);
    }
  }
  async function del(c: CharacterFull) {
    try {
      await engine.characterDelete(c.guid);
      confirmDelete = null;
      await load();
      app.toast("info", `${c.name} moved to deleted characters`);
    } catch (e) {
      app.toast("warn", (e as CommandError).message);
    }
  }

  // security
  let oldPw = $state("");
  let newPw = $state("");
  let newPw2 = $state("");
  let pwErr = $state("");
  async function changePw(e: SubmitEvent) {
    e.preventDefault();
    pwErr = newPw !== newPw2 ? "The new passwords do not match." : "";
    if (pwErr) return;
    try {
      await engine.accountChangePassword(oldPw, newPw);
      app.toast("success", "Password changed — other sessions were signed out");
      oldPw = newPw = newPw2 = "";
    } catch (err) {
      pwErr = (err as CommandError).message;
    }
  }
</script>

<div class="page">
  <header class="page-head">
    <div class="who">
      <span class="avatar xl">{app.session?.account.name[0]}</span>
      <div>
        <div class="eyebrow">Game account</div>
        <h1 class="h-display">{app.session?.account.name}</h1>
        <p>{chars?.length ?? "…"} characters · signed in on {app.session?.deviceName || "this PC"} · session until {app.session?.expiresAt ? date(app.session.expiresAt) : "—"}</p>
      </div>
    </div>
    <Segmented label="Account section" value={tab} options={[{ value: "characters", label: "Characters" }, { value: "security", label: "Profile & security" }, { value: "accounts", label: "Saved accounts" }]} onchange={(v) => (tab = v)} />
  </header>

  {#if tab === "characters"}
    <div class="toolbar">
      <div class="search-box">
        <Icon name="search" />
        <label class="sr-only" for="cq">Search characters</label>
        <input id="cq" class="input" placeholder="Name, race, class, zone or guild" bind:value={q} />
      </div>
      <label class="sr-only" for="cls">Class</label>
      <select id="cls" class="input sel" bind:value={cls}>
        <option value="all">All classes</option>
        {#each ["warrior", "paladin", "hunter", "rogue", "priest", "shaman", "mage", "warlock", "druid"] as c}<option value={c}>{cap(c)}</option>{/each}
      </select>
      <label class="sr-only" for="sort">Sort</label>
      <select id="sort" class="input sel" bind:value={sort}>
        <option value="level">Sort: level</option><option value="name">Sort: name</option><option value="cls">Sort: class</option><option value="zone">Sort: zone</option><option value="oldest">Sort: oldest seen</option>
      </select>
      <div class="viewtog" role="group" aria-label="View">
        <button class="icon-btn" aria-label="Card view" aria-pressed={view === "cards"} onclick={() => (view = "cards")}><Icon name="grid" /></button>
        <button class="icon-btn" aria-label="List view" aria-pressed={view === "list"} onclick={() => (view = "list")}><Icon name="list" /></button>
      </div>
    </div>
    <div class="toolbar" role="group" aria-label="Status filter">
      {#each [["all", "All"], ["online", "Online"], ["max", "Level 60"], ["leveling", "Levelling"], ["service", "Pending service"], ["guild", "In a guild"], ["idle", "Idle 30+ days"]] as const as [v, l]}
        <button class="chip" aria-pressed={filter === v} onclick={() => (filter = v)}>{l}</button>
      {/each}
    </div>

    {#if !chars}
      <div class="cards">{#each Array(6) as _}<div class="skel card-skel"></div>{/each}</div>
    {:else if !shown.length}
      <div class="empty panel"><Icon name="users" size={28} />No characters match these filters.</div>
    {:else}
      <div class={view === "cards" ? "cards" : "rows"}>
        {#each shown as c (c.guid)}
          <article class="ch panel cls-{c.cls}" class:row={view === "list"}>
            <div class="crest" aria-hidden="true">{c.name[0]}</div>
            <div class="ci">
              <h2 class="cn-h">{c.name}{#if c.online}<span class="on"><i class="pres online"></i>Online</span>{/if}</h2>
              <div class="cl">Level {c.level} {c.race} <span class="cc">{cap(c.cls)}</span></div>
              <div class="cz"><Icon name="mountain" size={12} />{c.zone}{#if c.guild} · &lt;{c.guild}&gt;{/if}</div>
              {#if view === "cards"}<div class="cs dim">{c.faction} · last seen {ago(c.lastSeen, app.now)}</div>{/if}
              {#if c.pendingService}<div class="svc"><Icon name="clock" size={12} />{svcLabel[c.pendingService]} pending — log in to finish</div>{/if}
            </div>
            <div class="ca">
              {#if confirmDelete === c.guid}
                <span class="dim small">Delete {c.name}? Restorable for 30 days.</span>
                <button class="btn sm ghost" onclick={() => (confirmDelete = null)}>Cancel</button>
                <button class="btn sm danger" onclick={() => del(c)}>Delete</button>
              {:else}
                <Popover label={`Services for ${c.name}`} textTrigger width={220} buttonClass="btn sm">
                  {#snippet trigger()}Services<Icon name="chevDown" size={13} />{/snippet}
                  {#snippet children(close)}
                    <div class="mi-head">Apply to {c.name}</div>
                    {#each Object.entries(svcLabel) as [k, l]}
                      <button class="mi" onclick={() => service(c, k as CharService, close)}><span class="grow">{l}</span></button>
                    {/each}
                  {/snippet}
                </Popover>
                <button class="icon-btn" aria-label={`Delete ${c.name}`} title="Delete (restorable)" onclick={() => (confirmDelete = c.guid)}><Icon name="trash" size={16} /></button>
              {/if}
            </div>
          </article>
        {/each}
      </div>
    {/if}

    {#if deleted.length}
      <section class="panel pad del" aria-labelledby="delh">
        <div class="section-head"><h2 class="h-section" id="delh">Deleted characters</h2><div class="rule-flex"></div></div>
        {#each deleted as d (d.guid)}
          <div class="drow cls-{d.cls}">
            <b class="cn">{d.name}</b><span class="dim">Level {d.level} {d.race} {cap(d.cls)}</span>
            <span class="grow"></span>
            <span class="dim small">removed for good in {Math.ceil((d.purgeAt - app.now) / 86_400_000)} days</span>
            <button class="btn sm" onclick={async () => { await engine.characterRestore(d.guid); await load(); app.toast("success", `${d.name} restored`); }}><Icon name="restore" size={14} />Restore</button>
          </div>
        {/each}
      </section>
    {/if}
  {:else if tab === "security"}
    <div class="two">
      <section class="panel pad ornate">
        <h2 class="h-section">Session</h2>
        <dl class="kv">
          <div><dt>Account</dt><dd>{app.session?.account.name}</dd></div>
          <div><dt>This device</dt><dd>{app.session?.deviceName}</dd></div>
          <div><dt>Session expires</dt><dd>{app.session?.expiresAt ? date(app.session.expiresAt) : "—"}</dd></div>
          <div><dt>Feed access</dt><dd>{app.session?.feedToken.channels.map((c) => (c === "stable" ? "Live" : "PTR")).join(" + ")}</dd></div>
          <div><dt>Stored with</dt><dd>Windows DPAPI (this user only)</dd></div>
        </dl>
        <button class="btn danger" onclick={async () => { await engine.authLogout(); app.session = null; }}><Icon name="logout" size={15} />Sign out of this PC</button>
      </section>
      <section class="panel pad">
        <h2 class="h-section">Change password</h2>
        <form class="pw" onsubmit={changePw}>
          <div class="field"><label for="op">Current password</label><input id="op" class="input" type="password" autocomplete="current-password" bind:value={oldPw} /></div>
          <div class="field"><label for="np">New password</label><input id="np" class="input" type="password" autocomplete="new-password" bind:value={newPw} aria-invalid={!!pwErr} aria-describedby="nph" /><span class="hint" id="nph">At least 8 characters. Signs out your other devices.</span></div>
          <div class="field"><label for="np2">Repeat new password</label><input id="np2" class="input" type="password" autocomplete="new-password" bind:value={newPw2} aria-invalid={!!pwErr} /></div>
          {#if pwErr}<p class="error-text" role="alert">{pwErr}</p>{/if}
          <button class="btn gold">Change password</button>
        </form>
      </section>
    </div>
  {:else}
    <section class="panel pad">
      <h2 class="h-section">Saved accounts</h2>
      <p class="dim small">Switch in one click — each keeps its own session. Passwords are never saved.</p>
      <div class="accts">
        {#each saved as a}
          <div class="acct-row">
            <span class="avatar">{a.avatar}</span>
            <span class="at"><b>{a.name}</b><span class="dim">Last used {ago(a.lastUsed, app.now)}</span></span>
            {#if a.name === app.session?.account.name}<span class="cur">Active</span>{:else}
              <button class="btn sm" onclick={async () => { app.session = await engine.accountSwitch(a.name); app.toast("success", `Switched to ${a.name}`); }}><Icon name="swap" size={14} />Switch</button>
            {/if}
            <button class="icon-btn" aria-label={`Forget ${a.name}`} onclick={async () => (saved = await engine.accountForget(a.name))}><Icon name="trash" size={15} /></button>
          </div>
        {/each}
      </div>
      <button class="btn" onclick={() => (app.session = null)}><Icon name="plus" size={15} />Add account</button>
    </section>
  {/if}
</div>

<style>
  .who { display: flex; align-items: center; gap: 16px; }
  .avatar.xl { width: 64px; height: 64px; font-size: 1.6rem; border-width: 2px; box-shadow: 0 0 0 4px rgba(0, 0, 0, 0.5), 0 0 26px rgba(255, 160, 70, 0.35); }
  .sel { width: auto; min-width: 150px; height: 40px; }
  .viewtog { display: flex; gap: 2px; padding: 2px; border-radius: 8px; border: 1px solid var(--line); }
  .cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 12px; }
  .rows { display: grid; gap: 6px; }
  .card-skel { height: 150px; border-radius: var(--radius-l); }
  .ch { display: grid; grid-template-columns: auto 1fr; gap: 6px 14px; padding: 14px; border-top: 2px solid var(--cls); background: linear-gradient(180deg, color-mix(in oklab, var(--cls) 10%, rgba(10, 9, 8, 0.7)), rgba(10, 9, 8, 0.7) 60%); }
  .ch.row { grid-template-columns: auto 1fr auto; align-items: center; border-top-width: 1px; border-left: 3px solid var(--cls); padding: 8px 12px; }
  .crest { position: relative; display: grid; place-items: center; width: 50px; height: 50px; color: var(--cls); font-family: var(--f-display); font-weight: 800; font-size: 1.2rem; z-index: 0; }
  .crest::before { content: ""; position: absolute; inset: 7px; transform: rotate(45deg); border-radius: 6px; border: 1.5px solid var(--cls); background: radial-gradient(circle, color-mix(in oklab, var(--cls) 30%, #120c08), #0c0907); box-shadow: 0 0 18px -6px var(--cls); z-index: -1; }
  .ci { min-width: 0; display: grid; gap: 2px; }
  .cn-h { margin: 0; display: flex; align-items: center; gap: 10px; font-family: var(--f-display); font-size: 1.1rem; color: var(--cls); }
  .on { display: inline-flex; align-items: center; gap: 5px; font-family: var(--f-ui); font-size: 0.66rem; font-weight: 700; letter-spacing: 0.1em; text-transform: uppercase; color: var(--ok); }
  .cl { font-size: 0.84rem; color: var(--text); }
  .cc { color: var(--cls); font-weight: 650; }
  .cz, .svc { display: flex; align-items: center; gap: 5px; font-size: 0.76rem; color: var(--text-2); }
  .svc { color: var(--warn); }
  .cs { font-size: 0.72rem; }
  .ca { grid-column: 1 / -1; display: flex; align-items: center; justify-content: flex-end; gap: 6px; margin-top: 6px; flex-wrap: wrap; }
  .row .ca { grid-column: auto; margin: 0; }
  .ca :global(.btn.sm) { gap: 5px; }
  .small { font-size: 0.74rem; }
  .del { display: grid; gap: 6px; }
  .drow { display: flex; align-items: center; gap: 12px; padding: 8px 10px; border-radius: 8px; background: rgba(0, 0, 0, 0.25); font-size: 0.84rem; }
  .drow .cn { color: var(--cls); }
  .grow { flex: 1; }
  .two { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; align-items: start; }
  .kv { display: grid; gap: 10px; margin: 14px 0 16px; }
  .kv div { display: flex; justify-content: space-between; gap: 10px; border-bottom: 1px solid var(--line-cold); padding-bottom: 8px; font-size: 0.86rem; }
  .kv dt { color: var(--text-3); }
  .kv dd { margin: 0; color: var(--text); font-weight: 600; }
  .pw { display: grid; gap: 12px; margin-top: 12px; }
  .accts { display: grid; gap: 6px; margin: 12px 0 14px; }
  .acct-row { display: flex; align-items: center; gap: 12px; padding: 8px 10px; border-radius: 9px; border: 1px solid var(--line); background: rgba(0, 0, 0, 0.25); }
  .at { flex: 1; display: grid; font-size: 0.74rem; }
  .at b { font-size: 0.92rem; color: var(--text); }
  .cur { font-size: 0.64rem; font-weight: 800; letter-spacing: 0.14em; text-transform: uppercase; color: var(--ok); }
  @container page (max-width: 820px) { .two { grid-template-columns: 1fr; } }
</style>
