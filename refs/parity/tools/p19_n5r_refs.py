#!/usr/bin/env python3
"""P19.N5r step 1: which still-missing creatures does something in OUR world DB (or the client Spell.dbc / core scripts)
reference? Read-only on every input. Writes $P19N5R/refs.json and prints a summary.

Candidates: every creature P19.N4/N5 left open or out of scope (refs/parity/P19-N45-done.tsv status open / out_of_scope =
phase-gated BWL/AQ/Naxxramas, restored as templates only by the owner rule 2026-11-14), the P19-N5i open quest NPCs
and every open P19-N23 kill-credit target (cache_value of an open KillCredit row) - minus every entry that has a
creature_template in the world DB export now (bronzebeard/main with all pending SQL applied).

Reference kinds (tier = player impact; 1 = quest-blocking):
  1 quest_objective  quest_template RequiredNpcOrGo1-4 (positive) of a quest in our DB
  1 quest_giver / quest_ender  creature_queststarter / creature_questender
  1 kill_credit_of_objective  the cache KillCredit1/2 of a creature we have points at it AND it is an objective in our DB
  2 kill_credit   the cache KillCredit1/2 of a creature we have (P19-N23 open row), no quest of ours needs it
  2 spawn         creature.id (a spawn waiting for its template)
  2 smart_scripts source (entryorguid, source_type 0), action param (summon 12, killedmonster 33, ...), target (9/10/11/19)
  2 conditions    NEAR_CREATURE 29, OBJECT_ENTRY_GUID 31 (TYPEID_UNIT), SourceEntry of creature-keyed source types
  2 creature_text / creature_template_addon / creature_questitem / npc_spellclick / vehicle accessory / summon groups /
    onkill reputation / loot keyed on the entry / event_scripts + waypoint_scripts summons (command 10)
  3 spell_summon  client Spell.dbc effect 28 SUMMON / 56 SUMMON_PET / 90 KILL_CREDIT / 134 KILL_CREDIT2 misc value
  3 core_script   a named constant in src/ or modules/ (NPC_/CREATURE_/ENTRY_/... = id)
"""
import sys
sys.path.insert(0, '/mnt/e/Bronzebeard/repo/refs/parity/tools')
import os  # noqa
os.environ.setdefault('P19N45_DB', '/home/bronzebeard/p19n5r/db/')
from p19_n45_common import *  # noqa

WORK5 = os.environ.get('P19N5R', '/home/bronzebeard/p19n5r')
CORE = os.environ.get('P19N5R_CORE', '/home/bronzebeard/bb-runtime/wt/p19-n5r/')
CC = cache('creaturecache')
ct = {r['entry']: r for r in rd('creature_template')}


def tsv(path):
    return list(csv.DictReader(open(path, encoding='utf-8'), delimiter='\t', quoting=csv.QUOTE_NONE))


cand = {}
for r in tsv(PARITY + '/P19-N45-done.tsv'):
    if r['kind'] == 'missing' and r['status'] in ('open', 'out_of_scope', 'explained'):  # 'explained' rows still without a
        # template (10185 Basalthane: P19-N45 expected another batch to add it) are dropped below by the "present now" check  # out_of_scope = phase-gated (BWL/AQ/Naxxramas):
        # owner rule 2026-11-14 restores every cached creature; they get templates only (no spawns, no difficulty pointers)
        cand[r['id']] = dict(origin='N45-gated' if r['status'] == 'out_of_scope' else 'N45', batch=r['batch'], reason=r['evidence_or_reason'],
                             src_row=r['source_row'])
for r in tsv(PARITY + '/P19-N5i-done.tsv'):
    if r['kind'] == 'quest_npc' and r['status'] == 'open':
        cand.setdefault(r['id'], dict(origin='N5i', batch='N5i', reason=r['evidence_or_reason'], src_row=r['source_row']))
kc_rows = collections.defaultdict(list)  # target -> [(credited entry, field, cache row)]
for r in tsv(PARITY + '/P19-N23-done.tsv'):
    if r['field'] in ('KillCredit1', 'KillCredit2') and r['status'] == 'open' and 'has no creature_template' in r['evidence_or_reason']:
        kc_rows[r['cache_value']].append((r['id'], r['field'], r['source_row']))
        cand.setdefault(r['cache_value'], dict(origin='N23', batch='N23', reason=r['evidence_or_reason'], src_row=''))
