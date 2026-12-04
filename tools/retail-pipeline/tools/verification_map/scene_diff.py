"""The world frame and scene files against Saty's 3.3.5 source: every line that differs, for `rn.scene` (docs/verification/REPROOF_WORLD.md).

  python scene_diff.py [path to references/saty-wowdecomp]

A removed or changed line of the original is what would change the frame's order; added lines are ours. Prints per file the
lines removed (changed) and added, then the removed lines themselves.
"""
import difflib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
SATY = sys.argv[1] if len(sys.argv) > 1 else r'E:\WOW FRESH AZEROTH CORE SERVER\AtherionWoW\references\saty-wowdecomp'
FILES = ['Ui/WorldFrame.cpp', 'WorldClient/CWorldSceneRender.cpp', 'WorldClient/World.cpp', 'WorldClient/World.h', 'WorldClient/shadow.cpp']


def lines(path):
    return open(path, encoding='utf-8', errors='replace').read().replace('\r\n', '\n').split('\n')


for name in FILES:
    a = lines(os.path.join(SATY, 'WoW', 'Source', name))
    b = lines(os.path.join(ROOT, 'client', 'WoW', 'Source', name))
    delta = [x for x in difflib.unified_diff(a, b, lineterm='', n=0) if x[:1] in '+-' and x[:3] not in ('+++', '---')]
    removed = [x for x in delta if x[0] == '-']
    print('%s: %d lines of the original changed, %d lines added' % (name, len(removed), len(delta) - len(removed)))
    for x in removed:
        print('   ', x[:120])
