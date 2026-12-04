"""Retail's own spell visuals on the realm's spells: every spell 3.3.5 has that retail still has, cast, flown, landed
and worn as retail shows it.

  python tools/retail_spell_visuals.py build                   which spells, which visuals; the client's table
  python tools/retail_spell_visuals.py pack <archive>          the table into <archive>
  python tools/retail_spell_visuals.py files <archive-stem> [--skip <glob> ...]
                                                               every file the visuals play (models with their skins,
                                                               textures, animations; sounds), fetched and packed

A spell takes retail's visual when retail has the spell under the same id and the same name (a spell retail renamed
or gave another purpose keeps 3.3.5's) and retail plays a visual for it without a condition (SpellXSpellVisual,
DifficultyID 0, no player or unit condition, first by priority). Retail has no ranks: a later rank it does not have
(the realm's spell_ranks; 3.3.5's SkillLineAbility and talents besides), named as its first rank, shows the first
rank's visual; a spell retail renumbered shows the visual of retail's spell of its name in its class family. The
client reads the pairs
(DBFilesClient\\Atherion\\RetailSpellVisual.dbc: spell id, retail visual id) at startup, gives each spell its retail
visual (SpellVisualID 200000 + retail's) and builds the engine's records of it (Retail/Visuals): no 3.3.5 visual is
kept where retail's can be shown.
"""
import collections
import json
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths  # noqa: E402
import retail_files  # noqa: E402
from dbc import StringBlock, build  # noqa: E402

WORK_JSON = os.path.join(paths.WORK, "retail_spell_visuals.json")
TABLE = "DBFilesClient\\Atherion\\RetailSpellVisual.dbc"
# the items retail's effect names of type 1 draw: (retail item id, its ItemDisplayInfoID) a row
ITEM_TABLE = "DBFilesClient\\Atherion\\RetailEffectItem.dbc"
# the GradientEffect rows: id, fourteen params, the flags byte
GRADIENT_TABLE = "DBFilesClient\\Atherion\\RetailGradient.dbc"
# CreatureDisplayInfoGeosetData: display, index, value
GEOSET_TABLE = "DBFilesClient\\Atherion\\RetailDisplayGeosets.dbc"
# which of a spell's visuals a cast shows (client: Retail/Visuals/CastVisual.cpp): retail's rows, the 3.3.5 spells that have another spell's rows, what the rows ask
# the spells that show retail's icon: spell, its name, its active icon's name (WDBC, strings), and the icon files retail names that the game's archives do not
# WeaponTrailModelDef: animation, the weapon's model or 0, the trail: retail's 0x101B9EAF0, the params of a trail that has none
# spell, retail's Speed: where retail's own spell flies its visual's missile and 3.3.5's row has no speed. The client's row alone (retail's 0x101824c10 flies only with one)
SPEED_TABLE = "DBFilesClient\\Atherion\\RetailSpellSpeed.dbc"
TRAIL_DEF_TABLE = "DBFilesClient\\Atherion\\RetailTrailDef.dbc"
ICON_TABLE = "DBFilesClient\\Atherion\\RetailSpellIcon.dbc"
CAST_ROW_TABLE = "DBFilesClient\\Atherion\\RetailCastVisual.dbc"
CAST_ROOT_TABLE = "DBFilesClient\\Atherion\\RetailCastRoot.dbc"
CAST_CONDITION_TABLE = "DBFilesClient\\Atherion\\RetailCastCondition.dbc"
CAST_TREE_TABLE = "DBFilesClient\\Atherion\\RetailCastTree.dbc"
C_NAME = 136
C_VISUAL = 131
C_ATTR = 4
C_SPEED = 47
C_ICON = 133
C_EFFECTS = (71, 72, 73)
C_TRIGGERS = (113, 114, 115)
C_TARGETS_A = (86, 87, 88)
C_TARGETS_B = (89, 90, 91)
BACKSLASH = chr(92)
C_ACTIVE_ICON = 134


def choose_pairs(t, spells, names, visuals, quiet=False):
    """spell id -> (retail visual, how). The rule of the table build_all writes; retail_spell_walk.py reads it, so what it drops shows there. A spell is, in this order:
      "own"         retail's spell of this id and name, by retail's chooser (Conditions.choose). Visual 0 means retail plays nothing: such a spell's row is (spell, 0), but only where 3.3.5
                    shows nothing either. Travel Form 783: retail's row is 0 because its work moved to Stag Form 165961 and the like, which 3.3.5 has not got: it would lose its poof, so it goes on
      "renamed"     retail's spell of this id under another name, where the two are one spell: its rows still name 3.3.5's visual id, or one name holds the other (Soothe Animal, Soothe;
                    Freezing Trap Effect, Freezing Trap; Minor Healthstone, Healthstone). Vanguard on Defensive Stance's id is neither, and goes by the next rule
      "renumbered"  retail's spell of this name in the class family: retail moved it, or gave its id to another spell. Lowest ability first; retail names no successor (inferred)
      "rank"        a later rank retail does not have: the first rank's
      "sibling"     a player's spell the rules above leave: retail's spell of this name, one effect and icon that shows something, in the family where it has one: retail moved the look there (Levitate 1706's to 111759, Shadowfiend 34433's to 132603). docs/ledger/LR38.md
      "lineage"     retail's own record of 3.3.5's visual id. 24734 of the 25407 spells both have keep the id among retail's rows, and 477 of those spells show a record with not one
                    of 3.3.5's kits (Food's visual 51, 409 then, 104405 now): retail remade the kits under the id, so the ids are one lineage and a record of other kits is still it. Not a
                    look retail gives this spell: the walk counts it as a drop
    Anything else keeps 3.3.5's visual, and the walk names it."""
    chosen, renamed, roots = {}, 0, {}
    conditions = Conditions(t, spells)
    for i in range(spells.count):
        sid = spells.u32(i, 0)
        name = spells.str(i, C_NAME).lower()
        if sid not in names:
            continue
        passive_here = spells.u32(i, C_ATTR) & 0x40 and not spells.u32(i, C_VISUAL)
        if names[sid] != name:
            renamed += 1
            if (spells.u32(i, C_VISUAL) and spells.u32(i, C_VISUAL) in {r["SpellVisualID"] for r in visuals.by_spell.get(sid, [])}) or holds_name(names[sid], name):
                how, visual = conditions.choose(sid, visuals)
                if visual and not passive_here:
                    chosen[sid] = (visual, "renamed")
                    roots[sid] = sid
            continue
        how, visual = conditions.choose(sid, visuals)
        roots[sid] = sid
        # a passive that shows nothing here, active in retail (Ardent Defender 31850): retail's aura kit would never leave it. Named by the walk. And nothing is dropped: a row of visual 0 on a
        # spell 3.3.5 shows goes on down the rules
        if how and not (passive_here and visual) and (visual or not spells.u32(i, C_VISUAL)):
            chosen[sid] = (visual, how)
    if not quiet:
        print("  %d spells with conditional rows: %d answered, %d by the state a live answer starts from (the client answers those live: Retail/Visuals/CastVisual.cpp)" % (
            conditions.decided + conditions.undecided, conditions.decided, conditions.undecided))
    plain = {k: v[0] for k, v in chosen.items()}
    for sid, visual, root in renumbered_visuals(t, spells, names, plain, conditions, visuals, quiet):
        chosen[sid] = (visual, "renumbered")
        roots[sid] = root
    for sid, visual, root in carried_visuals(t, spells, names, {k: v[0] for k, v in chosen.items()}, quiet):
        chosen[sid] = (visual, "renumbered")
        roots[sid] = root
    plain = {k: v[0] for k, v in chosen.items()}
    for sid, visual, first in rank_visuals(spells, names, plain, quiet):
        chosen[sid] = (visual, "rank")
        roots[sid] = roots.get(first, first)
    for sid, visual, root in sibling_visuals(t, spells, names, chosen, conditions, visuals, quiet):
        chosen[sid] = (visual, "sibling")
        roots[sid] = root
    for sid, visual in lineage_visuals(t, spells, chosen, visuals, quiet):
        chosen[sid] = (visual, "lineage")
    for sid, visual, first in rank_shared(spells, chosen, quiet):
        chosen[sid] = (visual, "rank")
        roots[sid] = roots.get(first, first)
    chosen[None] = renamed
    chosen["roots"] = roots
    chosen["conditions"] = conditions
    return chosen


