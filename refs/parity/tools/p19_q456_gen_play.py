"""P19.Q4/Q5/Q6 in-game scenarios (written as JSON; values from the Bronzebeard quest cache)."""
import json

D = '/home/bronzebeard/bb-runtime/wt/p19-q456/apps/coa-gameplay-test/scenarios/'


def a(label, actor, metric, equals=None, **kw):
    s = {"action": "assert", "label": label, "actor": actor, "metric": metric}
    s.update(kw)
    if equals is not None:
        s["equals"] = equals
    return s


def runes(actor, name):
    return {"action": "snapshot", "actor": actor, "metric": "item_count", "item": 375250, "save_as": name}


def paid(label, actor, name, amount):
    return a(label, actor, "item_count", amount, item=375250, relative_to=name)


def write(name, scen):
    json.dump(scen, open(D + name, 'w'), indent=2, ensure_ascii=False)
    open(D + name, 'a').write('\n')


# ------------------------------------------------------------------ Call Board: one quest per category
B = 402000
steps = [
    {"action": "wait", "label": "Let login settle", "ms": 2000},
    {"action": "summon_gameobject", "label": "The Hero's Call Board the hero uses", "actor": "hero", "entry": B, "distance": 2, "duration_s": 0},
    {"action": "summon_gameobject", "label": "The Hero's Call Board the novice uses", "actor": "novice", "entry": B, "distance": 2, "duration_s": 0},
    # Profession
    {"action": "use_nearby_gameobject", "label": "The novice clicks the board", "actor": "novice", "entry": B, "owner": "novice"},
    a("The board answers with its three categories", "novice", "gossip_options", 3),
    {"action": "gossip_select", "label": "Choose Profession Quests", "actor": "novice", "option": 1},
    a("DISCRIMINATING: Short on Supplies: Copper Axe (1005352, in the Bronzebeard cache, before only on the Season 10 Wildcard event) is offered", "novice", "quest_menu_has", 1, quest=1005352),
    a("CONTROL: Short on Supplies: Coarse Sharpening Stone (1005345, in no Bronzebeard cache) stays event-only", "novice", "quest_menu_has", 0, quest=1005345),
    {"action": "quest_accept", "label": "Take Copper Axe from the board", "actor": "novice", "quest": 1005352, "gameobject": B},
    a("It is in progress", "novice", "quest_status", 3, quest=1005352, within_ms=3000),
    {"action": "add_item", "label": "Craft the 2 Copper Axes (2845) the cache asks for", "actor": "novice", "item": 2845, "count": 2},
    a("It is complete", "novice", "quest_status", 1, quest=1005352, within_ms=3000),
    runes("novice", "novice_runes"),
    {"action": "quest_turn_in", "label": "Turn it in at the board", "actor": "novice", "quest": 1005352, "gameobject": B},
    a("It is rewarded", "novice", "quest_rewarded", 1, quest=1005352, within_ms=3000),
    paid("It pays the cached 3000 Runes of Ascension", "novice", "novice_runes", 3000),
    # PvE
    {"action": "use_nearby_gameobject", "label": "The hero clicks the board", "actor": "hero", "entry": B, "owner": "hero"},
    {"action": "gossip_select", "label": "Choose PvE Quests", "actor": "hero", "option": 0},
    a("DISCRIMINATING: A Threat to Azeroth: Taerar (170015) is offered on Bronzebeard", "hero", "quest_menu_has", 1, quest=170015),
    a("DISCRIMINATING: Lead a Dungeon! (100078) is offered on Bronzebeard", "hero", "quest_menu_has", 1, quest=100078),
    a("DISCRIMINATING: Gorilla Warfare (18065) is an Un'Goro rotation quest, not listed on the pinned Felwood day", "hero", "quest_menu_has", 0, quest=18065),
    {"action": "quest_accept", "label": "Take A Threat to Azeroth: Taerar", "actor": "hero", "quest": 170015, "gameobject": B},
    a("It is in progress", "hero", "quest_status", 3, quest=170015, within_ms=3000),
    {"action": "learn", "label": "Death Touch Copy kills outright", "actor": "hero", "spell": 24080},
    {"action": "cast", "actor": "hero", "spell": 24080, "target": "taerar"},
    a("Taerar falls", "taerar", "alive", 0, within_ms=30000),
    a("The kill completes the quest", "hero", "quest_status", 1, quest=170015, within_ms=3000),
    runes("hero", "taerar_runes"),
    {"action": "quest_turn_in", "label": "Turn it in at the board", "actor": "hero", "quest": 170015, "gameobject": B},
    a("It is rewarded", "hero", "quest_rewarded", 1, quest=170015, within_ms=3000),
    paid("It pays the cached 3750 Runes of Ascension", "hero", "taerar_runes", 3750),
    # PvP
    {"action": "use_nearby_gameobject", "label": "The hero clicks the board again", "actor": "hero", "entry": B, "owner": "hero"},
    {"action": "gossip_select", "label": "Choose PvP Quests", "actor": "hero", "option": 2},
    a("DISCRIMINATING: City Siege: Battle for Orgrimmar (81253, restored) is an Alliance order", "hero", "quest_menu_has", 1, quest=81253),
    a("DISCRIMINATING: City Siege: Battle for Undercity (81254, restored) is an Alliance order", "hero", "quest_menu_has", 1, quest=81254),
    a("City Siege: Battle for Stormwind (81250) is a Horde order", "hero", "quest_menu_has", 0, quest=81250),
    {"action": "quest_accept", "label": "Take City Siege: Battle for Orgrimmar", "actor": "hero", "quest": 81253, "gameobject": B},
    a("It is in progress", "hero", "quest_status", 3, quest=81253, within_ms=3000),
    {"action": "cast", "actor": "hero", "spell": 24080, "target": "thrall"},
    a("Thrall falls", "thrall", "alive", 0, within_ms=30000),
    {"action": "reset_cooldown", "actor": "hero", "spell": 24080},
    {"action": "cast", "actor": "hero", "spell": 24080, "target": "voljin"},
    a("Vol'jin falls", "voljin", "alive", 0, within_ms=30000),
    a("Both leaders complete the siege", "hero", "quest_status", 1, quest=81253, within_ms=3000),
    runes("hero", "siege_runes"),
    {"action": "quest_turn_in", "label": "Turn it in at the board", "actor": "hero", "quest": 81253, "gameobject": B},
    a("It is rewarded", "hero", "quest_rewarded", 1, quest=81253, within_ms=3000),
    paid("It pays the cached 4500 Runes of Ascension", "hero", "siege_runes", 4500),
]
write('bb-P19-Q456-callboard-offer-take-reward.json', {
    "schema": 1,
    "name": "Bronzebeard (wcr) P19.Q4: a Call Board quest of each category is offered, taken, completed and rewarded",
    "contract": [
        "P19.Q4 (refs/parity/P19-parity.md): Bronzebeard clients were offered Call Board quests that our boards offered only",
        "on the Darkmoon - Season 10 Wildcard event (194), and the City Siege orders were missing. rev_20261117_42 gives the",
        "cached ones permanent starters on the six boards and restores 81250/81252/81253/81254 from the Bronzebeard quest",
        "cache (Alliance orders Orgrimmar/Undercity, Horde orders Stormwind/Darnassus, as the sibling 81255).",
        "On a Hero's Call Board (402000) a level 1 Human takes Short on Supplies: Copper Axe from the Profession category,",
        "delivers 2 Copper Axes and is paid 3000 runes; a level 60 Human takes A Threat to Azeroth: Taerar from PvE and",
        "City Siege: Battle for Orgrimmar from PvP, kills the targets and is paid 3750 and 4500 runes (cache values).",
        "The test realm pins the rotation to Felwood (HeroCallBoard.Rotation.Zone=361), so Un'Goro's Gorilla Warfare is",
        "not listed. Targets are passive fixtures killed with Death Touch."],
    "timeout_ms": 180000,
    "players": [{"id": "hero", "race": 1, "class": 1, "level": 60}, {"id": "novice", "race": 1, "class": 1, "level": 1}],
    "location": {"map": 0, "x": -8822.9, "y": 628.4, "z": 93.8, "o": 2.4},
    "creatures": [
        {"id": "taerar", "owner": "hero", "entry": 14890, "level": 60, "health": 20, "distance": 6},
        {"id": "thrall", "owner": "hero", "entry": 4949, "level": 60, "health": 20, "distance": 8},
        {"id": "voljin", "owner": "hero", "entry": 10540, "level": 60, "health": 20, "distance": 10},
    ],
    "steps": steps})

