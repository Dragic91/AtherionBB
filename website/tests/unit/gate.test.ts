// T-GATE-UNIT (WEBSITE §8 P18.2): inventory parser + proof gate on fixtures and on the real docs/feature-inventory.md.
import { describe, expect, it } from 'vitest';
import { execFileSync, spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { expandIds, parseInventory, STATUSES } from '../../src/lib/inventory.ts';
import { classifyCandidate, evidenceRefs, gate, pageDisposition, type GateEnv } from '../../src/lib/gate.ts';
import { CANDIDATES } from '../../src/lib/feature-map.ts';

const site = join(import.meta.dirname, '..', '..');
const repo = join(site, '..');

const fixture = `# inv
## A. Realm
| ID | Feature | Owner | Proof | Status | Evidence |
|---|---|---|---|---|---|
| A01 | Verified thing | x | y | VERIFIED | docs/evidence/P1-ok.txt |
| A02 | Auto thing | x | y | \`AUTO-VERIFIED\` | evidence/P1-ok.txt + screenshot |
| A03 | Untested | x | y | UNTESTED | |
| A04 | Loads | x | y | LOADS | docs/evidence/P1-ok.txt |
| A05 | Partial | x | y | PARTIAL | audit systems/A05.md |
| A06 | Human | x | y | NEEDS-HUMAN | docs/evidence/P1-ok.txt |
| A07 | Missing | x | y | MISSING | |
| A08 | NA | x | y | N/A-BB | D-020 |
| A09 | Verified, file gone | x | y | VERIFIED | docs/evidence/P1-gone.txt |
| A10 | Verified by decision | x | y | VERIFIED | D-020 |
| A11 | Verified, empty evidence | x | y | VERIFIED |  |
| A12 | Weird status | x | y | DONE | docs/evidence/P1-ok.txt |
| A13 | too few cells | x | VERIFIED |
## M. Maps
| ID | Map(s) | Proof | Status | Evidence |
|---|---|---|---|---|
| M01–M03 | merged | p | AUTO-VERIFIED | docs/evidence/P1-ok.txt |
## Z. Client
| ID | Feature | Proof | Status | Evidence |
|---|---|---|---|---|
| Z01 | client | p | UNTESTED | |
`;

function envFor(md: string): GateEnv {
  const { rows } = parseInventory(md);
  return { rows: new Map(rows.map((r) => [r.id, r])), evidenceExists: (p) => p === 'P1-ok.txt', decisionExists: (d) => d === 'D-020' };
}

describe('inventory parser', () => {
  const { rows, errors } = parseInventory(fixture);
  it('reads every well-formed row, expands merged IDs, normalises backticks', () => {
    expect(rows.map((r) => r.id)).toEqual(['A01', 'A02', 'A03', 'A04', 'A05', 'A06', 'A07', 'A08', 'A09', 'A10', 'A11', 'A12', 'M01', 'M02', 'M03', 'Z01']);
    expect(rows.find((r) => r.id === 'A02')!.status).toBe('AUTO-VERIFIED');
    expect(rows.find((r) => r.id === 'M02')!.feature).toBe('merged');
  });
  it('reports malformed rows and unknown statuses instead of guessing', () => {
    expect(errors.some((e) => /expected 6 cells, found 4/.test(e))).toBe(true);
    expect(errors.some((e) => /unknown status "DONE"/.test(e))).toBe(true);
    expect(rows.find((r) => r.id === 'A12')!.status).toBe('UNKNOWN');
  });
  it('expands ranges and lists', () => {
    expect(expandIds('M01–M06')).toEqual(['M01', 'M02', 'M03', 'M04', 'M05', 'M06']);
    expect(expandIds('A01, A02')).toEqual(['A01', 'A02']);
    expect(expandIds('A01/A02')).toEqual(['A01', 'A02']);
  });
  it('parses the real docs/feature-inventory.md without errors', () => {
    const real = parseInventory(readFileSync(join(repo, 'docs/feature-inventory.md'), 'utf8'));
    expect(real.errors).toEqual([]);
    const pageRows = real.rows.filter((r) => r.section !== 'Z');
    expect(pageRows.length).toBe(52);
    for (const r of real.rows) expect([...STATUSES]).toContain(r.status);
  });
});

describe('proof gate', () => {
  const env = envFor(fixture);
  it('publishes VERIFIED and AUTO-VERIFIED rows with an existing evidence file', () => {
    expect(gate(['A01'], env).publish).toBe(true);
    expect(gate(['A02'], env).publish).toBe(true);
    expect(gate(['M01', 'M02', 'M03'], env).publish).toBe(true);
    expect(gate(['A01', 'A02'], env).proof.map((p) => p.refs)).toEqual([['P1-ok.txt'], ['P1-ok.txt']]);
  });
  it('accepts a recorded decision ID as evidence', () => {
    expect(gate(['A10'], env).publish).toBe(true);
  });
  it.each(['A03', 'A04', 'A05', 'A06', 'A12'])('blocks %s (not proven)', (id) => {
    const r = gate([id], env);
    expect(r.publish).toBe(false);
    expect(r.fatal).toEqual([]);
    expect(r.reasons[0]).toMatch(/status/);
  });
  it('blocks a proven row whose evidence file does not exist', () => {
    const r = gate(['A09'], env);
    expect(r.publish).toBe(false);
    expect(r.reasons[0]).toMatch(/references no existing/);
  });
  it('blocks a proven row with an empty evidence cell', () => {
    expect(gate(['A11'], env).reasons[0]).toMatch(/evidence cell empty/);
  });
  it('blocks a page when any one of its rows is unproven', () => {
    expect(gate(['A01', 'A03'], env).publish).toBe(false);
  });
  it('fails the build for N/A-BB, MISSING and unknown IDs in a content file', () => {
    expect(gate(['A07'], env).fatal[0]).toMatch(/MISSING never gets a page/);
    expect(gate(['A08'], env).fatal[0]).toMatch(/N\/A-BB never gets a page/);
    expect(gate(['X99'], env).fatal[0]).toMatch(/does not exist/);
    expect(gate([], env).fatal[0]).toMatch(/empty/);
  });
  it('candidate classification reports N/A-BB as blocked, not fatal', () => {
    const r = classifyCandidate(['A08'], env);
    expect(r.publish).toBe(false);
    expect(r.fatal).toEqual([]);
    expect(r.reasons[0]).toMatch(/N\/A-BB/);
  });
  it('production omits, staging/dev show a banner', () => {
    const blocked = gate(['A03'], env);
    expect(pageDisposition(blocked, 'production')).toBe('omit');
    expect(pageDisposition(blocked, 'staging')).toBe('banner');
    expect(pageDisposition(blocked, 'dev')).toBe('banner');
    expect(pageDisposition(gate(['A01'], env), 'production')).toBe('publish');
  });
  it('finds file and decision references in evidence cells', () => {
    expect(evidenceRefs('`docs/evidence/P7-verify.txt`; D-024 (off)')).toEqual({ files: ['docs/evidence/P7-verify.txt'], decisions: ['D-024'] });
  });
});

describe('today (2026-11-16): the real inventory clears 46 of 49 candidate rows (D04, F04, G05 still open)', () => {
  const md = readFileSync(join(repo, 'docs/feature-inventory.md'), 'utf8');
  const { rows } = parseInventory(md);
  const env: GateEnv = { rows: new Map(rows.map((r) => [r.id, r])), evidenceExists: (p) => existsSync(join(repo, 'docs/evidence', p)), decisionExists: () => true };
  it('49 candidates; 46 pass the row gate', () => {
    expect(CANDIDATES.length).toBe(49);
    const results = CANDIDATES.map((c) => ({ slug: c.slug, ...classifyCandidate(c.inventory, env) }));
    expect(results.filter((r) => r.publish).map((r) => r.slug)).toEqual(['original-nine-classes', 'warcraft-reborn-spells', 'new-race-class-combos', 'talents-from-level-10', 'class-trainers-and-quests', 'leveling-unlocks', 'experience-rates', 'progression', 'prestige-mode', 'mystic-enchantments', 'mystic-scrolls-and-reforging', 'enchanting-altars', 'heirlooms', 'item-and-quest-scaling', 'adjustable-difficulty', 'expanded-azeroth', 'worldforged-items', 'creature-rpg-overhaul', 'creatures-drop-their-gear', 'world-bosses', 'hardcore-trials', 'hardcore-mode', 'adventure-mode', 'raid-trials', 'mythic-plus', 'raid-difficulties', 'dungeon-difficulties', 'hybrid-risk', 'cross-faction-play', 'battlegrounds-arenas-war-games', 'blood-bowl', 'crafting-overhaul', 'woodcutting-and-woodworking', 'book-of-artisans', 'realm-wide-bank', 'transmog-and-vanity', 'hide-custom-appearances', 'tutorial-book', 'travel-and-convenience', 'no-solo-server-shortcuts', 'eastern-kingdoms-and-kalimdor', 'dungeons-and-raids', 'battleground-maps', 'outland-and-northrend', 'custom-maps', 'pathing']);
  });
});

describe('scripts/inventory.ts end to end', () => {
  const run = (repoRoot: string, featuresDir: string, mode = 'production') => {
    const out = mkdtempSync(join(tmpdir(), 'bb-gen-'));
    const r = spawnSync(process.execPath, ['scripts/inventory.ts'], { cwd: site, env: { ...process.env, BB_REPO_ROOT: repoRoot, BB_FEATURES_DIR: featuresDir, BB_GENERATED_DIR: out, BB_BUILD: mode }, encoding: 'utf8' });
    return { status: r.status, stderr: r.stderr, out, gate: r.status === 0 ? JSON.parse(readFileSync(join(out, 'gate.json'), 'utf8')) : null, report: r.status === 0 ? readFileSync(join(out, 'build-report.txt'), 'utf8') : '' };
  };
  // The 46 pages whose rows clear the gate and that have a content file (2026-11-16).
  const PROVEN = ['original-nine-classes', 'warcraft-reborn-spells', 'new-race-class-combos', 'talents-from-level-10', 'class-trainers-and-quests', 'leveling-unlocks', 'experience-rates', 'progression', 'prestige-mode', 'mystic-enchantments', 'mystic-scrolls-and-reforging', 'enchanting-altars', 'heirlooms', 'item-and-quest-scaling', 'adjustable-difficulty', 'expanded-azeroth', 'worldforged-items', 'creature-rpg-overhaul', 'creatures-drop-their-gear', 'world-bosses', 'hardcore-trials', 'hardcore-mode', 'adventure-mode', 'raid-trials', 'mythic-plus', 'raid-difficulties', 'dungeon-difficulties', 'hybrid-risk', 'cross-faction-play', 'battlegrounds-arenas-war-games', 'blood-bowl', 'crafting-overhaul', 'woodcutting-and-woodworking', 'book-of-artisans', 'realm-wide-bank', 'transmog-and-vanity', 'hide-custom-appearances', 'tutorial-book', 'travel-and-convenience', 'no-solo-server-shortcuts', 'eastern-kingdoms-and-kalimdor', 'dungeons-and-raids', 'battleground-maps', 'outland-and-northrend', 'custom-maps', 'pathing'];
  it('real repo: the 46 proven pages with content publish, 3 pages blocked', () => {
    const r = run(repo, join(site, 'content/features'));
    expect(r.status).toBe(0);
    expect(r.report).toMatch(/candidate pages: 49; published: 46; blocked: 3/);
    expect(r.report).toContain('PUBLISH original-nine-classes [A01,A02,A08]');
    expect(r.report).toContain('PUBLISH woodcutting-and-woodworking [F02]');
    const disp = Object.fromEntries(r.gate.content.map((c: { slug: string; disposition: string }) => [c.slug, c.disposition]));
    expect(disp).toEqual(Object.fromEntries(PROVEN.map((s) => [s, 'publish'])));
  });
  it('staging shows the unproven content pages with a banner (proven ones publish)', () => {
    const r = run(repo, join(site, 'content/features'), 'staging');
    for (const c of r.gate.content as Array<{ slug: string; disposition: string }>) expect(c.disposition).toBe(PROVEN.includes(c.slug) ? 'publish' : 'banner');
  });
  it('a fixture repo with B01 VERIFIED + evidence publishes mystic-enchantments', () => {
    const fake = mkdtempSync(join(tmpdir(), 'bb-repo-'));
    mkdirSync(join(fake, 'docs/evidence'), { recursive: true });
    writeFileSync(join(fake, 'docs/evidence/P10-B01-ok.txt'), 'ok');
    writeFileSync(join(fake, 'docs/DECISIONS.md'), '## D-020 x\n');
    const inv = readFileSync(join(repo, 'docs/feature-inventory.md'), 'utf8').replace(/^\| B01 \|(.*?)\| (?:PARTIAL|AUTO-VERIFIED|VERIFIED) \|[^|\n]*\|$/m, '| B01 |$1| VERIFIED | docs/evidence/P10-B01-ok.txt |');
    writeFileSync(join(fake, 'docs/feature-inventory.md'), inv);
    const r = run(fake, join(site, 'content/features'));
    expect(r.status).toBe(0);
    expect(r.gate.content.find((c: { slug: string }) => c.slug === 'mystic-enchantments').disposition).toBe('publish');
    expect(r.report).toMatch(/published: 1; blocked: 48/);
  });
  it('a content file referencing a N/A-BB row fails the build', () => {
    const dir = mkdtempSync(join(tmpdir(), 'bb-feat-'));
    writeFileSync(join(dir, 'trial-architect.mdx'), '---\ntitle: x\nslug: trial-architect\ninventory: [D04]\n---\n');
    const r = run(repo, dir);
    expect(r.status).toBe(1);
    expect(r.stderr).toMatch(/D04 status N\/A-BB never gets a page/);
  });
  it('a content file with an unplanned slug fails the build', () => {
    const dir = mkdtempSync(join(tmpdir(), 'bb-feat-'));
    writeFileSync(join(dir, 'made-up.mdx'), '---\ntitle: x\nslug: made-up\ninventory: [B01]\n---\n');
    expect(run(repo, dir).status).toBe(1);
  });
  void execFileSync;
});
