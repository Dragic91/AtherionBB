#!/usr/bin/env python3
"""P19-N5 (owner decision 2026-11-12, docs/OWNER-DECISIONS.md): quest-giver NPCs that the live Bronzebeard creature cache
has (name, model) but no source gives a level or faction get INFERRED values:
  level   = the level band of the cached quest(s) they give/take (QuestLevel; MinLevel where QuestLevel <= 0);
  faction = the majority faction template of the town NPCs spawned within 60 yd of the client's turn-in marker
            (QuestSuperTrack.dbc field 82 -> SuperTrack.dbc X/Y/Z), same map.
Usage: p19_n5i_gen.py probe <scenario dir>     write the exploratory ground probe (point_ground_gap at each marker)
       p19_n5i_gen.py gen <sql dir> <scenario dir> <ground.json>   decisions + SQL + scenarios + done rows

Scope (P19-N45-done.tsv kind=waiting_for_npc, P19-Q23-done.tsv "giver/ender ... has no template", P19-q01-done.tsv
"cache identity only", select.json named_by): every still-open cache NPC that a cached quest names as its giver/ender.
A "town NPC" is a spawned creature whose template is a humanoid or carries an NPC flag, whose faction template is not
hostile to players (FactionTemplate.dbc EnemyGroup bit 1, or both the Alliance and Horde bits), that is no trigger
([DND]/Bunny/Trigger name, flags_extra 128, unit_flags 0x02000000) and no game-event spawn (game_event_creature).
No town NPC within 60 yd -> the rule gives no faction and the NPC stays open (no other value is used).
Spawn: at the marker, Z = the map ground under it (point_ground_gap probe), orientation 0 (no road/building source).
Read-only on every input (exports from p19_n45 export_db.sh of the verify DB with every pending SQL applied).
"""
import sys
import os
sys.path.insert(0, '/mnt/e/Bronzebeard/repo/refs/parity/tools')
os.environ.setdefault('P19N45_DB', '/home/bronzebeard/p19n45/after/db/')
from p19_n45_common import *  # noqa

DB2 = os.environ['P19N45_DB']
WORK5 = '/home/bronzebeard/p19n5i'
os.makedirs(WORK5, exist_ok=True)
SEL = json.load(open('/home/bronzebeard/p19n45/select.json'))
DEC = json.load(open('/home/bronzebeard/p19n45/decisions.json'))['decisions']
CC = cache('creaturecache')
QC = cache('questcache')
DISP = display_ids()
NODES = quest_nodes()
ct = {r['entry']: r for r in rd('creature_template', DB2)}
CT_COLS = cols('creature_template', DB2)
qt = {r['ID']: r for r in rd('quest_template', DB2)}
cr = list(rd('creature', DB2))
event_guids = {r['guid'] for r in rd('game_event_creature', DB2)}
cqe = collections.defaultdict(set)
for r in rd('creature_questender', DB2):
    cqe[r['quest']].add(r['id'])
LOOT_ITEMS = {r['Item'] for t in ('creature_loot_template', 'gameobject_loot_template') for r in rd(t, DB2)}
FT = {}
for i, _ in dbc('FactionTemplate.dbc')[0]:
    FT[i[0]] = dict(group=i[3], friend=i[4], enemy=i[5])
GUID0, GUID1 = 12200001, 12200999
RADIUS = 60.0
TRIGGER = re.compile(r'\[DND\]|Bunny|Trigger|Invisible', re.I)
SRC_QST = 'client QuestSuperTrack.dbc + SuperTrack.dbc (server DataDir dbc)'

# NPCs whose named_by match is another, existing NPC (the quest is ours and its ender already stands on the marker)
ALREADY_ENDED = {}


def hostile_to_players(ftid):
    f = FT.get(int(ftid))
    if not f:
        return True
    return bool(f['enemy'] & 1) or (f['enemy'] & 6) == 6


