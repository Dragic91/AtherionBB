"""rebuild_itemsets.py - make the Sets tab carry EVERY retail TransmogSet, each with every one of its pieces.

Fixes found by audit_sets.py:
 1. a retail ItemAppearance counts as 'covered' when its retail ITEM exists in Item.dbc, but the wardrobe only knows displays that
    have an ItemAppearances row: ~1,000 shoulder looks (the native item exists, its display is not collectable) had no wardrobe
    entry -> add Appearances + ItemAppearances rows for the native item (no model work).
 2. the set export dropped any piece that was not a brand-new look (it only kept pieces whose exact retail item had an IA row) and
    any set without a new look -> rebuild every named set, one piece per distinct appearance, resolved to:
      new item (10,000,000 + IA)  >  native item with an IA row on the same display  >  the native item itself (rows added in 1.)
 3. sets that duplicate a native set's look (same display set, or a subset) are skipped; identical piece lists are kept once.
Reads out-full\\stage\\DBFilesClient (+ ref\\ItemSet.dbc.keep for the native, reworded ItemSet rows), rewrites Appearances /
ItemAppearances / ItemSet in place (stage + scratch_rebuild_y)."""
import csv, json, os, sys, struct, collections, itertools
sys.path.insert(0, r'E:\Bronzebeard\work\transmog\tools')
from dbcio import DBC

TM = r'E:\Bronzebeard\work\transmog'
R = r'E:\Bronzebeard\external\Eclipse-DEV\re\out\races\db2-12.1.0.69933' + chr(92)
S = TM + r'\out-full\stage\DBFilesClient' + chr(92)
Y = TM + r'\out-full\scratch_rebuild_y\DBFilesClient' + chr(92)
ITEM_BASE, APP_BASE, IA_BASE = 10_000_000, 1_000_000, 1_000_000
CAT = {1: (1, 0), 3: (2, 0), 4: (6, 0), 5: (4, 0), 20: (4, 0), 6: (9, 0), 7: (10, 0), 8: (11, 0), 9: (7, 0), 10: (8, 0),
       16: (3, 0), 19: (5, 0), 13: (13, 14), 17: (13, 14), 21: (13, 0), 22: (14, 0), 23: (14, 0), 14: (14, 0),
       15: (12, 0), 25: (12, 0), 26: (12, 0), 12: (0, 0)}
ARM = {1, 3, 5, 6, 7, 8, 9, 10, 16, 20}
INTERNAL = __import__('re').compile(r'VFX|Unlock|\bTEST\b|^\d+\.|Placeholder|Recolor \d', 2)   # retail-internal set names
MIN_ARM = 5                 # owner 2026-11-23: only FULL sets (chest or robe + legs + >= 5 armour pieces)
ARM_KEYS = {1, 3, 5, 6, 7, 8, 9, 10, 16}
SLOTNUM = {'head': 1, 'shoulder': 3, 'chest': 5, 'waist': 6, 'legs': 7, 'feet': 8, 'wrist': 9, 'hands': 10, 'back': 16}      # the client counts these (not shirt 4 / tabard 19)


def tab(n):
    return list(csv.DictReader(open(R + n + '.csv', encoding='utf-8', newline='')))


def write(name, d, rows, strs):
    for dst in (S + name, Y + name):
        if os.path.exists(dst):
            os.remove(dst)
    with open(S + name, 'wb') as o:
        o.write(struct.pack('<4s4I', d.m, len(rows), d.fc, d.rs, len(strs)))
        for r in rows:
            o.write(struct.pack('<%dI' % d.fc, *r))
        o.write(strs)
    os.link(S + name, Y + name)


item = DBC(S + 'Item.dbc'); ia = DBC(S + 'ItemAppearances.dbc'); app = DBC(S + 'Appearances.dbc')
idi = DBC(S + 'ItemDisplayInfo.dbc')
_di = {r[0]: r for r in idi.rows}
# a NATIVE look is only usable when every file its display references exists (model, textures, body regions): dispcheck.py
sys.path.insert(0, TM + chr(92) + 'tools')
import dispcheck as _DC


def model_ok(i):
    """native display with a missing model / texture draws the blue-white checker (or green): such a look is not collectable"""
    if items[i][5] >= 2_000_000:
        return True
    return not _DC.piece_problems(i)


