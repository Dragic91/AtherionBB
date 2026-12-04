"""Which statement of CoA's SQL set a world value, and which commit wrote that line (a part of manastorm_load_checks.py).

CoA's world database is built as AzerothCore builds one: the base dump (data/sql/base/db_world), then every update file
not yet applied, all directories together sorted by file name (UpdateFetcher.cpp:521-524, PathCompare: filename only),
the modules' db-world directories among them. The archive (data/sql/archive/db_world) is recorded as applied in the base
dump's `updates` table, so the base holds it; its statements are read only to name the upstream commit behind a base
value more precisely.

For a (table, key, field) this finds the last applied statement that sets the field on that key: an INSERT or REPLACE
tuple of the key (every column it lists), or an UPDATE whose SET names the field and whose WHERE pins the key columns
(=, IN, BETWEEN; a key column the WHERE leaves free matches any value). A DELETE of the key is recorded too (a row
CoA removed). The line is the tuple's line, or the line of the statement that names the key, and `git blame` of that
line gives the commit. A commit our AzerothCore checkout also has is upstream AzerothCore (CoA merges upstream with its
hashes); any other is CoA's own.
"""
from __future__ import annotations

import bisect
import collections
import re
import subprocess
from pathlib import Path

KEYS = {
    'creature_template': ('entry',),
    'smart_scripts': ('entryorguid', 'source_type', 'id', 'link'),
    'conditions': ('SourceTypeOrReferenceId', 'SourceGroup', 'SourceEntry', 'SourceId', 'ElseGroup', 'ConditionTypeOrReference',
                   'ConditionTarget', 'ConditionValue1', 'ConditionValue2', 'ConditionValue3'),
    'creature_classlevelstats': ('level', 'class'),
    'creature_template_resistance': ('CreatureID', 'School'),
    'creature_template_model': ('CreatureID', 'Idx'),
    'creature_loot_template': ('Entry', 'Item'),
    'reference_loot_template': ('Entry', 'Item'),
    'spell_threat': ('entry',),
    'coa_boss_flex': ('entry',),   # not indexed (no differences are traced for it): a key for the committed rows
}
TOKEN = re.compile(r"'(?:[^'\\]|\\.|'')*'|\"(?:[^\"\\]|\\.)*\"|`[^`]*`|--[^\n]*|#[^\n]*|/\*.*?\*/|;", re.S)
HEAD = re.compile(r"^\s*(INSERT\s+(?:IGNORE\s+)?INTO|REPLACE\s+(?:INTO\s+)?|UPDATE|DELETE\s+FROM)\s+`?(\w+)`?\.?`?(\w*)`?", re.I)
VAL = re.compile(r"'(?:[^'\\]|\\.|'')*'|\"(?:[^\"\\]|\\.)*\"|-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?|NULL|[(),]|[^\s,()']+", re.I | re.S)


def statements(text):
    """(start offset, statement text) of each ;-terminated statement, quotes and comments respected."""
    out, start = [], 0
    for m in TOKEN.finditer(text):
        if m.group(0) == ';':
            out.append((start, text[start:m.start()]))
            start = m.end()
    if text[start:].strip():
        out.append((start, text[start:]))
    return out


LEAD_COMMENTS = re.compile(r"\A(?:\s+|--[^\n]*|#[^\n]*|/\*.*?\*/)*", re.S)
QCOMMENT = re.compile(r"'(?:[^'\\]|\\.|'')*'|\"(?:[^\"\\]|\\.)*\"|`[^`]*`|(--[^\n]*|#[^\n]*|/\*.*?\*/)", re.S)


def strip_comments(s):
    """Blank every comment, quotes respected (a '--' or '#' inside a string stays), offsets kept."""
    return QCOMMENT.sub(lambda m: ' ' * len(m.group(0)) if m.group(1) else m.group(0), s)


def create_columns(base_dir, table):
    p = base_dir / f'{table}.sql'
    if not p.exists():
        return None
    t = p.read_text(encoding='utf-8', errors='replace')
    m = re.search(r'CREATE TABLE[^(]*\((.*?)\)\s*ENGINE', t, re.S | re.I)
    return [c for c in re.findall(r'^\s*`(\w+)`', m.group(1), re.M)] if m else None


