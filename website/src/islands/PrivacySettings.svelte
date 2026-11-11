<script lang="ts">
  import { onMount } from 'svelte';
  import { formatDate, t } from '../i18n/index.ts';
  import { API, ApiError, errorText, request, requireSession } from './api.ts';
  import Field from './Field.svelte';
  import ErrorSummary from './ErrorSummary.svelte';
  import { toast } from './toast.ts';

  let ready = $state(false);
  let account = $state('');
  let visibility = $state<'public' | 'hidden'>('public');
  let hidden = $state<number[]>([]);
  let chars = $state<Array<{ name: string; guid: number }>>([]);
  let deleteAfter = $state<string | null>(null);
  let delPassword = $state('');
  let delName = $state('');
  let delErr = $state<Record<string, string | null>>({});
  let delErrors = $state<Array<{ id?: string; message: string }>>([]);
  let delFocus = $state(0);

  onMount(async () => {
    const s = await requireSession();
    if (!s) return;
    account = s.account.name;
    try {
      const p = await request<{ armoryVisibility: 'public' | 'hidden'; hiddenCharacters: number[] }>('GET', '/account/privacy');
      visibility = p.armoryVisibility;
      hidden = p.hiddenCharacters;
      chars = await request('GET', '/account/characters');
      deleteAfter = (await request<{ deleteAfter?: string | null }>('GET', '/account')).deleteAfter ?? null;
      ready = true;
    } catch (e) { toast('error', errorText(e)); }
  });

  async function save(e: SubmitEvent) {
    e.preventDefault();
    try {
      await request('PATCH', '/account/privacy', { armoryVisibility: visibility, hiddenCharacters: hidden });
      toast('success', t('privacy.saved'));
    } catch (err) { toast('error', errorText(err)); }
  }
  function toggle(guid: number, on: boolean) { hidden = on ? [...new Set([...hidden, guid])] : hidden.filter((g) => g !== guid); }

  async function del(e: SubmitEvent) {
    e.preventDefault();
    delErr = { 'del-password': delPassword ? null : t('form.required'), 'del-name': delName.trim().toUpperCase() === account ? null : t('validate.confirmName') };
    delErrors = Object.entries(delErr).filter(([, m]) => m).map(([id, message]) => ({ id, message: message! }));
    if (delErrors.length) { delFocus++; return; }
    try {
      const r = await request<{ deleteAfter: string }>('POST', '/account/delete', { password: delPassword, confirmName: delName.trim().toUpperCase() });
      deleteAfter = r.deleteAfter;
      delPassword = delName = '';
    } catch (err) {
      delErrors = [{ id: err instanceof ApiError && err.field === 'password' ? 'del-password' : undefined, message: errorText(err) }];
      delFocus++;
    }
  }
  async function cancelDelete() {
    try { await request('POST', '/account/delete/cancel'); deleteAfter = null; toast('success', t('privacy.deleteCancelled')); }
    catch (err) { toast('error', errorText(err)); }
  }
</script>

{#if !ready}<p>{t('form.working')}</p>{:else}
  <section aria-labelledby="armory-h">
    <h2 id="armory-h">{t('privacy.armory')}</h2>
    <form class="form" onsubmit={save}>
      <fieldset class="fieldset">
        <legend class="visually-hidden">{t('privacy.armory')}</legend>
        <div class="check"><input type="radio" id="vis-public" name="vis" value="public" bind:group={visibility} /><label for="vis-public">{t('privacy.public')}</label></div>
        <div class="check"><input type="radio" id="vis-hidden" name="vis" value="hidden" bind:group={visibility} /><label for="vis-hidden">{t('privacy.hidden')}</label></div>
      </fieldset>
      {#if chars.length}
        <fieldset class="fieldset">
          <legend>{t('account.characters')}</legend>
          {#each chars as c (c.guid)}
            <div class="check"><input type="checkbox" id={`hide-${c.guid}`} checked={hidden.includes(c.guid)} onchange={(e) => toggle(c.guid, e.currentTarget.checked)} /><label for={`hide-${c.guid}`}>{t('privacy.hideCharacter', { name: c.name })}</label></div>
          {/each}
        </fieldset>
      {/if}
      <div class="btn-row"><button class="btn btn--primary" type="submit">Save</button></div>
    </form>
  </section>

  <section aria-labelledby="export-h" class="p-block">
    <h2 id="export-h">{t('privacy.export')}</h2>
    <p class="muted">{t('privacy.exportNote')}</p>
    <a class="btn btn--secondary" href={`${API}/account/export`} download>{t('privacy.export')}</a>
  </section>

  <section aria-labelledby="del-h" class="p-block">
    <h2 id="del-h">{t('privacy.delete')}</h2>
    <p class="muted">{t('privacy.deleteNote')}</p>
    {#if deleteAfter}
      <div class="notice notice--warn" data-testid="delete-scheduled"><p>{t('privacy.deleteScheduled', { date: formatDate(deleteAfter) })}</p><button class="btn btn--secondary btn--small" type="button" onclick={cancelDelete}>{t('privacy.deleteCancel')}</button></div>
    {:else}
      <form class="form" novalidate onsubmit={del}>
        <ErrorSummary errors={delErrors} focusKey={delFocus} />
        <Field id="del-password" label={t('form.password')} type="password" bind:value={delPassword} autocomplete="current-password" reveal error={delErr['del-password']} />
        <Field id="del-name" label={t('form.confirmName')} bind:value={delName} autocomplete="off" error={delErr['del-name']} />
        <div class="btn-row"><button class="btn btn--danger" type="submit">{t('privacy.delete')}</button></div>
      </form>
    {/if}
  </section>
{/if}

<style>
  .fieldset { border: 1px solid var(--bb-surface-border); border-radius: var(--bb-radius-md); padding: var(--bb-space-4); display: grid; gap: var(--bb-space-2); margin: 0; }
  .fieldset legend { padding: 0 var(--bb-space-2); font-weight: 600; color: var(--bb-surface-text-2); }
  .p-block { margin-top: var(--bb-space-12); }
</style>
