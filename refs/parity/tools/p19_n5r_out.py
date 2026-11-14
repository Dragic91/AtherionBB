#!/usr/bin/env python3
"""P19.N5r outputs: SQL text, the exploratory ground probe, scenarios and refs/parity/P19-N5r-done.tsv from the decisions
of p19_n5r_gen.py (read-only on every input).

Usage: p19_n5r_out.py probe <dir>                               PROBE-bb-P19-N5r-spawn-ground.json (point_ground_gap per spawn)
       p19_n5r_out.py gen <sql dir> <scenario dir> <probe result.json>
"""
import sys
sys.path.insert(0, '/mnt/e/Bronzebeard/repo/refs/parity/tools')
from p19_n5r_gen import *  # noqa

DEFAULTS = {'difficulty_entry_1': '0', 'difficulty_entry_2': '0', 'difficulty_entry_3': '0', 'gossip_menu_id': '0', 'exp': '0',
            'speed_walk': '1', 'speed_run': '1.14286', 'speed_swim': '1', 'speed_flight': '1', 'detection_range': '20', 'dmgschool': '0',
            'DamageModifier': '1', 'BaseAttackTime': '2000', 'RangeAttackTime': '2000', 'BaseVariance': '1', 'RangeVariance': '1',
            'unit_class': '1', 'unit_flags': '0', 'unit_flags2': '0', 'dynamicflags': '0', 'lootid': '0', 'pickpocketloot': '0',
            'skinloot': '0', 'PetSpellDataId': '0', 'VehicleId': '0', 'mingold': '0', 'maxgold': '0', 'AIName': '', 'MovementType': '0',
            'HoverHeight': '1', 'ArmorModifier': '1', 'ExperienceModifier': '1', 'movementId': '0', 'RegenHealth': '1',
            'CreatureImmunitiesId': '0', 'flags_extra': '0', 'ScriptName': '', 'VerifiedBuild': '0'}
TEXT_COLS = {'name', 'subname', 'IconName', 'AIName', 'ScriptName'}
UNSIGNED = {'type_flags', 'npcflag', 'unit_flags', 'unit_flags2', 'dynamicflags', 'flags_extra', 'KillCredit1', 'KillCredit2'}
BASIS = {'S': 'named source (P19-N45)', 'Q': 'INFERRED P19-N5 (quest)', 'K': 'INFERRED (kill-credit neighbours)',
         'P': 'INFERRED (spawn neighbours)', 'M': 'INFERRED (same-model neighbours)', 'N': 'INFERRED (name-pattern neighbours)',
         'I': 'INFERRED (id-block neighbours)', 'D': 'INFERRED (documented default)'}
PFX = 'rev_20261119_55_bb_p19_n5r_'
FILES = {'ref': PFX + '01_referenced_creature_templates.sql', 'rest': PFX + '02_unreferenced_creature_templates.sql',
         'nodisp': PFX + '03_templates_display_not_in_client.sql', 'spawn': PFX + '04_spawns.sql',
         'wire': PFX + '05_kill_credit_wiring.sql', 'quest': PFX + '06_parts_and_payback_quest.sql',
         'gated': PFX + '07_phase_gated_templates.sql', 'dummy': PFX + '08_kill_credit_dummies.sql'}
QUESTS = {'254049': '65315'}  # quest -> giver/ender; every other part already exists (P19-N5i-done.tsv: "only Kwexle blocks it")
SRC_QC = 'ascension-data/cachedata/by-mode/warcraft-reborn/questcache.tsv.gz'
SC = 'bb-P19-N5r-'
HOME = {'ally': {'map': 0, 'x': -8949.95, 'y': -132.49, 'z': 83.53}, 'horde': {'map': 1, 'x': 1629.4, 'y': -4373.4, 'z': 31.3}}
SHIELD = 642


def tier_of(r):
    if r['gives'] or r['objective_of']:
        return 1, 'cached Bronzebeard quest ' + ('giver/ender of ' + ','.join(r['gives']) if r['gives'] else '') + \
            (' objective of ' + ','.join(q for q, _ in r['objective_of']) if r['objective_of'] else '')
    t = r['tier']
    if t:
        return (2 if t <= 2 else 3), 'referenced: ' + '; '.join(sorted({k for _, k, _ in REFS[r['entry']]['refs']}))
    return 4, 'no reference anywhere (restored by the owner rule 2026-11-14)'


def sqlval(k, x):
    if x is None:
        return 'NULL'
    if k in TEXT_COLS:
        return "'" + esc(x) + "'"
    if k in ('HealthModifier', 'ManaModifier'):
        return x
    if k in UNSIGNED:
        return str(int(float(x)) & 0xFFFFFFFF)
    return n(x)


