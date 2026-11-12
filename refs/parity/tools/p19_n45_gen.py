#!/usr/bin/env python3
"""P19.N4/N5: creature templates for cached Bronzebeard creatures our DB lacks (SQL text only; inputs are SELECT-only).

Reads $P19N45/select.json (p19_n45_select.py). A template is written only when level AND faction each have a named
source and at least one cached display exists in the client CreatureDisplayInfo.dbc; everything else is listed open
in $P19N45/decisions.json with the reason. Writes the SQL files into $P19N45/sql/ and decisions.json.

Column sources (each SQL row comment names them):
- name, subname, IconName, type, family, rank, type_flags (bits 0x77FFFFFF), KillCredit1/2, HealthModifier,
  ManaModifier, RacialLeader, models, quest items: the creature cache row (what live sent).
- minlevel/maxlevel, faction: the source chosen by the selection (Questie / base entry / stock same-named NPC /
  same-named bb_world NPC / exiles SECONDARY).
- movement, attack timing, unit_class and flags: the donor row when the source is a donor (the base entry of a
  difficulty variant, a same-named stock or bb_world NPC); else the creature_template column defaults with the stock
  attack time 2000 ms and unit_class 1 (no source for either; they decide no identity the client sees).
- npcflag: Questie; else only the gossip bit of a donor (vendor/trainer/flight bits need data no source has).
- lootid/pickpocketloot/skinloot: the entry itself where our loot tables already key rows on it; else the base entry's.
- AIName SmartAI where smart_scripts already holds rows for the entry.
"""
import sys
sys.path.insert(0, '/mnt/e/Bronzebeard/repo/refs/parity/tools')
from p19_n45_common import *  # noqa

SEL = json.load(open(WORK + '/select.json'))
CC = cache('creaturecache')
ct = {r['entry']: r for r in rd('creature_template')}
CT_COLS = cols('creature_template')
STOCK = stock_templates()
ctm = collections.defaultdict(list)
for r in rd('creature_template_model'):
    ctm[r['CreatureID']].append(r)
items = {r['entry'] for r in rd('item_template')}
loot_keys = {t: {r['Entry'] for r in rd(t)} for t in ('creature_loot_template', 'pickpocketing_loot_template', 'skinning_loot_template')}
sai = {r['entryorguid'] for r in rd('smart_scripts') if r['source_type'] == '0'}
OUTD = WORK + '/sql/'
os.makedirs(OUTD, exist_ok=True)

DONOR_COLS = ['exp', 'speed_walk', 'speed_run', 'speed_swim', 'speed_flight', 'detection_range', 'dmgschool', 'DamageModifier',
              'BaseAttackTime', 'RangeAttackTime', 'BaseVariance', 'RangeVariance', 'unit_class', 'unit_flags', 'unit_flags2',
              'dynamicflags', 'MovementType', 'HoverHeight', 'ArmorModifier', 'ExperienceModifier', 'RegenHealth',
              'CreatureImmunitiesId', 'flags_extra']
BASE_ONLY = ['mingold', 'maxgold', 'PetSpellDataId', 'VehicleId']
DEFAULTS = {'difficulty_entry_1': '0', 'difficulty_entry_2': '0', 'difficulty_entry_3': '0', 'gossip_menu_id': '0', 'exp': '0',
            'npcflag': '0', 'speed_walk': '1', 'speed_run': '1.14286', 'speed_swim': '1', 'speed_flight': '1',
            'detection_range': '20', 'dmgschool': '0', 'DamageModifier': '1', 'BaseAttackTime': '2000', 'RangeAttackTime': '2000',
            'BaseVariance': '1', 'RangeVariance': '1', 'unit_class': '1', 'unit_flags': '0', 'unit_flags2': '0', 'dynamicflags': '0',
            'lootid': '0', 'pickpocketloot': '0', 'skinloot': '0', 'PetSpellDataId': '0', 'VehicleId': '0', 'mingold': '0',
            'maxgold': '0', 'AIName': '', 'MovementType': '0', 'HoverHeight': '1', 'ArmorModifier': '1', 'ExperienceModifier': '1',
            'movementId': '0', 'RegenHealth': '1', 'CreatureImmunitiesId': '0', 'flags_extra': '0', 'ScriptName': '',
            'VerifiedBuild': '0'}
TEXT_COLS = {'name', 'subname', 'IconName', 'AIName', 'ScriptName'}


