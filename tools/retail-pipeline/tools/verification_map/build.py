# Builds docs/verification/VERIFICATION_MAP.md: every commit on main, every file of the code as it stands, one row per feature.
# Run from the repository root: python -I pipeline/tools/verification_map/build.py
# rows.py holds the rows by hand. Everything else is read from git and the tree. A commit or a file no row takes stops the
# build with a list, so the map cannot quietly lose one. The section at the map's end is REPORT in rows.py.
import collections, fnmatch, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from rows import ROWS, GAP, HANDED, REPORT  # noqa: E402

BASE = 'e417e394'     # the last commit before Atherion's own: the WarcraftXL fork with Saty's source merged
SATY = '20f9120e'     # Saty's source, the same commit as references/saty-wowdecomp
OUT = 'docs/verification/VERIFICATION_MAP.md'
LEVELS = ['IDA', 'BIN', 'DATA', 'MEAS', 'UNVERIFIED', 'NONE']
AUTH = ['retail', '3.3.5', 'ours', 'tooling']


def git(*a):
    return subprocess.run(['git'] + list(a), capture_output=True, text=True, encoding='utf8', errors='replace').stdout


def read(p):
    try:
        with open(p, encoding='utf8', errors='replace') as f:
            return f.read()
    except OSError:
        return ''


def commits():
    out, cur = [], None
    for l in git('log', 'HEAD', '--reverse', '--date=short', '--format=@@%h|%ad|%an|%s', '--name-only').splitlines():
        if l.startswith('@@'):
            h, d, a, s = l[2:].split('|', 3)
            cur = dict(h=h, d=d, a=a, s=s, f=[])
            out.append(cur)
        elif l.strip():
            cur['f'].append(l.strip())
    return out


# a row takes a file by its basename, or by a path part ending in /
def matcher():
    exact, globs, parts = {}, [], []
    for r in ROWS:
        for f in r['files']:
            if f.endswith('/'):
                parts.append((f, r['id']))
            elif '*' in f:
                globs.append((f, r['id']))
            else:
                exact.setdefault(f, []).append(r['id'])
    parts.sort(key=lambda x: -len(x[0]))

    def own(path):
        b = path.rsplit('/', 1)[-1]
        return list(exact.get(b, [])) + [i for g, i in globs if fnmatch.fnmatch(b, g)]

    def part(path):
        p = '/' + path
        for f, i in parts:
            if '/' + f in p:
                return [i]
        return []
    return own, part


DOCS = re.compile(r'\.md$')


def assign(cs):
    own, part = matcher()
    subj = [(r['id'], re.compile(r['subj'])) for r in ROWS if r['subj']]
    byrow, unplaced = collections.defaultdict(list), []
    for c in cs:
        ids = set()
        code = [f for f in c['f'] if not DOCS.search(f)]
        if len(code) < 400:  # a mass move or an import is placed by its subject
            for f in code:
                ids.update(own(f))
        if c['a'] == 'Aleksa' or c['h'] in ('198efb32',):
            ids.update(i for i, rx in subj if rx.search(c['s']) and not i.startswith('b.'))
            if not ids:
                for f in code:
                    ids.update(part(f))
        else:
            # the base: the first subject that names it, else its folder, whatever a later row's file is called
            first = next((i for i, rx in subj if i.startswith(('b.', 'fn.wxl', 'tl.docs')) and rx.search(c['s'])), None)
            folders = {i for f in c['f'] for i in part(f)}
            ids = {first} if first else (folders or ids)
        if not ids and c['f'] and all(DOCS.search(f) for f in c['f']):
            ids.add('tl.docs')
        if not ids and c['f']:
            ids.add('fn.build')  # the build's own files
        if ids:
            for i in ids:
                byrow[i].append(c)
        else:
            unplaced.append(c)
    return byrow, unplaced


ADDR = re.compile(r'\b0[xX]10[0-9a-fA-F]{7}\b')
INFER = re.compile(r'inferred|unread|UNVERIFIED', re.I)
NATIVE = re.compile(r'\{\s*"([A-Za-z_]\w+)"\s*,\s*&?(?:\w+::)*Script_\w+')


def table_names():
    names = set()
    for m in re.finditer(r'\b([A-Z]\w+)\b', read('client/WoW/Source/DB/Retail/Tables.inc')):
        if len(m[1]) >= 7:
            names.add(m[1])
    return names


