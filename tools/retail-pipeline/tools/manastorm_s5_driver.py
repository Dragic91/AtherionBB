"""Manastorm S5.1 and B8: apply the S5 migrations on the scratch realm, roll them back, apply them again, and prove each time
that the rows written are the plan's (docs/manastorm/data/counts.tsv) and that every other row of every table they touch is
byte for byte what it was (MANASTORM_TEST_PLAN.md B8, S5.1; MANASTORM_DATABASE_MIGRATIONS.md "Rules": a backup first).

  python -I manastorm_s5_driver.py check        offline: the rollbacks' keys are exactly the rows counts.tsv says each migration
                                                writes, each apply file's INSERTs hold that many rows, and the B8 comparison
                                                catches a changed, a missing and an extra row (its self test)
  python -I manastorm_s5_driver.py preflight    read-only on the scratch realm: the schema is a scratch one, the realm is
                                                stopped, every table and column the migrations write exists, and none of the
                                                migrations' keys is there yet (or all are: applied already)
  python -I manastorm_s5_driver.py run --realm-free
                                                S5.1 on the scratch world database: backup (mysqldump, sha256), B8's dumps
                                                before, then apply 03..08 / counts / B8, roll back 08..03 / counts / every
                                                table equal to before, apply again / counts / B8. Leaves the migrations applied.
                                                Writes docs/manastorm/data/s5_1_run.tsv.
  python -I manastorm_s5_driver.py restore <backup folder> --realm-free
                                                loads the backup into the scratch world database (after its sha256 is checked)
  --mutate b8 | count | width                   with check: one fault in the comparison's input (must fail; writes nothing)

The scratch realm is agent 5's: run and restore refuse unless --realm-free says agent 5 has freed it, and refuse while its
worldserver runs. The target is read from scratch-realm/configs/worldserver.conf and must be a schema named ms_scratch_*:
nothing here can reach the live realm's databases. The login lives in a temporary file only while mysql.exe reads it; no
credential is printed or written.
"""
from __future__ import annotations

import argparse
import collections
import datetime
import hashlib
import os
import re
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))
import manastorm_load_checks as lc  # noqa: E402

REPO = HERE.parents[2]
DATA = REPO / 'docs' / 'manastorm' / 'data'
MIG = REPO / 'server' / 'sql' / 'manastorm'
SCRATCH = lc.WORKSPACE / 'scratch-realm'
SCRATCH_CONF = SCRATCH / 'configs' / 'worldserver.conf'
SCRATCH_PORT = 8095
BACKUPS = lc.WORKSPACE / 'backups'
MYSQLDUMP = lc.MYSQL.parent / 'mysqldump.exe'
MODULE_SCHEMA = REPO / 'server' / 'mod-atherion-runs' / 'data' / 'sql' / 'db-world' / 'atherion_runs.sql'


# ------------------------------------------------------------------------------------------------------- the migrations
def migrations():
    """[(tag, name, apply path, rollback path)] in the S5 order. A tag is the step's number, or the number and a letter for a step's
    later migration (03b, 03c: after 03, in that order); the files sort in that order by name ('_' sorts before a letter)."""
    out = []
    for p in sorted((MIG / 'apply').glob('*.sql')):
        m = re.match(r'(\d+[a-z]?)_(\w+)\.sql$', p.name)
        if not m:
            raise SystemExit(f'{p.name}: not a migration name (NN_name.sql or NNx_name.sql)')
        out.append((m.group(1), m.group(2), p, MIG / 'rollback' / p.name))
    return out


def sql_strings(text):
    """the SQL string literals of a tuple list, unescaped as manastorm_s5_migrate.esc escapes them (NULL as None)."""
    out, i, n = [], 0, len(text)
    rx = re.compile(r"'((?:[^'\\]|\\.)*)'|NULL")
    for m in rx.finditer(text):
        if m.group(0) == 'NULL':
            out.append(None)
        else:
            out.append(re.sub(r'\\(.)', lambda x: {'n': '\n', 'r': '\r', '0': '\0'}.get(x.group(1), x.group(1)), m.group(1)))
    return out


