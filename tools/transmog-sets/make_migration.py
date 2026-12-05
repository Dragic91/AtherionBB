"""make_migration.py - world DB migration for the retail-full wardrobe sets (the client/server tables rebuild_sets.py wrote).
Deterministic and idempotent; offline (no database read: the live state is what the 0.4.27 migration
rev_20261219_01_bb_transmog_full_sets_only.sql left, rebuilt from its inputs).

  python -I make_migration.py <out .sql> [--old <0.4.28 DBFilesClient dir>]

  1. item_template rows for every transmog item (>= 10,000,000) the new client tables have and 0.4.28's did not: taken from
     out-full\\world.sql (bb_export.py; DELETE + INSERT, so a rerun is harmless)
  2. item_template.itemset for every transmog item: reset to 0, then the LOWEST transmog set (>= 1,000,000) listing the item in
     itemId slots 1-10 (what the core reads, ItemSetEntryfmt)
  3. item_set_names, transmog range: rebuilt from the sets (slots 1-10); native items a transmog set lists get their row copied
     from item_template (INSERT IGNORE); native name rows the sets no longer list are deleted
Never touches a native set id or a native item's itemset."""
import collections
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tsets  # noqa: E402

TM = tsets.TM
NEW = os.path.join(TM, 'out-full', 'stage', 'DBFilesClient')


def listed(sets):
    first, names, nat, all_ = {}, {}, set(), set()
    for r in sorted(sets.rows, key=lambda r: r[0]):
        nm = sets.s(r[1])
        for i in r[18:28]:
            if not i:
                continue
            all_.add(i)
            if r[0] < tsets.SET_BASE:
                continue
            if i >= tsets.ITEM_BASE:
                if i not in first:
                    first[i] = r[0]; names[i] = nm
            else:
                nat.add(i)
    return first, names, nat, all_


def main():
    out_path = sys.argv[1]
    old_dir = sys.argv[sys.argv.index('--old') + 1] if '--old' in sys.argv else r'D:\atherion-work\wardrobe-sets\backup-pre\dbc-0428'
    sets, item = tsets.DBC(os.path.join(NEW, 'ItemSet.dbc')), tsets.DBC(os.path.join(NEW, 'Item.dbc'))
    osets, oitem = tsets.DBC(os.path.join(old_dir, 'ItemSet.dbc')), tsets.DBC(os.path.join(old_dir, 'Item.dbc'))
    inv_of = {r[0]: r[6] for r in item.rows}
    server_items = {r[0] for r in oitem.rows if r[0] >= tsets.ITEM_BASE}
    client_items = {r[0] for r in item.rows if r[0] >= tsets.ITEM_BASE}
    gone = server_items - client_items
    assert not gone, 'items the old tables had and the new lack: %s' % sorted(gone)[:5]
    new_rows = sorted(client_items - server_items)
    world = open(os.path.join(TM, 'out-full', 'world.sql'), encoding='utf-8').read()
    cols = re.search(r'INSERT INTO `item_template` \(([^)]*)\)', world).group(1)
    rows_by_entry = {}
    for line in world.split('\n'):
        m = re.match(r'^\((\d+),', line)
        if m:
            rows_by_entry[int(m.group(1))] = line.rstrip(',;')
    lack = [e for e in new_rows if e not in rows_by_entry]
    assert not lack, 'world.sql lacks %d new items, e.g. %s' % (len(lack), lack[:5])

    first, names, nat_in_set, listed_now = listed(sets)
    assert all(s >= tsets.SET_BASE for s in first.values())
    missing_items = [i for i in first if i not in client_items]
    assert not missing_items, 'set pieces with no item: %s' % missing_items[:5]
    # the native name rows the live table holds after 0.4.27 (its migration: live names minus the unlisted, plus the listed natives)
    _ofirst, _on, onat, olisted = listed(osets)
    live_names = {int(x) for x in open(os.path.join(TM, 'ref', 'live_setnames.txt')).read().split()}
    native_names_now = {e for e in live_names if e < tsets.ITEM_BASE and e in olisted} | onat
    stale = sorted(e for e in native_names_now if e not in listed_now)

    q = lambda s: s.replace(chr(92), chr(92) * 2).replace("'", "''")
    by_set = collections.defaultdict(list)
    for i, s in first.items():
        by_set[s].append(i)
    out = ['-- Bronzebeard wardrobe: every retail-visible transmog set that is full on the realm (retail 12.1.5.70961 TransmogSet,',
           '-- tools/transmog-sets/rebuild_sets.py). %d new item rows, itemset links for %d transmog items in %d sets, item_set_names'
           % (len(new_rows), len(first), len(by_set)),
           '-- rebuilt for the transmog range, %d native name rows no set lists any more removed. Native set ids untouched.' % len(stale),
           '-- Needs the matching client tables (patch-ZYCB) and server DataDir DBCs (ItemSet, Item, ItemDisplayInfo, Appearances,',
           '-- ItemAppearances) installed together.']
    if new_rows:
        for i in range(0, len(new_rows), 500):
            out.append('DELETE FROM `item_template` WHERE `entry` IN (%s);' % ','.join(map(str, new_rows[i:i + 500])))
        for i in range(0, len(new_rows), 500):
            out.append('INSERT INTO `item_template` (%s) VALUES\n%s;' % (cols, ',\n'.join(rows_by_entry[e] for e in new_rows[i:i + 500])))
    out.append('UPDATE `item_template` SET `itemset` = 0 WHERE `entry` BETWEEN 10000000 AND 10999999 AND `itemset` <> 0;')
    for s in sorted(by_set):
        out.append('UPDATE `item_template` SET `itemset` = %d WHERE `entry` IN (%s);' % (s, ','.join(map(str, sorted(by_set[s])))))
    out.append('DELETE FROM `item_set_names` WHERE `entry` BETWEEN 10000000 AND 10999999;')
    rows = sorted((i, q(names[i]), inv_of.get(i, 0)) for i in first)
    for i in range(0, len(rows), 500):
        out.append('INSERT INTO `item_set_names` (`entry`, `name`, `InventoryType`, `VerifiedBuild`) VALUES\n'
                   + ',\n'.join("(%d,'%s',%d,12340)" % r for r in rows[i:i + 500]) + ';')
    nl = sorted(nat_in_set)
    for i in range(0, len(nl), 500):
        out.append('INSERT IGNORE INTO `item_set_names` (`entry`, `name`, `InventoryType`, `VerifiedBuild`) SELECT `entry`, `name`, '
                   '`InventoryType`, 12340 FROM `item_template` WHERE `entry` IN (%s);' % ','.join(map(str, nl[i:i + 500])))
    for i in range(0, len(stale), 500):
        out.append('DELETE FROM `item_set_names` WHERE `entry` IN (%s);' % ','.join(map(str, stale[i:i + 500])))
    open(out_path, 'w', encoding='utf-8', newline='\n').write('\n'.join(out) + '\n')
    print('new item rows', len(new_rows), '| transmog items linked', len(first), 'in', len(by_set), 'sets | native set pieces', len(nl),
          '| stale native name rows', len(stale), '->', out_path)


if __name__ == '__main__':
    main()
