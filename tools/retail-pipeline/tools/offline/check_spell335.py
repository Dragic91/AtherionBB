"""Every one of 3.3.5's 49,839 Spell.dbc rows shows its own 3.3.5 look with retailSpells 0 (docs/ledger/LR55.md): the table the client holds after its load -- Spell.dbc as the chain gives it, its
appendices (DBFilesClient\\Atherion\\Spell*.dbc) applied in the client's order, and nothing of RetailSpellVisual/Icon/Speed.dbc since SpellVisualsSynthesize asks them only with the switch on -- against
the stock table, field by field (SpellVisualID[0], [1], SpellIconID, ActiveIconID, Speed). The switch's own code is read: off by default, every saved value ignored. A client's
Logs/RetailVisuals.log line (its digest of every row) is compared when one is given. It proves itself each run by mutations it must catch.
"""
import os
import re
import struct

import common
from dbc import Dbc

BSL = common.BSL
STOCK_ROWS = 49839
FIELDS = (("SpellVisualID[0]", 131), ("SpellVisualID[1]", 132), ("SpellIconID", 133), ("ActiveIconID", 134), ("Speed", 47))
DIGEST_COLUMNS = (0, 131, 132, 133, 134, 47)
RETAIL_VISUAL_BASE = 200000
SOURCE = os.path.join(common.CLIENT, "WoW", "Source", "Retail", "Visuals", "SpellVisuals.cpp")
DEV_SOURCE = os.path.join(common.CLIENT, "WoW", "Source", "Retail", "Visuals", "VisualsDev.cpp")


def rows_of(table):
    """id -> the digest's six words of each row"""
    return {table.u32(i, 0): tuple(table.u32(i, c) for c in DIGEST_COLUMNS) for i in range(table.count)}


def client_table(stock, appendices):
    """What g_spellDB holds after the load with the switch off: the stock rows, each appendix's row replacing the row of its id or added (WowClientDB_Common::LoadAppendix, in order)"""
    out = dict(stock)
    for rows in appendices:
        out.update(rows)
    return out


def with_switch_on(table, pairs_visual, pairs_icon, pairs_speed, icon_ids):
    """The same table as GiveSpellsRetailVisuals and GiveSpellsRetailIcons leave it, for the count of what the switch changes (their rules, SpellVisuals.cpp)"""
    out = dict(table)
    for sid, visual, low in pairs_visual:
        if sid in out:
            row = list(out[sid])
            row[1] = RETAIL_VISUAL_BASE + visual if visual else 0
            row[2] = RETAIL_VISUAL_BASE + low if visual and low else 0
            out[sid] = tuple(row)
    for sid, speed in pairs_speed:
        if sid in out:
            row = list(out[sid])
            row[5] = speed
            out[sid] = tuple(row)
    for sid, icon, active in pairs_icon:
        if sid in out and icon:
            row = list(out[sid])
            row[3] = icon_ids.setdefault(icon, len(icon_ids) + 1000000)
            row[4] = icon_ids.setdefault(active, len(icon_ids) + 1000000) if active else 0
            out[sid] = tuple(row)
    return out


def judge_rows(stock, client):
    """Each stock row's five fields in the client's table against stock's: (rows equal, faults)"""
    faults = []
    equal = 0
    for sid, want in stock.items():
        have = client.get(sid)
        if have is None:
            faults.append("spell %d: not in the client's table" % sid)
            continue
        wrong = [name for k, (name, _) in enumerate(FIELDS) if have[k + 1 if k < 4 else 5] != want[k + 1 if k < 4 else 5]]
        if wrong:
            faults.append("spell %d: %s not 3.3.5's (%s against %s)" % (sid, ", ".join(wrong), have[1:], want[1:]))
        else:
            equal += 1
    return equal, faults


def digest(table):
    """SpellRowsDigest's fold (SpellVisuals.cpp): each row's FNV-1a over its six words, summed modulo 2^32"""
    total = 0
    for words in table.values():
        h = 2166136261
        for byte in struct.pack("<6I", *words):
            h = ((h ^ byte) * 16777619) & 0xFFFFFFFF
        total = (total + h) & 0xFFFFFFFF
    return total


