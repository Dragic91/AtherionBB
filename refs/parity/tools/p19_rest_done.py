#!/usr/bin/env python3
"""P19-REST: close the open rows of the deployed P19 done TSVs (refs/parity/P19-{q01,Q23,q456,N16,G13,G2P1,ONY}-done.tsv).

Every open / restored-open / "not in any Bronzebeard cache" row gets a final status, prefixed "P19-REST 2026-11-14:":
  fixed                  restored by rev_20261124_10_bb_p19_rest_* (source in the reason)
  fixed (INFERRED)       restored with a value the sources imply but do not state (reason says how)
  fixed (P19-<batch>)    a later batch fixed it; the rest batch proved it in the current DB
  fixed (waits P19-N5r)  quest restored; its giver/board rows are written once the P19-N5r creature exists
  explained              not a gap (reason)
  kept (owner)           owner-confirmed default (docs/OWNER-DECISIONS.md row named)
  no source              no source anywhere gives the missing value; the reason names what is missing and where it was
                         looked for (Bronzebeard caches, Questie-X, db.exil.es export, stock ACDB, client DBCs, code)
Checked secondary sources (as the reasons say): db.exil.es export tables creature, creature_spawn, creature_quest_starts/ends,
quest_startend, quest_objective_hotspot, gameobject, gameobject_spawn (0 rows), creature/gameobject/item/reference/
pickpocket/skinning loot, npc_vendor, items; pfQuest-ascension units; ascension-data lua harvest (gossips).
Usage: p19_rest_done.py   (rewrites the TSVs in place; idempotent: rows already carrying P19-REST are left alone)
"""
import os
import sys

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
TAG = 'P19-REST 2026-11-14: '
SQL1 = 'rev_20261124_10_bb_p19_rest_01_quests.sql'
SQL2 = 'rev_20261124_10_bb_p19_rest_02_objects.sql'
SQL3 = 'rev_20261124_10_bb_p19_rest_03_after_n5r.sql'
NOSP = 'no position in any source (no creature_spawn row in the db.exil.es export, no client QuestSuperTrack node, no Questie point)'
MODEL = 'cached display {d} is not in the client CreatureDisplayInfo.dbc, so P19-N5i/N5r give it no spawn (an invisible NPC)'
NOITEM = 'objective item {i} has no loot/vendor/container source in our DB, in stock ACDB or in the db.exil.es loot tables'
ONY = 'P19-ONY (rev_20261119_20_bb_p19_ony_01..04): giver and ender are in the current DB (Q23 had them open while the event was missing)'

