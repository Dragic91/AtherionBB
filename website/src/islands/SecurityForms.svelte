<script lang="ts">
  import { onMount } from 'svelte';
  import { t } from '../i18n/index.ts';
  import { ApiError, errorText, readFragmentToken, request, requireSession } from './api.ts';
  import Field from './Field.svelte';
  import TwoFactor from './TwoFactor.svelte';
  import ErrorSummary from './ErrorSummary.svelte';
  import { toast } from './toast.ts';
  import { confirmError, emailError, passwordError } from './validate.ts';

  let ready = $state(false);
  let account = $state('');
  let current = $state('');
  let next = $state('');
  let confirm = $state('');
  let pwErr = $state<Record<string, string | null>>({});
  let pwErrors = $state<Array<{ id?: string; message: string }>>([]);
  let pwFocus = $state(0);
  let pwDone = $state(false);

  let emPassword = $state('');
  let newEmail = $state('');
  let emErr = $state<Record<string, string | null>>({});
  let emErrors = $state<Array<{ id?: string; message: string }>>([]);
  let emFocus = $state(0);
  let emDone = $state(false);

  onMount(async () => {
    const s = await requireSession();
    if (!s) return;
    account = s.account.name;
    const emailToken = readFragmentToken('e');
    if (emailToken) {
      try { await request('POST', '/account/email/confirm', { token: emailToken }); toast('success', 'Email confirmed.'); }
      catch (e) { toast('error', errorText(e)); }
    }
    ready = true;
  });

  async function changePassword(e: SubmitEvent) {
    e.preventDefault();
    pwErr = { 'sec-current': current ? null : t('form.required'), 'sec-new': passwordError(next, account), 'sec-confirm': confirmError(next, confirm) };
    pwErrors = Object.entries(pwErr).filter(([, m]) => m).map(([id, message]) => ({ id, message: message! }));
    if (pwErrors.length) { pwFocus++; return; }
    try {
      await request('POST', '/account/password/change', { currentPassword: current, newPassword: next });
      current = next = confirm = '';
      pwDone = true;
      toast('success', t('security.passwordChanged'));
    } catch (err) {
      if (err instanceof ApiError && err.field === 'currentPassword') pwErr = { ...pwErr, 'sec-current': errorText(err) };
      pwErrors = [{ id: err instanceof ApiError && err.field === 'currentPassword' ? 'sec-current' : undefined, message: errorText(err) }];
      pwFocus++;
    }
  }

  async function changeEmail(e: SubmitEvent) {
    e.preventDefault();
    emErr = { 'sec-em-password': emPassword ? null : t('form.required'), 'sec-em-new': emailError(newEmail) };
    emErrors = Object.entries(emErr).filter(([, m]) => m).map(([id, message]) => ({ id, message: message! }));
    if (emErrors.length) { emFocus++; return; }
    try {
      await request('POST', '/account/email/change', { password: emPassword, newEmail: newEmail.trim() });
      emPassword = '';
      emDone = true;
    } catch (err) {
      emErrors = [{ message: errorText(err) }];
      emFocus++;
    }
  }
</script>

{#if !ready}<p>{t('form.working')}</p>{:else}
  <section aria-labelledby="pw-h" class="sec-block">
    <h2 id="pw-h">{t('security.changePassword')}</h2>
    <p class="muted">{t('security.changePasswordNote')}</p>
    {#if pwDone}<div class="notice notice--ok" role="status" data-testid="password-changed"><p>{t('security.passwordChanged')}</p></div>{/if}
    <form class="form" novalidate onsubmit={changePassword}>
      <ErrorSummary errors={pwErrors} focusKey={pwFocus} />
      <Field id="sec-current" label={t('form.currentPassword')} type="password" bind:value={current} autocomplete="current-password" reveal error={pwErr['sec-current']} />
      <Field id="sec-new" label={t('form.newPassword')} hint={t('form.passwordHint')} type="password" bind:value={next} autocomplete="new-password" reveal maxlength={16} error={pwErr['sec-new']} />
      <Field id="sec-confirm" label={t('form.passwordConfirm')} type="password" bind:value={confirm} autocomplete="new-password" reveal maxlength={16} error={pwErr['sec-confirm']} />
      <div class="btn-row"><button class="btn btn--primary" type="submit">{t('security.changePassword')}</button></div>
    </form>
  </section>
  <div class="sec-block"><TwoFactor /></div>
  <section aria-labelledby="em-h" class="sec-block">
    <h2 id="em-h">{t('security.changeEmail')}</h2>
    {#if emDone}<div class="notice notice--ok" role="status"><p>{t('security.emailSent')}</p></div>{/if}
    <form class="form" novalidate onsubmit={changeEmail}>
      <ErrorSummary errors={emErrors} focusKey={emFocus} />
      <Field id="sec-em-new" label={t('form.newEmail')} type="email" bind:value={newEmail} autocomplete="email" error={emErr['sec-em-new']} />
      <Field id="sec-em-password" label={t('form.password')} type="password" bind:value={emPassword} autocomplete="current-password" reveal error={emErr['sec-em-password']} />
      <div class="btn-row"><button class="btn btn--secondary" type="submit">{t('security.changeEmail')}</button></div>
    </form>
  </section>
{/if}

<style>
  .sec-block + .sec-block { margin-top: var(--bb-space-12); }
</style>
