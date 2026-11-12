// Read-only MPQ (v1/v2) reader for the 3.3.5a client + Ascension patches (port of tools/assets/mpq_read.py) and the
// client's archive load order (port of launcher/tools/extract-client-art.py load_key/archives). The client is opened
// read-only; unsupported compressions fall back to mpqcli (explicit path, tools/mpqcli/<version>).
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import zlib from 'node:zlib';
import { execFileSync } from 'node:child_process';
import Bunzip from 'seek-bzip';

const CRYPT = (() => {
  let seed = 0x00100001;
  const tab = new Uint32Array(0x500);
  for (let i1 = 0; i1 < 0x100; i1++) {
    let i2 = i1;
    for (let k = 0; k < 5; k++) {
      seed = (seed * 125 + 3) % 0x2AAAAB;
      const t1 = (seed & 0xFFFF) << 16;
      seed = (seed * 125 + 3) % 0x2AAAAB;
      const t2 = seed & 0xFFFF;
      tab[i2] = (t1 | t2) >>> 0;
      i2 += 0x100;
    }
  }
  return tab;
})();

export function mhash(s, kind) {
  let s1 = 0x7FED7FED, s2 = 0xEEEEEEEE;
  const up = s.toUpperCase();
  for (let i = 0; i < up.length; i++) {
    const ch = up.charCodeAt(i) & 0xFF;
    const v = CRYPT[(kind << 8) + ch];
    s1 = (v ^ ((s1 + s2) >>> 0)) >>> 0;
    s2 = (ch + s1 + s2 + ((s2 << 5) >>> 0) + 3) >>> 0;
  }
  return s1 >>> 0;
}

function decrypt(buf, key) {
  const out = Buffer.from(buf);
  const n = out.length >> 2;
  let seed = 0xEEEEEEEE;
  key >>>= 0;
  for (let i = 0; i < n; i++) {
    seed = (seed + CRYPT[0x400 + (key & 0xFF)]) >>> 0;
    const ch = (out.readUInt32LE(i * 4) ^ ((key + seed) >>> 0)) >>> 0;
    key = ((((~key) << 0x15) + 0x11111111) | (key >>> 0x0B)) >>> 0;
    seed = (ch + seed + ((seed << 5) >>> 0) + 3) >>> 0;
    out.writeUInt32LE(ch, i * 4);
  }
  return out;
}

class Unsupported extends Error {}