def donor_row(src):
    if 'donor' not in src:
        return None, None
    d, kind = src['donor']
    if kind == 'stock same-named NPC':
        return STOCK[d], f'stock {d}'
    return ct[d], f'bb_world {d}'


decisions = {}
added = {}
for e, r in sorted(SEL.items(), key=lambda x: int(x[0])):
    # a display without creature_model_info still loads (ObjectMgr logs "No model data exist", as for 901 displays of the
    # realm already, e.g. Atal'zul 67532's cached 279329 set by P19.N2); only the client DBC decides visibility
    why = None
    if r['present_now']:
        why = ('present', 'a template exists now (bb_world or another pending batch)')
    elif r['scope'] != 'ok':
        why = (r['scope'] + '_gated', r['scope_why'])
    elif not r['cache']:
        why = ('open', 'Questie-only NPC: no creature-cache identity (no display, type, multipliers)')
    elif 'level' not in r['src'] or 'faction' not in r['src']:
        miss = [k for k in ('level', 'faction') if k not in r['src']]
        extra = []
        for k in ('stock_same_name_rejected', 'ours_same_name_placeholder', 'ours_same_name_ambiguous', 'stock_level_ambiguous'):
            if r.get(k):
                extra.append(f'{k}: {r[k]}')
        why = ('open', f"no source for {' and '.join(miss)} (cache has none; not in Questie-X Bronzebeard; no same-named stock NPC; "
                       f"exiles-db row has level 1 / faction 0){'; ' + '; '.join(map(str, extra)) if extra else ''}")
    elif r['src']['level'][0][1] > 63:
        why = ('open', f"the only level source ({r['src']['level'][1]}) gives {r['src']['level'][0][0]}-{r['src']['level'][0][1]}, "
                       f"above the Classic cap + 3 (a TBC/WotLK-era stock value, not Bronzebeard's)")
    elif not r['models_ok']:
        why = ('open', f"cached display(s) {','.join(r['models'])} not in the client CreatureDisplayInfo.dbc (would be invisible)")
    if why:
        decisions[e] = dict(batch=r['batch'], name=r['name'], status=why[0], reason=why[1])
        continue
    added[e] = r

# ---------------------------------------------------------------- template rows
ADDED = set(added)
rows_by_batch = collections.defaultdict(list)
model_rows = collections.defaultdict(list)
qitem_rows = collections.defaultdict(list)
diff_updates = []
for e, r in added.items():
    c = CC[e]
    src = r['src']
    d, dname = donor_row(src)
    v = dict(DEFAULTS)
    if d:
        for k in DONOR_COLS:
            if d.get(k) not in (None, ''):
                v[k] = d[k]
        if src['donor'][1] == 'base entry':
            for k in BASE_ONLY:
                v[k] = d[k]
    v['entry'] = e
    v['name'] = c['name']
    v['subname'] = c['subname'] if c['subname'] else None
    v['IconName'] = c['IconName'] if c['IconName'] else None
    for k in ('type', 'family', 'rank', 'RacialLeader'):
        v[k] = n(c[k])
    tf = int(n(c['type_flags'])) & 0xFFFFFFFF
    v['type_flags'] = str((tf & 0x77FFFFFF) | (int(d['type_flags']) & 0x88000000 if d else 0))
    kcs = []
    for k in ('KillCredit1', 'KillCredit2'):
        x = n(c[k])
        if x not in ('0', e) and x not in kcs and (x in ct or x in ADDED):
            kcs.append(x)
    v['KillCredit1'] = kcs[0] if kcs else '0'
    v['KillCredit2'] = kcs[1] if len(kcs) > 1 else '0'
    hm, mm = float(n(c['HealthModifier'])), float(n(c['ManaModifier']))
    v['HealthModifier'] = n(c['HealthModifier']) if hm > 0 else (d['HealthModifier'] if d else '1')
    v['ManaModifier'] = n(c['ManaModifier']) if mm > 0 else (d['ManaModifier'] if d else '1')
    (lo, hi), lsrc = src['level']
    v['minlevel'], v['maxlevel'] = str(lo), str(hi)
    v['faction'] = str(src['faction'][0])
    nf = '0'
    if 'npcflag' in src:
        nf, nsrc = str(src['npcflag'][0]), src['npcflag'][1]
    elif d:
        nf, nsrc = (d['npcflag'] if src['donor'][1] == 'base entry' else str(int(d['npcflag']) & 1)), dname
    else:
        nsrc = 'none (0)'
    v['npcflag'] = nf
    for lt, col in (('creature_loot_template', 'lootid'), ('pickpocketing_loot_template', 'pickpocketloot'), ('skinning_loot_template', 'skinloot')):
        if e in loot_keys[lt]:
            v[col] = e
        elif d and src['donor'][1] == 'base entry':
            v[col] = d[col]
    # a difficulty template must not carry AIName/ScriptName (ObjectMgr::CheckCreatureTemplate skips the pointer); the base's AI runs
    v['AIName'] = 'SmartAI' if e in sai and not (d and src['donor'][1] == 'base entry') else ''
    note = (f"cache row {c['_row']}; level {lo}-{hi} + faction {v['faction']}: {lsrc}"
            + (f" / faction: {src['faction'][1]}" if src['faction'][1] != lsrc else '')
            + f"; other columns: {dname or 'table defaults'}; npcflag {nf}: {nsrc}")
    rows_by_batch[r['batch']].append((e, v, note))
    # models: cache order, displays the client has; scale from a row of ours with the same display
    scale = {}
    for dd in (ctm.get(src['donor'][0], []) if 'donor' in src else []):
        scale[dd['CreatureDisplayID']] = dd['DisplayScale']
    for i, m in enumerate(r['models_ok']):
        model_rows[r['batch']].append((e, i, m, scale.get(m, '1')))
    for i in range(1, 7):
        it = n(c[f'questItem{i}'])
        if it != '0' and it in items:
            qitem_rows[r['batch']].append((e, i - 1, it))
    # difficulty pointer (core: Creature::InitEntry picks normalInfo->DifficultyEntry[diff-1]; CoA keeps base + N*100000)
    b = r.get('base')
    vm = re.match(r'^.* \((\d)\)$', CC[e]['name'])
    if b and vm and int(e) - int(b) == int(vm.group(1)) * 100000:  # named "<base> (N)" and numbered base + N*100000
        k = int(vm.group(1))
        if ct[b][f'difficulty_entry_{k}'] == '0':
            diff_updates.append((b, k, e, ct[b]['name']))
    decisions[e] = dict(batch=r['batch'], name=r['name'], status='fixed', reason=note,
                        models_open=[m for m in r['models'] if m not in r['models_ok']])