# ---------------------------------------------------------------- q01
Q01 = {
    '254006': ('no source', 'objective item 254003 comes only from GO 254000 Ectoplasm Cannister (gameobjectcache row 8608; db.exil.es has the '
               'template, type 3 display 334); no source has a position: db.exil.es gameobject_spawn is empty, no quest_objective_hotspot '
               'row, no Questie object point'),
    '254007': ('no source', 'target Nylrisa 254007 ("Intelligent Automated Security Guardian", display 31664) exists only in the db.exil.es '
               'creature table (not in any Bronzebeard cache, so outside P19-N5r) with no creature_spawn row; her drop 254004 has no loot row '
               'there either'),
    '254044': ('no source', 'ender Brother Bran ("Brewin\' Brothers Co") exists only as db.exil.es creature 991487 (display 811488, not in the '
               'Bronzebeard caches) with no spawn; the giver Vidra Hearthstove 1963 is ours'),
    '254065': ('no source', 'Lilly\'s Device 254962 gets a P19-N5r template but ' + NOSP + '; ' + NOITEM.format(i='354656/354657/354658')),
    '254066': ('no source', 'target 254961 is in no cache, Questie file or db.exil.es table; giver as 254065'),
    '255025': ('no source', 'giver Jannik Auron 255284: ' + MODEL.format(d=255284) + '; ' + NOITEM.format(i='355077')),
    '255026': ('no source', 'Archmage Henricus 255285: ' + MODEL.format(d=255285) + '; ' + NOITEM.format(i='355078')),
    '255077': ('no source', 'target 255364 is in no cache and no db.exil.es table; Pure Shard of Arvekor 355117 is a db.exil.es item with no '
               'loot source (giver Arvekor 255160 was added by P19-N5i)'),
    '255147': ('no source', 'giver Jenna Bates 360121: ' + MODEL.format(d=360121) + ' (objectives Ravenclaw 1865/1866 are spawned)'),
    '255148': ('no source', 'Father Dayton 360117 and the spirits 255540/255541: ' + MODEL.format(d='360117/255540/255541')),
    '500000': ('no source', 'Grumpus 499455 gets a P19-N5r template but ' + NOSP + ' (Winter Veil event creature)'),
    '500008': ('no source', 'ender Eldrin Tidecaller 749267: ' + MODEL.format(d=765134)),
    '500009': ('no source', 'ender Eldrin Tidecaller 749267: ' + MODEL.format(d=765134)),
    '777200': ('no source', 'QuestSortID 11211 is the test-map label; the Arena Roster 777202 has no source and no giver is named or cached '
               '(no quest_startend row in db.exil.es)'),
    '982259': ('no source', 'NEW: the start item Lost Fishing Rod 5055566 drops 100% from Defias Fisherman 35913 (db.exil.es creature_loot), '
               'and the ender is Everard Handor 776783 ("E. H.", spawned); but 35913 has ' + NOSP + ' and its display 700004 is not in the '
               'client (P19-N5r: no spawn), so the rod cannot drop'),
    '999931': ('no source', 'ender Archivist Selnor 776790 is ours, but the Bloodstained Report 999921 is in no loot table (ours, stock, '
               'db.exil.es) and not even a db.exil.es item'),
    '999934': ('no source', 'as 999931: the Crumpled Report 999924 has no source anywhere'),
    '162815': ('no source', 'Cedric 162815: ' + MODEL.format(d=652359) + '; Questie\'s "Aldia" at that id is our Aldia 3608 elsewhere'),
}

