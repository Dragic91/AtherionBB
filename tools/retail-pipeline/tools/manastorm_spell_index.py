"""Manastorm S3 review 3, finding 2: every index an appended spell carries, followed into the rows our realm lacks (a part
of manastorm_load_checks.py).

Each spell of spell_append.tsv (CoA's Spell.dbc row: the old id where it is renumbered, 1300179's row for the mobility
support rows, which copy it) names rows of other tables by id. Our realm loads every one of those tables from its DBC file
and merges a world table over it (LoadDBC with a dbtable name, DBCStores.cpp:275 and 281-383):

  field (SpellEntry, DBCStructure.h)        table                   our realm loads
  1   Category                              SpellCategory           SpellCategory.dbc + spellcategory_dbc (:364)
  18  RequiresSpellFocus                    SpellFocusObject        SpellFocusObject.dbc + spellfocusobject_dbc (:367)
  28  CastingTimeIndex                      SpellCastTimes          SpellCastTimes.dbc + spellcasttimes_dbc (:363)
  40  DurationIndex                         SpellDuration           SpellDuration.dbc + spellduration_dbc (:366)
  46  RangeIndex                            SpellRange              SpellRange.dbc + spellrange_dbc (:371)
  92-94 EffectRadiusIndex                   SpellRadius             SpellRadius.dbc + spellradius_dbc (:370)
  110-112 EffectMiscValue of an enchant     SpellItemEnchantment    SpellItemEnchantment.dbc + spellitemenchantment_dbc (:368)
     effect (53, 54, 92, 156)
  110-112 EffectMiscValue of aura 36        SpellShapeshiftForm     SpellShapeshiftForm.dbc + spellshapeshiftform_dbc (:373)
  113-115 EffectMiscValueB of effect 28     SummonProperties        SummonProperties.dbc + summonproperties_dbc (:376)
  222-223 TotemCategory                     TotemCategory           TotemCategory.dbc + totemcategory_dbc (:383)
  224 AreaGroupId                           AreaGroup               AreaGroup.dbc + areagroup_dbc (:281)
  226 RuneCostID                            SpellRuneCost           SpellRuneCost.dbc + spellrunecost_dbc (:372)
  233 SpellDifficultyId, and any            SpellDifficulty         SpellDifficulty.dbc + spelldifficulty_dbc (:365); the
     SpellDifficulty row listing the spell                          realm keys it by the row, whose four words name spells
  110-112 EffectMiscValue of a summon       creature_template       world table (ours, or added by the port)
     (28, 56) / of an object (50, 76, 104-107)  gameobject_template
  107-109 EffectItemType                    item_template           world table (ours, or added by the port)

For each row: the spells using it, CoA's row (the fields our realm reads, DBCfmt.h), and ours: the same row, a row of
ours that differs (our realm would read ours), or absent (a row to add). An index found in no table, neither ours nor
CoA's, is unresolved and fails the check (--mutate spellindex adds one).
Output: spell_index_rows.tsv.
"""
from __future__ import annotations

import collections
import struct
from pathlib import Path

FMT = {   # DBCfmt.h: the fields our realm reads ('x' unread)
    'SpellCategory': 'ni', 'SpellFocusObject': 'nxxxxxxxxxxxxxxxxx', 'SpellCastTimes': 'nixx', 'SpellDuration': 'niii',
    'SpellRange': 'nffffixxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx', 'SpellRadius': 'nfff',
    'SpellItemEnchantment': 'niiiiiiixxxiiissssssssssssssssxiiiiiii', 'SpellShapeshiftForm': 'nxxxxxxxxxxxxxxxxxxiixiiixxiiiiiiii',
    'SummonProperties': 'niiiii', 'TotemCategory': 'nxxxxxxxxxxxxxxxxxii', 'AreaGroup': 'niiiiiii', 'SpellRuneCost': 'niiii',
    'SpellDifficulty': 'niiii',
}
LOADS = {'SpellCategory': 364, 'SpellFocusObject': 367, 'SpellCastTimes': 363, 'SpellDuration': 366, 'SpellRange': 371,
         'SpellRadius': 370, 'SpellItemEnchantment': 368, 'SpellShapeshiftForm': 373, 'SummonProperties': 376,
         'TotemCategory': 383, 'AreaGroup': 281, 'SpellRuneCost': 372, 'SpellDifficulty': 365}
