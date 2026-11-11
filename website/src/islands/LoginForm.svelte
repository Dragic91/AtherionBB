<script lang="ts">
  import { t } from '../i18n/index.ts';
  import { ApiError, errorText, request, setCsrf } from './api.ts';
  import Field from './Field.svelte';
  import Captcha from './Captcha.svelte';
  import ErrorSummary from './ErrorSummary.svelte';
  import { normaliseAccount } from './validate.ts';

  let account = $state('');
  let password = $state('');
  let captcha = $state<string | null>(null);
  let needCaptcha = $state(false);
  let busy = $state(false);
  let errors = $state<Array<{ id?: string; message: string }>>([]);
  let fieldErr = $state<Record<string, string | null>>({});
  let focusKey = $state(0);
  let captchaRef: { reset: () => void } | undefined = $state();

  function nextUrl(): string {
    const n = new URLSearchParams(location.search).get('next') ?? '/account/';
    return n.startsWith('/') && !n.startsWith('//') ? n : '/account/';
  }

  async function submit(e: SubmitEvent) {
    e.preventDefault();
    fieldErr = {
      'login-account': account.trim() ? null : t('form.required'),
      'login-password': password ? null : t('form.required'),
      captcha: needCaptcha && !captcha ? t('error.captcha_required') : null,
    };
    errors = Object.entries(fieldErr).filter(([, m]) => m).map(([id, m]) => ({ id, message: m! }));
    if (errors.length) { focusKey++; return; }
    busy = true;
    try {
      const r = await request<{ csrfToken: string; rulesAccepted: boolean }>('POST', '/auth/web/login', { account: normaliseAccount(account), password, ...(captcha ? { captcha } : {}) });
      setCsrf(r.csrfToken);
      password = '';
      try { localStorage.setItem('bb:signed-in', '1'); } catch { /* storage blocked: nav just shows Log in */ }
      location.assign(r.rulesAccepted ? nextUrl() : '/account/');
    } catch (err) {
      if (err instanceof ApiError && (err.code === 'captcha_required' || err.code === 'captcha_failed')) needCaptcha = true;
      captcha = null;
      captchaRef?.reset();
      errors = [{ message: errorText(err) }];
      focusKey++;
    } finally {
      busy = false;
    }
  }
</script>

<form class="form" novalidate onsubmit={submit}>
  <ErrorSummary {errors} {focusKey} />
  <Field id="login-account" label={t('form.account')} bind:value={account} autocomplete="username" error={fieldErr['login-account']} maxlength={17} />
  <Field id="login-password" label={t('form.password')} type="password" bind:value={password} autocomplete="current-password" reveal error={fieldErr['login-password']} hint={t('login.passwordHint')} />
  {#if needCaptcha}
    <p class="notice notice--warn">{t('login.captchaRequired')}</p>
    <Captcha bind:this={captchaRef} bind:value={captcha} error={fieldErr.captcha} />
  {/if}
  <div class="btn-row">
    <button class="btn btn--primary" type="submit" disabled={busy} aria-busy={busy}>{#if busy}<span class="spinner" aria-hidden="true"></span>{/if}{t('login.submit')}</button>
    <a href="/account/forgot/">{t('login.forgot')}</a>
  </div>
</form>
