// i18n dictionary check (no deps; Node >= 23 strips the TypeScript types of the dictionaries itself).
// Usage: node scripts/i18n-check.mjs            fails (exit 1) when a language lacks a key of en.ts, has a key en.ts does
//                                               not have, a plural entry lacks forms, or a {placeholder} differs from en
//        node scripts/i18n-check.mjs --strict   also fails on keys no source file uses (otherwise only a warning)
// A key counts as used when src/ contains it as a "quoted" / `templated` literal, or a template prefix like `err.${...}`
// (dynamic keys: engine codes → dictionary) covers it.
import { readFileSync, readdirSync, statSync } from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const dir = path.join(root, "src/lib/i18n");
const LANGS = ["de", "fr", "es", "ru"];
// CLDR plural categories each language needs (Intl.PluralRules for integers)
const needForms = (lang) => {
  const r = new Intl.PluralRules(lang);
  return [...new Set(r.resolvedOptions().pluralCategories)].filter((c) => c !== "other" && [0, 1, 2, 3, 5, 11, 21, 22, 25, 101, 102, 105].some((n) => r.select(n) === c));
};
const load = async (l) => (await import(pathToFileURL(path.join(dir, `${l}.ts`)).href))[l];
const holes = (s) => [...String(s).matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort().join(",");
const text = (e) => (typeof e === "string" ? [e] : Object.values(e));

const en = await load("en");
const keys = Object.keys(en);
let errors = 0;
const err = (m) => (errors++, console.error(`ERROR ${m}`));

for (const l of LANGS) {
  const d = await load(l);
  const forms = needForms(l);
  for (const k of keys) {
    if (!(k in d)) {
      err(`${l}: missing key "${k}"`);
      continue;
    }
    const src = en[k];
    const tr = d[k];
    if (typeof src === "string") {
      if (typeof tr !== "string") err(`${l}: "${k}" must be a string`);
      else if (!tr.trim() && src.trim()) err(`${l}: "${k}" is empty`);
      else if (holes(src) !== holes(tr)) err(`${l}: "${k}" placeholders {${holes(tr)}} differ from en {${holes(src)}}`);
    } else {
      if (typeof tr !== "object" || !tr || typeof tr.other !== "string") {
        err(`${l}: "${k}" must be a plural object with "other"`);
        continue;
      }
      for (const f of forms) if (typeof tr[f] !== "string") err(`${l}: "${k}" lacks the "${f}" plural form`);
      const want = holes(src.other);
      for (const v of text(tr)) if (holes(v).replace(/(^|,)n(?=,|$)/, "") !== want.replace(/(^|,)n(?=,|$)/, "")) err(`${l}: "${k}" plural placeholders differ from en`);
    }
  }
  for (const k of Object.keys(d)) if (!(k in en)) err(`${l}: key "${k}" is not in en.ts`);
}

// unused keys
function walk(p, out = []) {
  for (const f of readdirSync(p)) {
    const q = path.join(p, f);
    if (statSync(q).isDirectory()) walk(q, out);
    // the dictionaries themselves do not count as a use (path relative to src/: the worktree folder may be named i18n too)
    else if (/\.(svelte|ts)$/.test(f) && (!/^lib[\\/]i18n[\\/]/.test(path.relative(path.join(root, "src"), q)) || f === "engine-text.ts")) out.push(q);
  }
  return out;
}
const files = walk(path.join(root, "src"));
// one file at a time: a stray apostrophe in one file cannot shift the quote pairing of the next
const literals = new Set();
const prefixes = [];
for (const f of files) {
  const s = readFileSync(f, "utf8");
  for (const m of s.matchAll(/["'`]([\w.-]+)["'`]/g)) (/^[a-z][\w-]*(\.[\w-]+)*\.$/.test(m[1]) ? prefixes.push(m[1]) : literals.add(m[1]));
  for (const m of s.matchAll(/(?<![\w.])([a-z][\w-]*(?:\.[\w-]+)*\.)(?=\$\{|["'`]\s*\+)/g)) prefixes.push(m[1]);
}
const unused = keys.filter((k) => !literals.has(k) && !prefixes.some((p) => k.startsWith(p)));
const strict = process.argv.includes("--strict");
for (const k of unused) console[strict ? "error" : "warn"](`${strict ? "ERROR" : "WARN "} unused key "${k}"`);
if (strict) errors += unused.length;

console.log(`i18n: ${files.length} source files; ${keys.length} keys in en; ${LANGS.join(", ")} checked; ${unused.length} unused; ${errors} error(s)`);
process.exit(errors ? 1 : 0);
