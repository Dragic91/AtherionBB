<script lang="ts">
  import { onMount } from 'svelte';
  import { t } from '../i18n/index.ts';
  import { errorText, readFragmentToken, request } from './api.ts';
  interface Props { publicMode: boolean }
  let { publicMode }: Props = $props();
  let state = $state<'working' | 'done' | 'error' | 'missing'>('working');
  let name = $state('');
  let message = $state('');

  onMount(async () => {
    const token = readFragmentToken('t');
    if (!token) { state = 'missing'; return; }
    try {
      const r = await request<{ account: { name: string } }>('POST', '/account/verify-email', { token });
      name = r.account.name;
      state = 'done';
    } catch (e) {
      message = errorText(e);
      state = 'error';
    }
  });
</script>

<div role="status" aria-live="polite">
  {#if state === 'working'}<p>{t('verify.working')}</p>
  {:else if state === 'missing'}<div class="notice notice--warn"><p>{t('verify.missing')}</p></div>
  {:else if state === 'error'}<div class="notice notice--err"><p>{message}</p></div>
  {:else}
    <div class="notice notice--ok" data-testid="verify-done">
      <p>{t('verify.done', { name })}</p>
      <p class="btn-row"><a class="btn btn--primary" href="/account/login/">{t('nav.login')}</a> <a href={publicMode ? '/download/' : '/connect/'}>{publicMode ? t('nav.download') : t('nav.connect')}</a></p>
    </div>
  {/if}
</div>
