// T-CONTRAST, T-DIST, CSP/link helpers, content lint, news export, validation, status mapping, site config.
import { describe, expect, it } from 'vitest';
import { spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { assertArtAllowed, outDir, privateArt } from '../../scripts/out-dir.mjs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { contrast } from '../../src/lib/contrast.ts';
import { checkContrast, toCss } from '../../src/lib/tokens.ts';
import { clientArtLeaks, cspHeader, forbiddenFiles, inlineScripts, inlineStyles, internalLinks, resolves } from '../../src/lib/build-checks.ts';
import { lintMdx } from '../../src/lib/content-lint.ts';
import { exportNews, mapCategory, toCommonMark, validateLauncherNews } from '../../src/lib/news-export.ts';
import { accountError, confirmError, emailError, passwordError } from '../../src/islands/validate.ts';
import { beaconLabel, beaconState, formatUptime } from '../../src/lib/status.ts';
import { loadSite } from '../../src/lib/config.ts';
import { marked } from '../../src/lib/inline-md.ts';

const site = join(import.meta.dirname, '..', '..');
const tokens = JSON.parse(readFileSync(join(site, 'design/tokens.json'), 'utf8'));
const pairs = JSON.parse(readFileSync(join(site, 'design/contrast.json'), 'utf8'));

describe('T-CONTRAST', () => {
  it('matches the WCAG reference values', () => {
    expect(contrast('#000000', '#FFFFFF')).toBeCloseTo(21, 5);
    expect(contrast('#F6F0E4', '#121315')).toBeCloseTo(16.38, 2);
  });
  const results = checkContrast(tokens, pairs);
  it('every listed pair in every theme meets its target', () => {
    expect(results.filter((r) => !r.ok).map((r) => `${r.theme} ${r.fg}/${r.bg} ${r.ratio}`)).toEqual([]);
  });
  it('recomputes every recorded ratio (contrast.json spec, WEBSITE.md §3.2) to 2 decimals', () => {
    const withSpec = results.filter((r) => r.spec !== undefined);
    expect(withSpec.length).toBeGreaterThanOrEqual(30);
    expect(withSpec.filter((r) => !r.specOk)).toEqual([]);
  });
  it('emits CSS variables for the premium palette and the official WoW-site fonts (D-034)', () => {
    const css = toCss(tokens);
    expect(css).toContain('--bb-brand-gold-400: #F8B700;');
    expect(css).toContain('--bb-surface-bg: #0C0C0F;');
    expect(css).toContain('--bb-font-display: Montserrat');
    expect(css).not.toMatch(/Marcellus|Gelasio|Cinzel|Jakarta/);
  });
});

describe('T-DIST', () => {
  it('flags client file extensions', () => {
    expect(forbiddenFiles(['index.html', 'x/patch-Z.MPQ', 'a.dbc', 'Wow.exe', 'fonts/a.woff2'])).toEqual(['x/patch-Z.MPQ', 'a.dbc', 'Wow.exe']);
  });
  it('scripts/check-dist.ts fails on a planted .mpq and passes without it', () => {
    const dir = mkdtempSync(join(tmpdir(), 'bb-dist-'));
    writeFileSync(join(dir, 'index.html'), '<!doctype html>');
    const ok = spawnSync(process.execPath, ['scripts/check-dist.ts', dir], { cwd: site, encoding: 'utf8' });
    expect(ok.status).toBe(0);
    mkdirSync(join(dir, 'Data'));
    writeFileSync(join(dir, 'Data', 'patch-4.mpq'), 'x');
    const bad = spawnSync(process.execPath, ['scripts/check-dist.ts', dir], { cwd: site, encoding: 'utf8' });
    expect(bad.status).toBe(1);
    expect(bad.stderr).toMatch(/patch-4\.mpq/);
  });
});

describe('client art (D-032/D-033b)', () => {
  it('PRIVATE_ART selects dist-private and is refused with PUBLIC_MODE', () => {
    expect(outDir({})).toBe('dist');
    expect(privateArt({})).toBe(false);
    expect(outDir({ PRIVATE_ART: '1' })).toBe('dist-private');
    expect(outDir({ PRIVATE_ART: '1', BB_OUT_DIR: 'x' })).toBe('x');
    expect(() => assertArtAllowed({ PRIVATE_ART: '1', PUBLIC_MODE: '1' })).toThrow(/never public/);
    expect(() => assertArtAllowed({ PUBLIC_MODE: '1' })).not.toThrow();
  });
  it('clientArtLeaks finds files and references', () => {
    const files: Record<string, string> = { 'index.html': '<img src="/client-art/x.webp">', 'a.css': 'body{}', 'client-art/x.webp': '' };
    expect(clientArtLeaks(Object.keys(files), (p) => files[p])).toEqual(['client-art/x.webp', 'index.html (reference)']);
    expect(clientArtLeaks(['a.css'], (p) => files[p])).toEqual([]);
  });
  // The default build (`npm run build`, PRIVATE_ART unset) writes dist/; PRIVATE_ART builds go to dist-private/.
  const dist = join(site, 'dist');
  it.skipIf(!existsSync(join(dist, 'index.html')))('dist/ (default build) contains no client-art file or reference', () => {
    const walk = (d: string): string[] => readdirSync(d).flatMap((f) => (statSync(join(d, f)).isDirectory() ? walk(join(d, f)) : [join(d, f)]));
    const files = walk(dist).map((f) => f.slice(dist.length + 1).replace(/\\/g, '/'));
    expect(clientArtLeaks(files, (p) => readFileSync(join(dist, p), 'utf8'))).toEqual([]);
    expect(files.some((f) => /client-art/i.test(f))).toBe(false);
  });
});

describe('CSP and link helpers', () => {
  it('collects inline scripts but not external ones', () => {
    expect(inlineScripts('<script>a()</script><script type="module" src="/x.js"></script><script type="application/ld+json">{}</script>')).toEqual(['a()', '{}']);
  });
  it('builds a CSP without unsafe-inline', () => {
    const h = cspHeader(['abc=']);
    expect(h).toContain("script-src 'self' 'sha256-abc='");
    expect(h).not.toContain('unsafe-inline');
    expect(h).toContain("frame-ancestors 'none'");
  });
  it('finds style attributes', () => {
    expect(inlineStyles('<pre style="color:red">')).toHaveLength(1);
  });
  it('resolves internal links incl. armory shells', () => {
    const files = new Set(['index.html', 'news/index.html', 'armory/character/index.html', 'favicon.svg']);
    expect(internalLinks('<a href="/news/">x</a><a href="https://e.x/">y</a><img src="/favicon.svg">')).toEqual(['/news/', '/favicon.svg']);
    expect(resolves('/news/', files)).toBe(true);
    expect(resolves('/armory/character/Thorgrim/', files)).toBe(true);
    expect(resolves('/armory/guild/x/', files)).toBe(false);
    expect(resolves('/missing/', files)).toBe(false);
  });
});

describe('content lint (§4.1)', () => {
  it('allows the six components and Markdown', () => {
    expect(lintMdx('# x\n<Callout tone="info">hi</Callout>\n<Stat label="a" value="1" />\n```html\n<script>ok in code</script>\n```')).toEqual([]);
  });
  it('rejects raw HTML, scripts, iframes, handlers, imports and expressions', () => {
    const e = lintMdx('<div onclick="x">a</div>\n<script>x</script>\n<iframe src=x></iframe>\nimport X from "y"\n{1+1}');
    expect(e.join(' ')).toMatch(/<script>/);
    expect(e.join(' ')).toMatch(/iframe/);
    expect(e.join(' ')).toMatch(/on\*=/);
    expect(e.join(' ')).toMatch(/import\/export/);
    expect(e.join(' ')).toMatch(/expressions/);
    expect(e.join(' ')).toMatch(/<div> is not an allowed component/);
  });
});

describe('launcher news export (§4.4 → LAUNCHER §2.5)', () => {
  const posts = [
    { data: { title: 'A', slug: 'a', date: '2026-11-11T18:00:00+01:00', category: 'dev-diary' }, body: 'Hi <Callout tone="info">note</Callout> see [timeline](/timeline/) and <Stat label="L" value="1" />' },
    { data: { title: 'B', slug: 'b', date: '2026-11-12T10:00:00+01:00', category: 'maintenance', launcher: true }, body: 'x' },
    { data: { title: 'C', slug: 'c', date: '2026-11-13T10:00:00+01:00', category: 'release', launcher: false }, body: 'x' },
    { data: { title: 'D', slug: 'd', date: '2026-11-14T10:00:00+01:00', category: 'news', draft: true }, body: 'x' },
  ];
  const doc = exportNews(posts, 'https://bb.example');
  it('validates against the launcher schema', () => expect(validateLauncherNews(doc)).toEqual([]));
  it('keeps only launcher posts, newest first, mapping categories', () => {
    expect(doc.items.map((i) => i.id)).toEqual(['2026-11-12-b', '2026-11-11-a']);
    expect(mapCategory('event')).toBe('news');
    expect(mapCategory('dev-diary')).toBe('news');
    expect(doc.items[1].url).toBe('https://bb.example/news/2026/a/');
  });
  it('flattens components and absolutises links', () => {
    expect(toCommonMark(posts[0].body, 'https://bb.example')).toBe('Hi > note see [timeline](https://bb.example/timeline/) and **L:** 1');
  });
  it('rejects raw HTML and bad categories', () => {
    expect(validateLauncherNews({ schema: 1, items: [{ id: 'x', date: 'd', category: 'event', title: 't', body: '<b>x</b>' }] }).length).toBe(2);
  });
});

describe('form validation (§2.3.9)', () => {
  it('account names', () => {
    expect(accountError('ab')).not.toBeNull();
    expect(accountError('thorgrim')).toBeNull();
    expect(accountError('A'.repeat(18))).not.toBeNull();
    expect(accountError('bad name')).not.toBeNull();
  });
  it('passwords: 8–16, not the account name (case-insensitive), not breached', () => {
    expect(passwordError('short')).toMatch(/8–16/);
    expect(passwordError('x'.repeat(17))).toMatch(/8–16/);
    expect(passwordError('Thorgrim1', 'THORGRIM1')).toMatch(/account name/);
    expect(passwordError('PASSWORD1')).toMatch(/breached/);
    expect(passwordError('Forge-Lit-42')).toBeNull();
  });
  it('confirmation is case-insensitive like the game', () => {
    expect(confirmError('Forge-Lit-42', 'FORGE-LIT-42')).toBeNull();
    expect(confirmError('a', 'b')).not.toBeNull();
  });
  it('email', () => {
    expect(emailError('a@b.co')).toBeNull();
    expect(emailError('nope')).not.toBeNull();
  });
});

describe('status beacon mapping (§2.3.7)', () => {
  const labels = { online: 'Online', loginOnly: 'Login server only', offline: 'Offline', unknown: 'Unknown', checking: '…', players: '{count} players' };
  it('maps API states', () => {
    expect(beaconState(null)).toBe('unknown');
    expect(beaconState({ online: true } as never)).toBe('online');
    expect(beaconState({ online: false, authOnline: true } as never)).toBe('login-only');
    expect(beaconState({ online: false } as never)).toBe('offline');
    expect(beaconLabel('online', 3, labels)).toBe('Online · 3 players');
    expect(formatUptime(4 * 3600 + 17 * 60)).toBe('4 h 17 m');
  });
});

describe('site config + inline markdown', () => {
  const good = readFileSync(join(site, 'content/data/site.yaml'), 'utf8');
  it('loads the real site.yaml', () => expect(loadSite(good).realmBuild).toBe(12340));
  it('rejects unknown keys and http URLs', () => {
    expect(() => loadSite(good + '\nsecretKey: x\n')).toThrow(/unknown key/);
    expect(() => loadSite(good.replace('https://discord.example', 'http://discord.example'))).toThrow(/https/);
  });
  it('allows an empty Discord invite (hides Discord, D-028a)', () => {
    expect(loadSite(good.replace(/discordInviteUrl: .*/, 'discordInviteUrl: null')).discordInviteUrl).toBeNull();
  });
  it('escapes HTML in timeline text', () => {
    expect(marked('<b>x</b> **y** [z](/news/) [bad](javascript:alert(1))')).toBe('&lt;b&gt;x&lt;/b&gt; <strong>y</strong> <a href="/news/">z</a> [bad](javascript:alert(1))');
  });
});