# ---------------------------------------------------------------- Q23 (by id; the row kind picks the variant)
Q23 = {
    '1347': ('no source', 'giver Sarisa Evermorne 312514: ' + MODEL.format(d=174590) + '; ' + NOITEM.format(i=509)),
    '1354': ('no source', 'giver Cleric Abigail 312414: ' + MODEL.format(d=319584) + '; ' + NOITEM.format(i=510)),
    '9165': ('no source', 'NEW: db.exil.es has Guard Didier 16226\'s spawn (guid 84742, map 0 2305.29,-5286.12,82.02, Light\'s Hope), but the '
             'objective Field Marshal Chambers 16254 has ' + NOSP + '; the giver is not spawned alone (the quest could not be finished)'),
    '11159': ('no source', 'Stonemaul Spirit 23786 is summoned only by spell 42421, which nothing casts (ours, stock ACDB, core scripts); '
              'no Bronzebeard source describes the totem mechanic'),
    '11222': ('fixed (INFERRED)', 'giver Lady Jaina Proudmoore 4968, ender King Varian Wrynn 29611: PrevQuestID 11142 is hers, the cached '
              'Details speak as her, the cached Objectives "Speak to King Varian Wrynn in Stormwind Keep"; ' + SQL1 +
              '; bb-P19-REST-restored-quests-in-game'),
    '11223': ('fixed (INFERRED)', 'giver King Varian Wrynn 29611 (cached NextQuestInChain of 11222), ender Lady Jaina Proudmoore 4968 (cached '
              'Objectives); ' + SQL1 + '; bb-P19-REST-restored-quests-in-game'),
    '14500': ('no source', 'the enders are treasure objects at the client turn-in nodes (map 0 -7602,-800 / map 1 179,3039 / 7707,-4876): no '
              'type-2 object of the gameobject cache or db.exil.es fits, none has a position'),
    '14501': ('no source', 'as 14500'),
    '14503': ('no source', 'as 14500; ' + NOITEM.format(i=101511)),
    '17013': ('no source', 'start item Defias Trade Agreement 157021 has no loot, vendor or spell source in ours, stock or db.exil.es'),
    '77741': ('no source', 'Cuergo\'s Treasure Key 1703119 has no source anywhere (not even a db.exil.es item); the ender object 100038 '
              'Bloodsail Captain\'s Locked Treasure is ours'),
    '100500': ('fixed', 'quest from the cache, giver/ender Dirge Quikcleave 8125; Ghost Dust 100584 drops 50% from 7068-7072/7075 (db.exil.es '
               'creature_loot, SECONDARY; the cached text names the Purgation Isle ghosts); ' + SQL1 + '; bb-P19-REST-*'),
    '100501': ('fixed', 'as 100500; Large Hydra Scale 100585 80% from Strashaz Hydra 4374 (db.exil.es; text: Alcaz Isle hydras)'),
    '100503': ('fixed', 'as 100500; Shard of Nevermelting Ice 100586 50% from Frostmaul Giant/Preserver 7428/7429 (db.exil.es; text: the '
               'giants of Frostwhisper Gorge)'),
    '254048': ('no source', 'Kwexle Niftcoil 65315 comes with P19-N5r, but Fizzlebnub is in no cache, Questie or db.exil.es table'),
    '254049': ('fixed (waits P19-N5r)', 'quest from the cache (' + SQL3 + '); giver/ender rows to Kwexle Niftcoil 65315 are written once his '
               'P19-N5r template exists (P19-N5r spawns him at the client turn-in marker); objective Venture Co. Mechanic 1097 is spawned'),
    '254050': ('no source', 'objective Overseer Shockzip 449336 gets a P19-N5r template but ' + NOSP),
    '254052': ('no source', 'giver Tibbi Fizzcrank 749263: ' + MODEL.format(d=765123) + '; Lost Scorpid Terror 254997: ' + NOSP),
    '254072': ('no source', 'giver Cerius Stagheart 254979: ' + MODEL.format(d=119852)),
    '254073': ('no source', 'giver Cerius Stagheart 254979: ' + MODEL.format(d=119852) + '; target 254984 is in no source'),
    '254074': ('no source', 'Krazzle Sparkplug 764586 comes with P19-N5r, but ' + NOITEM.format(i=354662)),
    '254076': ('no source', 'giver Dorin Embergrip 991508: ' + MODEL.format(d=991508)),
    '254077': ('no source', 'giver Dorin Embergrip 991508: ' + MODEL.format(d=991508) + '; the rams 254992-254994 and the Ram Wrangling '
               'Rope 354663 have no source'),
    '254078': ('no source', 'giver Brammuk Earthhoof 991592: ' + MODEL.format(d=521749) + '; ' + NOITEM.format(i=354664)),
    '254079': ('no source', 'giver Sentinel Fadrieth Moonblade 254996: ' + MODEL.format(d=254996) + '; Stormscale Plans 354314 drop 100% '
               'from 254995 in db.exil.es, a creature in no Bronzebeard cache and without a spawn'),
    '254080': ('no source', 'giver 254996: ' + MODEL.format(d=254996) + '; Stormscale Protector/Summoner 764566/764567: ' + NOSP),
    '254081': ('no source', 'giver 254996: ' + MODEL.format(d=254996)),
    '254082': ('no source', 'the ender object at Lyonel\'s Camp has no identity in the gameobject cache or db.exil.es (no "Lyonel" object)'),
    '254083': ('no source', 'chain after 254082; ' + NOITEM.format(i=354315)),
    '254085': ('no source', 'giver Brammuk Earthhoof 991592: ' + MODEL.format(d=521749)),
    '254104': ('no source', 'giver Dyani is in no cache, Questie file or db.exil.es table; ' + NOITEM.format(i='487292-487295')),
    '254105': ('no source', 'Dyani as 254104; objective 131175 is in no source'),
    '255022': ('no source', 'giver Soslenu Irontusks 255296: ' + MODEL.format(d=255296) + '; Theramore Soldier/Mender 255230/255231: ' + NOSP),
    '255023': ('no source', 'giver Hausisse Irontusks 255297: ' + MODEL.format(d=255297) + '; Captain Farran 255233 likewise'),
    '255027': ('no source', 'Kwexle comes with P19-N5r, but Venture Co. Communications 355081 (a db.exil.es item) has no loot source anywhere'),
    '255035': ('fixed (INFERRED)', 'quest from the cache; giver Zebel Shplit 449390 (the cached Details speaker owns the port\'s boats and '
               'calls Snazzy "my southern operative"; Objectives "Find Zebel\'s southernmost operative"; he ends the chain\'s 255037), ender '
               'Snazzy Boomsprocket 749258 (turn-in node); ' + SQL1 + '; bb-P19-REST-restored-quests-in-game'),
    '255109': ('no source', 'Farmer Sal is in no cache, Questie file or db.exil.es table'),
    '255110': ('no source', 'as 255109'),
    '255122': ('no source', 'giver Rak\'til 312517: ' + MODEL.format(d=174591) + '; ' + NOITEM.format(i=355203)),
    '255123': ('no source', 'giver Farlang Woodmarg 312506: ' + MODEL.format(d=312506) + '; ' + NOITEM.format(i=355214)),
    '255124': ('no source', 'giver Surgeon Batharis 312505: ' + MODEL.format(d=312505) + '; Glutton 255496: ' + NOSP),
    '255126': ('no source', 'giver Shadowmage Greenfield 312443: ' + MODEL.format(d=919582)),
    '500007': ('no source', 'Elder Thunderhoof 764578 comes with P19-N5r, but the escort target Baby Thunderhead 764666 is in no source and '
               'the Leash 661322 has no script'),
    '550001': ('no source', 'giver Crusader Spengler 254802: ' + MODEL.format(d=800182)),
    '661104': ('no source', 'Rizz Geargrinder 611005: no QuestSuperTrack row and ' + NOSP + '; Race Finish Dummy 840178 + vehicle race: no '
               'template or script anywhere'),
    '774286': ('no source', 'its 4 targets come with P19-N5r (db.exil.es spawns), but no source names the giver/ender (no CompletedText, '
               'no turn-in node, no quest_startend row)'),
    '774287': ('no source', 'Zivarstria 254884: ' + NOSP + '; giver unknown as 774286'),
    '775155': ('no source', 'Fleetwind Hoofrunner 764717: ' + NOSP + '; giver unknown (no turn-in node)'),
    '1903519': ('no source', 'objective 13513 (mystic reforge credit) is in no cache, db.exil.es table or code; giver Sylran 903519 was '
                'added by P19-N5i'),
}
Q23_ONY = {'4185', '4186', '4223', '4224', '4241', '4242', '4282', '4322', '6402', '6403', '6501'}
KORRAK = ('no source', 'still disabled ("Deprecated quest"): Korrak the Bloodrager 12159 and his WotLK copy 30023 (KillCredit1 12159) '
          'have no spawn in ours, stock ACDB or db.exil.es, and BattlegroundAV does not summon either; enabling it would offer a target '
          'nobody can reach')

