"""tsets.py - shared logic of the wardrobe-sets tools: retail's visible transmog sets, our client tables, how each retail
appearance resolves to one of our items and whether that item draws on every body our client draws.

Our tables: a client DBFilesClient folder (default E:\\Bronzebeard\\work\\transmog\\out-full\\stage\\DBFilesClient, the 0.4.27/0.4.28
tables). Files: ref\\native_all2.txt (every file of the client's own archives) + the out-full\\stage tree (everything we built),
plus any extra stage roots given (a new build's stage).

ID spaces (unchanged from bb_export.py): item 10,000,000 + ItemAppearance id; Appearances / ItemAppearances 1,000,000 + IA id;
ItemDisplayInfo 2,000,000 + retail display id; ItemSet 1,000,000 + TransmogSet id + 10,000 * k (k = alternate-slot choice).
"""
import collections
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
TM = r'E:\Bronzebeard\work\transmog'
BS = chr(92)
ITEM_BASE, APP_BASE, IA_BASE, DISP_BASE, SET_BASE = 10_000_000, 1_000_000, 1_000_000, 2_000_000, 1_000_000

# the realm's playable races (ChrRaces id -> client file prefix): the 10 classic races + Goblin
RACES = {1: 'Hu', 2: 'Or', 3: 'Dw', 4: 'Ni', 5: 'Sc', 6: 'Ta', 7: 'Gn', 8: 'Tr', 9: 'Go', 10: 'Be', 11: 'Dr'}
REALM_RACE_BITS = sum(1 << (r - 1) for r in RACES)
# realm classes: the 9 classic classes + Death Knight (Warcraft Reborn: the original classes; CoA's classless mode is not ours)
REALM_CLASS_BITS = sum(1 << (c - 1) for c in (1, 2, 3, 4, 5, 6, 7, 8, 9, 11))
INTERNAL = re.compile(r'VFX|Unlock|\bTEST\b|^\d+\.|Placeholder|Recolor \d', re.I)   # retail-internal set names
SET_NOT_IN_UI, SET_HIDDEN_UNTIL_COLLECTED, SET_ALLIANCE, SET_HORDE, SET_PVP = 0x1, 0x2, 0x4, 0x8, 0x10
ARM = {1, 3, 5, 6, 7, 8, 9, 10, 16, 20}
WEAPON_INV = {13, 14, 15, 17, 21, 22, 23, 25, 26}
# CoA ItemCollections.cpp kSlotFolders by the item slot index the client passes (head 0 .. cape 10)
SLOT_INDEX = {1: 0, 3: 1, 4: 2, 5: 3, 20: 3, 6: 4, 7: 5, 8: 6, 9: 7, 10: 8, 19: 9, 16: 10}
SLOT_FOLDERS = ['Head', 'Shoulder', 'Collections', 'Collections', 'Waist', 'Collections', 'Collections', 'Collections',
                'Collections', '', 'Cape']
SLOT_NAME = {1: 'head', 3: 'shoulder', 4: 'shirt', 5: 'chest', 20: 'chest', 6: 'waist', 7: 'legs', 8: 'feet', 9: 'wrist',
             10: 'hands', 16: 'back', 19: 'tabard', 13: 'weapon', 17: 'weapon2h', 21: 'mainhand', 22: 'offhand',
             14: 'shield', 23: 'holdable', 15: 'ranged', 25: 'thrown', 26: 'ranged', 12: 'misc', 0: 'none'}
# 3D models that draw nothing (stand-ins for retail pieces our bodies cannot carry): a look built on one is not drawable
INVISIBLE_STEMS = ('helm_invisible__sbinv', 'weapon_invisible__sbinv')
BAD_STEMS = ('helm_cloth_pvpmage_f_01',) + INVISIBLE_STEMS
STANDIN = 'piece_invisible__sbinv'


class DBC:
    def __init__(self, path):
        d = open(path, 'rb').read()
        self.m, self.rc, self.fc, self.rs, self.ss = struct.unpack('<4s4I', d[:20])
        self.rows = [list(struct.unpack_from('<%dI' % self.fc, d, 20 + i * self.rs)) for i in range(self.rc)]
        self.strs = d[20 + self.rc * self.rs:]

    def s(self, o):
        if not o:
            return ''
        return self.strs[o:self.strs.index(b'\0', o)].decode('utf-8', 'replace')


def write_dbc(path, like, rows, strs):
    if os.path.exists(path):
        os.remove(path)            # never write through a hard link into another stage
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as o:
        o.write(struct.pack('<4s4I', like.m, len(rows), like.fc, like.rs, len(strs)))
        for r in rows:
            o.write(struct.pack('<%dI' % like.fc, *[x & 0xFFFFFFFF for x in r]))
        o.write(strs)


