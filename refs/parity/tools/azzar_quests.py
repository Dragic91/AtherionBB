"""Azzar Faire restoration, quests layer: the live quest data (CoA client quest cache, hertigservices/ascension-data
2026-11-21, MIT) over the quests of CoA PR #13033, plus the live quests the package lacks and the live intro portal.

  python3 azzar_quests.py <cache dir> <package sql> <out sql>

Every quest field the client cache holds is taken from the cache (texts, levels, zone, flags, rewards, objectives);
the server-only fields come from the package, or for a new quest from the package quest it pairs with.
"""
import csv
import gzip
import re
import sys

csv.field_size_limit(10 ** 9)
cache_dir, pkg_sql, out_sql = sys.argv[1:4]

NEW = {1650200: 1650201, 1650226: 1650227, 1650265: 1650227}
STARTERS = {1650226: 371903, 1650265: 371920}
ENDERS = {1650226: 371903, 1650265: 371920}
ALLIANCE, HORDE = 1101, 690
LIVE_PORTAL = 239835
PACKAGE_PORTAL = 2300600
TEXT = {"Title": "LogTitle", "Objectives": "LogDescription", "Details": "QuestDescription", "EndText": "AreaDescription",
        "CompletedText": "QuestCompletionLog"}
NUM = {"QuestLevel": "QuestLevel", "MinLevel": "MinLevel", "ZoneOrSort": "QuestSortID", "Flags": "Flags",
       "NextQuestInChain": "RewardNextQuest", "SrcItemId": "StartItem", "RewOrReqMoney": "RewardMoney", "RewSpell": "RewardSpell",
       "RewSpellCast": "RewardDisplaySpell", "SuggestedPlayers": "SuggestedGroupNum", "Type": "QuestInfoID",
       "RequiredPlayerKills": "RequiredPlayerKills", "RewTitleId": "RewardTitle"}
for i in range(1, 5):
    NUM.update({"RewardItem%d" % i: "RewardItem%d" % i, "RewardAmount%d" % i: "RewardAmount%d" % i,
                "RequiredNpcOrGo%d" % i: "RequiredNpcOrGo%d" % i, "RequiredNpcOrGoCount%d" % i: "RequiredNpcOrGoCount%d" % i,
                "RequiredSourceItemId%d" % i: "ItemDrop%d" % i, "RequiredSourceItemCount%d" % i: "ItemDropQuantity%d" % i})
    TEXT["ObjectiveText%d" % i] = "ObjectiveText%d" % i
for i in range(1, 7):
    NUM.update({"RewardChoiceItemId%d" % i: "RewardChoiceItemID%d" % i, "RewardChoiceItemCount%d" % i: "RewardChoiceItemQuantity%d" % i,
                "RequiredItemId%d" % i: "RequiredItemId%d" % i, "RequiredItemCount%d" % i: "RequiredItemCount%d" % i})


def sql_rows(sql, table):
    m = re.search(r"^INSERT INTO `%s` \((.*?)\) VALUES\n(.*?)(?:\nON DUPLICATE KEY UPDATE.*?)?;$" % table, sql, re.M | re.S)
    cols = [c.strip(" `\n") for c in m.group(1).split(",")]
    out, row, cur, q, depth, i, s = [], [], "", False, 0, 0, m.group(2)
    while i < len(s):
        c = s[i]
        if q:
            if c == "\\":
                cur += s[i:i + 2]; i += 2; continue
            if c == "'":
                q = False
            cur += c
        elif c == "'":
            q = True; cur += c
        elif c == "(":
            depth += 1
            if depth == 1:
                row, cur = [], ""
            else:
                cur += c
        elif c == ")":
            depth -= 1
            if depth == 0:
                row.append(cur.strip()); out.append(dict(zip(cols, row)))
            else:
                cur += c
        elif c == "," and depth == 1:
            row.append(cur.strip()); cur = ""
        elif depth:
            cur += c
        i += 1
    return cols, out


def q(v):
    return "'" + v.replace("\\", "\\\\").replace("'", "\\'") + "'"


def wrap(prefix, items, width=118):
    lines, cur = [], prefix
    for i, it in enumerate(items):
        piece = it + (", " if i < len(items) - 1 else "")
        if len(cur) + len(piece.rstrip()) > width:
            lines.append(cur.rstrip())
            cur = ""
        cur += piece
    lines.append(cur.rstrip())
    return "\n".join(lines)


