"""The caster's animation against retail's resolution: a cast of both hands goes to one hand's (0x10192cd40), a segment's fallback is admitted by its config flags (0x101930610);
and which retail spell stands for a 3.3.5 spell retail lacks (retail_spell_visuals.renumber_order). docs/ledger/LR46.md. spell_anim_census.py counts the asks of the 403 class
abilities on every playable body; a client's read is client/Tools/Parity/spells/anim_hands.lua, which this does not replace.
"""
import os
import re

import common

ANIMKIT = os.path.join(common.CLIENT, "WoW", "Source", "Retail", "Visuals", "AnimKit.cpp")
UNIT = os.path.join(common.CLIENT, "WoW", "Source", "Object", "ObjectClient", "Unit_C.cpp")
HANDS = "a two-handed cast played whole, not by its hand (0x10192cd40)"
ADMISSION = "a segment's fallback played where retail's admission refused it (0x101930610)"
NONE = "no sequence on the body at all, nor down its chain (the data's)"

# (3.3.5 spell, the visual the real rule (choose_pairs) must give it, None for none, why)
RENUMBER_CASES = (
    (42897, 68226, "Arcane Blast: the live 30451 over a lower id (18091's 268)"),
    (20375, 7992, "Seal of Command: its own visual over 29385's Inner Fire base"),
    (42842, 64829, "Frostbolt: the live 116, its damage through its missile trigger"),
    (48823, 123106, "Holy Shock's damage rank: 25912, not the cast 20473"),
    (48821, 123105, "Holy Shock's heal rank: 25914"),
    (48825, 83729, "Holy Shock's cast 20473"),
    (44203, 38303, "Tranquility's tick: the heal 157982, not the channel 740"),
    (50288, 189726, "Starfall's star: the damage 191037, not the cast 191034"),
    (50294, None, "Starfall's splash: an area's damage, which no retail spell of the name is"),
    (53196, None, "Starfall's dummy: its role's spell shows nothing, and it takes no other role's"),
    (53654, 82688, "Beacon of Light's heal 53652, not the aura 53563"),
    (48063, 67439, "Greater Heal's rank: rank 1's pick, 2060's"),
    (47440, 246, "Commanding Shout: its own look, not a creature's 225998"),
    (43010, 290, "Fire Ward: 320813 is of no class tree"),
    (26363, 51256, "Lightning Shield's proc: 192109, past the creature's 27635 with no rows"),
    (48819, 49838, "Consecration's rank: rank 1's areatrigger, the role of 3.3.5's area aura"),
    (6215, 40209, "Fear's rank: rank 1's cast"),
    (58660, 38590, "Conjure Refreshment: the live 190336, a dummy cast, over 43988"),
    (45284, 166682, "Lightning Bolt's overload: its own, not the main cast's 155029"),
    (34414, None, "Mutilate's hit: retail's live hits 5374, 27576 show nothing, so not 291354's"),
    (42940, 64981, "Blizzard: retail's areatrigger is the role of 3.3.5's persistent area aura"),
    (54274, 19684, "Backdraft's buff: the proc buff 117828, not the passive talent 196406 with no rows"),
    (12536, 74728, "Clearcasting's buff: 263725, not the passive 79684"),
    (7268, 65623, "Arcane Missile: retail's same id, Arcane Missiles, a plural of the name"),
    (7269, 65623, "Arcane Missiles' bolt rank: rank 1 7268's retail pick"),
    (53338, 185587, "Hunter's Mark: rank 1's old look doesn't override the rank's retail pick"),
    (6554, 190605, "Pummel: not 13491's old row, an item's rank 1 by spell_ranks"),
    (47541, None, "Death Coil's cast: none, as retail's 47541 has no row and its parts 47632, 47633 carry the coil"),
    (49895, None, "Death Coil's rank: none, the same"),
    (47540, 38966, "Penance's cast keeps its own pick (sibling 186720's 38966), not the damage bolt 47666's 70783"),
    (33750, 39858, "a live cast with no row of its own takes the look of its twin of the same role"),
)


