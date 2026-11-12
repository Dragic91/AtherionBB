// Site-wide progressive enhancement (~2 KB): nav drawer, menus, status beacon, signed-in state, logout.
// Every page works without it; it only adds live data and keyboard niceties.
import { beaconLabel, beaconState, type BeaconLabels, type RealmStatus } from '../lib/status.ts';

const API = '/api/v1';

// Scroll reveal: only blocks that start below the fold fade in (never hides what is already visible).
if ('IntersectionObserver' in window && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
  const io = new IntersectionObserver((entries) => entries.forEach((e) => { if (e.isIntersecting) { e.target.classList.remove('is-pending'); io.unobserve(e.target); } }), { rootMargin: '0px 0px -8% 0px' });
  document.querySelectorAll<HTMLElement>('[data-reveal]').forEach((el) => { if (el.getBoundingClientRect().top > window.innerHeight) { el.classList.add('is-pending'); io.observe(el); } });
}

// Nav background after 8 px scroll.
const nav = document.querySelector<HTMLElement>('[data-nav]');
const onScroll = () => nav?.toggleAttribute('data-scrolled', window.scrollY > 8);
window.addEventListener('scroll', onScroll, { passive: true });
onScroll();

// Mobile drawer: focus-trapped, Esc closes.
const toggle = document.querySelector<HTMLButtonElement>('[data-nav-toggle]');
const drawer = document.querySelector<HTMLElement>('[data-nav-drawer]');
function setDrawer(open: boolean) {
  if (!toggle || !drawer) return;
  toggle.setAttribute('aria-expanded', String(open));
  drawer.toggleAttribute('data-open', open);
  document.body.style.overflow = open ? 'hidden' : '';
  if (open) drawer.querySelector<HTMLElement>('a, button, summary')?.focus();
  else toggle.focus();
}
toggle?.addEventListener('click', () => setDrawer(toggle.getAttribute('aria-expanded') !== 'true'));
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') {
    document.querySelectorAll<HTMLDetailsElement>('[data-menu][open]').forEach((d) => { d.open = false; d.querySelector('summary')?.focus(); });
    if (drawer?.hasAttribute('data-open')) setDrawer(false);
  }
  if (e.key === 'Tab' && drawer?.hasAttribute('data-open') && toggle) {
    const items = [toggle, ...drawer.querySelectorAll<HTMLElement>('a, button, summary')].filter((el) => el.offsetParent !== null);
    // The toggle sits after the drawer in the DOM, so move focus explicitly and wrap around.
    const i = items.indexOf(document.activeElement as HTMLElement);
    e.preventDefault();
    items[(i + (e.shiftKey ? -1 : 1) + items.length) % items.length]?.focus();
  }
});
// Close menus on outside click.
document.addEventListener('click', (e) => {
  document.querySelectorAll<HTMLDetailsElement>('[data-menu][open]').forEach((d) => { if (!d.contains(e.target as Node)) d.open = false; });
});

// Status beacons (nav + any [data-beacon] on the page). Refresh every 60 s while visible.
async function refreshBeacons() {
  const beacons = document.querySelectorAll<HTMLElement>('[data-beacon]');
  if (!beacons.length) return;
  let status: RealmStatus | null = null;
  try {
    const r = await fetch(`${API}/realm/status`, { headers: { Accept: 'application/json' }, cache: 'no-cache' });
    if (r.ok) status = (await r.json()) as RealmStatus;
  } catch { /* API down → unknown */ }
  const state = beaconState(status);
  beacons.forEach((b) => {
    b.dataset.state = state;
    const label = b.querySelector('[data-beacon-label]');
    const d = b.dataset;
    const labels: BeaconLabels = { online: d.lOnline ?? 'Online', loginOnly: d.lLoginOnly ?? 'Login server only', offline: d.lOffline ?? 'Offline', unknown: d.lUnknown ?? 'Unknown', checking: d.lChecking ?? 'Checking…', players: d.lPlayers ?? '{count} players' };
    if (label) label.textContent = beaconLabel(state, status?.playersOnline, labels);
  });
}
refreshBeacons();
setInterval(() => { if (document.visibilityState === 'visible') refreshBeacons(); }, 60_000);
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') refreshBeacons(); });

// Signed-in state in the nav.
const HINT = 'bb:signed-in';
const hint = () => { try { return localStorage.getItem(HINT) === '1'; } catch { return false; } };
const setHint = (on: boolean) => { try { if (on) localStorage.setItem(HINT, '1'); else localStorage.removeItem(HINT); } catch { /* storage blocked */ } };
async function refreshAuth() {
  if (!hint()) return;
  try {
    const r = await fetch(`${API}/auth/session`, { credentials: 'same-origin', headers: { Accept: 'application/json' } });
    if (!r.ok) { setHint(false); return; }
    setHint(true);
    const s = (await r.json()) as { account: { name: string }; csrfToken?: string };
    document.querySelectorAll<HTMLElement>('[data-auth="anon"]').forEach((el) => (el.hidden = true));
    document.querySelectorAll<HTMLElement>('[data-auth="user"]').forEach((el) => (el.hidden = false));
    document.querySelectorAll('[data-account-name]').forEach((el) => (el.textContent = s.account.name));
    document.querySelectorAll<HTMLButtonElement>('[data-logout]').forEach((btn) =>
      btn.addEventListener('click', async () => {
        await fetch(`${API}/auth/web/logout`, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': s.csrfToken ?? '' }, body: '{}' });
        setHint(false);
        window.location.href = '/';
      }),
    );
  } catch { /* stay anonymous */ }
}
refreshAuth();