def upsert(table, cols, rows, key):
    head = wrap("INSERT INTO `%s` (" % table, ["`%s`" % c for c in cols]) + ") VALUES"
    upd = wrap("ON DUPLICATE KEY UPDATE ", ["`%s` = VALUES(`%s`)" % (c, c) for c in cols if c not in key])
    return head + "\n" + ",\n".join(rows) + "\n" + upd + ";"


def objective(v):
    v = int(v or 0)
    if v < 0:
        return -((v + (1 << 32)) & 0x7FFFFFFF)
    return v


def live_text(v):
    return (v or "").replace("$b", "$B")


sql = open(pkg_sql, encoding="utf-8").read()
cols, pkg_rows = sql_rows(sql, "quest_template")
pkg = {int(r["ID"]): r for r in pkg_rows}
_, addon_rows = sql_rows(sql, "quest_template_addon")
addon_cols = list(addon_rows[0].keys())
addon = {int(r["ID"]): r for r in addon_rows}
_, poi_rows = sql_rows(sql, "quest_poi")
_, poi_point_rows = sql_rows(sql, "quest_poi_points")
_, offer_rows = sql_rows(sql, "quest_offer_reward")
_, request_rows = sql_rows(sql, "quest_request_items")
want = set(pkg) | set(NEW)
live = {}
with gzip.open("%s/union/questcache.tsv.gz" % cache_dir, "rt", encoding="utf-8", newline="") as f:
    for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
        if int(r["entry"]) in want:
            live[int(r["entry"])] = r
missing = sorted(want - set(live))
if missing:
    sys.exit("not in the quest cache: %s" % missing)

rows = {}
for e in sorted(want):
    base = dict(pkg.get(e) or pkg[NEW[e]])
    base["ID"] = str(e)
    c = live[e]
    for ck, pk in NUM.items():
        v = c.get(ck) or "0"
        if ck.startswith("RequiredNpcOrGo") and "Count" not in ck:
            v = str(objective(v))
        if ck == "Flags":
            v = str((int(v) & 0xFFFFF) | (int(base["Flags"]) & ~0xFFFFF))
        base[pk] = str(int(float(v)))
    for ck, pk in TEXT.items():
        base[pk] = q(live_text(c.get(ck)))
    rows[e] = base

out = ["-- Azzar Faire restoration, quests layer (generated by refs/parity/tools/azzar_quests.py; do not edit by hand).",
       "-- Source: the CoA client quest cache (hertigservices/ascension-data, captured on the live realms up to 2026-09-04).",
       "-- New live quests: 1650200 Azzar Faire (second intro, Alliance; 1650201 Horde: the faction split is INFERRED, the cache",
       "-- has no race mask), 1650226 Our Star Attraction (Gizmo), 1650265 Facing the A.B.Y.S.S. (Mizzle).",
       ]
vals = []
for e in sorted(rows):
    r = rows[e]
    vals.append("(" + ", ".join(r[c] if r[c] not in ("", None) else "NULL" for c in cols) + ")")
out.append(upsert("quest_template", cols, vals, ("ID",)))
out.append("UPDATE `quest_template` SET `AllowableRaces` = %d WHERE `ID` = 1650200;" % ALLIANCE)
out.append("UPDATE `quest_template` SET `AllowableRaces` = %d WHERE `ID` = 1650201;" % HORDE)

new_addon = []
for e in sorted(NEW):
    a = dict(addon.get(NEW[e], {c: "0" for c in addon_cols}))
    a["ID"] = str(e)
    for k in ("PrevQuestID", "NextQuestID", "ExclusiveGroup", "BreadcrumbForQuestId", "RewardMailTemplateID", "RewardMailDelay",
              "SourceItemCount", "SpecialFlags"):
        if k in a:
            a[k] = "0"
    if e == 1650200:
        a = dict(addon[1650201]); a["ID"] = "1650200"; a["NextQuestID"] = "1650202"
    new_addon.append(a)
out.append("DELETE FROM `quest_template_addon` WHERE `ID` IN (%s);" % ", ".join(str(e) for e in sorted(NEW)))
out.append("INSERT INTO `quest_template_addon` (%s) VALUES\n%s;" % (", ".join("`%s`" % c for c in addon_cols),
           ",\n".join("(" + ", ".join(a[c] for c in addon_cols) + ")" for a in new_addon)))
out.append("-- one intro per character: both share an exclusive group; 1650200 opens 1650202 through NextQuestID.")
out.append("UPDATE `quest_template_addon` SET `ExclusiveGroup` = 1650200 WHERE `ID` IN (1650200, 1650201);")