def town_npcs(m, x, y, z):
    out = []
    for r in cr:
        if int(r['map']) != m:
            continue
        d = math.dist((x, y, z), (float(r['position_x']), float(r['position_y']), float(r['position_z'])))
        if d > RADIUS:
            continue
        t = ct.get(r['id'])
        if not t:
            continue
        why = None
        if TRIGGER.search(t['name']) or int(t['flags_extra']) & 128 or int(t['unit_flags']) & 0x02000000:
            why = 'trigger'
        elif r['guid'] in event_guids:
            why = 'game-event spawn'
        elif not (t['type'] == '7' or t['npcflag'] != '0'):
            why = 'not a humanoid or NPC-flagged'
        elif hostile_to_players(t['faction']):
            why = 'faction hostile to players'
        out.append(dict(d=round(d, 1), guid=r['guid'], entry=t['entry'], name=t['name'], faction=int(t['faction']), skip=why))
    return sorted(out, key=lambda a: a['d'])


def candidates():
    """open cache NPCs named as giver/ender by a cached quest (P19-N45 selection), with their quests."""
    out = {}
    for e, r in SEL.items():
        if DEC.get(e, {}).get('status') != 'open' or not r['named_by'] or not r.get('cache'):
            continue
        qs = []
        for q in r['named_by']:
            ends = cqe.get(q, set())
            if q in qt and ends:  # our quest already has an ender (the marker names an existing same-named NPC)
                ALREADY_ENDED[e] = (q, sorted(ends))
                continue
            qs.append(q)
        if qs:
            out[e] = qs
    # Sylran Azuresign: the cached CompletedText says "in your capitol city" (no "Return to X" match); P19-Q23-done 1903519
    out.setdefault('903519', ['1903519'])
    return out


def level_of(qs):
    lv = []
    for q in qs:
        c = QC[q]
        ql, ml = int(n(c['QuestLevel'])), int(n(c['MinLevel']))
        lv.append((ql if ql > 0 else ml, 'QuestLevel' if ql > 0 else 'MinLevel (QuestLevel %d)' % ql, q))
    cnt = collections.Counter(v for v, _, _ in lv)
    best = sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
    used = [x for x in lv if x[0] == best]
    return best, '; '.join(f'quest {q} {how} {v} (questcache row {QC[q]["_row"]})' for v, how, q in used), lv


def marker_of(qs):
    for q in qs:
        nd = NODES.get(q)
        if nd and nd[1]:
            return q, nd[0], nd[1]
    return None, None, None


def decide():
    res = {}
    for e, qs in sorted(candidates().items(), key=lambda kv: int(kv[0])):
        c = CC[e]
        ms = [n(c[f'modelid{i}']) for i in range(1, 5)]
        ms = [m for m in ms if m != '0']
        ok = [m for m in ms if int(m) in DISP]
        rec = dict(entry=e, name=c['name'], cache_row=c['_row'], quests=qs, models=ms, models_ok=ok)
        lvl, lsrc, lv = level_of(qs)
        rec.update(level=lvl, level_src=lsrc, quest_levels=lv)
        q, node, pos = marker_of(qs)
        rec.update(marker_quest=q, node=node, pos=pos)
        if not ok:
            rec.update(status='open', reason=f'cached display(s) {",".join(ms)} not in our client CreatureDisplayInfo.dbc (model missing; no other model swapped in)')
        elif not pos:
            rec.update(status='open', reason=f'no client quest marker: QuestSuperTrack.dbc has no turn-in node for {",".join(qs)}, so the owner rule has no reference point for the faction and there is no spawn position')
        else:
            near = town_npcs(*pos)
            rec['near'] = near
            towns = [a for a in near if not a['skip']]
            if not towns:
                kinds = collections.Counter(a['skip'] for a in near)
                rec.update(status='open', reason=(f'no town NPC within {RADIUS:.0f} yd of the marker (node {node} of quest {q}); the {len(near)} spawns there are '
                                                  + (', '.join(f'{k}: {v}' for k, v in kinds.items()) or 'none')
                                                  + ' -> the rule gives no faction'))
            else:
                fc = collections.Counter(a['faction'] for a in towns)
                top = fc.most_common()
                if len(top) > 1 and top[0][1] == top[1][1]:
                    rec.update(status='open', reason=f'town NPC factions tie within {RADIUS:.0f} yd: {top}')
                else:
                    rec.update(status='fixed', faction=top[0][0],
                               faction_src=(f'majority of {len(towns)} town NPCs within {RADIUS:.0f} yd of node {node} (quest {q}): '
                                            + ', '.join(f'{f} x{k}' for f, k in top)))
        res[e] = rec
    return res