def tree_files():
    return [f for f in git('ls-files').splitlines() if not f.startswith(('references/', 'core', 'sdk'))]


DOCFILES = (('T', 'docs/archive/TASKS.md'), ('I', 'docs/archive/ISSUES.md'), ('S', 'docs/status/PROJECT_STATUS.md'), ('V', 'docs/server/SERVER_STATUS.md'),
            ('Y', 'client/WoW/Source/Retail/Game/World/SKYRIDING_AUDIT.md'), ('E', 'client/WoW/Source/Retail/Visuals/RETAIL_RE.md'),
            ('A', 'AGENTS.md'))


def claims(r, ds):
    if not r['claim']:
        return {}
    rx, hits = re.compile(r['claim']), {}
    for tag, lines in ds:
        n = [i + 1 for i, l in enumerate(lines) if rx.search(l)]
        if n:
            hits[tag] = n
    return hits


def hunks():
    """Hunks of original files changed since the base. A hunk counts as tagged when "Not in the original" or "Atherion" stands
    within 15 lines above it or 5 below: one tag may head a block. Hunks of nothing but #include lines are left out."""
    out = collections.defaultdict(lambda: [0, 0])
    tags = {}
    cur = hunk = None

    def close():
        if not hunk or not hunk['body']:
            return
        if all(re.match(r'[+-]\s*(#include|$)', l) for l in hunk['body']):
            return
        lines = tags.setdefault(cur, read('client/' + cur).split('\n'))
        lo, hi = max(0, hunk['start'] - 16), hunk['end'] + 5
        out[cur][0] += 1
        if any(re.search(r'Not in the original|Atherion', l) for l in lines[lo:hi]):
            out[cur][1] += 1

    for l in git('diff', '-U0', '--no-renames', '--diff-filter=M', BASE, 'HEAD:client', '--', 'Engine', 'WoW').splitlines():
        if l.startswith('diff --git'):
            close()
            cur, hunk = l.split(' b/', 1)[1], None
        elif l.startswith('@@'):
            close()
            m = re.match(r'@@ -\S+ \+(\d+)(?:,(\d+))? @@', l)
            s, n = int(m[1]), int(m[2] or 1)
            hunk = dict(start=s, end=s + n, body=[])
        elif hunk is not None and l[:1] in '+-' and not l.startswith(('+++', '---')):
            hunk['body'].append(l)
    close()
    return {k: v for k, v in out.items() if '/Retail/' not in k and k.endswith(('.cpp', '.h', '.c'))}


def added_lines():
    """Lines each client file gained since the base: a shared engine file counts for what we wrote in it, not for the whole of it."""
    out = {}
    for l in git('diff', '--numstat', '--no-renames', BASE, 'HEAD:client').splitlines():
        a, d, p = l.split('\t')
        out['client/' + p] = 0 if a == '-' else int(a)
    return out


def base_identity():
    def tree(ref):
        d = {}
        for l in git('ls-tree', '-r', ref).splitlines():
            m, p = l.split('\t', 1)
            d[p] = m.split()[2]
        return d
    return tree(SATY), tree('HEAD:client')


VERDICT = re.compile(r'\b(STANDS|CORRECTED|FALSE|UNTICKED|UNVERIFIED|OPEN)\b')


def reproof(own):
    """Rows of the lanes' docs/verification/REPROOF*.md, by the row of the file each names: what has really been read through IDA."""
    out = collections.defaultdict(collections.Counter)
    names = [f for f in git('ls-files', 'docs').splitlines() if os.path.basename(f).startswith('REPROOF') and 'DEFECTS' not in f]
    for f in names:
        for l in read(f).split('\n'):
            if not l.startswith('|') or l.startswith('|---'):
                continue
            cells = [c.strip() for c in l.strip('|').split('|')]
            v = next((VERDICT.search(c)[1] for c in cells[1:4] if VERDICT.match(c.replace('*', ''))), None)
            if not v:
                continue
            for ident in set(re.findall(r'[\w-]+\.(?:cpp|h|inc)\b', ' '.join(cells[:3]))):
                for i in own(ident):
                    out[i][v] += 1
    return out