for table, src in (("quest_offer_reward", offer_rows), ("quest_request_items", request_rows)):
    keys = list(src[0].keys())
    copy = [dict(r, ID="1650200") for r in src if r["ID"] == "1650201"]
    if copy:
        out.append("DELETE FROM `%s` WHERE `ID` = 1650200;" % table)
        out.append("INSERT INTO `%s` (%s) VALUES\n%s;" % (table, ", ".join("`%s`" % k for k in keys),
                   ",\n".join("(" + ", ".join(r[k] for k in keys) + ")" for r in copy)))
for table, src in (("quest_poi", poi_rows), ("quest_poi_points", poi_point_rows)):
    keys = list(src[0].keys())
    copy = [dict(r, QuestID="1650200") for r in src if r["QuestID"] == "1650201"]
    out.append("DELETE FROM `%s` WHERE `QuestID` = 1650200;" % table)
    out.append("INSERT INTO `%s` (%s) VALUES\n%s;" % (table, ", ".join("`%s`" % k for k in keys),
               ",\n".join("(" + ", ".join(r[k] for k in keys) + ")" for r in copy)))

start = [(165611, 1650200)] + [(n, e) for e, n in sorted(STARTERS.items())]
end = [(371902, 1650200)] + [(n, e) for e, n in sorted(ENDERS.items())]
out.append("DELETE FROM `creature_queststarter` WHERE `quest` IN (1650200, 1650226, 1650265);")
out.append("INSERT INTO `creature_queststarter` (`id`, `quest`) VALUES %s;" % ", ".join("(%d, %d)" % x for x in start))
out.append("DELETE FROM `creature_questender` WHERE `quest` IN (1650200, 1650226, 1650265);")
out.append("INSERT INTO `creature_questender` (`id`, `quest`) VALUES %s;" % ", ".join("(%d, %d)" % x for x in end))

CREDITS = {372000: "Scanned", 372001: "Wonka Wonka! Daily Credit", 372022: "A.B.Y.S.S. Daily Credit",
           372025: "Rainbow Race Daily Credit", 372027: "Vertical Ascent Daily Credit", 379164: "A.B.Y.S.S. Credit"}
ccols, crows = sql_rows(sql, "creature_template")
cbase = next(r for r in crows if r["entry"] == "379171")
credit_rows = []
for e, name in sorted(CREDITS.items()):
    r = dict(cbase, entry=str(e), name=q(name))
    credit_rows.append("(" + ", ".join(r[c] for c in ccols) + ")")
out.append("-- Live quest credits without a creature in any source (the CoA caches hold none; the core clears an objective")
out.append("-- whose creature does not exist): invisible credit templates like the package's own (Rainbow Race Credit 379171);")
out.append("-- names INFERRED from the objectives.")
out.append(upsert("creature_template", ccols, credit_rows, ("entry",)))
mcols, mrows = sql_rows(sql, "creature_template_model")
mbase = next(r for r in mrows if r["CreatureID"] == "379171")
out.append("DELETE FROM `creature_template_model` WHERE `CreatureID` IN (%s);" % ", ".join(map(str, sorted(CREDITS))))
out.append("INSERT INTO `creature_template_model` (%s) VALUES\n%s;" % (", ".join("`%s`" % c for c in mcols),
           ",\n".join("(" + ", ".join(dict(mbase, CreatureID=str(e))[c] for c in mcols) + ")" for e in sorted(CREDITS))))
daily = sorted(e for e, r in rows.items() if int(r["Flags"]) & 4096)
out.append("-- Daily quests (live flag 4096) are repeatable in this core's addon flags.")
out.append("UPDATE `quest_template_addon` SET `SpecialFlags` = `SpecialFlags` | 1 WHERE `ID` IN (%s);" % ", ".join(map(str, daily)))
out.append("-- 'Goblin Security Screening' 1650202: Synix's scanner gives the live credit 372000 (the package's own 9997103).")
out.append("UPDATE `smart_scripts` SET `action_param1` = 372000 WHERE `entryorguid` = 371902 AND `source_type` = 0 AND `id` = 2 "
           "AND `action_type` = 33;")
