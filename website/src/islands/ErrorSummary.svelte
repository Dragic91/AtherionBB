<script lang="ts">
  // Form-level error summary, focused on submit failure (WEBSITE §3.6).
  import { tick } from 'svelte';
  import { t } from '../i18n/index.ts';
  interface Props { errors: Array<{ id?: string; message: string }>; focusKey?: number }
  let { errors, focusKey = 0 }: Props = $props();
  let box: HTMLDivElement | undefined = $state();
  $effect(() => {
    if (focusKey && errors.length) tick().then(() => box?.focus());
  });
</script>

{#if errors.length}
  <div class="error-summary" tabindex="-1" bind:this={box} role="alert">
    <h2>{t('form.errorSummary')}</h2>
    <ul>
      {#each errors as e}<li>{#if e.id}<a href={`#${e.id}`}>{e.message}</a>{:else}{e.message}{/if}</li>{/each}
    </ul>
  </div>
{/if}