def rule_cases(rsv):
    """The real rule, retail_spell_visuals.choose_pairs on the game's Spell.dbc, against RENUMBER_CASES: faults"""
    from retail_db2 import Tables
    from retail_items import game_table
    from retail_mounts import Visuals
    t = Tables()
    chosen = rsv.choose_pairs(t, game_table("Spell"), {r["ID"]: (r["Name_lang"] or "").lower() for r in t["SpellName"]}, Visuals(t), quiet=True)
    faults = []
    for spell, wants, why in RENUMBER_CASES:
        got = chosen.get(spell)
        got = got[0] if got and got[0] else None
        if got != wants:
            faults.append("%d shows %s, not %s: %s" % (spell, got, wants, why))
    return faults


def mutated_module(text, name):
    """retail_spell_visuals from a changed source, as its own module"""
    import importlib.util
    import types
    module = types.ModuleType(name)
    module.__file__ = os.path.join(common.TOOLS, "retail_spell_visuals.py")
    exec(compile(text, module.__file__, "exec"), module.__dict__)
    return module


def causes(text):
    """{cause: spells} of a census's printed table"""
    out = {}
    for m in re.finditer(r"^\s*(\d+) spells\s+(\d+) rows  (.+)$", text, re.M):
        out[m.group(3).strip()] = int(m.group(1))
    return out


