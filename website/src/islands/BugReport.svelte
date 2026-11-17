<script lang="ts">
  // /bugs for logged-in players: the bug report form (POST /v1/bugs) and "My reports" (GET /v1/bugs/mine).
  // Logged out it renders a login prompt; the static page above it keeps the how-to and the tracker link.
  import { onMount } from 'svelte';
  import { formatDate, t } from '../i18n/index.ts';
  import { ApiError, errorText, getSession, request } from './api.ts';
  import Field from './Field.svelte';
  import ErrorSummary from './ErrorSummary.svelte';
  import { toast } from './toast.ts';

  // Page strings (English only, like the rest of the site; kept here so the shared i18n bundle of other islands stays small).
  const L: Record<string, string> = {
    "loginPrompt": "Log in to send a report straight to the team and follow its status here.",
    "formTitle": "Send a bug report",
    "category": "Category",
    "categoryPick": "Choose a category",
    "categoryRequired": "Choose a category.",
    "cat.gameplay": "Gameplay",
    "cat.quest": "Quest",
    "cat.item": "Item",
    "cat.npc": "NPC",
    "cat.launcher": "Launcher",
    "cat.website": "Website",
    "cat.other": "Other",
    "title": "Title",
    "titleHint": "One line, 5–120 characters.",
    "titleLength": "Use 5–120 characters for the title.",
    "body": "What happened?",
    "bodyHint": "Steps, what you expected, what happened instead, and when (with time zone).",
    "bodyLength": "Describe the problem in 10–8000 characters.",
    "character": "Character",
    "noCharacter": "No character",
    "zone": "Zone",
    "zoneHint": "Left empty, we use the character's current zone.",
    "send": "Send report",
    "sent": "Report #{id} sent. Thank you!",
    "mine": "My reports",
    "none": "You have not sent any reports yet.",
    "sentOn": "Sent",
    "status": "Status",
    "staffNote": "Team note",
    "st.open": "Open",
    "st.confirmed": "Confirmed",
    "st.fixed": "Fixed",
    "st.wontfix": "Won't fix"
  };
  const CATEGORIES = ['gameplay', 'quest', 'item', 'npc', 'launcher', 'website', 'other'] as const;
  type Category = (typeof CATEGORIES)[number];
  interface Character { guid: number; name: string; level: number }
  interface Report { id: number; category: Category; title: string; body: string; character: string | null; zone: string | null; status: 'open' | 'confirmed' | 'fixed' | 'wontfix'; staffNote: string | null; createdAt: string; source: string }

  let state = $state<'loading' | 'out' | 'in'>('loading');
  let chars = $state<Character[]>([]);
  let reports = $state<Report[] | null>(null);
  let category = $state<Category | ''>('');
  let title = $state('');
  let body = $state('');
  let guid = $state('');
  let zone = $state('');
  let busy = $state(false);
  let fieldErr = $state<Record<string, string | null>>({});
  let errors = $state<Array<{ id?: string; message: string }>>([]);
  let focus = $state(0);

  const IDS: Record<string, string> = { category: 'bug-category', title: 'bug-title', body: 'bug-body', characterGuid: 'bug-char', zone: 'bug-zone' };

  async function loadMine() {
    try { reports = (await request<{ reports: Report[] }>('GET', '/bugs/mine')).reports; } catch (e) { toast('error', errorText(e)); reports = []; }
  }

  onMount(async () => {
    // only ask for a session when this browser has signed in before (site.ts hint): no 401 noise for visitors
    let hinted = false;
    try { hinted = localStorage.getItem('bb:signed-in') === '1'; } catch { /* storage blocked */ }
    const s = hinted ? await getSession().catch(() => null) : null;
    if (!s) { state = 'out'; return; }
    state = 'in';
    request<Character[]>('GET', '/account/characters').then((c) => (chars = c)).catch(() => (chars = []));
    await loadMine();
  });

  function check(): boolean {
    fieldErr = {
      'bug-category': category ? null : L.categoryRequired,
      'bug-title': title.trim().length >= 5 && title.trim().length <= 120 ? null : L.titleLength,
      'bug-body': body.trim().length >= 10 && body.trim().length <= 8000 ? null : L.bodyLength,
    };
    errors = Object.entries(fieldErr).filter(([, m]) => m).map(([id, message]) => ({ id, message: message! }));
    if (errors.length) focus++;
    return !errors.length;
  }

  async function submit(e: SubmitEvent) {
    e.preventDefault();
    if (!check()) return;
    busy = true;
    try {
      const r = await request<{ id: number }>('POST', '/bugs', { category, title, body, characterGuid: guid ? Number(guid) : undefined, zone: zone || undefined });
      toast('success', L.sent.replace('{id}', String(r.id)));
      category = ''; title = ''; body = ''; guid = ''; zone = ''; errors = []; fieldErr = {};
      await loadMine();
    } catch (err) {
      const list = err instanceof ApiError && err.fields?.length ? err.fields : [{ field: err instanceof ApiError ? err.field ?? '' : '', message: errorText(err) }];
      errors = list.map((f) => ({ id: IDS[f.field], message: f.message }));
      fieldErr = Object.fromEntries(list.filter((f) => IDS[f.field]).map((f) => [IDS[f.field], f.message]));
      focus++;
    } finally {
      busy = false;
    }
  }
  const dt = (s: string) => formatDate(s, 'en', { year: 'numeric', month: 'short', day: 'numeric' });
  const statusChip: Record<Report['status'], string> = { open: 'chip--rune', confirmed: 'chip--warn', fixed: 'chip--ok', wontfix: 'chip--err' };
