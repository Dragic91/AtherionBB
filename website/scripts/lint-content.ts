// Content lint (WEBSITE §4.1/§4.2): rules Zod cannot express. Exit 1 on any error.
//  - MDX may only use the allowed components; no raw HTML, <script>, <iframe>, on*= handlers.
//  - file names follow the content model; slugs equal file names.
//  - sources/art paths exist; related/features slugs are planned slugs.
//  - restoration timeline items reference a ticked PLAN.md box; live items cite an existing source.
import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs';
import { dirname, join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import yaml from 'js-yaml';
import { lintMdx } from '../src/lib/content-lint.ts';
import { CANDIDATES } from '../src/lib/feature-map.ts';

const site = join(dirname(fileURLToPath(import.meta.url)), '..');
const repo = process.env.BB_REPO_ROOT ?? join(site, '..');
const content = join(site, 'content');
const errors: string[] = [];
const slugs = new Set(CANDIDATES.map((c) => c.slug));
// `art` in a feature file is a client-art key (src/lib/art.ts featureArtKey): only the literal image keys of the private
// pack list count. Read as text: importing copy-client-art.ts would run the copy.
const artKeys = new Set([...readFileSync(join(site, 'scripts/copy-client-art.ts'), 'utf8').matchAll(/^\s*'([a-z0-9-]+)': \['/gm)].map((m) => m[1]));
const plan = existsSync(join(repo, 'docs/PLAN.md')) ? readFileSync(join(repo, 'docs/PLAN.md'), 'utf8') : '';

function walk(dir: string): string[] {
  if (!existsSync(dir)) return [];
  return readdirSync(dir).flatMap((f) => (statSync(join(dir, f)).isDirectory() ? walk(join(dir, f)) : [join(dir, f)]));
}
function frontMatter(file: string): { data: Record<string, unknown>; body: string } {
  const text = readFileSync(file, 'utf8');
  const m = /^---\r?\n([\s\S]*?)\r?\n---\r?\n?([\s\S]*)$/.exec(text);
  if (!m) { errors.push(`${rel(file)}: missing front-matter`); return { data: {}, body: text }; }
  return { data: (yaml.load(m[1]) ?? {}) as Record<string, unknown>, body: m[2] };
}
const rel = (f: string) => relative(site, f).replace(/\\/g, '/');
const repoPathExists = (p: string) => existsSync(join(repo, p.replace(/\s.*$/, '')));

for (const file of walk(join(content, 'features'))) {
  const { data, body } = frontMatter(file);
  const name = file.replace(/\\/g, '/').split('/').pop()!.replace(/\.mdx$/, '');
  if (data.slug !== name) errors.push(`${rel(file)}: slug "${data.slug}" must equal the file name "${name}"`);
  for (const r of (data.related as string[]) ?? []) if (!slugs.has(r)) errors.push(`${rel(file)}: related "${r}" is not a planned slug`);
  for (const s of (data.sources as string[]) ?? []) if (!repoPathExists(s)) errors.push(`${rel(file)}: source ${s} does not exist`);
  for (const n of (data.numbers as Array<{ source: string }>) ?? []) if (!repoPathExists(n.source)) errors.push(`${rel(file)}: number source ${n.source} does not exist`);
  if (typeof data.art === 'string' && !artKeys.has(data.art) && !existsSync(join(dirname(file), data.art))) errors.push(`${rel(file)}: art ${data.art} is neither a client-art key (scripts/copy-client-art.ts) nor a file`);
  errors.push(...lintMdx(body).map((e) => `${rel(file)}: ${e}`));
}

for (const file of walk(join(content, 'news'))) {
  const r = rel(file);
  const m = /^content\/news\/(\d{4})\/(\d{4})-(\d{2})-(\d{2})-([a-z0-9-]+)\.mdx$/.exec(r);
  if (!m) { errors.push(`${r}: news files must be content/news/<yyyy>/<yyyy-mm-dd>-<slug>.mdx`); continue; }
  const { data, body } = frontMatter(file);
  if (m[1] !== m[2]) errors.push(`${r}: folder year differs from file date`);
  if (data.slug !== m[5]) errors.push(`${r}: slug "${data.slug}" must equal "${m[5]}"`);
  if (typeof data.date === 'string' && !data.date.startsWith(`${m[2]}-${m[3]}-${m[4]}`)) errors.push(`${r}: date ${data.date} differs from the file name`);
  for (const f of (data.features as string[]) ?? []) if (!slugs.has(f)) errors.push(`${r}: feature "${f}" is not a planned slug`);
  errors.push(...lintMdx(body).map((e) => `${r}: ${e}`));
}

for (const file of walk(join(content, 'timeline'))) {
  const r = rel(file);
  if (!/^content\/timeline\/((\d{4}-\d{2}(-\d{2})?)|next-\d+)-[a-z0-9-]+\.md$/.test(r)) errors.push(`${r}: timeline files must be <yyyy-mm-dd>-<slug>.md, <yyyy-mm>-<slug>.md or next-<n>-<slug>.md`);
  const { data, body } = frontMatter(file);
  if (body.trim()) errors.push(`${r}: timeline text goes in front-matter "body", not the file body`);
  if (data.era === 'restoration') {
    const p = String(data.plan ?? '');
    if (!new RegExp(`^- \\[x\\] ${p.replace(/\./g, '\\.')}\\s`, 'm').test(plan)) errors.push(`${r}: plan ${p} is not ticked in docs/PLAN.md`);
  }
  if (data.era === 'live') {
    for (const s of (data.sources as string[]) ?? []) if (!repoPathExists(s)) errors.push(`${r}: source ${s} does not exist`);
  }
}

for (const file of walk(join(content, 'pages'))) errors.push(...lintMdx(frontMatter(file).body).map((e) => `${rel(file)}: ${e}`));

if (errors.length) {
  for (const e of errors) console.error('[content] ERROR', e);
  process.exit(1);
}
console.log('[content] lint clean');
