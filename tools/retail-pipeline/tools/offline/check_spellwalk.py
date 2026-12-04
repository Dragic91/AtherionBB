"""Every row of 3.3.5's Spell.dbc down retail's visual chain: the table the client reads against the rule, each file a spell's visuals need in the archive chain, each effect type, procedure and event the engine's code handles (read from SpellVisuals.cpp), against spell_walk_baseline.json, the named drops as they stand. Anything new fails; anything fixed fails until the baseline says so. It proves itself each run by mutations it must catch."""
import collections
import json
import os
import re

import common
import retail_spell_walk as walker
from retail_db2 import Tables
from retail_items import game_table
from retail_mounts import Visuals

FLOOR_ROWS = 49000      # 3.3.5's Spell.dbc holds 49,839: a walk of fewer read nothing
FLOOR_OWN = 25000       # retail's own visual, as walked on 2026-11-03: fewer is a rule that lost them
FLOOR_FILES = 100000    # file visits through all the visuals
OVERLAY_NO_ROW = {56817}    # Rune Strike's: the list's own, named in LR26
ICON_TABLE = "DBFilesClient\\Atherion\\RetailSpellIcon.dbc"


class Without(walker.Files):
    """A chain short of one file: the mutation of a pack"""

    def __init__(self, chain, gone):
        super().__init__(chain)
        self.gone = gone

    def has(self, fdid, ext):
        return (fdid, ext) != self.gone and super().has(fdid, ext)

    def has_sound(self, fdid):
        return (fdid, "ogg") != self.gone and super().has_sound(fdid)


def judge_table(rule, deployed):
    """The rule and the table the client reads must give every spell the same visual"""
    out = []
    for sid, (visual, how) in rule.items():
        if deployed.get(sid, -1) != visual:
            out.append("spell %d: the rule gives visual %d (%s), the table holds %s" % (sid, visual, how, deployed.get(sid, "nothing")))
    for sid in deployed:
        if sid not in rule:
            out.append("spell %d: the table holds visual %d, the rule gives none" % (sid, deployed[sid]))
    return out


# What the client must do with the tables: each read by name, and a cast's stages reading the chosen row
CHOOSER_SOURCE = (("CastVisual.cpp", "RetailCastVisual.dbc"), ("CastVisual.cpp", "RetailCastRoot.dbc"), ("CastVisual.cpp", "RetailCastCondition.dbc"), ("CastVisual.cpp", "RetailCastTree.dbc"),
                  ("SpellVisuals.cpp", "RetailSpellSpeed.dbc"), ("SpellVisuals.cpp", "RetailSpellIcon.dbc"), ("SpellVisuals.cpp", "RetailTrailDef.dbc"), ("SpellVisuals.cpp", "CastVisualsLoad(visuals)"),
                  ("Spell_C.cpp", "Retail::CastVisualOf(*caster, spell)"), ("Spell_C.cpp", "Retail::CastVisualStart(unit, spell, false)"), ("Spell_C.cpp", "Retail::CastVisualStart(unit, &spell, true)"),
                  ("CastVisual.cpp", "SwapForViewer"), ("CastVisual.cpp", "Met(unit, node.m_asset, depth + 1)"))


def source_of():
    base = os.path.join(common.CLIENT, "WoW", "Source")
    return {"CastVisual.cpp": common.read_text(os.path.join(base, "Retail", "Visuals", "CastVisual.cpp")), "SpellVisuals.cpp": common.read_text(walker.SOURCE),
            "Spell_C.cpp": common.read_text(os.path.join(base, "Magic", "MagicClient", "Spell_C.cpp"))}


def judge_source(sources):
    return ["%s no longer holds %s: the chooser's tables or stages are not read" % (name, text) for name, text in CHOOSER_SOURCE if text not in sources.get(name, "")]


def judge_client_tables(expected, read):
    """Each table the client reads beside the pairs, byte for byte what the rule builds: the chooser's four, the speeds, the trail defs, the icons"""
    out = []
    for name, data in sorted(expected.items()):
        have = read(name)
        if have is None:
            out.append("%s: not in the chain" % name)
        elif have != data:
            out.append("%s: %d bytes in the chain differ from the %d the rule builds" % (name, len(have), len(data)))
    return out


