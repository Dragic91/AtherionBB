"""verify_tables.py - read the produced DBCs back and prove the Sets tab rule on them, independently of rebuild_sets.py's decisions.

  python -I verify_tables.py <DBFilesClient dir> [--stage <extra stage root>] [--sql <migration.sql>] [--old <0.4.28 DBFilesClient>]

  * every table: WDBC header, record size x count + string block = file size, ids unique
  * every transmog ItemSet row (>= 1,000,000): a name; 1..17 pieces; each piece an Item.dbc row whose display is an ItemDisplayInfo
    row and draws on all 22 bodies (tsets.display_problems: helm per race/sex, 3D pieces per race/sex, textures both sexes, buckle,
    shoulder, cape, weapon files); one category-55 Appearances row; its retail set retail-visible; every distinct appearance of the
    retail set resolves to a drawable item (the per-set completeness check)
  * every native set still in the tab: its pieces exist
  * with --sql: every transmog piece is either an item the server already has (0.4.28 tables) or inserted by the migration
Exit status 1 on any fault; writes <DBFilesClient dir>\\..\\..\\verify_tables.json beside nothing (prints the summary)."""
import argparse
import collections
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tsets  # noqa: E402
from retail_tables import load, OUT  # noqa: E402


def header_ok(path):
    d = open(path, 'rb').read()
    m, rc, fc, rs, ss = struct.unpack('<4s4I', d[:20])
    return m == b'WDBC' and 20 + rc * rs + ss == len(d) and rs == fc * 4, (rc, fc, len(d))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('dbc')
    ap.add_argument('--stage', action='append', default=[])
    ap.add_argument('--sql')
    ap.add_argument('--old', default=os.path.join(OUT, 'backup-pre', 'dbc-0428'))
    args = ap.parse_args()
    faults = []
    st = collections.Counter()
    for n in ('Item', 'ItemDisplayInfo', 'Appearances', 'ItemAppearances', 'ItemSet', 'ItemDisplayInfoCollections'):
        ok, info = header_ok(os.path.join(args.dbc, n + '.dbc'))
        st['table %s rows' % n] = info[0]
        if not ok:
            faults.append('table %s: bad header/size %s' % (n, info))
    ours = tsets.Ours(args.dbc)
    for name, rows in (('Item', ours.item_dbc.rows), ('ItemDisplayInfo', ours.idi.rows), ('ItemSet', ours.sets.rows),
                       ('Appearances', ours.app.rows), ('ItemAppearances', ours.iad.rows)):
        ids = [r[0] for r in rows]
        if len(ids) != len(set(ids)):
            faults.append('table %s: duplicate ids' % name)
    t = load()
    retail = tsets.Retail(t)
    vis, _exc = tsets.retail_visible(t)
    files = tsets.Files([os.path.join(tsets.TM, 'out-full', 'stage')] + args.stage)
    cat55 = collections.Counter(r[1] for r in ours.app.rows if r[5] == 55)
    draw = {}

    def problems(i):
        if i not in draw:
            draw[i] = tsets.display_problems(ours, files, i)[0]
        return draw[i]
    retail_listed = collections.defaultdict(list)
    piece_bodies = 0
    for r in ours.sets.rows:
        if r[0] < tsets.SET_BASE:
            continue
        st['transmog set rows'] += 1
        sid = (r[0] - tsets.SET_BASE) % 10000
        retail_listed[sid].append(r)
        its = [i for i in r[18:35] if i]
        if not ours.sets.s(r[1]):
            faults.append('set %d: no name' % r[0])
        if not its:
            faults.append('set %d: no pieces' % r[0])
        if cat55.get(r[0]) != 1:
            faults.append('set %d: %d category-55 rows' % (r[0], cat55.get(r[0], 0)))
        if sid not in vis:
            faults.append('set %d: retail set %d is not retail-visible' % (r[0], sid))
        for i in its:
            p = problems(i)
            if p:
                faults.append('set %d piece %d: %s' % (r[0], i, p[0]))
            else:
                piece_bodies += 22
            if i not in ours.wardrobe_items:
                st['set pieces without a wardrobe row (preview only)'] += 1
    st['retail sets listed'] = len(retail_listed)
    st['piece x body checks passed'] = piece_bodies
    # per-set completeness: every distinct appearance of the retail set has a drawable item
    for sid in retail_listed:
        apps, lost = retail.set_appearances(sid)
        if lost:
            faults.append('retail set %d: retail lacks pieces %s' % (sid, lost))
        for a, inv, prim in apps:
            ok = [i for i in tsets.resolve(retail, ours, a) if not problems(i)]
            if not ok:
                faults.append('retail set %d: appearance %d has no drawable item' % (sid, a))
            else:
                st['appearances checked'] += 1
    # native sets in the tab
    nat = {r[0]: r for r in ours.sets.rows if r[0] < tsets.SET_BASE}
    for sid, n in cat55.items():
        if sid >= tsets.SET_BASE:
            continue
        st['native sets in the tab'] += 1
        if sid not in nat:
            faults.append('native tab row %d: no ItemSet row' % sid)
        elif not all(i in ours.items for i in nat[sid][18:35] if i):  # noqa: E501
            faults.append('native set %d: a piece has no Item.dbc row' % sid)
    if args.sql:
        sql = open(args.sql, encoding='utf-8').read()
        inserted = set()
        for block in re.findall(r'INSERT INTO `item_template` \([^)]*\) VALUES\n(.*?);\n', sql, re.S):
            inserted |= {int(x) for x in re.findall(r'^\((\d+),', block, re.M)}
        old = {r[0] for r in tsets.DBC(os.path.join(args.old, 'Item.dbc')).rows if r[0] >= tsets.ITEM_BASE}
        for r in ours.sets.rows:
            if r[0] < tsets.SET_BASE:
                continue
            for i in r[18:35]:
                if i >= tsets.ITEM_BASE and i not in old and i not in inserted:
                    faults.append('item %d: neither on the server nor in the migration' % i)
        st['migration item rows'] = len(inserted)
    for k, v in sorted(st.items()):
        print('%-55s %s' % (k, v))
    print('faults:', len(faults))
    for f in faults[:40]:
        print('  ', f)
    json.dump({'counts': st, 'faults': faults}, open(os.path.join(OUT, 'verify_tables.json'), 'w'), indent=0)
    print('VERIFY-TABLES', 'OK' if not faults else 'FAIL')
    sys.exit(1 if faults else 0)


if __name__ == '__main__':
    main()