# ---------------------------------------------------------------- q456
Q456_BOARD_NAMED = ('no source', 'objective creature {c}: a db.exil.es / cache identity (template via P19-N5r) but ' + NOSP +
                    '; restoring the bounty would offer a target nobody can reach')
Q456_MARKER = ('no source', 'objective {c} is a kill-credit marker in no cache and no db.exil.es table; no code grants it')
Q456 = {
    '18057': ('fixed (waits P19-N5r)', 'quest from the cache (' + SQL3 + '); board starters/enders and rotation zone 28 are written once '
              'P19-N5r\'s Kethrevon the Dark 354053 exists (spawned at db.exil.es guid 10002167, Western Plaguelands)'),
    '18113': ('fixed (waits P19-N5r)', 'quest from the cache (' + SQL3 + '); board rows + rotation zone 1377 once P19-N5r\'s The Speaker '
              'Kuuran 354062 exists (db.exil.es guid 10002168, Silithus). NOTE for P19-N5r: its decision gives him faction 35 (friendly '
              'to all), which would make the bounty target unattackable'),
    '1005300': ('no source', 'Atal\'zul, the Soulreaver 7529 is ours but has ' + NOSP),
    '1006500': ('no source', 'The Will of Soggoth 454003: ' + NOSP),
    '81341': ('explained', 'N/A-BB: Mythic+ dungeon diving (no Mythic+ on Bronzebeard, mod-hero-call-board README; credit marker 80878 absent '
              'from every source)'),
    '100079': ('explained', 'N/A-BB: Lead a Mythic+ (as 81341; credit marker 101002 absent)'),
    '28476': ('no source', 'giver Brink Spannercrank 46334 (named in the cached Objectives): ' + MODEL.format(d=996341) + '; ender Watcher '
              'Dodds 888 is ours'),
    '28608': ('no source', 'giver/ender Gert Leathersunder 46622: ' + MODEL.format(d=996342)),
    '28658': ('no source', 'giver Achak Emberdream 46952: ' + MODEL.format(d=996346) + '; ender Harant Ironbrace 3080 is ours'),
    '1903543': ('no source', 'Path to Ascension quest the module does not track and no source credits (cached rewards only)'),
    '865006': ('no source', 'no objective; War Games has no completion credit in code or data and no board side is cached'),
}
for q in ('1100031', '1100032', '1100033', '1100034', '1100035', '1100037', '1100038', '1100039', '1100041', '1100042', '1100043',
          '1100044', '1100045', '1100047', '1100048', '1100049', '1100051', '1100052', '1100053', '1100054', '1100057', '1100058'):
    Q456[q] = ('no source', 'no giver or ender in the cache text, QuestSuperTrack.dbc, Questie, db.exil.es quest_startend or code')
