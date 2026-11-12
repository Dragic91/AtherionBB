"""P19.Q4/Q5/Q6 field fixes: quest_template fields of the in-scope quests that differ from the Bronzebeard quest cache.
Inputs SELECT-only: export TSVs of the verify world DB (main), parity P19-quests.tsv of that DB, the WCR quest cache."""
import sys
sys.path.insert(0, '/mnt/e/Bronzebeard/repo/refs/parity/tools')
from p19_q456_common import *

W = '/home/bronzebeard/p19q456/'
S = json.load(open(W + 'before/scope.json'))
diffq = {}
for k, v in S.items():
    b, kind = k.split('|')
    if kind == 'differs':
        for q in v:
            diffq[q] = b
QC = qcache()
qt = {r['ID']: r for r in rd('quest_template')}
it = set(r['entry'] for r in rd('item_template'))
import struct as _s
_b = open(DBC + 'Spell.dbc', 'rb').read()
_, cnt, f, rs, ss = _s.unpack_from('<4s4I', _b, 0)
spells = set(_s.unpack_from('<I', _b, 20 + i * rs)[0] for i in range(cnt))
RESTORED = set(json.load(open(W + 'restored.json'))) if os.path.exists(W + 'restored.json') else set()
QF = [("Method", "QuestType", "n"), ("MinLevel", "MinLevel", "n"), ("ZoneOrSort", "QuestSortID", "n"), ("Type", "QuestInfoID", "n"),
      ("SuggestedPlayers", "SuggestedGroupNum", "n"), ("RepObjectiveFaction", "RequiredFactionId1", "n"), ("RepObjectiveValue", "RequiredFactionValue1", "n"),
      ("RepObjectiveFaction2", "RequiredFactionId2", "n"), ("RepObjectiveValue2", "RequiredFactionValue2", "n"), ("NextQuestInChain", "RewardNextQuest", "n"),
      ("RewXPId", "RewardXPDifficulty", "n"), ("RewSpell", "RewardDisplaySpell", "n"), ("RewSpellCast", "RewardSpell", "n"), ("RewHonor", "RewardHonor", "n"),
      ("SrcItemId", "StartItem", "n"), ("RewTitleId", "RewardTitle", "n"), ("RequiredPlayerKills", "RequiredPlayerKills", "n"), ("RewTalents", "RewardTalents", "n"),
      ("RewArenaPoints", "RewardArenaPoints", "n"), ("PointMapId", "POIContinent", "n"), ("PointOpt", "POIPriority", "n"),
      ("Title", "LogTitle", "t"), ("Objectives", "LogDescription", "t"), ("Details", "QuestDescription", "t"), ("EndText", "AreaDescription", "t"), ("CompletedText", "QuestCompletionLog", "t")] \
    + [(f"RewardItem{i}", f"RewardItem{i}", "n") for i in range(1, 5)] + [(f"RewardAmount{i}", f"RewardAmount{i}", "n") for i in range(1, 5)] \
    + [(f"RewardChoiceItemId{i}", f"RewardChoiceItemID{i}", "n") for i in range(1, 7)] + [(f"RewardChoiceItemCount{i}", f"RewardChoiceItemQuantity{i}", "n") for i in range(1, 7)] \
    + [(f"RewardFactionId{i}", f"RewardFactionID{i}", "n") for i in range(1, 6)] + [(f"RewardFactionValueId{i}", f"RewardFactionValue{i}", "n") for i in range(1, 6)] \
    + [(f"RequiredNpcOrGoCount{i}", f"RequiredNpcOrGoCount{i}", "n") for i in range(1, 5)] + [(f"RequiredSourceItemId{i}", f"ItemDrop{i}", "n") for i in range(1, 5)] \
    + [(f"RequiredItemId{i}", f"RequiredItemId{i}", "n") for i in range(1, 7)] + [(f"RequiredItemCount{i}", f"RequiredItemCount{i}", "n") for i in range(1, 7)] \
    + [(f"ObjectiveText{i}", f"ObjectiveText{i}", "t") for i in range(1, 5)]


def txt(v):
    v = (v or '').replace(BS + 'n', chr(10)).replace(chr(13), '')
    v = re.sub(r'\$[bB]', ' ', v)
    v = re.sub(r'\$([A-Za-z])', lambda m: '$' + m.group(1).lower(), v)
    v = v.replace('’', "'").replace('‘', "'").replace('“', '"').replace('”', '"').replace('…', '...')
    return re.sub(r'\s+', ' ', v).strip()


KEEP = {('18030', 'ZoneOrSort'): 'kept -542: CoA fix of the live label bug (client Quest.dbc -540 shows "Felwood"); scenario quest-callboard-plague-pests-sort-9994'}


def pta_obj(q, cf):
    return diffq[q].startswith('Q6 path') and (cf.startswith('RequiredNpcOrGo') or cf.startswith('ObjectiveText'))