def tuples(values_text, base_off):
    """Each top-level tuple of a VALUES list: (offset of its '(', [raw values])."""
    out, depth, cur, start = [], 0, [], None
    for m in VAL.finditer(values_text):
        tok = m.group(0)
        if tok == '(':
            depth += 1
            if depth == 1:
                cur, start = [], base_off + m.start()
                continue
        elif tok == ')':
            depth -= 1
            if depth == 0:
                out.append((start, cur))
                continue
        if depth >= 1:
            if tok == ',' and depth == 1:
                continue
            if depth == 1:
                cur.append(tok)
            else:
                cur[-1:] = [(cur[-1] if cur else '') + tok]
    return out


def unq(v):
    if v is None:
        return None
    if v.upper() == 'NULL':
        return None
    if v[:1] in "'\"":
        return v[1:-1].replace("''", "'").replace("\\'", "'")
    return v


class Pin:
    """The values a WHERE allows for one key column: literal values and inclusive ranges."""

    def __init__(self):
        self.vals, self.ranges = set(), []

    def __bool__(self):
        return bool(self.vals or self.ranges)

    def __contains__(self, v):
        if v in self.vals:
            return True
        try:
            x = int(v)
        except (TypeError, ValueError):
            return False
        return any(a <= x <= b for a, b in self.ranges)


def where_pins(where, keycols):
    """key column -> Pin of the values the WHERE allows, None when the WHERE leaves it free."""
    pins = {}
    w = strip_comments(where)
    for c in keycols:
        pin = Pin()
        for m in re.finditer(r'`?\b%s\b`?\s*=\s*(-?\d+)' % c, w, re.I):
            pin.vals.add(m.group(1))
        for m in re.finditer(r'`?\b%s\b`?\s+IN\s*\(([^)]*)\)' % c, w, re.I):
            if not re.search(r'\bSELECT\b', m.group(1), re.I):
                pin.vals |= set(re.findall(r'-?\d+', m.group(1)))
        for m in re.finditer(r'`?\b%s\b`?\s+BETWEEN\s+(-?\d+)\s+AND\s+(-?\d+)' % c, w, re.I):
            pin.ranges.append((int(m.group(1)), int(m.group(2))))
        for m in re.finditer(r'`?\b%s\b`?\s*(>=|>|<=|<)\s*(-?\d+)' % c, w, re.I):
            op, n = m.group(1), int(m.group(2))
            pin.ranges.append({'>=': (n, 1 << 62), '>': (n + 1, 1 << 62), '<=': (-(1 << 62), n), '<': (-(1 << 62), n - 1)}[op])
        pins[c] = pin if pin else None
    # a tuple IN: (`a`, `b`) IN ((1, 2), (3, 4)) pins each column it names to the values of its place
    for m in re.finditer(r'\(\s*((?:`?\w+`?\s*,\s*)+`?\w+`?)\s*\)\s+IN\s*\(\s*((?:\(\s*[-\d\s,]+\)\s*,?\s*)+)\)', w, re.I):
        names = [x.strip(' `') for x in m.group(1).split(',')]
        tuples_ = [re.findall(r'-?\d+', t) for t in re.findall(r'\(([^()]*)\)', m.group(2))]
        for i, nm in enumerate(names):
            for c in keycols:
                if c.lower() == nm.lower():
                    pin = pins.get(c) or Pin()
                    pin.vals |= {t[i] for t in tuples_ if i < len(t)}
                    pins[c] = pin
    return pins


def where_other(where, keycols):
    """Equalities the WHERE puts on columns that are not key columns: column -> allowed values (tested against CoA's row)."""
    w = strip_comments(where)
    out = collections.defaultdict(set)
    for m in re.finditer(r'(?<![\w`])`?(\w+)`?\s*=\s*(-?\d+)\b', w):
        if m.group(1).lower() not in (c.lower() for c in keycols):
            out[m.group(1)].add(m.group(2))
    for m in re.finditer(r'(?<![\w`])`?(\w+)`?\s+IN\s*\(([-\d\s,]+)\)', w, re.I):
        if m.group(1).lower() not in (c.lower() for c in keycols):
            out[m.group(1)] |= set(re.findall(r'-?\d+', m.group(2)))
    return dict(out)