# ---------------------------------------------------------------------------------------------------- retail
def retail_visible(t):
    """(visible, excluded) over retail's TransmogSet. visible: {set id: info}; excluded: {set id: reason}.
    Rule (AtherionWoW retail_wardrobe.py + transmog_sets_walk.py, retail's GetBaseSets/GetVariantSets):
      out  Flags & 0x1 (not in the sets UI), sets with no TransmogSetItem rows, unnamed / DNT / internal test names;
      out  a ConditionID whose race mask admits none of the realm's 11 races (retail never lists it to such a character);
      in   everything else, base sets and their variants (each its own row in our Sets tab); hidden-until-collected (0x2),
           faction-only (0x4/0x8), class-masked sets and conditions on quests / modifier trees / covenants are IN and counted
           apart (the realm has no side of those conditions; AtherionWoW asks only the race)."""
    cond = {r['ID']: r for r in t['PlayerCondition']}
    pieces = collections.Counter(r['TransmogSetID'] for r in t['TransmogSetItem'])
    vis, exc = {}, {}
    for r in t['TransmogSet']:
        sid, name, fl = r['ID'], r['Name_lang'] or '', r['Flags'] & 0xFFFFFFFF
        if fl & SET_NOT_IN_UI:
            exc[sid] = 'flag 0x1 (not in sets UI)'; continue
        if not pieces.get(sid):
            exc[sid] = 'no pieces'; continue
        if not name or 'DNT' in name or name.startswith('[') or INTERNAL.search(name):
            exc[sid] = 'unnamed / DNT / internal name'; continue
        tags = []
        c = cond.get(r['ConditionID']) if r['ConditionID'] else None
        if c:
            rm = c['RaceMasks']
            low = (rm[0] if isinstance(rm, (list, tuple)) else rm) & 0xFFFFFFFF
            high = (rm[1] if isinstance(rm, (list, tuple)) and len(rm) > 1 else 0) & 0xFFFFFFFF
            if low or high:
                if not low & REALM_RACE_BITS:
                    exc[sid] = 'race condition admits none of the realm races'; continue
                tags.append('race-condition')
            if c.get('CovenantID'):
                tags.append('covenant-condition')
            if c.get('ModifierTreeID'):
                tags.append('modifier-tree-condition')
            if any(_nz(c.get(k)) for k in ('PrevQuestID', 'CurrQuestID', 'CurrentCompletedQuestID', 'Achievement')):
                tags.append('quest-condition')
            if not tags:
                tags.append('other-condition')
        if fl & SET_HIDDEN_UNTIL_COLLECTED:
            tags.append('hidden-until-collected')
        if fl & (SET_ALLIANCE | SET_HORDE):
            tags.append('faction-only')
        cm = r['ClassMask'] & 0xFFFFFFFF
        if cm and not cm & REALM_CLASS_BITS:
            tags.append('class-not-on-realm')
        vis[sid] = {'id': sid, 'name': name, 'flags': fl, 'classmask': cm, 'parent': r['ParentTransmogSetID'],
                    'group': r['TransmogSetGroupID'], 'expansion': r['ExpansionID'], 'tags': tags}
    return vis, exc


class Retail:
    def __init__(self, t):
        self.t = t
        self.ima = {r['ID']: r for r in t['ItemModifiedAppearance']}
        self.ia = {r['ID']: r for r in t['ItemAppearance']}
        self.item = {r['ID']: r for r in t['Item']}
        self.sparse = {r['ID']: r for r in t['ItemSparse']}
        self.ts = {r['ID']: r for r in t['TransmogSet']}
        self.set_items = collections.defaultdict(list)
        for r in t['TransmogSetItem']:
            self.set_items[r['TransmogSetID']].append(r)
        self.items_of_ia = collections.defaultdict(list)     # appearance -> [(item, modifier)]
        for r in t['ItemModifiedAppearance']:
            self.items_of_ia[r['ItemAppearanceID']].append((r['ItemID'], r['ItemAppearanceModifierID']))
        self.ias_of_item = collections.defaultdict(set)
        for r in t['ItemModifiedAppearance']:
            self.ias_of_item[r['ItemID']].add(r['ItemAppearanceID'])

    def inv_of_ia(self, a):
        for i, _ in self.items_of_ia.get(a, []):
            it = self.item.get(i)
            if it:
                return it['InventoryType']
        return 0

    def set_appearances(self, sid):
        """the set's pieces as distinct appearances: [(appearance, slot inv, primary?)], plus the IMA ids retail lacks"""
        out, seen, lost = [], {}, []
        for r in self.set_items.get(sid, []):
            m = self.ima.get(r['ItemModifiedAppearanceID'])
            if not m:
                lost.append(r['ItemModifiedAppearanceID']); continue
            a = m['ItemAppearanceID']
            inv = (self.item.get(m['ItemID']) or {}).get('InventoryType', 0)
            if a in seen:
                if r['Flags'] & 1:
                    out[seen[a]] = (a, out[seen[a]][1], True)
                continue
            seen[a] = len(out)
            out.append((a, inv, bool(r['Flags'] & 1)))
        return out, lost


