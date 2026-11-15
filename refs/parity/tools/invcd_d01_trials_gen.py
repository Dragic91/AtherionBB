#!/usr/bin/env python3
"""D01: compare the client Challenge.dbc with the server's coa_challenge_definition (inv-cd, 2026-11-14).

Run in WSL:  python3 -I invcd_d01_trials_gen.py <db_def.tsv>
  db_def.tsv = `SELECT * FROM coa_challenge_definition` from bb_world (tab separated, with header).
  DBCs are read from ~/bb-runtime/run/data/dbc (the Ascension client set, patch-M).

Challenge.dbc layout used (53 uint32 fields, read raw):
  0 id, 5 flags, 6 ExclusiveGroup, 7 name (enUS of a 17-field locstring), 24 description,
  42 icon, 43 difficulty enum name, 44 IsTrial, 46 IsPrestige, 50 raid map (Raid Trials), 51 levels/sort, 52 category.

Findings this script prints:
  * the direct fields (name, icon, IsTrial, IsPrestige, ExclusiveGroup) of all 221 server definitions equal the
    client row (name up to trailing blanks);
  * flags bit 0x1 splits the client rows exactly: every one of the 221 server definitions has bit 0x1 clear
    (flags 0 or 2), every one of the 76 client rows without a server definition has it set (1, 3, or 16 for the
    Raid Trials). Bit 0x2 marks the affix challenges (Fleeting ... Animus). All DEPRECATED/TEST rows carry bit 0x1.
    So the CoA seed is "every client challenge not flagged 0x1"; the 0x1 rows are disabled in Ascension's own
    client data, and no definitions are generated for them (generating them would enable what the client disables).
"""
import csv
import os
import struct
import sys
from collections import Counter

DBC = os.path.expanduser('~/bb-runtime/run/data/dbc')


def load(table):
    with open(os.path.join(DBC, table + '.dbc'), 'rb') as f:
        b = f.read()
    _, n, fields, size, _ = struct.unpack_from('<4s4I', b, 0)
    recs = b[20:20 + n * size]
    strs = b[20 + n * size:]
    rows = [list(struct.unpack_from('<%dI' % fields, recs, i * size)) for i in range(n)]

    def s(o):
        if o <= 0 or o >= len(strs):
            return ''
        return strs[o:strs.find(b'\0', o)].decode('utf8', 'replace')
    return rows, s


def main():
    rows, s = load('Challenge')
    client = {v[0]: v for v in rows}
    with open(sys.argv[1], newline='') as f:
        server = list(csv.DictReader(f, delimiter='\t'))
    have = {int(r['id']) for r in server}

    match, diff = Counter(), []
    for r in server:
        v = client[int(r['id'])]
        gen = {'name': s(v[7]).strip(), 'icon': s(v[42]), 'isTrial': str(v[44]), 'isPrestige': str(v[46]),
               'exclusiveGroup': str(v[6])}
        for k, g in gen.items():
            if g == r[k].strip():
                match[k] += 1
            else:
                diff.append((r['id'], k, r[k], g))
    print('server definitions', len(server), 'client rows', len(rows))
    print('direct field matches', dict(match))
    for d in diff:
        print('  differs', d)

    split = Counter((v[0] in have, v[5]) for v in rows)
    print('(on server, flags) -> rows:', dict(sorted(split.items())))
    print('client rows without a server definition (flag, id, name):')
    for v in rows:
        if v[0] not in have:
            print('  %2d %4d %s' % (v[5], v[0], s(v[7]).strip()))
    trials = sum(1 for r in server if r['isTrial'] == '1' and r['isPrestige'] == '0')
    print('server non-prestige trials', trials)


if __name__ == '__main__':
    main()
