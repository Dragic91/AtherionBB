<script lang="ts">
  // Self-hosted ALTCHA-style proof-of-work (WEBSITE §5.8): no puzzle, no third party, keyboard operable.
  import { t } from '../i18n/index.ts';
  import { request } from './api.ts';
  import { solve, type Challenge } from './captcha.ts';
  interface Props { value?: string | null; error?: string | null; id?: string }
  let { value = $bindable(null), error = null, id = 'captcha' }: Props = $props();
  let state = $state<'idle' | 'verifying' | 'verified' | 'failed'>('idle');

  export function reset() { value = null; state = 'idle'; }

  async function verify() {
    if (state === 'verifying') return;
    state = 'verifying';
    try {
      const c = await request<Challenge>('GET', '/captcha/challenge');
      const payload = await solve(c);
      if (!payload) throw new Error('unsolved');
      value = payload;
      state = 'verified';
    } catch {
      value = null;
      state = 'failed';
    }
  }
</script>

<div class="field captcha" data-state={state}>
  <span class="label" id={`${id}-label`}>{t('captcha.label')}</span>
  <div class="captcha__box">
    <button type="button" class="btn btn--small btn--secondary" {id} aria-describedby={`${id}-status${error ? ` ${id}-error` : ''}`} aria-labelledby={`${id}-label ${id}`} disabled={state === 'verifying' || state === 'verified'} aria-busy={state === 'verifying'} onclick={verify}>
      {#if state === 'verifying'}<span class="spinner" aria-hidden="true"></span>{/if}
      {state === 'verified' ? t('captcha.verified') : t('captcha.verify')}
    </button>
    <span class="meta" id={`${id}-status`} role="status">
      {state === 'idle' ? t('captcha.idle') : state === 'verifying' ? t('captcha.verifying') : state === 'verified' ? t('captcha.verified') : t('captcha.failed')}
    </span>
  </div>
  {#if error}<p class="field-error" id={`${id}-error`}>{error}</p>{/if}
</div>

<style>
  .captcha__box { display: flex; align-items: center; gap: var(--bb-space-3); flex-wrap: wrap; padding: var(--bb-space-3); border: 1px solid var(--bb-surface-border-strong); border-radius: var(--bb-radius-sm); background: var(--bb-surface-card); }
  .captcha[data-state='verified'] .captcha__box { border-color: var(--bb-surface-ok); }
</style>