NAMED = {'17929': 325310, '17930': 354029, '18011': 354035, '18016': 354033, '18021': 354036, '18033': 354042, '18038': 354045,
         '18043': 354046, '18052': 354051, '18062': 354056, '18067': 354067, '18077': 354070, '18082': 354061, '18087': 354058,
         '18098': 354026, '18103': 354066, '18108': 354057, '18114': 354049}
MARK = {'18005': 354030, '18035': '305293/254312', '18041': 1432589, '18060': 1432582, '18072': 354069, '18075': 325311, '18085': 305295,
        '100081': 92701, '865000': 890002, '865003': 80418, '499999': 499999, '80999': 80124, '180133': 80133, '580178': 80178,
        '1903537': 80098, '1903559': 80098, '1903560': 80098}
for q, c in NAMED.items():
    Q456[q] = (Q456_BOARD_NAMED[0], Q456_BOARD_NAMED[1].format(c=c))
for q, c in MARK.items():
    Q456[q] = (Q456_MARKER[0], Q456_MARKER[1].format(c=c))
COA_ONLY = ('explained', 'kept: in our DB, not in any Bronzebeard cache; a cache holds only what players saw, so this is no proof live '
            'lacked it, and no source says to remove it')

# ---------------------------------------------------------------- N16
N6_USED = {'2693': 'zone_stormwind_great_masquerade.cpp (P19-ONY) sends it as Lady Katrana Prestor\'s advice gossip',
           '2694': 'as 2693', '2695': 'as 2693', '2696': 'as 2693',
           '2846': 'brd_jail_break.cpp (P19-ONY) NPC_TEXT_DUGHAL', '2847': 'brd_jail_break.cpp (P19-ONY) NPC_TEXT_TOBIAS',
           '19175': 'mod-destiny-weaver destiny_weaver.cpp: the pointer text that sends new characters to the Destiny Weaver'}
for t in ('2714', '2715', '2716', '2717', '2718', '2719', '2720', '2721', '2722', '2723'):
    N6_USED[t] = 'gossip_menu now uses it (Ragged John\'s story menus, P19-ONY rev_20261119_20_bb_p19_ony_04)'
N6_TEXT = ('no source', 'text restored and answered (bb-P19-N6-gossip-and-page-text-match-cache); the NPC that showed it is named by no '
           'source: no gossip_menu in ours or stock ACDB, no SmartAI/C++ reference, the npc cache has no NPC column, db.exil.es has no '
           'gossip table, the lua harvest gossips.tsv has no Bronzebeard row')
N6_STOCK = ('no source', 'stock ACDB npc_text that no gossip_menu (ours or stock), SmartAI or C++ script uses, and no Bronzebeard source '
            'names its NPC (same sources as the restored texts)')