# ------------------------------------------------------------------ Dungeon finder reward quest
steps = [
    {"action": "wait", "ms": 3000},
    {"action": "group", "actor": "p1", "target": "p2"},
    {"action": "lfg_dungeon", "label": "The group is assigned Scarlet Monastery - Graveyard (LFGDungeons 18)", "actor": "p1", "dungeon": 18},
    {"action": "lfg_teleport", "actor": "p1"},
    {"action": "lfg_teleport", "actor": "p2"},
    a("p1 enters Scarlet Monastery", "p1", "map_id", 189, within_ms=15000),
    a("p2 enters Scarlet Monastery", "p2", "map_id", 189, within_ms=15000),
    runes("p1", "p1_runes"),
    {"action": "snapshot", "actor": "p1", "metric": "carried_money", "save_as": "p1_money"},
    {"action": "encounter_credit", "label": "Interrogator Vishas", "actor": "p1", "entry": 3983},
    {"action": "encounter_credit", "label": "Bloodmage Thalnos, the Graveyard's final encounter", "actor": "p1", "entry": 4543},
    a("DISCRIMINATING: p1 is rewarded the cache's Classic Random 24-34 (1st) [Scarlet Monastery - Graveyard] (90055)", "p1", "quest_rewarded", 1, quest=90055, within_ms=5000),
    a("DISCRIMINATING: p2 too", "p2", "quest_rewarded", 1, quest=90055, within_ms=5000),
    a("CONTROL: not the former stock Classic Random 15-25 (24882)", "p1", "quest_rewarded", 0, quest=24882),
    paid("The quest pays the cached 250 Runes of Ascension", "p1", "p1_runes", 250),
    a("and the cached 10000 copper (1 g)", "p1", "carried_money", 10000, relative_to="p1_money"),
    a("The final boss still gives the Dungeon Spoils, which the cached quest does not pay", "p1", "item_count", 1, item=2021814, within_ms=5000),
    a("p2 holds one Dungeon Spoils too", "p2", "item_count", 1, item=2021814, within_ms=5000),
]
write('bb-P19-Q456-lfg-reward-quest.json', {
    "schema": 1,
    "name": "Bronzebeard (wcr) P19.Q5: a dungeon finder completion pays the live Bronzebeard reward quest of that dungeon",
    "contract": [
        "P19.Q5: live Bronzebeard's dungeon finder rewards are the 'Classic Random <band> (1st|Nth) [<dungeon>]' quests of",
        "its quest cache, keyed per dungeon as the client's own Data/Content/LFGData.json lists them (DungeonId 18 Scarlet",
        "Monastery - Graveyard: first run 90055, later runs 90057, tank/healer 90056/90058). rev_20261117_41 restores them",
        "and fills lfg_dungeon_rewards(+_tank_healer); LFGMgr pays a dungeon its own row. A level 20 dungeon finder pair",
        "clears the Graveyard and is paid 90055: 250 Runes of Ascension and 1 g (cache), no stock 24882. The cached quest",
        "carries no Dungeon Spoils, so the final boss gives them as to any group (CoADungeonSpoils)."],
    "timeout_ms": 120000,
    "location": {"map": 0, "x": -8914.0, "y": -133.0, "z": 80.6},
    "players": [{"id": "p1", "race": 1, "class": 1, "level": 20}, {"id": "p2", "race": 1, "class": 1, "level": 20}],
    "steps": steps})