keep = DBC(TM + r'\ref\ItemSet.dbc.keep')
items = {r[0]: r for r in item.rows}
missing = json.load(open(r'E:\Bronzebeard\external\Eclipse-DEV\work\bb\inventory\missing.json'))
ima = {r['ID']: r for r in tab('ItemModifiedAppearance')}
byia = collections.defaultdict(list)
for r in ima.values():
    byia[r['ItemAppearanceID']].append(int(r['ItemID']))

# ---- 1. wardrobe rows for looks whose native item exists but whose display the wardrobe lacks
ia_item = {r[1] for r in ia.rows}
ia_ids = {r[0] for r in ia.rows}
disp_item = {}                                           # display -> an item that has an ItemAppearances row
for i in sorted(ia_item):
    if i in items:
        disp_item.setdefault(items[i][5], i)
app_ids = {r[0] for r in app.rows}
added_ia = 0
rep_native = {}                                          # retail IA -> native item to use inside sets
for a, its in sorted(byia.items(), key=lambda kv: int(kv[0])):
    if a in missing:
        continue
    inc = [i for i in its if i in items and items[i][5] and model_ok(i)]
    if not inc:
        continue
    hit = next((i for i in inc if items[i][5] in disp_item), None)
    if hit is not None:
        rep_native[a] = disp_item[items[hit][5]]
        continue
    i = inc[0]
    inv = items[i][6]
    if i in ia_item or IA_BASE + int(a) in ia_ids or APP_BASE + int(a) in app_ids:
        rep_native[a] = i
        continue
    c1, c2 = CAT.get(inv, (0, 0))
    app.rows.append([APP_BASE + int(a), i, 0, i, 0, c1, c2, 0, i, 0, 0, 100, 1, 1, 1, 1, 1])
    ia.rows.append([IA_BASE + int(a), i, APP_BASE + int(a)])
    ia_item.add(i); ia_ids.add(IA_BASE + int(a)); app_ids.add(APP_BASE + int(a))
    disp_item.setdefault(items[i][5], i)
    rep_native[a] = i
    added_ia += 1
# 1b. hide the wardrobe entries of NATIVE armour looks whose files are missing (they draw the blue-white box / green); the retail
#     look is built as a new item where retail still has it (add_unmodelled.py), so only the broken duplicate goes away
broken_ia = [r for r in ia.rows if r[1] in items and items[r[1]][1] == 4 and items[r[1]][5] < 2_000_000 and _DC.piece_problems(r[1])]
drop_ia_ids = {r[0] for r in broken_ia}
drop_app_ids = {r[2] for r in broken_ia}
ia.rows = [r for r in ia.rows if r[0] not in drop_ia_ids]
app.rows = [r for r in app.rows if r[0] not in drop_app_ids]
print('broken native wardrobe entries hidden:', len(broken_ia))
# 1c. models that render wrong in game (found by the full Sets sweep: helm_cloth_pvpmage_f_01 draws a screen-filling green glow quad):
#     hide their wardrobe entries and keep every set that holds one out of the Sets tab
BAD_STEMS = ('helm_cloth_pvpmage_f_01',
             # stand-ins that draw NOTHING: geoset-only retail hoods (our classic bodies have no hood geosets) and failed weapon
             # builds - an invisible look is never offered (owner 2026-11-23); lshoulder_invisible stays (asymmetric shoulders render)
             'helm_invisible__sbinv', 'weapon_invisible__sbinv')


def _model_of(d):
    if d not in _di or not _di[d][1]:
        return ''
    o = _di[d][1]
    return idi.strs[o:idi.strs.index(bytes(1), o)].decode('utf-8', 'replace').lower()