def run(result, shared):
    import sys
    sys.path.insert(0, common.TOOLS)
    import spell_anim_census as census
    import retail_spell_visuals as rsv
    animkit, unit = common.read_text(ANIMKIT).replace("\r\n", "\n"), common.read_text(UNIT).replace("\r\n", "\n")
    rules = census.source_rules(animkit, unit)
    for name in ("hands", "hands base", "admission"):
        if not rules[name]:
            result.fault("the client does not hold retail's rule: " + name)
    for fault in census.admission_faults(census.code_of(animkit)):
        result.fault(fault)
    kit_call = "segment.m_anim = HandVariant(unit, segment.m_anim, now);"
    admit_call = "int32_t admitted = SegmentAdmitted(model, config != nullptr, configFlags, segment.m_anim);"
    cases = [
        ("the kit's hand variant taken out", "hands", (animkit.replace(kit_call, ""), unit)),
        ("the kit's hand variant commented out", "hands", (animkit.replace(kit_call, "// " + kit_call), unit)),
        ("a wrong row of the hand table", "hands", (animkit.replace("{ 1294, 1118, 1148 }", "{ 1294, 1148, 1118 }"), unit)),
        ("the dev switch on by default", "hands", (animkit.replace("uint32_t g_animOld = 0;", "uint32_t g_animOld = 1;"), unit)),
        ("the base path's hand variant taken out", "hands base", (animkit, unit.replace("Retail::HandVariant(this, uint32_t(kit->m_animID)", "(uint32_t(kit->m_animID)"))),
        ("the admission taken out", "admission", (animkit.replace(admit_call, "int32_t admitted = 0;"), unit)),
        ("the admission commented out", "admission", (animkit.replace(admit_call, "int32_t admitted = 0; // " + admit_call), unit)),
        ("a wrong mask", "admission", (animkit.replace("ADMISSION_FLAGS = 0xC00D8;", "ADMISSION_FLAGS = 0xC0058;"), unit)),
        ("a missing config row admitted", "admission", (animkit.replace("if (!configFound) {\n        return 2;", "if (!configFound) {\n        return 0;"), unit)),
        ("an unresolved animation left out under 0x10", "admission", (animkit.replace("return (configFlags & ADMISSION_FLAGS & 0x10) ? 2 : 1;", "return 1;"), unit)),
        ("a skipped segment never ending its kit", "admission", (animkit.replace("s.m_state == 2 || s.m_skipped", "s.m_state == 2"), unit)),
        ("a skipped segment still scheduled", "admission", (animkit.replace("if ((kit.m_flags & 0x88) || segment.m_skipped) {", "if ((kit.m_flags & 0x88)) {"), unit)),
    ]
    for label, name, texts in cases:
        if texts == (animkit, unit):
            result.fault("mutation did not apply: " + label)
        elif census.source_rules(*texts)[name]:
            result.fault("mutation not seen: " + label)
        else:
            result.note("mutation seen: " + label)
    # the renumber rule as the pipeline runs it, and four changes to its source that must fail it
    for fault in rule_cases(rsv):
        result.fault(fault)
    source = common.read_text(os.path.join(common.TOOLS, "retail_spell_visuals.py")).replace("\r\n", "\n")
    for label, old, new in (("the lowest id first", "    return sorted(candidates, key=key)", "    return sorted(candidates)"),
                            ("the component's role stop taken out", "            if component and not role:\n                continue\n", ""),
                            ("the live role's no-look stop taken out", "                if role and retail in ctx.live:\n                    break\n", ""),
                            ("the ranks' shared pick taken out", "    for sid, visual, first in rank_shared(spells, chosen, quiet):", "    for sid, visual, first in []:"),
                            ("areatrigger 179 not an area", '27: "area", 179: "area"}', '27: "area"}'),
                            ("a passive matched to a buff", "and (x in ctx.passive) == passive", ""),
                            ("a plural not the name", "(e?s)?", ""),
                            ("the carried look taken out", "    for sid, visual, root in carried_visuals(t, spells, names, {k: v[0] for k, v in chosen.items()}, quiet):", "    for sid, visual, root in []:"),
                            ("a dummy cast's parts not carrying its look", "        if live_bare and not player_dummy and parts:", "        if False:"),
                            ("a carried look of another role", "chosen[x] not in ctx.stock and renumber_role(ctx, x, kinds, passive))", "chosen[x] not in ctx.stock)"),
                            ("a first rank's old look shared", "        if not theirs[0] or theirs[1] == \"lineage\" or theirs[0] in stock_visuals:", "        if not theirs[0]:")):
        if old not in source:
            result.fault("mutation did not apply: " + label)
            continue
        seen = rule_cases(mutated_module(source.replace(old, new, 1), "rsv_mutated"))
        if seen:
            result.note("mutation seen: %s fails %d of %d cases" % (label, len(seen), len(RENUMBER_CASES)))
        else:
            result.fault("mutation not seen: " + label)
    # every file the deployed table can make the client load is in an archive; with the archive holding the most of them taken out, the walk must fail
    closure = os.path.join(common.TOOLS, "spell_pack_closure.py")
    code, text = common.run_tool([closure])
    line = next((l for l in text.split("\n") if l.startswith("visuals")), text[-200:])
    if code:
        result.fault("the visual table's closure is not all in the archives: " + line)
    else:
        result.note("closure: " + line)
    code, text = common.run_tool([closure, "--mutate"])
    if code != 1:
        result.fault("mutation not seen: spell_pack_closure.py --mutate passes")
    else:
        result.note("mutation seen: the closure without its largest archive fails")
    tool = os.path.join(common.TOOLS, "spell_anim_census.py")
    out = os.path.join(common.WORK, "spellanim")
    code, text = common.run_tool([tool, "--out", out])
    found = causes(text)
    if code or "resolutions" not in text:
        result.fault("spell_anim_census.py read nothing: " + text[-300:])
        return
    for name in (HANDS, ADMISSION, NONE):
        if name in found:
            result.fault("%s: %d of the 403 class abilities" % (name, found[name]))
    result.note(" ".join(l.strip() for l in text.split("\n") if l.startswith(("asks", "rules")))[:300])
    # the census must see what the rules fix, with the client's rules taken out, and a body with no Stand and no casts
    code, text = common.run_tool([tool, "--out", out, "--mutate", "source"])
    found = causes(text)
    if code or found.get(HANDS, 0) < 1 or found.get(ADMISSION, 0) < 1:
        result.fault("spell_anim_census.py --mutate source does not see the hands and the admission: %s" % found)
    else:
        result.note("mutation seen, census: rules out: hands %d, admission %d of the 403" % (found[HANDS], found[ADMISSION]))
    code, text = common.run_tool([tool, "--out", out, "--mutate", "bodies"])
    if code or causes(text).get(NONE, 0) < 1:
        result.fault("spell_anim_census.py --mutate bodies does not see a body with nothing to play")
    else:
        result.note("mutation seen, census: bodies without Stand and casts: %d abilities" % causes(text)[NONE])
