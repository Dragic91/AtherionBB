"""Status of every P19.Q2/Q3 row: refs/parity/P19-Q23-done.tsv (batch id kind field cache_value status fix evidence_or_reason source_file source_row)."""
import sys
sys.path.insert(0, "/mnt/e/Bronzebeard/repo/refs/parity/tools")
from p19_q23_common import *

QC = qcache()
sel = json.load(open('/home/bronzebeard/p19q23/sel.json'))
g1 = json.load(open('/home/bronzebeard/p19q23/gen1_done.json'))
g2 = json.load(open('/home/bronzebeard/p19q23/gen2_done.json'))
mi = json.load(open('/home/bronzebeard/p19q23/missing_info.json'))
rows = list(csv.DictReader(open('/mnt/e/Bronzebeard/repo/refs/parity/P19-quests.tsv', encoding='utf-8'), delimiter='\t'))
orows = list(csv.DictReader(open('/mnt/e/Bronzebeard/repo/refs/parity/P19-quests-objectives.tsv', encoding='utf-8'), delimiter='\t'))


def band(q):
    c = QC.get(q)
    if not c or int(n(c['ZoneOrSort'])) <= 0:
        return None
    lv = int(n(c['QuestLevel']))
    l = lv if lv > 0 else int(n(c['MinLevel']))
    return 'Q2' if 21 <= l <= 40 else 'Q3' if 41 <= l <= 60 else None


fixed_fields = {(x[1], x[3].split('->')[0]) for x in g1['done']}
skipped = {(q, cf): why for q, cf, df, why in g1['skipped']}
g2_by = collections.defaultdict(list)
for b, q, kind, fld, val, st, fix, ev in g2:
    g2_by[q].append((kind, fld, val, fix, ev))

GE = {  # explained / open giver-ender rows (quest -> (status, reason))
    'AV': ('explained', 'Alterac Valley NPC: spawned by the battleground code, not the world DB (BattlegroundAV, inventory M03)'),
    '4185': ('open', 'needs the Lady Katrana Prestor event (SpecialFlags 2: her gossip must credit 4185) and her spawn (client QuestSuperTrack objective node 5424 of 4185); no script or gossip in our DB, so 4185-4282 keep no giver'),
    '4322': ('open', 'Jail Break! is an escort of Marshal Windsor in Blackrock Depths; the core has no script for it, so no giver is added'),
    '6402': ('open', 'follows Jail Break! 4322 (PrevQuestID); ender Squire Rowe is at turn-in node, giver kept open until 4322 works'),
    '6403': ('open', 'The Great Masquerade needs the Reginald Windsor march event (Squire Rowe SAI has none); giver/ender left open'),
    '6501': ('open', 'giver follows The Great Masquerade 6403 (no script); ender Haleh added'),
    '4742': ('explained', 'Vaelan 10296 appears through the Scarshield Infiltrator 10299 script (SmartAI) in LBRS'),
    '4743': ('explained', 'as 4742'),
    '5047': ('explained', 'Finkle Einhorn 10776 is summoned by the UBRS Beast skinning script (id in core C++)'),
    '7044': ('explained', 'Celebras the Redeemed 13716 appears after Celebras the Cursed dies in Maraudon (SmartAI)'),
    '7066': ('explained', "Zaetar's Spirit 12238 is summoned in Maraudon (SmartAI / C++)"),
    '8743': ('explained', 'Bang a Gong! is offered by the Scarab Gong script (id in core C++)'),
    '9165': ('open', 'giver Guard Didier 16226 has no spawn and no source gives one; objective Field Marshal Chambers 16254 has none either'),
    '11222': ('open', 'Proof of Treachery: no QuestSuperTrack turn-in node and no cached giver; giver unknown'),
    '11223': ('open', 'follows 11222 (cache chain); ender Lady Jaina 4968 per Objectives, giver King Varian per chain, not added while 11222 has no giver'),
    '13889': ('explained', 'Venomhide Hatchling 34320 is the player\'s own summoned pet (WotLK-era Un\'Goro quest)'),
    '5904': ('explained', 'ender is the barrel object 177491 that the quest item places (item 15044 summons it)'),
    '4241': ('open', 'chain after 4185 (Lady Katrana Prestor event); turn-in node at Marshal Windsor 9023 confirms the ender for later'),
}
for q in ('4186', '4223', '4224', '4242', '4282'):
    GE[q] = ('open', 'chain after 4185 (Lady Katrana Prestor event): giver/ender proven by the client turn-in nodes and the cache chain, not added while 4185 cannot be completed')
for q in ('6741', '6781', '6801', '6825', '6826', '6827', '6881', '6941', '6942', '6943', '7002', '7026', '7385', '7386', '7081', '7102', '7122', '7162', '7202', '7241', '7382'):
    GE[q] = GE['AV']

MISS = {}
for q, i in mi.items():
    MISS[q] = i