def template_row(r, restored):
    e = r['entry']
    v = dict(DEFAULTS)
    if r.get('dummy'):  # owner 2026-11-14: neutral credit dummy (INFERRED), an invisible unselectable trigger
        v.update(entry=e, name=r['name'], subname=None, IconName=None, type='10', family='0', rank='0', RacialLeader='0', type_flags='0',
                 KillCredit1='0', KillCredit2='0', HealthModifier='1', ManaModifier='1', unit_flags=str(0x02000000), flags_extra='128',
                 minlevel=str(r['level'][0]), maxlevel=str(r['level'][1]), faction=str(r['faction']), npcflag='0')
        return v, []
    c = CC[e]
    v.update(entry=e, name=c['name'], subname=c['subname'] or None, IconName=c['IconName'] or None)
    for f in ('type', 'family', 'rank', 'RacialLeader'):
        v[f] = n(c[f])
    v['type_flags'] = str(int(n(c['type_flags'])) & 0xFFFFFFFF & 0x77FFFFFF)
    kcs = []
    for f in ('KillCredit1', 'KillCredit2'):
        x = n(c[f])
        if x not in ('0', e) and x not in kcs and (x in ct or x in restored):
            kcs.append(x)
    v['KillCredit1'] = kcs[0] if kcs else '0'
    v['KillCredit2'] = kcs[1] if len(kcs) > 1 else '0'
    v['HealthModifier'] = n(c['HealthModifier']) if float(n(c['HealthModifier'])) > 0 else '1'
    v['ManaModifier'] = n(c['ManaModifier']) if float(n(c['ManaModifier'])) > 0 else '1'
    lo, hi = r['level']
    v['minlevel'], v['maxlevel'] = str(lo), str(hi)
    v['faction'] = str(r['faction'])
    v['npcflag'] = str(r['npcflag'])
    return v, kcs


def expect_of(r):
    if r.get('dummy'):
        return {'name': r['name'], 'subname': '', 'type': 10, 'family': 0, 'rank': 0, 'kill_credit1': 0, 'kill_credit2': 0,
                'models': [int(DUMMY_DISPLAY)]}
    c = CC[r['entry']]
    kcs = r['kcs']
    return {'name': c['name'], 'subname': c['subname'] or '', 'icon_name': c['IconName'] or '', 'type': int(n(c['type'])),
            'family': int(n(c['family'])), 'rank': int(n(c['rank'])), 'kill_credit1': int(kcs[0]) if kcs else 0,
            'kill_credit2': int(kcs[1]) if len(kcs) > 1 else 0, 'models': [int(m) for m in r['models']],
            'health_modifier': float(n(c['HealthModifier'])) if float(n(c['HealthModifier'])) > 0 else 1.0,
            'mana_modifier': float(n(c['ManaModifier'])) if float(n(c['ManaModifier'])) > 0 else 1.0}


def probe(outdir):
    res = decide()
    steps = [{'action': 'wait', 'ms': 1000}]
    for e, r in res.items():
        for k, p in enumerate(r['spawns']):
            steps.append({'action': 'assert', 'label': f'PROBE ground {e} spawn {k} seed', 'actor': 'p', 'metric': 'point_ground_gap',
                          'map': p['map'], 'x': round(p['x'], 2), 'y': round(p['y'], 2), 'z': round(p['seed'], 2), 'min': -1e9, 'max': 1e9})
    sc = {'schema': 1, 'name': 'PROBE P19-N5r spawn ground', 'contract': ['exploratory: point_ground_gap at every P19-N5r spawn point'],
          'timeout_ms': 300000, 'players': [{'id': 'p', 'race': 1, 'class': 1, 'level': 60}], 'steps': steps}
    os.makedirs(outdir, exist_ok=True)
    json.dump(sc, open(os.path.join(outdir, 'PROBE-bb-P19-N5r-spawn-ground.json'), 'w'), indent=1)
    print('probe points', len(steps) - 1)


def probe2(outdir):
    """exploratory: point_ground_gap at every generated spawn position (second pass after the seed probe)."""
    res = json.load(open(WORK5 + '/decisions.json'))
    steps = [{'action': 'wait', 'ms': 1000}]
    for e, r in res.items():
        for k, (g, m, x, y, z, kind) in enumerate(r.get('guids', [])):
            steps.append({'action': 'assert', 'label': f'PROBE2 ground {g}', 'actor': 'p', 'metric': 'point_ground_gap',
                          'map': m, 'x': x, 'y': y, 'z': z, 'min': -1e9, 'max': 1e9})
    sc = {'schema': 1, 'name': 'PROBE P19-N5r spawn ground pass 2', 'contract': ['exploratory: point_ground_gap at every generated spawn'],
          'timeout_ms': 300000, 'players': [{'id': 'p', 'race': 1, 'class': 1, 'level': 60}], 'steps': steps}
    os.makedirs(outdir, exist_ok=True)
    json.dump(sc, open(os.path.join(outdir, 'PROBE-bb-P19-N5r-spawn-ground-2.json'), 'w'), indent=1)
    print('probe2 points', len(steps) - 1)


def read_probe2(path):
    out = {}
    if path and os.path.exists(path):
        for s in json.load(open(path))['steps']:
            m = re.match(r'PROBE2 ground (\d+)$', s.get('label', ''))
            if m and s.get('status') == 'passed':
                out[int(m.group(1))] = float(s['actual'])
    return out


def read_probe(result_json):
    d = json.load(open(result_json))
    out = {}
    for s in d['steps']:
        m = re.match(r'PROBE ground (\d+) spawn (\d+) seed', s.get('label', ''))
        if m and s.get('status') == 'passed':
            out[(m.group(1), int(m.group(2)))] = float(s['actual'])
    return out