def judge_files(drops, base):
    named = set(base["files_missing"])
    now = {"%d.%s" % k for k in drops}
    out = ["file %s: missing, %d spells (first %s)" % (k, len(drops[tuple(_split(k))]), sorted(drops[tuple(_split(k))])[:3]) for k in sorted(now - named)]
    out += ["file %s: named missing in the baseline and now found: write the baseline" % k for k in sorted(named - now)]
    return out


def _split(key):
    fdid, _, ext = key.partition(".")
    return int(fdid), ext


def judge_counts(report, base):
    out = []
    for key in ("status", "reason", "norow", "ignored", "procs", "events", "dropped_extras"):
        have, want = {str(k): v for k, v in report.get(key, {}).items()}, {str(k): v for k, v in base.get(key, {}).items()}
        for k in sorted(set(have) | set(want)):
            if have.get(k, 0) != want.get(k, 0):
                out.append("%s %s: %d spells, the baseline says %d" % (key, k, have.get(k, 0), want.get(k, 0)))
    kept, named = set(report.get("kept335", [])), set(base.get("kept335", []))
    out += ["spell %d keeps 3.3.5's visual, not named in the baseline" % k for k in sorted(kept - named)]
    out += ["spell %d is named kept in the baseline and no longer is: write the baseline" % k for k in sorted(named - kept)]
    if report.get("dropped_extras"):
        out.append("a kit's effects are thrown away by BuildKit's test of what to keep: %s" % report["dropped_extras"])
    return out


def run(result, shared):
    extra = os.environ.get("ATHERION_EXTRA_ARCHIVES")
    chain = shared.chain
    if extra:
        # the packs not deployed yet, as the client's own test run reads them: above all of the chain
        import glob
        chain.order[:0] = sorted(glob.glob(os.path.join(extra, "*.MPQ")))
        chain._where = None
        result.note("reading %d archives not deployed: %s" % (len(glob.glob(os.path.join(extra, "*.MPQ"))), extra))
    t = Tables()
    visuals = Visuals(t)
    table = game_table("Spell")
    spells = walker.read_spells(table)
    masks, player = walker.game_context()
    klass = walker.build_class(spells, masks)
    w = walker.prepare(t, visuals, table, shared)
    engine = walker.engine_cases()
    rows, totals, _ = walker.walk(t, visuals, spells, w["deployed"], shared, engine, player, klass, w["rule"], w["shown"])
    report = walker.summary(t, visuals, rows, totals, engine, w)
    report = json.loads(json.dumps(report, default=str))

    if not os.path.exists(walker.BASELINE):
        result.fault("no baseline: %s" % walker.BASELINE)
        return
    with open(walker.BASELINE, encoding="utf-8") as f:
        base = json.load(f)

    # a walk that read nothing is not a pass
    walked = totals["walked"]
    if walked["rows"] < FLOOR_ROWS:
        result.fault("only %d rows of Spell.dbc walked" % walked["rows"])
    if totals["status"]["own"] < FLOOR_OWN:
        result.fault("only %d spells take retail's own visual" % totals["status"]["own"])
    file_visits = sum(v for k, v in walked.items() if k.startswith("file "))
    if file_visits < FLOOR_FILES:
        result.fault("only %d file visits" % file_visits)

    for text in judge_table(w["rule"], w["deployed"]) + judge_files(totals["file_drops"], base) + judge_counts(report, base):
        result.fault(text)

    for text in judge_client_tables(w["tables"], chain.read) + judge_source(source_of()):
        result.fault(text)
    if len(w["cast"]["rows"]) < 200:
        result.fault("only %d rows for a cast to choose among" % len(w["cast"]["rows"]))

    # the tables a walk trusts, and the icons of the table: in the chain
    missing_icons = check_icons(chain, result)

    result.note("rows %d: %s" % (walked["rows"], ", ".join("%s %d" % kv for kv in sorted(totals["status"].items()))))
    result.note("walked: %s" % ", ".join("%s %d" % kv for kv in sorted(walked.items())))
    result.note("named drops: %d files, %d spells keep 3.3.5's, effect types %s, procedures %s, no row %s" % (
        len(base["files_missing"]), len(base["kept335"]), base.get("ignored"), base.get("procs"), base.get("norow")))
    result.note("casts that choose: %s" % report["cast_choosers"])
    result.note("icons in the table's list missing from the chain: %d" % missing_icons)

    # the proc overlays, off by the owner's order of 2026-11-07 (docs/ledger/LR55.md): both switches false, the sync and the answer
    # behind them; each mutation must show. With the art off its pack may leave the chain, so its files are looked for only while it is on.
    api = common.read_text(os.path.join(common.CLIENT, "WoW", "Source", "Retail", "Game", "Hud", "SpellOverlayApi.cpp"))
    for fault in overlay_faults(api):
        result.fault(fault)
    for label, text in overlay_mutations(api):
        if overlay_faults(text):
            result.note("mutation seen: " + label)
        else:
            result.fault("mutation not seen: " + label)
    art_on = "constexpr bool kOverlayArt = true;" in api
    inc = common.read_text(os.path.join(common.CLIENT, "WoW", "Source", "Retail", "Game", "Hud", "SpellOverlayRows.inc"))
    overlays = re.findall(r"^\{ (\d+), (\d+),", inc, re.M)
    if len(overlays) < 30:
        result.fault("only %d proc overlay rows" % len(overlays))
    for sid, art in overlays:
        if art_on and int(art) and not chain.has("FileData\\%s.blp" % art):
            result.fault("proc overlay %s: art %s not in the chain" % (sid, art))
        if int(sid) not in spells and int(sid) not in OVERLAY_NO_ROW:
            result.fault("proc overlay %s: no row in Spell.dbc" % sid)
    result.note("proc overlays: %d rows" % len(overlays))

    # the check must be able to fail: each mutation below is one way this could go wrong, and each must show. The list of spells: enough to reach the mutated rows, the walk of all of them is above.
    mutations(result, t, visuals, spells, w, shared, engine, player, klass, base, totals)
    result.cannot("Whether a kit plays right: the walk reads that the data reaches a file and a code path; spells/walk_sample.lua reads the kits a client started; the look is the owner's.")
    result.cannot("The ledger's named drops are real drops: this check holds them to the list, it does not excuse them.")