# ---------------------------------------------------------------------------------------------------- ours
class Files:
    """every file the client can load: the client's own archives (ref\\native_all2.txt) + our stage roots"""
    def __init__(self, stage_roots):
        self.have = set()
        for line in open(os.path.join(TM, 'ref', 'native_all2.txt'), encoding='utf-8', errors='replace'):
            p = line.rstrip('\n').split(' ', 1)[-1].replace('/', BS).lower()
            self.have.add(p)
        self.standin = set()
        for root in stage_roots:
            sizes = None
            for d, _, fs in os.walk(os.path.join(root, 'Item')):
                rel = os.path.relpath(d, root).replace('/', BS).lower()
                coll = rel.endswith('collections' + BS + 'eclipsebb')
                for f in fs:
                    p = rel + BS + f.lower()
                    self.have.add(p)
                    if coll and f.lower().endswith('.m2') and os.path.getsize(os.path.join(d, f)) == 1264:
                        self.standin.add(p)
        self.dirs = collections.defaultdict(set)
        for p in self.have:
            d, _, f = p.rpartition(BS)
            self.dirs[d].add(f)

    def exists(self, path):
        return path.replace('/', BS).lower() in self.have


class Ours:
    def __init__(self, dbc_dir):
        self.dir = dbc_dir
        j = lambda n: os.path.join(dbc_dir, n + '.dbc')
        self.item_dbc = DBC(j('Item'))
        self.idi = DBC(j('ItemDisplayInfo'))
        self.iad = DBC(j('ItemAppearances'))
        self.app = DBC(j('Appearances'))
        self.sets = DBC(j('ItemSet'))
        self.coll = DBC(j('ItemDisplayInfoCollections'))
        self.items = {r[0]: r for r in self.item_dbc.rows}
        self.di = {r[0]: r for r in self.idi.rows}
        self.wardrobe_items = {r[1] for r in self.iad.rows}
        self.coll_of = collections.defaultdict(list)
        for r in self.coll.rows:
            self.coll_of[r[1]].append(self.coll.s(r[4]))


# ---------------------------------------------------------------------------------------------------- drawability
def _m2(name):
    n = name.replace('/', BS)
    low = n.lower()
    for ext in ('.mdx', '.mdl', '.m2'):
        if low.endswith(ext):
            return n[:-len(ext)]
    return n


def _blp(name):
    n = name.replace('/', BS)
    return n if n.lower().endswith('.blp') else n + '.blp'


def _nz(v):
    if isinstance(v, (list, tuple)):
        return any(v)
    return bool(v)