def own_keys(rollback):
    """table -> (key columns, [key tuples]) from a rollback file's DELETE ... WHERE (cols) IN ((...), ...)."""
    out = {}
    text = rollback.read_text(encoding='utf-8')
    for m in re.finditer(r'DELETE FROM `(\w+)` WHERE \(([^)]*)\) IN \((.*?)\);\n', text, re.S):
        cols = tuple(re.findall(r'`(\w+)`', m.group(2)))
        vals = sql_strings(m.group(3))
        keys = [tuple(vals[i:i + len(cols)]) for i in range(0, len(vals), len(cols))]
        t = out.setdefault(m.group(1), (cols, []))
        t[1].extend(keys)
    return out


def insert_rows(apply_):
    """table -> rows in an apply file's INSERTs (each VALUES tuple is one line, '(' to '),' or ');')."""
    out = {}
    text = apply_.read_text(encoding='utf-8')
    for m in re.finditer(r'INSERT INTO `(\w+)` \([^)]*\) VALUES\n(.*?);\n', text, re.S):
        out[m.group(1)] = out.get(m.group(1), 0) + len(re.findall(r"^\(", m.group(2), re.M))
    return out


def planned():
    """(migration, table) -> rows written, from counts.tsv"""
    return {(r['migration'], r['table']): int(r['rows written']) for r in lc.read_tsv(DATA / 'counts.tsv')
            if r['rows written'] not in ('', '0')}


def value_check(mutate=None):
    """offline (main's S5 decision): every value of every apply file fits our column, by the types recorded in
    data/s5_column_types.tsv (manastorm_s5_migrate.py writes them from information_schema and the module's schema)."""
    import manastorm_s5_migrate as mig
    types = {(r['table'], r['column']): r for r in lc.read_tsv(DATA / 's5_column_types.tsv')}
    fails, n, done = [], 0, False
    for _, _, ap, _ in migrations():
        text = ap.read_text(encoding='utf-8')
        for m in re.finditer(r'INSERT INTO `(\w+)` \(([^)]*)\) VALUES\n(.*?);\n', text, re.S):
            t, cols = m.group(1), re.findall(r'`(\w+)`', m.group(2))
            for ln in m.group(3).split('\n'):
                vals = sql_strings(ln)
                if len(vals) != len(cols):
                    fails.append(f'{ap.name} {t}: a row of {len(vals)} values for {len(cols)} columns')
                    continue
                if mutate == 'width' and t == 'item_template' and not done:
                    done = True
                    c = next(c for c in cols if types[(t, c)]['data_type'] == 'varchar')
                    vals[cols.index(c)] = 'x' * (int(types[(t, c)]['max_chars']) + 1)
                    print(f'mutation: {ap.name} item_template.{c} one character past its width')
                n += 1
                for c, v in zip(cols, vals):
                    ty = types.get((t, c))
                    why = 'no column type recorded (s5_column_types.tsv)' if ty is None else mig.fits(v, ty)
                    if why:
                        fails.append(f'{ap.name} {t}.{c} = {str(v)[:30]!r}: {why}')
    print(f'values: {n} rows checked against s5_column_types.tsv, {len(fails)} do not fit')
    return fails


# ---------------------------------------------------------------------------------------------------------------- B8
def b8_compare(before, after, own, label):
    """before / after: [(key tuple, line)] for one table; own: the migration's keys. Equal when every row outside own keys is the
    same line, the same number of times; returns the failures."""
    fails = []
    b = sorted(line for k, line in before if k not in own)
    a = sorted(line for k, line in after if k not in own)
    if hashlib.sha256('\n'.join(b).encode()).hexdigest() != hashlib.sha256('\n'.join(a).encode()).hexdigest():
        bs, as_ = set(b), set(a)
        fails.append(f'{label}: {len(bs - as_)} rows changed or gone, {len(as_ - bs)} rows changed or added, outside the migration\'s keys')
    return fails


def selftest(mutate=None):
    """the comparison on synthetic dumps: equal ones pass, and a changed, a missing and an extra row each fail."""
    own = {('2',)}
    base = [(('1',), '1\ta'), (('2',), '2\tmine'), (('3',), '3\tc')]
    fails = []
    if b8_compare(base, [(('1',), '1\ta'), (('3',), '3\tc')], own, 'equal outside own keys'):
        fails.append('self test: a dump equal outside the migration\'s keys did not compare equal')
    for name, after in (('changed', [(('1',), '1\tX'), (('3',), '3\tc')]), ('missing', [(('3',), '3\tc')]),
                        ('extra', base + [(('4',), '4\td')])):
        if mutate == 'b8' and name == 'changed':
            after = base
            print('mutation: the B8 self test\'s changed row is not changed')
        if not b8_compare(base, after, own, name):
            fails.append(f'self test: a {name} row outside the migration\'s keys compared equal')
    return fails