present = {e for e in cand if e in ct}
for e in present:
    cand.pop(e)
C = set(cand)
refs = collections.defaultdict(list)


def add(e, tier, kind, what):
    e = str(e)
    if e in C:
        refs[e].append((tier, kind, what))


qt = {r['ID']: r for r in rd('quest_template')}
obj_targets = collections.defaultdict(list)
for q, r in qt.items():
    for i in range(1, 5):
        v = int(r[f'RequiredNpcOrGo{i}'] or 0)
        if v > 0:
            obj_targets[str(v)].append((q, i))
            add(v, 1, 'quest_objective', f'quest {q} "{r["LogTitle"]}" RequiredNpcOrGo{i} x{r[f"RequiredNpcOrGoCount{i}"]}')
for t, kind in (('creature_queststarter', 'quest_giver'), ('creature_questender', 'quest_ender')):
    for r in rd(t):
        add(r['id'], 1, kind, f'{t} quest {r["quest"]}' + (f' "{qt[r["quest"]]["LogTitle"]}"' if r['quest'] in qt else ' (quest not in DB)'))
for tgt, lst_ in kc_rows.items():
    for src_e, fld, row in lst_:
        if src_e not in ct:
            continue
        if tgt in obj_targets:
            add(tgt, 1, 'kill_credit_of_objective', f'{src_e} {ct[src_e]["name"]} cache {fld} (row {row}); objective of quest(s) '
                + ','.join(q for q, _ in obj_targets[tgt]))
        else:
            add(tgt, 2, 'kill_credit', f'{src_e} {ct[src_e]["name"]} cache {fld} (row {row})')
for r in rd('creature'):
    for k in ('id', 'id1', 'id2', 'id3'):
        if r.get(k) and r[k] != '0':
            add(r[k], 2, 'spawn', f'creature guid {r["guid"]} map {r["map"]} ({r["position_x"]}, {r["position_y"]}, {r["position_z"]})')
SUMMON_ACTIONS = {'12': 'SUMMON_CREATURE', '33': 'CALL_KILLEDMONSTER', '36': 'UPDATE_TEMPLATE', '2': None}
for r in rd('smart_scripts'):
    tag = f'smart_scripts {r["entryorguid"]}/{r["source_type"]}/{r["id"]}'
    if r['source_type'] == '0':
        add(r['entryorguid'], 2, 'smart_source', tag + ' (script of the missing entry)')
    a = r['action_type']
    if a in ('12', '33', '36'):
        add(r['action_param1'], 2, 'smart_action', f'{tag} action {a} {SUMMON_ACTIONS[a]}')
    if a == '134' or a == '85' or a == '11':
        pass
    if r['target_type'] in ('9', '11', '19') and r['target_param1'] not in ('', '0'):
        add(r['target_param1'], 2, 'smart_target', f'{tag} target {r["target_type"]} entry')
    if r['event_type'] in ('8',):  # SPELLHIT has no creature; nothing
        pass
CREATURE_SRC = {'15', '14', '22', '16', '18', '19', '23', '31'}  # gossip/vehicle/spellclick/npc_vendor-ish keyed by creature
for r in rd('conditions'):
    tag = f'conditions src {r["SourceTypeOrReferenceId"]}/{r["SourceGroup"]}/{r["SourceEntry"]} cond {r["ConditionTypeOrReference"]}'
    ctyp = r['ConditionTypeOrReference']
    if ctyp == '29':
        add(r['ConditionValue1'], 2, 'condition', tag + ' NEAR_CREATURE')
    if ctyp == '31' and r['ConditionValue1'] == '3':
        add(r['ConditionValue2'], 2, 'condition', tag + ' OBJECT_ENTRY_GUID unit')
    st = r['SourceTypeOrReferenceId']
    if st == '22' and r['SourceId'] == '0':
        add(r['SourceEntry'].lstrip('-'), 2, 'condition', tag + ' (smart event of the entry)')
    if st in ('16', '18', '23'):  # vehicle / spellclick / npc_vendor keyed by creature entry (group)
        add(r['SourceGroup'] if st in ('18', '23') else r['SourceEntry'], 2, 'condition', tag)