QT_MAP = {'Method': 'QuestType', 'QuestLevel': 'QuestLevel', 'MinLevel': 'MinLevel', 'ZoneOrSort': 'QuestSortID', 'Type': 'QuestInfoID',
          'SuggestedPlayers': 'SuggestedGroupNum', 'RepObjectiveFaction': 'RequiredFactionId1', 'RepObjectiveValue': 'RequiredFactionValue1',
          'RepObjectiveFaction2': 'RequiredFactionId2', 'RepObjectiveValue2': 'RequiredFactionValue2', 'NextQuestInChain': 'RewardNextQuest',
          'RewXPId': 'RewardXPDifficulty', 'RewOrReqMoney': 'RewardMoney', 'RewSpell': 'RewardDisplaySpell', 'RewSpellCast': 'RewardSpell',
          'RewHonor': 'RewardHonor', 'RewHonorMultiplier': 'RewardKillHonor', 'SrcItemId': 'StartItem', 'Flags': 'Flags',
          'RequiredPlayerKills': 'RequiredPlayerKills', 'RewTitleId': 'RewardTitle', 'RewTalents': 'RewardTalents', 'RewArenaPoints': 'RewardArenaPoints',
          'PointMapId': 'POIContinent', 'PointX': 'POIx', 'PointY': 'POIy', 'PointOpt': 'POIPriority',
          'Title': 'LogTitle', 'Objectives': 'LogDescription', 'Details': 'QuestDescription', 'EndText': 'AreaDescription', 'CompletedText': 'QuestCompletionLog'}
for _i in range(1, 5):
    QT_MAP.update({f'RewardItem{_i}': f'RewardItem{_i}', f'RewardAmount{_i}': f'RewardAmount{_i}', f'RequiredNpcOrGo{_i}': f'RequiredNpcOrGo{_i}',
                   f'RequiredNpcOrGoCount{_i}': f'RequiredNpcOrGoCount{_i}', f'RequiredSourceItemId{_i}': f'ItemDrop{_i}',
                   f'RequiredSourceItemCount{_i}': f'ItemDropQuantity{_i}', f'ObjectiveText{_i}': f'ObjectiveText{_i}'})
for _i in range(1, 7):
    QT_MAP.update({f'RewardChoiceItemId{_i}': f'RewardChoiceItemID{_i}', f'RewardChoiceItemCount{_i}': f'RewardChoiceItemQuantity{_i}',
                   f'RequiredItemId{_i}': f'RequiredItemId{_i}', f'RequiredItemCount{_i}': f'RequiredItemCount{_i}'})
for _i in range(1, 6):
    QT_MAP.update({f'RewardFactionId{_i}': f'RewardFactionID{_i}', f'RewardFactionValueId{_i}': f'RewardFactionValue{_i}',
                   f'RewardFactionValueIdOverride{_i}': f'RewardFactionOverride{_i}'})
QT_TEXT = {'LogTitle', 'LogDescription', 'QuestDescription', 'AreaDescription', 'QuestCompletionLog', 'ObjectiveText1', 'ObjectiveText2',
           'ObjectiveText3', 'ObjectiveText4'}


def quest_sql():
    QT_COLS = cols('quest_template')
    L = ["""-- P19.N5r (2026-11-14): live Bronzebeard quests that only waited for a creature this batch restores (refs/parity/P19-N5i-done.tsv
-- kind=waiting_for_npc; status per quest in refs/parity/P19-N5r-done.tsv). Every quest_template value comes from the live quest
-- cache (ascension-data/cachedata/by-mode/warcraft-reborn/questcache.tsv.gz, row per quest); columns the cache does not carry are 0,
-- AllowableRaces 0 (no source), the same mapping as P19.Q2/Q3 (p19_q23_gen2.py). A cached NextQuestInChain that our DB lacks is 0.
-- Generated by refs/parity/tools/p19_n5r_out.py. Idempotent: DELETE + INSERT on the quest id."""]
    for q, npc in QUESTS.items():
        c = QC[q]
        vals = {col: '0' for col in QT_COLS}
        for col in QT_TEXT:
            vals[col] = "''"
        vals['ID'] = q
        for cf, df in QT_MAP.items():
            v = c.get(cf, '')
            if df in QT_TEXT:
                vals[df] = "'" + esc(v if v.strip() != '(NULL)' else '') + "'"
            elif cf.startswith('RequiredNpcOrGo') and 'Count' not in cf:
                cv = int(n(v)) & 0xFFFFFFFF
                vals[df] = str(-(cv & 0x7FFFFFFF) if cv & 0x80000000 else cv)
            elif cf == 'Flags':
                vals[df] = str(int(n(v)) & 0xFFFFFFFF & ~0x01000000)
            else:
                vals[df] = n(v)
        note = ''
        if vals['RewardNextQuest'] != '0' and vals['RewardNextQuest'] not in qt:
            note = f"; cached NextQuestInChain {vals['RewardNextQuest']} is not in our DB: 0"
            vals['RewardNextQuest'] = '0'
        for k in ('RewardItem1', 'RewardItem2', 'RewardItem3', 'RewardItem4'):
            assert vals[k] == '0' or vals[k] in items, (q, k, vals[k])
        L.append(f"-- {q} '{c['Title']}' (questcache row {c['_row']}): giver and ender {npc} {CC[npc]['name']} (the cached Objectives/"
                 f"CompletedText name him; restored by this batch at the turn-in node); objective {c['RequiredNpcOrGo1']} "
                 f"x{c['RequiredNpcOrGoCount1']} is ours and spawned; PrevQuestID 0 (no source){note}")
        L.append(f"DELETE FROM `quest_template` WHERE `ID` = {q};")
        L.append("INSERT INTO `quest_template` (" + ', '.join(f'`{x}`' for x in QT_COLS) + ") VALUES (" + ', '.join(vals[x] for x in QT_COLS) + ");")
        L.append(f"DELETE FROM `quest_template_addon` WHERE `ID` = {q};")
        L.append(f"INSERT INTO `quest_template_addon` (`ID`) VALUES ({q});")
        L.append(f"DELETE FROM `creature_queststarter` WHERE `quest` = {q};")
        L.append(f"INSERT INTO `creature_queststarter` (`id`, `quest`) VALUES ({npc}, {q});")
        L.append(f"DELETE FROM `creature_questender` WHERE `quest` = {q};")
        L.append(f"INSERT INTO `creature_questender` (`id`, `quest`) VALUES ({npc}, {q});")
    return L