bad_items = {i for i, r in items.items() if r[5] >= 2_000_000 and any(b in _model_of(r[5]) for b in BAD_STEMS)}
# ported armour looks that only work for one gender or lack helm files for some race (found by audit_gender_race.py): a female or another
# race would see a box or nothing, so they are not offered at all
gender_race_bad = {i for i, r in items.items() if r[1] == 4 and r[5] >= 2_000_000 and r[6] in ARM and _DC.piece_problems(i, True)}
print('ported armour looks with a gender/race/file gap hidden:', len(gender_race_bad))
bad_items |= gender_race_bad
# back looks whose only visible part was an oversize 3D piece (export_collections drops those) and that have no cape texture draw nothing
_over = set(json.load(open(TM + r'\ref\oversize_back_displays.json'))) if os.path.exists(TM + r'\ref\oversize_back_displays.json') else set()
_noshow = {i for i, r in items.items() if r[5] in _over and not (_di.get(r[5]) and _di[r[5]][3])}
print('back looks left invisible by a dropped oversize piece, hidden:', len(_noshow))
bad_items |= _noshow
bad_app = {r[2] for r in ia.rows if r[1] in bad_items}
ia.rows = [r for r in ia.rows if r[1] not in bad_items]
app.rows = [r for r in app.rows if r[0] not in bad_app]
print('bad-render wardrobe entries hidden:', len(bad_app))
app.rows.sort(key=lambda r: r[0]); ia.rows.sort(key=lambda r: r[0])
print('wardrobe rows added for uncollectable looks:', added_ia)

# ---- 2. every named retail set -> ItemSet rows
native = [r for r in keep.rows if r[0] < 1_000_000]
nat_disp = []
for r in native:
    ds = {items[i][5] for i in r[18:35] if i and i in items}
    if ds:
        nat_disp.append(ds)
set_ima = collections.defaultdict(list)
for r in tab('TransmogSetItem'):
    set_ima[r['TransmogSetID']].append(r['ItemModifiedAppearanceID'])
strs = bytearray(keep.strs)
rows = list(native)
seen_lists = set()
native_ias = set()          # retail appearances whose set piece uses the client's own (3.3.5) look
st = collections.Counter()
for ts in tab('TransmogSet'):
    sid = ts['ID']
    if not ts['Name_lang'] or 'DNT' in ts['Name_lang'] or ts['Name_lang'].startswith('[') or INTERNAL.search(ts['Name_lang']):
        st['no name / DNT'] += 1; continue
    uniq = set()
    nat_here = set()
    cands = collections.OrderedDict()      # body slot -> the distinct retail appearances the set lists for it (as items)
    lost_slots = set()                     # armour slots with a listed appearance we cannot build
    lost_here = False
    for mid in set_ima.get(sid, []):
        im = ima.get(mid)
        if not im:
            continue
        a_ = im['ItemAppearanceID']
        if a_ in uniq:
            continue
        uniq.add(a_)
        ni = ITEM_BASE + int(a_)
        if a_ in missing and ni in items:
            it = ni
        elif a_ in rep_native:
            it = rep_native[a_]
            nat_here.add(a_)
        else:
            st['piece lost'] += 1
            lost_here = True
            mi = missing.get(a_)
            if mi and mi['dt'] < 11 and mi['slot'] in SLOTNUM:
                lost_slots.add(SLOTNUM[mi['slot']])
            else:
                for i in byia.get(a_, []):
                    if items.get(i) and items[i][1] == 4 and items[i][6] in ARM:
                        lost_slots.add(5 if items[i][6] == 20 else items[i][6]); break
            continue
        k = 5 if items[it][6] == 20 else items[it][6]
        cands.setdefault(k, []).append(it)
    # a set is only listed when every armour slot it has works (a slot whose only appearance is unbuildable drops the set)
    if lost_here:
        st['incomplete set dropped'] += 1; continue
    # a slot listed with several different appearances (chest + robe, alternate shoulders): every retail-valid choice is its OWN
    # complete set, never a mix; non-armour slots keep the first (two for one-handers)
    fixed, alts = [], []
    for k, v in cands.items():
        if k in ARM_KEYS:
            (alts if len(v) > 1 else fixed).append((k, v[:2]) if len(v) > 1 else (k, v[:1]))
        else:
            fixed.append((k, v[:(2 if k == 13 else 1)]))
            st['slot variant dropped'] += max(0, len(v) - (2 if k == 13 else 1))
    combos = list(itertools.islice(itertools.product(*[v for _, v in alts]), 4)) if alts else [()]
    for ci, combo in enumerate(combos):
        pieces = []
        for k, v in fixed:
            pieces += v
        pieces += list(combo)
        if any(i in bad_items for i in pieces):
            st['set with a badly rendering piece'] += 1; continue
        arm = [i for i in pieces if items[i][1] == 4 and items[i][6] in ARM]
        if len(arm) < 2:
            st['<2 armour pieces'] += 1; continue
        slots = {5 if items[i][6] == 20 else items[i][6] for i in arm}
        if len(arm) < MIN_ARM or 5 not in slots or 7 not in slots:
            st['partial set (needs chest + legs + %d armour pieces)' % MIN_ARM] += 1; continue      # only full sets are listed
        pieces = arm + [i for i in pieces if i not in arm]
        pieces = pieces[:17]
        key = tuple(sorted(pieces))
        if key in seen_lists:
            st['identical to another set'] += 1; continue
        ds = {items[i][5] for i in pieces}
        if any(ds <= n for n in nat_disp):
            st['duplicate of a native set'] += 1; continue
        seen_lists.add(key)
        off = len(strs); strs.extend(ts['Name_lang'].encode('utf-8') + bytes([0]))
        row = [1_000_000 + int(sid) + 10_000 * ci, off] + [0] * 15 + [16712190] + pieces + [0] * (17 - len(pieces)) + [0] * 8 + [0] * 8 + [0, 0]
        assert len(row) == keep.fc
        rows.append(row); st['sets written'] += 1
        native_ias |= nat_here
        if ci:
            st['alternate-slot sets'] += 1