export class MPQ {
  constructor(file) {
    this.file = file;
    this.fd = fs.openSync(file, 'r');
    let off = 0;
    const head = Buffer.alloc(44);
    for (;;) {
      if (fs.readSync(this.fd, head, 0, 44, off) < 32) throw new Error('no MPQ header ' + file);
      if (head.toString('latin1', 0, 4) === 'MPQ\x1a') break;
      off += 512;
    }
    this.base = off;
    const hsize = head.readUInt32LE(4), ver = head.readUInt16LE(12), shift = head.readUInt16LE(14);
    const htOff = head.readUInt32LE(16), btOff = head.readUInt32LE(20), htN = head.readUInt32LE(24), btN = head.readUInt32LE(28);
    let htHi = 0, btHi = 0;
    if (ver >= 1 && hsize >= 44) { htHi = head.readUInt16LE(40); btHi = head.readUInt16LE(42); }
    this.sector = 512 << shift;
    const ht = decrypt(this.#read(off + htHi * 2 ** 32 + htOff, htN * 16), mhash('(hash table)', 3));
    const bt = decrypt(this.#read(off + btHi * 2 ** 32 + btOff, btN * 16), mhash('(block table)', 3));
    this.hashes = new Map();
    for (let i = 0; i < htN; i++) {
      const a = ht.readUInt32LE(i * 16), b = ht.readUInt32LE(i * 16 + 4), loc = ht.readUInt16LE(i * 16 + 8);
      const blk = ht.readUInt32LE(i * 16 + 12);
      if (blk >= 0xFFFFFFFE) continue;
      const k = a + ':' + b;
      if (!this.hashes.has(k)) this.hashes.set(k, []);
      this.hashes.get(k).push([loc, blk]);
    }
    this.blocks = [];
    for (let i = 0; i < btN; i++) this.blocks.push([bt.readUInt32LE(i * 16), bt.readUInt32LE(i * 16 + 4), bt.readUInt32LE(i * 16 + 8), bt.readUInt32LE(i * 16 + 12)]);
  }

  #read(pos, n) {
    const b = Buffer.alloc(n);
    fs.readSync(this.fd, b, 0, n, pos);
    return b;
  }

  find(name) {
    const c = this.hashes.get(mhash(name, 1) + ':' + mhash(name, 2));
    if (!c) return null;
    let blk = (c.find(([l]) => l === 0) || c.find(([l]) => l === 0x409) || c[0])[1];
    const [, , , flags] = this.blocks[blk] || [];
    if (!flags || !(flags & 0x80000000)) return null;
    if (flags & 0x02000000) return null; // delete marker
    return blk;
  }

  has(name) { return this.find(name) !== null; }

  read(name) {
    const blk = this.find(name);
    if (blk === null) return null;
    const [boff, csize, usize, flags] = this.blocks[blk];
    if (flags & 0x100) throw new Unsupported('PKWARE implode');
    let key = null;
    if (flags & 0x10000) {
      key = mhash(name.replace(/\//g, '\\').split('\\').pop(), 3);
      if (flags & 0x20000) key = ((key + boff) ^ usize) >>> 0;
    }
    const raw = this.#read(this.base + boff, csize);
    const compressed = !!(flags & 0x200);
    if (flags & 0x1000000 || (!compressed && !key)) {
      let r = key ? decrypt(raw, key) : raw;
      return compressed && r.length < usize ? dec(r, usize) : r.subarray(0, usize);
    }
    const nsec = Math.ceil(usize / this.sector);
    let offs;
    if (compressed) {
      let tbl = raw.subarray(0, (nsec + 1) * 4);
      if (key) tbl = decrypt(tbl, (key - 1) >>> 0);
      offs = [];
      for (let i = 0; i <= nsec; i++) offs.push(tbl.readUInt32LE(i * 4));
    } else {
      offs = [];
      for (let i = 0; i < nsec; i++) offs.push(Math.min(i * this.sector, csize));
      offs.push(csize);
    }
    const parts = [];
    for (let i = 0; i < nsec; i++) {
      let chunk = raw.subarray(offs[i], offs[i + 1]);
      if (key) chunk = decrypt(chunk, (key + i) >>> 0);
      const want = Math.min(this.sector, usize - i * this.sector);
      parts.push(compressed && chunk.length < want ? dec(chunk, want) : chunk.subarray(0, want));
    }
    return Buffer.concat(parts);
  }
}

function dec(chunk, want) {
  const m = chunk[0], body = chunk.subarray(1);
  if (m === 0x02) return zlib.inflateSync(body);
  if (m === 0x10) return Bunzip.decode(body);
  throw new Unsupported('compression mask 0x' + m.toString(16));
}

export function loadKey(rel) {
  const parts = rel.replace(/\\/g, '/').split('/');
  const name = parts.at(-1).toLowerCase().replace(/\.[^.]+$/, '');
  const inLocale = parts.length > 1;
  const base = ['common', 'common-2', 'expansion', 'lichking'];
  const loc = ['backup-%', 'base-%', 'locale-%', 'speech-%', 'expansion-locale-%', 'expansion-speech-%', 'lichking-locale-%', 'lichking-speech-%'];
  const generic = inLocale ? name.replace(parts.at(-2).toLowerCase(), '%') : name;
  if (!inLocale && base.includes(name)) return [0, base.indexOf(name), ''];
  if (inLocale && loc.includes(generic)) return [1, loc.indexOf(generic), ''];
  const numbered = { patch: 0, 'patch-%': 1, 'patch-2': 2, 'patch-%-2': 3, 'patch-3': 4, 'patch-%-3': 5, 'patch-4': 6, 'patch-5': 7 };
  if (generic in numbered) return [2, numbered[generic], ''];
  return [3, 0, name];
}

function cmpKey(a, b) {
  for (let i = 0; i < 3; i++) if (a[i] !== b[i]) return a[i] < b[i] ? -1 : 1;
  return 0;
}

export function archiveList(client) {
  const data = path.join(client, 'Data');
  const found = [];
  for (const e of fs.readdirSync(data, { withFileTypes: true })) {
    if (e.isFile() && /\.mpq$/i.test(e.name)) found.push(e.name);
    else if (e.isDirectory() && /^[a-z]{2}[A-Z]{2}$/.test(e.name)) {
      for (const f of fs.readdirSync(path.join(data, e.name))) if (/\.mpq$/i.test(f)) found.push(e.name + '/' + f);
    }
  }
  return found.sort((a, b) => cmpKey(loadKey(a), loadKey(b)));
}

// The client file system: highest-priority archive wins.
export class ClientFS {
  constructor(client, mpqcli) {
    this.client = client;
    this.mpqcli = mpqcli;
    this.rels = archiveList(client);
    this.arcs = this.rels.map((r) => { try { return new MPQ(path.join(client, 'Data', r)); } catch { return null; } });
    this.cache = new Map();
  }

  which(name) {
    name = name.replace(/\//g, '\\');
    for (let i = this.arcs.length - 1; i >= 0; i--) if (this.arcs[i] && this.arcs[i].has(name)) return i;
    return -1;
  }

  exists(name) { return this.which(name) >= 0; }

  archiveOf(name) { const i = this.which(name); return i < 0 ? null : this.rels[i]; }

  read(name) {
    name = name.replace(/\//g, '\\');
    const k = name.toLowerCase();
    if (this.cache.has(k)) return this.cache.get(k);
    const i = this.which(name);
    if (i < 0) return null;
    let data;
    try {
      data = this.arcs[i].read(name);
    } catch (e) {
      data = this.#mpqcli(this.rels[i], name);
    }
    if (this.cache.size > 400) this.cache.clear();
    this.cache.set(k, data);
    return data;
  }

  #mpqcli(rel, name) {
    if (!this.mpqcli) return null;
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'bb-mpq-'));
    try {
      execFileSync(this.mpqcli, ['extract', '-f', name, '-o', tmp, path.join(this.client, 'Data', rel)], { stdio: 'pipe' });
      const walk = (d) => fs.readdirSync(d, { withFileTypes: true }).flatMap((e) => e.isDirectory() ? walk(path.join(d, e.name)) : [path.join(d, e.name)]);
      const f = walk(tmp)[0];
      return f ? fs.readFileSync(f) : null;
    } catch {
      return null;
    } finally {
      fs.rmSync(tmp, { recursive: true, force: true });
    }
  }
}
