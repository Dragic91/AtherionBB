"""Manastorm: the reward catalogue (docs/manastorm/MANASTORM_REWARDS.md) as data, for the walk and the S5 migrations.

The catalogue's rows ("| C3 | ...", "| K3 | ...", "| V1e | ...") each carry the status of a CoA reward in their "Atherion
counterpart" column: kept, adjusted, replaced, ours, new, not ported. A replaced row's items are not ported: S5 writes no row
of them (item_template, npc_vendor, conditions on them), and their checklist rows say "replaced: MANASTORM_REWARDS.md <row>".
Their place is the catalogue's own "Ours: ..." reward, S8's work.

Which items a replaced row names is read here by hand (REPLACED), because the catalogue names them in prose: the K3 row lists
the cache's contents beside the cache itself, V1e and V1f name their items in V1's list. check() proves the hand list against
the catalogue: each row exists with the status said, each item's id (or V1e's range) is in the row or in V1, and every row
the catalogue marks replaced or not ported is either listed here or names no item.

  python -I manastorm_catalogue.py             print the replaced items, exit 1 on a fault
  python -I manastorm_catalogue.py --mutate    the catalogue's K3 read as kept (must fail)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
REPO = HERE.parents[2]
REWARDS = REPO / 'docs' / 'manastorm' / 'MANASTORM_REWARDS.md'

# catalogue row -> (what the row's status must say, the items it replaces: ids, or (low, high) for a range read from V1)
REPLACED = {
    'C3': ('**replaced**', [375250]),                              # Rune of Ascension (CoA's database names it Rune of Descension)
    'K3': ('**replaced**', [97885, 97886, 1278049, 1278048]),      # the Wildcard cache's card packs and Cases (not the cache 1478052)
    'K6': ('Case is **replaced**', [1278049, 1278048]),            # the Treasure Keeper is kept; its Case is replaced
    'V1e': ('**replaced', (1500126, 1500153)),                     # the seven utility Tomes, V1's "1500126-1500153"
    'V1f': ('**replaced**', [2903513, 309907, 280760, 350411]),    # Mystic Altar, Recalibrator Pylon, S.A.V.I.O.R, Brewing Staff
}
# the gameobjects a replaced row's items place: (row, entry, its name as the catalogue writes it). V1f's Mechanical Mystic
# Altar: item 2903513's spell 991572 summons object 245006 (34_manastorm_mechanical_altar_object.sql:1), for Mystic Enchanting
REPLACED_OBJECTS = [('V1f', 245006, 'Mechanical Mystic Altar')]
# replaced or not-ported rows that name no item S5 could write
NO_ITEMS = {'P5': "Ascension's vanity filter: a shop flag, no item"}
# the legacy currency key C3's rule rows still name (C4: "not granted by the module after SQL 38; recorded only")
LEGACY = {111381: ('C3', 'C4: Mark of Ascension, its legacy key')}


def rows(text=None):
    """row id -> {'status': the counterpart column, 'text': the whole row}, for every catalogue table."""
    text = text if text is not None else REWARDS.read_text(encoding='utf-8')
    out, col = {}, None
    for ln in text.splitlines():
        if ln.startswith('| # |'):
            head = [c.strip() for c in ln.strip('|').split('|')]
            col = next((i for i, c in enumerate(head) if c.startswith('Atherion counterpart')), None)
            width = len(head)
            continue
        m = re.match(r'^\| ([A-Z][0-9]+[a-z]?) \|', ln)
        if m and col is not None:
            cells = [c.strip() for c in ln.strip('|').split('|')]
            # a sub-row (V1a-V1f) spans its parent's middle columns: its counterpart is its last cell
            st = cells[col] if len(cells) == width else cells[-1]
            out[m.group(1)] = {'status': st, 'text': ln}
    return out


def ours_text(status):
    """the catalogue's own replacement, the "Ours: ..." part of a row's counterpart (else the whole status)."""
    m = re.search(r'Ours: (.*)', status)
    return (m.group(1) if m else status).strip()


def replaced_items(item_ids, text=None):
    """item id -> [catalogue rows that replace it]; item_ids: the items the extract knows (for V1e's range)."""
    out = {}
    for row, (_, ids) in REPLACED.items():
        if isinstance(ids, tuple):
            ids = sorted(i for i in item_ids if ids[0] <= i <= ids[1])
        for i in ids:
            out.setdefault(i, []).append(row)
    return out


def replaced_objects():
    """gameobject entry -> [catalogue rows that replace it]."""
    out = {}
    for row, entry, _ in REPLACED_OBJECTS:
        out.setdefault(entry, []).append(row)
    return out


def check(item_ids, mutate=False):
    text = REWARDS.read_text(encoding='utf-8')
    cat = rows(text)
    if mutate:
        cat['K3']['status'] = '**kept**'
        print('mutation: the catalogue\'s K3 read as kept')
    fails = []
    v1 = cat.get('V1', {}).get('text', '')
    for row, (want, ids) in REPLACED.items():
        r = cat.get(row)
        if r is None:
            fails.append(f'catalogue row {row}: absent in MANASTORM_REWARDS.md')
            continue
        if want not in r['status']:
            fails.append(f'catalogue row {row}: its status is "{r["status"][:60]}", the hand list says {want}')
        if isinstance(ids, tuple):
            if f'{ids[0]}-{ids[1]}' not in v1:
                fails.append(f'catalogue row {row}: V1 does not name the range {ids[0]}-{ids[1]}')
            if not any(ids[0] <= i <= ids[1] for i in item_ids):
                fails.append(f'catalogue row {row}: no item of the extract in {ids[0]}-{ids[1]}')
        else:
            for i in ids:
                if str(i) not in r['text'] and str(i) not in v1:
                    fails.append(f'catalogue row {row}: item {i} is named neither in the row nor in V1')
    for row, entry, name in REPLACED_OBJECTS:
        r = cat.get(row)
        if r is None or name not in r['text']:
            fails.append(f'catalogue row {row}: does not name {name} (gameobject {entry} the hand list replaces with it)')
    for row, r in cat.items():
        st = r['status']
        if (st.startswith('**replaced') or st.startswith('**not ported')) and row not in REPLACED and row not in NO_ITEMS:
            fails.append(f'catalogue row {row} is {st[:30]} and neither REPLACED nor NO_ITEMS lists it: say which items it replaces')
    return cat, fails


def main():
    import argparse
    sys.path.insert(0, str(HERE.parent))
    import manastorm_load_checks as lc
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--mutate', action='store_true')
    a = ap.parse_args()
    items = {int(r['key'].split('|')[0]) for r in lc.read_tsv(lc.DATA / 'quests_loot_vendors.tsv') if r['table'] == 'item_template'}
    cat, fails = check(items, a.mutate)
    for i, rr in sorted(replaced_items(items).items()):
        print(f'{i}: replaced by {", ".join(rr)}')
    for f in fails:
        print('FAIL', f)
    print('catalogue: ' + ('PASS' if not fails else f'FAIL ({len(fails)})'))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
