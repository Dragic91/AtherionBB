#!/usr/bin/env python3
"""Match carved orphan blobs to current archive members (identical / same head / best similarity)."""
import os, sys, hashlib, difflib
carved, tree = sys.argv[1], sys.argv[2]
members = {}
for root, _, files in os.walk(tree):
    for fn in files:
        if fn.lower().endswith(('.lua', '.xml', '.toc')):
            p = os.path.join(root, fn)
            members[os.path.relpath(p, tree)] = open(p, 'rb').read()
for fn in sorted(os.listdir(carved), key=lambda s: int(s.split('_')[1].split('.')[0])):
    d = open(os.path.join(carved, fn), 'rb').read()
    same = [k for k, v in members.items() if v == d]
    if same:
        print(fn, len(d), 'IDENTICAL to', same); continue
    cands = sorted(members.items(), key=lambda kv: -difflib.SequenceMatcher(None, kv[1][:400], d[:400]).quick_ratio())[:15]
    best = max(cands, key=lambda kv: difflib.SequenceMatcher(None, kv[1][:3000], d[:3000]).ratio())
    r = difflib.SequenceMatcher(None, best[1], d).quick_ratio()
    print(fn, len(d), 'BEST', best[0], len(best[1]), 'ratio %.3f' % r)
