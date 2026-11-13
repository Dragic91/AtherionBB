// Creature display ids for Ascension-custom creatures that are not in our bb_world (vanity preview creatures, shapeshift
// skins). Sources, in order (both read-only reference dumps under E:\Bronzebeard\refs-data, see refs/sources.md):
//   1. hertigservices__ascension-data cachedata/by-mode/warcraft-reborn/creaturecache.tsv.gz  (players' client WDB
//      caches, SMSG_CREATURE_QUERY_RESPONSE: modelid1..4)
//   2. hertigservices__exiles-db-export tables/creature.csv.gz (db.exil.es coa_db snapshot 2026-09-13: display_ids[])
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';

let WDB = null, EXILES = null;

function load(refs) {
  if (WDB) return;
  WDB = new Map(); EXILES = new Map();
  const wdbFile = path.join(refs, 'hertigservices__ascension-data', 'cachedata', 'by-mode', 'warcraft-reborn', 'creaturecache.tsv.gz');
  if (fs.existsSync(wdbFile)) {
    const lines = zlib.gunzipSync(fs.readFileSync(wdbFile)).toString('utf8').split('\n');
    const head = lines[0].split('\t');
    const ix = ['modelid1', 'modelid2', 'modelid3', 'modelid4'].map((c) => head.indexOf(c));
    for (const l of lines.slice(1)) {
      const c = l.split('\t');
      if (c.length < head.length - 4) continue;
      WDB.set(+c[0], { name: c[1], displays: ix.map((i) => +c[i]).filter(Boolean) });
    }
  }
  const exFile = path.join(refs, 'hertigservices__exiles-db-export', 'tables', 'tables', 'creature.csv.gz');
  if (fs.existsSync(exFile)) {
    const lines = zlib.gunzipSync(fs.readFileSync(exFile)).toString('utf8').split('\n');
    // id, ?, {}, {}, {display_ids}, ?, ?, model_id, bool, name, ...
    const re = /^(\d+),[^,]*,\{[^}]*\},\{[^}]*\},\{([^}]*)\},[^,]*,[^,]*,(\d*),[tf],("(?:[^"]|"")*"|[^,]*)/;
    for (const l of lines.slice(1)) {
      const m = re.exec(l);
      if (m) EXILES.set(+m[1], { name: m[4].replace(/^"|"$/g, '').replace(/""/g, '"'), displays: m[2].split(',').filter(Boolean).map(Number) });
    }
  }
}

/** [{ source, name, displays }] for a creature entry from the reference dumps (may be empty). */
export function refCreature(refs, entry) {
  load(refs);
  const out = [];
  const w = WDB.get(entry);
  if (w) out.push({ source: 'wdb-cache', ...w });
  const e = EXILES.get(entry);
  if (e) out.push({ source: 'exiles-db', ...e });
  return out;
}

export function refStats(refs) { load(refs); return { wdb: WDB.size, exiles: EXILES.size }; }
