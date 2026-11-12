"""P19.Q2/Q3 field fixes: every differing quest_template field (except reputation overrides, batch Q7) of the in-band
zone quests, rewritten from the Bronzebeard quest cache. SELECT-only inputs (export TSVs + cache)."""
import sys; sys.path.insert(0, "/mnt/e/Bronzebeard/repo/refs/parity/tools")
from p19_q23_common import *
sel=json.load(open('/home/bronzebeard/p19q23/sel.json'))
QC=qcache()
qt={r['ID']:r for r in rd('quest_template')}
QF = [("Method","QuestType","n"),("MinLevel","MinLevel","n"),("ZoneOrSort","QuestSortID","n"),("Type","QuestInfoID","n"),
 ("SuggestedPlayers","SuggestedGroupNum","n"),("RepObjectiveFaction","RequiredFactionId1","n"),("RepObjectiveValue","RequiredFactionValue1","n"),
 ("RepObjectiveFaction2","RequiredFactionId2","n"),("RepObjectiveValue2","RequiredFactionValue2","n"),("NextQuestInChain","RewardNextQuest","n"),
 ("RewXPId","RewardXPDifficulty","n"),("RewSpell","RewardDisplaySpell","n"),("RewSpellCast","RewardSpell","n"),("RewHonor","RewardHonor","n"),
 ("SrcItemId","StartItem","n"),("RewTitleId","RewardTitle","n"),("RequiredPlayerKills","RequiredPlayerKills","n"),("RewTalents","RewardTalents","n"),
 ("RewArenaPoints","RewardArenaPoints","n"),("PointMapId","POIContinent","n"),("PointOpt","POIPriority","n"),
 ("Title","LogTitle","t"),("Objectives","LogDescription","t"),("Details","QuestDescription","t"),("EndText","AreaDescription","t"),("CompletedText","QuestCompletionLog","t")] \
 + [(f"RewardItem{i}",f"RewardItem{i}","n") for i in range(1,5)]+[(f"RewardAmount{i}",f"RewardAmount{i}","n") for i in range(1,5)] \
 + [(f"RewardChoiceItemId{i}",f"RewardChoiceItemID{i}","n") for i in range(1,7)]+[(f"RewardChoiceItemCount{i}",f"RewardChoiceItemQuantity{i}","n") for i in range(1,7)] \
 + [(f"RewardFactionId{i}",f"RewardFactionID{i}","n") for i in range(1,6)]+[(f"RewardFactionValueId{i}",f"RewardFactionValue{i}","n") for i in range(1,6)] \
 + [(f"RequiredNpcOrGoCount{i}",f"RequiredNpcOrGoCount{i}","n") for i in range(1,5)]+[(f"RequiredSourceItemId{i}",f"ItemDrop{i}","n") for i in range(1,5)] \
 + [(f"RequiredItemId{i}",f"RequiredItemId{i}","n") for i in range(1,7)]+[(f"RequiredItemCount{i}",f"RequiredItemCount{i}","n") for i in range(1,7)] \
 + [(f"ObjectiveText{i}",f"ObjectiveText{i}","t") for i in range(1,5)]
def txt(v):
    v=(v or '').replace(chr(92)+'n',chr(10)).replace(chr(13),'')
    v=re.sub(r'\$[bB]',' ',v); v=re.sub(r'\$([A-Za-z])',lambda m:'$'+m.group(1).lower(),v)
    v=v.replace('\u2019',"'").replace('\u2018',"'").replace('\u201c','"').replace('\u201d','"').replace('\u2026','...')
    return re.sub(r'\s+',' ',v).strip()