OPEN_MISS = {
    '14500': 'Treasure Hunt #1: started by item 98005 (exists) but the enders are treasure objects at map 0 (-7602,-800) / 1 (179,3039) / 1 (7707,-4876) that our DB lacks (no gameobject template within 8 yd of the client turn-in nodes)',
    '14501': 'as 14500', '14503': 'as 14500 (objective item 101511 has no source either)',
    '17013': 'started by item 157021 Defias Trade Agreement, but no loot, vendor or spell gives that item; ender Gryan Stoutmantle 234 is at the turn-in node (0.0 yd)',
    '77741': 'objective item 1703119 Cuergo\'s Treasure Key has no source; turn-in node at Shakes O\'Breen 2.8 yd but the CompletedText "Unlock the treasure" points at an object we lack',
    '100500': 'Dirge Quikcleave 8125 stands on the turn-in node, but objective items 100584 Ghost Dust and 100582 have no source except 100582 (his vendor); Ghost Dust has none',
    '100501': 'as 100500: objective item 100585 Large Hydra Scale has no loot, vendor or spell source',
    '100503': 'as 100500: objective item 100586 Shard of Nevermelting Ice has no source',
    '254083': 'chain after 254082 (its ender is an object at Lyonel\'s Camp we lack); objective item 354315 has no source; ender Sir S. J. Erlgadin 718 is at the turn-in node',
    '254082': 'ender is an object at Lyonel\'s Camp (turn-in node map 0 -11762.5,-142.7) that our DB lacks; no giver source',
    '255035': 'ender Snazzy Boomsprocket 749258 stands on the turn-in node, but the giver is unknown (breadcrumb, no cached text names it)',
    '774286': 'giver/ender unknown (no CompletedText, no turn-in node) and its 4 objective creatures 254894-254897 have no template',
    '774287': 'giver/ender unknown and objective creature 254884 has no template',
    '775155': 'giver/ender unknown (no turn-in node) and objective creature 764717 has no template',
    '1903519': 'giver/ender Sylran Azuresign 903519 (creature cache) has no template, objective 13513 has no template',
}
done = []
seen = set()
for r in rows:
    q = r['id']
    b = band(q)
    if not b or q == '175206':
        continue
    k = r['kind']
    base = dict(batch=b, id=q, kind=k, field=r['field'], cache_value=r['cache_value'], source_file=r['source_file'], source_row=r['source_row'])
    if k == 'differs':
        if q not in sel:
            continue
        cf = r['field'].split('->')[0]
        if cf.startswith('RewardFactionValueIdOverride'):
            done.append(dict(base, status='left-Q7', fix='', evidence_or_reason='reputation override only: batch P19.Q7 (owner decision)'))
        elif (q, cf) in skipped:
            done.append(dict(base, status='kept', fix='ours kept', evidence_or_reason=skipped[(q, cf)]))
        elif (q, cf) in fixed_fields:
            done.append(dict(base, status='fixed', fix=f'{r["field"].split("->")[1]} = {r["cache_value"]}', evidence_or_reason='rev_20261116_20_bb_p19_q23_01_quest_fields.sql; checked by bb-P19-Q23-quest-fields-match-cache'))
        else:
            done.append(dict(base, status='CHECK', fix='', evidence_or_reason='not in generator output'))
    elif k.startswith(('giver_', 'ender_')) and k != 'giver_differs':
        want = 'giver' if k.startswith('giver') else 'ender'
        hit = [x for x in g2_by.get(q, []) if (x[1] == 'creature_queststarter') == (want == 'giver') or x[1] in ('creature', 'quest_template')]
        if q in ('1048', '6521', '6522') and want in ('giver', 'ender'):
            done.append(dict(base, status='fixed', fix='Varimathras 2425 spawned (creature guid 12192002)', evidence_or_reason='client QuestSuperTrack turn-in node 1313 of 1048/6521/6522; rev_..._03_ender_spawns.sql; bb-P19-Q23-restored-quests-and-givers'))
        elif hit:
            x = hit[0]
            done.append(dict(base, status='fixed', fix=x[3], evidence_or_reason=x[4][:220] + '; rev_20261116_20_bb_p19_q23_02_givers_enders.sql'))
        elif q in GE:
            done.append(dict(base, status=GE[q][0], fix='', evidence_or_reason=GE[q][1]))
        else:
            done.append(dict(base, status='CHECK', fix='', evidence_or_reason=''))
    elif k == 'missing':
        if q in ('1311', '1312', '77734', '255118', '808246'):
            x = g2_by[q][0]
            done.append(dict(base, status='fixed', fix=x[3], evidence_or_reason=x[4][:220] + '; rev_..._04_restored_quests.sql; bb-P19-Q23-restored-quests-and-givers'))
        elif q in OPEN_MISS:
            done.append(dict(base, status='open', fix='', evidence_or_reason=OPEN_MISS[q]))
        elif q in MISS:
            i = MISS[q]
            m = re.search(r"(?:Return(?: the [^.]*?)? to|Speak with|Report to|Find|Bring the note to) ([A-Z][\w'.\- ]+?)(?: at| in| near| outside|\.|$)", i['completed'] or '')
            who = m.group(1) if m else 'unknown'
            noobj = [o[1] for o in i['objs'] if o[2] in ('NO-TEMPLATE', 'NO-ITEM')]
            nosrc = [o[1] for o in i['objs'] if o[0] == 'ITEM' and o[2] == 'exists' and not o[3]]
            why = f'giver/ender "{who}" has no creature template in our DB (live creature cache has it: N5 batch, level/faction need a secondary source)'
            if noobj:
                why += f'; objective templates missing: {",".join(noobj)}'
            if nosrc:
                why += f'; objective items without loot/vendor source in our DB: {",".join(nosrc)}'
            done.append(dict(base, status='open', fix='', evidence_or_reason=why))