def probe(outdir):
    res = decide()
    steps = [{'action': 'wait', 'ms': 1000}]
    for e, r in res.items():
        if not r['pos'] or not r['models_ok']:  # only markers a spawn could use (the others stay open for their model)
            continue
        m, x, y, z = r['pos']
        for dz in (25, 12, 4, 2, 0, -2):
            steps.append({'action': 'assert', 'label': f'PROBE ground {e} node {r["node"]} dz {dz}', 'actor': 'p', 'metric': 'point_ground_gap',
                          'map': m, 'x': round(x, 2), 'y': round(y, 2), 'z': round(z + dz, 2), 'min': -1e9, 'max': 1e9})
    sc = {'schema': 1, 'name': 'PROBE P19-N5 marker ground', 'contract': ['exploratory: records point_ground_gap at the turn-in markers'],
          'timeout_ms': 120000, 'players': [{'id': 'p', 'race': 1, 'class': 1, 'level': 60}], 'steps': steps}
    json.dump(sc, open(os.path.join(outdir, 'PROBE-bb-P19-N5i-marker-ground.json'), 'w'), indent=1)
    json.dump(res, open(WORK5 + '/decisions.json', 'w'), indent=1)
    for e, r in res.items():
        print(e, r['name'], r['status'], r.get('faction'), r['level'], r.get('reason', r.get('faction_src')))


DEFAULTS = {'difficulty_entry_1': '0', 'difficulty_entry_2': '0', 'difficulty_entry_3': '0', 'gossip_menu_id': '0', 'exp': '0',
            'speed_walk': '1', 'speed_run': '1.14286', 'speed_swim': '1', 'speed_flight': '1', 'detection_range': '20', 'dmgschool': '0',
            'DamageModifier': '1', 'BaseAttackTime': '2000', 'RangeAttackTime': '2000', 'BaseVariance': '1', 'RangeVariance': '1',
            'unit_class': '1', 'unit_flags': '0', 'unit_flags2': '0', 'dynamicflags': '0', 'lootid': '0', 'pickpocketloot': '0',
            'skinloot': '0', 'PetSpellDataId': '0', 'VehicleId': '0', 'mingold': '0', 'maxgold': '0', 'AIName': '', 'MovementType': '0',
            'HoverHeight': '1', 'ArmorModifier': '1', 'ExperienceModifier': '1', 'movementId': '0', 'RegenHealth': '1',
            'CreatureImmunitiesId': '0', 'flags_extra': '0', 'ScriptName': '', 'VerifiedBuild': '0'}
TEXT_COLS = {'name', 'subname', 'IconName', 'AIName', 'ScriptName'}
SQLNAME = 'rev_20261118_50_bb_p19_n5i_01_inferred_quest_npcs.sql'
SC_GAME = 'bb-P19-N5i-inferred-quest-npcs-in-game'
SC_DATA = 'bb-P19-N5i-quest-npc-query-matches-cache'


def sqlval(k, x):
    if x is None:
        return 'NULL'
    if k in TEXT_COLS:
        return "'" + esc(x) + "'"
    return x