def icon_rows(t, spells, chosen, roots):
    """Retail's icon of each spell it has (the root the visual rule found: own, renamed, renumbered, rank), where its name is not the one 3.3.5's SpellIcon names. A row of SpellXSpellVisual
    naming an icon is the chooser's and is not read here: 6 of the spells have one, listed by the walk. Returns [(spell, icon file stem, active icon file stem)], {stem: fdid} of what they need."""
    from retail_items import game_table, listfile_names
    icons = {fdid: os.path.splitext(os.path.basename(path))[0] for fdid, path in listfile_names("interface/icons/").items()}
    table = game_table("SpellIcon")
    own_icon = {table.u32(i, 0): os.path.basename(table.str(i, 1).replace("\\", "/")).lower() for i in range(table.count)}
    misc = {r["SpellID"]: r for r in t["SpellMisc"] if r["DifficultyID"] == 0}
    rows, need, skipped = [], {}, 0
    for i in range(spells.count):
        sid = spells.u32(i, 0)
        # a passive with no visual of its own has an icon all the same: its root stands, the talent's icon shows
        if sid not in roots:
            continue
        row = misc.get(roots[sid])
        icon = icons.get(row["SpellIconFileDataID"]) if row else None
        if not icon:
            skipped += 1
            continue
        active = icons.get(row["ActiveIconFileDataID"], "")
        if icon.lower() == own_icon.get(spells.u32(i, C_ICON), "") and active.lower() == own_icon.get(spells.u32(i, C_ACTIVE_ICON), ""):
            continue
        rows.append((sid, icon, active))
        need[icon] = row["SpellIconFileDataID"]
        if active:
            need[active] = row["ActiveIconFileDataID"]
    print("  %d spells take retail's icon (%d icons), %d with no listed icon keep 3.3.5's" % (len(rows), len(need), skipped))
    return rows, need


def speed_rows(t, spells, chosen, roots, visuals):
    """(spell, retail's speed) where the spell's visual has a missile of a model, 3.3.5's row has no speed and retail's spell has one. 428 more spells have such a visual and no speed in retail
    either: retail flies none for them, and neither does the engine."""
    misc = {r["SpellID"]: r for r in t["SpellMisc"] if r["DifficultyID"] == 0}
    out = []
    for i in range(spells.count):
        sid = spells.u32(i, 0)
        entry = chosen.get(sid)
        if not entry or entry[1] == "lineage" or not entry[0] or spells.f32(i, C_SPEED) > 0:
            continue
        row = misc.get(roots.get(sid, sid))
        record = t["SpellVisual"].get(entry[0])
        if not row or row["Speed"] <= 0 or not record or not record["SpellVisualMissileSetID"]:
            continue
        if any(m["SpellVisualEffectNameID"] for m in visuals.missiles.get(record["SpellVisualMissileSetID"], [])):
            out.append((sid, row["Speed"]))
    print("  %d spells fly retail's missile at retail's speed, the client's row alone" % len(out))
    return out


def client_tables(t, spells, chosen, roots, conditions, visuals, cast=None):
    """Every table of ours the client reads beside the pairs, by its name in the archive: what `pack` writes and check_spellwalk.py compares"""
    cast = cast or cast_tables(t, chosen, roots, conditions, visuals)
    icons, icon_files = icon_rows(t, spells, chosen, roots)
    speeds = speed_rows(t, spells, chosen, roots, visuals)
    trail_defs = [struct.pack("<3I", r["AnimEnumID"], r["ModelFileDataID"], r["WeaponTrailID"]) for r in sorted(t["WeaponTrailModelDef"], key=lambda r: r["ID"])]
    return {CAST_ROW_TABLE: build(24, [struct.pack("<6i", *r) for r in cast["rows"]]), CAST_ROOT_TABLE: build(8, [struct.pack("<2I", *r) for r in cast["roots"]]),
            CAST_CONDITION_TABLE: build(27 * 4, [struct.pack("<27i", *r) for r in cast["conditions"]]), CAST_TREE_TABLE: build(20, [struct.pack("<5i", *r) for r in cast["trees"]]),
            SPEED_TABLE: build(8, [struct.pack("<If", sid, speed) for sid, speed in speeds]), TRAIL_DEF_TABLE: build(12, trail_defs), ICON_TABLE: icon_table(icons)}, icon_files


def icon_table(rows):
    block = StringBlock()
    records = [struct.pack("<3I", sid, block.add("Interface\\Icons\\" + icon), block.add("Interface\\Icons\\" + active) if active else 0) for sid, icon, active in rows]
    return build(12, records, block.bytes())