ENCHANT = {53, 54, 92, 156}
# Indexes that dangle in CoA's own data too, decided: our realm reads them as CoA's does
DECIDED = {
    ('SpellRange', 23): ("dangles in CoA's server DBC and Ascension's client alike (no SpellRange 23 in either): SpellInfo has no range "
                         "entry and GetMaxRange returns 0 (SpellInfo.cpp:1084, 2993-2996), as on CoA; kept as CoA has it"),
    ('creature_template', 544000): ("the swirly markers' summon (2100712, 2100717): CoA has no creature 544000 either, so the summon "
                                    "finds no template on CoA as on ours; kept as CoA has it"),
}
SUMMON_CREATURE = {28, 56}
SUMMON_OBJECT = {50, 76, 104, 105, 106, 107}


class Dbc:
    def __init__(self, path, fmt):
        b = Path(path).read_bytes()
        _, self.n, self.f, rs, _ = struct.unpack('<4s4I', b[:20])
        self.sb = b[20 + self.n * rs:]
        self.fmt = fmt
        self.rows = {}
        for i in range(self.n):
            v = struct.unpack_from(f'<{self.f}I', b, 20 + i * rs)
            self.rows[v[0]] = v

    def read(self, rid):
        """the fields our realm reads, decoded"""
        v = self.rows[rid]
        out = []
        for k, c in enumerate(self.fmt[:self.f]):
            if c == 'x':
                continue
            if c == 'f':
                out.append('%g' % struct.unpack('<f', struct.pack('<I', v[k]))[0])
            elif c == 's':
                o = v[k]
                out.append(self.sb[o:self.sb.index(b'\0', o)].decode('utf-8', 'replace') if o < len(self.sb) else '')
            else:
                out.append(str(struct.unpack('<i', struct.pack('<I', v[k]))[0]))
        return out


def spell_rows(path):
    b = Path(path).read_bytes()
    _, n, f, rs, _ = struct.unpack('<4s4I', b[:20])
    return {struct.unpack_from('<I', b, 20 + i * rs)[0]: struct.unpack_from(f'<{f}i', b, 20 + i * rs) for i in range(n)}


INDEX_FIELD_TABLE = {1: 'SpellCategory', 18: 'SpellFocusObject', 28: 'SpellCastTimes', 40: 'SpellDuration', 46: 'SpellRange',
                     92: 'SpellRadius', 93: 'SpellRadius', 94: 'SpellRadius', 222: 'TotemCategory', 223: 'TotemCategory',
                     224: 'AreaGroup', 226: 'SpellRuneCost', 131: 'SpellVisual', 132: 'SpellVisual', 133: 'SpellIcon', 134: 'SpellIcon'}


def side_ids(lc, appended, coa_spell, renum, mutate=False):
    """Per appended spell and index field: the id the client gives it (CoA's, or agent 2's collision plan's new id) and the id
    the realm gives it (CoA's, or the rewrite its realm row in spell_append.tsv names). They must be equal (main's decision,
    MANASTORM_DATABASE_MIGRATIONS.md "Spell index rows": SpellDuration 10 moves to 2000 on both sides)."""
    import re as _re
    client_moves = {}
    for r in lc.read_tsv(lc.DATA / 'assets_dbc_collisions.tsv'):
        if r['table'] in set(INDEX_FIELD_TABLE.values()) and r['status'].startswith('collision') and r['proposed_id'] and r['proposed_id'] != r['id']:
            client_moves[(r['table'], int(r['id']))] = int(r['proposed_id'])
    fails, rows = [], 0
    dropped = None
    for r in appended:
        sid = int(r['spell'])
        src = 1300179 if 1300400 <= sid <= 1300435 else renum.get(sid, sid)
        v = coa_spell.get(src)
        if v is None:
            continue
        realm_rw = {int(m.group(1)): int(m.group(3)) for m in
                    _re.finditer(r'field (\d+) \([^)]*\) (-?\d+) -> (-?\d+)', r.get('realm row') or '')}
        if mutate and realm_rw and dropped is None:
            dropped = sid
            realm_rw = {}
            print(f'mutation: spell {sid}\'s realm row loses its index rewrite')
        for f, t in INDEX_FIELD_TABLE.items():
            if v[f] <= 0:
                continue
            client = client_moves.get((t, v[f]), v[f])
            realm = realm_rw.get(f, v[f])
            rows += 1
            if client != realm:
                fails.append(f'spell {sid} field {f} ({t}): the client names {client}, the realm {realm}')
    return fails, rows, client_moves


