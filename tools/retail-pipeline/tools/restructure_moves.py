# The source restructure of docs/RESTRUCTURE_PLAN.md as one commit. Run from the repository root, no lane running:
#   python -I pipeline/tools/restructure_moves.py            says what it would do, changes nothing, exits 1 on anything off
#   python -I pipeline/tools/restructure_moves.py --apply    git mv, every path rewritten, proved, all of it staged; it never commits
#   python -I pipeline/tools/restructure_moves.py --verify   after --apply: proves it again from the tree as it stands
#   python -I pipeline/tools/restructure_moves.py --selftest the rewriting rules against every form a path is written in
# Then the build, then `git commit`. To undo before the commit: git reset --hard HEAD.
# --allow-lanes is for a trial in a lane's own tree, which is put back after it.
# Each family goes into a Retail/ folder of its own directory. The CMake lists there are GLOB_RECURSE, so a file stays in its
# library, keeps its friends and sees the same headers; the one thing that changes is its path.
import os, re, subprocess, sys

FAMILIES = {
    'client/Engine/Source/Frame': ['RetailAnim.cpp', 'RetailAnim.h', 'RetailAtlas.cpp', 'RetailAtlas.h', 'RetailWidgets.cpp', 'RetailWidgets.h',
                                   'RetailXML.cpp', 'RetailXML.h'],
    'client/Engine/Source/FrameScript': ['FrameScript_Retail.cpp', 'FrameScript_RetailNatives.cpp', 'FrameScript_RetailObjects.cpp'],
    'client/Engine/Source/Model2': ['M2Retail.cpp', 'M2Retail.h', 'M2RetailRender.cpp', 'M2RetailRender.h', 'M3Model.cpp', 'M3Model.h'],
    'client/WoW/Source/LiquidSystem': ['MaterialWaterRetail.cpp', 'RetailWaterPrograms.inc'],
    'client/WoW/Source/WorldClient': ['Lumenveil.cpp', 'Lumenveil.h', 'LuxVelum.cpp', 'LuxVelum.h', 'M3WorldRender.cpp', 'MapObjRetail.cpp',
                                      'MapRenderChunkRetail.cpp', 'RetailFog.cpp', 'RetailFog.h', 'RetailLighting.cpp', 'RetailLighting.h'],
}
# Ours among the original's that stay, each its subsystem's own: docs/RESTRUCTURE_PLAN.md says why.
STAY = {'client/Engine/Source/FFX/EffectFade.cpp', 'client/Engine/Source/FFX/EffectFade.h', 'client/Engine/Source/FFX/RetailShaders.h',
        'client/Engine/Source/Frame/CSimpleFontStringSelection.cpp', 'client/Engine/Source/Frame/CSimpleModelScene.cpp',
        'client/Engine/Source/Frame/CSimpleModelScene.h', 'client/Engine/Source/Frame/CSimpleModelScene_Scripts.cpp',
        'client/Engine/Source/FrameScript/FrameScript_Duration.cpp', 'client/Engine/Source/FrameScript/FrameScript_Duration.h',
        'client/Engine/Source/FrameScript/FrameScript_Journal.cpp', 'client/Engine/Source/Gx/CGxDevice/CGxShaderHlsl.cpp',
        'client/Engine/Source/Gx/CGxDevice/CGxShaderHlsl.h', 'client/Engine/Source/Gx/GxFrameProbe.h', 'client/Engine/Source/Gx/GxLumenveil.h',
        'client/Engine/Source/Gx/GxLuxVelum.h', 'client/Engine/Source/Gx/Headless.cpp', 'client/Engine/Source/Gx/Headless.h',
        'client/Engine/Source/Gxu/GxuFontMsdf.cpp', 'client/Engine/Source/Gxu/GxuFontMsdf.h', 'client/Engine/Source/Gxu/GxuNamedColor.h',
        'client/WoW/Source/Object/MovementGlide.cpp'}