# ---------------------------------------------------------------- G13 / G2P1
G1_PAGE = ('no source', 'its page id is in no source: not in the pagetextcache (100 rows), stock ACDB page_text or our DB; db.exil.es has '
           'no page table')
G1_LOCK = ('no source', 'its lock id is not in the client Lock.dbc (max 5002), the only lock store the core reads')
G1_SPELL = ('no source', 'spellcaster spell {s}: not in Spell.dbc or spell_dbc; the cache carries no other value')
G1_QUESTIE = ('explained', 'a Questie objective marker / Questie-local id, not a gameobject (no row in any gameobject cache or db.exil.es)')
G1 = {'70': ('fixed', 'MO_TRANSPORT on taxi path 1984 (client TaxiPath.dbc, 29 nodes on map 0, Searing Gorge loop): template from the '
             'cache + transports row guid 12340001; ' + SQL2 + '; bb-P19-REST-quest-and-object-data-match-cache'),
      '102060': ('kept (owner default P19-REST-a)', 'a type 3 "Sparkle GO small Billboarded" that 254255 / 2200074 / 2200086 name as '
                 'their linked trap (Data7); with it the core logs an sql error per referrer at every start (ObjectMgr '
                 'CheckGOLinkedTrapId: linked trap not of type 6), so it stays out by default (docs/OWNER-DECISIONS.md P19-REST-a)'),
      '2200074': ('kept (owner default P19-REST-a)', 'Mysterious Gem: its Data7 linked trap 102060 is not a trap (see 102060); default: '
                  'stays out with 102060 (P19-REST-a)'),
      '2200086': ('kept (owner default P19-REST-a)', 'as 2200074')}
G2 = {'515526': ('fixed', 'gameobject_template.name widened to VARCHAR(255); template from the cache with its full 104-character name; '
                 + SQL2 + '; bb-P19-REST-quest-and-object-data-match-cache'),
      '518154': ('fixed', 'as 515526 (127-character name)')}
P1 = {'354248': 'kept (owner)', '410179': 'kept (owner)', '410210': 'kept (owner)', '450539': 'kept (owner)', '824390': 'kept (owner)',
      '515202': 'kept (owner)', '515755': 'kept (owner)'}
P1_OWNER = 'owner-confirmed default P19-P1q (docs/OWNER-DECISIONS.md, 2026-11-14): coarse pin, keep our placed spawn'
P1_WATER = 'owner-confirmed default P19-P1q: Explorer\'s Last Wish stays on land (the fading pin is over the sea bed)'
P1_NOID = ('no source', 'no object identity for item {i}: no gameobject loot row (ours, db.exil.es) and no pickup template of that name')
P1_FLOOR = ('no source', 'dungeon pin: the LootCollector record has no floor index, the instance map point converted through the zone '
            'rectangle hits no floor near our nearest spawns (probe in P19-G2P1); no source gives the floor or a Z')


def rewrite(name, decide):
    path = os.path.join(P, name)
    with open(path, encoding='utf-8', newline='') as fh:
        rows = [line.rstrip('\n').split('\t') for line in fh]
    head, body = rows[0], rows[1:]
    changed = left = 0
    for r in body:
        d = dict(zip(head, r))
        res = decide(d)
        if res is None:
            continue
        st, why = res
        if why is None:
            left += 1
            continue
        reason_col = next(c for c in ('change_or_reason', 'evidence_or_reason', 'reason') if c in head)
        if d[reason_col].startswith(TAG) or TAG in d[reason_col]:
            continue
        r[head.index('status')] = st
        old = d[reason_col]
        r[head.index(reason_col)] = TAG + why + (' | earlier: ' + old if old else '')
        changed += 1
    with open(path, 'w', encoding='utf-8', newline='') as fh:
        fh.writelines('\t'.join(r) + '\n' for r in [head] + body)
    still = sum(1 for r in body if dict(zip(head, r))['status'] in ('open', 'restored-open', 'not in any Bronzebeard cache'))
    print(f'{name}: {changed} rows closed, {left} without a rule, {still} still open')


def is_open(d):
    return d['status'] in ('open', 'restored-open', 'not in any Bronzebeard cache')


def d_q01(d):
    if not is_open(d):
        return None
    return Q01.get(d['id'], ('open', None))


