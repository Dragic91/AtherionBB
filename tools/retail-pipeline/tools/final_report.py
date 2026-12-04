#!/usr/bin/env python
# Fills the generated parts of docs/FINAL_REPORT.md from git and the documents. Run from the repository root:
#   python -B pipeline/tools/final_report.py
# Everything between a pair of markers <!-- name:begin --> and <!-- name:end --> is rewritten; the rest of the page is by hand.
#   totals   commits, authors, dates, files, lines, from git and the tree
#   days     commits a day
#   fixes    docs/archive/FIX_LIST.md's rows by their status, counted row by row (its own header is older than its rows)
#   states   the feature lines of section 2 by their state word
#   commits  every commit, by date and system: the appendix
# A commit's system is its row in pipeline/tools/verification_map (rows.py, build.py's assign), the row's area below. A commit in
# rows of several areas goes to the area most of its rows name. It stops if a commit is lost or doubled or a state word is unknown.
import collections, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'verification_map'))
import build  # noqa: E402

PAGE = 'docs/FINAL_REPORT.md'
STATES = ['proven in client', "proven by IDA or retail's data, not run", 'written, never run', 'blocked', 'dropped', 'deep pass', 'open']
AREAS = ['3.3.5 base, decompiled upstream', 'Client foundation', 'Engine and rendering', 'Interface', 'Character creation and selection',
         'Races and bodies', 'Items and wardrobe', 'Collections, mounts, pets, toys', 'Spells and visuals', 'Movement and Skyriding',
         'Professions', 'Talents', 'Dungeons and raids', 'Social', 'Settings', 'Server', 'Data pipeline', 'Tools and test harness', 'Documents']
SPECIAL = {
    'hd.prof': 'Professions', 'hd.talents': 'Talents', 'mv.tree': 'Talents',
    'so.lfg': 'Dungeons and raids', 'so.instance': 'Dungeons and raids', 'so.journal': 'Dungeons and raids',
    'sp.shadercache': 'Engine and rendering', 'fn.d3d11': 'Engine and rendering', 'it.m2load': 'Engine and rendering',
    'it.m2engine': 'Engine and rendering', 'it.blp': 'Engine and rendering',
    'wd.journal': 'Collections, mounts, pets, toys', 'wd.mounts': 'Collections, mounts, pets, toys', 'wd.toys': 'Collections, mounts, pets, toys',
    'fn.packs': 'Data pipeline', 'fn.fileid': 'Data pipeline', 'fn.db2': 'Data pipeline', 'fn.dbcappend': 'Data pipeline',
    'tl.pipeline': 'Data pipeline', 'tl.docs': 'Documents', 'ad.scope': 'Interface',
}
PREFIX = {'b': AREAS[0], 'fn': 'Client foundation', 'rn': 'Engine and rendering', 'ui': 'Interface', 'hd': 'Interface',
          'gl': 'Character creation and selection', 'bd': 'Races and bodies', 'it': 'Items and wardrobe', 'wd': 'Items and wardrobe',
          'sp': 'Spells and visuals', 'mv': 'Movement and Skyriding', 'so': 'Social', 'st': 'Settings', 'rm': 'Server', 'tl': 'Tools and test harness',
          'un': 'Interface', 'rw': 'Engine and rendering', 'pv': 'Social'}


def area(rid):
    return SPECIAL.get(rid) or PREFIX[rid.split('.')[0]]


def git(*a):
    return subprocess.run(['git'] + list(a), capture_output=True, text=True, encoding='utf8', errors='replace').stdout


def placed():
    cs = build.commits()
    byrow, unplaced = build.assign(cs)
    if unplaced:
        sys.exit('unplaced: ' + ' '.join(c['h'] for c in unplaced))
    votes = collections.defaultdict(collections.Counter)
    for rid, l in byrow.items():
        for c in l:
            votes[c['h']][area(rid)] += 1
    rank = {a: i for i, a in enumerate(AREAS)}
    for c in cs:
        v = votes[c['h']]
        # most rows first; on a tie the later area, so the catch-all and the base give way to a named system
        c['area'] = max(v, key=lambda a: (v[a], rank[a]))
    return cs


