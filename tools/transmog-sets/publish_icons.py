"""publish_icons.py - the inventory icon of every built bb display (plan.json icon_fdid) that our stage lacks:
retail BLP -> 3.3.5 BLP (Eclipse's midnight_convert.tex335, bb_export.publish_icon's rule) -> out-full\\stage\\Interface\\Icons\\
eclipsebb_<fdid>.blp. bb_export.py in BB_DBC_ONLY mode names only icons the stage has, so run this before the tables.
Retail files the 69933 cache lacks come from the local 12.1.5 install (eclipse_local.py's rule).
usage (cwd Eclipse-DEV, ECLIPSE_LINE=bb): python eclipse_local.py publish_icons.py"""
import json
import os
import sys

os.environ.setdefault('ECLIPSE_LINE', 'bb')
ECL = r'E:\Bronzebeard\external\Eclipse-DEV'
for p in (r'\tools\midnight', r'\tools\lib', r'\tools', r'\tools\races'):
    sys.path.insert(0, ECL + p)
import mn_common as C  # noqa: E402
import retail_fetch as RF  # noqa: E402
import midnight_convert as V  # noqa: E402

STAGE_ICONS = r'E:\Bronzebeard\work\transmog\out-full\stage\Interface\Icons'
LOG = os.path.join(os.environ.get('WARDROBE_SETS_OUT', r'D:\atherion-work\wardrobe-sets'), 'logs', 'stage_icons.txt')
plan = json.load(open(os.path.join(C.WORK, 'plan.json')))
fd = sorted({int(e['icon_fdid']) for e in plan.values() if isinstance(e, dict) and e.get('icon_fdid')})
have = {f.lower() for f in os.listdir(STAGE_ICONS)}
todo = [f for f in fd if (C.ICON_STEM + str(f) + '.blp').lower() not in have]
RF.fetch(todo, quiet=True)
done, bad = [], []
for f in todo:
    try:
        data, _w = V.tex335(V.read_retail(f))
    except Exception as e:  # noqa: BLE001 - reported
        bad.append((f, str(e)[:80])); continue
    name = C.ICON_STEM + str(f) + '.blp'
    open(os.path.join(STAGE_ICONS, name), 'wb').write(data)
    done.append(os.path.join('Interface', 'Icons', name))
os.makedirs(os.path.dirname(LOG), exist_ok=True)
with open(LOG, 'a', encoding='utf-8', newline='\n') as f:
    f.write(''.join(x + '\n' for x in done))
print('icons wanted', len(fd), '| missing in stage', len(todo), '| written', len(done), '| failed', len(bad), bad[:5])