for r in orows:
    q = r['id']
    b = band(q)
    if not b or q == '175206':
        continue
    E = {'7102': ('explained', 'credit marker 13778 = BG_AV_QUEST_CREDIT_TOWER, given by BattlegroundAV.cpp'),
         '7202': ('explained', 'Korrak 12159: creature 30023 Korrak the Bloodrager has KillCredit1 12159 (AV battleground spawn)'),
         '9165': ('open', 'Field Marshal Chambers 16254 has no spawn and no credit source; giver Guard Didier unspawned too'),
         '11159': ('open', 'Stonemaul Spirit 23786 is summoned only by spell 42421, which nothing casts in our DB or core'),
         '11169': ('explained', 'Captured Totem 23811 credit: Spell.dbc 42455/46328 have effect KILL_CREDIT with misc 23811'),
         '13850': ('explained', 'Kill Credit Bunny 34157: Spell.dbc 14792 effect KILL_CREDIT misc 34157'),
         '13889': ('explained', 'Dino Meat Feeding Credit 34327: Spell.dbc 65200/67817 effect KILL_CREDIT misc 34327'),
         '175131': ('explained', 'smart_scripts areatrigger 6306 (Winding Road ambush site) gives quest credit 165502')}
    st, why = E.get(q, ('CHECK', ''))
    done.append(dict(batch=b, id=q, kind=r['kind'], field=r['field'], cache_value=r['cache_value'], status=st, fix='', evidence_or_reason=why,
                     source_file='P19-quests-objectives.tsv/' + r['source_file'], source_row=r['source_row']))
for b, q, kind, fld, val, st, fix, ev in g2:
    if kind == 'disabled':
        done.append(dict(batch=b, id=q, kind='disabled (new finding)', field='disables sourceType 1', cache_value='quest seen on live', status=st, fix=fix,
                         evidence_or_reason=ev + '; rev_20261116_20_bb_p19_q23_05_enable_live_quests.sql', source_file='questcache.tsv.gz', source_row=QC[q]['_row']))
for q, why in (('4185', 'still disabled ("Deprecated quest"): Lady Katrana Prestor event missing'), ('4186', 'still disabled: after 4185'),
               ('4223', 'still disabled: after 4185'), ('4224', 'still disabled: after 4185'),
               ('7202', 'still disabled: Alterac Valley Korrak (battleground batch fix11)'), ('7382', 'still disabled: Alterac Valley Korrak (battleground batch fix11)')):
    done.append(dict(batch='Q3', id=q, kind='disabled (new finding)', field='disables sourceType 1', cache_value='quest seen on live', status='open', fix='',
                     evidence_or_reason=why, source_file='questcache.tsv.gz', source_row=QC[q]['_row']))
done.append(dict(batch='Q2', id='255118', kind='scenario note', field='spell 355723', cache_value='', status='open', fix='',
                 evidence_or_reason='Empty Bucket 355210 use (spell 355723 -> Fresh Water 355206) did not cast in the socketless test session at the QuestSuperTrack objective node 21401; the water is set up as a fixture in bb-P19-Q23-restored-quests-and-givers; verify in a client',
                 source_file='questcache.tsv.gz', source_row=QC['255118']['_row']))
H = ['batch', 'id', 'kind', 'field', 'cache_value', 'status', 'fix', 'evidence_or_reason', 'source_file', 'source_row']
with open('/home/bronzebeard/p19q23/P19-Q23-done.tsv', 'w') as fh:
    fh.write('\t'.join(H) + '\n')
    for d in done:
        fh.write('\t'.join(str(d.get(h, '')).replace('\t', ' ') for h in H) + '\n')
c = collections.Counter((d['batch'], d['kind'].split('_')[0] if not d['kind'].startswith('objective') else 'objective', d['status']) for d in done)
for k, v in sorted(c.items()):
    print(k, v)
print([d['id'] + ':' + d['kind'] for d in done if d['status'] == 'CHECK'])
