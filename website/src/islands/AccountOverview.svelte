<script lang="ts">
  import { CLASS_ICONS } from '../lib/class-icons.ts';
  // Account home (WEBSITE §5.3, P20 redesign): identity card (crest, account name, email + verified, member since),
  // stat tiles (characters, shop balance when the shop is open, last game login, rules), characters as class-coloured
  // cards (class crests in builds with client art) and quick links. Suspension / outdated rules / scheduled deletion
  // notices stay on top.
  import { onMount } from 'svelte';
  import { formatDate, t } from '../i18n/index.ts';
  import { errorText, request, requireSession } from './api.ts';
  import { toast } from './toast.ts';
  import SIcon from './shop/SIcon.svelte';

  interface Account { id: number; name: string; email: string; emailVerified: boolean; createdAt: string; lastLogin: string | null; locked: boolean; banUntil?: string; rulesAcceptedVersion: string; currentRulesVersion?: string; armoryVisibility: string; deleteAfter?: string | null }
  interface Props { rulesVersion: string; crests?: Record<string, string | null>; emblem?: string | null }
  let { rulesVersion, crests = {}, emblem = null }: Props = $props();
  let acc = $state<Account | null>(null);
  let chars = $state<Array<{ name: string; level: number; race: string; class: string; online: boolean }>>([]);
  let dp = $state<number | null>(null);
  let error = $state('');

  async function load() {
    try {
      acc = await request<Account>('GET', '/account');
      chars = await request('GET', '/account/characters');
    } catch (e) { error = errorText(e); }
    try { dp = (await request<{ dp: number }>('GET', '/shop/wallet')).dp; } catch { dp = null; /* shop closed or not reachable: no tile */ }
  }
  onMount(async () => { if (await requireSession()) await load(); });

  async function acceptRules() {
    try { await request('POST', '/account/rules/accept', { version: rulesVersion }); toast('success', t('account.rules') + ': v' + rulesVersion); await load(); }
    catch (e) { toast('error', errorText(e)); }
  }
  const slug = (c: string) => c.toLowerCase().replace(/\s+/g, '-');
  const LINKS: Array<[string, string, string, 'cart' | 'lock' | 'shield' | 'user' | 'key']> = [
    ['/shop/', 'Shop', 'Cosmetics, convenience and services', 'cart'],
    ['/account/security/', t('account.security'), 'Password and email', 'lock'],
    ['/account/sessions/', t('account.sessions'), 'Signed-in browsers and launchers', 'key'],
    ['/account/privacy/', t('account.privacy'), 'Armory visibility and your data', 'shield'],
  ];
</script>