def gen(sqldir, scdir, probe_result):
    res = decide()
    gaps = read_probe(probe_result)
    global GAP2
    GAP2 = read_probe2(os.environ.get('P19N5R_PROBE2'))
    restored = set(res)
    collist = ', '.join(f'`{x}`' for x in CT_COLS)
    groups = {'ref': [], 'rest': [], 'nodisp': [], 'gated': [], 'dummy': []}
    for e, r in res.items():
        r['tier_n'], r['tier_why'] = tier_of(r)
        g = 'dummy' if r.get('dummy') else 'gated' if r['origin'] == 'N45-gated' else 'nodisp' if not r['models_ok'] else ('ref' if r['tier_n'] <= 3 else 'rest')
        r['file'] = FILES[g]
        groups[g].append(r)
    HDR = {
        'ref': 'creatures that something references (a cached Bronzebeard quest, our DB, the client Spell.dbc), quest-blocking first',
        'rest': 'the remaining cached creatures nothing references (owner rule 2026-11-14: restore everything Ascension had)',
        'nodisp': 'cached creatures whose every cached display is missing from our client CreatureDisplayInfo.dbc (the core keeps an\n'
                  '-- unknown display with a warning, ObjectMgr.cpp:807; invisible until the newer client DBC ships; never spawned here)',
        'gated': 'phase-gated cached creatures (BWL/AQ/Naxxramas names, subnames, variant groups or scripts; D-024 stage 5).\n'
                 '-- Owner rule 2026-11-14 restores every cached creature: templates only - no spawns, no difficulty pointers, so\n'
                 '-- nothing in the open stage-5 world changes; P19-N45-done.tsv names the gate of each',
        'dummy': 'kill-credit targets that live creatures credit (cache KillCredit1/2, P19-N23 open rows) but that no cache\n'
                 '-- holds. Owner decision 2026-11-14 (P19-N5r-c): a neutral credit dummy "Kill Credit <id>" - every field INFERRED:\n'
                 '-- type 10, invisible trigger display 11686, flags_extra 128 (trigger), unit_flags NOT_SELECTABLE, level/faction\n'
                 '-- from the crediting creatures (kill-credit neighbours); never spawned. Not compared to any cache (none has them)'}
    files = {}
    for g, rows in groups.items():
        ids = ', '.join(r['entry'] for r in sorted(rows, key=lambda r: int(r['entry'])))
        L = [f"""-- P19.N5r (2026-11-14): creature templates for {HDR[g]}.
-- {len(rows)} entries. Fixes refs/parity/P19-creatures.tsv kind=missing rows of these entries (status per row in
-- refs/parity/P19-N5r-done.tsv; P19-N45 / P19-N5i / P19-N23 left them open for lack of a level/faction source).
-- Identity from ascension-data/cachedata/by-mode/warcraft-reborn/creaturecache.tsv.gz (row per entry): name, subname,
-- IconName, type, family, rank, type_flags, KillCredit1/2 (targets that exist), Health/Mana multipliers, RacialLeader, displays.
-- Level and faction: the basis named per entry; every value not from a P19-N45 named source is INFERRED (owner-approved
-- P19-N5 inference, owner-confirmed 2026-11-14): Q quest level band / town NPCs at the turn-in marker / hostile spawns at
-- the objective node; K kill-credit neighbours; P spawn neighbours; M same-model neighbours; N name-pattern neighbours;
-- I id-block neighbours; D documented default (refs/parity/tools/p19_n5r_gen.py). Other columns: creature_template
-- defaults (attack time 2000 ms, unit_class 1; no source holds them). Generated by refs/parity/tools/p19_n5r_out.py.
-- Idempotent: DELETE + INSERT on the entry list."""]
        L.append(f"DELETE FROM `creature_template` WHERE `entry` IN ({ids});")
        L.append(f"DELETE FROM `creature_template_model` WHERE `CreatureID` IN ({ids});")
        L.append(f"DELETE FROM `creature_questitem` WHERE `CreatureEntry` IN ({ids});")
        models, qitems = [], []
        for r in sorted(rows, key=lambda r: (r['tier_n'], int(r['entry']))):
            v, kcs = template_row(r, restored)
            r['kcs'] = kcs
            L.append(f"-- {r['entry']} {r['name']} (cache row {r['cache_row']}; impact tier {r['tier_n']}, {r['tier_why'][:110]}): "
                     f"level {r['level'][0]}-{r['level'][1]} {BASIS[r['level_basis']]}: {r['level_src'][:200]}; faction {r['faction']} "
                     f"{BASIS[r['faction_basis']]}: {r['faction_src'][:200]}" + ('; npcflag 2: gives/takes ' + ','.join(r['gives']) if r['npcflag'] else ''))
            L.append(f"INSERT INTO `creature_template` ({collist}) VALUES (" + ', '.join(sqlval(x, v.get(x)) for x in CT_COLS) + ");")
            for i, m in enumerate(r['models']):
                models.append(f"({r['entry']}, {i}, {m}, 1, 1, 0)")
            for i in range(1, 7) if not r.get('dummy') else ():
                it = n(CC[r['entry']][f'questItem{i}'])
                if it != '0' and it in items:
                    qitems.append(f"({r['entry']}, {i - 1}, {it}, 0)")
        L.append("-- displays: the cached modelid1-4 in cache order, scale 1, equal probability (the cache has neither)")
        L.append("INSERT INTO `creature_template_model` (`CreatureID`, `Idx`, `CreatureDisplayID`, `DisplayScale`, `Probability`, `VerifiedBuild`) VALUES")
        L.append(',\n'.join(models) + ';')
        if qitems:
            L.append("-- quest drops the client was told about (cache questItem1-6), items that exist in item_template")
            L.append("INSERT INTO `creature_questitem` (`CreatureEntry`, `Idx`, `ItemId`, `VerifiedBuild`) VALUES")
            L.append(',\n'.join(qitems) + ';')
        files[g] = L
    S = [f"""-- P19.N5r (2026-11-14): spawns for restored creatures that have a position source (refs/parity/P19-N5r-done.tsv).
-- Sources: the db.exil.es export creature_spawn rows of the same id and name (CoA, SECONDARY; zone percent converted through
-- the client WorldMapArea.dbc bounds of the area's zone, checked against 100k export rows that carry both: 99.5 % within 10 yd),
-- and for a quest giver/ender the client QuestSuperTrack.dbc turn-in marker (P19-N5i rule). Z = the map ground under the point
-- (exploratory point_ground_gap probe, docs/evidence/P19-N5r-report.txt), orientation 0 (no source). Only creatures with a
-- client display; no spawn where a same-named creature of ours already stands within 30 yd.
-- Batch guid range {GUID0}-{GUID1} (refs/parity/GUID-RANGES.md). Generated by refs/parity/tools/p19_n5r_out.py.
-- Idempotent: DELETE on the guid range, then INSERT.""", f"DELETE FROM `creature` WHERE `guid` BETWEEN {GUID0} AND {GUID1};"]
    guid = GUID0
    spawn_list = []
    for e, r in res.items():
        r['guids'] = []
        for k, p in enumerate(r['spawns']):
            gap = gaps.get((e, k))
            if gap is None:
                r.setdefault('spawn_skipped', []).append(f'spawn {k}: the ground probe found no ground ({p["src"][:80]})')
                continue
            z = round(p['seed'] - gap, 2)
            g2 = GAP2.get(guid)
            how = f'probe gap {gap:.3f} at {p["seed"]:.2f}'
            if g2 is not None and abs(g2) > 0.3:  # second pass at the first-pass Z (a floor above the seed probe's start)
                z = round(z - g2, 2)
                how += f'; second pass gap {g2:.3f} at the first-pass Z'
            S.append(f"-- {guid} {e} {r['name']}: {p['src']}; Z {z} = map ground ({how})")
            S.append("INSERT INTO `creature` (`guid`, `id`, `map`, `zoneId`, `areaId`, `spawnMask`, `phaseMask`, `equipment_id`, `position_x`, "
                     "`position_y`, `position_z`, `orientation`, `spawntimesecs`, `wander_distance`, `currentwaypoint`, `curhealth`, `curmana`, "
                     "`MovementType`, `npcflag`, `unit_flags`, `dynamicflags`, `ScriptName`, `VerifiedBuild`, `CreateObject`, `Comment`) VALUES")
            S.append(f"({guid}, {e}, {p['map']}, 0, 0, 1, 1, 0, {p['x']:.2f}, {p['y']:.2f}, {z:.2f}, 0, 300, 0, 0, 0, 0, 0, 0, 0, 0, '', 0, 0, "
                     f"'P19-N5r {p['kind']} position');")
            r['guids'].append((guid, p['map'], round(p['x'], 2), round(p['y'], 2), z, p['kind']))
            spawn_list.append((guid, r))
            guid += 1
    assert guid <= GUID1
    W = ["""-- P19.N5r (2026-11-14): give back the live kill credits whose target template this batch restores. Rows: refs/parity/
-- P19-N23-done.tsv KillCredit rows left open because the target had no template; value = the cache's (creaturecache.tsv.gz row).
-- Generated by refs/parity/tools/p19_n5r_out.py. Idempotent: guarded UPDATEs."""]
    wired = []
    for row in csv.DictReader(open(PARITY + '/P19-N23-done.tsv', encoding='utf-8'), delimiter='\t', quoting=csv.QUOTE_NONE):
        if row['field'] in ('KillCredit1', 'KillCredit2') and row['status'] == 'open' and row['cache_value'] in restored and row['id'] in ct:
            x = row['cache_value']
            if any(a == row['id'] and c == x for a, _, c, _ in wired):  # live sent the same credit twice: one credit (P19-N23 rule)
                continue
            W.append(f"-- {row['id']} {ct[row['id']]['name']}: {row['field']} = {x} {res[x]['name']} (creaturecache row {row['source_row']})")
            W.append(f"UPDATE `creature_template` SET `{row['field']}` = {x} WHERE `entry` = {row['id']} AND `KillCredit1` <> {x} AND `KillCredit2` <> {x};")
            wired.append((row['id'], row['field'], x, row['source_row']))
    files['spawn'], files['wire'], files['quest'] = S, W, quest_sql()
    for k, L in files.items():
        open(os.path.join(sqldir, FILES[k]), 'w', encoding='utf-8', newline='\n').write('\n'.join(L) + '\n')
    json.dump(res, open(WORK5 + '/decisions.json', 'w'), indent=0)
    json.dump(dict(wired=wired), open(WORK5 + '/wired.json', 'w'))
    scenarios(scdir, res, spawn_list, wired)
    done(res, wired)
    C = collections.Counter((r['file'][len(PFX):len(PFX) + 2], r['tier_n']) for r in res.values())
    print(sorted(C.items()), 'spawns', len(spawn_list), 'wired', len(wired))