def val(k, x):
    if x is None:
        return 'NULL'
    if k in TEXT_COLS:
        return "'" + esc(x) + "'"
    if k in ('HealthModifier', 'ManaModifier'):
        return x
    if k in UNSIGNED_FLAGS:  # unsigned 32-bit columns: n() would print values >= 2^31 as negative
        return str(int(float(x)) & 0xFFFFFFFF)
    return n(x)


UNSIGNED_FLAGS = {'type_flags', 'npcflag', 'unit_flags', 'unit_flags2', 'dynamicflags', 'flags_extra', 'KillCredit1', 'KillCredit2'}


HDR = {
    'N4': ('creatures seen only on live Bronzebeard (warcraft-reborn mode only in the cache)', 'N4'),
    'N5a': ('shared elite/rare/boss creatures (cache rank > 0)', 'N5a'),
    'N5b': ('shared normal creatures (cache rank 0)', 'N5b'),
}
files = {}
for k, (what, tag) in HDR.items():
    rows = sorted(rows_by_batch.get(k, []), key=lambda x: int(x[0]))
    if not rows:
        continue
    ids = ', '.join(e for e, _, _ in rows)
    L = [f"""-- P19.{tag} (2026-11-12): creature templates for {what} that the live Bronzebeard creature cache has and our DB
-- lacks ({len(rows)} entries). Fixes refs/parity/P19-creatures.tsv kind=missing rows of these entries (status per row in
-- refs/parity/P19-N45-done.tsv). Identity, display, type, family, rank, KillCredit, Health/Mana multipliers and quest
-- items: ascension-data/cachedata/by-mode/warcraft-reborn/creaturecache.tsv.gz (row per entry below). Level and faction:
-- the source named per entry (Questie-X Bronzebeard; the base entry of a difficulty variant; a same-named stock 3.3.5 NPC
-- of the same type and rank; a same-named bb_world NPC; the CoA exiles-db export only as SECONDARY). Entries without a
-- level or faction source, or whose displays the client lacks, are not added (open). No spawns here (no position source).
-- Generated by refs/parity/tools/p19_n45_gen.py. Idempotent: DELETE + INSERT on the entry list."""]
    L.append(f"DELETE FROM `creature_template` WHERE `entry` IN ({ids});")
    L.append(f"DELETE FROM `creature_template_model` WHERE `CreatureID` IN ({ids});")
    L.append(f"DELETE FROM `creature_questitem` WHERE `CreatureEntry` IN ({ids});")
    collist = ', '.join(f'`{x}`' for x in CT_COLS)
    for e, v, note in rows:
        L.append(f"-- {e} {CC[e]['name']}: {note}")
        L.append(f"INSERT INTO `creature_template` ({collist}) VALUES (" + ', '.join(val(x, v.get(x)) for x in CT_COLS) + ");")
    mr = model_rows.get(k, [])
    if mr:
        L.append("-- display models: the cached modelid1-4 that exist in the client CreatureDisplayInfo.dbc, in cache order; "
                 "DisplayScale from the donor's row with the same display, else 1; equal Probability (the cache has neither)")
        L.append("INSERT INTO `creature_template_model` (`CreatureID`, `Idx`, `CreatureDisplayID`, `DisplayScale`, `Probability`, `VerifiedBuild`) VALUES")
        L.append(',\n'.join(f"({e}, {i}, {m}, {s}, 1, 0)" for e, i, m, s in mr) + ';')
    qr = qitem_rows.get(k, [])
    if qr:
        L.append("-- quest drops the client was told about (cache questItem1-6), items that exist in item_template")
        L.append("INSERT INTO `creature_questitem` (`CreatureEntry`, `Idx`, `ItemId`, `VerifiedBuild`) VALUES")
        L.append(',\n'.join(f"({e}, {i}, {it}, 0)" for e, i, it in qr) + ';')
    files[k] = '\n'.join(L) + '\n'