{#if error}<div class="notice notice--err"><p>{error}</p></div>
{:else if !acc}<div class="acc acc--ghost" aria-busy="true"><div class="acc__id"><p class="muted">{t('form.working')}</p></div></div>
{:else}
  {#if acc.locked || acc.banUntil}
    <div class="notice notice--err" role="alert" data-testid="suspended">
      <p>{acc.banUntil ? t('account.suspended', { date: formatDate(acc.banUntil) }) : t('account.suspendedPermanent')}</p>
    </div>
  {/if}
  {#if acc.rulesAcceptedVersion !== rulesVersion}
    <div class="notice notice--warn" data-testid="rules-outdated">
      <p>{t('account.rulesOutdated', { version: rulesVersion })} <a href="/rules/">{t('nav.rules')}</a></p>
      <button class="btn btn--primary btn--small" type="button" onclick={acceptRules}>{t('account.acceptRules', { version: rulesVersion })}</button>
    </div>
  {/if}
  {#if acc.deleteAfter}
    <div class="notice notice--warn"><p>{t('privacy.deleteScheduled', { date: formatDate(acc.deleteAfter) })} <a href="/account/privacy/">{t('privacy.deleteCancel')}</a></p></div>
  {/if}
  <div class="acc" data-testid="account-overview">
    <section class="acc__id" aria-labelledby="acc-name">
      <span class="acc__crest" aria-hidden="true">{#if emblem}<img src={emblem} alt="" width="88" height="88" />{:else}<SIcon name="user" size={40} stroke={1.5} />{/if}</span>
      <div class="acc__who">
        <p class="acc__eyebrow">{t('account.name')}</p>
        <h2 id="acc-name" class="acc__name">{acc.name}</h2>
        <p class="acc__mail">{acc.email}{#if acc.emailVerified} <span class="chip chip--ok">{t('account.emailVerified')}</span>{/if}</p>
      </div>
      <a class="btn btn--secondary acc__shop" href="/shop/">Visit the shop</a>
    </section>
    <dl class="acc__stats">
      <div><dt>{t('account.characters')}</dt><dd>{chars.length}</dd></div>
      {#if dp !== null}<div><dt>Donation Points</dt><dd><a href="/shop/points/">{dp.toLocaleString('en-US')} DP</a></dd></div>{/if}
      <div><dt>{t('account.lastLogin')}</dt><dd>{acc.lastLogin ? formatDate(acc.lastLogin) : '—'}</dd></div>
      <div><dt>{t('account.created')}</dt><dd>{formatDate(acc.createdAt)}</dd></div>
      <div><dt>{t('account.rules')}</dt><dd>v{acc.rulesAcceptedVersion}</dd></div>
      <div><dt>{t('privacy.armory')}</dt><dd class="cap">{acc.armoryVisibility}</dd></div>
    </dl>
    <section aria-labelledby="acc-chars">
      <h2 id="acc-chars" class="acc__h">{t('account.characters')}</h2>
      {#if chars.length === 0}<p class="muted">No characters on this account yet.</p>{:else}
        <ul class="acc__chars">
          {#each chars as c}
            <li class={`cls-${slug(c.class)}`}>
              <span class="acc__cc" aria-hidden="true">{#if crests[c.class]}<img src={crests[c.class]} alt="" width="44" height="44" />{:else if CLASS_ICONS[slug(c.class)]}<svg class="class-icon" viewBox="0 0 512 512" aria-hidden="true" focusable="false"><path fill="currentColor" d={CLASS_ICONS[slug(c.class)].d} /></svg>{/if}</span>
              <span class="acc__cn"><strong>{c.name}</strong><small>{t('armory.level')} {c.level} {c.race} {c.class}</small></span>
              {#if c.online}<span class="chip chip--ok">Online</span>{/if}
            </li>
          {/each}
        </ul>
      {/if}
    </section>
    <nav class="acc__links" aria-label="Account shortcuts">
      {#each LINKS as [href, label, sub, icon]}<a {href}><SIcon name={icon} size={20} /><span>{label}<small>{sub}</small></span></a>{/each}
    </nav>
  </div>
{/if}

<style>
  .acc { display: grid; gap: 28px; margin-top: 8px; }
  .acc__id { position: relative; display: flex; flex-wrap: wrap; align-items: center; gap: 20px 24px; padding: 28px; border-radius: 16px; overflow: hidden; background: radial-gradient(70% 140% at 0% 0%, rgb(248 183 0 / .14), transparent 60%), linear-gradient(120deg, #1b1a17, #121216 60%); box-shadow: 0 0 0 1px rgb(248 183 0 / .2), 0 24px 50px rgb(0 0 0 / .45); }
  .acc--ghost .acc__id { min-height: 148px; }
  .acc__crest { display: grid; place-items: center; width: 92px; height: 92px; flex: none; border-radius: 50%; background: radial-gradient(closest-side, rgb(248 183 0 / .22), rgb(10 10 14 / .9)); box-shadow: 0 0 0 2px rgb(248 183 0 / .5), 0 10px 30px rgb(0 0 0 / .5); color: var(--bb-brand-gold-300); }
  .acc__crest img { width: 76px; height: 76px; object-fit: contain; filter: drop-shadow(0 4px 10px rgb(0 0 0 / .6)); }
  .acc__who { flex: 1; min-width: 220px; display: grid; gap: 4px; }
  .acc__eyebrow { margin: 0; color: var(--bb-brand-gold-400); font: 700 12px var(--bb-font-ui); letter-spacing: .14em; text-transform: uppercase; }
  .acc__name { margin: 0; font: 700 clamp(28px, 1.2rem + 1.6vw, 40px)/1.1 var(--bb-font-display); letter-spacing: .02em; }
  .acc__mail { margin: 0; color: var(--bb-surface-text); }
  .acc__mail :global(.chip) { margin-left: 8px; }
  .acc__stats { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 12px; margin: 0; }
  .acc__stats div { padding: 16px 18px; border-radius: 12px; background: #131318; box-shadow: 0 0 0 1px rgb(255 255 255 / .07); }
  .acc__stats dt { color: var(--bb-surface-muted); font: 600 12px var(--bb-font-ui); letter-spacing: .08em; text-transform: uppercase; }
  .acc__stats dd { margin: 6px 0 0; font: 700 20px/1.2 var(--bb-font-display); color: #fff; }
  .acc__stats .cap { text-transform: capitalize; }
  .acc__stats dd a { color: var(--bb-brand-gold-300); text-decoration: none; }
  .acc__h { margin: 0 0 14px; font-size: clamp(22px, 1rem + .9vw, 28px); }
  .acc__chars { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 12px; }
  .acc__chars li { display: flex; align-items: center; gap: 14px; padding: 14px 16px; border-radius: 12px; background: linear-gradient(90deg, color-mix(in srgb, var(--cls, #888) 14%, #131318), #131318 70%); box-shadow: inset 3px 0 0 var(--cls, #888), 0 0 0 1px rgb(255 255 255 / .07); }
  .acc__cc { display: grid; place-items: center; width: 48px; height: 48px; flex: none; border-radius: 50%; background: rgb(0 0 0 / .4); box-shadow: 0 0 0 1px color-mix(in srgb, var(--cls, #888) 60%, transparent); color: var(--cls-text, #fff); font: 700 20px var(--bb-font-display); }
  .acc__cc img { width: 44px; height: 44px; border-radius: 50%; }
  .acc__cn { flex: 1; display: grid; gap: 2px; min-width: 0; }
  .acc__cn strong { color: var(--cls-text, #fff); font: 700 17px var(--bb-font-display); }
  .acc__cn small { color: var(--bb-surface-muted); font-size: 13.5px; }
  .acc__links { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 12px; }
  .acc__links a { display: flex; align-items: center; gap: 14px; padding: 16px 18px; border-radius: 12px; background: #131318; box-shadow: 0 0 0 1px rgb(255 255 255 / .07); color: #fff; text-decoration: none; font: 700 15.5px var(--bb-font-display); transition: box-shadow var(--bb-motion-fast), transform var(--bb-motion-fast); }
  .acc__links a:hover { box-shadow: 0 0 0 1px rgb(248 183 0 / .5); transform: translateY(-2px); color: #fff; }
  .acc__links :global(.icon) { color: var(--bb-brand-gold-400); flex: none; }
  .acc__links span { display: grid; gap: 2px; }
  .acc__links small { color: var(--bb-surface-muted); font: 400 13px var(--bb-font-body); }
  @media (prefers-reduced-motion: reduce) { .acc__links a:hover { transform: none; } }
</style>