# native rows the server never had: the client table carries extra native ItemSet rows (Obsidiansteel Marauder, Vicious Gladiator's ...) whose
# pieces are not in item_template; DataDir (the server) has 2,155 native rows and no item points at the others, so they are removed here
import struct as _st
_b = open(TM + chr(92) + 'ref' + chr(92) + 'ItemSet.datadir.dbc', 'rb').read()
_n, _, _rs, _ = _st.unpack_from('<4xIIII', _b, 0)
dd_native = {_st.unpack_from('<I', _b, 20 + i * _rs)[0] for i in range(_n)}
dd_native = {i for i in dd_native if i < 1_000_000}
client_only = {r[0] for r in rows if r[0] < 1_000_000 and r[0] not in dd_native}
rows = [r for r in rows if r[0] >= 1_000_000 or r[0] in dd_native]
st['client-only native rows removed'] = len(client_only)
rows.sort(key=lambda r: r[0])
# a NATIVE set that lost a piece to the hiding in 1b is no longer complete: drop it (only full sets are listed)
hidden_items = {r[1] for r in broken_ia}
drop_native = {r[0] for r in rows if r[0] < 1_000_000 and any(i in hidden_items for i in r[18:35] if i)}
# GAMEPLAY: a native ItemSet row also carries the set-bonus spells the server applies - it is NEVER removed. A native set that lost a piece
# to the hiding in 1b only leaves the Sets TAB (its category-55 Appearances row is dropped below).
drop_native |= client_only
st['native set dropped (piece hidden)'] = len(drop_native)
print(dict(st))

# ---- 3. drop stale set appearances (category 55, id >= 2,000,000) and add one per written set
app.rows = [r for r in app.rows if not (r[5] == 55 and (r[0] >= 2_000_000 or r[1] in drop_native))]
tmpl = next(r for r in app.rows if r[5] == 55 and r[0] < 1_000_000)
n55 = 0
for s in rows:
    if s[0] < 1_000_000:
        continue
    r = list(tmpl); r[0] = 2_000_000 + s[0]; r[1] = s[0]; r[3] = s[0]; r[8] = s[0]
    app.rows.append(r); n55 += 1
app.rows.sort(key=lambda r: r[0])
print('set appearances (category 55):', n55)
write('ItemSet.dbc', keep, rows, bytes(strs))
write('Appearances.dbc', app, app.rows, app.strs)
write('ItemAppearances.dbc', ia, ia.rows, ia.strs)
json.dump(sorted(native_ias, key=int), open(TM + r'\ref\native_ias_in_sets.json', 'w'))
json.dump({'wardrobe_rows_added': added_ia, 'sets': dict(st), 'set_appearances': n55}, open(TM + r'\ref\itemsets_rebuilt.json', 'w'))
