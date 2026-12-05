"""build_todo.py - split the scoped displays into the rows build (armour, many a process) and the helm build (one a process).
usage: build_todo.py <scope_displays.txt> <log dir>  -> <log dir>/rows_todo.txt, helm_todo.txt (displays not built yet)"""
import json
import os
import sys

W = r'E:\Bronzebeard\external\Eclipse-DEV\work\bb'
want = open(sys.argv[1]).read().split()
P = json.load(open(os.path.join(W, 'plan.json')))
inv = json.load(open(os.path.join(W, 'inventory.json')))['displays']
rows, helms, unplanned, done = [], [], [], 0
for d in want:
    e = P.get(d)
    slot = (inv.get(d) or {}).get('slot') or (e or {}).get('slot')
    if not isinstance(e, dict) and d not in inv:
        unplanned.append(d); continue
    if isinstance(e, dict) and e.get('ok') in (True, 'True'):
        done += 1; continue
    (helms if slot == 'head' else rows).append(d)
for n, l in (('rows_todo.txt', rows), ('helm_todo.txt', helms), ('unplanned.txt', unplanned)):
    open(os.path.join(sys.argv[2], n), 'w', newline='\n').write('\n'.join(l) + ('\n' if l else ''))
print('scoped', len(want), '| already built', done, '| rows', len(rows), '| helms', len(helms), '| not in the plan', len(unplanned))
