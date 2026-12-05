"""scope_gaps.py - put every buildable missing set piece of inventory.py's report into the Eclipse bb line's scope, so the normal
plan -> fetch -> build -> export path ports it from retail as a new item (10,000,000 + ItemAppearance id).

  python -I scope_gaps.py <inventory.json> [--apply]

A piece is scoped when it is the missing piece of a retail-visible set that retail's own table describes completely (no lost
ItemModifiedAppearance), the appearance exists in the 12.1.0.69933 tables the line plans from (a 12.1.5-only appearance needs the
70961 overlay, overlay_70961.py), and it is armour (weapons: the bb line's weapons.csv path, not used here). Ported looks that
were built as an invisible stand-in (geoset-only hoods, failed weapons) are not retried: our classic bodies cannot draw them.
Native looks that do not draw (missing files, an Ascension item that reuses the retail id for another item, the base look of a
multi-look item standing in for a heroic/mythic look) are ported like add_unmodelled.py did. Idempotent; --apply writes
missing.json + pieces.csv (backup in D:\\atherion-work\\wardrobe-sets\\backup-pre)."""
import collections
import csv
import json
import os
import sys

os.environ.setdefault('ECLIPSE_LINE', 'bb')
ECL = r'E:\Bronzebeard\external\Eclipse-DEV'
for p in (r'\tools\midnight', r'\tools\lib', r'\tools'):
    sys.path.insert(0, ECL + p)
import mn_common as C  # noqa: E402

ARMOR = {'0': 'misc', '1': 'cloth', '2': 'leather', '3': 'mail', '4': 'plate', '5': 'cosmetic', '6': 'shield'}
WEAPON_INV = {13, 14, 15, 17, 21, 22, 23, 25, 26}


def main():
    inv = json.load(open(sys.argv[1]))
    apply = '--apply' in sys.argv
    app = {r['ID']: r for r in C.table('ItemAppearance')}
    cand, skipped = set(), collections.Counter()
    for s in inv['sets'].values():
        if s['status'] == 'complete':
            continue
        if s['retail_ima_lost']:
            skipped['set has a piece retail itself lacks'] += 1
            continue
        for p in s['pieces']:
            if p['ok']:
                continue
            a = str(p['a'])
            if a not in app:
                skipped['12.1.5-only appearance (overlay)'] += 1; continue
            if p['inv'] in WEAPON_INV:
                skipped['weapon piece'] += 1; continue
            if any(t['item'] >= 10_000_000 and any('invisible stand-in' in x for x in t['problems']) for t in p['tried']):
                skipped['ported as invisible stand-in (hood / weapon)'] += 1; continue
            cand.add(a)
    print('appearances to scope:', len(cand), dict(skipped))
    mpath = os.path.join(C.CURATED, 'missing.json')
    missing = json.load(open(mpath))
    ima_by_app = collections.defaultdict(list)
    for r in C.table('ItemModifiedAppearance'):
        ima_by_app[r['ItemAppearanceID']].append(r)
    item = {r['ID']: r for r in C.table('Item', ('ID', 'ClassID', 'SubclassID', 'InventoryType', 'SheatheType', 'IconFileDataID'))}
    sparse = {r['ID']: r for r in C.table('ItemSparse', ('ID', 'Display_lang', 'OverallQualityID', 'ExpansionID'))}
    set_of_ima = collections.defaultdict(set)
    for r in C.table('TransmogSetItem'):
        set_of_ima[r['ItemModifiedAppearanceID']].add(r['TransmogSetID'])
    pcsv = os.path.join(C.CURATED, 'pieces.csv')
    rows = list(csv.DictReader(open(pcsv, encoding='utf-8', newline='')))
    have_disp = {r['display'] for r in rows}
    added = added_disp = 0
    displays = set()
    for aid in sorted(cand, key=int):
        a = app[aid]
        imas = ima_by_app.get(aid)
        did = a['ItemDisplayInfoID']
        dt = int(a['DisplayType'])
        if not imas or did in ('', '0'):
            skipped['no display'] += 1; continue
        displays.add(did)
        if aid in missing:
            continue                     # already in scope (never planned / failed): the plan picks it up again
        ids = {int(r['ItemID']) for r in imas}
        base = [r for r in imas if r['ItemAppearanceModifierID'] == '0'] or imas
        iid = str(min(int(r['ItemID']) for r in base))
        it = item.get(iid, {})
        sp = sparse.get(iid, {})
        sets = sorted({s for r in imas for s in set_of_ima.get(r['ID'], ())}, key=int)
        missing[aid] = {'display': did, 'item': int(iid), 'slot': C.SLOT.get(dt, 'type%d' % dt), 'dt': dt, 'items': sorted(ids),
                        'sets': sets, 'expansion': sp.get('ExpansionID', ''), 'name': sp.get('Display_lang', ''),
                        'quality': int(sp.get('OverallQualityID') or 0)}
        added += 1
        if did not in have_disp:
            have_disp.add(did)
            rows.append({'item_id': iid, 'name': sp.get('Display_lang', ''),
                         'armor': ARMOR.get(it.get('SubclassID', '') if it.get('ClassID') == '4' else '0', 'misc'),
                         'inventory_type': it.get('InventoryType', '0'), 'display_type': str(dt), 'display': did,
                         'quality': sp.get('OverallQualityID', '0')})
            added_disp += 1
    out = os.path.join(os.path.dirname(sys.argv[1]), 'scope_displays.txt')
    open(out, 'w', newline='\n').write('\n'.join(sorted(displays, key=int)) + '\n')
    print('new missing.json rows', added, '| new pieces.csv displays', added_disp, '| displays to build', len(displays), '->', out)
    if apply:
        json.dump(missing, open(mpath, 'w'))
        with open(pcsv, 'w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, ['item_id', 'name', 'armor', 'inventory_type', 'display_type', 'display', 'quality'])
            w.writeheader()
            w.writerows(rows)
        print('written', mpath, pcsv)


if __name__ == '__main__':
    main()
