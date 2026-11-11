<script lang="ts">
  import { fake } from "$lib/fake";
  const r = fake.realm;
</script>

<aside class="side">
  <div class="beacon" class:online={r.online}>
    <div class="stone" aria-hidden="true"></div>
    <div>
      <div class="title">Realm</div>
      <div class="name">{r.name}</div>
      <div class="state">{r.online ? `● Online · ${r.playersOnline} players` : "○ Offline"}</div>
      <div class="muted">uptime {r.uptime} · {r.endpoint}</div>
    </div>
  </div>
  <div>
    <div class="title">What's new in {fake.release.version}</div>
    {#each fake.whatsNew as w (w)}
      <div class="wn">{w}</div>
    {/each}
  </div>
  <div class="preview muted">Preview data — the engine is wired to this screen in P16.4.</div>
</aside>

<style>
  .side { border-left: 1px solid var(--border); padding: 20px; display: flex; flex-direction: column; gap: 20px; background: var(--rail); }
  .title { font-family: var(--font-heading); color: var(--bronze); letter-spacing: 0.1em; font-size: 13px; text-transform: uppercase; margin-bottom: 6px; }
  .name { font-weight: 600; }
  .state { color: var(--ok); margin: 4px 0; }
  .beacon { display: grid; grid-template-columns: 40px 1fr; gap: 12px; align-items: start; }
  .stone { width: 36px; height: 48px; border-radius: 8px 8px 14px 14px; background: linear-gradient(180deg, #2a333b, #161b20); border: 1px solid var(--border); }
  .online .stone { box-shadow: 0 0 18px rgba(79, 209, 197, 0.55), inset 0 -10px 16px rgba(79, 209, 197, 0.5); border-color: var(--rune); }
  .wn { padding: 6px 0; border-bottom: 1px solid var(--border); font-size: 14px; }
  .preview { margin-top: auto; font-size: 12px; }
</style>
