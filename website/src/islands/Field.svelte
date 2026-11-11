<script lang="ts">
  // Labelled input (WEBSITE §3.6 Forms): label above, hint + inline error tied with aria-describedby, reveal toggle.
  import { t } from '../i18n/index.ts';
  interface Props {
    id: string; label: string; value?: string; type?: string; hint?: string; error?: string | null;
    autocomplete?: HTMLInputElement['autocomplete']; required?: boolean; reveal?: boolean; inputmode?: HTMLInputElement['inputMode']; maxlength?: number; disabled?: boolean;
    onblur?: () => void;
  }
  let { id, label, value = $bindable(''), type = 'text', hint, error = null, autocomplete, required = true, reveal = false, inputmode, maxlength, disabled = false, onblur }: Props = $props();
  let shown = $state(false);
  const describedBy = $derived([hint ? `${id}-hint` : '', error ? `${id}-error` : ''].filter(Boolean).join(' ') || undefined);
</script>

<div class="field">
  <label for={id}>{label}{#if !required} <span class="muted">(optional)</span>{/if}</label>
  {#if hint}<p class="hint" id={`${id}-hint`}>{hint}</p>{/if}
  <div class="input-wrap">
    <input
      {id}
      name={id}
      class="input"
      type={reveal && shown ? 'text' : type}
      bind:value
      {autocomplete}
      {required}
      {inputmode}
      {maxlength}
      {disabled}
      aria-invalid={error ? 'true' : undefined}
      aria-describedby={describedBy}
      {onblur}
    />
    {#if reveal}
      <button type="button" class="btn btn--small btn--secondary" aria-controls={id} aria-pressed={shown} onclick={() => (shown = !shown)}>{shown ? t('form.hide') : t('form.show')}</button>
    {/if}
  </div>
  {#if error}<p class="field-error" id={`${id}-error`}>{error}</p>{/if}
</div>