def overlay_faults(api):
    """The proc overlays off, as the owner ordered on 2026-11-07: no art, no button glow, nothing a saved setting brings back"""
    faults = []
    if "constexpr bool kOverlayArt = false;" not in api:
        faults.append("the proc overlay's art (SPELL_ACTIVATION_OVERLAY_SHOW) is not off")
    if "constexpr bool kButtonGlow = false;" not in api:
        faults.append("the proc glow on action buttons (SPELL_ACTIVATION_OVERLAY_GLOW_SHOW) is not off")
    if "if (!(kOverlayArt || kButtonGlow) || !player)" not in api:
        faults.append("the overlay sync runs with both switches off")
    if "kButtonGlow && found != s_glows.end()" not in api:
        faults.append("IsSpellOverlayed can answer true with the glow off")
    return faults


def overlay_mutations(api):
    return [("the art switched on", api.replace("constexpr bool kOverlayArt = false;", "constexpr bool kOverlayArt = true;")),
            ("the glow switched on", api.replace("constexpr bool kButtonGlow = false;", "constexpr bool kButtonGlow = true;")),
            ("the sync ungated", api.replace("if (!(kOverlayArt || kButtonGlow) || !player)", "if (!player)")),
            ("IsSpellOverlayed ungated", api.replace("kButtonGlow && found != s_glows.end()", "found != s_glows.end()"))]


def check_icons(chain, result):
    data = chain.read(ICON_TABLE)
    if not data:
        result.fault("%s is not in the chain" % ICON_TABLE)
        return 0
    import struct
    count, fields, size, block = struct.unpack("<4I", data[4:20])
    strings = data[20 + count * size:]
    missing, offsets = 0, set()
    for i in range(count):
        sid, icon, active = struct.unpack_from("<3I", data, 20 + i * size)
        offsets.update(x for x in (icon, active) if x)
    for off in offsets:
        name = strings[off:strings.index(b"\0", off)].decode("utf-8", "replace")
        if not chain.has(name + ".blp"):
            missing += 1
            result.fault("icon %s: named by RetailSpellIcon.dbc, not in the chain" % name)
    return missing


