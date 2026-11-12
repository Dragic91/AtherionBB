// WDBC reader (3.3.5a client DBFilesClient\*.dbc). Rows are Uint32 arrays; strings and floats via helpers.
export class DBC {
  constructor(buf, name = '') {
    if (!buf || buf.toString('latin1', 0, 4) !== 'WDBC') throw new Error('not WDBC: ' + name);
    this.name = name;
    this.buf = buf;
    this.n = buf.readUInt32LE(4);
    this.fields = buf.readUInt32LE(8);
    this.size = buf.readUInt32LE(12);
    this.ssize = buf.readUInt32LE(16);
    this.sbase = 20 + this.n * this.size;
    this.index = new Map();
    for (let i = 0; i < this.n; i++) this.index.set(buf.readUInt32LE(20 + i * this.size), i);
  }

  has(id) { return this.index.has(id); }

  row(id) {
    const i = this.index.get(id);
    return i === undefined ? null : new Row(this, 20 + i * this.size);
  }

  *rows() { for (let i = 0; i < this.n; i++) yield new Row(this, 20 + i * this.size); }
}

class Row {
  constructor(dbc, off) { this.d = dbc; this.off = off; }
  u(i) { return this.d.buf.readUInt32LE(this.off + i * 4); }
  i(i) { return this.d.buf.readInt32LE(this.off + i * 4); }
  f(i) { return this.d.buf.readFloatLE(this.off + i * 4); }
  s(i) {
    const o = this.d.sbase + this.u(i);
    const e = this.d.buf.indexOf(0, o);
    return this.d.buf.toString('utf8', o, e);
  }
}