UPSTREAM = '20f9120e0a8f064338ecd9f2dd6cbc01642bf695'  # client/UPSTREAM.md, last merged: its files sit at the root, not under client/
# Not rewritten: a citation of file:line holds at its commit, and generated documents are built again from the tree.
KEEP = ('docs/archive/', 'docs/ledger/', 'docs/FINAL_REPORT.md', 'docs/RESTRUCTURE_PLAN.md', 'docs/ORGANISATION_LIST.md', 'docs/verification/VERIFICATION_MAP.md',
        'references/', 'core/', 'sdk/', 'pipeline/out/', 'pipeline/tools/restructure_moves.py', 'STORY.md')
TEXT = ('.cpp', '.h', '.c', '.inc', '.py', '.lua', '.ps1', '.bat', '.cmd', '.sh', '.md', '.txt', '.cmake', '.in', '.json', '.xml', '.toc')
PLAN = 'docs/RESTRUCTURE_PLAN.md'
# Prose that names a family by a pattern, so no rule above can move it.
PROSE = {'client/README.md': [('`Frame/Retail*`', '`Frame/Retail/`'), ('`Model2/M2Retail*`', '`Model2/Retail/`'), ('`FrameScript/FrameScript_Retail*`', '`FrameScript/Retail/`')]}

FOLDER_OF = {name: folder.rsplit('/', 1)[1] for folder, names in FAMILIES.items() for name in names}
_names = '|'.join(sorted((re.escape(n) for n in FOLDER_OF), key=len, reverse=True))
_folders = '|'.join(sorted({f.rsplit('/', 1)[1] for f in FAMILIES}, key=len, reverse=True))
# Frame/RetailXML.h with any separator: client/Engine/Source/Frame/, ../../client/..., Frame\RetailXML.cpp, Frame\\RetailXML.cpp, Engine/Frame/...
SEP_FORM = re.compile(r'(?<![\w])(%s)([\\/]+)(%s)\b' % (_folders, _names))
# os.path.join(ROOT, "Model2", "M2RetailRender.cpp")
JOIN_FORM = re.compile(r'''(['"])(%s)\1(\s*,\s*)(['"])(%s)\4''' % (_folders, _names))
INCLUDE = re.compile(r'^\s*#\s*include\s+"([^"]+)"', re.M)


def rewrite(text):
    """Every path of a moved file written in `text`, moved. Returns the text and the count."""
    def sep(m):
        return m[0] if FOLDER_OF[m[3]] != m[1] else '%s%sRetail%s%s' % (m[1], m[2], m[2], m[3])

    def join(m):
        return m[0] if FOLDER_OF[m[5]] != m[2] else '%s%s%s%s%sRetail%s%s%s%s%s' % (m[1], m[2], m[1], m[3], m[4], m[4], m[3], m[4], m[5], m[4])
    count = [0]

    def counted(fn):
        def inner(m):
            out = fn(m)
            count[0] += out != m[0]
            return out
        return inner
    return JOIN_FORM.sub(counted(join), SEP_FORM.sub(counted(sep), text)), count[0]


def moves():
    for folder, names in FAMILIES.items():
        for name in names:
            yield '%s/%s' % (folder, name), '%s/Retail/%s' % (folder, name)


def git(*args):
    return subprocess.run(('git',) + args, check=True, capture_output=True).stdout.decode('utf8', 'surrogateescape')


def tracked():
    return [p for p in git('ls-files').split('\n') if p]


def rewritable(path):
    return path.endswith(TEXT) and not path.startswith(KEEP)


def read(path):
    with open(path, encoding='utf8', errors='surrogateescape', newline='') as f:
        return f.read()