def source_faults(text, dev):
    """The switch as LR55 writes it: off by default, on only by the command line, the three tables read only when on, the saved value put back"""
    faults = []
    code = re.sub(r"//[^\n]*", "", text)
    if not re.search(r"\bbool g_retailSpells = false;", code):
        faults.append("g_retailSpells is not false by default")
    if not re.search(r"g_retailSpells = RetailSpellsAsked\(\);", code):
        faults.append("the switch is not read from the command line alone")
    if not re.search(r'"-retailSpells"', re.sub(r"//[^\n]*", "", dev)):
        faults.append("RetailSpellsAsked does not ask for -retailSpells")
    synth = re.search(r"void SpellVisualsSynthesize\(\) \{(.*?)\n\}", code, re.S)
    if not synth:
        faults.append("no SpellVisualsSynthesize")
        return faults
    body = synth.group(1)
    if not re.search(r"if \(g_retailSpells\) \{\s*GiveSpellsRetailVisuals\(\);\s*GiveSpellsRetailIcons\(\);\s*\}", body):
        faults.append("SpellVisualsSynthesize gives 3.3.5's spells retail's visuals or icons with the switch off")
    if body.count("GiveSpellsRetailVisuals();") != 1 or body.count("GiveSpellsRetailIcons();") != 1:
        faults.append("GiveSpellsRetailVisuals / GiveSpellsRetailIcons asked more than once in the load")
    if code.count("GiveSpellsRetailVisuals();") != 1 or code.count("GiveSpellsRetailIcons();") != 1:
        faults.append("GiveSpellsRetailVisuals / GiveSpellsRetailIcons asked outside the load's guard")
    register = re.search(r"void RetailSpellsRegister\(\) \{(.*?)\n\}", code, re.S)
    if not register or 'var->Set(g_retailSpells ? "1" : "0", true' not in register.group(1) or '"retailSpells"' not in register.group(1):
        faults.append("cvar retailSpells is not put back to the build's value (a saved 1 would stand)")
    if not re.search(r"if \(!g_retailSpells && ::g_spellMissileMotionDB\.GetRecord\(motion\.m_id\)\) \{\s*continue;", body):
        faults.append("retail's missile motions replace 3.3.5's scripts of the same id with the switch off")
    if not re.search(r"if \(!g_retailSpells \|\| !g_spellSpecialUnitEffectDB\.GetRecord", body):
        faults.append("retail's special unit effects are built with the switch off")
    return faults


def read_pairs(chain, name, width):
    data = chain.read("DBFilesClient" + BSL + "Atherion" + BSL + name)
    if data is None or data[:4] != b"WDBC":
        return None
    count, fields, size, _ = struct.unpack_from("<4I", data, 4)
    if fields != width or size != width * 4 or count > 1000000:
        return None
    return [struct.unpack_from("<%dI" % width, data, 20 + i * size) for i in range(count)]


def client_log_line():
    """The client's own digest, when a log is given (ATHERION_RETAILVISUALS_LOG) or the game folder holds one: (rows, digest, retail) or None"""
    path = os.environ.get("ATHERION_RETAILVISUALS_LOG") or os.path.join(common.GAME, "Logs", "RetailVisuals.log")
    if not os.path.exists(path):
        return None, path
    with open(path, encoding="latin-1") as f:
        m = re.search(r"retailSpells (\d): (\d+) spell rows, digest ([0-9a-f]{8}), (\d+) naming a retail visual", f.read())
    if not m:
        return None, path
    return (int(m.group(1)), int(m.group(2)), int(m.group(3), 16), int(m.group(4))), path