def gen(sqldir, scdir, groundf):
    res = decide()
    ground = json.load(open(groundf))  # entry -> {"z": ground Z, "gap_at_node": gap, "run": probe run}
    fixed = [r for r in res.values() if r['status'] == 'fixed']
    for r in fixed:
        assert r['entry'] in ground, ('no ground probe for', r['entry'])
    ids = ', '.join(r['entry'] for r in fixed)
    L = [f"""-- P19-N5 (owner decision 2026-11-12, docs/OWNER-DECISIONS.md): quest-giver NPCs that the live Bronzebeard creature cache
-- has (name, display) but for which no source gives a level or faction. Fixes refs/parity/P19-N45-done.tsv / P19-creatures.tsv
-- kind=missing rows of the entries below (status per row: refs/parity/P19-N5i-done.tsv).
-- From the cache (ascension-data/cachedata/by-mode/warcraft-reborn/creaturecache.tsv.gz, row per entry): name, subname,
-- IconName, type, family, rank, type_flags, Health/Mana multipliers, RacialLeader, displays.
-- INFERRED (owner rule P19-N5): minlevel/maxlevel = the level band of the cached quest the NPC gives/takes (QuestLevel,
-- MinLevel where QuestLevel <= 0); faction = the majority faction template of the town NPCs spawned within 60 yd of the
-- client's turn-in marker (QuestSuperTrack.dbc field 82 -> SuperTrack.dbc). npcflag 2 (quest giver): the cached quest's
-- marker stands on the NPC. Other columns: the creature_template defaults (attack time 2000 ms, unit_class 1; no source).
-- Spawn = the marker X/Y, Z = map ground under it (point_ground_gap probe, docs/evidence/P19-N5i-report.txt), orientation 0
-- (no road/building source). The quests themselves stay open (their objectives lack sources, P19-N5i-done.tsv).
-- Batch guid range 12200001-12200999 (refs/parity/GUID-RANGES.md). Generated by refs/parity/tools/p19_n5i_gen.py.
-- Idempotent: DELETE on the entry list and the guid range, then INSERT."""]
    L.append(f"DELETE FROM `creature` WHERE `guid` BETWEEN {GUID0} AND {GUID1};")
    L.append(f"DELETE FROM `creature_template` WHERE `entry` IN ({ids});")
    L.append(f"DELETE FROM `creature_template_model` WHERE `CreatureID` IN ({ids});")
    collist = ', '.join(f'`{x}`' for x in CT_COLS)
    spawns, models = [], []
    for k, r in enumerate(fixed):
        e = r['entry']
        c = CC[e]
        v = dict(DEFAULTS)
        v.update(entry=e, name=c['name'], subname=c['subname'] or None, IconName=c['IconName'] or None)
        for f in ('type', 'family', 'rank', 'RacialLeader'):
            v[f] = n(c[f])
        v['type_flags'] = str(int(n(c['type_flags'])) & 0xFFFFFFFF & 0x77FFFFFF)
        kcs = [n(c[f]) for f in ('KillCredit1', 'KillCredit2') if n(c[f]) not in ('0', e) and n(c[f]) in ct]
        v['KillCredit1'] = kcs[0] if kcs else '0'
        v['KillCredit2'] = kcs[1] if len(kcs) > 1 else '0'
        v['HealthModifier'] = n(c['HealthModifier']) if float(n(c['HealthModifier'])) > 0 else '1'
        v['ManaModifier'] = n(c['ManaModifier']) if float(n(c['ManaModifier'])) > 0 else '1'
        v['minlevel'] = v['maxlevel'] = str(r['level'])
        v['faction'] = str(r['faction'])
        v['npcflag'] = '2'
        L.append(f"-- {e} {c['name']} (cache row {c['_row']}): level {r['level']} INFERRED from {r['level_src']}; faction {r['faction']} "
                 f"INFERRED from the {r['faction_src']}; npcflag 2: giver/ender of cached quest(s) {','.join(r['quests'])}")
        L.append(f"INSERT INTO `creature_template` ({collist}) VALUES (" + ', '.join(sqlval(x, v.get(x)) for x in CT_COLS) + ");")
        for i, m in enumerate(r['models_ok']):
            models.append(f"({e}, {i}, {m}, 1, 1, 0)")
        m, x, y, z = r['pos']
        g = ground[e]
        guid = GUID0 + k
        r['guid'], r['spawn'] = guid, (m, round(x, 2), round(y, 2), round(g['z'], 2))
        spawns.append((guid, e, c['name'], m, x, y, g, r))
    L.append("-- displays: the cached modelid1-4 that exist in the client CreatureDisplayInfo.dbc, cache order, scale 1, equal probability")
    L.append("INSERT INTO `creature_template_model` (`CreatureID`, `Idx`, `CreatureDisplayID`, `DisplayScale`, `Probability`, `VerifiedBuild`) VALUES")
    L.append(',\n'.join(models) + ';')
    for guid, e, nm, m, x, y, g, r in spawns:
        L.append(f"-- {guid} {e} {nm}: {SRC_QST} turn-in node {r['node']} of quest {r['marker_quest']} at map {m} ({x:.2f}, {y:.2f}, "
                 f"{r['pos'][3]:.2f}); Z {g['z']:.2f} = map ground ({g['why']}); orientation 0 (no source)")
        L.append("INSERT INTO `creature` (`guid`, `id`, `map`, `zoneId`, `areaId`, `spawnMask`, `phaseMask`, `equipment_id`, `position_x`, `position_y`, "
                 "`position_z`, `orientation`, `spawntimesecs`, `wander_distance`, `currentwaypoint`, `curhealth`, `curmana`, `MovementType`, `npcflag`, "
                 "`unit_flags`, `dynamicflags`, `ScriptName`, `VerifiedBuild`, `CreateObject`, `Comment`) VALUES")
        L.append(f"({guid}, {e}, {m}, 0, 0, 1, 1, 0, {x:.2f}, {y:.2f}, {g['z']:.2f}, 0, 300, 0, 0, 0, 0, 0, 0, 0, 0, '', 0, 0, "
                 f"'P19-N5 INFERRED quest NPC; QuestSuperTrack node {r['node']} (quest {r['marker_quest']})');")
    open(os.path.join(sqldir, SQLNAME), 'w', encoding='utf-8', newline='\n').write('\n'.join(L) + '\n')
    scenarios(scdir, fixed)
    done(res)
    json.dump(res, open(WORK5 + '/decisions.json', 'w'), indent=1)
    for r in res.values():
        print(r['entry'], r['name'], r['status'], r.get('guid'), r.get('spawn'))