class Index:
    """events[(table, key tuple)] -> [(order, path, line, op, fields or None)], and pattern events for UPDATE/DELETE."""

    def __init__(self, ref: Path, tables):
        self.ref = ref
        self.tables = set(tables)
        self.rows = collections.defaultdict(list)      # (table, key) -> events from INSERT/REPLACE tuples
        self.patterns = collections.defaultdict(list)  # table -> [(order, path, line_of_stmt, op, fields, pins, text, stmt_off, file_text_id)]
        self.texts = {}
        base = ref / 'data' / 'sql' / 'base' / 'db_world'
        self.columns = {t: create_columns(base, t) for t in self.tables}
        files = []
        for p in sorted(base.glob('*.sql')):
            files.append((0, '', p))
        roots = [ref / 'data' / 'sql' / d for d in ('updates/db_world', 'updates/pending_db_world', 'custom/db_world')]
        roots += [p for p in (ref / 'modules').glob('*/data/sql/db-world')] + [p for p in (ref / 'modules').glob('*/sql/world')]
        for r in roots:
            for p in r.rglob('*.sql'):
                files.append((2, p.name, p))
        for p in (ref / 'data' / 'sql' / 'archive' / 'db_world').rglob('*.sql'):
            files.append((1, p.name, p))
        files.sort(key=lambda x: (x[0], x[1], str(x[2])))
        names = [t.encode() for t in self.tables]
        for order, (tier, name, p) in enumerate(files):
            b = p.read_bytes()
            if not any(n in b for n in names):
                continue
            text = b.decode('utf-8', 'replace')
            rel = p.relative_to(ref).as_posix()
            nl = [mm.start() for mm in re.finditer(chr(10), text)]
            line_of = (lambda off, nl=nl: bisect.bisect_right(nl, off) + 1)
            for off, st in statements(text):
                body = LEAD_COMMENTS.sub('', st, count=1)   # past every leading comment, however long
                off, st = off + len(st) - len(body), body
                m = HEAD.match(st[:400])
                if not m:
                    continue
                table = (m.group(3) or m.group(2)).lower() if m.group(3) else m.group(2).lower()
                if table not in self.tables:
                    continue
                op = m.group(1).split()[0].upper()
                keycols = KEYS[table]
                if op in ('INSERT', 'REPLACE'):
                    cm = re.match(r'[^(]*?`?%s`?\s*\(([^)]*)\)\s*VALUES' % table, st, re.S | re.I)
                    cols = [c.strip(' `\n\r\t') for c in cm.group(1).split(',')] if cm else self.columns.get(table)
                    if not cols:
                        continue
                    vpos = re.search(r'\bVALUES\b', st, re.I)
                    if not vpos:
                        continue   # INSERT ... SELECT: not keyed by literal tuples
                    idx = [cols.index(c) if c in cols else None for c in keycols]
                    for toff, vals in tuples(strip_comments(st[vpos.end():]), off + vpos.end()):
                        key = tuple(unq(vals[i]) if i is not None and i < len(vals) else None for i in idx)
                        self.rows[(table, key)].append(((tier, name, order), rel, line_of(toff), op, None if not cm else tuple(cols),
                                                        dict(zip(cols, (unq(v) for v in vals)))))
                elif op == 'UPDATE':
                    sm = re.search(r'\bSET\b(.*?)(\bWHERE\b(.*))?$', st, re.S | re.I)
                    if not sm:
                        continue
                    fields = tuple(f.lower() for f in re.findall(r'`?(\w+)`?\s*=(?!=)', strip_comments(sm.group(1))))
                    where = sm.group(3) or ''
                    pins = dict(where_pins(where, keycols), __other__=where_other(where, keycols))
                    self._add_pattern(table, ((tier, name, order), rel, off, op, fields, pins, st, line_of))
                else:   # DELETE
                    wm = re.search(r'\bWHERE\b(.*)$', st, re.S | re.I)
                    pins = dict(where_pins(wm.group(1) if wm else '', keycols), __other__=where_other(wm.group(1) if wm else '', keycols))
                    self._add_pattern(table, ((tier, name, order), rel, off, 'DELETE', (), pins, st, line_of))

    def _add_pattern(self, table, pat):
        first = pat[5].get(KEYS[table][0])  # pins: key column -> Pin, and '__other__' -> the other equalities
        if first is None or first.ranges:
            self.patterns[(table, None)].append(pat)   # free or ranged: tested against every key
        else:
            for v in first.vals:
                self.patterns[(table, v)].append(pat)

    def _other_ok(self, pins, fields, row):
        """The WHERE's equalities on other columns hold on the row (CoA's final row: a column the statement itself sets is not tested)."""
        for col, vals in (pins.get('__other__') or {}).items():
            if col.lower() in fields:
                continue
            v = next((row[k] for k in row if k.lower() == col.lower()), None)
            if v is not None and str(v) not in vals:
                return False
        return True

    def _match(self, pins, key, keycols):
        for c, v in zip(keycols, key):
            allowed = pins.get(c)
            if allowed is not None and (v is None or str(v) not in allowed):
                return False
        return True

    def events(self, table, key, field=None, row=None):
        """Every applied (tier 0 and 2) and archived (tier 1) statement touching (table, key)[, field], in order."""
        keycols = KEYS[table]
        key = tuple(None if k is None else str(k) for k in key)
        out = []
        for ev in self.rows.get((table, key), []):
            order, rel, line, op, cols, vals = ev
            if field is None or cols is None or field.lower() in (c.lower() for c in cols):
                out.append((order, rel, line, op, vals))
        for order, rel, off, op, fields, pins, st, line_of in self.patterns.get((table, key[0]), []) + self.patterns.get((table, None), []):
            if op == 'UPDATE' and field is not None and field.lower() not in fields:
                continue
            if op == 'DELETE' and field is not None:
                continue   # a field's value comes from what inserts or updates it; a delete only removes a row
            pinned = any(v is not None for c, v in pins.items() if c != '__other__')
            if pinned and not self._match(pins, key, keycols) or (row and not self._other_ok(pins, fields, row)):
                continue
            if not pinned and op == 'DELETE' and re.search(r'\bWHERE\b', st, re.I):
                continue   # a delete by other columns: not this key's
            # the line naming the key inside the statement, else the statement's first line
            line = line_of(off + len(st) - len(st.lstrip()))
            k0 = key[0]
            if k0 is not None:
                mm = re.search(r'(?<![\w.])%s(?![\w.])' % re.escape(str(k0)), st)
                if mm:
                    line = line_of(off + mm.start())
            out.append((order, rel, line, op + ('' if pinned else ' (WHERE pins no key)'), None))
        out.sort(key=lambda e: e[0])
        return out

    def last_setter(self, table, key, field=None, row=None):
        """The last applied statement that sets the field (or inserts the row), keyed statements first; an UPDATE whose
        WHERE pins no key, applied after it, is returned beside it, as it may have set the value too."""
        ev = self.events(table, key, field, row)
        applied = [e for e in ev if e[0][0] != 1 and e[3] != 'DELETE']
        keyed = [e for e in applied if 'pins no key' not in e[3]]
        if field is None:   # a row: the statement that made it
            keyed = [e for e in keyed if e[3] in ('INSERT', 'REPLACE')] or keyed
        win = keyed[-1] if keyed else (applied[-1] if applied else None)
        later_free = [e for e in applied if 'pins no key' in e[3] and (not keyed or e[0] > keyed[-1][0])]
        arch = [e for e in ev if e[0][0] == 1 and e[3] != 'DELETE']
        return win, later_free, (arch[-1] if arch else None), ev

    def last_delete(self, table, key, row=None):
        ev = [e for e in self.events(table, key, None, row) if e[0][0] != 1]
        dels = [e for e in ev if e[3].startswith('DELETE')]
        ins = [e for e in ev if not e[3].startswith('DELETE')]
        return dels[-1] if dels and (not ins or dels[-1][0] > ins[-1][0]) else None