def mutations(result, t, visuals, spells, w, shared, engine, player, klass, base, totals):
    caught = []

    # a table row gone: Fireball's
    deployed = dict(w["deployed"])
    deployed.pop(133, None)
    caught.append(("a row of the table gone", any("spell 133" in x for x in judge_table(w["rule"], deployed))))

    # the rule loses a spell: the same line of the check
    rule = dict(w["rule"])
    rule.pop(133, None)
    caught.append(("a spell gone from the rule", any("spell 133" in x for x in judge_table(rule, w["deployed"]))))

    # a file gone from the packs: the most named texture of Fireball's visual
    target = None
    plain = walker.Files(shared.chain)
    chain = walker.Chain(t, visuals, plain, engine)
    for item in sorted(chain.visual(w["rule"][133][0])["files"]):
        for found in plain.closure(*item):
            if found[1] == "blp" and target is None:
                target = found
    if target is None:
        result.fault("Fireball's visual reaches no texture: nothing to take away")
        return
    subset = {sid: spells[sid] for sid in sorted(spells)[:600] if True}
    subset[133] = spells[133]
    files = Without(shared.chain, target)
    _, sub, _ = walker.walk(t, visuals, subset, w["deployed"], shared, engine, player, klass, w["rule"], {}, files=files)
    caught.append(("a texture gone from the packs (%s)" % (target,), any(str(target[0]) in x for x in judge_files(sub["file_drops"], base))))

    # the chooser's tables taken out of the packs, one changed, the chooser's code gone
    gone = lambda name: None if "RetailCast" in name else w["tables"][name]
    caught.append(("the chooser's tables gone from the packs", sum("not in the chain" in x for x in judge_client_tables(w["tables"], gone)) == 4))
    changed = lambda name: w["tables"][name][:-1] + b"?" if "RetailSpellSpeed" in name else w["tables"][name]
    caught.append(("a byte of the speed table changed", any("RetailSpellSpeed" in x for x in judge_client_tables(w["tables"], changed))))
    sources = source_of()
    sources["CastVisual.cpp"] = sources["CastVisual.cpp"].replace("SwapForViewer", "Nothing")
    caught.append(("the viewer's swap cut from the chooser", bool(judge_source(sources))))

    # the code stops handling an effect type, and BuildKit's keep test loses a list
    source = common.read_text(walker.SOURCE)
    for name, cut, sign in (("sound effects no longer handled", "case EFFECT_SOUND:", "ignored"), ("a dissolve kit no longer kept", "|| !extra.m_dissolves.empty()", "dropped_extras")):
        if cut not in source:
            caught.append((name + " (nothing to cut in the source)", False))
            continue
        mutated = walker.engine_cases(source.replace(cut, ""))
        _, sub, _ = walker.walk(t, visuals, subset, w["deployed"], shared, mutated, player, klass, w["rule"], {})
        _, fresh, _ = walker.walk(t, visuals, subset, w["deployed"], shared, engine, player, klass, w["rule"], {})
        caught.append((name, sum(sub.get(sign, collections.Counter()).values()) > sum(fresh.get(sign, collections.Counter()).values())))

    # the walk's own eyes: a baseline with one kept spell more than the walk must speak
    shifted = dict(base)
    shifted["kept335"] = list(base["kept335"]) + [999999]
    report = {k: base.get(k, {}) for k in ("status", "reason", "norow", "ignored", "procs", "events", "dropped_extras")}
    report["kept335"] = base["kept335"]
    caught.append(("a named drop that no longer holds", bool(judge_counts(report, shifted))))

    for name, ok in caught:
        if not ok:
            result.fault("the check did not catch: %s" % name)
    result.note("mutations caught: %d of %d" % (sum(1 for _, ok in caught if ok), len(caught)))
