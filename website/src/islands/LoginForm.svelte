<script lang="ts">
  // Log in (WEBSITE §5.3/§5.5, P20 redesign): account name + password (show/hide), "remember my account name" (this
  // device only, localStorage; the session length itself is the server's), clear states: working, wrong credentials,
  // spam check after repeated failures, lockout with the server's Retry-After counted down on the button. Two-factor:
  // on otp_required the account name and password are kept and a code (or recovery code) step is shown.
  import { onMount, tick } from 'svelte';
  import { t } from '../i18n/index.ts';
  import { ts } from '../i18n/security.ts';
  import { ApiError, errorText, request, setCsrf } from './api.ts';
  import Field from './Field.svelte';
  import Captcha from './Captcha.svelte';
  import ErrorSummary from './ErrorSummary.svelte';
  import { normaliseAccount } from './validate.ts';
  import { normaliseOtp, normaliseRecovery, otpError, recoveryError } from './otp.ts';

  const REMEMBER = 'bb:login-name';
  let account = $state('');
  let password = $state('');
  let remember = $state(false);
  let needOtp = $state(false);
  let useRecovery = $state(false);
  let otp = $state('');
  let recovery = $state('');
  let captcha = $state<string | null>(null);
  let needCaptcha = $state(false);
  let busy = $state(false);
  let errors = $state<Array<{ id?: string; message: string }>>([]);
  let fieldErr = $state<Record<string, string | null>>({});
  let focusKey = $state(0);
  let captchaRef: { reset: () => void } | undefined = $state();
  let lockUntil = $state(0);
  let now = $state(Date.now());
  const lockLeft = $derived(Math.max(0, Math.ceil((lockUntil - now) / 1000)));

  onMount(() => {
    try {
      const n = localStorage.getItem(REMEMBER);
      if (n) { account = n; remember = true; document.getElementById('login-password')?.focus(); }
    } catch { /* storage blocked */ }
    const id = setInterval(() => { if (lockUntil) now = Date.now(); }, 1000);
    return () => clearInterval(id);
  });

  function nextUrl(): string {
    const n = new URLSearchParams(location.search).get('next') ?? '/account/';
    return n.startsWith('/') && !n.startsWith('//') ? n : '/account/';
  }

  function secondFactor() {
    if (!needOtp) return {};
    return useRecovery ? { recoveryCode: normaliseRecovery(recovery) } : { otp: normaliseOtp(otp) };
  }

  function toggleRecovery() {
    useRecovery = !useRecovery;
    otp = recovery = '';
    fieldErr = {}; errors = [];
    tick().then(() => document.getElementById(useRecovery ? 'login-recovery' : 'login-otp')?.focus());
  }

  function back() {
    needOtp = useRecovery = false;
    otp = recovery = password = '';
    fieldErr = {}; errors = [];
    tick().then(() => document.getElementById('login-password')?.focus());
  }

  async function submit(e: SubmitEvent) {
    e.preventDefault();
    if (lockLeft > 0) return;
    fieldErr = {
      'login-account': account.trim() ? null : t('form.required'),
      'login-password': password ? null : t('form.required'),
      ...(needOtp ? (useRecovery ? { 'login-recovery': recoveryError(recovery) } : { 'login-otp': otpError(otp) }) : {}),
      captcha: needCaptcha && !captcha ? t('error.captcha_required') : null,
    };
    errors = Object.entries(fieldErr).filter(([, m]) => m).map(([id, m]) => ({ id, message: m! }));
    if (errors.length) { focusKey++; return; }
    busy = true;
    try {
      const r = await request<{ csrfToken: string; rulesAccepted: boolean }>('POST', '/auth/web/login', { account: normaliseAccount(account), password, ...(captcha ? { captcha } : {}), ...secondFactor() });
      setCsrf(r.csrfToken);
      password = otp = recovery = '';
      try {
        localStorage.setItem('bb:signed-in', '1');
        if (remember) localStorage.setItem(REMEMBER, normaliseAccount(account)); else localStorage.removeItem(REMEMBER);
      } catch { /* storage blocked: nav just shows Log in */ }
      location.assign(r.rulesAccepted ? nextUrl() : '/account/');
    } catch (err) {
      if (err instanceof ApiError && (err.code === 'captcha_required' || err.code === 'captcha_failed')) needCaptcha = true;
      if (err instanceof ApiError && err.code === 'rate_limited') { now = Date.now(); lockUntil = now + (err.retryAfter ?? 60) * 1000; }
      captcha = null;
      captchaRef?.reset();
      if (err instanceof ApiError && err.code === 'otp_required') {
        if (!err.field) {
          needOtp = true;
          errors = [];
          await tick();
          document.getElementById(useRecovery ? 'login-recovery' : 'login-otp')?.focus();
          return;
        }
        const id = err.field === 'recoveryCode' ? 'login-recovery' : 'login-otp';
        const message = err.field === 'recoveryCode' ? ts('login.recoveryInvalid') : ts('login.otpInvalid');
        otp = recovery = '';
        fieldErr = { [id]: message };
        errors = [{ id, message }];
        focusKey++;
        return;
      }
      errors = [{ message: errorText(err) }];
      focusKey++;
    } finally {
      busy = false;
    }
  }