def cast_tables(t, chosen, roots, conditions, visuals):
    """Retail's rows of each spell with more than one for a cast to choose from (its chooser 0x10178F470, in the client's CastVisual.cpp): what each asks, as a 3.3.5 game can answer it.
    A row asking for an aura or spell only retail has, that its logic needs, can never show here and is left out; a field 3.3.5 has no answer to makes the condition `never`."""
    wanted = {}
    for sid, (visual, how) in chosen.items():
        if how in ("own", "renamed", "renumbered", "rank"):
            wanted.setdefault(roots.get(sid, sid), []).append(sid)
    rows, root_rows, cond_rows, tree_rows, used_conds, used_trees, shown = [], [], {}, {}, set(), set(), set()

    def tree_nodes(tree):
        node = conditions.trees.get(tree)
        if node is None or tree in used_trees:
            return
        used_trees.add(tree)
        tree_rows[tree] = (tree, node["Parent"], node["Operator"], node["Type"], node["Asset"])
        for kid in conditions.tree_children.get(tree, []):
            tree_nodes(kid["ID"])
        if node["Type"] == 2:
            compile_condition(node["Asset"])

    def compile_condition(cid):
        if cid in used_conds:
            return
        used_conds.add(cid)
        r = conditions.pc.get(cid)
        if r is None:
            cond_rows[cid] = [cid, 1] + [0] * 25
            return
        answerable = set(conditions.NEUTRAL) | {"RaceMasks", "Gender", "MinLevel", "MaxLevel", "PowerType", "PowerTypeComp", "PowerTypeValue", "WeaponSubclassMask", "ModifierTreeID", "AuraStacks"}
        never = 0
        for k, v in r.items():
            if k in answerable or v in (0, None, 0.0, "") or (isinstance(v, list) and not any(v)) or conditions.UNSET.get(k) == v:
                continue
            never = 1
        spells4 = (list(r["SpellID"]) + [0] * 4)[:4]
        auras4 = (list(r["AuraSpellID"]) + [0] * 4)[:4]
        stacks4 = (list(r["AuraStacks"]) + [0] * 4)[:4]
        mask = (list(r["RaceMasks"]) + [0, 0])[:2]
        cond_rows[cid] = [cid, never, r["ClassMask"], mask[0], mask[1], r["Gender"], r["WeaponSubclassMask"], r["PowerType"], r["PowerTypeComp"], r["PowerTypeValue"], r["MinLevel"], r["MaxLevel"],
                          r["SpellLogic"]] + spells4 + [r["AuraSpellLogic"]] + auras4 + stacks4 + [r["ModifierTreeID"]]
        if r["ModifierTreeID"]:
            tree_nodes(r["ModifierTreeID"])

    for root, sids in sorted(wanted.items()):
        retail_rows = [r for r in visuals.by_spell.get(root, []) if r["DifficultyID"] == 0 and int(r["Probability"] * 1000) > 0]
        # a cast of a spell that shows something never rolls nothing: retail's rows of visual 0 stand for work done by spells 3.3.5 has not got
        retail_rows = [r for r in retail_rows if r["SpellVisualID"] or not any(chosen[sid][0] for sid in sids)]
        retail_rows = [r for r in retail_rows if not (r["CasterPlayerConditionID"] and conditions.impossible(r["CasterPlayerConditionID"]))
                       and not (r["ViewerPlayerConditionID"] and conditions.impossible(r["ViewerPlayerConditionID"]))]
        if len(retail_rows) < 2 and not any(r["CasterPlayerConditionID"] or r["ViewerPlayerConditionID"] for r in retail_rows):
            continue
        for r in sorted(retail_rows, key=lambda r: r["ID"]):
            caster = -1 if r["CasterUnitConditionID"] or r["ViewerUnitConditionID"] else r["CasterPlayerConditionID"]
            rows.append((root, r["SpellVisualID"], r["Priority"], int(r["Probability"] * 1000), caster, r["ViewerPlayerConditionID"]))
            shown.add(r["SpellVisualID"])
            for cid in (r["CasterPlayerConditionID"], r["ViewerPlayerConditionID"]):
                if cid:
                    compile_condition(cid)
        root_rows.extend((sid, root) for sid in sids if sid != root)
    print("  %d spells choose per cast among %d rows of %d of retail's spells; %d conditions, %d asked what 3.3.5 cannot answer" % (
        len(root_rows) + len({r[0] for r in rows}), len(rows), len({r[0] for r in rows}), len(cond_rows), sum(1 for c in cond_rows.values() if c[1])))
    return {"rows": rows, "roots": sorted(root_rows), "conditions": [cond_rows[c] for c in sorted(cond_rows)], "trees": [tree_rows[n] for n in sorted(tree_rows)], "visuals": shown}


def holds_name(one, other):
    """Whether one name holds the other as whole words: Soothe Animal, Soothe; not Overpower, Nearly Overpowered Blow"""
    short, long_ = sorted((one, other), key=len)
    # a plural is the name: Arcane Missile 7268 is retail's Arcane Missiles 7268
    return bool(short) and bool(re.search(r"(^|\W)%s(e?s)?($|\W)" % re.escape(short), long_))


def sibling_visuals(t, spells, names, chosen, conditions, visuals, quiet=False):
    """What LR38's walk of the lineage rows found: a player's spell whose look retail moved to another id of the same name, effect and icon. A name alone is another spell (Food, Stomp), so a spell of no family takes it only where every such spell shows one visual."""
    import retail_spell_walk as walk
    from retail_items import game_table, listfile_names
    _, player = walk.game_context()
    family = {r["SpellID"]: r["SpellClassSet"] for r in t["SpellClassOptions"]}
    abilities = {r["Spell"] for r in t["SkillLineAbility"]}
    misc = {r["SpellID"]: r for r in t["SpellMisc"] if r["DifficultyID"] == 0}
    effects = collections.defaultdict(set)
    for r in t["SpellEffect"]:
        if r["DifficultyID"] == 0:
            effects[r["SpellID"]].add((r["Effect"], r["EffectAura"]))
    icons = {fdid: os.path.splitext(os.path.basename(path))[0].lower() for fdid, path in listfile_names("interface/icons/").items()}
    table = game_table("SpellIcon")
    own_icon = {table.u32(i, 0): os.path.basename(table.str(i, 1).replace(chr(92), "/")).lower() for i in range(table.count)}
    by_name = collections.defaultdict(list)
    for sid, name in names.items():
        by_name[name].append(sid)
    out = []
    for i in range(spells.count):
        sid = spells.u32(i, 0)
        if sid in chosen or sid not in player or not spells.u32(i, C_VISUAL):
            continue
        fam = spells.u32(i, C_FAMILY)
        mine = {(spells.u32(i, 71 + k), spells.u32(i, 95 + k)) for k in range(3) if spells.u32(i, 71 + k)}
        icon = own_icon.get(spells.u32(i, C_ICON), "")
        matches = []
        for other in sorted(by_name.get(spells.str(i, C_NAME).lower(), []), key=lambda x: (x not in abilities, x)):
            if other == sid or (fam and family.get(other) != fam) or other not in misc or not (effects.get(other, set()) & mine) or icons.get(misc[other]["SpellIconFileDataID"], "") != icon:
                continue
            visual = conditions.choose(other, visuals)[1]
            if visual:
                matches.append((other, visual))
        if not matches or (not fam and len({m[1] for m in matches}) != 1):
            continue
        if matches[0][1] != spells.u32(i, C_VISUAL):
            out.append((sid, matches[0][1], matches[0][0]))
    if not quiet:
        print("  %d player's spells take the look retail moved to another id of their name, effect and icon" % len(out))
    return out


def lineage_visuals(t, spells, chosen, visuals, quiet=False):
    """Retail's own record of a 3.3.5 visual id. A record of no events and no missile is not taken: it would take the spell's look away."""
    records = t["SpellVisual"]
    out = []
    for i in range(spells.count):
        sid, visual = spells.u32(i, 0), spells.u32(i, C_VISUAL)
        if sid in chosen or not visual:
            continue
        record = records.get(visual)
        retail_kits = {e["SpellVisualKitID"] for e in visuals.events.get(visual, [])}
        if record and (retail_kits or record["SpellVisualMissileSetID"]):
            out.append((sid, visual))
    if not quiet:
        print("  %d spells retail no longer names show retail's own record of their 3.3.5 visual id" % len(out))
    return out