def commits_block(cs):
    out = []
    days = {}
    for c in cs:
        days.setdefault(c['d'], []).append(c)
    n = 0
    for d in sorted(days):
        out.append('### %s, %d commits\n' % (d, len(days[d])))
        by = collections.defaultdict(list)
        for c in days[d]:
            by[c['area']].append(c)
        for a in AREAS:
            if by[a]:
                out.append('**%s** (%d)\n' % (a, len(by[a])))
                for c in by[a]:
                    s = c['s'].replace('<', '&lt;').replace('*', '\\*').replace('_', '\\_')
                    out.append('- `%s` %s' % (c['h'], s))
                    n += 1
                out.append('')
    if n != len(cs) or len({c['h'] for c in cs}) != n:
        sys.exit('commit count: %d of %d' % (n, len(cs)))
    return '\n'.join(out).rstrip()


def tree_lines():
    t = collections.Counter()
    files = collections.Counter()
    for f in git('ls-files', '-z').split('\0'):
        if not f or not os.path.isfile(f):
            continue
        if f.startswith('client/WoW/Source/Retail/'):
            k = 'client/WoW/Source/Retail, the retail layer'
        elif f.startswith('client/ThirdParty/') or f.startswith('pipeline/third_party/'):
            k = 'third party, source kept whole'
        elif f.startswith('client/Tools/'):
            k = 'client/Tools, the harness and proofs'
        elif f.startswith('client/'):
            k = 'client, the rest: the 3.3.5 engine and game'
        elif f.startswith('server/'):
            k = 'server: patches, modules, SQL'
        elif f.startswith('pipeline/'):
            k = 'pipeline: tools, ledgers, generated data'
        elif f.startswith('references/'):
            k = "references, others' work kept for reading"
        else:
            k = 'documents and the rest'
        files[k] += 1
        with open(f, 'rb') as h:
            b = h.read()
        if b'\0' not in b[:8192]:
            t[k] += b.count(b'\n')
    return t, files


def totals_block(cs):
    head = git('rev-parse', '--short=8', 'HEAD').strip()
    a = collections.Counter(c['a'] for c in cs)
    merges = int(git('rev-list', '--merges', '--count', 'HEAD'))
    t, f = tree_lines()
    add = rem = ch = 0
    for l in git('log', '--shortstat', '--format=').splitlines():
        m = re.search(r'(\d+) files? changed(?:, (\d+) insertions?\(\+\))?(?:, (\d+) deletions?\(-\))?', l)
        if m:
            ch += int(m[1])
            add += int(m[2] or 0)
            rem += int(m[3] or 0)
    own = git('diff', '--shortstat', 'e417e394', 'HEAD').strip()
    owner = a['Aleksa']
    lines = ['| Measure, at %s | Number |' % head, '|---|---:|',
             '| Commits, the whole history | %s |' % format(len(cs), ','),
             '| of them merges | %d |' % merges,
             '| Commits by the project (author Aleksa) | %s |' % format(owner, ','),
             '| Commits upstream, the base: %s | %s |' % (', '.join('%s %d' % (k, v) for k, v in a.most_common() if k != 'Aleksa'), format(len(cs) - owner, ',')),
             '| First and last commit | %s, %s |' % (min(c['d'] for c in cs), max(c['d'] for c in cs)),
             '| Files tracked today | %s |' % format(sum(f.values()), ','),
             '| Text lines tracked today | %s |' % format(sum(t.values()), ','),
             '| Lines added and removed, summed over every commit, no merges; imports and moves swell it | +%s, -%s, in %s file changes |' % (format(add, ','), format(rem, ','), format(ch, ',')),
             '| Since the project took the base, `git diff e417e394 HEAD` | %s |' % own, '',
             '| Where the lines are | Files | Text lines |', '|---|---:|---:|']
    for k, v in t.most_common():
        lines.append('| %s | %s | %s |' % (k, format(f[k], ','), format(v, ',')))
    return '\n'.join(lines)


