<script lang="ts">
  import { fake } from "$lib/fake";
  import { play } from "$lib/play.svelte";
  let { version, channel }: { version: string; channel: string } = $props();
</script>

<footer class="status">
  <div class="mono">launcher v{version} · client {fake.release.version} · {channel} · verified {fake.release.verifiedAgo}</div>
  <div class="live">{play.status}</div>
  <div class="progress" role="progressbar" aria-label="Update progress" aria-valuemin="0" aria-valuemax="100" aria-valuenow={play.percent}>
    <div class="fill phase-{play.phase ?? 'none'}" style:width="{play.percent}%"></div>
  </div>
</footer>

<style>
  .status { display: grid; grid-template-columns: auto 1fr 320px; align-items: center; gap: 16px; height: 64px; padding: 0 20px; background: var(--panel); border-top: 1px solid var(--border); }
  .live { color: var(--muted); font-size: 14px; }
  .progress { height: 8px; border-radius: 4px; background: var(--track); overflow: hidden; }
  .fill { height: 100%; width: 0; background: var(--rune); transition: width 0.2s linear; }
  .fill.phase-verify { background: var(--rune-glow); }
  .fill.phase-apply { background: var(--bronze-hi); }
</style>