def build_all():
    from retail_db2 import Tables
    from retail_items import game_table
    from retail_mounts import Visuals
    t = Tables()
    visuals = Visuals(t)
    spells = game_table("Spell")
    names = {r["ID"]: (r["Name_lang"] or "").lower() for r in t["SpellName"]}
    chosen = choose_pairs(t, spells, names, visuals)
    renamed = chosen.pop(None)
    roots = chosen.pop("roots")
    cast = cast_tables(t, chosen, roots, chosen.pop("conditions"), visuals)
    tables, icon_files = client_tables(t, spells, chosen, roots, None, visuals, cast)
    pairs, files = [(sid, v[0]) for sid, v in chosen.items()], {}
    print("  " + ", ".join("%s %d" % kv for kv in sorted(collections.Counter(v[1] for v in chosen.values()).items())))
    # every visual a spell can show: the table's, a cast's other rows (CastVisual.cpp), what a viewer swaps to, the low violence one
    wanted, pending = set(), [v for _, v in pairs] + list(cast["visuals"])
    while pending:
        visual = pending.pop()
        if visual in wanted or not visual:
            continue
        wanted.add(visual)
        record = t["SpellVisual"].get(visual)
        if record:
            pending.extend((record["HostileSpellVisualID"], record["CasterSpellVisualID"], record["LowViolenceSpellVisualID"]))
    print("  %d visuals with what a cast may choose or a viewer swap to, %d by the table alone" % (len(wanted), len({v for _, v in pairs})))
    for visual in sorted(wanted):
        visuals.visual_files(visual, files)
    voice = player_voice_files(t, visuals, files)
    # the models of retail's special unit effects (a level gained, a mount's poof, a reputation, an achievement ...)
    for special in t["SpellSpecialUnitEffect"]:
        visuals.name_files(t["SpellVisualEffectName"].get(special["SpellVisualEffectNameID"]), files)
    # what retail's kits show while a display is worn: every creature's and item's state kit
    for table in ("CreatureDisplayInfo", "ItemDisplayInfo"):
        for row in t[table]:
            if row["StateSpellVisualKitID"]:
                visuals.kit_files(row["StateSpellVisualKitID"], files)
    rows = [struct.pack("<2I", sid, visual) for sid, visual in sorted(pairs)]
    items = {i: visuals.item_display(i) for i in visuals.effect_items}
    item_rows = [struct.pack("<2I", i, d) for i, d in sorted(items.items()) if d]
    geosets = [struct.pack("<3I", r["CreatureDisplayInfoID"], r["GeosetIndex"], r["GeosetValue"])
               for r in sorted(t["CreatureDisplayInfoGeosetData"], key=lambda r: r["ID"])]
    gradients = []
    for g in sorted(t["GradientEffect"], key=lambda r: r["ID"]):
        # the flags byte as retail's 0x10007C060 turns it: 2 -> 1, 1 -> 2, 4, 8
        flags = int(g["Field_8_1_0_28440_015"] or 0)
        byte = (1 if flags & 2 else 0) | (2 if flags & 1 else 0) | (4 if flags & 4 else 0) | (8 if flags & 8 else 0)
        params = [g[k] for k in ("Colors0_r", "Colors0_g", "Colors0_b", "Colors1_r", "Colors1_g", "Colors1_b", "Colors2_r",
                                 "Colors2_g", "Colors2_b", "Alpha1", "Alpha2", "EdgeColor_r", "EdgeColor_g", "EdgeColor_b")]
        gradients.append(struct.pack("<I14fI", g["ID"], *params, byte))
    out = {"client_tables": {name: data.hex() for name, data in tables.items()}, "icon_files": icon_files,
           "table": build(8, rows).hex(), "items": build(8, item_rows).hex(), "gradients": build(64, gradients).hex(), "geosets": build(12, geosets).hex(), "files": {str(k): v for k, v in sorted(files.items())},
           "spells": len(pairs), "visuals": len({v for _, v in pairs}), "renamed": renamed,
           "conditional": visuals.conditional}
    os.makedirs(paths.WORK, exist_ok=True)
    with open(WORK_JSON, "w", encoding="utf-8") as f:
        json.dump(out, f)
    print("%d spells take retail's visual (%d visuals, %d root files); %d renamed or repurposed keep 3.3.5's; "
          "%d conditional visuals not chosen" % (out["spells"], out["visuals"], len(files), renamed, visuals.conditional))