</script>

{#if state === 'out'}
  <div class="notice" data-testid="bug-login"><p>{L.loginPrompt} <a href="/account/login/?next=%2Fbugs%2F">{t('nav.login')}</a></p></div>
{:else if state === 'in'}
  <section class="bug-form" aria-labelledby="bug-form-h">
    <h2 id="bug-form-h">{L.formTitle}</h2>
    <ErrorSummary {errors} focusKey={focus} />
    <form onsubmit={submit} novalidate data-testid="bug-form">
      <div class="field">
        <label for="bug-category">{L.category}</label>
        <select id="bug-category" class="input" bind:value={category} aria-invalid={fieldErr['bug-category'] ? 'true' : undefined} aria-describedby={fieldErr['bug-category'] ? 'bug-category-error' : undefined}>
          <option value="" disabled>{L.categoryPick}</option>
          {#each CATEGORIES as c}<option value={c}>{L[`cat.${c}`]}</option>{/each}
        </select>
        {#if fieldErr['bug-category']}<p class="field-error" id="bug-category-error">{fieldErr['bug-category']}</p>{/if}
      </div>
      <Field id="bug-title" label={L.title} bind:value={title} maxlength={120} hint={L.titleHint} error={fieldErr['bug-title']} autocomplete="off" />
      <div class="field">
        <label for="bug-body">{L.body}</label>
        <p class="hint" id="bug-body-hint">{L.bodyHint}</p>
        <textarea id="bug-body" class="input" rows="9" maxlength="8000" bind:value={body} aria-invalid={fieldErr['bug-body'] ? 'true' : undefined} aria-describedby={`bug-body-hint${fieldErr['bug-body'] ? ' bug-body-error' : ''}`}></textarea>
        <p class="hint">{body.length}/8000</p>
        {#if fieldErr['bug-body']}<p class="field-error" id="bug-body-error">{fieldErr['bug-body']}</p>{/if}
      </div>
      <div class="two">
        <div class="field">
          <label for="bug-char">{L.character} <span class="muted">(optional)</span></label>
          <select id="bug-char" class="input" bind:value={guid}>
            <option value="">{L.noCharacter}</option>
            {#each chars as c (c.guid)}<option value={String(c.guid)}>{c.name} ({c.level})</option>{/each}
          </select>
          {#if fieldErr['bug-char']}<p class="field-error">{fieldErr['bug-char']}</p>{/if}
        </div>
        <Field id="bug-zone" label={L.zone} bind:value={zone} maxlength={64} required={false} hint={L.zoneHint} error={fieldErr['bug-zone']} autocomplete="off" />
      </div>
      <p class="btn-row"><button class="btn btn--primary" type="submit" disabled={busy}>{busy ? t('form.working') : L.send}</button></p>
    </form>
  </section>

  <section class="bug-mine" aria-labelledby="bug-mine-h">
    <h2 id="bug-mine-h">{L.mine}</h2>
    {#if !reports}<p>{t('form.working')}</p>
    {:else if !reports.length}<p class="muted">{L.none}</p>
    {:else}
      <table class="data-table" data-testid="bug-mine">
        <thead><tr><th scope="col">#</th><th scope="col">{L.title}</th><th scope="col">{L.category}</th><th scope="col">{L.sentOn}</th><th scope="col">{L.status}</th></tr></thead>
        <tbody>
          {#each reports as r (r.id)}
            <tr>
              <td class="mono">{r.id}</td>
              <td data-label={L.title}>{r.title}{#if r.character}<span class="muted"> · {r.character}</span>{/if}{#if r.staffNote}<br /><span class="muted small">{L.staffNote}: {r.staffNote}</span>{/if}</td>
              <td data-label={L.category}>{L[`cat.${r.category}`]}</td>
              <td data-label={L.sentOn}>{dt(r.createdAt)}</td>
              <td data-label={L.status}><span class={`chip ${statusChip[r.status]}`}>{L[`st.${r.status}`]}</span></td>
            </tr>
          {/each}
        </tbody>
      </table>
    {/if}
  </section>
{/if}

<style>
  .bug-form, .bug-mine { margin-top: var(--bb-space-8); }
  .bug-form form { display: grid; gap: var(--bb-space-4); }
  .two { display: grid; grid-template-columns: 1fr 1fr; gap: var(--bb-space-4); align-items: end; }
  textarea.input { min-height: 12rem; resize: vertical; font: inherit; }
  .small { font-size: 0.875em; }
  @media (max-width: 640px) { .two { grid-template-columns: 1fr; } }
</style>
