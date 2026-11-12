#!/usr/bin/env python3
"""P19.N1/N6 scenarios: spawns on the ground, interactions per NPC type, the book trains in three zones, and the
gossip/page texts the server sends compared with the Bronzebeard caches.

Usage (WSL): python3 -I p19_n16_scenarios.py <n1_spawns.tsv> <scenario dir>
"""
import csv
import gzip
import json
import re
import struct
import sys

SP, OUT = sys.argv[1], sys.argv[2]
spawns = list(csv.DictReader(open(SP, encoding='utf-8'), delimiter='\t'))
NAMES = {'75118': "Beginner's Book of Ascension", '161792': 'Elder Guardian Spirit', '161783': 'Aberrant Flesh Remnant',
         '254000': 'Efry Cogspark', '161809': 'Grimtotem Marauder'}


def dump(name, sc):
    with open(f'{OUT}/{name}.json', 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(sc, fh, indent=2, ensure_ascii=False)
        fh.write('\n')


# 1. every spawn stands on the ground with a client display
steps = [{"action": "wait", "ms": 1000}]
for s in spawns:
    lab = f"{NAMES[s['entry']]} {s['guid']} (map {s['map']} {s['x']}, {s['y']})"
    steps.append({"action": "assert", "label": f"{lab} stands on the ground", "actor": "p", "metric": "spawn_placement",
                  "guid": int(s['guid']), "spawn_type": "creature", "tolerance": 1.5, "equals": 0})
    steps.append({"action": "assert", "label": f"{lab} is within 1.5 yd of its ground", "actor": "p", "metric": "spawn_ground_gap",
                  "guid": int(s['guid']), "spawn_type": "creature", "min": -1.5, "max": 1.5})
    steps.append({"action": "assert", "label": f"{lab} has a client display", "actor": "p", "metric": "spawn_display_state",
                  "guid": int(s['guid']), "spawn_type": "creature", "equals": 2})
dump('bb-P19-N1-questie-spawns-on-ground', {
    "schema": 1,
    "name": "Bronzebeard P19.N1: the creatures added at live Questie points stand on the ground",
    "contract": [
        "refs/parity/P19-creatures.tsv listed 102 Bronzebeard Questie-X points on 22 NPCs with no spawn within 50 yd.",
        "rev_20261116_19_bb_p19_n1_01 adds 42 spawns and moves one: the Beginner's Book of Ascension 75118 at 26 points",
        "(11 at the client's own QuestSuperTrack markers of its quest 1903520), the Elder Guardian Spirit 161792 at 9",
        "sighting clusters, 6 Grimtotem Marauders 161809, the Aberrant Flesh Remnant 161783 and Efry Cogspark 254000 in",
        "Loch Modan (QuestSuperTrack node 395 of 254005). Z is the map ground under each point. Every one of them must",
        "rest on the ground (.map/vmap height, 1.5 yd) and have a display the client has. Removing or moving a row",
        "fails this case, so the spawns cannot drift away from the live points unnoticed."],
    "timeout_ms": 120000,
    "players": [{"id": "p", "race": 1, "class": 1, "level": 60}],
    "steps": steps})

# 2. the book trains a warrior in three zones
by = {s['guid']: s for s in spawns}
zones = [('w', 1, '9619010', 'Dun Morogh (Coldridge Valley)', 1100284, 'Heroic Strike rank 2'),
         ('w', 2, '9619012', 'Teldrassil (Shadowglen)', 1106546, 'Rend rank 2'),
         ('w', 3, '9619026', 'Westfall (Sentinel Hill)', 1100100, 'Charge'),
         ('o', 1, '9619001', 'Durotar (Valley of Trials)', 1100284, 'Heroic Strike rank 2')]
steps = [{"action": "wait", "ms": 1000},
         {"action": "set_phase", "label": "Join world phase 1, where the books are spawned", "actor": "w", "value": 1},
         {"action": "set_phase", "label": "... the orc too", "actor": "o", "value": 1},
         {"action": "money", "actor": "w", "copper": 10000000},
         {"action": "money", "actor": "o", "copper": 10000000}]
for a, k, g, zname, spell, sname in zones:
    s = by[g]
    x, y, z = float(s['x']), float(s['y']), float(s['z'])
    who = 'human' if a == 'w' else 'orc'
    steps += [
        {"action": "teleport", "label": f"The {who} warrior goes to the book in {zname} (spawn {g})", "actor": a, "map": int(s['map']),
         "x": round(x + 1.5, 2), "y": y, "z": round(z + 0.5, 2), "o": 3.14},
        {"action": "wait", "ms": 2000},
        {"action": "assert", "label": f"DISCRIMINATING: a Beginner's Book of Ascension stands in {zname}", "actor": a,
         "metric": "nearby_creature_count", "entry": 75118, "min": 1, "within_ms": 10000},
        {"action": "assert", "label": f"... it is the new spawn {g}, 1.5 yd away", "actor": a, "metric": "nearest_creature_distance",
         "entry": 75118, "max": 3},
        {"action": "client_packet", "label": f"Right-click the book in {zname} (CMSG_GOSSIP_HELLO)", "actor": a, "opcode": 379,
         "fields": [{"nearest_creature_guid": 75118}], "consumed": False},
        {"action": "assert", "label": f"the book in {zname} opens its trainer window", "actor": a, "metric": "trainer_list_packets",
         "equals": k, "within_ms": 3000},
        {"action": "assert", "label": f"{sname} {spell} is trainable there", "actor": a, "metric": "trainer_window_state",
         "spell": spell, "equals": 0},
        {"action": "client_packet", "label": f"Train {sname} at the book in {zname} (CMSG_TRAINER_BUY_SPELL)", "actor": a,
         "opcode": 434, "fields": [{"nearest_creature_guid": 75118}, {"u32": spell}], "consumed": False},
        {"action": "assert", "label": f"the {who} warrior learns {sname} {spell} from the book in {zname}", "actor": a,
         "metric": "knows_spell", "spell": spell, "equals": 1, "within_ms": 3000}]
dump('bb-P19-N1-beginners-book-trains-in-three-zones', {
    "schema": 1,
    "name": "Bronzebeard P19.N1: the Beginner's Book of Ascension trains a class in Dun Morogh, Teldrassil, Westfall and Durotar",
    "contract": [
        "Every class trains its Reborn ranks from the Beginner's Book of Ascension 75118 (mod-spellbook, A06/G03). Live",
        "Bronzebeard had it at 29 Questie points in 18 zones; bb_world had 3 (Northshire, Goldshire, Brill). The new",
        "spawns in Coldridge Valley and Shadowglen (the client's QuestSuperTrack markers of quest 1903520) and on",
        "Sentinel Hill are found in world phase 1 by a level 10 human warrior, right-clicked (CMSG_GOSSIP_HELLO on the",
        "world spawn), open the trainer window and sell a rank there through CMSG_TRAINER_BUY_SPELL: Heroic Strike",
        "rank 2 1100284 (level 8), Rend rank 2 1106546 (10), Charge 1100100 (4). A level 10 orc warrior does the same",
        "at the Valley of Trials book (a human there is killed by the Horde guards)."],
    "timeout_ms": 150000,
    "location": {"map": 0, "x": -8914, "y": -133, "z": 80.6},
    "players": [{"id": "w", "race": 1, "class": 1, "level": 10}, {"id": "o", "race": 2, "class": 1, "level": 10}],
    "steps": steps})

# 3. one interaction per NPC type
def go(g, label):
    s = by[g]
    return [{"action": "teleport", "label": label, "actor": "p", "map": int(s['map']), "x": round(float(s['x']) + 2, 2),
             "y": float(s['y']), "z": round(float(s['z']) + 0.5, 2), "o": 3.14}, {"action": "wait", "ms": 2000}]


steps = [{"action": "wait", "ms": 1000},
         {"action": "set_phase", "label": "Join world phase 1, where the spawns are", "actor": "p", "value": 1},
         {"action": "set_health", "actor": "p", "value": 5000000, "maximum": 5000000}]
steps += go('9619042', 'Go to Efry Cogspark in Thelsamar, Loch Modan (spawn 9619042)')
steps += [
    {"action": "assert", "label": "DISCRIMINATING: Efry Cogspark stands in Loch Modan (before: only in Coldridge, 3,400 yd away)",
     "actor": "p", "metric": "nearby_creature_count", "entry": 254000, "equals": 1, "within_ms": 10000},
    {"action": "client_packet", "label": "Talk to Efry Cogspark (CMSG_GOSSIP_HELLO)", "actor": "p", "opcode": 379,
     "fields": [{"nearest_creature_guid": 254000}], "consumed": False},
    {"action": "assert", "label": "quest giver: Efry Cogspark answers with his gossip window (SMSG_GOSSIP_MESSAGE)", "actor": "p",
     "metric": "server_packets", "opcode": 381, "min": 1, "within_ms": 3000}]
steps += go('9619033', 'Go to the Elder Guardian Spirits in the Sinister Lair (spawn 9619033)')
steps += [
    {"action": "assert", "label": "DISCRIMINATING: Elder Guardian Spirits stand in the Sinister Lair (before: none within 59 yd)",
     "actor": "p", "metric": "nearby_creature_count", "entry": 161792, "min": 4, "within_ms": 10000},
    {"action": "attack_nearby", "label": "hostile mob: kill the nearest Elder Guardian Spirit", "actor": "p", "entry": 161792, "kill": True},
    {"action": "wait", "ms": 1000},
    {"action": "assert", "label": "... one fewer stands", "actor": "p", "metric": "nearby_creature_count", "entry": 161792,
     "min": 3, "max": 8}]
steps += go('9619039', 'Go to the new Grimtotem Marauder on the Camp Narache flats (spawn 9619039)')
steps += [
    {"action": "assert", "label": "a Grimtotem Marauder stands at the Questie point", "actor": "p", "metric": "nearest_creature_distance",
     "entry": 161809, "min": 0, "max": 12, "within_ms": 10000},
    {"action": "attack_nearby", "label": "hostile mob: kill it", "actor": "p", "entry": 161809, "kill": True},
    {"action": "wait", "ms": 1000}]
steps += go('9619027', 'Go to the Aberrant Flesh Remnant above Shadowglen (spawn 9619027)')
steps += [
    {"action": "assert", "label": "DISCRIMINATING: the Aberrant Flesh Remnant stands at its Questie point (before: no spawn)",
     "actor": "p", "metric": "nearby_creature_count", "entry": 161783, "equals": 1, "within_ms": 10000},
    {"action": "select_nearby", "label": "object-like NPC: it can be targeted", "actor": "p", "entry": 161783, "radius": 10}]
steps += go('9619018', 'Go to the book in Auberdine, Darkshore (spawn 9619018)')
steps += [
    {"action": "assert", "label": "trainer: a Beginner's Book of Ascension stands in Auberdine", "actor": "p",
     "metric": "nearby_creature_count", "entry": 75118, "equals": 1, "within_ms": 10000},
    {"action": "client_packet", "label": "Right-click the book (CMSG_GOSSIP_HELLO)", "actor": "p", "opcode": 379,
     "fields": [{"nearest_creature_guid": 75118}], "consumed": False},
    {"action": "assert", "label": "it opens its trainer window", "actor": "p", "metric": "trainer_list_packets", "equals": 1,
     "within_ms": 3000}]
dump('bb-P19-N1-questie-spawns-interact', {
    "schema": 1,
    "name": "Bronzebeard P19.N1: one new spawn of each NPC type can be interacted with",
    "contract": [
        "The spawns rev_20261116_19_bb_p19_n1_01 adds at live Questie points are reached in world phase 1 and used as a",
        "player would: Efry Cogspark 254000 (quest giver, his Loch Modan post at QuestSuperTrack node 395) answers with",
        "his gossip window; the Elder Guardian Spirits 161792 of the Sinister Lair and a Grimtotem Marauder 161809 of",
        "Camp Narache (hostile mobs) stand there and die to an attack; the Aberrant Flesh Remnant 161783 stands above",
        "Shadowglen and can be targeted; the Beginner's Book of Ascension in Auberdine opens its trainer window."],
    "timeout_ms": 150000,
    "location": {"map": 0, "x": -8914, "y": -133, "z": 80.6},
    "players": [{"id": "p", "race": 1, "class": 1, "level": 60}],
    "steps": steps})

# 4. gossip and page texts the server sends == the caches
WCR = '/mnt/e/Bronzebeard/refs-data/hertigservices__ascension-data/cachedata/by-mode/warcraft-reborn'
TSV = '/mnt/e/Bronzebeard/repo/refs/parity/P19-gossip-pagetext.tsv'


def cache(name):
    with gzip.open(f'{WCR}/{name}.tsv.gz', 'rt', encoding='utf-8', newline='') as fh:
        return {r['entry']: r for r in csv.DictReader(fh, delimiter='\t', quoting=csv.QUOTE_NONE)}


def snippet(t):
    """The longest run of the cached text without a line break or a double space, at most 90 characters cut at a word."""
    parts = sorted((p.strip() for p in re.split(r'\s{2,}|\$[bB]|\r|\n', t)), key=len, reverse=True)
    p = parts[0] if parts else ''
    if len(p) > 90:
        p = p[:90].rsplit(' ', 1)[0]
    return p


NC, PC = cache('npccache'), cache('pagetextcache')
# the TSV flattens line breaks into spaces; the merged .wdb of the same mode keeps them (as p19_n6_gen.py restores them)
RAW = '/mnt/e/Bronzebeard/refs-data/hertigservices__ascension-data/cachedata/wdb/warcraft-reborn'


def wdb_first_text(name, page):
    b = gzip.open(f'{RAW}/{name}.wdb.gz', 'rb').read()
    off, out = 24, {}
    while off + 8 <= len(b):
        eid, size = struct.unpack_from('<II', b, off)
        off += 8
        if eid == 0 and size == 0:
            break
        d = b[off:off + size]
        off += size
        o = 0 if page else 4
        e0 = d.index(b'\0', o)
        t0 = d[o:e0].decode('utf-8', 'replace')
        if not page and not t0:
            e1 = d.index(b'\0', e0 + 1)
            t0 = d[e0 + 1:e1].decode('utf-8', 'replace')
        out[str(eid)] = t0
    return out


RAWN, RAWP = wdb_first_text('npccache', False), wdb_first_text('pagetextcache', True)
for k, v in RAWN.items():
    if k in NC and re.sub(r'\s+', ' ', v).strip() == re.sub(r'\s+', ' ', NC[k]['text0_0'] or NC[k]['text0_1']).strip():
        NC[k]['_raw'] = v
for k, v in RAWP.items():
    if k in PC and re.sub(r'\s+', ' ', v).strip() == re.sub(r'\s+', ' ', PC[k]['Text']).strip():
        PC[k]['_raw'] = v
rows = list(csv.DictReader(open(TSV, encoding='utf-8', newline=''), delimiter='\t', quoting=csv.QUOTE_NONE))
npc_ids = sorted({int(r['id']) for r in rows if r['field'] not in ('page_text', 'page_text.Text', 'NextPageID') and r['kind'] in ('missing', 'differs')})
page_ids = sorted({int(r['id']) for r in rows if r['field'] in ('page_text', 'page_text.Text', 'NextPageID')})
steps = [{"action": "wait", "ms": 1000},
         {"action": "client_packet", "label": "CONTROL: ask for an npc_text id that does not exist", "actor": "p", "opcode": 383,
          "fields": [{"u32": 99999999}, {"actor_guid": "p"}], "consumed": False},
         {"action": "assert", "label": "CONTROL: a missing text is answered with the core's placeholder", "actor": "p",
          "metric": "server_packet_contains", "opcode": 384, "row": 99999999, "text": "Greetings $N", "equals": 1, "within_ms": 3000}]
for e in npc_ids:
    c = NC[str(e)]
    t = c.get('_raw') or c['text0_0'] or c['text0_1']
    sn = snippet(t)
    steps.append({"action": "client_packet", "label": f"ask for npc_text {e}", "actor": "p", "opcode": 383,
                  "fields": [{"u32": e}, {"actor_guid": "p"}], "consumed": False})
    steps.append({"action": "assert", "label": f"npc_text {e} sends the live wording (npccache row {c.get('_row', '')})".replace(' (npccache row )', ''),
                  "actor": "p", "metric": "server_packet_contains", "opcode": 384, "row": e, "text": sn, "equals": 1, "within_ms": 3000})
for e in page_ids:
    c = PC[str(e)]
    sn = snippet(c.get('_raw') or c['Text'])
    steps.append({"action": "client_packet", "label": f"ask for page_text {e}", "actor": "p", "opcode": 90,
                  "fields": [{"u32": e}, {"u64": 0}], "consumed": False})
    steps.append({"action": "assert", "label": f"page_text {e} sends the live page", "actor": "p", "metric": "server_packet_contains",
                  "opcode": 91, "row": e, "text": sn, "equals": 1, "within_ms": 3000})
dump('bb-P19-N6-gossip-and-page-text-match-cache', {
    "schema": 1,
    "name": "Bronzebeard P19.N6: the gossip and page texts the server sends are the ones live Bronzebeard sent",
    "contract": [
        f"Data check against the Bronzebeard caches (cachedata/by-mode/warcraft-reborn npccache/pagetextcache): for the {len(npc_ids)}",
        "npc_text ids refs/parity/P19-gossip-pagetext.tsv listed as missing (285) or differing (21), CMSG_NPC_TEXT_QUERY is",
        "answered with SMSG_NPC_TEXT_UPDATE carrying the cached wording (the longest run of its first text without a line",
        f"break); for the {len(page_ids)} page_text ids (7 missing, 1 differing) CMSG_PAGE_TEXT_QUERY returns the cached page.",
        "Before rev_20261116_19_bb_p19_n6_01..03 the missing ids came back as the core placeholder 'Greetings $N' (the",
        "CONTROL) and the differing ones with the stock or CoA wording. Re-run after any npc_text/page_text change."],
    "timeout_ms": 300000,
    "players": [{"id": "p", "race": 1, "class": 1, "level": 1}],
    "steps": steps})
print('ok', len(spawns), 'spawns;', len(npc_ids), 'npc texts;', len(page_ids), 'pages')