class Conditions:
    """Retail's conditional visuals (SpellXSpellVisual's CasterPlayerConditionID) answered as 3.3.5 answers them: a
    spell or aura retail added (none 3.3.5's Spell.dbc has) is never known or worn, the caster's class is the spell's
    (SkillLineAbility's ClassMask); a condition on anything else (race, a 3.3.5 spell or aura, a unit or viewer
    condition, ...) is left undecided and the spell keeps the old choice (its first visual without a condition).
    Rows are taken by priority as of_spell takes them; PlayerCondition's logic words as retail's: bit 16 + i negates
    entry i, then entries fold left by 2-bit operators (1 and, 2 or)."""

    NEUTRAL = {"ID", "Failure_description_lang", "Flags", "WeaponSubclassMask", "ContentTuningID", "SpellLogic",
               "AuraSpellLogic", "SpellID", "AuraSpellID", "AuraStacks", "ClassMask"}
    UNSET = {"Gender": -1, "NativeGender": -1, "MinExpansionLevel": -1, "MaxExpansionLevel": -1,
             "ChrSpecializationIndex": -1, "ChrSpecializationRole": -1, "PowerType": -1, "MaxExpansionTier": -1,
             "MinExpansionTier": -1}

    def __init__(self, t, spells):
        from retail_items import game_table
        self.pc = t["PlayerCondition"]
        self.own = {spells.u32(i, 0) for i in range(spells.count)}
        self.class_of = {}
        abilities = game_table("SkillLineAbility")
        for i in range(abilities.count):
            spell, mask = abilities.u32(i, 2), abilities.u32(i, 4)
            if spell and mask:
                self.class_of[spell] = self.class_of.get(spell, 0) | mask
        self.roots = rank_roots()
        self.decided = self.undecided = 0
        self.trees = t["ModifierTree"]
        self.tree_children = {}
        for row in self.trees:
            self.tree_children.setdefault(row["Parent"], []).append(row)

    @staticmethod
    def logic(word, results):
        results = [r ^ bool((word >> (16 + i)) & 1) for i, r in enumerate(results)]
        out = results[0]
        for i in range(1, len(results)):
            op = (word >> (2 * (i - 1))) & 3
            if op == 1:
                out = out and results[i]
            elif op == 2:
                out = out or results[i]
        return out

    def known(self, ids, word):
        """None when a 3.3.5 spell is asked (only the game knows), else the logic over 'never'"""
        if not any(ids):
            return True
        if any(x and x in self.own for x in ids):
            return None
        return self.logic(word, [False if x else True for x in ids])

    def met(self, cid, spell):
        r = self.pc.get(cid)
        if r is None:
            return None
        for k, v in r.items():
            if k in self.NEUTRAL or v in (0, None, 0.0, ""):
                continue
            if isinstance(v, list) and not any(v):
                continue
            if self.UNSET.get(k) == v:
                continue
            return None
        if r["ClassMask"]:
            mask = self.class_of.get(spell) or self.class_of.get(self.roots.get(spell, spell), 0)
            if not mask:
                return None
            if mask & ~r["ClassMask"] == 0:
                pass
            elif mask & r["ClassMask"] == 0:
                return False
            else:
                return None
        spells_ok = self.known(r["SpellID"], r["SpellLogic"])
        auras_ok = self.known(r["AuraSpellID"], r["AuraSpellLogic"])
        if spells_ok is None or auras_ok is None:
            return None
        return spells_ok and auras_ok

    def tree(self, tree_id):
        """A ModifierTree as a character with no form and no aura answers it: type 8 is an aura worn, type 2 a player condition; True, False or None for what only the live
        game knows. Operator 4 all of the children, 8 any of them; a leaf's Operator 2 is 'is', 3 'is not' (read from the rows of the spells' own trees)."""
        node = self.trees.get(tree_id)
        if node is None:
            return None
        kids = self.tree_children.get(tree_id, [])
        if node["Type"] == 0:
            answers = [self.tree(k["ID"]) for k in kids]
            if node["Operator"] == 4:
                return False if False in answers else (None if None in answers else True)
            return True if True in answers else (None if None in answers else False)
        if node["Type"] == 8 and node["Asset"]:
            value = False
        elif node["Type"] == 2:
            value = self.base_state(node["Asset"], 0)
        else:
            return None
        if value is None:
            return None
        return (not value) if node["Operator"] == 3 else value

    def base_state(self, cid, spell):
        """A PlayerCondition for a character of the spell's class in no form, wearing no aura, knowing no spell the condition asks: what shows before anything is answered live."""
        r = self.pc.get(cid)
        if r is None:
            return None
        verdicts = []
        for k, v in r.items():
            if k in self.NEUTRAL or k in ("ModifierTreeID", "AuraStacks") or v in (0, None, 0.0, ""):
                continue
            if isinstance(v, list) and not any(v):
                continue
            if self.UNSET.get(k) == v:
                continue
            return None
        if r["ClassMask"]:
            mask = self.class_of.get(spell) or self.class_of.get(self.roots.get(spell, spell), 0)
            if not mask or (mask & ~r["ClassMask"] and mask & r["ClassMask"]):
                return None
            if mask & r["ClassMask"] == 0:
                return False
        for ids, word in ((r["SpellID"], r["SpellLogic"]), (r["AuraSpellID"], r["AuraSpellLogic"])):
            if any(ids):
                live = [x for x in ids if x]
                verdicts.append(self.logic(word, [False] * len(live)))
        if r["ModifierTreeID"]:
            verdicts.append(self.tree(r["ModifierTreeID"]))
        if False in verdicts:
            return False
        return None if None in verdicts else True

    def impossible(self, cid):
        """Whether the condition can never be true in this game: it needs an aura or spell only retail has, by its logic, with every 3.3.5 one free to go either way"""
        r = self.pc.get(cid)
        if r is None:
            return True
        for ids, word in ((r["SpellID"], r["SpellLogic"]), (r["AuraSpellID"], r["AuraSpellLogic"])):
            live = [x for x in ids if x]
            if not live:
                continue
            open_ = [i for i, x in enumerate(live) if x in self.own]
            for bits in range(1 << len(open_)):
                results = [False] * len(live)
                for k, i in enumerate(open_):
                    results[i] = bool(bits >> k & 1)
                if self.logic(word, results):
                    break
            else:
                return True
        return False

    def answer(self, row, spell):
        """True / False / None of one row. A caster's unit condition goes to the live game; a viewer's player condition is asked of the same base state."""
        if row["CasterUnitConditionID"] or row["ViewerUnitConditionID"]:
            return None
        verdicts = [self.base_state(row[k], spell) for k in ("CasterPlayerConditionID", "ViewerPlayerConditionID") if row[k]]
        if False in verdicts:
            return False
        return None if None in verdicts else True

    def choose(self, spell, visuals):
        """(how, visual) by retail's chooser 0x10178F470: among the rows of the map's difficulty (0 here) that are met, the highest Priority holding a row of Probability above 0,
        and each of those by its Probability: the table keeps the likeliest, lowest id on a tie (a roll per cast is the client's: CastVisual.cpp). ("", 0) when retail has no
        row; ("own", 0) when retail's choice is to show nothing."""
        rows = [r for r in visuals.by_spell.get(spell, []) if r["DifficultyID"] == 0]
        if not rows:
            return "", 0
        conditional = any(r["CasterPlayerConditionID"] or r["ViewerPlayerConditionID"] or r["CasterUnitConditionID"] or r["ViewerUnitConditionID"] for r in rows)
        met, open_rows = [], []
        for r in rows:
            verdict = self.answer(r, spell)
            if verdict is None:
                open_rows.append(r)
            elif verdict and int(r["Probability"] * 1000) > 0:
                met.append(r)
        if not met and not open_rows:
            return "", 0
        pool = met or open_rows
        top = max(r["Priority"] for r in pool)
        pool = sorted((r for r in pool if r["Priority"] == top), key=lambda r: (-r["Probability"], r["ID"]))
        if conditional:
            if met:
                self.decided += 1
            else:
                self.undecided += 1
        return "own", pool[0]["SpellVisualID"]


C_FAMILY = 208

# CreatureSoundData's columns a kit's unit sound (effect type 10) reads (retail's 0x101bb1c80), and its custom attacks
VOICE_COLUMNS = ("SoundExertionID", "SoundExertionCriticalID", "SoundInjuryID", "SoundInjuryCriticalID",
                 "SoundInjuryCrushingBlowID", "SoundDeathID", "SoundStunID", "SoundStandID", "SoundFootstepID",
                 "SoundAggroID", "SoundWingFlapID", "SoundWingGlideID", "SoundAlertID", "SoundJumpStartID",
                 "SoundJumpEndID", "SoundPetAttackID", "SoundPetOrderID", "SoundPetDismissID", "BirthSoundID",
                 "SpellCastDirectedSoundID", "SubmergeSoundID", "WindupSoundID", "WindupCriticalSoundID",
                 "ChargeSoundID", "ChargeCriticalSoundID", "BattleShoutSoundID", "BattleShoutCriticalSoundID",
                 "TauntSoundID")


def player_voice_files(t, visuals, files):
    """the files of every player body's own sounds a kit can play (a Battle Shout's shout): each ChrModel's display
    sound data (the display's SoundID, else its model's), its columns, custom attacks and fidgets"""
    cdi, cmd, csd = t["CreatureDisplayInfo"], t["CreatureModelData"], t["CreatureSoundData"]
    fidgets = {}
    for r in t["CreatureSoundFidget"]:
        fidgets.setdefault(r["CreatureSoundDataID"], []).append(r["Fidget"])
    kits = set()
    for model in t["ChrModel"]:
        display = cdi.get(model["DisplayID"])
        if not display:
            continue
        sound_id = display["SoundID"] or (cmd.get(display["ModelID"]) or {}).get("SoundID", 0)
        for sid in (sound_id, (csd.get(sound_id) or {}).get("CreatureSoundDataIDPet", 0)):
            data = csd.get(sid)
            if not data:
                continue
            kits.update(data[c] for c in VOICE_COLUMNS if data[c])
            kits.update(k for k in data["CustomAttack"] if k)
            kits.update(k for k in fidgets.get(sid, []) if k)
    before = len(files)
    for kit in sorted(kits):
        visuals.sound_files(kit, files)
    print("  %d player voice sound kits, %d files" % (len(kits), len(files) - before))
    return len(kits)


