<script lang="ts">
  import { onMount } from 'svelte';
  import { t } from '../i18n/index.ts';
  import { errorText, readFragmentToken, request } from './api.ts';
  import Field from './Field.svelte';
  import ErrorSummary from './ErrorSummary.svelte';
  import { confirmError, passwordError } from './validate.ts';

  let token = $state<string | null>(null);
  let ready = $state(false);
  let password = $state('');
  let confirm = $state('');
  let busy = $state(false);
  let done = $state(false);
  let fe = $state<Record<string, string | null>>({});
  let errors = $state<Array<{ id?: string; message: string }>>([]);
  let focusKey = $state(0);

  onMount(() => { token = readFragmentToken('t'); ready = true; });

  async function submit(e: SubmitEvent) {
    e.preventDefault();
    fe = { 'reset-password': passwordError(password), 'reset-confirm': confirmError(password, confirm) };
    errors = Object.entries(fe).filter(([, m]) => m).map(([id, message]) => ({ id, message: message! }));
    if (errors.length) { focusKey++; return; }
    busy = true;
    try {
      await request('POST', '/account/password/reset', { token, newPassword: password });
      password = confirm = '';
      done = true;
    } catch (err) {
      errors = [{ message: errorText(err) }];
      focusKey++;
    } finally {
      busy = false;
    }
  }
</script>

{#if !ready}
  <p>{t('form.working')}</p>
{:else if !token}
  <div class="notice notice--warn"><p>{t('verify.missing')}</p><p><a href="/account/forgot/">{t('forgot.title')}</a></p></div>
{:else if done}
  <div class="notice notice--ok" role="status" data-testid="reset-done"><p>{t('reset.done')}</p><p><a class="btn btn--primary" href="/account/login/">{t('nav.login')}</a></p></div>
{:else}
  <form class="form" novalidate onsubmit={submit}>
    <ErrorSummary {errors} {focusKey} />
    <Field id="reset-password" label={t('form.newPassword')} hint={t('form.passwordHint')} type="password" bind:value={password} autocomplete="new-password" reveal maxlength={16} error={fe['reset-password']} />
    <Field id="reset-confirm" label={t('form.passwordConfirm')} type="password" bind:value={confirm} autocomplete="new-password" reveal maxlength={16} error={fe['reset-confirm']} />
    <div class="btn-row"><button class="btn btn--primary" type="submit" disabled={busy} aria-busy={busy}>{t('reset.submit')}</button></div>
  </form>
{/if}