class Blame:
    def __init__(self, ref: Path, ours: Path):
        self.ref, self.ours = ref, ours
        self.cache, self.subject, self.upstream = {}, {}, {}

    def line(self, rel, line):
        if rel not in self.cache:
            out = subprocess.run(['git', '-C', str(self.ref), 'blame', '--line-porcelain', '--', rel], capture_output=True)
            commits, cur = [], None
            for ln in out.stdout.decode('utf-8', 'replace').split('\n'):
                if re.match(r'^[0-9a-f]{40} \d+ \d+', ln):
                    cur = ln[:40]
                elif ln.startswith('\t'):
                    commits.append(cur)
            self.cache[rel] = commits
        c = self.cache[rel]
        return c[line - 1] if 0 < line <= len(c) else None

    def describe(self, commit):
        if commit not in self.subject:
            s = subprocess.run(['git', '-C', str(self.ref), 'log', '-1', '--format=%h %ad %s', '--date=short', commit],
                               capture_output=True, text=True, encoding='utf-8', errors='replace').stdout.strip()
            self.subject[commit] = s
            self.upstream[commit] = subprocess.run(['git', '-C', str(self.ours), 'cat-file', '-e', commit + '^{commit}'],
                                                   capture_output=True).returncode == 0
        return self.subject[commit], self.upstream[commit]