out.append("-- The intro quests' objective is the live Azzar Faire Portal %d (cache: type 22 spellcaster, display 300143); it" % LIVE_PORTAL)
out.append("-- replaces the package's own portal %d at the Stormwind and Orgrimmar Faire tents and casts Portal Effect: Azzar" % PACKAGE_PORTAL)
out.append("-- Faire 364767 (the spell of the package's portal; the cache does not carry spellcaster data). The quest credit for")
out.append("-- using it comes from azzar-faire-items.lua (KillGOCredit).")
gcols, grows = sql_rows(sql, "gameobject_template")
g = dict(next(r for r in grows if r["entry"] == str(PACKAGE_PORTAL)))
g.update({"entry": str(LIVE_PORTAL), "displayId": "300143", "name": "'Azzar Faire Portal'", "AIName": "''", "size": "1"})
out.append(upsert("gameobject_template", gcols, ["(" + ", ".join(g[c] for c in gcols) + ")"], ("entry",)))
ga_cols, ga_rows = sql_rows(sql, "gameobject_template_addon")
ga = dict(next(r for r in ga_rows if r["entry"] == str(PACKAGE_PORTAL)), entry=str(LIVE_PORTAL))
out.append("DELETE FROM `gameobject_template_addon` WHERE `entry` = %d;" % LIVE_PORTAL)
out.append("INSERT INTO `gameobject_template_addon` (%s) VALUES\n(%s);" % (", ".join("`%s`" % c for c in ga_cols), ", ".join(ga[c] for c in ga_cols)))
out.append("UPDATE `gameobject` SET `id` = %d WHERE `id` = %d;" % (LIVE_PORTAL, PACKAGE_PORTAL))

out.append("-- Return portals on the island (coa-db export: 2300730 Portal to Stormwind, display 4396; 2300731 Portal to Orgrimmar,")
out.append("-- display 4395; type 22). They cast the stock Portal Effect: Stormwind 17334 / Orgrimmar 17609 (the models' own")
out.append("-- spells; the export holds no spellcaster data). Position: beside the Faire portal's arrival point (364767), same")
out.append("-- floor (INFERRED: no source places them; checked against the vmaps by azzar-faire-return-portals.json).")
RETURN = [(2300730, 4396, "Portal to Stormwind", 17334, 13812000, -1549.51, -11468.8, 3.79),
          (2300731, 4395, "Portal to Orgrimmar", 17609, 13812001, -1557.51, -11460.8, 3.79)]
rows_t = []
for entry, display, name, spell, *_ in RETURN:
    r = dict(g)
    r.update({"entry": str(entry), "displayId": str(display), "name": q(name), "Data0": str(spell), "AIName": "''", "size": "1"})
    rows_t.append("(" + ", ".join(r[c] for c in gcols) + ")")
out.append(upsert("gameobject_template", gcols, rows_t, ("entry",)))
out.append("DELETE FROM `gameobject_template_addon` WHERE `entry` IN (2300730, 2300731);")
out.append("INSERT INTO `gameobject_template_addon` (%s) VALUES\n%s;" % (", ".join("`%s`" % c for c in ga_cols),
           ",\n".join("(" + ", ".join(dict(ga, entry=str(e))[c] for c in ga_cols) + ")" for e, *_ in RETURN)))
gocols, gorows = sql_rows(sql, "gameobject")
base_spawn = next(r for r in gorows if r["id"] == str(PACKAGE_PORTAL))
import math
spawns = []
for entry, _, name, _, guid, x, y, o in RETURN:
    r = dict(base_spawn)
    r.update({"guid": str(guid), "id": str(entry), "map": "909", "position_x": repr(x), "position_y": repr(y), "position_z": "102.167",
              "orientation": repr(o), "rotation0": "0", "rotation1": "0", "rotation2": "%.6f" % math.sin(o / 2), "rotation3": "%.6f" % math.cos(o / 2)})
    if "Comment" in r:
        r["Comment"] = q(name + " (INFERRED position)")
    spawns.append("(" + ", ".join(r[c] for c in gocols) + ")")
out.append("-- Broken Dreams: the package rings the Faire with nine portals (2310452-2310462) to maps 903/904/907/930/933/940/941/959/")
out.append("-- 967. They belong to the post-shutdown 'Broken Dreams' archive patch (2026-09-06, research), not to the live Faire, and")
out.append("-- their maps hold no spawns in any source: the spawns go.")
out.append("DELETE FROM `gameobject` WHERE `id` BETWEEN 2310452 AND 2310462 AND `map` = 909;")
out.append("DELETE FROM `gameobject` WHERE `guid` IN (13812000, 13812001);")
out.append("INSERT INTO `gameobject` (%s) VALUES\n%s;" % (", ".join("`%s`" % c for c in gocols), ",\n".join(spawns)))
open(out_sql, "w", encoding="utf-8", newline="\n").write("\n".join(out) + "\n")
print("quests", len(rows), "new", sorted(NEW))