def run(result, shared):
    chain = shared.chain
    where = chain.where()
    key = ("DBFilesClient" + BSL + "Spell.dbc").lower()
    index = where.get(key, -1)
    if index < 0:
        result.fault("the chain holds no DBFilesClient\\Spell.dbc")
        return
    source_archive = chain.order[index]
    if os.sep + "Atherion" + os.sep in source_archive or os.path.basename(source_archive).lower() == "retail-game.mpq":
        result.fault("Spell.dbc comes from an Atherion pack (%s), not 3.3.5's own patch" % source_archive)
    result.note("Spell.dbc from %s" % os.path.relpath(source_archive, common.GAME))
    stock_table = Dbc(chain.read("DBFilesClient" + BSL + "Spell.dbc"))
    stock = rows_of(stock_table)
    if len(stock) != STOCK_ROWS:
        result.fault("3.3.5's Spell.dbc holds %d rows, not %d" % (len(stock), STOCK_ROWS))
    appendices = []
    for n in range(1, 17):
        name = "Spell.dbc" if n == 1 else "Spell.%d.dbc" % n
        data = chain.read("DBFilesClient" + BSL + "Atherion" + BSL + name)
        if data is None:
            continue
        table = Dbc(data)
        if table.fields != stock_table.fields or table.record_size != stock_table.record_size:
            result.note("appendix %s: not a Spell.dbc appendix, the client skips it" % name)
            continue
        rows = rows_of(table)
        appendices.append(rows)
        result.note("appendix %s: %d rows, %d of them 3.3.5 ids" % (name, len(rows), sum(1 for k in rows if k in stock)))
    client = client_table(stock, appendices)
    equal, faults = judge_rows(stock, client)
    for text in faults[:40]:
        result.fault(text)
    if len(faults) > 40:
        result.fault("... %d rows in all" % len(faults))
    result.note("retailSpells 0: %d of %d 3.3.5 rows keep their own SpellVisualID[0], [1], SpellIconID, ActiveIconID and Speed" % (equal, len(stock)))
    retail_stock = sum(1 for sid in stock if client[sid][1] >= RETAIL_VISUAL_BASE or client[sid][2] >= RETAIL_VISUAL_BASE)
    if retail_stock:
        result.fault("%d 3.3.5 rows name a retail visual with the switch off" % retail_stock)
    added = {k: v for k, v in client.items() if k not in stock}
    result.note("rows 3.3.5 never had (the appendices' new ids, kept as retail's): %d, %d naming a retail visual" % (len(added), sum(1 for v in added.values() if v[1] >= RETAIL_VISUAL_BASE)))

    # what the switch on would change: the count before this change
    pv, pi, ps = read_pairs(chain, "RetailSpellVisual.dbc", 2), read_pairs(chain, "RetailSpellIcon.dbc", 3), read_pairs(chain, "RetailSpellSpeed.dbc", 2)
    if pv is not None:
        # the low violence visual is retail's own column; read as none here: the count is of rows whose visual moves
        on = with_switch_on(client, [(a, b, 0) for a, b in pv], [(a, b, c) for a, b, c in (pi or [])], ps or [], {})
        moved = sum(1 for sid in stock if on[sid][1:] != client[sid][1:])
        result.note("retailSpells 1 would change %d of the %d rows (%d visual pairs, %d icon rows, %d speeds)" % (moved, len(stock), len(pv), len(pi or []), len(ps or [])))

    for fault in source_faults(common.read_text(SOURCE), common.read_text(DEV_SOURCE)):
        result.fault(fault)
    # a missile's and a chain's end on a body of 3.3.5's own at the stock client's height
    base = os.path.join(common.CLIENT, "WoW", "Source")
    for name, path, text in (("CMissile::UpdateImpactPos", os.path.join(base, "Object", "ObjectClient", "Missile_C.cpp"), "&& !Retail::StockBody(model) ? static_cast<CGUnit_C*>(target)->GetStandHeight() : 0.0f"),
                             ("LightningObject::GetCasterPosition", os.path.join(base, "Magic", "MagicClient", "SpellVisuals.cpp"), "!Retail::StockBody(model) && unit->GetStandHeight() > 0.0f")):
        if text not in common.read_text(path):
            result.fault("%s takes the model data's box on a body of 3.3.5's own with the switch off" % name)

    expected = digest(client)
    result.note("the client's table with the switch off: %d rows, digest %08x" % (len(client), expected))
    line, path = client_log_line()
    if line is None:
        result.cannot("a client's own table: no retailSpells line in %s (a build of LR55 writes it at the load)" % path)
    else:
        switch, rows, have, retail = line
        if switch != 0:
            result.fault("the client's log says retailSpells %d" % switch)
        if rows != len(client) or have != expected:
            result.fault("the client's table (%s): %d rows, digest %08x; the archives give %d, %08x" % (path, rows, have, len(client), expected))
        else:
            result.note("the client's table equals it: %d rows, digest %08x, %d naming a retail visual (%s)" % (rows, have, retail, path))

    # the check can fail
    sid = 133  # Fireball
    mutated = dict(client)
    row = list(mutated[sid])
    row[1] = RETAIL_VISUAL_BASE + 53
    mutated[sid] = tuple(row)
    cases = [("Fireball's visual made retail's", judge_rows(stock, mutated)[1]),
             ("Fireball's icon changed", judge_rows(stock, {**client, sid: client[sid][:3] + (client[sid][3] + 1,) + client[sid][4:]})[1]),
             ("an appendix row over a 3.3.5 id with another visual", judge_rows(stock, client_table(stock, appendices + [{sid: (sid, 99, 0) + client[sid][3:]}]))[1])]
    text, dev = common.read_text(SOURCE), common.read_text(DEV_SOURCE)
    cases += [("the guard taken off", source_faults(text.replace("if (g_retailSpells) {\r\n        GiveSpellsRetailVisuals();", "if (true) {\r\n        GiveSpellsRetailVisuals();").replace("if (g_retailSpells) {\n        GiveSpellsRetailVisuals();", "if (true) {\n        GiveSpellsRetailVisuals();"), dev)),
              ("the switch on by default", source_faults(text.replace("bool g_retailSpells = false;", "bool g_retailSpells = true;"), dev)),
              ("a saved value kept", source_faults(text.replace('var->Set(g_retailSpells ? "1" : "0", true', 'var->Set(var->m_stringValue.m_str, true'), dev)),
              ("3.3.5's motions replaced", source_faults(text.replace("if (!g_retailSpells && ::g_spellMissileMotionDB.GetRecord(motion.m_id)) {", "if (false) {"), dev))]
    if digest(mutated) == expected:
        cases.append(("the digest blind to a visual", []))
    for label, found in cases:
        if found:
            result.note("mutation seen: " + label)
        else:
            result.fault("mutation not seen: " + label)
    result.cannot("what a cast draws: a kit's files and sequences are 3.3.5's own data on stock's paths (check_spelleffects's stock rules); a client's read of the kits played is client/Tools/Parity's")
