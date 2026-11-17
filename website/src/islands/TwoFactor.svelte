<script lang="ts">
  // Two-factor authentication (TOTP, RFC 6238) on the security page: status, setup with key + QR, one-time recovery codes, turn off.
  import { onMount, tick } from 'svelte';
  import { formatDate, t } from '../i18n/index.ts';
  import { ts } from '../i18n/security.ts';
  import { ApiError, errorText, request } from './api.ts';
  import Field from './Field.svelte';
  import ErrorSummary from './ErrorSummary.svelte';
  import { qrMatrix, qrPath } from './qr.ts';
  import { toast } from './toast.ts';
  import { normaliseOtp, normaliseRecovery, otpError, recoveryError } from './otp.ts';

  interface Status { enabled: boolean; enabledAt: string | null; pending: boolean; recoveryCodesLeft: number }
  interface Setup { secret: string; otpauthUri: string; issuer: string; account: string; digits: number; period: number; algorithm: string }

  let status = $state<Status | null>(null);
  let loadError = $state('');
  let setup = $state<Setup | null>(null);
  let codes = $state<string[] | null>(null);
  let busy = $state(false);

  let code = $state('');
  let cfErr = $state<Record<string, string | null>>({});
  let cfErrors = $state<Array<{ id?: string; message: string }>>([]);
  let cfFocus = $state(0);

  let offPassword = $state('');
  let offCode = $state('');
  let offRecovery = $state('');
  let useRecovery = $state(false);
  let offErr = $state<Record<string, string | null>>({});
  let offErrors = $state<Array<{ id?: string; message: string }>>([]);
  let offFocus = $state(0);

  const qr = $derived.by(() => {
    if (!setup) return null;
    try { const m = qrMatrix(setup.otpauthUri); return { size: m.length + 8, path: qrPath(m) }; } catch { return null; }
  });
  const groupedSecret = $derived(setup ? setup.secret.replace(/(.{4})/g, '$1 ').trim() : '');

  async function load() {
    try { status = await request<Status>('GET', '/account/2fa'); loadError = ''; } catch (e) { loadError = errorText(e); }
  }
  onMount(load);

  async function copy(text: string) {
    try { await navigator.clipboard.writeText(text); toast('success', ts('security.copied')); }
    catch { toast('error', ts('security.copyFailed')); }
  }

  async function start() {
    busy = true;
    try {
      setup = await request<Setup>('POST', '/account/2fa/setup', {});
      code = ''; cfErr = {}; cfErrors = [];
      await tick();
      document.getElementById('tfa-step1')?.focus();
    } catch (e) {
      toast('error', errorText(e));
      if (e instanceof ApiError && e.code === '2fa_enabled') await load();
    } finally { busy = false; }
  }

  async function confirm(e: SubmitEvent) {
    e.preventDefault();
    cfErr = { 'tfa-code': otpError(code) };
    cfErrors = Object.entries(cfErr).filter(([, m]) => m).map(([id, message]) => ({ id, message: message! }));
    if (cfErrors.length) { cfFocus++; return; }
    busy = true;
    try {
      const r = await request<{ enabled: boolean; enabledAt: string; recoveryCodes: string[] }>('POST', '/account/2fa/confirm', { code: normaliseOtp(code) });
      codes = r.recoveryCodes;
      setup = null;
      code = '';
      status = { enabled: true, enabledAt: r.enabledAt, pending: false, recoveryCodesLeft: r.recoveryCodes.length };
      await tick();
      document.getElementById('tfa-codes-h')?.focus();
    } catch (err) {
      const onField = err instanceof ApiError && err.field === 'code';
      if (onField) cfErr = { 'tfa-code': ts('login.otpInvalid') };
      cfErrors = [{ id: onField ? 'tfa-code' : undefined, message: onField ? ts('login.otpInvalid') : errorText(err) }];
      cfFocus++;
      if (err instanceof ApiError && err.code === '2fa_not_pending') { setup = null; await load(); }
    } finally { busy = false; }
  }

  async function disable(e: SubmitEvent) {
    e.preventDefault();
    offErr = {
      'tfa-off-password': offPassword ? null : t('form.required'),
      ...(useRecovery ? { 'tfa-off-recovery': recoveryError(offRecovery) } : { 'tfa-off-code': otpError(offCode) }),
    };
    offErrors = Object.entries(offErr).filter(([, m]) => m).map(([id, message]) => ({ id, message: message! }));
    if (offErrors.length) { offFocus++; return; }
    busy = true;
    try {
      await request('POST', '/account/2fa/disable', { password: offPassword, ...(useRecovery ? { recoveryCode: normaliseRecovery(offRecovery) } : { code: normaliseOtp(offCode) }) });
      offPassword = offCode = offRecovery = '';
      useRecovery = false;
      codes = null;
      toast('success', ts('security.tfaDisabled'));
      await load();
    } catch (err) {
      const f = err instanceof ApiError ? err.field : undefined;
      const id = f === 'password' ? 'tfa-off-password' : f === 'code' ? 'tfa-off-code' : f === 'recoveryCode' ? 'tfa-off-recovery' : undefined;
      const message = f === 'code' ? ts('login.otpInvalid') : f === 'recoveryCode' ? ts('login.recoveryInvalid') : errorText(err);
      if (id) offErr = { ...offErr, [id]: message };
      offErrors = [{ id, message }];
      offFocus++;
      if (err instanceof ApiError && err.code === '2fa_not_enabled') await load();
    } finally { busy = false; }
  }

  function toggleRecovery() {
    useRecovery = !useRecovery;
    offErr = {}; offErrors = [];
    tick().then(() => document.getElementById(useRecovery ? 'tfa-off-recovery' : 'tfa-off-code')?.focus());
  }
