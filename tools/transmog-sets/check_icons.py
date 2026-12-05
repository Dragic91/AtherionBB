"""check_icons.py - every transmog item the new tables add has its inventory icon (Interface\\Icons\\<name>.blp) in our stage or
the client's own archives.  usage: check_icons.py <new DBFilesClient> <old DBFilesClient>  -> prints the missing icon names"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tsets  # noqa: E402

new, old = sys.argv[1], sys.argv[2]
items = tsets.DBC(os.path.join(new, 'Item.dbc'))
before = {r[0] for r in tsets.DBC(os.path.join(old, 'Item.dbc')).rows}
idi = tsets.DBC(os.path.join(new, 'ItemDisplayInfo.dbc'))
di = {r[0]: r for r in idi.rows}
stage = os.path.join(tsets.TM, 'out-full', 'stage', 'Interface', 'Icons')
have = {f.lower() for f in os.listdir(stage)}
pre = 'interface' + tsets.BS + 'icons' + tsets.BS
for line in open(os.path.join(tsets.TM, 'ref', 'native_all2.txt'), encoding='utf-8', errors='replace'):
    p = line.rstrip('\n').split(' ', 1)[-1].lower()
    if p.startswith(pre):
        have.add(p[len(pre):])
tot, miss = 0, []
for r in items.rows:
    if r[0] >= tsets.ITEM_BASE and r[0] not in before:
        tot += 1
        icon = idi.s(di[r[5]][5]).lower()
        if icon + '.blp' not in have:
            miss.append((r[0], icon))
print('new items', tot, '| icon missing', len(miss), miss[:10])