# --------------------------------------------------------------------------------------------------------- the scratch
class Scratch(lc.Db):
    """the scratch realm's world database; refuses any schema not named ms_scratch_*."""

    def __init__(self):
        info = None
        for ln in open(SCRATCH_CONF, encoding='utf-8', errors='replace'):
            m = re.match(r'\s*WorldDatabaseInfo\s*=\s*"([^"]*)"', ln)
            if m:
                info = m.group(1)
        host, port, user, pw, self.schema = info.split(';')
        if not self.schema.startswith('ms_scratch_'):
            raise SystemExit(f'refused: the scratch config names schema {self.schema}, not a scratch one')
        self._secret = [s for s in (user, pw) if s]
        fd, self._path = tempfile.mkstemp(suffix='.cnf')
        with os.fdopen(fd, 'w') as f:
            f.write(f'[client]\nuser={user}\npassword={pw}\nhost={host}\nport={port}\n')
        super().__init__([f'--defaults-extra-file={self._path}', '--protocol=TCP'])

    def redact(self, text):
        for s in self._secret:
            text = text.replace(s, '<redacted>')
        return text

    def query(self, sql, database=None):
        try:
            return super().query(sql, database or self.schema)
        except RuntimeError as e:
            raise RuntimeError(self.redact(str(e))) from None

    def source(self, path):
        with open(path, 'rb') as f:
            p = subprocess.run([str(lc.MYSQL)] + self.args + ['--default-character-set=utf8mb4', self.schema], stdin=f, capture_output=True)
        if p.returncode:
            raise RuntimeError(f'{path.name}: ' + self.redact(p.stderr.decode('utf-8', 'replace')[:400]))

    def dump(self, path):
        p = subprocess.run([str(MYSQLDUMP)] + self.args + ['--single-transaction', '--skip-dump-date', '--hex-blob', '--no-tablespaces',
                                                         '--default-character-set=utf8mb4', f'--result-file={path}', self.schema],
                           capture_output=True)
        if p.returncode:
            raise RuntimeError('mysqldump: ' + self.redact(p.stderr.decode('utf-8', 'replace')[:400]))

    def table_rows(self, table, keycols):
        """every row as (key tuple of keycols, its line: each column's bytes in hex), ordered by the primary key."""
        cols = self.columns(self.schema, table)
        pk = [r[0] for r in self.query("SELECT column_name FROM information_schema.key_column_usage WHERE table_schema = "
                                       f"'{self.schema}' AND table_name = '{table}' AND constraint_name = 'PRIMARY' "
                                       'ORDER BY ordinal_position')] or cols
        sel = ', '.join(f"IFNULL(HEX(CAST(`{c}` AS BINARY)), 'N')" for c in cols)
        idx = [cols.index(c) for c in keycols]
        out = []
        for r in self.query(f'SELECT {sel} FROM `{table}` ORDER BY ' + ', '.join(f'`{c}`' for c in pk)):
            key = tuple(None if r[i] == 'N' else bytes.fromhex(r[i]).decode('utf-8', 'surrogateescape') for i in idx)
            out.append((key, '\t'.join(r)))
        return out

    def close(self):
        if os.path.exists(self._path):
            os.unlink(self._path)


def realm_running():
    """the scratch worldserver's process (its PID file, checked to be scratch-realm\\bin's binary) or its world port."""
    why = []
    pid = SCRATCH / 'worldserver.pid'
    if pid.exists():
        try:
            n = int(pid.read_text().split()[0])
            p = subprocess.run(['powershell', '-NoProfile', '-Command', f'(Get-Process -Id {n} -ErrorAction SilentlyContinue).Path'],
                               capture_output=True, text=True)
            if p.stdout.strip().lower() == str(SCRATCH / 'bin' / 'worldserver.exe').lower():
                why.append(f'worldserver {n} runs')
        except (ValueError, IndexError):
            pass
    s = socket.socket()
    s.settimeout(0.5)
    try:
        if s.connect_ex(('127.0.0.1', SCRATCH_PORT)) == 0:
            why.append(f'port {SCRATCH_PORT} answers')
    finally:
        s.close()
    return why