def check_spell_index(lc, ours, mutate=False):
    D, OUT = lc.DATA, lc.OUT
    coa_spell = spell_rows(lc.COA_DBC / 'Spell.dbc')
    renum = {int(r['new id']): int(r['spell']) for r in lc.read_tsv(D / 'spell_renumber.tsv')}
    appended = [r for r in lc.read_tsv(D / 'spell_append.tsv')]
    uses = collections.defaultdict(lambda: collections.defaultdict(set))   # table -> id -> spells
    missing_spells = []
    for r in appended:
        sid = int(r['spell'])
        src = renum.get(sid, sid)
        if 1300400 <= sid <= 1300435:
            src = 1300179   # the support rows copy the first mixture rank's indexes (ManastormMobilityClient.cpp:150-188)
        v = coa_spell.get(src)
        if v is None:
            missing_spells.append(sid)
            continue
        idx = [('SpellCategory', v[1]), ('SpellFocusObject', v[18]), ('SpellCastTimes', v[28]), ('SpellDuration', v[40]),
               ('SpellRange', v[46]), ('TotemCategory', v[222]), ('TotemCategory', v[223]), ('AreaGroup', v[224]),
               ('SpellRuneCost', v[226]), ('SpellDifficulty', v[233])]
        for e in range(3):
            idx.append(('SpellRadius', v[92 + e]))
            eff, aura, misc, miscb = v[71 + e], v[95 + e], v[110 + e], v[113 + e]
            if eff in ENCHANT:
                idx.append(('SpellItemEnchantment', misc))
            if eff == 6 and aura == 36:
                idx.append(('SpellShapeshiftForm', misc))
            if eff == 28:
                idx.append(('SummonProperties', miscb))
            if eff in SUMMON_CREATURE:
                idx.append(('creature_template', misc))
            if eff in SUMMON_OBJECT:
                idx.append(('gameobject_template', misc))
            idx.append(('item_template', v[107 + e]))
        for t, i in idx:
            if i and i > 0:
                uses[t][i].add(sid)
    if mutate == 'spellindex':
        uses['SpellRange'][999999].add(int(appended[0]['spell']))
        print(f'mutation: spell {appended[0]["spell"]} given SpellRange 999999, which no table holds')
    coa = {t: Dbc(lc.COA_DBC / f'{t}.dbc', FMT[t]) for t in FMT}
    our = {t: Dbc(lc.OUR_DBC / f'{t}.dbc', FMT[t]) for t in FMT}
    # SpellDifficulty: a row lists up to four spells (one per difficulty); a row of CoA's naming an appended spell is used
    spell_ids = {int(r['spell']) for r in appended} | set(renum.values())
    for rid, v in coa['SpellDifficulty'].rows.items():
        for s in v[1:5]:
            if s in spell_ids:
                uses['SpellDifficulty'][rid].add(s)
    # SpellDifficulty: a row maps a spell to its variant per difficulty (SpellMgr::GetSpellForDifficultyFromSpell). A run
    # plays difficulty 0 and CoA's heroic and mythic are excluded: a row is needed only when an appended spell is not
    # its difficulty-0 entry (the realm would cast another spell at difficulty 0)
    diff_need = {}
    for rid, sp in uses.get('SpellDifficulty', {}).items():
        v = coa['SpellDifficulty'].rows.get(rid)
        if v:
            diff_need[rid] = sorted(x for x in sp if x != v[1])
    world_dbc = {}
    for t in FMT:
        tbl = t.lower() + '_dbc'
        try:
            world_dbc[t] = {int(r[0]) for r in ours.query(f'SELECT ID FROM {tbl}', ours.schema)}
        except RuntimeError:
            world_dbc[t] = set()
    # the world entries: ours, or added by the port (the extract's templates, CoA's own items it adds)
    port = {'creature_template': {int(r['key']) for r in lc.read_tsv(D / 'creatures.tsv') if r['table'] == 'creature_template'},
            'gameobject_template': {int(r['key']) for r in lc.read_tsv(D / 'gameobjects.tsv') if r['table'] == 'gameobject_template'},
            'item_template': {int(r['item']) for r in lc.read_tsv(D / 'pool_items.tsv') if r['status'].startswith("CoA's own item")}}
    # CoA's own templates for the summons and items (--live-coa reads them from the copy; a committed input otherwise)
    if lc.LIVE_COA:
        import json as _json
        cdb = lc.coa_db()
        out_rows = []
        for t in ('creature_template', 'gameobject_template', 'item_template'):
            ids = sorted(uses.get(t, {}))
            cols = cdb.columns('acore_world', t)
            for i in range(0, len(ids), 2000):
                for r in cdb.select('acore_world', t, cols, f'entry IN ({",".join(map(str, ids[i:i + 2000])) or "0"})'):
                    e = int(r['entry'])
                    absent = not ours.query(f'SELECT 1 FROM {t} WHERE entry = {e}', ours.schema) and e not in port.get(t, set())
                    # S3 review 4, finding 7: a template the port owes travels with its source rows
                    models = []
                    if absent and t == 'creature_template':
                        models = cdb.select('acore_world', 'creature_template_model', cdb.columns('acore_world', 'creature_template_model'),
                                            f'CreatureID = {e}')
                    out_rows.append([t, e, r['name'], r.get('ScriptName') or '' if absent else '',
                                     _json.dumps(r, separators=(',', ':'), default=str) if absent else '',
                                     _json.dumps(models, separators=(',', ':'), default=str) if models else '',
                                     coa_sql_source(lc, t, e) if absent else ''])
        lc.write_tsv(OUT / 'spell_index_coa_rows.tsv', ['table', 'entry', 'name', 'ScriptName (owed rows)', "CoA's row (owed rows)",
                                                         "CoA's creature_template_model rows (owed rows)",
                                                         'the SQL that adds it (owed rows)'], out_rows)
        # the spell scripts CoA binds to the appended spells (spell_script_names), for spell_script_bindings.tsv
        ids = sorted(int(r['spell']) for r in appended)
        bind = []
        for i in range(0, len(ids), 2000):
            part = ','.join(map(str, ids[i:i + 2000])) or '0'
            bind += [[r['spell_id'], r['ScriptName']] for r in
                     cdb.select('acore_world', 'spell_script_names', ['spell_id', 'ScriptName'], f'ABS(spell_id) IN ({part})')]
        lc.write_tsv(OUT / 'spell_script_coa_bindings.tsv', ['spell_id', 'ScriptName'], sorted(bind, key=lambda r: (abs(int(r[0])), r[1])))
    fails_bind = spell_script_bindings(lc, OUT)
    coa_world = collections.defaultdict(dict)
    if lc.prior('spell_index_coa_rows.tsv').exists():
        for r in lc.read_tsv(lc.prior('spell_index_coa_rows.tsv')):
            coa_world[r['table']][int(r['entry'])] = r['name']
    rows, fails = [], []
    counts = collections.Counter()
    for t in sorted(uses):
        ids = sorted(uses[t])
        if t in port:
            key = 'entry'
            have = set()
            for i in range(0, len(ids), 2000):
                part = ','.join(map(str, ids[i:i + 2000]))
                have |= {int(r[0]) for r in ours.query(f'SELECT {key} FROM {t} WHERE {key} IN ({part})', ours.schema)}
            for i in ids:
                sp = sorted(uses[t][i])
                if i in have:
                    st = 'ours has it'
                elif i in port[t]:
                    st = 'absent in ours: the port adds it (the extract\'s template)'
                elif i in coa_world.get(t, {}):
                    st = (f"absent in ours and the port: CoA's own template ({coa_world[t][i]}), which the port must add "
                          f"(spell_index_coa_rows.tsv): owed to the S5 migration")
                elif (t, i) in DECIDED:
                    st = 'decided: ' + DECIDED[(t, i)]
                else:
                    st = 'UNRESOLVED: in neither our world nor the port\'s additions'
                    fails.append(f'{t} {i} (spells {",".join(map(str, sp[:3]))})')
                counts[(t, st.split(':')[0])] += 1
                rows.append([t, i, len(sp), ','.join(map(str, sp[:12])) + (' ...' if len(sp) > 12 else ''), '', st,
                             'world table ' + t])
            continue
        for i in ids:
            sp = sorted(uses[t][i])
            c = coa[t].read(i) if i in coa[t].rows else None
            o = our[t].read(i) if i in our[t].rows else None
            if t == 'SpellDifficulty' and c is not None and not diff_need.get(i):
                st = ("not needed: every appended spell naming it is its difficulty-0 entry, and a run plays difficulty 0 (CoA's "
                      "heroic and mythic excluded)" + ('; ours has another row at this id' if o is not None and o != c else ''))
            elif t == 'SpellDifficulty' and c is not None:
                st = (f'NEEDED: appended spells {",".join(map(str, diff_need[i][:4]))} are not its difficulty-0 entry: '
                      + ("a row to add" if o is None else "ours has another row at this id: CoA's row needs a new id"))
            elif i in world_dbc[t]:
                st = f'ours has it (world table {t.lower()}_dbc)'
            elif o is not None and c is not None and o == c:
                st = 'ours has it (the same row)'
            elif o is not None and c is not None:
                diff = [str(k) for k, (x, y) in enumerate(zip(o, c)) if x != y]
                st = f'ours has another row at this id (fields read {",".join(diff)} differ): our realm would read ours'
            elif o is not None:
                st = 'ours has it (CoA has no row)'
            elif c is not None:
                st = "absent in ours: a row to add (CoA's row)"
            elif (t, i) in DECIDED:
                st = 'decided: ' + DECIDED[(t, i)]
            else:
                st = 'UNRESOLVED: in neither our table nor CoA\'s'
                fails.append(f'{t} {i} (spells {",".join(map(str, sp[:3]))})')
            counts[(t, st.split(' (')[0].split(':')[0])] += 1
            rows.append([t, i, len(sp), ','.join(map(str, sp[:12])) + (' ...' if len(sp) > 12 else ''),
                         ' | '.join(c) if c else '', st,
                         f'{t}.dbc + world table {t.lower()}_dbc (DBCStores.cpp:{LOADS[t]})'])
    side_fails, compared, client_moves = side_ids(lc, appended, coa_spell, renum, mutate == 'spellindex_moves')
    fails += side_fails
    for row in rows:
        k = (row[0], int(row[1])) if str(row[1]).lstrip('-').isdigit() else None
        if k in client_moves:
            row[5] = (f'moves to {client_moves[k]} on the client and the realm (main\'s decision, MANASTORM_DATABASE_MIGRATIONS.md '
                      f'"Spell index rows"): CoA\'s row is added under {client_moves[k]}, ours keeps {k[1]}, and every appended spell '
                      f'naming {k[1]} names {client_moves[k]} (spell_append.tsv); was: ' + row[5])
    print(f'spell index: {compared} index fields of appended spells compared, client against realm; '
          f'{len(side_fails)} differ; {len(client_moves)} rows move on both sides')
    if missing_spells:
        fails.append(f'{len(missing_spells)} appended spells have no CoA Spell.dbc row: {missing_spells[:5]}')
    lc.write_tsv(OUT / 'spell_index_rows.tsv', ['table', 'id', 'spells using it', 'the spells (first twelve)',
                                                 "CoA's row (the fields our realm reads)", 'ours', 'our realm loads it from'], rows)
    print(f'spell index: {len(appended)} appended spells; ' + '; '.join(f'{t} {s} {n}' for (t, s), n in sorted(counts.items())))
    fails += fails_bind
    for f in fails[:10]:
        print('FAIL spell index', f)
    return not fails


