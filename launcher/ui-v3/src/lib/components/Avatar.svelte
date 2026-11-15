<script lang="ts">
  // Player / friend / character avatar: the class icon in the class colour when the class is known (game-icons.net by
  // Lorc, CC BY 3.0, src/lib/class-icons.ts), otherwise a neutral silhouette (Lucide "user", ISC). Never initials, never
  // the brand crest. Decorative: the name is always next to it.
  import Icon from "./Icon.svelte";
  import { CLASS_ICONS } from "$lib/class-icons";

  let { cls = "", size = 20 }: { cls?: string | null; size?: number } = $props();
  const key = $derived((cls ?? "").toLowerCase().replace(/\s+/g, ""));
  const icon = $derived(CLASS_ICONS[key]);
</script>

{#if icon}
  <svg class={`cav cls-${key}`} width={size} height={size} viewBox="0 0 512 512" aria-hidden="true" focusable="false"><path fill="currentColor" d={icon.d} /></svg>
{:else}
  <span class="sil" aria-hidden="true"><Icon name="user" size={size} /></span>
{/if}

<style>
  .cav { display: block; flex: none; color: var(--cls, var(--text-2)); filter: drop-shadow(0 1px 1px rgba(0, 0, 0, 0.5)); }
  .sil { display: grid; place-items: center; color: var(--text-3); line-height: 0; }
</style>
