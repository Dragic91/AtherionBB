<script lang="ts">
  import { t } from '../i18n/index.ts';
  import { errorText, request } from './api.ts';
  import Field from './Field.svelte';
  import Captcha from './Captcha.svelte';
  import ErrorSummary from './ErrorSummary.svelte';
  import { emailError } from './validate.ts';

  let email = $state('');
  let captcha = $state<string | null>(null);
  let busy = $state(false);
  let done = $state(false);
  let fe = $state<Record<string, string | null>>({});
  let errors = $state<Array<{ id?: string; message: string }>>([]);
  let focusKey = $state(0);

  async function submit(e: SubmitEvent) {
    e.preventDefault();
    fe = { 'forgot-email': emailError(email), captcha: captcha ? null : t('error.captcha_required') };
    errors = Object.entries(fe).filter(([, m]) => m).map(([id, message]) => ({ id, message: message! }));
    if (errors.length) { focusKey++; return; }
    busy = true;
    try {
      await request('POST', '/account/password/forgot', { email: email.trim(), captcha });
      done = true;
    } catch (err) {
      errors = [{ message: errorText(err) }];
      focusKey++;
    } finally {
      busy = false;
    }
  }
</script>

{#if done}
  <div class="notice notice--ok" role="status" data-testid="forgot-done"><p>{t('forgot.done')}</p></div>
{:else}
  <form class="form" novalidate onsubmit={submit}>
    <ErrorSummary {errors} {focusKey} />
    <Field id="forgot-email" label={t('form.email')} type="email" bind:value={email} autocomplete="email" error={fe['forgot-email']} />
    <Captcha bind:value={captcha} error={fe.captcha} />
    <div class="btn-row"><button class="btn btn--primary" type="submit" disabled={busy} aria-busy={busy}>{t('forgot.submit')}</button></div>
  </form>
{/if}