def coa_sql_source(lc, table, entry):
    """the last line of CoA's SQL, in updater order (base first, then every file by name), that writes this entry's row"""
    import re as _re
    root = Path(lc.REF)
    files = sorted(root.rglob('*.sql'), key=lambda f: (0 if '/base/' in f.as_posix() else 1, f.name))
    last = ''
    pat = _re.compile(rf'^\s*\(\s*{entry}\s*,')
    for f in files:
        if 'db_world' not in f.as_posix() and 'db-world' not in f.as_posix():
            continue
        cur = None
        for n, line in enumerate(f.read_text(encoding='utf-8', errors='replace').splitlines(), 1):
            m = _re.match(r'\s*(?:INSERT|REPLACE)\s+(?:IGNORE\s+)?INTO\s+`?(\w+)`?', line, _re.I)
            if m:
                cur = m.group(1).lower()
                if _re.search(rf'VALUES\s*\(\s*{entry}\s*,', line):
                    last = f'{f.relative_to(root).as_posix()}:{n}'
                    continue
            if cur == table and pat.match(line):
                last = f'{f.relative_to(root).as_posix()}:{n}'
    return last or "the repack's data (no SQL line of CoA's tree writes it)"


def spell_script_bindings(lc, OUT):
    """S3 review 4, finding 6: every script CoA binds to an appended spell, found in our core or in CoA's tree. A binding whose
    script neither defines fails; one only CoA defines is owed with its file (S4/S5)."""
    import re as _re
    src = lc.prior('spell_script_coa_bindings.tsv')
    if not src.exists():
        return ['spell_script_coa_bindings.tsv is missing: run with --live-coa once']
    ours_root = Path(lc.OUR_CORE) / 'src' / 'server'
    coa_root = Path(lc.REF)

    def index(roots):
        out = {}
        for root, base in roots:
            for f in root.rglob('*.cpp'):
                t = f.read_text(encoding='utf-8', errors='replace')
                for m in _re.finditer(r'Register(?:SpellScript|SpellAndAuraScriptPair|SpellScriptWithArgs)\(\s*(\w+)|'
                                      r'new\s+(\w+)\s*\(\s*\)|(?:class|struct)\s+(\w+)\s*:\s*public\s+(?:SpellScriptLoader|SpellScript|AuraScript)', t):
                    name = m.group(1) or m.group(2) or m.group(3)
                    out.setdefault(name, f'{f.relative_to(base).as_posix()}:{t.count(chr(10), 0, m.start()) + 1}')
                for m in _re.finditer(r'(?:SpellScriptLoader\(|Register\w*WithArgs\(\s*\w+\s*,)\s*"(\w+)"', t):
                    out.setdefault(m.group(1), f'{f.relative_to(base).as_posix()}:{t.count(chr(10), 0, m.start()) + 1}')
        return out
    ours = index([(ours_root, ours_root.parent.parent)])
    coa = index([(coa_root / 'src', coa_root), (coa_root / 'modules', coa_root)])
    rows, fails = [], []
    base = lc.stock_keys('spell_script_names', 2) or set()   # AzerothCore's own bindings (its base dump)
    for r in lc.read_tsv(src):
        sn = r['ScriptName']
        if (r['spell_id'], sn) in base:
            st = f"ours binds it already (AzerothCore's base spell_script_names; the script {ours.get(sn, 'ours')}): nothing to add"
        elif sn in ours:
            st = f'ours defines it ({ours[sn]}): the binding is added, the script is ours'
        elif sn in coa:
            st = f'CoA\'s own script ({coa[sn]}): owed with the spell (S4 / S5)'
        else:
            st = 'UNRESOLVED: neither our core nor CoA\'s tree defines it'
            fails.append(f'spell {r["spell_id"]}: script {sn} is defined nowhere')
        rows.append([r['spell_id'], sn, st])
    lc.write_tsv(OUT / 'spell_script_bindings.tsv', ['spell_id', 'ScriptName', 'where it is defined'], rows)
    c = collections.Counter(x[2].split(' (')[0] for x in rows)
    print(f'spell scripts on appended spells: {len(rows)} bindings; ' + '; '.join(f'{k} {n}' for k, n in sorted(c.items())))
    return fails