ITEMF = ('RewardItem', 'RewardChoiceItemId', 'RequiredItemId', 'SrcItemId', 'RequiredSourceItemId')
out = []
done = []
skipped = []
for q in sorted(diffq, key=int):
    c = QC[q]
    d = qt[q]
    sets = []
    band = diffq[q]
    for cf, df, k in QF:
        a, bv = (txt(c.get(cf)), txt(d.get(df))) if k == 't' else (n(c.get(cf)), n(d.get(df)))
        if a == bv:
            continue
        if (q, cf) in KEEP:
            skipped.append((band, q, cf, df, KEEP[(q, cf)]))
            continue
        if pta_obj(q, cf):
            skipped.append((band, q, cf, df, 'Path to Ascension objective: the cached credit marker is in no creature cache; mod-path-to-ascension completes the quest by event'))
            continue
        if k == 't':
            raw = c.get(cf) or ''
            if raw.strip() in ('', '(NULL)'):
                skipped.append((band, q, cf, df, 'cache has no value: ours kept'))
                continue
            sets.append((df, "'" + esc(raw) + "'", cf, a[:60], bv[:60]))
        else:
            if cf == 'NextQuestInChain' and a != '0' and a not in qt and a not in RESTORED:
                skipped.append((band, q, cf, df, f'cache next quest {a} is not in our DB: kept {bv}'))
                continue
            if cf in ('RewSpellCast', 'RewSpell') and a != '0' and int(a) not in spells:
                skipped.append((band, q, cf, df, f'spell {a} is not in Spell.dbc: kept {bv}'))
                continue
            if cf.startswith(ITEMF) and 'Count' not in cf and a != '0' and a not in it:
                skipped.append((band, q, cf, df, f'item {a} is not in item_template: kept {bv}'))
                continue
            sets.append((df, a, cf, a, bv))
    cfl = int(n(c['Flags'])) & 0xFFFFFFFF
    if not (cfl & 0x01000000) and n(c['QuestLevel']) != n(d['QuestLevel']):
        sets.append(('QuestLevel', n(c['QuestLevel']), 'QuestLevel', n(c['QuestLevel']), n(d['QuestLevel'])))
    if (cfl & 0xFFFF) != (int(n(d['Flags'])) & 0xFFFF):
        sets.append(('Flags', f"((`Flags` & ~0xFFFF) | {cfl & 0xFFFF})", 'Flags', str(cfl & 0xFFFF), str(int(n(d['Flags'])) & 0xFFFF)))
    for i in range(1, 5):
        cv = int(n(c[f'RequiredNpcOrGo{i}'])) & 0xFFFFFFFF
        cv = -(cv & 0x7FFFFFFF) if cv & 0x80000000 else cv
        if str(cv) != n(d[f'RequiredNpcOrGo{i}']):
            if pta_obj(q, 'RequiredNpcOrGo'):
                skipped.append((band, q, f'RequiredNpcOrGo{i}', f'RequiredNpcOrGo{i}', 'Path to Ascension objective credit marker (no cache record): ours kept'))
                continue
            sets.append((f'RequiredNpcOrGo{i}', str(cv), f'RequiredNpcOrGo{i}', str(cv), n(d[f'RequiredNpcOrGo{i}'])))
    if n(d['RewardMoneyDifficulty']) == '0' and n(c['RewOrReqMoney']) != n(d['RewardMoney']):
        sets.append(('RewardMoney', n(c['RewOrReqMoney']), 'RewOrReqMoney', n(c['RewOrReqMoney']), n(d['RewardMoney'])))
    if not sets:
        continue
    out.append(f"-- {q} '{c['Title'][:80]}' ({band}): questcache row {c['_row']}")
    out.append("UPDATE `quest_template` SET " + ', '.join(f"`{s[0]}` = {s[1]}" for s in sets) + f" WHERE `ID` = {q};")
    for s in sets:
        done.append((band, q, 'differs', f"{s[2]}->{s[0]}", s[3], 'fixed', 'set from the cache (was ' + s[4] + ')', 'questcache.tsv.gz', str(c['_row'])))
hdr = """-- P19.Q4 + P19.Q5 + P19.Q6: quest_template fields of the Hero's Call Board (sorts -380/-381/-382/-383), dungeon-finder
-- reward, Path to Ascension (-379) and class/profession/holiday quests that differ from what live Bronzebeard sent.
-- Fixes refs/parity/P19-quests.tsv kind 'differs' rows of the quests named below (every field except
-- RewardFactionOverride*, batch Q7). Source: Bronzebeard client caches, mode warcraft-reborn
-- (ascension-data/cachedata/by-mode/warcraft-reborn/questcache.tsv.gz), cache row per quest. Text fields are verbatim
-- from the cache; a field the cache holds empty or "(NULL)" keeps our value; Flags: only the low 16 bits the client is
-- sent. Kept on purpose: 18030 QuestSortID -542 (CoA fix of the live "Felwood" label, scenario
-- quest-callboard-plague-pests-sort-9994) and the Path to Ascension objective credits (no cache holds those creatures;
-- mod-path-to-ascension completes these quests by event). Generated by refs/parity/tools/p19_q456_gen_fields.py.
-- Idempotent: UPDATEs by primary key to fixed values.
"""
open(W + 'sql_01_fields.sql', 'w').write(hdr + '\n'.join(out) + '\n')
json.dump({'done': done, 'skipped': skipped}, open(W + 'gen_fields.json', 'w'), indent=0)
print(len([o for o in out if o.startswith('UPDATE')]), 'updates', len(done), 'field rows', len(skipped), 'skipped')
for s in skipped:
    if 'Path to Ascension objective' not in s[4]:
        print('SKIP', s)
print('PtA objective skips', sum('Path to Ascension objective' in s[4] for s in skipped))
print(collections.Counter(x[3].split('->')[0].rstrip('0123456789') for x in done))
print(collections.Counter(x[0] for x in done))