def d_q23(d):
    if not is_open(d):
        return None
    if d['kind'] == 'scenario note':
        return None if d['status'] != 'open' else ('explained', 'test-harness limit, not a data gap: the quest is restored and passes in '
                                                   'bb-P19-Q23-restored-quests-and-givers with the Fresh Water as fixture; the Empty Bucket cast '
                                                   'itself needs a client session')
    if d['kind'].startswith('disabled'):
        if d['id'] in ('7202', '7382'):
            return KORRAK
        return ('fixed (P19-ONY)', 'disable removed by rev_20261119_20_bb_p19_ony_01_quest_chain.sql (bb-P19-ONY-alliance-chain-quests)')
    if d['id'] in Q23_ONY:
        return ('fixed (P19-ONY)', ONY)
    return Q23.get(d['id'], ('open', None))


def d_q456(d):
    if d['status'] == 'not in any Bronzebeard cache':
        return COA_ONLY
    if not is_open(d):
        return None
    return Q456.get(d['id'], ('open', None))


def d_n16(d):
    if not is_open(d):
        return None
    if d['batch'] == 'N1' and d['id'] == '30719':
        return ('explained', 'Questie\'s id 30719 is its local alias: the live Uneasy Citizen is 161791 (creature cache row; same quest item '
                '559155 as the Questie row), and our 161791 spawns 9012010-9012024 stand at all 12 Questie points (within 0-15 yd)')
    if d['batch'] == 'N1' and d['id'] == '6780':
        return ('explained', 'db.exil.es creature_spawn guid 46476 (Porthannius, Dolanaar 10214.3,700.6) gives zone % 54.56/84.73 = the '
                'Questie point 54.58/84.52; it is our stock spawn 46476 - the Questie point converts wrong through zone 141, no gap')
    if d['batch'] == 'N6':
        if d['id'] in N6_USED:
            return ('explained', 'used: ' + N6_USED[d['id']])
        if d['id'] == '20030':
            return ('fixed (P19-G13)', 'page restored (N6) and its Memorial Plaque 255078 (type 9, Data0 20030) was added by P19-G13, so the '
                    'page is attached; the plaque has no spawn (no position source, P19-G13-done.tsv)')
        return N6_TEXT if d['status'] == 'restored-open' else N6_STOCK
    return ('open', None)


def d_g13(d):
    if not is_open(d):
        return None
    e, why = d['id'], d['evidence_or_reason']
    if e in G1:
        return G1[e]
    if d['field'] == 'gameobject_template(questie)':
        return G1_QUESTIE
    if 'page' in why:
        return G1_PAGE
    if 'lock' in why:
        return G1_LOCK
    if 'spellcaster spell' in why:
        s = why.split('spellcaster spell ')[1].split(' ')[0]
        return (G1_SPELL[0], G1_SPELL[1].format(s=s))
    return ('open', None)


def d_g2p1(d):
    if not is_open(d):
        return None
    e = d['id']
    if d['batch'] == 'G2':
        return G2.get(e, ('open', None))
    if e in P1:
        return ('kept (owner)', P1_WATER if e == '515755' else P1_OWNER)
    if e in ('1379449', '1393136', '1388617'):
        return (P1_NOID[0], P1_NOID[1].format(i=e) + ('' if e != '1388617' else '; the same-name pickup 90283 is 500 yd away and '
                                                     'belongs to another pin (450599)'))
    if e in ('415095', '500813', '500818', '521243'):
        return P1_FLOOR
    return ('open', None)


def d_ony(d):
    if d['status'] != 'open':
        return None
    return ('explained', 'the Horde chain 4903-6602 is not in the live quest cache, so there is no live value to restore; the stock chain '
            'works end to end (bb-P19-ONY-horde-chain-quests PASSED)')


for name, fn in (('P19-q01-done.tsv', d_q01), ('P19-Q23-done.tsv', d_q23), ('P19-q456-done.tsv', d_q456), ('P19-N16-done.tsv', d_n16),
                 ('P19-G13-done.tsv', d_g13), ('P19-G2P1-done.tsv', d_g2p1), ('P19-ONY-done.tsv', d_ony)):
    rewrite(name, fn)