def days_block(cs):
    d = collections.Counter(c['d'] for c in cs)
    return '| Day | Commits |\n|---|---:|\n' + '\n'.join('| %s | %d |' % (k, d[k]) for k in sorted(d))


def status_word(s):
    s = s.lower().lstrip('*')
    for k in ('proof written', 'done', 'dropped', 'blocked', 'deep pass', 'open'):
        if s.startswith(k):
            return k
    return None


def fixes_block():
    c = collections.Counter()
    sec = None
    per = {}
    for l in open('docs/archive/FIX_LIST.md', encoding='utf8'):
        if l.startswith('#'):
            sec = l.strip('# \n')
        m = re.match(r'\| (F\d{3}) \| (.*)', l)
        if m:
            # the status is the first cell after the item that starts with a status; an item may hold `+80 |= 2`
            cells = re.split(r' \| ', m[2])
            w = next((status_word(x) for x in cells[1:] if status_word(x)), None)
            if not w:
                sys.exit('no status: ' + m[1])
            c[w] += 1
            per.setdefault(sec, collections.Counter())[w] += 1
    order = ['done', 'proof written', 'open', 'blocked', 'dropped', 'deep pass']
    lines = ['| Status in the row | Rows |', '|---|---:|'] + ['| %s | %d |' % (k, c[k]) for k in order]
    lines.append('| **All** | **%d** |' % sum(c.values()))
    lines += ['', '| Section of the list | ' + ' | '.join(order) + ' |', '|---|' + '---:|' * len(order)]
    for s in per:
        lines.append('| %s | %s |' % (s, ' | '.join(str(per[s][k]) if per[s][k] else '' for k in order)))
    return '\n'.join(lines)


def states_block(text):
    body = text.split('<!-- features:begin -->')[1].split('<!-- features:end -->')[0]
    c = collections.Counter()
    per = {}
    sec = None
    for l in body.splitlines():
        if l.startswith('### '):
            sec = l[4:].strip()
        if l.startswith('- '):
            m = re.search(r'State: `([^`]+)`', l)
            if not m:
                sys.exit('no state: ' + l[:80])
            if m[1] not in STATES:
                sys.exit('bad state: ' + m[1])
            c[m[1]] += 1
            per.setdefault(sec, collections.Counter())[m[1]] += 1
    lines = ['| State | Feature lines |', '|---|---:|'] + ['| `%s` | %d |' % (k, c[k]) for k in STATES]
    lines.append('| **All** | **%d** |' % sum(c.values()))
    short = ['in client', 'IDA or data', 'never run', 'blocked', 'dropped', 'deep pass', 'open']
    lines += ['', '| Area | ' + ' | '.join(short) + ' |', '|---|' + '---:|' * len(short)]
    for s in per:
        lines.append('| %s | %s |' % (s, ' | '.join(str(per[s][k]) if per[s][k] else '' for k in STATES)))
    return '\n'.join(lines)


def put(text, name, block):
    b, e = '<!-- %s:begin -->' % name, '<!-- %s:end -->' % name
    i, j = text.index(b) + len(b), text.index(e)
    return text[:i] + '\n' + block + '\n' + text[j:]


def main():
    cs = placed()
    with open(PAGE, encoding='utf8') as f:
        text = f.read()
    text = put(text, 'totals', totals_block(cs))
    text = put(text, 'days', days_block(cs))
    text = put(text, 'fixes', fixes_block())
    text = put(text, 'states', states_block(text))
    text = put(text, 'commits', commits_block(cs))
    with open(PAGE, 'w', encoding='utf8', newline='\n') as f:
        f.write(text)
    print('commits', len(cs), 'lines', text.count('\n') + 1)


if __name__ == '__main__':
    main()
