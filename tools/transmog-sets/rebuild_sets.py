"""rebuild_sets.py - the Sets tab carries every retail-visible transmog set that is FULL on our realm (owner 2026-12-04: "add all
sets same like atherion ... only keep sets that are full not missing any items").

  python -I rebuild_sets.py [--dbc <DBFilesClient dir>] [--stage <extra stage root>] [--out <report dir>] [--write]

Rule (tsets.py): a retail set (12.1.5.70961, tsets.retail_visible) is listed when every distinct appearance of its TransmogSetItem
rows resolves to one of our items whose display draws on all 22 bodies (10 classic races + Goblin, both sexes: helm models per
race, 3D pieces per race, body textures for both sexes, buckle / shoulder / cape / weapon files). Sources of one appearance are
interchangeable. A set whose TransmogSetItem names an ItemModifiedAppearance retail's own table lacks is not listed.
ItemSet rows (ids unchanged): 1,000,000 + TransmogSet id; an armour slot the set lists with several looks (chest or robe,
alternate shoulders) gives one row per choice (id + 10,000 * k, at most 4), every row complete. Not written: a set whose look is
already a native set's (its displays a subset of a native set's), and a piece list identical to an earlier set's.
Native ItemSet rows (< 1,000,000) stay (server set bonuses); a native set whose piece does not draw leaves the Sets tab (its
category-55 Appearances row goes), as rebuild_itemsets.py did.
Writes ItemSet.dbc, Appearances.dbc, ItemAppearances.dbc into --dbc (remove + write; hard-linked copies elsewhere stay) with
--write, and <out>/sets_rebuilt.json (every set's decision)."""
import argparse
import collections
import itertools
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tsets  # noqa: E402
from retail_tables import load, OUT  # noqa: E402

CAT = {1: (1, 0), 3: (2, 0), 4: (6, 0), 5: (4, 0), 20: (4, 0), 6: (9, 0), 7: (10, 0), 8: (11, 0), 9: (7, 0), 10: (8, 0),
       16: (3, 0), 19: (5, 0), 13: (13, 14), 17: (13, 14), 21: (13, 0), 22: (14, 0), 23: (14, 0), 14: (14, 0),
       15: (12, 0), 25: (12, 0), 26: (12, 0), 12: (0, 0)}
