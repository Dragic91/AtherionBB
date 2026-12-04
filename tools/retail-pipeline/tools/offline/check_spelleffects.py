"""Each model a realm spell's kits hang: the sequence the code asks against retail's 0x101977180, and the machine after it against 0x101981060 and 0x1019FE780's switch. Docs: docs/ledger/LR38.md.
# The walk is pipeline/tools/spell_effect_walk.py; a client's read of what the same models do is pipeline/tools/spell_effect_read.py, which this does not replace: this reads files and source, not a running model.
"""
import os
import re

import common


def source_faults(text_effect, text_object, text_visuals, text_world=None):
    """What must stand in the source, each fact taken from retail's address. Returns faults; check_mutations below replaces each with a wrong value and must see it."""
    faults = []
    body = re.search(r"void CEffect::CreateModelFromEffect\(.*?\n\}", text_effect, re.S)
    if not body or "EffectStartAnim" not in body.group(0):
        faults.append("CEffect::CreateModelFromEffect does not ask EffectStartAnim (0x101977180)")
    start = re.search(r"int32_t EffectStartAnim\(.*?\n\}", text_visuals, re.S)
    if not start or "HasSequence(127)" not in start.group(0) or "HasSequence(0) ? 0 : 158" not in start.group(0):
        faults.append("EffectStartAnim is not 0x101977180's order: StartAnimID, 127, 0, 158")
    hold = re.search(r"int32_t EffectHoldAnim\(.*?\n\}", text_visuals, re.S)
    if not hold or "m_flags & 0x20" not in hold.group(0) or "HasSequence(158) ? 158 : 0" not in hold.group(0):
        faults.append("EffectHoldAnim is not 0x101981060's order: AnimID, kit flag 0x20, 158, 0")
    handler = re.search(r"void CGObject_C::AuraEffectHandler\(.*?\n\}", text_object, re.S)
    if not handler or "EffectHoldAnim" not in handler.group(0):
        faults.append("AuraEffectHandler does not take EffectHoldAnim")
    switch = re.search(r"switch \(data\.m_kitType\) \{(.*?)default:", text_object, re.S)
    if not switch:
        faults.append("the kit type switch is gone")
    else:
        for kind in (4, 7):
            case = re.search(r"case %d:(.*?)break;" % kind, switch.group(1), re.S)
            if not case or "AuraEffectHandler" not in case.group(1):
                faults.append("kit type %d does not go by 0x101981060 (0x1019FE780's switch)" % kind)
    for name, text, count in (("OnSpellEffectClear, AuraEffectHoldHandler, EffectOnceHandler", text_object, 3),):
        if text.count("Retail::EffectDecays(effect, effect->m_model)") != count:
            faults.append("%s: %d of %d test Decay's own row (0x10197d1f0, 0x101976170)" % (name, text.count("Retail::EffectDecays(effect, effect->m_model)"), count))
    decays = re.search(r"bool EffectDecays\(.*?\n\}", text_visuals, re.S)
    if not decays or "EffectHasDecay(model)" not in decays.group(0):
        faults.append("EffectDecays does not ask EffectHasDecay for a retail effect (0x10197d1f0, 0x101976170)")
    if "m_meshReleased = 1" not in text_effect:
        faults.append("CEffect::MoveToDestroyList does not take a released effect's mesh off (0x10197A170): a ground spell stands frozen on its last frame")
    if text_world is not None and text_world.count("lit && !model->m_meshReleased") != 2:
        faults.append("the world's culls set a released effect's mesh to draw again: CullEntitys, CullEntitysInterior")
    gate = re.search(r"bool RaidGateOn\(.*?\n\}", text_visuals, re.S)
    if not gate or "type == 2 && raid" not in gate.group(0) or "type == 2 || type == 1" not in gate.group(0):
        faults.append("RaidGateOn is not 0x101855ec0 and 0x101855f50: a raid's map in a raid; a raid's or dungeon's map in a group")
    # a state kit's placed row, and types 3 and 7 with no spell: 0x101941670, 0x1019FE780's switch
    wear = re.search(r"void WearStateKit\(.*?\n\}", text_visuals, re.S)
    if not wear or "AuraEffectHandler" not in wear.group(0) or "LoopEffectHandler" in wear.group(0):
        faults.append("WearStateKit's placed row does not go by 0x101981060 (0x101941670)")
    if switch:
        for kind, handler_name in ((3, "EffectOnceHandler"), (7, "AuraEffectHandler")):
            case = re.search(r"case %d:(.*?)break;" % kind, switch.group(1), re.S)
            # a spell is asked only on the stock path of LR55's switch (stockKit), never of a retail kit
            if not case or handler_name not in case.group(1) or ("if (spell)" in case.group(1) and "stockKit" not in case.group(1)):
                faults.append("kit type %d asks for a spell before its callback: 0x1019FE780's switch does not" % kind)
    return faults