def fmtclaims(c):
    bits = []
    for tag in 'TISVYE':
        if tag in c:
            bits.append('%s %s' % ({'T': 'TASKS', 'I': 'ISSUES', 'S': 'STATUS', 'V': 'SERVER', 'Y': 'AUDIT', 'E': 'RETAIL_RE'}[tag], c[tag][0]))
    return ', '.join(bits[:2])


def build():
    cs = commits()
    byrow, unplaced = assign(cs)
    own, part = matcher()
    ds = [(t, read(p).split('\n')) for t, p in DOCFILES]
    named = '\n'.join('\n'.join(l) for t, l in ds if t in 'TIS')
    tables = table_names()
    files = tree_files()
    fileof = collections.defaultdict(list)
    for f in files:
        for i in (own(f) or part(f)):
            fileof[i].append(f)
    saty, head = base_identity()
    rp = reproof(own)
    added = added_lines()
    res = []
    for r in ROWS:
        i = r['id']
        fs = [f for f in fileof[i] if not f.startswith(('client/ThirdParty', 'pipeline/third_party'))] or fileof[i]
        addr = infer = nito = lines = evid = 0
        nat, nnamed = 0, 0
        if not i.startswith(('b.', 'tl.')):
            for f in fs:
                t = read(f)
                addr += len(ADDR.findall(t))
                infer += len(INFER.findall(t))
                nito += t.count('Not in the original')
                lines += added.get(f, 0) if f.startswith('client/') else t.count('\n')
                if re.search(r'Blizzard_|FrameAPI|\.lua\b|\.xml\b|\.bls\b|DXBC|wow-ui-source|FileDataID|retail_\w+\.py', t) or any(n in t for n in tables):
                    evid += 1
                if '/Retail/' in f and f.endswith('.cpp'):
                    ns = set(NATIVE.findall(t))
                    nat += len(ns)
                    nnamed += sum(1 for n in ns if n in named)
        c = claims(r, ds)
        strong = {k: v for k, v in c.items() if k != 'A'}
        lvl = r['level'] or ('BIN' if addr else 'DATA' if evid else 'MEAS' if strong else 'NONE')
        lane = 'GAP' if i in GAP else r['lane']
        read_rows = sum(n for v, n in rp.get(i, {}).items() if v in ('STANDS', 'CORRECTED', 'FALSE', 'UNTICKED'))
        distinct = len({a.lower() for f in fs for a in ADDR.findall(read(f))}) if not i.startswith(('b.', 'tl.')) else 0
        if read_rows:
            # a lane has read part of it: the one thing here that is more than a citation. The row says IDA only once most of it has been
            if read_rows * 2 >= distinct and (distinct or read_rows >= 3):
                lvl = 'IDA'
            if lane == 'GAP':
                lane = r['lane']
        if i in HANDED:
            lane = HANDED[i]
        same = tot = 0
        if i.startswith('b.'):
            for p in r['files']:
                for k, v in saty.items():
                    if k.startswith(p):
                        tot += 1
                        same += head.get(k) == v
        res.append(dict(r, commits=byrow.get(i, []), fs=fs, addr=addr, infer=infer, nito=nito, lines=lines, c=c, strong=strong,
                        lvl=lvl, assign=lane, nat=nat, nnamed=nnamed, same=same, tot=tot, rp=dict(rp.get(i, {}))))
    problems = ['commit %s %s' % (c['h'], c['s'][:70]) for c in unplaced]
    need = [f for f in files if not f.endswith('CMakeLists.txt') and f.startswith(('client/WoW/Source/Retail/', 'server/', 'pipeline/tools/', 'client/Tools/', 'pipeline/retail/', 'pipeline/ledger/', 'pipeline/out/', 'client/WarcraftXL/'))
            and not (own(f) or part(f))]
    problems += ['file ' + f for f in need]
    ch = [l.split('\t') for l in git('diff', '--name-status', '--no-renames', BASE, 'HEAD:client').splitlines()]
    problems += ['changed ' + p for s, p in ch if s in 'MA' and not own('client/' + p)
                 and not p.startswith(('ThirdParty/', 'Tools/')) and not p.endswith(('Types.h', 'CMakeLists.txt', '.rc', '.ico', '.png'))]
    return cs, res, problems, ch