</script>

<form class="form login" novalidate onsubmit={submit} aria-busy={busy}>
  <ErrorSummary {errors} {focusKey} />
  {#if needOtp}
    <div class="login__otp" data-testid="login-otp-step">
      <h2 class="login__otp-h">{ts('login.otpTitle')}</h2>
      <p class="notice" role="status">{useRecovery ? ts('login.recoveryRequired') : ts('login.otpRequired')}</p>
      <p class="login__as">{ts('login.signingInAs', { account: normaliseAccount(account) })} <button class="btn btn--tertiary btn--small" type="button" onclick={back}>{ts('login.back')}</button></p>
    </div>
    {#if useRecovery}
      <Field id="login-recovery" label={ts('form.recoveryCode')} hint={ts('form.recoveryCodeHint')} bind:value={recovery} autocomplete="off" maxlength={12} error={fieldErr['login-recovery']} />
    {:else}
      <Field id="login-otp" label={ts('form.otp')} hint={ts('form.otpHint')} bind:value={otp} autocomplete="one-time-code" inputmode="numeric" maxlength={7} error={fieldErr['login-otp']} />
    {/if}
    <button class="btn btn--tertiary btn--small login__toggle" type="button" onclick={toggleRecovery}>{useRecovery ? ts('form.useOtp') : ts('form.useRecovery')}</button>
  {:else}
    <Field id="login-account" label={t('form.account')} bind:value={account} autocomplete="username" error={fieldErr['login-account']} maxlength={17} />
    <Field id="login-password" label={t('form.password')} type="password" bind:value={password} autocomplete="current-password" reveal error={fieldErr['login-password']} hint={t('login.passwordHint')} />
    <div class="login__row">
      <label class="check" title="Fills in your login on this device next time"><input type="checkbox" bind:checked={remember} aria-describedby="login-remember-hint" />Remember me</label>
      <span class="visually-hidden" id="login-remember-hint">Fills in your login on this device next time; you still type the password.</span>
      <a href="/account/forgot/">{t('login.forgot')}</a>
    </div>
  {/if}
  {#if needCaptcha}
    <p class="notice notice--warn">{t('login.captchaRequired')}</p>
    <Captcha bind:this={captchaRef} bind:value={captcha} error={fieldErr.captcha} />
  {/if}
  <button class="btn btn--primary" type="submit" disabled={busy || lockLeft > 0} aria-busy={busy} aria-describedby={lockLeft > 0 ? 'login-lock' : undefined}>{#if busy}<span class="spinner" aria-hidden="true"></span>{/if}{t('login.submit')}</button>
  {#if lockLeft > 0}<p class="login__lock" id="login-lock" role="status">Locked for now: you can try again in {Math.floor(lockLeft / 60)}:{String(lockLeft % 60).padStart(2, '0')}.</p>{/if}
</form>

<style>
  .login__row { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 16px; font-size: 14.5px; }
  .login__row .check { margin: 0; color: var(--bb-surface-text); }
  .login__otp { display: grid; gap: var(--bb-space-3); }
  .login__otp-h { margin: 0; font-size: var(--bb-size-h3); }
  .login__otp .notice, .login__as { margin: 0; }
  .login__as { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 8px; color: var(--bb-surface-text); }
  .login__toggle { justify-self: start; }
  .login__lock { margin: -6px 0 0; color: var(--bb-surface-warn); font: 600 14px var(--bb-font-ui); text-align: center; }
</style>