KIND = {2: "damage", 9: "damage", 17: "damage", 31: "damage", 58: "damage", 121: "damage", 10: "heal", 67: "heal", 75: "heal", 136: "heal", 3: "dummy", 64: "trigger", 140: "trigger",
        142: "trigger", 148: "trigger", 30: "energize", 62: "energize", 137: "energize", 28: "summon", 41: "summon", 56: "summon", 87: "summon", 104: "summon", 105: "summon", 106: "summon",
        107: "summon", 112: "summon", 27: "area", 179: "area"}
AURA_EFFECTS = {6, 35, 65, 119, 128, 129, 143, 174}
# implicit targets of an area (SharedDefines' Targets, the ids retail keeps): a splash's damage is not a star's
AREA_TARGETS = {8, 15, 16, 20, 24, 28, 29, 30, 31, 33, 34, 37, 54, 56, 61, 104, 108, 110}


def kinds_of(effects, targets=None):
    """A spell's role by its effects: damage, heal (each "area" when it lands on an area), an aura, a dummy, a trigger, energize, a summon, an area (3.3.5's persistent area aura 27
    and retail's areatrigger 179 alike: Blizzard 42940 to 190356's 64981); any other effect by its number (a created item matches a created item so: no class of its own)"""
    out = set()
    for n, e in enumerate(effects):
        if not e:
            continue
        kind = "aura" if e in AURA_EFFECTS else KIND.get(e, "effect %d" % e)
        if kind in ("damage", "heal") and targets and n < len(targets) and set(targets[n]) & AREA_TARGETS:
            kind += " area"
        out.add(kind)
    return out


def spell_kinds(spells, i):
    """kinds_of a 3.3.5 Spell.dbc row, its targets A and B"""
    return kinds_of([spells.u32(i, c) for c in C_EFFECTS], [(spells.u32(i, a), spells.u32(i, b)) for a, b in zip(C_TARGETS_A, C_TARGETS_B)])


def live_spells(t):
    """The spells retail gives a player today: a class's SkillLineAbility, a specialization's SpecializationSpells, a talent of a class's tree (a TraitDefinition on a node of a tree
    that TraitTreeLoadout gives a specialization; Fire Ward 320813's tree 751, of TraitSystemID 12, is not one). SkillLineAbility alone lacks Fireball 133 and Arcane Blast 30451"""
    live = {r["Spell"] for r in t["SkillLineAbility"]}
    live |= {r["SpellID"] for r in t["SpecializationSpells"]}
    class_trees = {r["TraitTreeID"] for r in t["TraitTreeLoadout"]}
    nodes = {r["ID"] for r in t["TraitNode"] if r["TraitTreeID"] in class_trees}
    entries = {r["TraitNodeEntryID"] for r in t["TraitNodeXTraitNodeEntry"] if r["TraitNodeID"] in nodes}
    definitions = {r["TraitDefinitionID"] for r in t["TraitNodeEntry"] if r["ID"] in entries}
    live |= {r["SpellID"] for r in t["TraitDefinition"] if r["ID"] in definitions}
    live.discard(0)
    return live


class RenumberContext:
    """What renumber_order reads of retail's tables"""

    def __init__(self, t):
        from retail_items import game_table, listfile_names
        self.live = live_spells(t)
        flagged = {r["SpellID"] for r in t["SpellClassOptions"] if any(r["SpellClassMask"])}
        # a player's spell: given to a class (SkillLineAbility, a specialization or a class tree), or carrying the class's own family flags (SpellClassMask), as no creature's does
        self.player = self.live | flagged | {r["Spell"] for r in t["SkillLineAbility"]}
        self.shown = {}
        for r in t["SpellXSpellVisual"]:
            if r["DifficultyID"] == 0:
                self.shown.setdefault(r["SpellID"], set()).add(r["SpellVisualID"])
        self.stock = set(game_table("SpellVisual").ids())
        self.effects = {}
        self.targets = {}
        for r in t["SpellEffect"]:
            if r["DifficultyID"] == 0:
                self.effects.setdefault(r["SpellID"], []).append(r["Effect"])
                self.targets.setdefault(r["SpellID"], []).append(tuple(r["ImplicitTarget"]))
        self.triggers = {}
        for r in t["SpellEffect"]:
            if r["DifficultyID"] == 0 and r["EffectTriggerSpell"]:
                self.triggers.setdefault(r["SpellID"], []).append(r["EffectTriggerSpell"])
        icons = listfile_names("interface/icons/")
        # a passive (SpellMisc.Attributes[0] & 0x40): a talent that procs is not its proc's buff (Backdraft 196406, the buff 117828)
        self.passive = {r["SpellID"] for r in t["SpellMisc"] if r["DifficultyID"] == 0 and r["Attributes"] and r["Attributes"][0] & 0x40}
        self.icon = {r["SpellID"]: os.path.splitext(os.path.basename(icons.get(r["SpellIconFileDataID"], "")))[0].lower() for r in t["SpellMisc"] if r["DifficultyID"] == 0}

    def kinds(self, spell):
        return kinds_of(self.effects.get(spell, ()), self.targets.get(spell, ()))

    def chain_kinds(self, spell):
        """the kinds of what `spell` triggers, one step"""
        out = set()
        for child in self.triggers.get(spell, ()):
            out |= self.kinds(child)
        return out


def renumber_order(candidates, ctx, mine, kinds, icon, component=False, passive=False):
    """Which of retail's spells of a name stands for a 3.3.5 spell it lacks. First a spell retail still gives a player, with rows, of this spell's role by its own effects
    (`kinds`): so a component keeps a component's look (Holy Shock's damage ranks take 25912, its heals 25914, Tranquility's ticks 157982, not the cast's 20473 or 740); then one
    of its role through the spells it triggers (Frostbolt 116, a missile trigger, is the damage 228597). Then a player's spell of the same icon with a look retail made (a visual
    3.3.5 never had: Starfall's stars to 191037); then one showing this spell's own visual id (Seal of Command 20375 to 41469's 7992, where the lowest id, 29385, is Inner Fire's
    base); then the same icon; then the lowest id. A creature's spell with a new look (Greater Heal's 87779, Commanding Shout's 225998), or a player's of another icon (Greater
    Heal's 289666), doesn't win. Retail's own chooser (0x10178F470) walks one spell's rows only: this rank is ours. docs/ledger/LR46.md"""
    def key(x):
        rows = ctx.shown.get(x, ())
        live = x in ctx.live and bool(rows)
        direct = renumber_role(ctx, x, kinds, passive)
        # a component (a spell another 3.3.5 spell triggers) is matched by its own effects alone: through a trigger, Starfall's dummy 53196 would be the cast 191034 that triggers 50286
        # a live cast of a dummy alone does its work by script, whatever 3.3.5's effects: Conjure Refreshment 190336 for 58660's created item
        chained = direct or (not component and (bool(kinds & ctx.chain_kinds(x)) or (x in ctx.live and ctx.kinds(x) == {"dummy"})))
        same_icon = bool(icon) and ctx.icon.get(x) == icon
        # the live spell of the role, with rows first; one with none ends the search with none (renumbered_visuals): retail's answer for this role is no look
        return (not (x in ctx.live and direct), not rows, not (live and chained), not chained, not (x in ctx.player and same_icon and any(v not in ctx.stock for v in rows)),
                not (mine and mine in rows), not same_icon, x)
    return sorted(candidates, key=key)