SHIELD = 642


def scenarios(scdir, fixed):
    P = [{'id': 'ally', 'race': 1, 'class': 1, 'level': 60}, {'id': 'horde', 'race': 2, 'class': 1, 'level': 60}]
    st = [{'action': 'wait', 'ms': 1000}] + [{'action': 'set_phase', 'label': f'Join world phase 1 ({p["id"]})', 'actor': p['id'], 'value': 1} for p in P]
    for r in fixed:
        e, g = int(r['entry']), r['guid']
        nm = r['name']
        st += [
            {'action': 'assert', 'label': f'{nm} {g} stands on the ground', 'actor': 'ally', 'metric': 'spawn_placement', 'guid': g,
             'spawn_type': 'creature', 'tolerance': 1.5, 'equals': 0},
            {'action': 'assert', 'label': f'{nm} {g} is within 1.5 yd of its ground', 'actor': 'ally', 'metric': 'spawn_ground_gap', 'guid': g,
             'spawn_type': 'creature', 'min': -1.5, 'max': 1.5},
            {'action': 'assert', 'label': f'{nm} {g} has a client display', 'actor': 'ally', 'metric': 'spawn_display_state', 'guid': g,
             'spawn_type': 'creature', 'equals': 2}]
        for a in ('ally', 'horde'):
            friendly = not hostile_to(r['faction'], a)
            st += [
                {'action': 'set_aura', 'label': f'SETUP: {a} immune on the trip (spell {SHIELD})', 'actor': a, 'spell': SHIELD, 'stacks': 0},
                {'action': 'set_aura', 'label': f'SETUP: {a} clears Forbearance 25771', 'actor': a, 'spell': 25771, 'stacks': 0},
                {'action': 'set_aura', 'label': f'SETUP: {a} immune on the trip (spell {SHIELD})', 'actor': a, 'spell': SHIELD, 'stacks': 1},
                {'action': 'teleport_to_spawn', 'label': f'{a} goes to {nm} (guid {g}, marker node {r["node"]})', 'actor': a, 'guid': g},
                {'action': 'assert', 'label': f'SETUP: {a} reached map {r["spawn"][0]}', 'actor': a, 'metric': 'map_id', 'equals': r['spawn'][0], 'within_ms': 15000},
                {'action': 'assert', 'label': f'DISCRIMINATING: the world spawn of {nm} {e} stands here at level {r["level"]} (INFERRED, quest band)',
                 'actor': a, 'metric': 'nearby_creature_count', 'entry': e, 'min_level': r['level'], 'max_level': r['level'], 'equals': 1, 'within_ms': 15000},
                {'action': 'assert', 'label': f'faction {r["faction"]} (INFERRED, town NPCs at the marker): {"friendly" if friendly else "hostile"} to the {a} player',
                 'actor': a, 'metric': 'nearby_creature_can_attack', 'entry': e, 'equals': 0 if friendly else 1, 'within_ms': 3000},
                {'action': 'client_packet', 'label': f'CMSG_CREATURE_QUERY {e}', 'actor': a, 'opcode': 96, 'fields': [{'u32': e}, {'u64': 0}], 'consumed': False},
                {'action': 'assert', 'label': f'{nm} answers with the cache identity (row {r["cache_row"]})', 'actor': a, 'metric': 'creature_query_mismatches',
                 'entry': e, 'expect': expect_of(r), 'equals': 0, 'within_ms': 5000},
                {'action': 'teleport', 'label': f'SETUP: {a} goes home', 'actor': a, **HOME[a]}]
    sc = {'schema': 1, 'name': 'Bronzebeard P19-N5: quest NPCs with inferred level/faction stand at their client quest markers',
          'contract': ['Owner decision P19-N5: quest-giver NPCs in the Bronzebeard creature cache without any level/faction source get',
                       'level = the cached quest level band and faction = the majority of the town NPCs within 60 yd of the client',
                       'QuestSuperTrack turn-in marker (INFERRED). rev_20261118_50_bb_p19_n5i_01 adds ' + ', '.join(f"{r['name']} {r['entry']}" for r in fixed) + '.',
                       'Each spawn stands on the ground at its marker with a client display; an Alliance and a Horde player find it there at the',
                       'inferred level, the inferred faction is friendly/hostile to each as its faction template says, and CMSG_CREATURE_QUERY',
                       'returns the cache identity. Without the SQL no creature stands there and every case fails.'],
          'timeout_ms': 240000, 'players': P, 'steps': st}
    json.dump(sc, open(os.path.join(scdir, SC_GAME + '.json'), 'w', encoding='utf-8', newline='\n'), indent=2, ensure_ascii=False)
    st = [{'action': 'wait', 'ms': 1000}]
    for r in fixed:
        e = int(r['entry'])
        st += [{'action': 'client_packet', 'label': f'CMSG_CREATURE_QUERY {e}', 'actor': 'p', 'opcode': 96, 'fields': [{'u32': e}, {'u64': 0}], 'consumed': False},
               {'action': 'assert', 'label': f"{e} {r['name']} matches the Bronzebeard creature cache row {r['cache_row']}", 'actor': 'p',
                'metric': 'creature_query_mismatches', 'entry': e, 'expect': expect_of(r), 'equals': 0, 'within_ms': 5000}]
    sc = {'schema': 1, 'name': 'Bronzebeard P19-N5 data check: the inferred quest NPCs answer like the live Bronzebeard cache',
          'contract': ['Drift guard for the P19-N5 templates (refs/parity/P19-N5i-done.tsv): CMSG_CREATURE_QUERY of each must equal the',
                       'warcraft-reborn creature cache row (name, subname, IconName, type, family, rank, KillCredit, displays the client has,',
                       'Health/Mana multipliers). Without the templates the server answers nothing and every case fails.'],
          'timeout_ms': 60000, 'players': [{'id': 'p', 'race': 1, 'class': 1, 'level': 60}], 'steps': st}
    json.dump(sc, open(os.path.join(scdir, SC_DATA + '.json'), 'w', encoding='utf-8', newline='\n'), indent=2, ensure_ascii=False)