def stock_faults(text_effect, text_object, text_visuals, text_unit):
    """LR55: with retailSpells off a kit and an effect of 3.3.5's own go by the stock client's code (the tree's first import, 29496667), each named here. Returns faults"""
    faults = []
    start = re.search(r"int32_t EffectStartAnim\(.*?\n\}", text_visuals, re.S)
    if not start or not re.search(r"if \(StockEffect\(effect\)\) \{\s*return 0;", start.group(0)):
        faults.append("a stock effect does not start on Stand (stock CreateModelFromEffect, 0x006F7680)")
    decays = re.search(r"bool EffectDecays\(.*?\n\}", text_visuals, re.S)
    if not decays or "StockEffect(effect) ? model->HasSequence(159) != 0" not in decays.group(0):
        faults.append("a stock effect's end does not test 159 alone")
    handler = re.search(r"void CGObject_C::AuraEffectHandler\(.*?\n\}", text_object, re.S)
    if not handler or not re.search(r"if \(Retail::StockEffect\(effect\)\) \{.*?m_flags & 0x20.*?SetBoneSequence\(0xFFFFFFFF, 0,.*?HasSequence\(158\).*?return;", handler.group(0), re.S):
        faults.append("a stock effect does not hold as stock's AuraEffectHandler (kit flag 0x20: 0, else 158)")
    switch = re.search(r"switch \(data\.m_kitType\) \{(.*?)default:", text_object, re.S)
    case4 = switch and re.search(r"case 4:(.*?)break;", switch.group(1), re.S)
    case7 = switch and re.search(r"case 7:(.*?)break;", switch.group(1), re.S)
    case3 = switch and re.search(r"case 3:(.*?)break;", switch.group(1), re.S)
    if not case4 or "stockKit ? &CGObject_C::LoopEffectHandler" not in case4.group(1):
        faults.append("a stock kit of type 4 does not take stock's LoopEffectHandler")
    if not case7 or not re.search(r"else if \(spell\) \{\s*callback = &CGObject_C::LoopEffectHandler;", case7.group(1)):
        faults.append("a stock kit of type 7 does not take stock's LoopEffectHandler with a spell")
    if not case3 or "if (spell || !stockKit)" not in case3.group(1):
        faults.append("a stock kit of type 3 does not ask for a spell as stock's")
    if "const bool stockKit = Retail::StockKit(data.m_impactVisualKit);" not in text_object:
        faults.append("PlaySpellVisualKit does not ask whether the kit is a stock one")
    if not re.search(r"if \(!Retail::StockEffect\(this\)\) \{\s*this->m_model->m_meshReleased = 1;", text_effect):
        faults.append("a stock effect's mesh is taken off at its release, as stock's is not")
    if "if (parent && !Retail::StockEffect(this) && !parent->HasAttachment(this->m_attachmentId))" not in text_effect:
        faults.append("a stock effect takes retail's attachment chain")
    if "Retail::StockKit(kit) ? uint32_t(kit->m_animID) : Retail::HandVariant(" not in text_unit:
        faults.append("a stock kit's animation goes by retail's hand variant")
    if "effect->AddSpecialEffect(SPECIALEFFECT_MOUNTPOOF, guid, CGObject_C::EffectOnceHandler);" not in text_unit:
        faults.append("the stock mount poof is gone")
    return faults


def lightning_faults(text):
    """Retail's chain, each fact by its address. Takes Lightning.cpp"""
    faults = []
    if "c * color * 4.0" not in text or text.count("tex2D(s") != 3:
        faults.append("the three-texture program is not lightningt1_t2_t3.bls's: three samples, the vertex, by 4")
    if "pointWidth = width + widthStep * t" not in text or text.count("pointWidth = width + widthStep * t") != 2:
        faults.append("the strip does not widen as 0x1011E27C0's width step does, on both of its paths")
    if "this->m_flipOffsetV = fmodf(this->m_flipOffsetV + 1.0f" not in text or "flipScaleV" not in text:
        faults.append("a sheet of V frames does not step as 0x1011DFD50's +220 by +228")
    if "-this->m_flipOffsetV" not in text:
        faults.append("the sheet's offset never reaches the draw: 0x1011E27C0's cb1[7]")
    return faults