# ------------------------------------------------------------------------------------------------------------ commands
def cmd_check(mutate=None):
    fails = []
    plan = planned()
    seen = set()
    for num, name, ap, rb in migrations():
        if not rb.exists():
            fails.append(f'{ap.name}: no rollback')
            continue
        keys, rows = own_keys(rb), insert_rows(ap)
        for t, (cols, kk) in keys.items():
            n = len(kk)
            if mutate == 'count' and t == 'creature':
                n -= 1
                print('mutation: the creature rollback deletes one key fewer than counts.tsv says the migration writes')
            seen.add((num, t))
            if len(set(kk)) != len(kk):
                fails.append(f'{rb.name} {t}: a key deleted twice')
            if n != plan.get((num, t)):
                fails.append(f'{rb.name} {t}: {n} keys, counts.tsv says {plan.get((num, t))} rows')
            if rows.get(t) != len(kk):
                fails.append(f'{ap.name} {t}: {rows.get(t)} rows inserted, its rollback deletes {len(kk)}')
        for t in rows:
            if t not in keys:
                fails.append(f'{ap.name} {t}: inserted, never deleted by its rollback')
    for k in set(plan) - seen:
        fails.append(f'counts.tsv {k}: rows written but no rollback deletes them')
    fails += value_check(mutate)
    for r in lc.read_tsv(DATA / 's5_dbc_needs.tsv'):   # every DBC id the migrations need has a source (manastorm_s5_migrate.py)
        if r['what has it'] == 'MISSING':
            fails.append(f"s5_dbc_needs.tsv: {r['store']} {r['key (its .dbc key field, or its *_dbc key column)']} has no source")
    fails += selftest(mutate)
    for f in fails:
        print('FAIL', f)
    print(f's5 driver check: {len(migrations())} migrations, {sum(plan.values())} rows, every one deleted by its rollback; '
          'B8 self test ' + ('PASS' if not fails else f'FAIL ({len(fails)})'))
    return 1 if fails else 0


def touched():
    """table -> (key columns, all the migrations' keys)"""
    out = {}
    for _, _, _, rb in migrations():
        for t, (cols, kk) in own_keys(rb).items():
            c, k = out.setdefault(t, (cols, set()))
            if c != cols:
                raise SystemExit(f'{t}: two migrations delete it by different keys ({c}, {cols})')
            k.update(kk)
    return out


def realm_dbc(db):
    """main's S5 decision: the DBC rows the migrations need (data/s5_dbc_needs.tsv) against the target realm's own store, read
    only: its DataDir's dbc files and its world database's *_dbc tables (DBCStores.cpp loads both), plus the rows an apply file
    inserts into a *_dbc table (S5.4's realm migration, 02_dbc, lane ms-dbc1). Returns (missing, soft): missing, a stock or S5.4
    row the realm has not got (run refuses); soft, step 3's spells and the owed ones, which our realm zeroes at load."""
    import manastorm_s5_migrate as mig
    datadir = None
    for ln in open(SCRATCH_CONF, encoding='utf-8', errors='replace'):
        m = re.match(r'\s*DataDir\s*=\s*"([^"]*)"', ln)
        if m:
            datadir = Path(m.group(1))
    if datadir is None or not datadir.is_absolute():
        datadir = (SCRATCH / 'bin' / (datadir or '.')).resolve()
    needs = collections.defaultdict(set)
    src = {}
    for r in lc.read_tsv(DATA / 's5_dbc_needs.tsv'):
        needs[r['store']].add(int(r['key (its .dbc key field, or its *_dbc key column)']))
        src[(r['store'], int(r['key (its .dbc key field, or its *_dbc key column)']))] = (r['what has it'], r['needed by (table.column rows)'])
    have_t = {r[0] for r in db.query(f"SELECT table_name FROM information_schema.tables WHERE table_schema = '{db.schema}'")}
    inserted = collections.defaultdict(set)   # *_dbc rows an apply file writes
    for _, _, ap, _ in migrations():
        text = ap.read_text(encoding='utf-8')
        for m in re.finditer(r'INSERT INTO `(\w+_dbc)` \(([^)]*)\) VALUES\n(.*?);\n', text, re.S):
            cols = re.findall(r'`(\w+)`', m.group(2))
            for ln in m.group(3).split('\n'):
                inserted[m.group(1)].add(tuple(zip(cols, sql_strings(ln))))
    missing, soft = [], []
    for st, keys in sorted(needs.items()):
        field, col = mig.DBC_KEY.get(st, (0, 'ID'))
        got = set()
        p = datadir / 'dbc' / f'{st}.dbc'
        if p.exists():
            got |= mig.dbc_keys(p, field)
        tbl = st.lower() + '_dbc'
        if tbl in have_t:
            got |= {int(x) for (x,) in db.query(f'SELECT DISTINCT `{col}` FROM `{tbl}`')}
        for row in inserted.get(tbl, ()):
            v = dict(row).get(col)
            if v is not None:
                got.add(int(v))
        for k in sorted(keys - got):
            what, by = src[(st, k)]
            (soft if what.startswith(('step 3', 'OWED')) else missing).append(f'{st} {k} (needed by {by}; the plan: {what})')
    return missing, soft