def renumber_role(ctx, x, kinds, passive=False):
    """Whether retail's spell `x` does what a 3.3.5 spell does, by its own effects, a passive for a passive, a buff for a buff"""
    return (not kinds or bool(kinds & ctx.kinds(x))) and (x in ctx.passive) == passive


def renumbered_visuals(t, spells, names, chosen, conditions, visuals, quiet=False):
    """Retail renumbered class abilities (Lightning Bolt 403 is 188196): a spell whose id retail does not have shows
    the visual of retail's spell of the same name in the same class family (SpellClassOptions' SpellClassSet = 3.3.5's
    SpellFamilyName), in renumber_order's order. Retail's own chooser (0x10178F470, SpellCastVisual_C.cpp) walks one spell's SpellXSpellVisual rows and never another
    spell's: which retail spell stands for an id it lacks is this layer's, not retail's. docs/ledger/LR46.md"""
    family = {r["SpellID"]: r["SpellClassSet"] for r in t["SpellClassOptions"]}
    ctx = RenumberContext(t)
    from retail_items import game_table
    icon_table = game_table("SpellIcon")
    own_icon = {icon_table.u32(i, 0): os.path.basename(icon_table.str(i, 1).replace(BACKSLASH, "/")).lower() for i in range(icon_table.count)}
    by_name = {}
    for sid, name in names.items():
        if family.get(sid):
            by_name.setdefault((name, family[sid]), []).append(sid)
    triggered = {spells.u32(i, c) for i in range(spells.count) for c in C_TRIGGERS} - {0}
    out = []
    for i in range(spells.count):
        sid = spells.u32(i, 0)
        fam = spells.u32(i, C_FAMILY)
        if sid in chosen or (sid in names and names[sid] == spells.str(i, C_NAME).lower()) or not fam:
            continue
        mine = spells.u32(i, C_VISUAL)
        kinds = spell_kinds(spells, i)
        # a component: another 3.3.5 spell triggers it, or 3.3.5 shows nothing for it (Starfall's dummies 53196 to 53198, cast by the aura's script, not its trigger field)
        component = sid in triggered or not mine
        passive = bool(spells.u32(i, C_ATTR) & 0x40)
        named = by_name.get((spells.str(i, C_NAME).lower(), fam), [])
        candidates = renumber_order(named, ctx, mine, kinds, own_icon.get(spells.u32(i, C_ICON), ""), component, passive)
        for retail in candidates:
            role = renumber_role(ctx, retail, kinds, passive)
            # a component takes only a spell of its role: never the cast's look (Starfall's dummies 53196 to 53198, none of whose role shows anything)
            if component and not role:
                continue
            visual = conditions.choose(retail, visuals)[1]
            # a spell with no rows ends nothing, but the live spell of this role showing nothing is retail's answer: none (Death Coil's cast 47541, its look is the damage 47632's).
            # A creature's copy with no rows goes by (Lightning Shield's 27635 before 192109's 51256)
            if not visual:
                if role and retail in ctx.live:
                    break
                continue
            # a passive that shows nothing in 3.3.5 is not that spell: Rampage 29801 and 57499 took an active spell's aura kit, 349, whose AnimKit 28311 holds Stun over the whole
            # body for as long as the passive lasts
            if visual and (spells.u32(i, C_VISUAL) or not spells.u32(i, C_ATTR) & 0x40):
                out.append((sid, visual, retail))
                break
    if not quiet:
        print("  %d spells retail renumbered show the visual of retail's spell of their name and class" % len(out))
    return out


def carried_visuals(t, spells, names, chosen, quiet=False):
    """A cast retail keeps under its own id and name, live, with no row of its own, where 3.3.5 shows one: its look is the one its name twin the realm also casts carries (Death Coil
    47541: the damage 47632's 169069, so the cast doesn't show the old 10755 beside it). A component (triggered, or shown nothing by 3.3.5) is left as it is. docs/ledger/LR46.md"""
    ctx = RenumberContext(t)
    family = {r["SpellID"]: r["SpellClassSet"] for r in t["SpellClassOptions"]}
    by_name = {}
    for sid, name in names.items():
        if family.get(sid):
            by_name.setdefault((name, family[sid]), []).append(sid)
    triggered = {spells.u32(i, c) for i in range(spells.count) for c in C_TRIGGERS} - {0}
    out = []
    for i in range(spells.count):
        sid = spells.u32(i, 0)
        if sid in chosen or sid not in ctx.live or ctx.shown.get(sid) or not spells.u32(i, C_VISUAL) or sid in triggered or names.get(sid) != spells.str(i, C_NAME).lower():
            continue
        kinds, passive = spell_kinds(spells, i), bool(spells.u32(i, C_ATTR) & 0x40)
        # a twin of the cast's role: Penance's cast 47540 is no damage bolt 47666, nor Death Coil's 47541 the damage 47632 (each keeps its own pick)
        # and a look retail made: a creature's old copy (Death Coil's 52375, 10755) is no twin to carry
        twins = sorted(x for x in by_name.get((names[sid], family.get(sid)), []) if x != sid and chosen.get(x) and chosen[x] not in ctx.stock and renumber_role(ctx, x, kinds, passive))
        if twins:
            out.append((sid, chosen[twins[0]], twins[0]))
    # A dummy cast whose look is its parts': the live spell of the name and role has no row, no player's spell of that role has one, and the realm casts the parts, each with its
    # own retail look (Death Coil 47541, 49892 to 49895, 62900 to 62904: the damage 47632's 169069 and the heal 47633's 169063 are the coil; the cast's old 10755 put a second one
    # beside it). By retail the cast shows nothing: none, the row written as 0. Penance's 47540 has a player's dummy with a look, 186720's 38966, and keeps it
    taken = {x[0] for x in out}
    for i in range(spells.count):
        sid = spells.u32(i, 0)
        name = spells.str(i, C_NAME).lower()
        if sid in chosen or sid in taken or not spells.u32(i, C_VISUAL) or sid in triggered or spell_kinds(spells, i) != {"dummy"}:
            continue
        named = by_name.get((name, spells.u32(i, C_FAMILY)), [])
        live_bare = [x for x in named if x in ctx.live and not ctx.shown.get(x) and ctx.kinds(x) == {"dummy"}]
        player_dummy = [x for x in named if x in ctx.player and ctx.shown.get(x) and "dummy" in ctx.kinds(x)]
        parts = [x for x in named if chosen.get(x) and ctx.kinds(x) & {"damage", "heal"}]
        if live_bare and not player_dummy and parts:
            out.append((sid, 0, live_bare[0]))
    if not quiet:
        print("  %d live casts with no row of their own show the look their name twin carries, or none where their parts carry it" % len(out))
    return out


