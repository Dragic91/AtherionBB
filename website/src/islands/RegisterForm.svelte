<script lang="ts">
  import { t } from '../i18n/index.ts';
  import { ApiError, errorText, request } from './api.ts';
  import Field from './Field.svelte';
  import Captcha from './Captcha.svelte';
  import ErrorSummary from './ErrorSummary.svelte';
  import { accountError, confirmError, emailError, normaliseAccount, passwordError } from './validate.ts';

  interface Props { rulesVersion: string }
  let { rulesVersion }: Props = $props();
  let account = $state('');
  let email = $state('');
  let password = $state('');
  let confirm = $state('');
  let rules = $state(false);
  let captcha = $state<string | null>(null);
  let busy = $state(false);
  let done = $state(false);
  let fe = $state<Record<string, string | null>>({});
  let errors = $state<Array<{ id?: string; message: string }>>([]);
  let focusKey = $state(0);
  let captchaRef: { reset: () => void } | undefined = $state();

  const fieldIds: Record<string, string> = { account: 'reg-account', email: 'reg-email', password: 'reg-password', rulesVersion: 'reg-rules', captcha: 'captcha' };

  function validate() {
    fe = {
      'reg-account': accountError(account),
      'reg-email': emailError(email),
      'reg-password': passwordError(password, account),
      'reg-confirm': confirmError(password, confirm),
      'reg-rules': rules ? null : t('validate.rules'),
      captcha: captcha ? null : t('error.captcha_required'),
    };
    errors = Object.entries(fe).filter(([, m]) => m).map(([id, message]) => ({ id, message: message! }));
    return errors.length === 0;
  }

  async function submit(e: SubmitEvent) {
    e.preventDefault();
    if (!validate()) { focusKey++; return; }
    busy = true;
    try {
      await request('POST', '/account/register', { account: normaliseAccount(account), email: email.trim(), password, rulesVersion, captcha, locale: 'en' });
      password = confirm = '';
      done = true;
    } catch (err) {
      captcha = null;
      captchaRef?.reset();
      const message = errorText(err);
      if (err instanceof ApiError && err.field && fieldIds[err.field]) {
        fe = { ...fe, [fieldIds[err.field]]: err.code === 'invalid_input' ? err.message : message };
        errors = [{ id: fieldIds[err.field], message: err.code === 'invalid_input' ? err.message : message }];
      } else errors = [{ message }];
      focusKey++;
    } finally {
      busy = false;
    }
  }
</script>

{#if done}
  <div class="notice notice--ok" role="status" data-testid="register-done"><p>{t('register.done')}</p></div>
{:else}
  <form class="form" novalidate onsubmit={submit}>
    <ErrorSummary {errors} {focusKey} />
    <Field id="reg-account" label={t('form.account')} hint={t('form.accountHint')} bind:value={account} autocomplete="username" maxlength={17} error={fe['reg-account']} />
    <Field id="reg-email" label={t('form.email')} type="email" bind:value={email} autocomplete="email" error={fe['reg-email']} />
    <Field id="reg-password" label={t('form.password')} hint={t('form.passwordHint')} type="password" bind:value={password} autocomplete="new-password" reveal maxlength={16} error={fe['reg-password']} />
    <Field id="reg-confirm" label={t('form.passwordConfirm')} type="password" bind:value={confirm} autocomplete="new-password" reveal maxlength={16} error={fe['reg-confirm']} />
    <div class="field">
      <div class="check">
        <input id="reg-rules" type="checkbox" bind:checked={rules} aria-invalid={fe['reg-rules'] ? 'true' : undefined} aria-describedby={fe['reg-rules'] ? 'reg-rules-error' : undefined} />
        <label for="reg-rules">{t('form.acceptRules', { version: rulesVersion })} — <a href="/rules/">read the rules</a></label>
      </div>
      {#if fe['reg-rules']}<p class="field-error" id="reg-rules-error">{fe['reg-rules']}</p>{/if}
    </div>
    <Captcha bind:this={captchaRef} bind:value={captcha} error={fe.captcha} />
    <p class="meta">{t('register.armoryNote')}</p>
    <div class="btn-row">
      <button class="btn btn--primary" type="submit" disabled={busy} aria-busy={busy}>{#if busy}<span class="spinner" aria-hidden="true"></span>{/if}{t('register.submit')}</button>
    </div>
  </form>
{/if}
