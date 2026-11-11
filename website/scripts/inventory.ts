// Build-time loader (WEBSITE §4.3): docs/feature-inventory.md → src/generated/inventory.json + gate.json + build report.
// Fails (exit 1) when a feature content file references an unknown ID or a N/A-BB / MISSING row, or uses a slug that
// is not in the planned mapping.
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import yaml from 'js-yaml';
import { parseInventory, PAGE_SECTIONS } from '../src/lib/inventory.ts';
import { classifyCandidate, gate, pageDisposition, PROVEN, type BuildMode, type GateEnv } from '../src/lib/gate.ts';
import { CANDIDATES } from '../src/lib/feature-map.ts';

const site = join(dirname(fileURLToPath(import.meta.url)), '..');
const repo = process.env.BB_REPO_ROOT ?? join(site, '..');
const mode = (process.env.BB_BUILD ?? 'production') as BuildMode;
if (!['production', 'staging', 'dev'].includes(mode)) throw new Error(`BB_BUILD must be production|staging|dev, got ${mode}`);

const invPath = join(repo, 'docs/feature-inventory.md');
const md = readFileSync(invPath, 'utf8');
const { rows, errors } = parseInventory(md);
const decisions = existsSync(join(repo, 'docs/DECISIONS.md')) ? readFileSync(join(repo, 'docs/DECISIONS.md'), 'utf8') : '';
const env: GateEnv = {
  rows: new Map(rows.map((r) => [r.id, r])),
  evidenceExists: (p) => p.length > 0 && !p.includes('..') && existsSync(join(repo, 'docs/evidence', p)),
  decisionExists: (id) => new RegExp(`^## ${id}\\b`, 'm').test(decisions),
};

// Content files.
const featDir = process.env.BB_FEATURES_DIR ?? join(site, 'content/features');
const files = existsSync(featDir) ? readdirSync(featDir).filter((f) => /\.mdx?$/.test(f)) : [];
const fatal: string[] = [];
const content = files.map((file) => {
  const text = readFileSync(join(featDir, file), 'utf8');
  const fm = /^---\r?\n([\s\S]*?)\r?\n---/.exec(text);
  const data = (fm ? yaml.load(fm[1]) : {}) as { slug?: string; inventory?: string[]; draft?: boolean };
  const slug = data.slug ?? file.replace(/\.mdx?$/, '');
  if (!CANDIDATES.some((c) => c.slug === slug)) fatal.push(`${file}: slug "${slug}" is not in the planned mapping (src/lib/feature-map.ts)`);
  const g = gate(data.inventory ?? [], env);
  for (const f of g.fatal) fatal.push(`${file}: ${f}`);
  const disposition = data.draft ? 'omit' : pageDisposition(g, mode);
  return { file, slug, inventory: data.inventory ?? [], draft: !!data.draft, disposition, reasons: g.reasons, proof: g.proof };
});

const candidates = CANDIDATES.map((c) => {
  const g = classifyCandidate(c.inventory, env);
  const file = content.find((x) => x.slug === c.slug);
  const reasons = [...g.reasons];
  if (!file) reasons.push('no content file');
  const published = !!file && file.disposition === 'publish';
  return { ...c, published, contentFile: file?.file ?? null, reasons };
});

const pageRows = rows.filter((r) => PAGE_SECTIONS.includes(r.section));
const snapshot = {
  source: 'docs/feature-inventory.md',
  sha256: createHash('sha256').update(md).digest('hex'),
  date: new Date().toISOString().slice(0, 10),
  mode,
  rows,
  parseErrors: errors,
  counts: {
    rows: pageRows.length,
    proven: pageRows.filter((r) => PROVEN.includes(r.status)).length,
    byStatus: Object.fromEntries([...new Set(pageRows.map((r) => r.status))].map((s) => [s, pageRows.filter((r) => r.status === s).length])),
    candidates: candidates.length,
    published: candidates.filter((c) => c.published).length,
  },
};

const out = process.env.BB_GENERATED_DIR ?? join(site, 'src/generated');
mkdirSync(out, { recursive: true });
writeFileSync(join(out, 'inventory.json'), JSON.stringify(snapshot, null, 2) + '\n');
writeFileSync(join(out, 'gate.json'), JSON.stringify({ mode, content, candidates }, null, 2) + '\n');

const lines = [
  `Feature gate report — mode ${mode}, inventory ${snapshot.sha256.slice(0, 12)} (${snapshot.date})`,
  `inventory rows (A–G, M): ${snapshot.counts.rows}; proven: ${snapshot.counts.proven}; by status: ${JSON.stringify(snapshot.counts.byStatus)}`,
  `parse errors: ${errors.length}${errors.length ? '\n  ' + errors.join('\n  ') : ''}`,
  `candidate pages: ${candidates.length}; published: ${snapshot.counts.published}; blocked: ${candidates.length - snapshot.counts.published}`,
  ...candidates.map((c) => `  ${c.published ? 'PUBLISH' : 'blocked'} ${c.slug} [${c.inventory.join(',')}]${c.reasons.length ? ': ' + c.reasons.join('; ') : ''}`),
  `content files: ${content.length}`,
  ...content.map((c) => `  ${c.disposition.padEnd(7)} ${c.file}${c.reasons.length ? ': ' + c.reasons.join('; ') : ''}`),
];
writeFileSync(join(out, 'build-report.txt'), lines.join('\n') + '\n');
console.log(`[inventory] mode=${mode} rows=${snapshot.counts.rows} proven=${snapshot.counts.proven} candidates=${candidates.length} published=${snapshot.counts.published} blocked=${candidates.length - snapshot.counts.published} parseErrors=${errors.length}`);
if (fatal.length) {
  for (const f of fatal) console.error('[inventory] FATAL', f);
  process.exit(1);
}