def fix_includes(path, text, moved):
    """A quoted include looks beside the includer first. One that works only by a moved file sitting beside the file naming it, or the
    reverse, is written from the client root instead, as includes here are. `moved` is old path -> new path."""
    if not path.endswith(('.cpp', '.h', '.c', '.inc')):
        return text, 0
    here = os.path.dirname(path)
    count = [0]

    def fix(m):
        inc = m[1]
        target = os.path.normpath(os.path.join(here, inc)).replace('\\', '/')
        if not target.startswith('client/') or not os.path.isfile(target) or (path in moved) == (target in moved):
            return m[0]
        count[0] += 1
        return m[0].replace('"%s"' % inc, '"%s"' % moved.get(target, target)[len('client/'):])
    return INCLUDE.sub(fix, text), count[0]


def includes_off(files):
    """After the move: a moved file with a quoted include above it, the one thing fix_includes does not expect to leave."""
    now = {b for _, b in moves()}
    return ['%s includes "%s"' % (p, inc) for p in files if p in now and p.endswith(('.cpp', '.h', '.c', '.inc'))
            for inc in INCLUDE.findall(read(p)) if inc.startswith('..')]


def selftest():
    cases = [
        ('#include "Engine/Source/Frame/RetailXML.h"', '#include "Engine/Source/Frame/Retail/RetailXML.h"'),
        ('[x](../../client/Engine/Source/Model2/M2Retail.cpp)', '[x](../../client/Engine/Source/Model2/Retail/M2Retail.cpp)'),
        ('Frame\\RetailWidgets.cpp', 'Frame\\Retail\\RetailWidgets.cpp'),
        ('"client\\\\WoW\\\\Source\\\\WorldClient\\\\RetailFog.h"', '"client\\\\WoW\\\\Source\\\\WorldClient\\\\Retail\\\\RetailFog.h"'),
        ('root + "/WoW/Source/WorldClient/MapObjRetail.cpp"', 'root + "/WoW/Source/WorldClient/Retail/MapObjRetail.cpp"'),
        ('os.path.join(ROOT, "client", "Engine", "Source", "Model2", "M2RetailRender.cpp")', 'os.path.join(ROOT, "client", "Engine", "Source", "Model2", "Retail", "M2RetailRender.cpp")'),
        ("os.path.join('LiquidSystem', 'RetailWaterPrograms.inc')", "os.path.join('LiquidSystem', 'Retail', 'RetailWaterPrograms.inc')"),
        ('WorldClient/M3WorldRender.cpp:12', 'WorldClient/Retail/M3WorldRender.cpp:12'),
        ('Engine/Frame/RetailAtlas.cpp', 'Engine/Frame/Retail/RetailAtlas.cpp'),
        # already moved, a bare name, a folder that only looks the same, another folder's file of that name: all left alone
        ('Frame/Retail/RetailXML.h', 'Frame/Retail/RetailXML.h'),
        ('in RetailFog.cpp, RetailFog.h', 'in RetailFog.cpp, RetailFog.h'),
        ('ScriptFrame/RetailXML.h', 'ScriptFrame/RetailXML.h'),
        ('Model2/RetailXML.h', 'Model2/RetailXML.h'),
        ('WoW/Source/Retail/Core/Blp.cpp', 'WoW/Source/Retail/Core/Blp.cpp'),
        ('Frame/RetailWidgetsExtra.cpp', 'Frame/RetailWidgetsExtra.cpp'),
    ]
    bad = 0
    for given, want in cases:
        got, _ = rewrite(given)
        twice, n = rewrite(got)
        if got != want or n:
            print('OFF %r gave %r, wanted %r%s' % (given, got, want, '' if not n else ', and moved again'))
            bad += 1
    print('%d forms, %d off' % (len(cases), bad))
    return 1 if bad else 0


def old_paths_left(files):
    left = []
    for p in files:
        if rewritable(p) and os.path.exists(p):
            if rewrite(read(p))[1]:
                left.append(p)
    return left