# ------------------------------------------------------------------ Path to Ascension: Mount Up!
steps = [
    {"action": "set_phase", "label": "Join the world phase Garion Hunter stands in", "actor": "rider", "value": 1},
    {"action": "wait", "label": "Let the grid load", "ms": 3000},
    a("Garion Hunter, Traveling Riding Trainer, is here", "rider", "nearby_creature_count", 1, entry=97921),
    {"action": "prepare_quest", "label": "Questie pre-quest: Path to Ascension: Novice Rider (4420430)", "actor": "rider", "quest": 4420430, "complete": False},
    {"action": "learn", "label": "Learn Novice Riding", "actor": "rider", "spell": 33379},
    a("Novice Riding completes Novice Rider", "rider", "quest_status", 1, quest=4420430, within_ms=3000),
    {"action": "reward_quest", "label": "Turn Novice Rider in", "actor": "rider", "quest": 4420430},
    {"action": "learn", "label": "Learn the Brown Horse", "actor": "rider", "spell": 458},
    a("DISCRIMINATING: Path to Ascension: Mount Up! (1903556) can be taken", "rider", "quest_takeable", 1, quest=1903556, within_ms=5000),
    {"action": "quest_accept", "label": "Take it from Garion Hunter (Questie-X Bronzebeard starter)", "actor": "rider", "quest": 1903556, "entry": 97921},
    a("It is in the log", "rider", "quest_status", 3, quest=1903556, within_ms=3000),
    {"action": "cast", "label": "Mount up outdoors", "actor": "rider", "spell": 458},
    a("Mounting outdoors completes the step", "rider", "quest_status", 1, quest=1903556, within_ms=8000),
    {"action": "quest_turn_in", "label": "Return to the Traveling Riding Trainer", "actor": "rider", "quest": 1903556, "entry": 97921},
    a("The trainer's turn-in claims the tutorial reward", "rider", "server_packet_contains", 1, opcode=1711, text="CLAIM_TUTORIAL_OK", within_ms=3000),
]
write('bb-P19-Q456-pta-mount-up-riding-trainer.json', {
    "schema": 1,
    "name": "Bronzebeard (wcr) P19.Q6: a Path to Ascension step is offered by its live riding trainer, completes and pays",
    "contract": [
        "P19.Q6: Questie-X Bronzebeard lists the traveling/racial riding trainers as giver and ender of Path to Ascension:",
        "Mount Up! (1903556 Alliance: 449169, 7954, 97921; 1903557 Horde: 3690, 4773, 7953). rev_20261117_44 adds them;",
        "rev_20261117_40 aligns the quest with the Bronzebeard quest cache (MinLevel 6, flags, texts). A level 10 Human",
        "finishes the Questie pre-quest Novice Rider (4420430), learns the Brown Horse, takes Mount Up! from Garion Hunter",
        "(97921, Elwynn), mounts outdoors (the tutorial's event, mod-path-to-ascension) and returns to the trainer, whose",
        "turn-in claims the tutorial reward."],
    "timeout_ms": 120000,
    "location": {"map": 0, "x": -9420.4, "y": 9.1, "z": 58.0, "o": 3.1},
    "players": [{"id": "rider", "race": 1, "class": 1, "level": 10}],
    "steps": steps})
print('ok')