def short(f):
    return f.replace('client/WoW/Source/Retail/', 'Retail/').replace('client/WoW/Source/', 'WoW/').replace('client/Engine/Source/', 'Engine/') \
        .replace('client/WoW/Common/', 'Common/').replace('client/Tools/Parity/', 'Parity/').replace('pipeline/tools/', 'tools/') \
        .replace('server/mod-atherion-characters/', 'mod-chars/').replace('server/mod-atherion-wardrobe/', 'mod-wardrobe/')


def esc(s):
    return s.replace('|', '\\|')


def evidence(x):
    bits = []
    if x['rp']:
        bits.append('re-proof ' + ', '.join('%d %s' % (v, k) for k, v in sorted(x['rp'].items())))
    if x['addr']:
        bits.append('%d citations' % x['addr'])
    if x['infer']:
        bits.append('%d inferred' % x['infer'])
    if x['nat']:
        bits.append('%d natives, %d named in a document' % (x['nat'], x['nnamed']))
    cl = fmtclaims(x['strong'])
    if cl:
        bits.append(cl)
    elif 'A' in x['c']:
        bits.append('AGENTS %d only' % x['c']['A'][0])
    if x['tot']:
        bits.append('%d of %d files as Saty\'s' % (x['same'], x['tot']))
    return '; '.join(bits)


def row_line(x):
    n = len(x['commits'])
    hs = ' '.join(c['h'] for c in x['commits'][:2])
    cm = '%d: %s%s' % (n, hs, ' ...' if n > 2 else '') if n else '0'
    fs = [short(f) for f in x['fs'][:3]]
    fl = ', '.join('`%s`' % f for f in fs) + (' +%d' % (len(x['fs']) - 3) if len(x['fs']) > 3 else '')
    what = esc(x['what']) + (('. ' + esc(x['note'])) if x['note'] else '')
    who = x['assign'] if x['assign'] != 'GAP' else '**GAP**'
    ev = evidence(x)
    return '| `%s` | **%s**: %s | %s | %s | %s | %s%s | %s |' % (x['id'], esc(x['name']), what, cm, fl or 'none', x['auth'], x['lvl'], (' (' + esc(ev) + ')') if ev else '', who)


