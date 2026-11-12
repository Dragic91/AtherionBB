<script lang="ts">
  // Favourites strip (Battle.net layout): one round icon per installed game/channel. Ours: Live and PTR.
  import { app, GAME_PAGES } from "$lib/app.svelte";
  import Icon from "./Icon.svelte";
  import Logo from "./Logo.svelte";

  const e = $derived(app.engine);
  const onGame = $derived(GAME_PAGES.includes(app.page));
  const locked = $derived(e?.play === "Updating" || e?.play === "GameRunning" || e?.play === "Launching");
  const games = [
    { channel: "stable" as const, label: "Bronzebeard Live", sub: "" },
    { channel: "test" as const, label: "Bronzebeard PTR", sub: "PTR" },
  ];

  async function open(ch: "stable" | "test") {
    if (ch !== (app.settings?.channel ?? "stable")) {
      if (locked) {
        app.toast("warn", "Finish or pause the current operation before switching version");
        return;
      }
      await app.switchChannel(ch, "favourites-icon");
      // the icon opens the game AND changes the release channel: say so, never switch silently (P16.6)
      app.toast("info", `Switched to Bronzebeard ${ch === "test" ? "PTR" : "Live"}`);
    }
    app.go("game");
  }
</script>

<div class="fav" role="navigation" aria-label="Favourites">
  <span class="lbl">Favorites</span>
  {#each games as g}
    {@const on = onGame && (app.settings?.channel ?? "stable") === g.channel}
    <button class="gm" class:on aria-current={on ? "page" : undefined} aria-label={g.label} title={g.label} onclick={() => open(g.channel)}>
      <Logo variant="mark" size={32} />
      {#if g.sub}<span class="sub">{g.sub}</span>{/if}
    </button>
  {/each}
  <button class="add" aria-label="Add a game installation" title="Add a game installation" onclick={() => (app.wizardOpen = true)}><Icon name="plus" size={18} stroke={2} /></button>
</div>

<style>
  .fav {
    display: flex;
    align-items: stretch;
    gap: 4px;
    height: 50px;
    margin: 10px 12px 0 0;
    padding: 0 14px;
    border-radius: var(--r-s);
    background: var(--surface);
    flex: none;
  }
  .lbl { align-self: center; margin-right: 12px; font-family: var(--f-head); font-size: 0.76rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; color: var(--text-3); }
  .gm { position: relative; display: grid; place-items: center; width: 56px; padding: 0; border: 0; background: none; }
  .gm:hover { background: rgba(255, 255, 255, 0.04); }
  .gm.on { background: var(--control); }
  .gm.on::after { content: ""; position: absolute; left: 0; right: 0; bottom: 0; height: 2px; background: var(--accent); }
  .sub { position: absolute; bottom: 4px; left: 50%; transform: translateX(-50%); padding: 0 3px; border-radius: 2px; background: var(--bg); font-family: var(--f-head); font-size: 0.56rem; font-weight: 700; letter-spacing: 0.06em; color: var(--text-2); }
  .add { align-self: center; display: grid; place-items: center; width: 32px; height: 32px; margin-left: 6px; padding: 0; border: 0; border-radius: 50%; background: var(--control); color: var(--text); }
  .add:hover { background: var(--control-hover); }
</style>
