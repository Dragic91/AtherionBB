"""Shared: build a quest_template INSERT from a Bronzebeard quest-cache row (every column the cache carries)."""
import sys
sys.path.insert(0, '/mnt/e/Bronzebeard/repo/refs/parity/tools')
from p19_q456_common import *

QT_COLS = cols('quest_template')
MAP = {'Method': 'QuestType', 'QuestLevel': 'QuestLevel', 'MinLevel': 'MinLevel', 'ZoneOrSort': 'QuestSortID', 'Type': 'QuestInfoID',
       'SuggestedPlayers': 'SuggestedGroupNum', 'RepObjectiveFaction': 'RequiredFactionId1', 'RepObjectiveValue': 'RequiredFactionValue1',
       'RepObjectiveFaction2': 'RequiredFactionId2', 'RepObjectiveValue2': 'RequiredFactionValue2', 'NextQuestInChain': 'RewardNextQuest',
       'RewXPId': 'RewardXPDifficulty', 'RewOrReqMoney': 'RewardMoney', 'RewSpell': 'RewardDisplaySpell', 'RewSpellCast': 'RewardSpell',
       'RewHonor': 'RewardHonor', 'RewHonorMultiplier': 'RewardKillHonor', 'SrcItemId': 'StartItem', 'Flags': 'Flags',
       'RequiredPlayerKills': 'RequiredPlayerKills', 'RewTitleId': 'RewardTitle', 'RewTalents': 'RewardTalents', 'RewArenaPoints': 'RewardArenaPoints',
       'PointMapId': 'POIContinent', 'PointX': 'POIx', 'PointY': 'POIy', 'PointOpt': 'POIPriority',
       'Title': 'LogTitle', 'Objectives': 'LogDescription', 'Details': 'QuestDescription', 'EndText': 'AreaDescription', 'CompletedText': 'QuestCompletionLog'}
for i in range(1, 5):
    MAP.update({f'RewardItem{i}': f'RewardItem{i}', f'RewardAmount{i}': f'RewardAmount{i}', f'RequiredNpcOrGo{i}': f'RequiredNpcOrGo{i}',
                f'RequiredNpcOrGoCount{i}': f'RequiredNpcOrGoCount{i}', f'RequiredSourceItemId{i}': f'ItemDrop{i}',
                f'RequiredSourceItemCount{i}': f'ItemDropQuantity{i}', f'ObjectiveText{i}': f'ObjectiveText{i}'})
for i in range(1, 7):
    MAP.update({f'RewardChoiceItemId{i}': f'RewardChoiceItemID{i}', f'RewardChoiceItemCount{i}': f'RewardChoiceItemQuantity{i}',
                f'RequiredItemId{i}': f'RequiredItemId{i}', f'RequiredItemCount{i}': f'RequiredItemCount{i}'})
for i in range(1, 6):
    MAP.update({f'RewardFactionId{i}': f'RewardFactionID{i}', f'RewardFactionValueId{i}': f'RewardFactionValue{i}',
                f'RewardFactionValueIdOverride{i}': f'RewardFactionOverride{i}'})
TEXT = {'LogTitle', 'LogDescription', 'QuestDescription', 'AreaDescription', 'QuestCompletionLog', 'ObjectiveText1', 'ObjectiveText2', 'ObjectiveText3', 'ObjectiveText4'}


def insert(c, qid, races='0', nextq_ok=lambda q: True):
    """Return (sql lines, notes). Columns the cache does not carry are 0 / ''."""
    vals = {col: '0' for col in QT_COLS}
    notes = []
    for col in TEXT:
        vals[col] = "''"
    vals['ID'] = qid
    for cf, df in MAP.items():
        if df not in vals:
            continue
        v = c.get(cf, '')
        if df in TEXT:
            vals[df] = "'" + esc(v if v.strip() != '(NULL)' else '') + "'"
        elif cf.startswith('RequiredNpcOrGo') and 'Count' not in cf:
            cv = int(n(v)) & 0xFFFFFFFF
            vals[df] = str(-(cv & 0x7FFFFFFF) if cv & 0x80000000 else cv)
        elif cf == 'Flags':
            vals[df] = str(int(n(v)) & 0xFFFFFFFF & ~0x01000000)
        else:
            vals[df] = n(v)
    vals['AllowableRaces'] = races
    if vals['RewardNextQuest'] != '0' and not nextq_ok(vals['RewardNextQuest']):
        notes.append(f"cached NextQuestInChain {vals['RewardNextQuest']} is not in our DB: 0")
        vals['RewardNextQuest'] = '0'
    if 'VerifiedBuild' in vals:
        vals['VerifiedBuild'] = '0'
    return ["DELETE FROM `quest_template` WHERE `ID` = %s;" % qid,
            "INSERT INTO `quest_template` (" + ', '.join(f'`{x}`' for x in QT_COLS) + ") VALUES (" + ', '.join(vals[x] for x in QT_COLS) + ");"], notes