</script>

<section aria-labelledby="tfa-h" data-testid="two-factor">
  <h2 id="tfa-h">{ts('security.tfa')}</h2>
  <p class="muted">{ts('security.tfaNote')}</p>
  {#if loadError}<div class="notice notice--err"><p>{loadError}</p></div>
  {:else if !status}<p>{t('form.working')}</p>
  {:else}
    <p class="tfa-status" data-testid="tfa-status" data-enabled={status.enabled}>
      <span class="tfa-badge" class:tfa-badge--on={status.enabled}>{status.enabled ? ts('security.tfaStateOn') : ts('security.tfaStateOff')}</span>
      {status.enabled && status.enabledAt ? ts('security.tfaOn', { date: formatDate(status.enabledAt) }) : status.enabled ? ts('security.tfaEnabled') : ts('security.tfaOff')}
    </p>

    {#if codes}
      <div class="notice notice--warn tfa-codes" data-testid="recovery-codes">
        <h3 id="tfa-codes-h" tabindex="-1">{ts('security.tfaCodesTitle')}</h3>
        <p>{ts('security.tfaCodesWarn')}</p>
        <ol class="tfa-codes__list mono">{#each codes as c}<li>{c}</li>{/each}</ol>
        <div class="btn-row">
          <button class="btn btn--small btn--secondary" type="button" onclick={() => copy(codes!.join('\n'))}>{ts('security.copyCodes')}</button>
          <button class="btn btn--small btn--secondary" type="button" onclick={() => (codes = null)}>{ts('security.tfaCodesDone')}</button>
        </div>
      </div>
    {/if}

    {#if !status.enabled}
      {#if setup}
        <div class="tfa-setup">
          <h3 id="tfa-step1" tabindex="-1">{ts('security.tfaStep1')}</h3>
          <p>{ts('security.tfaScan')}</p>
          {#if qr}
            <svg class="tfa-qr" viewBox={`0 0 ${qr.size} ${qr.size}`} role="img" aria-label={ts('security.tfaQrAlt')} data-testid="tfa-qr" shape-rendering="crispEdges">
              <rect width={qr.size} height={qr.size} fill="#fff" /><path d={qr.path} fill="#000" />
            </svg>
          {/if}
          <div class="field">
            <span class="label" id="tfa-key-l">{ts('security.tfaKey')}</span>
            <p class="hint">{ts('security.tfaKeyHint')}</p>
            <div class="tfa-copy">
              <code class="tfa-key" data-testid="tfa-secret">{groupedSecret}</code>
              <button class="btn btn--small btn--secondary" type="button" onclick={() => copy(setup!.secret)} aria-describedby="tfa-key-l">{ts('security.copy')}</button>
            </div>
          </div>
          <div class="field">
            <span class="label" id="tfa-link-l">{ts('security.tfaLink')}</span>
            <div class="tfa-copy">
              <a class="tfa-link mono" href={setup.otpauthUri} aria-describedby="tfa-link-l" data-testid="tfa-uri">{setup.otpauthUri}</a>
              <button class="btn btn--small btn--secondary" type="button" onclick={() => copy(setup!.otpauthUri)} aria-describedby="tfa-link-l">{ts('security.copy')}</button>
            </div>
          </div>
          <h3>{ts('security.tfaStep2')}</h3>
          <form class="form" novalidate onsubmit={confirm} aria-busy={busy}>
            <ErrorSummary errors={cfErrors} focusKey={cfFocus} />
            <Field id="tfa-code" label={ts('form.otp')} hint={ts('form.otpHint')} bind:value={code} autocomplete="one-time-code" inputmode="numeric" maxlength={7} error={cfErr['tfa-code']} />
            <div class="btn-row">
              <button class="btn btn--primary" type="submit" disabled={busy}>{ts('security.tfaConfirm')}</button>
              <button class="btn btn--tertiary" type="button" onclick={() => (setup = null)}>{ts('security.tfaCancel')}</button>
            </div>
          </form>
        </div>
      {:else}
        {#if status.pending}<p class="notice">{ts('security.tfaPending')}</p>{/if}
        <div class="btn-row"><button class="btn btn--secondary" type="button" onclick={start} disabled={busy}>{status.pending ? ts('security.tfaRestart') : ts('security.tfaEnable')}</button></div>
      {/if}
    {:else}
      <p class={status.recoveryCodesLeft <= 3 ? 'notice notice--warn' : 'muted'} data-testid="tfa-codes-left">
        {status.recoveryCodesLeft <= 3 ? ts('security.tfaCodesLow', { count: status.recoveryCodesLeft }) : ts('security.tfaCodesLeft', { count: status.recoveryCodesLeft })}
      </p>
      <h3>{ts('security.tfaDisable')}</h3>
      <p class="muted">{ts('security.tfaDisableNote')}</p>
      <form class="form" novalidate onsubmit={disable} aria-busy={busy}>
        <ErrorSummary errors={offErrors} focusKey={offFocus} />
        <Field id="tfa-off-password" label={t('form.password')} type="password" bind:value={offPassword} autocomplete="current-password" reveal error={offErr['tfa-off-password']} />
        {#if useRecovery}
          <Field id="tfa-off-recovery" label={ts('form.recoveryCode')} hint={ts('form.recoveryCodeHint')} bind:value={offRecovery} autocomplete="off" maxlength={12} error={offErr['tfa-off-recovery']} />
        {:else}
          <Field id="tfa-off-code" label={ts('form.otp')} hint={ts('form.otpHint')} bind:value={offCode} autocomplete="one-time-code" inputmode="numeric" maxlength={7} error={offErr['tfa-off-code']} />
        {/if}
        <button class="btn btn--tertiary tfa-toggle" type="button" onclick={toggleRecovery}>{useRecovery ? ts('form.useOtp') : ts('form.useRecovery')}</button>
        <div class="btn-row"><button class="btn btn--danger" type="submit" disabled={busy}>{ts('security.tfaDisable')}</button></div>
      </form>
    {/if}
  {/if}
</section>

<style>
  .tfa-status { display: flex; flex-wrap: wrap; align-items: center; gap: var(--bb-space-3); }
  .tfa-badge { display: inline-block; padding: 2px 10px; border-radius: 999px; border: 1px solid var(--bb-surface-border); font: 600 13px var(--bb-font-ui); color: var(--bb-surface-muted); }
  .tfa-badge--on { border-color: var(--bb-surface-ok); color: var(--bb-surface-ok); }
  .tfa-setup { display: grid; gap: var(--bb-space-4); margin-top: var(--bb-space-4); }
  .tfa-setup h3, .tfa-codes h3 { margin: 0; }
  .tfa-qr { width: 200px; height: 200px; border-radius: var(--bb-radius-sm); }
  .tfa-copy { display: flex; flex-wrap: wrap; align-items: center; gap: var(--bb-space-3); }
  .tfa-key { font-size: 1.1em; letter-spacing: .08em; overflow-wrap: anywhere; }
  .tfa-link { overflow-wrap: anywhere; min-width: 0; flex: 1 1 16rem; }
  .tfa-codes { margin: var(--bb-space-4) 0; }
  .tfa-codes__list { display: grid; grid-template-columns: repeat(auto-fill, minmax(9rem, 1fr)); gap: 4px var(--bb-space-6); padding-left: 1.5em; font-size: 1.05em; }
  .tfa-toggle { justify-self: start; }
</style>