ARM_KEYS = {1, 3, 5, 6, 7, 8, 9, 10, 16}
MAX_COMBOS = 4


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dbc', default=os.path.join(tsets.TM, 'out-full', 'stage', 'DBFilesClient'))
    ap.add_argument('--stage', action='append', default=[])
    ap.add_argument('--out', default=OUT)
    ap.add_argument('--write', action='store_true')
    args = ap.parse_args()
    t = load()
    retail = tsets.Retail(t)
    vis, exc = tsets.retail_visible(t)
    ours = tsets.Ours(args.dbc)
    files = tsets.Files([os.path.join(tsets.TM, 'out-full', 'stage')] + args.stage)
    items = ours.items
    cache = {}

    def pick(a):
        if a not in cache:
            best, why = None, 'no item'
            for i in tsets.resolve(retail, ours, a):
                p, _n = tsets.display_problems(ours, files, i)
                if not p:
                    best = i; break
                if why == 'no item':
                    why = 'not drawable: ' + p[0]
            cache[a] = (best, why)
        return cache[a]

    # native sets: which leave the tab (a piece that does not draw)
    native = [r for r in ours.sets.rows if r[0] < tsets.SET_BASE]
    nat_disp, nat_bad, nat_goblin = [], {}, {}
    draw_cache = {}

    def draws(i):
        if i not in draw_cache:
            draw_cache[i] = tsets.display_problems(ours, files, i)[0]
        return draw_cache[i]
    tab_native = {r[1] for r in ours.app.rows if r[5] == 55 and r[0] < 2_000_000}
    for r in native:
        its = [i for i in r[18:35] if i]
        ds = {items[i][5] for i in its if i in items}
        bad, gob = [], []
        for i in its:
            if i not in items:
                bad.append((i, 'no Item.dbc row')); continue
            if items[i][6] not in tsets.ARM | tsets.WEAPON_INV or not draws(i):
                continue
            # native (3.3.5 / Ascension) sets: a gap on Goblin bodies only, or one sex's body texture (what the original client
            # ships), is reported, not dropped (owner question; RETAIL-RACES phase 4 owns per-race fallbacks)
            real = [p for p in draws(i) if not tsets.goblin_only(p) and ' only for ' not in p]
            (bad if real else gob).append((i, (real or draws(i))[0]))
        if gob and not bad and r[0] in tab_native:
            nat_goblin[r[0]] = gob
        if ds and not bad:
            nat_disp.append(ds)
        if bad and r[0] in tab_native:
            nat_bad[r[0]] = bad

    rows = list(native)
    strs = bytearray(ours.sets.strs[:])
    # keep native strings only: rebuild the string block from the native rows' names
    strs = bytearray(b'\0')
    name_off = {}

    def S(x):
        if x not in name_off:
            name_off[x] = len(strs); strs.extend(x.encode('utf-8') + b'\0')
        return name_off[x]
    for r in rows:
        r[1] = S(ours.sets.s(r[1])) if r[1] else 0
    seen_lists = set()
    st = collections.Counter()
    decisions = {}
    used_natives = set()
    for sid, info in sorted(vis.items()):
        apps, lost = retail.set_appearances(sid)
        if lost:
            st['dropped: retail table lacks a piece (encrypted / unreleased)'] += 1
            decisions[sid] = {'name': info['name'], 'status': 'dropped', 'reason': 'retail table lacks a piece', 'lost_ima': lost}
            continue
        cands = collections.OrderedDict()
        missing = []
        for a, inv, prim in sorted(apps, key=lambda x: not x[2]):
            it, why = pick(a)
            if it is None:
                missing.append({'a': a, 'slot': tsets.SLOT_NAME.get(inv, str(inv)), 'why': why}); continue
            k = 5 if items[it][6] == 20 else items[it][6]
            cands.setdefault(k, [])
            if it not in cands[k]:
                cands[k].append(it)
        if missing:
            why = 'piece missing (no item)' if any(m['why'] == 'no item' for m in missing) else 'piece does not draw on every body'
            st['dropped: ' + why] += 1
            decisions[sid] = {'name': info['name'], 'status': 'dropped', 'reason': why, 'missing': missing}
            continue
        fixed, alts = [], []
        for k, v in cands.items():
            if k in ARM_KEYS and len(v) > 1:
                alts.append(v[:MAX_COMBOS])
            else:
                fixed += v[:(2 if k in (13, 21, 22, 14, 23) else 1)]
        combos = list(itertools.islice(itertools.product(*alts), MAX_COMBOS)) if alts else [()]
        written = []
        for ci, combo in enumerate(combos):
            pieces = fixed + list(combo)
            arm = [i for i in pieces if items[i][6] in tsets.ARM]
            pieces = (arm + [i for i in pieces if i not in arm])[:17]
            if not arm:
                st['set rows skipped: no armour piece'] += 1; continue
            key = tuple(sorted(pieces))
            if key in seen_lists:
                st['set rows skipped: identical to an earlier set'] += 1; continue
            ds = {items[i][5] for i in pieces}
            if any(ds <= n for n in nat_disp):
                st['set rows skipped: the look is a native set'] += 1; continue
            seen_lists.add(key)
            rid = tsets.SET_BASE + sid + 10_000 * ci
            rows.append([rid, S(info['name'])] + [0] * 15 + [16712190] + pieces + [0] * (17 - len(pieces)) + [0] * 18)
            written.append(rid)
            used_natives.update(i for i in pieces if i < tsets.ITEM_BASE)
        if written:
            st['sets listed'] += 1
            st['set rows written'] += len(written)
            decisions[sid] = {'name': info['name'], 'status': 'listed', 'rows': written, 'tags': info['tags']}
        else:
            st['complete but not written (native duplicate / identical / no armour)'] += 1
            decisions[sid] = {'name': info['name'], 'status': 'covered', 'tags': info['tags']}
    rows.sort(key=lambda r: r[0])
    assert all(len(r) == ours.sets.fc for r in rows)

    # wardrobe rows for native items a set uses that the wardrobe lacks (rebuild_itemsets.py step 1)
    app_rows, ia_rows = list(ours.app.rows), list(ours.iad.rows)
    app_ids = {r[0] for r in app_rows}
    ia_ids = {r[0] for r in ia_rows}
    ia_items = {r[1] for r in ia_rows}
    added = 0
    for i in sorted(used_natives - ia_items):
        a = next((x for x in sorted(retail.ias_of_item.get(i, ())) if tsets.APP_BASE + x not in app_ids and
                  tsets.IA_BASE + x not in ia_ids), None)
        if a is None:
            st['native set piece without a free wardrobe id'] += 1; continue
        c1, c2 = CAT.get(items[i][6], (0, 0))
        app_rows.append([tsets.APP_BASE + a, i, 0, i, 0, c1, c2, 0, i, 0, 0, 100, 1, 1, 1, 1, 1])
        ia_rows.append([tsets.IA_BASE + a, i, tsets.APP_BASE + a])
        app_ids.add(tsets.APP_BASE + a); ia_ids.add(tsets.IA_BASE + a); added += 1
    st['wardrobe rows added for native set pieces'] = added
    # category-55 rows: one per transmog set row; native sets whose piece does not draw leave the tab
    tmpl = next(r for r in app_rows if r[5] == 55 and r[0] < 1_000_000)
    app_rows = [r for r in app_rows if not (r[5] == 55 and (r[0] >= 2_000_000 or r[1] in nat_bad))]
    for s in rows:
        if s[0] < tsets.SET_BASE:
            continue
        r = list(tmpl); r[0] = 2_000_000 + s[0]; r[1] = s[0]; r[3] = s[0]; r[8] = s[0]
        app_rows.append(r)
    app_rows.sort(key=lambda r: r[0]); ia_rows.sort(key=lambda r: r[0])
    st['native sets in the tab'] = len(tab_native - set(nat_bad))
    st['native sets leaving the tab (a piece does not draw)'] = len(nat_bad)
    st['native sets kept with a Goblin-only / one-sex texture gap (reported)'] = len(nat_goblin)
    st['category-55 rows'] = sum(1 for r in app_rows if r[5] == 55)
    print(json.dumps(st, indent=1))
    os.makedirs(args.out, exist_ok=True)
    json.dump({'build': t['_build'], 'counts': st, 'excluded': collections.Counter(exc.values()), 'sets': decisions,
               'native_dropped': {str(k): v for k, v in nat_bad.items()},
               'native_goblin_gap': {str(k): v for k, v in nat_goblin.items()}},
              open(os.path.join(args.out, 'sets_rebuilt.json'), 'w'), indent=0, default=list)
    if args.write:
        tsets.write_dbc(os.path.join(args.dbc, 'ItemSet.dbc'), ours.sets, rows, bytes(strs))
        tsets.write_dbc(os.path.join(args.dbc, 'Appearances.dbc'), ours.app, app_rows, ours.app.strs)
        tsets.write_dbc(os.path.join(args.dbc, 'ItemAppearances.dbc'), ours.iad, ia_rows, ours.iad.strs)
        print('written', args.dbc)


if __name__ == '__main__':
    main()
