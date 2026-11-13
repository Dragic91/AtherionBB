// Shared paths + helpers for the P20 shop render pipeline (docs/systems/P20-shop-renders.md).
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { ClientFS } from './mpq.mjs';
import { DBC } from './dbc.mjs';

export const DEFAULTS = {
  client: 'E:/Bronzebeard/game/profiles/standard',
  mpqcli: 'E:/Bronzebeard/tools/mpqcli/v0.12.0/mpqcli-windows-x86_64.exe',
  out: 'E:/Bronzebeard/assets-private/shop-renders',
  catalog: 'E:/Bronzebeard/repo/core/azerothcore-wotlk-coa/data/sql/updates/pending_db_world/rev_20261120_02_bb_p20_catalog.sql',
  assets: 'E:/Bronzebeard/assets-private',
  refs: 'E:/Bronzebeard/refs-data',
  wslDistro: 'Ubuntu-24.04',
  wslUser: 'bronzebeard',
  db: 'bb_world',
};

export function args(argv = process.argv.slice(2)) {
  const o = { ...DEFAULTS, _: [] };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a.startsWith('--')) {
      const k = a.slice(2);
      const v = argv[i + 1] && !argv[i + 1].startsWith('--') ? argv[++i] : true;
      o[k] = v;
    } else o._.push(a);
  }
  return o;
}

let _fs = null;
export function clientFS(o = DEFAULTS) {
  if (!_fs) _fs = new ClientFS(o.client, o.mpqcli);
  return _fs;
}

const _dbc = new Map();
export function dbc(name, o = DEFAULTS) {
  if (!_dbc.has(name)) _dbc.set(name, new DBC(clientFS(o).read('DBFilesClient\\' + name + '.dbc'), name));
  return _dbc.get(name);
}

// Read-only query against the world DB in WSL (sudo mysql, the documented local admin path). Returns rows of strings.
export function mysql(sql, o = DEFAULTS) {
  const out = execFileSync('wsl', ['-d', o.wslDistro, '-u', o.wslUser, '--', 'sudo', 'mysql', '--batch', '--skip-column-names', '--raw', o.db],
    { input: sql, maxBuffer: 256 << 20, encoding: 'utf8' });
  return out.split('\n').filter(Boolean).map((l) => l.split('\t'));
}

export function mkdirp(p) { fs.mkdirSync(p, { recursive: true }); return p; }

export function writeJSON(p, v) { mkdirp(path.dirname(p)); fs.writeFileSync(p, JSON.stringify(v, null, 1)); }

export function readJSON(p) { return JSON.parse(fs.readFileSync(p, 'utf8')); }

// Parse the generated catalog migration (shop_offer + shop_bundle_line INSERT rows) without a SQL engine.
export function parseCatalog(file) {
  const text = fs.readFileSync(file, 'utf8');
  const offers = [], lines = [];
  const re = /INSERT INTO `(shop_offer|shop_bundle_line)` \(([^)]*)\) VALUES\s*([\s\S]*?);\s*$/gm;
  let m;
  while ((m = re.exec(text))) {
    const cols = m[2].split(',').map((c) => c.trim().replace(/`/g, ''));
    for (const tuple of tuples(m[3])) {
      const row = Object.fromEntries(cols.map((c, i) => [c, tuple[i]]));
      (m[1] === 'shop_offer' ? offers : lines).push(row);
    }
  }
  return { offers, lines };
}

function* tuples(s) {
  let i = 0;
  while (i < s.length) {
    while (i < s.length && s[i] !== '(') i++;
    if (i >= s.length) return;
    i++;
    const vals = [];
    for (;;) {
      while (s[i] === ' ') i++;
      if (s[i] === "'") {
        let v = '';
        i++;
        for (;;) {
          if (s[i] === '\\') { v += s[i + 1]; i += 2; continue; }
          if (s[i] === "'" && s[i + 1] === "'") { v += "'"; i += 2; continue; }
          if (s[i] === "'") { i++; break; }
          v += s[i++];
        }
        vals.push(v);
      } else {
        let j = i;
        while (s[j] !== ',' && s[j] !== ')') j++;
        const raw = s.slice(i, j).trim();
        vals.push(raw === 'NULL' ? null : raw);
        i = j;
      }
      while (s[i] === ' ') i++;
      if (s[i] === ',') { i++; continue; }
      if (s[i] === ')') { i++; break; }
    }
    yield vals;
  }
}

export const CATEGORY = { 3: 'Convenience', 4: 'Mounts', 5: 'Pets', 6: 'Toys', 8: 'Armor', 9: 'Weapons', 10: 'Spells', 11: 'Misc',
  12: 'TamedPets', 13: 'services', 14: 'guild', 15: 'tomes', 16: 'tokens', 17: 'bundles' };

export function mdxToM2(p) { return p.replace(/\.(mdx|mdl)$/i, '.m2'); }