def render(cs, res, ch):
    h = git('rev-parse', '--short=8', 'HEAD').strip()
    d = [r for r in res if r['id'] != 'tl.docs']
    gaps = sorted([r for r in d if r['assign'] == 'GAP'], key=lambda r: list(GAP).index(r['id']))
    placed = {c['h'] for r in res for c in r['commits']}
    out = ['# Verification map', '']
    out += ['Every commit on main and every system as it stands, one row per feature: what it is, its commits, its files, what it answers to, how it is verified today and '
            'who verifies it. Built by `pipeline/tools/verification_map/build.py` from git and the tree at %s; the rows themselves are by hand in `rows.py` beside it. '
            'Run it again after any commit: it stops on a commit or a file no row takes.' % h, '',
            'Written for the owner\'s word: "verify all aspect of everything we did from start to finish". Three lanes re-prove what the documents claim; this page is what they would miss. '
            '**Nothing here verifies a feature.** "Verified today" is the evidence *cited*: where it says BIN the address is in the file, whether it was read rightly is a lane\'s work. '
            'A message or a document\'s word is never counted as proof.', '']
    out += ['## Counts', '']
    out += ['%d commits (%s to %s), %d placed in a row. %d features, plus one row for commits that touched documents only.' % (len(cs), cs[0]['d'], cs[-1]['d'], len(placed), len(d)), '']
    a, l = collections.Counter(r['auth'] for r in d), collections.Counter(r['lvl'] for r in d)
    gr = collections.Counter(('player' if r['auth'] not in ('tooling',) else 'tooling') for r in gaps)
    w = collections.Counter(r['assign'] for r in d)
    out += ['| By authority | Features |', '|---|---:|'] + ['| %s | %d |' % (k, a[k]) for k in AUTH] + ['']
    out += ['| Verification cited today | Features |', '|---|---:|'] + ['| %s | %d |' % (k, l[k]) for k in LEVELS] + ['']
    out += ['| Who verifies | Features |', '|---|---:|'] + ['| %s | %d |' % (k, v) for k, v in w.most_common()] + ['']
    out += ['**GAP: %d**, %d of them in what a player runs, %d tooling.' % (len(gaps), gr['player'], gr['tooling']), '']
    out += ['Levels are those of [PROJECT_STATUS.md](../status/PROJECT_STATUS.md), plus NONE: nothing recorded. DATA is an upper bound, as in the census: a file that names a table is not shown to follow it. '
            'A row\'s level is the strongest evidence cited anywhere in it, not what holds for all of it.', '',
            '**Authority.** `retail`: a retail port or behaviour, IDA and retail\'s data are the reference. `3.3.5`: the engine base, Saty\'s source and 3.3.5 are the reference and retail is not. '
            '`ours`: no retail counterpart, verified by measurement only. `tooling`: tools, tests, pipeline.', '',
            '**GAP** means no lane is led to it: no box or issue claims the system, no status line, no retail address in its code. A story in AGENTS.md alone does not count, because no lane takes work from those. '
            'The lane in the list is the one whose topic it falls in, to hand it to. `history` on a 3.3.5 row means this lane compared the source with Saty\'s here. '
            '"Lines ours" are what the row\'s files gained since the base, not their whole length. "N natives, K named" counts the Lua functions a row\'s Retail files register and how many TASKS, ISSUES or the status page name at all.', '']
    out += ['## GAP, what a player meets most first', '']
    out += ['| # | Row | Feature | Authority | Cited today | Lines ours | Hand to | Why nothing reaches it |', '|---:|---|---|---|---|---:|---|---|']
    for n, r in enumerate(gaps, 1):
        out.append('| %d | `%s` | %s | %s | %s | %s | %s | %s |' % (n, r['id'], esc(r['name']), r['auth'], r['lvl'], format(r['lines'], ',') if r['lines'] else '', r['lane'] if r['lane'] != 'GAP' else 'none', esc(GAP[r['id']])))
    out += ['']
    handed = [r for r in d if r['id'] in HANDED]
    if handed:
        out += ['Taken since: a lane has each of these, so they are out of the list and the count. Each is a gap until that lane\'s proof rows land.', '']
        out += ['| Row | Feature | Lane | Cited today |', '|---|---|---|---|']
        out += ['| `%s` | %s | %s | %s |' % (r['id'], esc(r['name']), r['assign'], r['lvl']) for r in handed] + ['']
    out += ['## Features', '', 'Commits: how many touched the row, the first two, all of them in Appendix A. Files: the first three, all of them in Appendix B. '
            'A commit touching several systems is in each. Paths: `Retail/` is `client/WoW/Source/Retail`, `WoW/` is `client/WoW/Source`, `Engine/` is `client/Engine/Source`, `Parity/` is `client/Tools/Parity`, `tools/` is `pipeline/tools`.', '']
    group = None
    for r in res:
        if r['group'] != group:
            group = r['group']
            out += ['', '### ' + group, '', '| Row | Feature | Commits | Files | Authority | Verified today | Who |', '|---|---|---|---|---|---|---|']
        out.append(row_line(r))
    out += ['', '## The code as it stands', '', '### client/WoW/Source/Retail, every directory', '', 'Addresses are `0x10xxxxxxx` citations in the file, inferred counts the words inferred, unread and UNVERIFIED.', '']
    own, part = matcher()
    files = tree_files()
    retail = collections.defaultdict(list)
    for f in files:
        if f.startswith('client/WoW/Source/Retail/'):
            retail[f.rsplit('/', 1)[0].replace('client/WoW/Source/Retail', 'Retail')].append(f)
    out += ['| Directory | File | Lines | Addresses | Inferred | Row |', '|---|---|---:|---:|---:|---|']
    for dn in sorted(retail):
        for f in sorted(retail[dn]):
            t = read(f)
            out.append('| %s | `%s` | %d | %d | %d | %s |' % (dn, f.rsplit('/', 1)[1], t.count('\n'), len(ADDR.findall(t)), len(INFER.findall(t)), ' '.join('`%s`' % i for i in own(f))))
    hk = hunks()
    out += ['', '### Changes to original engine code', '', 'Against %s, the last commit before Atherion\'s own. The rule says each such change says "Not in the original"; a hunk counts as tagged if that or "Atherion" stands within 15 lines above it or 5 below, since one tag may head a block. '
            '#include lines are left out. New files are in the rows, and in Appendix B.' % BASE, '']
    bydir = collections.defaultdict(lambda: [0, 0, 0, 0])
    for p, (n, t) in hk.items():
        dn = '/'.join(p.split('/')[:3])
        e = bydir[dn]
        e[0] += 1
        e[1] += n
        e[2] += t
    out += ['| Directory | Files changed | Hunks | Tagged | Untagged |', '|---|---:|---:|---:|---:|']
    tn = tt = 0
    for dn in sorted(bydir):
        e = bydir[dn]
        tn += e[1]
        tt += e[2]
        out.append('| %s | %d | %d | %d | %d |' % (dn, e[0], e[1], e[2], e[1] - e[2]))
    out += ['| **All** | %d | %d | %d | %d |' % (len(hk), tn, tt, tn - tt), '']
    never = sorted(p for p, (n, t) in hk.items() if t == 0)
    worst = sorted(hk.items(), key=lambda kv: kv[1][1] - kv[1][0])[:12]
    out += ['The rule is the only way a later reader tells our lines from Saty\'s. Most untagged, each with its row: ' + ', '.join('`%s` %d of %d (%s)' % (short('client/' + p).replace('Engine/Source/', 'Engine/').replace('WoW/Source/', 'WoW/'), v[0] - v[1], v[0], ' '.join(own('client/' + p))) for p, v in worst) + '.', '',
            '%d changed files carry no tag anywhere near a change: %s.' % (len(never), ', '.join('`%s`' % short('client/' + p).replace('Engine/Source/', 'Engine/').replace('WoW/Source/', 'WoW/') for p in never)), '']
    out += ['### server/', '', '| File | Lines | Row | Who |', '|---|---:|---|---|']
    idx = {r['id']: r for r in res}
    for f in files:
        if f.startswith('server/'):
            ids = own(f) or part(f)
            out.append('| `%s` | %d | %s | %s |' % (f.replace('server/', ''), read(f).count('\n'), ' '.join('`%s`' % i for i in ids), ' '.join(sorted({idx[i]['assign'] for i in ids}))))
    out += ['', '### What no document names', '']
    tot = sum(r['nat'] for r in res)
    nam = sum(r['nnamed'] for r in res)
    thin = sorted([r for r in d if r['nat'] >= 15], key=lambda r: r['nnamed'] / r['nat'])
    out += ['The Retail folder registers %d Lua natives by name in its tables, and TASKS, ISSUES and the status page name %d of them anywhere. A box that says "all 23 functions" names none of them, so this does not count claims: it shows how far a claim can be checked function by function. '
            'A lane that takes its work from a line of a document reaches that line, and the rest of the row stays what the code says. The thinnest, of rows with 15 natives or more:' % (tot, nam), '']
    out += ['| Row | Natives | Named | Addresses | Who |', '|---|---:|---:|---:|---|']
    for r in thin[:20]:
        out.append('| `%s` %s | %d | %d | %d | %s |' % (r['id'], esc(r['name']), r['nat'], r['nnamed'], r['addr'], r['assign']))
    out += ['## Appendix A: every commit, by row', '']
    for r in res:
        if r['commits']:
            out.append('- `%s` (%d): %s' % (r['id'], len(r['commits']), ' '.join(c['h'] for c in r['commits'])))
    out += ['', '## Appendix B: every file, by row', '']
    for r in res:
        if r['fs'] and not r['id'].startswith('b.'):
            out.append('- `%s`: %s' % (r['id'], ', '.join(short(f) for f in r['fs'])))
    out += ['- the `b.` rows: the folders of the same name, %d files of Saty\'s tree.' % sum(r['tot'] for r in res), '']
    out += [REPORT.strip(), '']
    return '\n'.join(out)


def main():
    cs, res, problems, ch = build()
    if problems:
        print('\n'.join(problems))
        print(len(problems), 'problems')
        if '--force' not in sys.argv:
            sys.exit(1)
    text = render(cs, res, ch)
    with open(OUT, 'w', encoding='utf8', newline='\n') as f:
        f.write(text)
    print('rows', len(res), 'gap', sum(1 for r in res if r['assign'] == 'GAP'), 'lines', text.count('\n'), 'bytes', len(text))
    if '--json' in sys.argv:
        json.dump([{k: v for k, v in r.items() if k != 'commits'} | {'n': len(r['commits'])} for r in res], open(sys.argv[sys.argv.index('--json') + 1], 'w'))


if __name__ == '__main__':
    main()