def display_problems(ours, files, item_id, strict_races=True):
    """what keeps the item's look from drawing on any of the realm's 22 bodies: [] when none.
    Returns (problems, notes); notes: 'standin:<n>' when invisible stand-ins cover bodies retail itself does not draw."""
    it = ours.items.get(item_id)
    if not it:
        return ['no Item.dbc row'], []
    d, inv = it[5], it[6]
    row = ours.di.get(d)
    if not d or not row:
        return ['no ItemDisplayInfo row (display %d)' % d], []
    out, notes = [], []
    model = [ours.idi.s(row[1]), ours.idi.s(row[2])]
    tex = [ours.idi.s(row[3]), ours.idi.s(row[4])]
    low = (model[0] + ' ' + model[1]).lower()
    if any(b in low for b in BAD_STEMS):
        out.append('model is an invisible stand-in / known bad render (%s)' % model[0])
        return out, notes
    oc = 'item' + BS + 'objectcomponents' + BS
    if inv == 1 and model[0]:
        stem = _m2(model[0]).lower()
        sub, _, base = stem.rpartition(BS)
        folder = (oc + 'head' + (BS + sub if sub else '')).rstrip(BS)
        names = files.dirs.get(folder, set())
        miss = []
        for rc, pre in RACES.items():
            for g in 'MF':
                if (base + '_' + pre.lower() + g.lower() + '.m2') not in names:
                    miss.append(pre + g)
        if len(miss) == 22:
            out.append('helm model missing for every body (%s)' % model[0])
        elif miss and strict_races:
            out.append('helm model missing for ' + ','.join(miss))
        if tex[0] and not files.exists(oc + 'head' + BS + _blp(tex[0])):
            out.append('helm texture missing %s' % tex[0])
    elif inv == 3:
        for k in (0, 1):
            if model[k] and not files.exists(oc + 'shoulder' + BS + _m2(model[k]) + '.m2'):
                out.append('shoulder model missing %s' % model[k])
            if tex[k] and not files.exists(oc + 'shoulder' + BS + _blp(tex[k])):
                out.append('shoulder texture missing %s' % tex[k])
    elif inv == 6:
        if model[0] and not files.exists(oc + 'waist' + BS + _m2(model[0]) + '.m2'):
            out.append('buckle model missing %s' % model[0])
    elif inv == 16:
        if tex[0] and not files.exists(oc + 'cape' + BS + _blp(tex[0])):
            out.append('cape texture missing %s' % tex[0])
    elif inv in WEAPON_INV:
        for k in (0, 1):
            if not model[k]:
                continue
            m = _m2(model[k])
            if not any(files.exists(oc + f + BS + m + '.m2') for f in ('weapon', 'shield')):
                out.append('weapon model missing %s' % model[k])
            elif tex[k] and not any(files.exists(oc + f + BS + _blp(tex[k])) for f in ('weapon', 'shield')):
                out.append('weapon texture missing %s' % tex[k])
        if not model[0] and inv != 23:
            out.append('weapon has no model')
    # body textures (8 regions)
    reg = ['armupper', 'armlower', 'hand', 'torsoupper', 'torsolower', 'legupper', 'leglower', 'foot']
    tc = 'item' + BS + 'texturecomponents' + BS
    for k, r in enumerate(reg):
        t = ours.idi.s(row[15 + k])
        if not t:
            continue
        b = tc + r + 'texture' + BS + _m2(t).lower()
        u = files.exists(b + '.blp') or files.exists(b + '_u.blp')
        m, f = files.exists(b + '_m.blp'), files.exists(b + '_f.blp')
        if not (u or (m and f)):
            if m or f:
                (out if strict_races else notes).append('%s texture only for %s (%s)' % (r, 'male' if m else 'female', t))
            else:
                out.append('%s texture missing (%s)' % (r, t))
    # 3D pieces (ItemDisplayInfoCollections): every race/sex model, the realm's ItemCollections.cpp path rule
    si = SLOT_INDEX.get(inv)
    standins = 0
    for name in ours.coll_of.get(d, []):
        if not name or si is None:
            continue
        folder = SLOT_FOLDERS[si]
        if si == 4:
            if not files.exists(oc + folder + BS + _m2(name) + '.m2'):
                out.append('3D piece missing %s' % name)
            continue
        miss = []
        for rc, pre in RACES.items():
            for g in 'MF':
                p = (oc + folder + BS + _m2(name) + '_' + pre + '_' + g + '.m2').lower()
                if p not in files.have:
                    miss.append(pre + g)
                elif p in files.standin:
                    standins += 1
        if miss:
            out.append('3D piece %s missing for %s' % (name.split(BS)[-1], ','.join(miss)))
    if standins:
        notes.append('standin:%d' % standins)
    return out, notes


def resolve(retail, ours, a):
    """our candidate items for retail appearance a, best first: the ported item (10M + a), then native items retail lists for a
    (the item as it drops, modifier 0, first) whose Item.dbc row has the same inventory slot"""
    out = []
    ni = ITEM_BASE + a
    if ni in ours.items:
        out.append(ni)
    rinv = retail.inv_of_ia(a)
    rinv = 5 if rinv == 20 else rinv
    nat = sorted(retail.items_of_ia.get(a, []), key=lambda x: (x[1] != 0, x[0]))
    for i, mod in nat:
        if i >= ITEM_BASE or i not in ours.items or i in out:
            continue
        r = ours.items[i]
        if not r[5]:
            continue
        inv = 5 if r[6] == 20 else r[6]
        if rinv and inv != rinv and not (rinv in WEAPON_INV and inv in WEAPON_INV):
            continue
        # a native (3.3.5/Ascension) item shows ONE look: retail's look of the item as it drops (modifier 0) or its only look
        if mod != 0 and len(retail.ias_of_item.get(i, ())) > 1:
            continue
        out.append(i)
    return out


def goblin_only(problem):
    """a problem that names missing bodies, all of them Goblin's (GoM / GoF)"""
    if ' missing for ' not in problem:
        return False
    bodies = problem.rsplit(' missing for ', 1)[1].split(',')
    return all(b.strip() in ('GoM', 'GoF') for b in bodies)