BS=chr(92)
def esc(s): return s.replace(BS,BS+BS).replace("'",BS+"'")
out=[]; done=[]; skipped=[]
for q in sorted(sel,key=int):
    if sel[q]['status']=='missing': continue
    c=QC[q]; d=qt[q]; sets=[]
    for cf,df,k in QF:
        a,b=(txt(c.get(cf)),txt(d.get(df))) if k=='t' else (n(c.get(cf)),n(d.get(df)))
        if a==b: continue
        if k=='t':
            raw=c.get(cf) or ''
            if raw.strip() in ('','(NULL)'):
                skipped.append((q,cf,df,'cache has no value ('+(raw.strip() or 'empty')+'): ours kept')); continue
            if BS in raw: print('BACKSLASH',q,cf,raw[:80])
            sets.append((df,"'"+esc(raw)+"'",cf,a[:50],b[:50]))
        else:
            if cf=='NextQuestInChain' and a!='0' and a not in qt:
                skipped.append((q,cf,df,f'cache next quest {a} is in neither our DB nor the cache: kept {b}')); continue
            sets.append((df,a,cf,a,b))
    cfl=int(n(c['Flags']))&0xFFFFFFFF
    if not (cfl & 0x01000000) and n(c['QuestLevel'])!=n(d['QuestLevel']):
        sets.append(('QuestLevel',n(c['QuestLevel']),'QuestLevel',n(c['QuestLevel']),n(d['QuestLevel'])))
    if (cfl&0xFFFF)!=(int(n(d['Flags']))&0xFFFF):
        sets.append(('Flags',f"((`Flags` & ~0xFFFF) | {cfl&0xFFFF})",'Flags',str(cfl&0xFFFF),str(int(n(d['Flags']))&0xFFFF)))
    for i in range(1,5):
        cv=int(n(c[f'RequiredNpcOrGo{i}']))&0xFFFFFFFF; cv=-(cv&0x7FFFFFFF) if cv&0x80000000 else cv
        if str(cv)!=n(d[f'RequiredNpcOrGo{i}']): sets.append((f'RequiredNpcOrGo{i}',str(cv),f'RequiredNpcOrGo{i}',str(cv),n(d[f'RequiredNpcOrGo{i}'])))
    if n(d['RewardMoneyDifficulty'])=='0' and n(c['RewOrReqMoney'])!=n(d['RewardMoney']):
        sets.append(('RewardMoney',n(c['RewOrReqMoney']),'RewOrReqMoney',n(c['RewOrReqMoney']),n(d['RewardMoney'])))
    if not sets: continue
    out.append(f"-- quest {q} '{c['Title']}' ({sel[q]['band']}): questcache row {c['_row']}")
    guard=' AND '.join(f"NOT (`{s[0]}` <=> {s[1]})" if not s[1].startswith('((') else "1=1" for s in sets[:1])
    out.append(f"UPDATE `quest_template` SET "+', '.join(f"`{s[0]}`={s[1]}" for s in sets)+f" WHERE `ID`={q};")
    for s in sets: done.append((sel[q]['band'],q,'differs',f"{s[2]}->{s[0]}",s[3],'fixed',f"set from cache",'questcache.tsv.gz',str(c['_row'])))
hdr="""-- P19.Q2 + P19.Q3 (zone quests level 21-60): quest_template fields that differ from what live Bronzebeard sent.
-- Source: Bronzebeard client caches, mode warcraft-reborn (ascension-data/cachedata/by-mode/warcraft-reborn/questcache.tsv.gz);
-- the cache row is given per quest. Fixes refs/parity/P19-quests.tsv kind 'differs' rows of the quests named below
-- (every field except RewardFactionOverride*, which is batch Q7). Text fields are taken verbatim from the cache; a field
-- the cache holds empty or as "(NULL)" keeps our value. Flags: only the low 16 bits the client is sent are changed.
-- Generated by refs/parity/tools/p19_q23_gen.py. Idempotent: plain UPDATEs by primary key to fixed values.
"""
open('/home/bronzebeard/p19q23/sql_01.sql','w').write(hdr+'\n'.join(out)+'\n')
json.dump({'done':done,'skipped':skipped},open('/home/bronzebeard/p19q23/gen1_done.json','w'))
print(len([o for o in out if o.startswith('UPDATE')]),'updates',len(done),'field rows',len(skipped),'skipped'); print(skipped)
c2=collections.Counter(x[3] .split('->')[0].rstrip('0123456789') for x in done); print(c2)