def dump(scdir, name, sc):
    json.dump(sc, open(os.path.join(scdir, name + '.json'), 'w', encoding='utf-8', newline='\n'), indent=1, ensure_ascii=False)


def hostile_to(ftid, side):
    """FactionTemplate.dbc EnemyGroup: bit 1 = every player, 2 = Alliance, 4 = Horde."""
    return bool(FT[int(ftid)]['enemy'] & (1 | (2 if side == 'ally' else 4)))


def scenarios(scdir, res, spawn_list, wired):
    # (1) data check: every restored template answers CMSG_CREATURE_QUERY like the cache row
    allr = sorted(res.values(), key=lambda r: int(r['entry']))
    parts = [allr[i:i + 480] for i in range(0, len(allr), 480)]
    for k, part in enumerate(parts, 1):
        st = [{'action': 'wait', 'ms': 1000}]
        for r in part:
            st.append({'action': 'client_packet', 'label': f"CMSG_CREATURE_QUERY {r['entry']}", 'actor': 'p', 'opcode': 96,
                       'fields': [{'u32': int(r['entry'])}, {'u64': 0}], 'consumed': False})
        for r in part:
            st.append({'action': 'assert', 'label': f"{r['entry']} {r['name']} matches the Bronzebeard creature cache row {r['cache_row']}",
                       'actor': 'p', 'metric': 'creature_query_mismatches', 'entry': int(r['entry']), 'expect': expect_of(r), 'equals': 0,
                       'within_ms': 5000})
        dump(scdir, f'{SC}creature-query-matches-cache-{k}', {
            'schema': 1, 'name': f'Bronzebeard P19.N5r data check {k}/{len(parts)}: restored creatures answer like the live Bronzebeard cache',
            'contract': ['Drift guard for the P19.N5r templates (refs/parity/P19-N5r-done.tsv): CMSG_CREATURE_QUERY of each restored entry',
                         'must equal its warcraft-reborn creature cache row (name, subname, IconName, type, family, rank, KillCredit, every',
                         'cached display, Health/Mana multipliers). Without the templates the server answers nothing and every case fails.'],
            'timeout_ms': 240000, 'players': [{'id': 'p', 'race': 1, 'class': 1, 'level': 60}], 'steps': st})
    # (1b) the wired kill credits: the crediting creature now answers with the live credit
    st = [{'action': 'wait', 'ms': 1000}]
    want = collections.defaultdict(dict)
    for e, f, x, row in wired:
        want[e]['kill_credit1' if f == 'KillCredit1' else 'kill_credit2'] = int(x)
    for e in want:
        st.append({'action': 'client_packet', 'label': f'CMSG_CREATURE_QUERY {e}', 'actor': 'p', 'opcode': 96,
                   'fields': [{'u32': int(e)}, {'u64': 0}], 'consumed': False})
    for e, x in want.items():
        st.append({'action': 'assert', 'label': f"{e} {ct[e]['name']} credits {x} as the live cache says", 'actor': 'p',
                   'metric': 'creature_query_mismatches', 'entry': int(e), 'expect': x, 'equals': 0, 'within_ms': 5000})
    dump(scdir, f'{SC}kill-credits-match-cache', {
        'schema': 1, 'name': 'Bronzebeard P19.N5r data check: live kill credits whose target P19.N5r restored are sent again',
        'contract': ['rev_20261119_55_bb_p19_n5r_05 sets the cache KillCredit1/2 that P19-N23 left open because the target had no',
                     'template (restored creatures and the owner-approved credit dummies). CMSG_CREATURE_QUERY of each crediting creature',
                     'must carry the credit. Without the SQL the credit is 0 and every case fails.'],
        'timeout_ms': 240000, 'players': [{'id': 'p', 'race': 1, 'class': 1, 'level': 60}], 'steps': st})
    # (2) every spawn stands on the ground and has a client display
    st = [{'action': 'wait', 'ms': 1000}]
    for guid, r in spawn_list:
        st += [{'action': 'assert', 'label': f"{r['name']} {r['entry']} spawn {guid} is within 1.5 yd of its ground", 'actor': 'p',
                'metric': 'spawn_ground_gap', 'guid': guid, 'spawn_type': 'creature', 'min': -1.5, 'max': 1.5},
               {'action': 'assert', 'label': f"{r['name']} {guid} has a client display", 'actor': 'p', 'metric': 'spawn_display_state',
                'guid': guid, 'spawn_type': 'creature', 'equals': 2}]
    dump(scdir, f'{SC}spawns-on-ground', {
        'schema': 1, 'name': 'Bronzebeard P19.N5r: restored creature spawns stand on the ground with a client display',
        'contract': ['rev_20261119_55_bb_p19_n5r_04 spawns the restored creatures that have a position source (db.exil.es export',
                     'SECONDARY, client quest turn-in markers). Each spawn is within 1.5 yd of the map ground under it and shows a',
                     'display the client has. Without the SQL the spawns do not exist and every case fails.'],
        'timeout_ms': 240000, 'players': [{'id': 'p', 'race': 1, 'class': 1, 'level': 60}], 'steps': st})
    # (3) in game: a sample of restored spawns at their inferred level/faction, seen by an Alliance and a Horde player
    P = [{'id': 'ally', 'race': 1, 'class': 2, 'level': 60}, {'id': 'horde', 'race': 2, 'class': 1, 'level': 60}]
    pick_entries = ['65315', '764578', '764586', '254894', '354053', '112795', '254738', '45902']
    st = [{'action': 'wait', 'ms': 1000}] + [{'action': 'set_phase', 'label': f'Join world phase 1 ({p["id"]})', 'actor': p['id'], 'value': 1} for p in P]
    st += [{'action': 'set_health', 'actor': p['id'], 'value': 5000000, 'maximum': 5000000} for p in P]
    for e in pick_entries:
        r = res.get(e)
        if not r or not r.get('guids'):
            continue
        g = r['guids'][0][0]
        lo, hi = r['level']
        for a in ('ally', 'horde'):
            fr = not hostile_to(r['faction'], a)
            st += [
                {'action': 'teleport_to_spawn', 'label': f"{a} goes to {r['name']} {e} (guid {g})", 'actor': a, 'guid': g},
                {'action': 'assert', 'label': f"SETUP: {a} reached map {r['guids'][0][1]}", 'actor': a, 'metric': 'map_id', 'equals': r['guids'][0][1],
                 'within_ms': 15000},
                {'action': 'assert', 'label': f"DISCRIMINATING: {r['name']} {e} stands here at level {lo}-{hi} ({BASIS[r['level_basis']]})",
                 'actor': a, 'metric': 'nearby_creature_count', 'entry': int(e), 'min_level': lo, 'max_level': hi, 'min': 1, 'within_ms': 15000},
                {'action': 'assert', 'label': f"faction {r['faction']} ({BASIS[r['faction_basis']]}): {'friendly' if fr else 'hostile'} to the {a} player",
                 'actor': a, 'metric': 'nearby_creature_can_attack', 'entry': int(e), 'equals': 0 if fr else 1, 'within_ms': 3000},
                {'action': 'teleport', 'label': f'SETUP: {a} goes home', 'actor': a, **HOME[a]}]
    dump(scdir, f'{SC}restored-creatures-in-game', {
        'schema': 1, 'name': 'Bronzebeard P19.N5r: restored creatures stand in the world at their inferred level and faction',
        'contract': ['A sample of the P19.N5r spawns (quest givers at their turn-in markers, db.exil.es positions): an Alliance and a',
                     'Horde player find each at its level, and its faction is friendly/hostile to each as its faction template says.',
                     'Without the SQL no such creature stands there and every case fails.'],
        'timeout_ms': 300000, 'players': P, 'steps': st})
    # (4) the formerly blocked quest 254049 Parts and Payback: take, kill 5 Venture Co. Mechanics, complete, turn in
    kw = res['65315']['guids'][0]
    mech = [1418, 1420, 1423, 2193, 2201]
    st = [{'action': 'wait', 'ms': 1000}, {'action': 'set_phase', 'actor': 'w', 'value': 1},
          {'action': 'set_health', 'actor': 'w', 'value': 5000000, 'maximum': 5000000},
          {'action': 'teleport_to_spawn', 'label': f'Go to Kwexle Niftcoil 65315 (guid {kw[0]}, turn-in node 8607)', 'actor': 'w', 'guid': kw[0]},
          {'action': 'wait', 'ms': 1500},
          {'action': 'quest_accept', 'label': 'DISCRIMINATING: take Parts and Payback 254049 from Kwexle Niftcoil (before: no quest, no NPC)',
           'actor': 'w', 'quest': 254049, 'entry': 65315},
          {'action': 'assert', 'actor': 'w', 'metric': 'quest_status', 'quest': 254049, 'equals': 3, 'within_ms': 3000}]
    for k, g in enumerate(mech, 1):
        st += [{'action': 'teleport_to_spawn', 'label': f'Go to Venture Co. Mechanic 1097 (spawn {g})', 'actor': 'w', 'guid': g},
               {'action': 'wait', 'ms': 1500},
               {'action': 'attack_nearby', 'label': f'Kill Venture Co. Mechanic {k}/5', 'actor': 'w', 'entry': 1097, 'kill': True},
               {'action': 'assert', 'label': f'the kill counts for objective 1097 ({k}/5)', 'actor': 'w', 'metric': 'quest_objective_count',
                'quest': 254049, 'index': 0, 'min': k, 'within_ms': 3000}]
    st += [{'action': 'assert', 'label': 'Parts and Payback is complete', 'actor': 'w', 'metric': 'quest_status', 'quest': 254049, 'equals': 1, 'within_ms': 3000},
           {'action': 'teleport_to_spawn', 'label': 'Back to Kwexle Niftcoil', 'actor': 'w', 'guid': kw[0]},
           {'action': 'wait', 'ms': 1500},
           {'action': 'quest_turn_in', 'label': 'Turn Parts and Payback in at Kwexle', 'actor': 'w', 'quest': 254049, 'entry': 65315},
           {'action': 'assert', 'label': 'Parts and Payback is rewarded', 'actor': 'w', 'metric': 'quest_rewarded', 'quest': 254049, 'equals': 1,
            'within_ms': 3000}]
    dump(scdir, f'{SC}parts-and-payback-take-complete-turn-in', {
        'schema': 1, 'name': 'Bronzebeard P19.N5r: Parts and Payback 254049, which waited for Kwexle Niftcoil, is taken, completed and rewarded',
        'contract': ['P19-N5i left 254049 open because only its giver/ender Kwexle Niftcoil 65315 was missing (no faction source at his',
                     'Lake Nazferiti marker). P19.N5r restores him (level 36 INFERRED from the quest band, faction 35 default for a quest',
                     'giver with no town NPC at the marker) at the client turn-in node and the quest from the live quest cache.',
                     'A level 36 human takes it, kills 5 Venture Co. Mechanics 1097 (the objective credits), and turns it in.',
                     'Without the SQL there is neither NPC nor quest and the case fails.'],
        'timeout_ms': 240000, 'location': {'map': 0, 'x': kw[2], 'y': kw[3], 'z': kw[4]},
        'players': [{'id': 'w', 'race': 1, 'class': 1, 'level': 36}], 'steps': st})