def run(result, shared):
    import spell_effect_walk as walk
    root = os.path.join(common.CLIENT, "WoW", "Source")
    effect = common.read_text(os.path.join(root, "Object", "ObjectClient", "Effect_C.cpp"))
    objects = common.read_text(os.path.join(root, "Object", "ObjectClient", "Object_C.cpp"))
    visuals = common.read_text(os.path.join(root, "Retail", "Visuals", "SpellVisuals.cpp"))
    world = common.read_text(os.path.join(root, "WorldClient", "World.cpp"))
    for fault in source_faults(effect, objects, visuals, world):
        result.fault(fault)
    unit = common.read_text(os.path.join(root, "Object", "ObjectClient", "Unit_C.cpp"))
    for fault in stock_faults(effect, objects, visuals, unit):
        result.fault(fault)
    stock_cases = [
        ("a stock effect starting on Birth", (effect, objects, visuals.replace("if (StockEffect(effect)) {\n        return 0;", "if (StockEffect(effect)) {\n        return 127;").replace("if (StockEffect(effect)) {\r\n        return 0;", "if (StockEffect(effect)) {\r\n        return 127;"), unit)),
        ("a stock effect's end by retail's Decay test", (effect, objects, visuals.replace("StockEffect(effect) ? model->HasSequence(159) != 0", "StockEffect(effect) ? EffectHasDecay(model)"), unit)),
        ("a stock kit of type 4 on retail's handler", (effect, objects.replace("stockKit ? &CGObject_C::LoopEffectHandler", "stockKit ? &CGObject_C::AuraEffectHandler"), visuals, unit)),
        ("a stock mesh released", (re.sub(r"if \(!Retail::StockEffect\(this\)\) \{(\s*)this->m_model->m_meshReleased = 1;", r"if (true) {\1this->m_model->m_meshReleased = 1;", effect), objects, visuals, unit)),
        ("a stock effect on retail's chain", (effect.replace("if (parent && !Retail::StockEffect(this) && ", "if (parent && "), objects, visuals, unit)),
        ("a stock kit's hand variant", (effect, objects, visuals, unit.replace("Retail::StockKit(kit) ? uint32_t(kit->m_animID) : ", ""))),
    ]
    for label, texts in stock_cases:
        if texts == (effect, objects, visuals, unit):
            result.fault("mutation did not apply: " + label)
        elif stock_faults(*texts):
            result.note("mutation seen: " + label)
        else:
            result.fault("mutation not seen: " + label)
    lightning = common.read_text(os.path.join(common.CLIENT, "WoW", "Common", "Lightning.cpp"))
    for fault in lightning_faults(lightning):
        result.fault(fault)
    for label, wrong in (("three samples without the 4", lightning.replace("c * color * 4.0", "c * color")),
                         ("the strip at its start's width", lightning.replace("pointWidth = width + widthStep * t", "pointWidth = width")),
                         ("a sheet that never steps", lightning.replace("this->m_flipOffsetV = fmodf(this->m_flipOffsetV + 1.0f", "this->m_flipOffsetV = fmodf(this->m_flipOffsetV + 0.0f + 0.0f * 1.0f")),
                         ("a sheet's offset left out", lightning.replace("-this->m_flipOffsetV", "0.0f"))):
        if lightning_faults(wrong):
            result.note("mutation seen: " + label)
        else:
            result.fault("mutation not seen: " + label)
    # the check can fail: each fact replaced by a wrong one
    cases = [
        ("CreateModelFromEffect back to its attach's own animation", (effect.replace("Retail::EffectStartAnim(effect, model)", "Retail::AttachAnim(effect->m_attachRec)"), objects, visuals)),
        ("Birth out of the start's order", (effect, objects, visuals.replace("if (model->HasSequence(127)) {", "if (model->HasSequence(0)) {"))),
        ("the hold back to the first sequence", (effect, objects.replace("uint32_t(Retail::EffectHoldAnim(effect, effect->m_model))", "sequenceId"), visuals)),
        ("a precast's kit back to the same sequence for ever", (effect, objects.replace("stockKit ? &CGObject_C::LoopEffectHandler : &CGObject_C::AuraEffectHandler;", "stockKit ? &CGObject_C::LoopEffectHandler : &CGObject_C::LoopEffectHandler;"), visuals)),
        ("a once's end with no test of Decay's row", (effect, objects.replace(" && Retail::EffectDecays(effect, effect->m_model)", "", 1), visuals)),
        ("a released mesh left to the world's cull", (effect.replace("m_meshReleased = 1", "m_meshReleased = 0"), objects, visuals)),
        ("a cull that draws a released mesh", (effect, objects, visuals, world.replace("lit && !model->m_meshReleased", "lit", 1))),
        ("a raid's test answering always", (effect, objects, visuals.replace("type == 2 && raid", "raid"))),
        ("a placed state row back to its first clip for ever", (effect, objects, visuals.replace("0x200, &CGObject_C::AuraEffectHandler", "0x200, &CGObject_C::LoopEffectHandler"))),
        ("type 7 asking for a spell", (effect, objects.replace("if (!stockKit) {", "if (spell) {", 1), visuals)),
    ]
    for label, texts in cases:
        if source_faults(*texts):
            result.note("mutation seen: " + label)
        else:
            result.fault("mutation not seen: " + label)
    if walk.source_rule(effect) != "retail":
        result.fault("spell_effect_walk.py reads the source's rule as another's")
    result.cannot("that the models move: spell_effect_read.py on a client's Logs/EffectWatch.log")
    result.cannot("retail's speed by duration (attach Flags 128, 0x101977180's +96 - +94): the walk counts the rows, the code does not take it")