def cmd_preflight():
    if cmd_check():
        return 1
    db = Scratch()
    fails, state = [], set()
    try:
        running = realm_running()
        print(f'scratch schema {db.schema}; realm ' + (', '.join(running) if running else 'stopped'))
        missing, soft = realm_dbc(db)
        for m in missing:
            fails.append(f'the realm\'s DBC store lacks {m}: install S5.4\'s realm rows (02_dbc) before a run')
        print(f'DBC needs: {len(missing)} stock or S5.4 rows missing in the realm\'s store; {len(soft)} spells step 3 or the owed '
              'list brings (zeroed at load until then)')
        have = {r[0] for r in db.query(f"SELECT table_name FROM information_schema.tables WHERE table_schema = '{db.schema}'")}
        for t, (cols, keys) in sorted(touched().items()):
            if t not in have:
                if t.startswith('atherion_run_'):
                    print(f'{t}: absent; run applies the module\'s schema (S5 step 1) first')
                    continue
                fails.append(f'{t}: absent in {db.schema}')
                continue
            ours = set(db.columns(db.schema, t))
            for m in migrations():
                text = m[2].read_text(encoding='utf-8')
                for mm in re.finditer(r'INSERT INTO `' + t + r'` \(([^)]*)\)', text):
                    miss = set(re.findall(r'`(\w+)`', mm.group(1))) - ours
                    if miss:
                        fails.append(f'{t}: columns {sorted(miss)} absent in {db.schema}')
            present = {k for k, _ in db.table_rows(t, cols)} & keys
            state.add('applied' if len(present) == len(keys) else 'clean' if not present else 'partial')
            print(f'{t}: {len(keys)} keys, {len(present)} present')
    finally:
        db.close()
    if 'partial' in state or len(state) > 1:
        fails.append(f'the migrations\' keys are partly present ({sorted(state)}): restore the backup before a run')
    for f in fails:
        print('FAIL', f)
    print('s5 driver preflight: ' + ('PASS' if not fails else f'FAIL ({len(fails)})') + (f'; state {state.pop()}' if len(state) == 1 else ''))
    return 1 if fails else 0