# difficulty pointers + kill credits that now have a target
L = ["""-- P19.N4 (2026-11-12): wire the new difficulty-variant templates to their base entry, and give back the live kill
-- credits whose target template exists now. The core picks a difficulty template through the base entry's
-- difficulty_entry_N (Creature::InitEntry, Creature.cpp:529 / :1814); this realm's raid variants follow base + N*100000
-- (Onyxia 10184 -> 110184/210184/310184, Ragnaros 11502 -> 111502/..., FlexHealth.cpp BaseEntry()), and the cache
-- names those entries "<base> (N)". A pointer is only set where it is 0. Kill credits: refs/parity/P19-N23-done.tsv rows
-- left open because the credit target had no template; the value is the cache's (creaturecache.tsv.gz row per entry).
-- Generated by refs/parity/tools/p19_n45_gen.py. Idempotent: guarded UPDATEs."""]
for b, k, e, nm in sorted(diff_updates, key=lambda x: (int(x[0]), x[1])):
    L.append(f"-- {b} {nm}: difficulty {k} -> {e} ({CC[e]['name']}, cache row {CC[e]['_row']})")
    L.append(f"UPDATE `creature_template` SET `difficulty_entry_{k}` = {e} WHERE `entry` = {b} AND `difficulty_entry_{k}` IN (0, {e});")
kc_fix = []
for r in csv.DictReader(open(PARITY + '/P19-N23-done.tsv', encoding='utf-8'), delimiter='\t', quoting=csv.QUOTE_NONE):
    if r['field'] in ('KillCredit1', 'KillCredit2') and r['status'] == 'open' and r['cache_value'] in ADDED:
        kc_fix.append((r['id'], r['field'], r['cache_value'], r['source_row']))
for e, f, x, row in kc_fix:
    L.append(f"-- {e} {CC[e]['name']}: {f} = {x} {CC[x]['name']} (creaturecache row {row}; target added by this batch)")
    L.append(f"UPDATE `creature_template` SET `{f}` = {x} WHERE `entry` = {e} AND `KillCredit1` <> {x} AND `KillCredit2` <> {x};")
files['wire'] = '\n'.join(L) + '\n'

NAMES = {'N4': '01_n4_bronzebeard_only_templates', 'N5a': '02_n5a_elite_rare_boss_templates',
         'N5b': '03_n5b_normal_templates', 'wire': '04_difficulty_and_kill_credit'}
for k, t in files.items():
    open(OUTD + f'rev_20261116_45_bb_p19_n45_{NAMES[k]}.sql', 'w', encoding='utf-8').write(t)
json.dump(dict(decisions=decisions, diff=diff_updates, kc=kc_fix), open(WORK + '/decisions.json', 'w'), indent=0)
S = collections.Counter((d['batch'], d['status']) for d in decisions.values())
for k in sorted(S):
    print(k, S[k])
print('difficulty pointers', len(diff_updates), 'kill credits', len(kc_fix), 'files', list(files))