def done(res, wired):
    H = ['batch', 'id', 'kind', 'field', 'cache_value', 'status', 'fix', 'evidence_or_reason', 'source_file', 'source_row']
    rows = []
    for e, r in sorted(res.items(), key=lambda kv: (kv[1]['tier_n'], int(kv[0]))):
        fix = r['file'] + (' + spawn ' + ', '.join(f"{g} map {m} ({x}, {y}, {z}) [{k}]" for g, m, x, y, z, k in r['guids']) if r['guids'] else ' (template only, no spawn)')
        ev = (f"impact tier {r['tier_n']} ({r['tier_why'][:160]}); level {r['level'][0]}-{r['level'][1]} {BASIS[r['level_basis']]}: {r['level_src'][:200]}; "
              f"faction {r['faction']} {BASIS[r['faction_basis']]}: {r['faction_src'][:200]}"
              + ('' if r['models_ok'] else '; every cached display missing from the client CreatureDisplayInfo.dbc (kept as cached, invisible)')
              + ('; spawn: ' + ' / '.join(r['spawn_skipped']) if r.get('spawn_skipped') else ''))
        if r.get('dummy'):
            ev = 'not in any cache; credit dummy (owner 2026-11-14, P19-N5r-c), every field INFERRED; ' + ev
        rows.append(['N5r', e, 'missing', 'creature_template', f"{r['name']} displays={','.join(r['models'])}", 'fixed', fix, ev,
                     'refs/parity/P19-N23-done.tsv' if r.get('dummy') else SRC_CC, str(r['cache_row'])])
    for e, o in sorted(REFS.items(), key=lambda kv: int(kv[0])):
        if not o['in_cache'] and e not in res:
            why = '; '.join(sorted({w[:80] for _, k, w in o['refs']}))[:300]
            rows.append(['N5r', e, 'missing', 'creature_template', '', 'open', '',
                         'not in the Bronzebeard (warcraft-reborn) creature cache: no identity (name, display, type) - left out by the owner rule'
                         + (f'; referenced by: {why}' if why else ''), o['cand']['origin'], o['cand'].get('src_row', '')])
    for e, f, x, row in wired:
        rows.append(['N5r', e, 'kill_credit', f, x, 'fixed', FILES['wire'], f'P19-N23 open row: target {x} restored by this batch' + (' (credit dummy)' if res[x].get('dummy') else ''), SRC_CC, row])
    for qr in csv.DictReader(open(PARITY + '/P19-N5i-done.tsv', encoding='utf-8'), delimiter='\t', quoting=csv.QUOTE_NONE):
        if qr['kind'] != 'waiting_for_npc':
            continue
        q = qr['id']
        if q in QUESTS:
            rows.append(['quest', q, 'waiting_for_npc', qr['field'], qr['cache_value'], 'fixed', FILES['quest'],
                         f'giver/ender {QUESTS[q]} restored + spawned by this batch; quest restored from the cache; take/complete/turn-in '
                         f'proven by {SC}parts-and-payback-take-complete-turn-in', SRC_QC, str(QC[q]['_row'])])
            continue
        why = []
        for x in qr['cache_value'].split(';'):
            if x in res:
                rr = res[x]
                why.append(f"{x} {rr['name']}: template restored" + (', spawned' if rr['guids'] else
                           (', no client display (invisible)' if not rr['models_ok'] else ', no position source (not spawned)')))
            else:
                why.append(f'{x}: not in the creature cache (no identity)')
        rows.append(['quest', q, 'waiting_for_npc', qr['field'], qr['cache_value'], 'open', '',
                     'still blocked: ' + ' | '.join(why) + ' | earlier: ' + qr['evidence_or_reason'][:400], 'refs/parity/P19-N5i-done.tsv', q])
    with open(PARITY + '/P19-N5r-done.tsv', 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\t'.join(H) + '\n')
        for r in rows:
            fh.write('\t'.join(str(x).replace('\t', ' ').replace('\n', ' ') for x in r) + '\n')


GAP2 = {}
if __name__ == '__main__':
    if sys.argv[1] == 'probe':
        probe(sys.argv[2])
    elif sys.argv[1] == 'probe2':
        probe2(sys.argv[2])
    elif sys.argv[1] == 'gen':
        gen(sys.argv[2], sys.argv[3], sys.argv[4])
