// T-NUMBERS (WEBSITE §4.3 step 4) and content hygiene: every fact-table value on a feature page appears in the file it
// cites; no TODO/placeholder text in content; the only placeholder values left in site.yaml are the owner-only ones.
import { describe, expect, it } from 'vitest';
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import yaml from 'js-yaml';
import { CANDIDATES } from '../../src/lib/feature-map.ts';

const site = join(import.meta.dirname, '..', '..');
const repo = join(site, '..');
const front = (file: string) => yaml.load(readFileSync(file, 'utf8').split(/^---\s*$/m)[1]) as Record<string, unknown>;
const walk = (dir: string): string[] => readdirSync(dir, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? walk(join(dir, e.name)) : [join(dir, e.name)]));

describe('T-NUMBERS: feature fact tables are backed by their sources', () => {
  const dir = join(site, 'content/features');
  const files = readdirSync(dir).filter((f) => f.endsWith('.mdx'));
  it('there is a content file for every page the gate publishes today (17)', () => {
    const slugs = new Set(files.map((f) => f.replace(/\.mdx$/, '')));
    for (const s of ['hide-custom-appearances', 'no-solo-server-shortcuts', 'eastern-kingdoms-and-kalimdor', 'dungeons-and-raids', 'battleground-maps', 'outland-and-northrend', 'pathing']) expect(slugs.has(s), s).toBe(true);
    for (const f of files) expect(CANDIDATES.some((c) => `${c.slug}.mdx` === f), f).toBe(true);
  });
  for (const f of files) {
    it(`${f}: every numbers[].value appears in its source`, () => {
      const nums = (front(join(dir, f)).numbers as Array<{ label: string; value: string; source: string }>) ?? [];
      for (const n of nums) {
        const text = readFileSync(join(repo, n.source), 'utf8');
        expect(text.includes(String(n.value)), `${f}: "${n.label}" = "${n.value}" not found in ${n.source}`).toBe(true);
      }
    });
  }
});

describe('no TODO or placeholder text in published content', () => {
  const files = walk(join(site, 'content')).filter((f) => /\.(mdx?|ya?ml)$/.test(f));
  it('content/ has no TODO, FIXME, TBD, lorem or "coming soon"', () => {
    const bad = files.filter((f) => /\b(TODO|FIXME|TBD)\b|lorem ipsum|coming soon/i.test(readFileSync(f, 'utf8')));
    expect(bad).toEqual([]);
  });
  it('the feature template has no screenshot placeholder card', () => {
    expect(readFileSync(join(site, 'src/pages/features/[slug].astro'), 'utf8')).not.toMatch(/shot-placeholder|screenshots wait/i);
  });
  it('site.yaml: every remaining *.example value is an OWNER-ONLY key, and each is marked so', () => {
    const lines = readFileSync(join(site, 'content/data/site.yaml'), 'utf8').split('\n');
    const placeholders = lines.filter((l) => /\.example\b/.test(l.split('#')[0]));
    expect(placeholders.map((l) => l.split(':')[0].trim()).sort()).toEqual(['bugTrackerUrl', 'discordInviteUrl', 'realmHost', 'securityContact', 'siteUrl']);
    for (const l of placeholders) expect(l, l).toMatch(/OWNER-ONLY/);
  });
});