def rank_shared(spells, chosen, quiet=False):
    """A later rank takes its first rank's pick when their effects are of one role: the name rule had picked for each rank alone, so 96 later ranks took another spell's look
    (Fear 6213, 6215 the aura's alone, where rank 1 and retail play the cast's kits; Greater Heal's ranks the old 57 where rank 1, 2060, shows retail's 67439). A rank retail has
    itself ("own", "renamed") keeps its own. docs/ledger/LR46.md"""
    from retail_items import game_table
    stock_visuals = set(game_table("SpellVisual").ids())
    roots = rank_roots()
    index = {spells.u32(i, 0): i for i in range(spells.count)}
    out = []
    for sid, first in sorted(roots.items()):
        mine, theirs = chosen.get(sid), chosen.get(first)
        if sid not in index or first not in index or not theirs or (mine and mine[1] in ("own", "renamed")):
            continue
        # only a look retail made: a first rank with its own old look, or none, gives way to the rank's own pick (Hunter's Mark 53338 keeps the live look; Pummel 6554, 6555 aren't
        # 13491's, an item's, whose row is old)
        if not theirs[0] or theirs[1] == "lineage" or theirs[0] in stock_visuals:
            continue
        if spell_kinds(spells, index[sid]) != spell_kinds(spells, index[first]):
            continue
        if not mine or mine[0] != theirs[0]:
            out.append((sid, theirs[0], first))
    if not quiet:
        print("  %d later ranks take their first rank's pick, their roles one" % len(out))
    return out


def rank_roots():
    """The realm's rank chains (its spell_ranks: azerothcore-wotlk data/sql/base/db_world/spell_ranks.sql; 3.3.5's
    SkillLineAbility and talents where it names none): each later rank's first rank."""
    import re
    from retail_items import game_table
    roots = {}
    path = os.path.join(paths.CORE, "data", "sql", "base", "db_world", "spell_ranks.sql")
    if os.path.exists(path):
        text = open(path, encoding="utf-8").read()
        for first, spell, rank in re.findall(r"\((\d+),(\d+),(\d+)\)", text):
            if int(rank) > 1 and first != spell:
                roots[int(spell)] = int(first)
    prev = {}
    abilities = game_table("SkillLineAbility")
    for i in range(abilities.count):
        spell, later = abilities.u32(i, 2), abilities.u32(i, 8)
        if spell and later and later != spell:
            prev.setdefault(later, spell)
    talents = game_table("Talent")
    for i in range(talents.count):
        ranks = [talents.u32(i, 4 + r) for r in range(9)]
        for r in range(1, 9):
            if ranks[r] and ranks[r - 1]:
                prev.setdefault(ranks[r], ranks[r - 1])
    for spell in prev:
        if spell in roots:
            continue
        root, seen = spell, set()
        while root in prev and root not in seen:
            seen.add(root)
            root = prev[root]
        roots[spell] = root
    return roots


def rank_visuals(spells, names, chosen, quiet=False):
    """Retail kept only a spell's first rank (it has no ranks): a later rank retail does not have, named as its first
    rank, shows the visual retail gives the first rank."""
    own = {spells.u32(i, 0): spells.str(i, C_NAME).lower() for i in range(spells.count)}
    out = []
    for spell, root in sorted(rank_roots().items()):
        if spell in chosen or root not in chosen:
            continue
        if spell in own and own[spell] == own.get(root):
            out.append((spell, chosen[root], root))
    if not quiet:
        print("  %d later ranks show their first rank's retail visual" % len(out))
    return out


def load():
    with open(WORK_JSON, encoding="utf-8") as f:
        return json.load(f)


def effect_items():
    """The item table and files for every effect name of Type 1, not only those of the visuals build_all walked: the
    kits the later packs reached (state kits, chains, effects) name items the table never held, so their effects drew
    nothing (RetailVisuals.log, TASKS second 21)."""
    from retail_db2 import Tables
    from retail_mounts import Visuals
    t = Tables()
    visuals = Visuals(t)
    files = {}
    for name in t["SpellVisualEffectName"]:
        if name["Type"] == 1:
            visuals.name_files(name, files)
    items = {i: visuals.item_display(i) for i in visuals.effect_items}
    data = load()
    data["items"] = build(8, [struct.pack("<2I", i, d) for i, d in sorted(items.items()) if d]).hex()
    data["files"].update({str(k): v for k, v in files.items()})
    with open(WORK_JSON, "w", encoding="utf-8") as f:
        json.dump(data, f)
    print("%d items, %d with a display, %d files" % (len(items), sum(1 for d in items.values() if d), len(files)))


def pack(archive):
    import retail_cdn
    import storm
    from retail_items import held_names
    data = load()
    retail_cdn.fetch(data["icon_files"].values())
    # this pack stands in for its deployed self, so what only that holds goes in again: a rebuild against it lost its icons (LR38)
    import glob
    held = held_names([x for pattern in (os.path.join(paths.GAME_DATA, "Atherion", "*.MPQ"), os.path.join(paths.GAME_DATA, "*.MPQ"), os.path.join(paths.GAME_DATA, "enUS", "*.MPQ"))
                       for x in glob.glob(pattern) if os.path.basename(x).lower() != os.path.basename(archive).lower()])
    icons = [("Interface\\Icons\\%s.blp" % stem, retail_cdn.read(fdid)) for stem, fdid in sorted(data["icon_files"].items())
             if ("interface\\icons\\%s.blp" % stem).lower() not in held]
    print("  %d of %d icons not in the game's archives go in the table's pack" % (len(icons), len(data["icon_files"])))
    storm.write_archive(archive, icons + [(name, bytes.fromhex(table)) for name, table in data["client_tables"].items()] + [(TABLE, bytes.fromhex(data["table"])), (ITEM_TABLE, bytes.fromhex(data["items"])),
                                   (GRADIENT_TABLE, bytes.fromhex(data["gradients"])),
                                   (GEOSET_TABLE, bytes.fromhex(data["geosets"]))])
    print("%s: %s, %s" % (archive, TABLE, ITEM_TABLE))


def pack_files(stem, skip=()):
    from retail_items import held_names, write_part
    data = load()
    held = held_names(skip)
    closure = retail_files.Closure()
    for fdid, ext in data["files"].items():
        closure.add(int(fdid), ext)
    failed = closure.fetch()
    if failed:
        print("  %d files the CDN could not give -- encrypted for keys nobody published, or none (first: %s)" % (
            len(failed), sorted(failed.items())[:3]))
    limit = 3_800_000_000
    part, batch, size = 1, [], 0
    for fdid, ext in sorted(closure.files.items()):
        if retail_files.name(fdid, ext).lower() in held:
            continue
        src = retail_files.source(fdid, ext)
        if not src:
            continue
        length = os.path.getsize(src)
        if batch and size + length > limit:
            write_part(stem, part, batch)
            part, batch, size = part + 1, [], 0
        batch.append((fdid, ext, src))
        size += length
    if batch:
        write_part(stem, part, batch)


def main():
    args = sys.argv[1:]
    if args[:1] == ["build"]:
        build_all()
    elif args[:1] == ["effect-items"]:
        effect_items()
    elif args[:1] == ["pack"] and len(args) >= 2:
        pack(args[1])
    elif args[:1] == ["files"] and len(args) >= 2:
        pack_files(args[1], args[args.index("--skip") + 1:] if "--skip" in args else [])
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
