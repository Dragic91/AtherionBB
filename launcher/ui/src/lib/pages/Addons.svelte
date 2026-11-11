<script lang="ts">
  import { fake } from "$lib/fake";
  let enabled = $state(Object.fromEntries(fake.addons.map((a) => [a.id, a.enabled])));
</script>

<h2>Addons</h2>
<div class="list">
  {#each fake.addons as a (a.id)}
    <label class="addon">
      <input type="checkbox" bind:checked={enabled[a.id]} disabled={a.core} />
      <div>
        <strong>{a.title}</strong> <span class="muted">· {a.category}</span>
        <p>{a.description}</p>
      </div>
    </label>
  {/each}
</div>
<h2>Your addons</h2>
<div class="list">
  {#each fake.yourAddons as a (a.folder)}
    <div class="addon"><strong>{a.title}</strong> <span class="muted">· {a.folder} v{a.version}</span></div>
  {/each}
</div>

<style>
  .list { display: grid; gap: 8px; margin-bottom: 24px; }
  .addon { display: flex; gap: 12px; padding: 12px; border: 1px solid var(--border); border-radius: 8px; background: var(--panel); }
  p { margin: 4px 0 0; font-size: 13px; color: var(--muted); }
</style>
