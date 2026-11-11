<script lang="ts">
  import { fake } from "$lib/fake";
  import { windowAction } from "$lib/bridge";

  let {
    profile,
    onprofile,
    onaccount,
  }: { profile: string; onprofile: (id: "pristine" | "hd") => void; onaccount: () => void } = $props();
</script>

<header class="titlebar" data-tauri-drag-region>
  <div class="brand" data-tauri-drag-region>
    <img src="/crest.svg" alt="" class="crest" draggable="false" />
    <div data-tauri-drag-region>
      <div class="wordmark" data-tauri-drag-region>BRONZEBEARD</div>
      <div class="subline" data-tauri-drag-region>Warcraft Reborn</div>
    </div>
  </div>
  <div class="segmented" role="tablist" aria-label="Profile">
    {#each fake.profiles as p (p.id)}
      <button role="tab" aria-selected={profile === p.id} class:on={profile === p.id} onclick={() => onprofile(p.id)}>
        {p.label}
      </button>
    {/each}
  </div>
  <button class="account" onclick={onaccount}>{fake.account.name} ▾</button>
  <div class="winbtns">
    <button aria-label="Minimise" onclick={() => windowAction("minimize")}>
      <svg viewBox="0 0 10 10" aria-hidden="true"><path d="M1 5h8" /></svg>
    </button>
    <button aria-label="Maximise" onclick={() => windowAction("toggleMaximize")}>
      <svg viewBox="0 0 10 10" aria-hidden="true"><rect x="1.5" y="1.5" width="7" height="7" /></svg>
    </button>
    <button aria-label="Close" class="close" onclick={() => windowAction("close")}>
      <svg viewBox="0 0 10 10" aria-hidden="true"><path d="M1.5 1.5l7 7M8.5 1.5l-7 7" /></svg>
    </button>
  </div>
</header>

<style>
  .titlebar {
    position: relative;
    display: grid;
    grid-template-columns: 1fr auto auto auto;
    align-items: center;
    gap: 16px;
    height: 56px;
    padding-left: 16px;
    background: var(--panel);
    border-bottom: 1px solid var(--border);
    user-select: none;
  }
  .titlebar::after {
    content: "";
    position: absolute;
    left: 0;
    right: 0;
    bottom: -1px;
    height: 2px;
    background: linear-gradient(90deg, transparent 0, var(--bronze) 40%, var(--bronze-hi) 50%, var(--bronze) 60%, transparent 100%);
    background-size: 300% 100%;
    animation: sweep 8s linear infinite;
    opacity: 0.8;
    pointer-events: none;
  }
  @keyframes sweep {
    from { background-position: 100% 0; }
    to { background-position: -200% 0; }
  }
  .brand { display: flex; align-items: center; gap: 10px; }
  .crest { width: 34px; height: 34px; }
  .wordmark { font-family: var(--font-wordmark); font-weight: 700; letter-spacing: 0.14em; color: var(--bronze); font-size: 18px; line-height: 1; }
  .subline { font-family: var(--font-heading); font-size: 11px; letter-spacing: 0.3em; color: var(--muted); text-transform: uppercase; }
  .segmented { display: flex; border: 1px solid var(--border); border-radius: 999px; overflow: hidden; }
  .segmented button { background: none; border: 0; padding: 6px 16px; cursor: pointer; color: var(--muted); }
  .segmented button.on { background: var(--bronze); color: var(--bg); }
  .account { background: none; border: 1px solid var(--border); border-radius: 6px; padding: 6px 12px; cursor: pointer; }
  .winbtns { display: flex; height: 100%; }
  .winbtns button { width: 46px; height: 100%; background: none; border: 0; cursor: pointer; color: var(--muted); display: grid; place-items: center; }
  .winbtns button:hover { background: #262e35; color: var(--text); }
  .winbtns button.close:hover { background: var(--err); color: #fff; }
  .winbtns svg { width: 10px; height: 10px; fill: none; stroke: currentColor; stroke-width: 1.2; }
</style>