HOME = {'ally': {'map': 0, 'x': -8949.95, 'y': -132.49, 'z': 83.53}, 'horde': {'map': 1, 'x': 1629.4, 'y': -4373.4, 'z': 31.3}}


def hostile_to(ftid, side):
    f = FT[int(ftid)]
    return bool(f['enemy'] & (2 if side == 'ally' else 4))


def expect_of(r):
    c = CC[r['entry']]
    kcs = [int(n(c[f])) for f in ('KillCredit1', 'KillCredit2') if n(c[f]) not in ('0', r['entry']) and n(c[f]) in ct]
    return {'name': c['name'], 'subname': c['subname'] or '', 'icon_name': c['IconName'] or '', 'type': int(n(c['type'])),
            'family': int(n(c['family'])), 'rank': int(n(c['rank'])), 'kill_credit1': kcs[0] if kcs else 0,
            'kill_credit2': kcs[1] if len(kcs) > 1 else 0, 'models': [int(m) for m in r['models_ok']],
            'health_modifier': float(n(c['HealthModifier'])) if float(n(c['HealthModifier'])) > 0 else 1.0,
            'mana_modifier': float(n(c['ManaModifier'])) if float(n(c['ManaModifier'])) > 0 else 1.0}


def done(res):
    """refs/parity/P19-N5i-done.tsv: one row per candidate NPC and per quest the quest batches left waiting for an NPC."""
    H = ['batch', 'id', 'kind', 'field', 'cache_value', 'status', 'fix', 'evidence_or_reason', 'source_file', 'source_row']
    rows = []
    for e, r in res.items():
        if r['status'] == 'fixed':
            fix = (f"creature_template + model {','.join(r['models_ok'])} + spawn guid {r['guid']} at map {r['spawn'][0]} "
                   f"({r['spawn'][1]}, {r['spawn'][2]}, {r['spawn'][3]}) ({SQLNAME})")
            ev = (f"level {r['level']} INFERRED ({r['level_src']}); faction {r['faction']} INFERRED ({r['faction_src']}); "
                  f"position: QuestSuperTrack node {r['node']} of {r['marker_quest']}")
        else:
            fix, ev = '', r['reason'] + f"; level band would be {r['level']} ({r['level_src']})"
        rows.append(['N5i', e, 'quest_npc', 'creature_template', f"{r['name']} displays={','.join(r['models'])}", r['status'], fix, ev,
                     SRC_CC, str(r['cache_row'])])
    for e, (q, ends) in sorted(ALREADY_ENDED.items(), key=lambda kv: int(kv[0])):
        rows.append(['N5i', e, 'quest_npc', 'creature_template', CC[e]['name'], 'explained', '',
                     f'not a missing quest giver: its name match is quest {q}, which our DB has with ender(s) {",".join(ends)}', SRC_CC, str(CC[e]['_row'])])
    status = {e: r for e, r in res.items()}
    n45 = [r for r in csv.DictReader(open(PARITY + '/P19-N45-done.tsv', encoding='utf-8'), delimiter='\t', quoting=csv.QUOTE_NONE)
           if r['batch'] == 'quest']
    n45 += [dict(id='1903519', field=QC['1903519']['Title'], cache_value='903519;13513',
                 evidence_or_reason='P19-Q23-done.tsv: giver/ender Sylran Azuresign 903519 (creature cache) has no template, objective 13513 has no template')]
    listed = {qr['id'] for qr in n45}
    for e, r in res.items():  # quests of the NPCs this batch adds that the quest batches did not list
        if r['status'] == 'fixed':
            for q in r['quests']:
                if q not in listed:
                    listed.add(q)
                    n45.append(dict(id=q, field=QC[q]['Title'], cache_value=e, evidence_or_reason='giver/ender named by the cached CompletedText'))
    seen = set(status)
    for qr in n45:  # the other NPCs those quests wait for whose cached model our client lacks (stay blocked, no swap)
        for x in qr['cache_value'].split(';'):
            if x in CC and x not in seen:
                seen.add(x)
                ms = [n(CC[x][f'modelid{i}']) for i in range(1, 5) if n(CC[x][f'modelid{i}']) != '0']
                if not any(int(m) in DISP for m in ms):
                    rows.append(['N5i', x, 'quest_npc', 'creature_template', f"{CC[x]['name']} displays={','.join(ms)}", 'open', '',
                                 f"cached display(s) {','.join(ms)} not in our client CreatureDisplayInfo.dbc (model missing; no other model "
                                 f"swapped in); needed by quest {qr['id']}", SRC_CC, str(CC[x]['_row'])])
    for qr in n45:
        q = qr['id']
        why = []
        for x in qr['cache_value'].split(';'):
            if x in status:
                s = status[x]
                why.append(f"{x} {s['name']}: " + ('template + spawn added (INFERRED)' if s['status'] == 'fixed' else 'open: ' + s['reason'][:160]))
            elif x.isdigit():
                if x not in CC:
                    why.append(f'{x}: in no cache')
                    continue
                ms = [n(CC[x][f'modelid{i}']) for i in range(1, 5) if n(CC[x][f'modelid{i}']) != '0']
                if not any(int(m) in DISP for m in ms):
                    why.append(f"{x} {CC[x]['name']}: open, cached display(s) {','.join(ms)} not in our client CreatureDisplayInfo.dbc")
                else:
                    why.append(f"{x} {CC[x]['name']}: still open (no level/faction source; not a quest giver/ender, so outside P19-N5)")
            else:
                why.append(f'{x}: in no cache (no identity)')
        c = QC.get(q)
        if c:  # objective sources in our DB (with this batch's templates)
            for i in range(1, 5):
                v = int(n(c[f'RequiredNpcOrGo{i}']))
                if v > 0 and str(v) not in ct and str(v) not in status:
                    why.append(f'objective creature {v} has no template')
            for i in range(1, 7):
                it = n(c[f'RequiredItemId{i}'])
                if it != '0' and it != n(c['SrcItemId']) and it not in LOOT_ITEMS:
                    why.append(f'objective item {it} has no creature/gameobject loot source in our DB')
        rows.append(['quest', q, 'waiting_for_npc', qr['field'], qr['cache_value'], 'open', '',
                     'still blocked: ' + ' | '.join(why) + ' | P19-N45 reason: ' + qr['evidence_or_reason'][:300], 'refs/parity/P19-N45-done.tsv', q])
    with open(PARITY + '/P19-N5i-done.tsv', 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\t'.join(H) + '\n')
        for r in rows:
            fh.write('\t'.join(str(x).replace('\t', ' ').replace('\n', ' ') for x in r) + '\n')


if __name__ == '__main__':
    if sys.argv[1] == 'probe':
        probe(sys.argv[2])
    elif sys.argv[1] == 'gen':
        gen(sys.argv[2], sys.argv[3], sys.argv[4])
