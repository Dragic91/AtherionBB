#!/usr/bin/env python3
"""Write refs/parity/P19-N16-done.tsv: the status of every P19.N1 (no_spawn_50yd) and P19.N6 (gossip/page text) row."""
import csv
import math
import re
import sys

R = '/mnt/e/Bronzebeard/repo/refs/parity'
SP = sys.argv[1]
spawns = list(csv.DictReader(open(SP, encoding='utf-8'), delimiter='\t'))
out = [['batch', 'id', 'kind', 'field', 'cache_value', 'status', 'fix', 'evidence_or_reason', 'source_file', 'source_row']]

EXPLAIN = {
    '161762': 'explained: summoned by SAI (Cain remains marker -9003731, On Heartfelt Prayer Hit) - a static spawn would duplicate it',
    '161763': 'explained: summoned by SAI (Cain remains marker -9003732)', '161764': 'explained: summoned by SAI (-9003733)',
    '161765': 'explained: summoned by SAI (-9003734)',
    '161782': 'explained: summoned by SAI (gameobject 2300512 On Opened, once per spawn, for the opener)',
    '161850': 'explained: summoned by SAI (Aquiline Totem object 2300527, linked)', '161851': 'explained: summoned by SAI (object 2300533)',
    '161852': 'explained: summoned by SAI (object 2300534)', '161854': 'explained: summoned by SAI (Enchanted Tiki Mask object 2300535, On Spell Hit)',
    '161855': 'explained: summoned by SAI (object 2300536)', '161856': 'explained: summoned by SAI (object 2300537)',
    '161810': 'explained: patrol - the waypoint path of an existing Grimtotem Patrol (90110680/90110690) passes within 4-36 yd',
    '161834': 'explained: patrol - its own waypoint path 90110050 passes within 49.3 yd',
    '30719': 'open: bb_world template 30719 is the WotLK "Spitzpatrick\'s Bomber" (level 80, faction 2070), not Questie\'s "Uneasy Citizen", and the creature cache has no 30719; needs the NPC identity first (N2/N5)',
    '1519': 'kept: the 2026-08-29 live stream shows Deathguard Simmer in Brill (rev_20261028_99, scenario brill-beginner-book-and-simmer); the single Questie point is the earlier Deathknell-road post',
    '6780': 'open: the single Questie point (Teldrassil 54.58,84.52 -> 8962,1035) has no creature or object within 100 yd and no client QuestSuperTrack node; the stock Dolanaar spawn is kept until a second source confirms a move',
    '162877': 'kept: the client QuestSuperTrack node 8787 of quest 1660074 marks the queen at her current den spawn 9007402 (scenario termites-in-teldrassil-objective-markers-6914); the Questie point is 65 yd off',
}
with open(f'{R}/P19-creatures.tsv', encoding='utf-8', newline='') as fh:
    for r in csv.DictReader(fh, delimiter='\t', quoting=csv.QUOTE_NONE):
        if r['kind'] != 'no_spawn_50yd':
            continue
        m = re.match(r'map (\d+) \((-?[\d.]+),(-?[\d.]+)\)', r['cache_value'])
        mp, x, y = int(m.group(1)), float(m.group(2)), float(m.group(3))
        best = min(((math.hypot(float(s['x']) - x, float(s['y']) - y), s) for s in spawns if s['entry'] == r['id'] and int(s['map']) == mp),
                   default=(None, None), key=lambda t: t[0] if t[0] is not None else 1e9)
        if best[1] is not None and best[0] <= 50:
            s = best[1]
            status, fix = 'fixed', f"creature guid {s['guid']} at ({s['x']}, {s['y']}, {s['z']}), {best[0]:.1f} yd"
            why = s['source']
        else:
            status = EXPLAIN[r['id']].split(':')[0]
            fix, why = '', EXPLAIN[r['id']]
        out.append(['N1', r['id'], r['kind'], r['field'], r['cache_value'], status, fix, why, r['source_file'], r['source_row']])

CPP = {'22': 'wired in code: mod-spellbook spellbook.cpp BEGINNERS_TEXT = 22 (the Beginner\'s Book 75118 gossip page)',
       '19108': 'wired in code: mod-spellbook spellbook.cpp BOOK_TEXT = 19108 (the other class-training books)',
       '30520': 'wired in code: mod-destiny-weaver destiny_weaver.cpp GOSSIP_TEXT_GREETING = 30520'}
STOCK = {1874, 2288, 2693, 2694, 2695, 2696, 2714, 2715, 2716, 2717, 2718, 2719, 2720, 2721, 2722, 2723, 2724, 2846, 2847, 3093, 3591, 3592,
         3594, 7238, 7274, 7294, 7295, 7717, 7723, 7724, 8787, 8878, 8887, 10044, 10299, 11127, 11473, 14527, 50000, 16777215}
with open(f'{R}/P19-gossip-pagetext.tsv', encoding='utf-8', newline='') as fh:
    for r in csv.DictReader(fh, delimiter='\t', quoting=csv.QUOTE_NONE):
        k, f, i = r['kind'], r['field'], r['id']
        if f == 'page_text' or f.startswith('page_text') or f == 'NextPageID':
            sql = 'rev_20261116_19_bb_p19_n6_03_page_text_restore.sql'
            if i == '20030':
                st, why = 'restored-open', 'page restored; its Memorial Plaque gameobject 255078 (type 9, Data0 20030 in the gameobject cache) has no template in bb_world (batch G1)'
            elif i in ('7020', '7021', '7022', '7023', '7024', '7025'):
                st, why = 'fixed', 'Blighthollow Guard Logbook item 650200 already has PageText 7020; the chain 7020-7025 now resolves'
            else:
                st, why = 'fixed', 'Rune-Inscribed Parchment item 9568 PageText 2461'
        elif k == 'missing':
            sql = 'rev_20261116_19_bb_p19_n6_01_npc_text_restore.sql'
            st, why = 'restored-open', 'npc_text restored from the cache; no gossip_menu, script or cache names the NPC that showed it, so it is not attached'
        elif k == 'differs':
            sql = 'rev_20261116_19_bb_p19_n6_02_npc_text_live_wording.sql'
            st, why = 'fixed', 'slot rewritten from the cache (BroadcastTextID 0 where broadcast_text gave the old wording)'
        else:
            sql = ''
            if i in CPP:
                st, why = 'explained', CPP[i]
            elif int(i) in STOCK:
                st, why = 'open', 'stock ACDB npc_text that no stock gossip_menu row uses either; no Bronzebeard source names its NPC'
            else:
                st, why = 'open', 'no gossip_menu, script or cache names its NPC (not attached by guess)'
        out.append(['N6', i, k, f, r['cache_value'], st, sql, why, r['source_file'], r['source_row']])

with open(f'{R}/P19-N16-done.tsv', 'w', encoding='utf-8', newline='') as fh:
    w = csv.writer(fh, delimiter='\t', lineterminator='\n', quoting=csv.QUOTE_NONE, escapechar='\\')
    w.writerows(out)
import collections
print(collections.Counter((r[0], r[5]) for r in out[1:]))
