# What docs/ORGANISATION_LIST.md is measured by. Run from the repository root: python -I pipeline/tools/organisation_scan.py [dead|dup|links|tags]
# Reads the tree only. A hit here is a candidate: dead means no other token of that name in any source, tool or script,
# which a macro paste or a name built at run time would escape, so each is read before it goes.
import collections, hashlib, json, os, re, subprocess, sys

ROOTS = ['client/WoW', 'client/Engine', 'client/WarcraftXL', 'client/Tools', 'server', 'pipeline/tools', 'sdk', 'core']
SOURCE = ('.cpp', '.h', '.c', '.hpp', '.inc', '.cc')
TEXT = SOURCE + ('.lua', '.xml', '.toc', '.py', '.bat', '.ps1', '.sh', '.txt', '.cmake', '.patch', '.def', '.asm', '.hlsl', '.bls')
SKIP = {'out', 'bin', '__pycache__', 'reports', '.git', 'ThirdParty', 'third_party'}
TOKEN = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')
# Atherion's own C++: nothing here is upstream's, so a helper in it can be merged or removed without touching a merge
OURS = re.compile(r'(^|/)(Retail/|Retail[A-Z]|M2Retail|FrameScript_Retail|.*Retail\.(cpp|h)$)')
DEF = re.compile(r'^(?P<ret>(?:[A-Za-z_][\w:<>,\*&\s]*?[\s\*&]))(?P<name>(?:[A-Za-z_]\w*::)*~?[A-Za-z_]\w*)\((?P<args>[^;{}]*)\)\s*(?:const\s*)?(?:noexcept\s*)?\{\s*(?://.*)?$')
NOT_RET = {'return', 'else', 'if', 'for', 'while', 'switch', 'do', 'case', 'goto', 'new', 'delete', 'sizeof', 'throw'}


def walk(roots=ROOTS):
    for root in roots:
        for d, ds, fs in os.walk(root):
            ds[:] = [x for x in ds if x not in SKIP]
            for f in fs:
                yield os.path.join(d, f).replace('\\', '/')


def read(p):
    with open(p, encoding='utf8', errors='replace') as f:
        return f.read()


def functions(p, text):
    """Definitions at column 0 or one indent in a namespace, closed by a brace at their own indent."""
    lines = text.split('\n')
    i = 0
    while i < len(lines):
        l = lines[i].rstrip('\r')
        s = l.lstrip()
        indent = len(l) - len(s)
        m = DEF.match(s) if indent <= 4 else None
        if m and m['ret'].split()[0] not in NOT_RET and '=' not in m['ret'] and not s.startswith(('//', '#', '*')):
            close = ' ' * indent + '}'
            for j in range(i + 1, min(i + 400, len(lines))):
                if lines[j].rstrip() == close or lines[j].rstrip() == close + ';':
                    yield m['name'], i + 1, j + 1, lines[i:j + 1], 'static' in m['ret'] or indent > 0
                    i = j
                    break
        i += 1


def source_files():
    return [p for p in walk() if p.endswith(SOURCE) and p.startswith(('client/WoW', 'client/Engine', 'client/WarcraftXL', 'client/Tools'))]


def dead():
    count = collections.Counter()
    where = collections.defaultdict(set)
    for p in walk():
        if p.endswith(TEXT):
            t = read(p)
            for w in TOKEN.findall(t):
                count[w] += 1
                if len(where[w]) < 4:
                    where[w].add(p)
    out = []
    for p in source_files():
        if not OURS.search(p):
            continue
        for name, a, b, body, _ in functions(p, read(p)):
            short = name.split('::')[-1]
            if short.startswith(('Script_', '~', 'operator')) or short == name.split('::')[0] and '::' in name:
                continue
            # one definition, at most one declaration: nothing else names it
            if count[short] <= 2 and (count[short] == 1 or any(x.endswith('.h') for x in where[short])):
                out.append((p, a, b, name, count[short]))
    return out


def norm(body):
    t = '\n'.join(re.sub(r'//.*$', '', l).strip() for l in body)
    return re.sub(r'\s+', ' ', t).strip()


def dup():
    seen = collections.defaultdict(list)
    for p in source_files():
        if '/Retail/' not in p and not OURS.search(p):
            continue
        for name, a, b, body, _ in functions(p, read(p)):
            if b - a < 2:
                continue
            first = re.sub(r'\b[A-Z]\w*::', '', body[0])
            h = hashlib.md5(norm([first] + body[1:]).encode()).hexdigest()
            seen[h].append((p, a, b, name))
    return sorted((v for v in seen.values() if len({x[0] for x in v}) > 1), key=lambda v: -(v[0][2] - v[0][1]) * len(v))


LIVE = ['AGENTS.md', 'README.md', 'docs/README.md', 'docs/RULES.md', 'docs/WORKFLOW.md', 'docs/KNOWN_ISSUES.md', 'docs/RESTRUCTURE_PLAN.md',
        'docs/ORGANISATION_LIST.md', 'docs/status/PROJECT_STATUS.md', 'docs/server/SERVER_STATUS.md', 'docs/deploy/DEPLOY.md', 'server/README.md']
LINK = re.compile(r'\]\((?!https?:|#|mailto:)([^)#\s]+)')
TICK = re.compile(r'`((?:docs|client|server|pipeline|core|sdk|references)/[\w./+-]+\.\w+)`')


def links():
    names = None
    docs = LIVE + [p for d in ('docs/systems', 'docs/verification', 'docs/deploy') for p in (os.path.join(d, f).replace('\\', '/') for f in os.listdir(d)) if p.endswith('.md')]
    out = []
    for p in docs:
        if not os.path.exists(p):
            continue
        t = read(p)
        for n, l in enumerate(t.split('\n'), 1):
            for m in LINK.findall(l):
                q = os.path.normpath(os.path.join(os.path.dirname(p), m)).replace('\\', '/')
                if not os.path.exists(q):
                    out.append((p, n, 'link', m))
            for m in TICK.findall(l):
                if not os.path.exists(m):
                    out.append((p, n, 'path', m))
    return out


def git(*a):
    return subprocess.run(['git'] + list(a), capture_output=True, text=True, encoding='utf8', errors='replace').stdout


def tags():
    sys.path.insert(0, 'pipeline/tools/verification_map')
    from build import hunks
    h = hunks()
    return len(h), sum(v[0] for v in h.values()), sum(v[0] - v[1] for v in h.values()), sorted(((v[0] - v[1], k) for k, v in h.items() if v[0] != v[1]), reverse=True)


if __name__ == '__main__':
    what = sys.argv[1:] or ['dead', 'dup', 'links', 'tags']
    if 'dead' in what:
        r = dead()
        print('dead candidates', len(r))
        for p, a, b, name, n in r:
            print('  %s:%d-%d %s (%d)' % (p, a, b, name, n))
    if 'dup' in what:
        r = dup()
        print('identical bodies across files', len(r))
        for v in r:
            print('  %d lines, %s' % (v[0][2] - v[0][1] + 1, v[0][3]))
            for p, a, b, name in v:
                print('    %s:%d %s' % (p, a, name))
    if 'links' in what:
        r = links()
        print('broken paths in live documents', len(r))
        for p, n, kind, m in r:
            print('  %s:%d %s %s' % (p, n, kind, m))
    if 'tags' in what:
        files, total, untagged, top = tags()
        print('original files changed %d, hunks %d, untagged %d' % (files, total, untagged))
        for n, f in top[:15]:
            print('  %d %s' % (n, f))