def cmd_run():
    running = realm_running()
    if running:
        print('refused: the scratch realm runs (' + ', '.join(running) + '); agent 5 stops and frees it')
        return 2
    if cmd_check():
        return 1
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    db = Scratch()
    rows, fails = [], []
    try:
        missing, soft = realm_dbc(db)   # main's S5 decision: no run while the realm's store lacks a row a migration needs
        if missing:
            for m in missing:
                print('missing in the realm\'s DBC store:', m)
            print(f'refused: the realm\'s DBC store lacks {len(missing)} rows the migrations need (S5.4\'s realm rows, 02_dbc, '
                  'go first); nothing changed')
            return 1
        if soft:
            print(f'note: {len(soft)} spells come with step 3 or are owed (s5_pending.tsv); our realm zeroes them at load')
        bdir = BACKUPS / f'manastorm-s5-{stamp}'
        bdir.mkdir(parents=True)
        db.dump(bdir / f'{db.schema}.sql')
        digest = hashlib.sha256((bdir / f'{db.schema}.sql').read_bytes()).hexdigest()
        (bdir / 'SHA256SUMS').write_text(f'{digest}  {db.schema}.sql\n', encoding='utf-8')
        print(f'backup: {bdir} ({digest[:12]})')
        have = {r[0] for r in db.query(f"SELECT table_name FROM information_schema.tables WHERE table_schema = '{db.schema}'")}
        if not {'atherion_run_smart_scripts', 'atherion_run_smart_index'} <= have:
            text = MODULE_SCHEMA.read_text(encoding='utf-8')
            stm = [s for s in re.split(r';\s*\n', text) if s.strip() and not all(ln.startswith('--') or not ln.strip() for ln in s.split('\n'))]
            if any(not re.search(r'^\s*CREATE TABLE IF NOT EXISTS', s, re.M) for s in stm):
                raise SystemExit(f'refused: {MODULE_SCHEMA.name} holds a statement other than CREATE TABLE IF NOT EXISTS')
            db.source(MODULE_SCHEMA)
            print('step 1: the module\'s schema applied (CREATE TABLE IF NOT EXISTS only)')
        tt = touched()
        before = {t: db.table_rows(t, c) for t, (c, _) in tt.items()}
        for t, (c, keys) in tt.items():
            if {k for k, _ in before[t]} & keys:
                raise SystemExit(f'refused: {t} holds keys a migration writes before the run: restore a clean backup first')
        plan = planned()

        def counts(cycle):
            for (num, t), n in sorted(plan.items()):
                kk = set(own_keys(MIG / 'rollback' / next(m[3].name for m in migrations() if m[0] == num))[t][1])
                cols = tt[t][0]
                got = len({k for k, _ in db.table_rows(t, cols)} & kk)
                want = n if cycle != 'rolled back' else 0
                rows.append([cycle, num, t, want, got, 'equal' if got == want else 'DIFFERS'])
                if got != want:
                    fails.append(f'{cycle}: {t} holds {got} of migration {num}\'s rows, the plan {want}')

        def b8(cycle, own_too):
            for t, (c, keys) in sorted(tt.items()):
                after = db.table_rows(t, c)
                f_ = b8_compare(before[t], after, set() if own_too else keys, f'{cycle} {t}')
                rows.append([cycle, 'B8', t, len([1 for k, _ in before[t] if own_too or k not in keys]),
                             len([1 for k, _ in after if own_too or k not in keys]), 'equal' if not f_ else 'DIFFERS'])
                fails.extend(f_)
        for cycle in ('applied', 'rolled back', 'applied again'):
            ms = migrations() if cycle != 'rolled back' else list(reversed(migrations()))
            for num, name, ap, rb in ms:
                db.source(ap if cycle != 'rolled back' else rb)
                print(f'{cycle}: {num} {name}')
            counts(cycle)
            b8(cycle, own_too=(cycle == 'rolled back'))
    finally:
        db.close()
    for f in fails:
        print('FAIL', f)
    lc.write_tsv(DATA / 's5_1_run.tsv', ['cycle', 'migration (or B8)', 'table', "the plan's rows (B8: rows outside the migrations' keys "
                                         'before)', 'rows in the database (B8: after)', 'verdict'],
                 [[f'run {stamp}, backup manastorm-s5-{stamp} sha256 {digest}', '', '', '', '', '']] + rows)
    print('s5.1: ' + ('PASS' if not fails else f'FAIL ({len(fails)})') + f'; written {DATA / "s5_1_run.tsv"}')
    return 1 if fails else 0


def cmd_restore(folder):
    running = realm_running()
    if running:
        print('refused: the scratch realm runs (' + ', '.join(running) + ')')
        return 2
    folder = Path(folder)
    db = Scratch()
    try:
        f = folder / f'{db.schema}.sql'
        want = (folder / 'SHA256SUMS').read_text(encoding='utf-8').split()[0]
        if hashlib.sha256(f.read_bytes()).hexdigest() != want:
            print(f'refused: {f} does not match its SHA256SUMS')
            return 1
        db.source(f)
        print(f'restored {db.schema} from {f}')
    finally:
        db.close()
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=['check', 'preflight', 'run', 'restore'])
    ap.add_argument('folder', nargs='?')
    ap.add_argument('--realm-free', action='store_true', help='agent 5 has freed the scratch realm for this run')
    ap.add_argument('--mutate', choices=['b8', 'count', 'width'])
    a = ap.parse_args()
    if a.mutate and a.command != 'check':
        print('refused: a mutation runs with check only, and writes nothing')
        return 2
    if a.command == 'check':
        return cmd_check(a.mutate)
    if a.command == 'preflight':
        return cmd_preflight()
    if not a.realm_free:
        print(f'refused: {a.command} changes the scratch realm\'s database, which is agent 5\'s; pass --realm-free once agent 5 has freed it')
        return 2
    return cmd_run() if a.command == 'run' else cmd_restore(a.folder)


if __name__ == '__main__':
    sys.exit(main())