for r in rd('creature_text'):
    add(r['CreatureID'], 2, 'creature_text', f'creature_text group {r["GroupID"]} id {r["ID"]}: {r["Text"][:60]}')
for t, k in (('creature_template_addon', 'entry'), ('creature_questitem', 'CreatureEntry'), ('npc_spellclick_spells', 'npc_entry'),
             ('creature_onkill_reputation', 'creature_id'), ('creature_template_model', 'CreatureID'), ('npc_vendor', 'entry'),
             ('npc_trainer', 'ID'), ('creature_default_trainer', 'CreatureId')):
    for r in rd(t):
        add(r[k], 2, t, f'{t} row')
for r in rd('vehicle_template_accessory'):
    add(r['entry'], 2, 'vehicle', f'vehicle_template_accessory vehicle {r["entry"]}')
    add(r['accessory_entry'], 2, 'vehicle', f'vehicle_template_accessory accessory of {r["entry"]}')
for r in rd('vehicle_accessory'):
    add(r['accessory_entry'], 2, 'vehicle', f'vehicle_accessory accessory of guid {r["guid"]}')
for r in rd('creature_summon_groups'):
    add(r['entry'], 2, 'summon_group', f'creature_summon_groups summoner {r["summonerId"]}/{r["summonerType"]} group {r["groupId"]}')
    if r['summonerType'] == '0':
        add(r['summonerId'], 2, 'summon_group', f'creature_summon_groups summoner of {r["entry"]}')
for t in ('creature_loot_template', 'pickpocketing_loot_template', 'skinning_loot_template'):
    seen = set()
    for r in rd(t):
        if r['Entry'] not in seen:
            seen.add(r['Entry'])
            add(r['Entry'], 2, 'loot', f'{t} Entry {r["Entry"]} (rows keyed on the entry)')
for t in ('event_scripts', 'waypoint_scripts', 'spell_scripts'):
    for r in rd(t):
        if r['command'] == '10':
            add(r['datalong'], 2, 'db_script', f'{t} id {r["id"]} TEMP_SUMMON_CREATURE')
for r in rd('achievement_criteria_data'):
    if r['type'] in ('1', '7', '27'):  # T_CREATURE ...
        add(r['value1'], 3, 'achievement', f'achievement_criteria_data criteria {r["criteria_id"]} type {r["type"]}')
# client Spell.dbc
rows, strings = dbc('Spell.dbc')
EFF = {28: 'SUMMON', 56: 'SUMMON_PET', 90: 'KILL_CREDIT', 134: 'KILL_CREDIT2'}
for i, _ in rows:
    for k in range(3):
        eff = i[71 + k]
        if eff in EFF:
            mv = i[110 + k]
            add(mv, 3 if eff in (28, 56) else 2, 'spell_' + EFF[eff].lower(),
                f'Spell.dbc {i[0]} "{dbc_str(strings, i[136])}" effect {k} {EFF[eff]}')
# core scripts
pat = re.compile(r'\b(?:NPC|CREATURE|ENTRY|MOB|BOSS|SUMMON|TRIGGER)_[A-Z0-9_]+\s*=\s*(\d{3,7})\b')
for base in ('src/server', 'modules'):
    for root, _, files in os.walk(CORE + base):
        for f in files:
            if f.endswith(('.cpp', '.h')):
                p = os.path.join(root, f)
                for m in pat.finditer(open(p, encoding='utf-8', errors='replace').read()):
                    add(m.group(1), 3, 'core_script', p.replace(CORE, '') + ': ' + m.group(0))

out = {}
for e, c in cand.items():
    rr = refs.get(e, [])
    out[e] = dict(cand=c, name=(CC.get(e) or {}).get('name'), in_cache=e in CC, tier=min([t for t, _, _ in rr], default=None),
                  refs=rr)
json.dump(dict(present_now=sorted(present, key=int), out=out), open(WORK5 + '/refs.json', 'w'), indent=0)
S = collections.Counter()
K = collections.Counter()
for e, o in out.items():
    S[(o['cand']['origin'], o['tier'])] += 1
    for k in {k for _, k, _ in o['refs']}:
        K[k] += 1
print('candidates', len(cand), 'present now (dropped)', len(present))
for k in sorted(S, key=str):
    print(k, S[k])
for k, v in K.most_common():
    print(' ', k, v)