def verify():
    """From the tree as it stands: every file in its new place, no old path, nothing that needed the old place."""
    bad = 0
    for a, b in moves():
        if os.path.exists(a) or not os.path.exists(b):
            print('OFF', a, 'still there' if os.path.exists(a) else '', b, 'missing' if not os.path.exists(b) else '')
            bad += 1
    files = tracked()
    for p in old_paths_left(files):
        print('OFF old path left in', p)
        bad += 1
    for line in includes_off(files):
        print('OFF', line)
        bad += 1
    print('%d off after the move' % bad)
    return 1 if bad else 0


def done_plan():
    t = read(PLAN)
    done, n = re.subn(r'\*\*Not done yet:.*?\*\*[^\n]*', '**Done**, in the commit that holds this line: `git log --follow` on a moved file shows its history.', t, count=1)
    if not n:
        sys.exit('%s has no "Not done yet" line' % PLAN)
    with open(PLAN, 'w', encoding='utf8', errors='surrogateescape', newline='') as f:
        f.write(done)


def main():
    if '--selftest' in sys.argv:
        return selftest()
    if '--verify' in sys.argv:
        return verify()
    apply = '--apply' in sys.argv
    if selftest():
        return 1
    bad = 0
    for a, b in moves():
        known = subprocess.run(['git', 'ls-files', '--error-unmatch', a], capture_output=True).returncode == 0
        if not known or os.path.exists(b):
            print('OFF', a, 'tracked' if known else 'not tracked', 'target there' if os.path.exists(b) else '')
            bad += 1
        print('git mv %s %s' % (a, b))
    files = tracked()
    up = {'client/' + p for p in git('ls-tree', '-r', '--name-only', UPSTREAM).split('\n') if p}
    named = {a for a, _ in moves()} | STAY
    for p in files:
        if (p.startswith(('client/Engine/Source/', 'client/WoW/Source/')) and p.endswith(('.cpp', '.h', '.inc')) and '/Retail/' not in p
                and '/ThirdParty/' not in p and '/CGxDeviceD3d11/' not in p and p not in up and p not in named):
            print('NOTE ours among the original\'s, in neither list, stays where it is:', p)
    worktrees = [l for l in git('worktree', 'list', '--porcelain').split('\n') if l.startswith('worktree ')]
    if len(worktrees) > 1 and '--allow-lanes' not in sys.argv:
        print('OFF %d worktrees: a move conflicts with every lane that edits a moved file' % len(worktrees))
        bad += 1
    dirty = [l for l in git('status', '--porcelain', '--untracked-files=no').split('\n') if l]
    if dirty and apply:
        print('OFF %d changed files: commit first, so the one commit holds the move and nothing else' % len(dirty))
        bad += 1
    if bad:
        print('%d off%s' % (bad, ': nothing done' if apply else ''))
        return 1
    rewritten = {}
    moved = dict(moves())
    for p in files:
        if rewritable(p):
            out, n = rewrite(read(p))
            out, m = fix_includes(p, out, moved)
            if n or m:
                rewritten[p] = (out, n + m)
    print('%d moves, %d files, %d paths rewritten' % (sum(1 for _ in moves()), len(rewritten), sum(n for _, n in rewritten.values())))
    if not apply:
        return 0
    for p, (out, _) in rewritten.items():
        with open(p, 'w', encoding='utf8', errors='surrogateescape', newline='') as f:
            f.write(out)
    for a, b in moves():
        os.makedirs(os.path.dirname(b), exist_ok=True)
        subprocess.run(['git', 'mv', a, b], check=True)
    done_plan()
    for p, pairs in PROSE.items():
        text = read(p)
        for old, new in pairs:
            text = text.replace(old, new)
        with open(p, 'w', encoding='utf8', errors='surrogateescape', newline='') as f:
            f.write(text)
    git('add', '-u')
    if verify():
        print('Off after the move: git reset --hard HEAD puts it back')
        return 1
    print('Staged. Build it, then: git commit, one commit. git log --follow shows a moved file\'s history. To undo: git reset --hard HEAD')
    return 0


if __name__ == '__main__':
    sys.exit(main())
