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
    <span class="captcha__mark" aria-hidden="true"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{#if state === 'verified'}<path d="M20 6 9 17l-5-5"/>{:else}<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/>{/if}</svg></span>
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
  /* Self-hosted proof-of-work widget (ALTCHA-style): shield → check, one button, a live status line. Shield/check paths: Lucide 1.61.0 (ISC). */
  .captcha__box { display: flex; align-items: center; gap: var(--bb-space-3); flex-wrap: wrap; padding: 12px 14px; border: 1px solid rgb(255 255 255 / .14); border-radius: 10px; background: rgb(6 6 9 / .55); }
  .captcha__mark { display: grid; place-items: center; width: 40px; height: 40px; flex: none; border-radius: 50%; background: rgb(248 183 0 / .12); color: var(--bb-brand-gold-400); }
  .captcha[data-state='verifying'] .captcha__mark { animation: bb-pulse 1.2s ease-in-out infinite; }
  .captcha[data-state='verified'] .captcha__box { border-color: var(--bb-surface-ok); background: rgb(76 194 106 / .08); }
  .captcha[data-state='verified'] .captcha__mark { background: rgb(76 194 106 / .16); color: var(--bb-surface-ok); }
  .captcha[data-state='failed'] .captcha__box { border-color: var(--bb-surface-err); }
  @keyframes bb-pulse { 50% { opacity: .45; } }
  @media (prefers-reduced-motion: reduce) { .captcha[data-state='verifying'] .captcha__mark { animation: none; } }
</style>
