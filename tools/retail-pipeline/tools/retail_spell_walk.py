"""Every row of 3.3.5's Spell.dbc down retail's whole visual chain, and each thing lost on the way counted by its reason.

  python -I pipeline/tools/retail_spell_walk.py [--out <folder>]     pipeline/out/spell_walk.tsv (a row a spell), spell_walk_files.tsv
                                                                     (each file a spell needs that cannot be drawn or played), spell_walk.json

The chain: SpellXSpellVisual, SpellVisual, SpellVisualEvent, SpellVisualKit, SpellVisualKitEffect, each effect's own table
(SpellProceduralEffect, SpellVisualKitModelAttach, SpellVisualEffectName, SpellVisualAnim, sounds, camera, shadowy, screen ...),
SpellVisualMissile, SpellMissileMotion, then each FileDataID: model, skin, skeleton, animations, bone sets, textures, sound. What the
engine does with each is read from client/WoW/Source/Retail/Visuals/SpellVisuals.cpp's BuildKit, AddProcedure and BuildVisual, so a
case taken out of the code shows here as a drop.

The owner's order: nothing is dropped, and a fallback is a drop until it is retail's own. So a spell is one of:
  own        retail has this id and this name, and the visual is the one retail's chooser (0x10178F470) gives a 3.3.5 character
  fallback   renumbered / rank / lineage: a visual of retail's, chosen by us. Counted as a drop, named
  kept335    keeps 3.3.5's visual: a drop, named
  none       neither 3.3.5 nor retail shows anything for it: nothing lost
"""
import argparse
import collections
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "offline"))
import common  # noqa: E402
import paths  # noqa: E402
import retail_files  # noqa: E402

C_ATTR, C_VIS0, C_VIS1, C_ICON, C_NAME, C_RANK, C_FAMILY = 4, 131, 132, 133, 136, 153, 208
FAMILY_CLASS = {3: "mage", 4: "warrior", 5: "warlock", 6: "priest", 7: "druid", 8: "rogue", 9: "hunter", 10: "paladin", 11: "shaman", 15: "deathknight"}
MASK_CLASS = {1: "warrior", 2: "paladin", 4: "hunter", 8: "rogue", 16: "priest", 32: "deathknight", 64: "shaman", 128: "mage", 256: "warlock", 1024: "druid"}
CLASSES = ["warrior", "paladin", "hunter", "rogue", "priest", "deathknight", "shaman", "mage", "warlock", "druid"]
# SpellVisualKitEffect.EffectType, by retail's dispatcher 0x1019FE780 and the table each one reads (RETAIL_RE.md)
TYPE_NAMES = {1: "procedural", 2: "model attach", 3: "camera", 4: "camera stop", 5: "sound", 6: "anim", 7: "shadowy", 8: "SpellEffectEmission", 9: "OutlineEffect",
              10: "unit sound", 11: "dissolve", 12: "edge glow", 13: "beam", 14: "ClientSceneEffect", 15: "clone", 16: "gradient", 17: "barrage", 18: "RopeEffect",
              19: "SpellVisualScreenEffect", 20: "type 20"}
TYPE_TABLE = {1: "SpellProceduralEffect", 2: "SpellVisualKitModelAttach", 3: "CameraEffect", 4: "CameraEffect", 5: "SoundKit", 6: "SpellVisualAnim", 7: "ShadowyEffect",
              8: "SpellEffectEmission", 9: "OutlineEffect", 11: "DissolveEffect", 12: "EdgeGlowEffect", 13: "BeamEffect", 14: "ClientSceneEffect", 16: "GradientEffect",
              18: "RopeEffect", 19: "SpellVisualScreenEffect"}
SOURCE = os.path.join(common.CLIENT, "WoW", "Source", "Retail", "Visuals", "SpellVisuals.cpp")
CLOSURE_CACHE = os.path.join(paths.WORK, "spell_walk_closure.json")


def engine_cases(text=None):
    """What the code handles, read from it: effect types in BuildKit's switch, procedural types, start events in BuildVisual's switch."""
    text = text if text is not None else common.read_text(SOURCE)
    effects = {m.group(1): int(m.group(2)) for m in re.finditer(r"\bEFFECT_(\w+) = (\d+)", text)}
    events = {m.group(1): int(m.group(2)) for m in re.finditer(r"\bEVENT_(\w+) = (\d+)", text)}
    kit = text[text.index("int32_t BuildKit(int32_t retailKit)"):text.index("// The engine kit of a stage")]
    visual = text[text.index("void BuildVisual(int32_t retailVisual)"):text.index("struct Delayed {")]
    procedure = text[text.index("bool AddProcedure("):text.index("const char* Keep(const std::string& text) {")]
    handled = {effects[m] for m in re.findall(r"case EFFECT_(\w+):", kit) if m in effects}
    fired = {events[m] for m in re.findall(r"case EVENT_(\w+):", visual) if m in events}
    procs = set(int(m) for m in re.findall(r"proc->m_type == (\d+)", kit)) | set(int(m) for m in re.findall(r"proc\.m_type == (\d+)", procedure))
    span = re.search(r"proc\.m_type >= (\d+) && proc\.m_type <= (\d+)", procedure)
    if span:
        procs |= set(range(int(span.group(1)), int(span.group(2)) + 1))
    # a kit's extras are kept only when this test sees them: what is not in it starts nothing unless something else keeps the kit
    keep = re.search(r"if \(extra\.m_animKit \|\|(.*?)\) \{\s*s_extras\[id\] = extra;", kit, re.S)
    kept_extras = set(re.findall(r"extra\.(m_\w+)", keep.group(0))) if keep else set()
    return {"effects": handled, "events": fired, "procs": procs, "kept_extras": kept_extras}


def retail_choose(rows, answer):
    """Retail's chooser 0x10178F470 over a spell's rows of DifficultyID 0: `answer(row)` True, False, or None when it cannot be answered. Among the rows met, the highest
    Priority that has a row of Probability above 0; each of those by its Probability (int(p * 1000): 0x10178F470's sum). Returns ([(row, weight)], undecided)."""
    met, undecided = [], False
    for row in rows:
        verdict = answer(row)
        if verdict is None:
            undecided = True
        elif verdict and int(row["Probability"] * 1000) > 0:
            met.append(row)
    if not met:
        return [], undecided
    top = max(r["Priority"] for r in met)
    return [(r, int(r["Probability"] * 1000)) for r in met if r["Priority"] == top], undecided


class Files:
    """Each file as the client would find it, and what a model names. Bytes come from the chain, then the download cache; what a file names is kept (retail's build is pinned)."""

    def __init__(self, chain):
        self.chain = chain
        self.cache = {}
        self.dirty = False
        if os.path.exists(CLOSURE_CACHE):
            with open(CLOSURE_CACHE, encoding="utf-8") as f:
                self.cache = json.load(f)
        self.memo = {}

    def has(self, fdid, ext):
        return self.chain.has("FileData\\%d.%s" % (fdid, ext))

    def has_sound(self, fdid):
        return self.has(fdid, "ogg") or self.has(fdid, "mp3")

    def read(self, fdid, ext):
        import retail_cdn
        path = retail_cdn.path(fdid)
        if os.path.exists(path):
            with open(path, "rb") as f:
                return f.read()
        return self.chain.read("FileData\\%d.%s" % (fdid, ext))

    def named(self, fdid, ext):
        """(first bytes, [(child, ext)]) of a model or skeleton; (None, []) when no bytes are here"""
        key = "%d.%s" % (fdid, ext)
        row = self.cache.get(key)
        if row is None:
            data = self.read(fdid, ext)
            if data is None:
                return None, []
            closure = retail_files.Closure()
            try:
                if ext == "m2":
                    closure._model(data)
                else:
                    closure._skeleton(data)
                magic = data[:4].decode("latin-1")
            except (ValueError, IndexError, struct.error) as e:
                magic = "bad: %s" % e
            row = [magic, sorted(closure.files.items())]
            self.cache[key] = row
            self.dirty = True
        return row[0], [tuple(x) for x in row[1]]

    def closure(self, fdid, ext):
        """Every (fdid, ext) a root reaches, itself first. A model cycle (a particle's model naming its parent) stops at what was seen."""
        key = (fdid, ext)
        if key in self.memo:
            return self.memo[key]
        seen, stack = {}, [key]
        while stack:
            item = stack.pop()
            if item in seen:
                continue
            seen[item] = None
            if item[1] in ("m2", "skel") and self.has(*item):
                magic, children = self.named(*item)
                seen[item] = magic
                stack.extend(children)
        self.memo[key] = seen
        return seen

    def save(self):
        if self.dirty:
            os.makedirs(os.path.dirname(CLOSURE_CACHE), exist_ok=True)
            with open(CLOSURE_CACHE, "w", encoding="utf-8") as f:
                json.dump(self.cache, f)
            self.dirty = False


class Chain:
    """What one visual or kit brings, each thing lost named."""

    def __init__(self, t, visuals, files, engine):
        self.t, self.v, self.files, self.engine = t, visuals, files, engine
        self.kit_memo, self.visual_memo = {}, {}
        self.tables = {name: t[name] for name in set(TYPE_TABLE.values()) if name != "SoundKit"}
        self.missile_listfile = None

    def empty(self):
        return {"kits": set(), "effects": collections.Counter(), "ignored": collections.Counter(), "procs": collections.Counter(), "norow": collections.Counter(),
                "events": collections.Counter(), "files": set(), "sounds": set(), "dropped_extras": collections.Counter(), "missiles": 0, "motions": set(), "nomotion": 0, "targets": collections.Counter(),
                "attach_noname": 0, "no_kit": 0, "anim_kits": set(), "trail_objects": set()}

    @staticmethod
    def merge(a, b):
        for k, v in b.items():
            if isinstance(v, set):
                a[k] |= v
            elif isinstance(v, collections.Counter):
                a[k].update(v)
            elif isinstance(v, int):
                a[k] += v

    def kit(self, kit_id):
        if kit_id in self.kit_memo:
            return self.kit_memo[kit_id]
        out = self.empty()
        self.kit_memo[kit_id] = out
        t, v = self.t, self.v
        out["kits"].add(kit_id)
        extras = set()
        for e in v.effects.get(kit_id, []):
            kind, ref = e["EffectType"], e["Effect"]
            out["effects"][kind] += 1
            if kind not in self.engine["effects"]:
                out["ignored"][kind] += 1
                continue
            table = TYPE_TABLE.get(kind)
            if table and table != "SoundKit" and not self.tables[table].get(ref):
                out["norow"][table] += 1
                continue
            if kind == 2:
                attach = self.tables[table].get(ref)
                name = t["SpellVisualEffectName"].get(attach["SpellVisualEffectNameID"])
                if not name:
                    out["norow"]["SpellVisualEffectName"] += 1
                    continue
                self.name(name, out)
                if attach["AnimKitID"]:
                    out["anim_kits"].add(attach["AnimKitID"])
                if attach["PositionerID"] and not t["Positioner"].get(attach["PositionerID"]):
                    out["norow"]["Positioner"] += 1
            elif kind == 5:
                self.sound(ref, out)
            elif kind == 6:
                anim = self.tables[table].get(ref)
                if anim["AnimKitID"]:
                    out["anim_kits"].add(anim["AnimKitID"])
                    extras.add("m_animKit")
            elif kind == 1:
                proc = self.tables[table].get(ref)
                ptype = proc["Type"]
                if ptype not in self.engine["procs"]:
                    out["procs"][ptype] += 1
                    continue
                if ptype in (26, 0):
                    self.chain_files(int(proc["Value"][0]), out)
                elif ptype == 27:
                    extras.add("m_weaponTrails")
                    trail = t["WeaponTrail"].get(int(proc["Value"][0]))
                    if not trail:
                        # retail's own data: Rupture's kit 62181 names trail 518, which its table has not got
                        out["norow"]["WeaponTrail"] += 1
                    else:
                        files = {}
                        v.trail_files(trail["ID"], files)
                        out["files"].update(files.items())
                        # kind 14 (0x1019789B0): a trail object, no model
                        if not any(ext == "m2" for ext in files.values()):
                            out["trail_objects"].add(trail["ID"])
                extras.add({22: "m_shadowProcs", 18: "m_litSpheres", 30: "m_colorEffects"}.get(ptype, "m_animKit" if extras else "") or "m_companions_maybe")
            elif kind == 13:
                beam = self.tables[table].get(ref)
                self.chain_files(beam["BeamID"], out)
            elif kind in (7, 11, 12, 16, 3, 4, 10):
                extras.add({7: "m_shadows", 11: "m_dissolves", 12: "m_edgeGlows", 16: "m_gradients", 3: "m_cameraEffects", 4: "m_cameraEffectStops", 10: "m_unitSounds"}[kind])
                if kind == 11:
                    self.dissolve(ref, out)
        kept = self.engine["kept_extras"]
        real = {x for x in extras if x.startswith("m_") and x != "m_companions_maybe"}
        if real and not (real & kept):
            for x in real:
                out["dropped_extras"][x] += 1
        return out

    def dissolve(self, ref, out):
        row = self.tables["DissolveEffect"].get(ref)
        blend = self.t["TextureBlendSet"].get(row["TextureBlendSetID"]) if row else None
        if blend:
            for tex in blend["TextureFileDataID"]:
                if tex:
                    out["files"].add((tex, "blp"))

    def sound(self, kit, out):
        entries = self.v.entries.get(kit, [])
        if not entries:
            out["norow"]["SoundKitEntry"] += 1
        for fdid in entries:
            out["sounds"].add(fdid)

    def chain_files(self, chain, out):
        files = {}
        self.v.chain_files(chain, files)
        if not files and chain:
            out["norow"]["SpellChainEffects"] += 1
        for fdid, ext in files.items():
            if ext == "blp":
                out["files"].add((fdid, ext))
            else:
                out["sounds"].add(fdid)

    def name(self, name, out):
        files = {}
        self.v.name_files(name, files)
        for fdid, ext in files.items():
            out["files"].add((fdid, ext))
        if not files and name["Type"] < 3:
            out["attach_noname"] += 1

    def visual(self, visual_id):
        if visual_id in self.visual_memo:
            return self.visual_memo[visual_id]
        out = self.empty()
        self.visual_memo[visual_id] = out
        t, v = self.t, self.v
        row = t["SpellVisual"].get(visual_id)
        if not row:
            out["norow"]["SpellVisual"] += 1
            return out
        for event in v.events.get(visual_id, []):
            if event["StartEvent"] not in self.engine["events"]:
                out["events"][event["StartEvent"]] += 1
                continue
            out["targets"][event["TargetType"]] += 1
            if not t["SpellVisualKit"].get(event["SpellVisualKitID"]):
                out["no_kit"] += 1
                continue
            self.merge(out, self.kit(event["SpellVisualKitID"]))
        if row["SpellVisualMissileSetID"]:
            rows = v.missiles.get(row["SpellVisualMissileSetID"], [])
            if not rows:
                out["norow"]["SpellVisualMissile"] += 1
            for missile in rows:
                out["missiles"] += 1
                # a row of effect name 0 is no drop: retail's sets for a beam have a missile of no model
                name = t["SpellVisualEffectName"].get(missile["SpellVisualEffectNameID"])
                if name:
                    self.name(name, out)
                elif missile["SpellVisualEffectNameID"]:
                    out["norow"]["SpellVisualEffectName"] += 1
                if missile["SoundEntriesID"]:
                    self.sound(missile["SoundEntriesID"], out)
                if missile["AnimKitID"]:
                    out["anim_kits"].add(missile["AnimKitID"])
                for positioner in (missile["CastPositionerID"], missile["ImpactPositionerID"]):
                    if positioner and not t["Positioner"].get(positioner):
                        out["norow"]["Positioner"] += 1
                motion = missile["SpellMissileMotionID"]
                if motion:
                    out["motions"].add(motion)
                    if not t["SpellMissileMotion"].get(motion):
                        out["nomotion"] += 1
        if row["MissileTargetingKit"]:
            self.merge(out, self.kit(row["MissileTargetingKit"]))
        return out


def relation(sid, own, names):
    if sid not in names:
        return "absent"
    return "same" if names[sid].lower() == own["name"].lower() else "renamed"


def read_pairs(data):
    if not data or data[:4] != b"WDBC":
        return {}
    count, fields, size = struct.unpack("<3I", data[4:16])
    if fields != 2 or size != 8:
        return {}
    return dict(struct.iter_unpack("<2I", data[20:20 + 8 * count]))


def read_spells(table):
    out = {}
    for i in range(table.count):
        sid = table.u32(i, 0)
        out[sid] = {"name": table.str(i, C_NAME), "rank": table.str(i, C_RANK), "attr": table.u32(i, C_ATTR), "v0": table.u32(i, C_VIS0), "v1": table.u32(i, C_VIS1),
                    "family": table.u32(i, C_FAMILY), "icon": table.u32(i, C_ICON)}
    return out


def walk(t, visuals, spells, table_pairs, shared, engine, player, klass, how_rule, shown=None, files=None, use_rule=True):
    """table_pairs: spell -> visual as deployed. how_rule: spell -> (visual, how) as the rule gives it now. shown: spell -> the other visuals a cast may show or a viewer swap to. Returns
    (rows, totals, chain)."""
    names = {r["ID"]: (r["Name_lang"] or "") for r in t["SpellName"]}
    files = files or Files(shared.chain)
    chain = Chain(t, visuals, files, engine)
    rows = []
    totals = {"classes": collections.defaultdict(collections.Counter), "status": collections.Counter(), "reason": collections.Counter(), "walked": collections.Counter()}
    file_drops = {}
    m3_files = {}
    state = {}

    def files_of(visual):
        """(missing, m3, kinds) of one visual, each file walked to all it names"""
        if visual not in state:
            info = chain.visual(visual)
            missing, m3, kinds = [], [], collections.Counter()
            for item in info["files"]:
                for (fdid, ext), magic in files.closure(*item).items():
                    kinds[ext] += 1
                    if ext == "m2" and magic and magic[:2] == "M3":
                        m3.append(fdid)
                    if not files.has(fdid, ext):
                        missing.append((fdid, ext))
            for fdid in info["sounds"]:
                kinds["sound"] += 1
                if not files.has_sound(fdid):
                    missing.append((fdid, "sound"))
            state[visual] = (missing, m3, kinds)
        return state[visual]

    for sid, own in sorted(spells.items()):
        rel = relation(sid, own, names)
        rule_visual, how = how_rule.get(sid, (0, ""))
        deployed = table_pairs.get(sid, 0)
        visual = rule_visual if use_rule else deployed
        passive = bool(own["attr"] & 0x40)
        rows_of = visuals.by_spell.get(sid, []) if rel != "absent" else []
        if not visual:
            status = "kept335" if own["v0"] else "none"
        elif how in ("own", "renamed") or (not how and rel == "same"):
            status = "own"
        else:
            status = "fallback"
        if how == "own" and not rule_visual:
            status = "own none"
        reason = reason_of(rel, rows_of, how, own, status, passive)
        info = chain.visual(visual) if visual else None
        missing, m3, kinds = [], [], collections.Counter()
        if info:
            for v in {visual} | set((shown or {}).get(sid, ())):
                # a visual only a cast may choose counts for its files, the row's own for the rest
                got = files_of(v)
                missing += got[0]
                m3 += got[1]
                kinds.update(got[2])
            for item in set(missing):
                file_drops.setdefault(item, set()).add(sid)
            for fdid in set(m3):
                m3_files.setdefault(fdid, set()).add(sid)
            totals["walked"]["spells"] += 1
            totals["walked"]["kits"] += len(info["kits"])
            totals["walked"]["effects"] += sum(info["effects"].values())
            totals["walked"]["attaches"] += info["effects"][2]
            totals["walked"]["missiles"] += info["missiles"]
            for k, v in kinds.items():
                totals["walked"]["file " + k] += v
        totals["walked"]["rows"] += 1
        row = [sid, own["name"], own["rank"], own["family"], klass.get(sid, ""), int(sid in player), int(passive), own["v0"], own["v1"], rel, names.get(sid, "") if rel == "renamed" else "",
               how or "", deployed, rule_visual, status, reason]
        if info:
            row += [len(info["kits"]), sum(info["effects"].values()), info["effects"][2], kinds["m2"], kinds["blp"], kinds["sound"], info["missiles"], len(set(missing)), " ".join("%d.%s" % m for m in sorted(set(missing))[:4]), len(set(m3)),
                    fmt(info["ignored"]), fmt(info["procs"]), fmt(info["events"]), fmt(info["norow"]), fmt(info["dropped_extras"]), len(info["trail_objects"])]
        else:
            row += [0] * 7 + [0, "", 0, "", "", "", "", "", 0]
        rows.append(row)
        totals["status"][status] += 1
        totals["reason"][reason] += 1
        name = klass.get(sid) or ("family%d" % own["family"] if own["family"] else "no class")
        totals["classes"][name][status] += 1
        if info:
            for key in ("ignored", "procs", "events", "norow", "dropped_extras"):
                for k in info[key]:
                    totals.setdefault(key, collections.Counter())[k] += 1
            for kit in info["anim_kits"]:
                if not chain.t["AnimKit"].get(kit):
                    totals.setdefault("norow", collections.Counter())["AnimKit"] += 1
            if info["nomotion"]:
                totals.setdefault("norow", collections.Counter())["SpellMissileMotion"] += 1
            if info["trail_objects"]:
                totals["reason"]["spells with a trail object (retail's kind 14, TrailObjectStart)"] += 1
                totals["classes"][name]["trail object"] += 1
            if missing:
                totals["reason"]["spells with a file missing"] += 1
                totals["classes"][name]["file missing"] += 1
            if m3:
                totals["reason"]["spells naming an M3"] += 1
    files.save()
    totals["file_drops"] = file_drops
    totals["m3_files"] = m3_files
    return rows, totals, chain


def fmt(counter):
    return " ".join("%s:%d" % (k, v) for k, v in sorted(counter.items(), key=lambda kv: str(kv[0])))


def reason_of(rel, rows, how, own, status, passive):
    if status == "own":
        return "retail's own, renamed" if how == "renamed" else "retail's own"
    if status == "own none":
        return "retail's own choice is nothing"
    if status == "fallback":
        return "fallback: %s" % how if how else "fallback"
    if status == "none":
        if passive and rows:
            return "a passive here that shows nothing; retail's rows are an active spell's look"
        if rows:
            return "shows nothing here; retail's rows answered no row for this character"
        return "shows nothing here" + (" or in retail" if rel == "same" else ", retail has no such id" if rel == "absent" else ", retail's id is another spell")
    if rel == "renamed":
        return "kept 3.3.5's: same id, retail renamed it, no record of the lineage"
    if rel == "absent":
        return "kept 3.3.5's: retail has no such id, no name in the family, no record of the lineage" + ("" if own["family"] else "; no family")
    if not rows:
        return "kept 3.3.5's: retail has the spell with no visual"
    if not [r for r in rows if r["DifficultyID"] == 0]:
        return "kept 3.3.5's: only rows of another difficulty"
    return "kept 3.3.5's: every row conditional and none answered"


def game_context():
    """The class of each spell and which are a player's: SkillLineAbility's ClassMask, the spell family, Talent."""
    from retail_items import game_table
    abilities = game_table("SkillLineAbility")
    masks, player = {}, set()
    for i in range(abilities.count):
        spell, mask = abilities.u32(i, 2), abilities.u32(i, 4)
        if spell and mask:
            masks[spell] = masks.get(spell, 0) | mask
            player.add(spell)
    talents = game_table("Talent")
    for i in range(talents.count):
        for r in range(9):
            if talents.u32(i, 4 + r):
                player.add(talents.u32(i, 4 + r))
    return masks, player


def build_class(spells, masks):
    out = {}
    for sid, own in spells.items():
        mask = masks.get(sid, 0)
        names = [MASK_CLASS[b] for b in MASK_CLASS if mask & b]
        if len(names) == 1:
            out[sid] = names[0]
        elif own["family"] in FAMILY_CLASS:
            out[sid] = FAMILY_CLASS[own["family"]]
    return out


def write_sample(t, visuals, spells, rule, shown, masks, player, path, each=10, offset=0):
    """client/Tools/Parity/spells/walk_sample_list.lua: per class its main spells, highest rank, active, retail's visual, and the kits of the stages a `.cast` must reach: the precast and the
    cast, on the caster, for each visual the cast may choose. Impacts are read in the log, not wanted: a cast with no target has none."""
    from retail_items import game_table
    abilities = game_table("SkillLineAbility")
    later = {abilities.u32(i, 2): abilities.u32(i, 8) for i in range(abilities.count)}
    by_class = collections.defaultdict(list)
    for sid in sorted(player):
        own = spells.get(sid)
        if not own or own["attr"] & 0x40 or later.get(sid) or sid not in rule or not rule[sid][0]:
            continue
        name = None
        mask = masks.get(sid, 0)
        hit = [MASK_CLASS[b] for b in MASK_CLASS if mask & b]
        if len(hit) == 1 and own["family"] in FAMILY_CLASS and FAMILY_CLASS[own["family"]] == hit[0]:
            name = hit[0]
        if not name:
            continue
        kits = {}
        for visual in {rule[sid][0]} | set(shown.get(sid, ())):
            kits[visual] = sorted({e["SpellVisualKitID"] for e in visuals.events.get(visual, []) if e["StartEvent"] in (1, 3) and e["TargetType"] == 1})
        if kits[rule[sid][0]]:
            by_class[name].append((sid, own["name"], kits, rule[sid][1]))
    lines = ["-- Written by pipeline/tools/retail_spell_walk.py sample: read by spells/walk_sample.lua", "WALK_SAMPLE = {"]
    total = 0
    for name in CLASSES:
        rows = by_class.get(name, [])
        # an even walk of the class's list, so a class is not only its first letters of id
        step = max(1, len(rows) // each)
        for sid, spell, kits, how in rows[(offset % step)::step][:each]:
            lines.append('{ class = "%s", id = %d, name = "%s", how = "%s", kits = { %s } },' % (name, sid, spell.replace('"', "'"), how, ", ".join(
                "[%d] = { %s }" % (v, ", ".join(str(k) for k in ks)) for v, ks in sorted(kits.items()))))
            total += 1
    lines.append("}")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print("%s: %d spells" % (path, total))


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default=os.path.join(paths.OUT))
    parser.add_argument("--baseline", action="store_true", help="also write offline/spell_walk_baseline.json: every named drop as it stands, what check_spellwalk.py holds the walk to")
    parser.add_argument("--sample-offset", type=int, default=0, help="another even walk of each class's list")
    parser.add_argument("--sample", action="store_true", help="write the class sample for spells/walk_sample.lua and stop")
    parser.add_argument("--also", nargs="*", default=[], help="archives not deployed yet, read above all of the chain: what a pack would change")
    args = parser.parse_args()
    from retail_db2 import Tables
    from retail_items import game_table
    from retail_mounts import Visuals
    import retail_spell_visuals as rsv
    t = Tables()
    visuals = Visuals(t)
    table = game_table("Spell")
    spells = read_spells(table)
    masks, player = game_context()
    klass = build_class(spells, masks)
    shared = common.Shared(None)
    shared.chain.order[:0] = args.also
    w = prepare(t, visuals, table, shared)
    if args.sample:
        write_sample(t, visuals, spells, w["rule"], w["shown"], masks, player, os.path.join(common.CLIENT, "Tools", "Parity", "spells", "walk_sample_list.lua"), offset=args.sample_offset)
        return
    engine = engine_cases()
    rows, totals, chain = walk(t, visuals, spells, w["deployed"], shared, engine, player, klass, w["rule"], w["shown"])
    os.makedirs(args.out, exist_ok=True)
    head = ["id", "name", "rank", "family", "class", "player", "passive", "v335", "v335b", "retail", "retail_name", "rule", "deployed", "rule_visual", "status", "reason", "kits", "effects", "attaches", "models", "textures",
            "sounds", "missiles", "files_missing", "first_missing", "m3", "ignored_effects", "ignored_procs", "unfired_events", "no_row", "dropped_extras", "trail_objects"]
    with open(os.path.join(args.out, "spell_walk.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\t".join(head) + "\n")
        for row in rows:
            f.write("\t".join(str(x).replace("\t", " ") for x in row) + "\n")
    with open(os.path.join(args.out, "spell_walk_files.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("fdid\text\tspells\tfirst spells\n")
        for (fdid, ext), who in sorted(totals["file_drops"].items(), key=lambda kv: -len(kv[1])):
            f.write("%d\t%s\t%d\t%s\n" % (fdid, ext, len(who), " ".join(str(x) for x in sorted(who)[:8])))
    report = summary(t, visuals, rows, totals, engine, w)
    with open(os.path.join(args.out, "spell_walk.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1, default=str)
    with open(os.path.join(args.out, "spell_walk_events.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("start\tend\ttarget\tevents\tfired by BuildVisual\n")
        for (start, end, target), n in sorted(event_matrix(visuals, rows).items(), key=lambda kv: -kv[1]):
            f.write("%d\t%d\t%d\t%d\t%s\n" % (start, end, target, n, "yes" if start in engine["events"] else "NO"))
    print(json.dumps({k: v for k, v in report.items() if k != "classes"}, indent=1, default=str))
    for k in sorted(report["classes"]):
        if k in CLASSES:
            print(k, report["classes"][k])
    if args.baseline:
        write_baseline(report, totals, rows)
    shared.close()


def prepare(t, visuals, table, shared):
    """The table as deployed, the rule as it stands, what each spell's casts may show besides"""
    import retail_spell_visuals as rsv
    names = {r["ID"]: (r["Name_lang"] or "").lower() for r in t["SpellName"]}
    rule = rsv.choose_pairs(t, table, names, visuals, quiet=True)
    rule.pop(None)
    roots, conditions = rule.pop("roots"), rule.pop("conditions")
    cast = rsv.cast_tables(t, rule, roots, conditions, visuals)
    by_root = collections.defaultdict(set)
    for row in cast["rows"]:
        by_root[row[0]].add(row[1])
    shown = {}
    for sid, root in roots.items():
        if sid in rule and rule[sid][1] != "lineage":
            vs = set(by_root.get(root, ())) | {rule[sid][0]}
            for v in list(vs):
                record = t["SpellVisual"].get(v)
                if record:
                    vs.update(x for x in (record["HostileSpellVisualID"], record["CasterSpellVisualID"]) if x)
            vs.discard(0)
            if len(vs) > 1:
                shown[sid] = vs
    deployed = read_pairs(shared.chain.read("DBFilesClient\\Atherion\\RetailSpellVisual.dbc"))
    tables, _ = rsv.client_tables(t, table, rule, roots, conditions, visuals, cast)
    return {"rule": rule, "roots": roots, "shown": shown, "deployed": deployed, "cast": cast, "tables": tables}


def event_matrix(visuals, rows):
    out = collections.Counter()
    for v in {int(r[13]) for r in rows if r[13]}:
        for e in visuals.events.get(v, []):
            out[(e["StartEvent"], e["EndEvent"], e["TargetType"])] += 1
    return out


def summary(t, visuals, rows, totals, engine, w):
    report = {k: dict(v) for k, v in totals.items() if isinstance(v, collections.Counter)}
    report["classes"] = {k: dict(v) for k, v in totals["classes"].items()}
    report["files_missing"] = sorted("%d.%s" % k for k in totals["file_drops"])
    report["m3_files"] = {str(k): sorted(v) for k, v in totals["m3_files"].items()}
    report["engine"] = {k: sorted(v) for k, v in engine.items()}
    used = {int(r[13]) for r in rows if r[13]}
    fields = collections.Counter()
    records = t["SpellVisual"]
    kits = t["SpellVisualKit"]
    for v in used:
        record = records.get(v)
        for key in ("HostileSpellVisualID", "CasterSpellVisualID", "LowViolenceSpellVisualID", "RaidSpellVisualMissileSetID", "ReducedUnexpectedCameraMovementSpellVisualID", "AnimEventSoundID", "MissileCastPositionerID", "MissileImpactPositionerID", "MissileTargetingKit", "DamageNumberDelay"):
            if record[key]:
                fields["visual." + key] += 1
        for event in visuals.events.get(v, []):
            kit = kits.get(event["SpellVisualKitID"])
            if kit:
                for key in ("FallbackSpellVisualKitID", "ClutterLevel", "MinimumSpellVisualDensityFilterType", "ReducedSpellVisualDensityFilterType"):
                    if kit[key]:
                        fields["kit." + key] += 1
        for missile in visuals.missiles.get(record["SpellVisualMissileSetID"], []) if record["SpellVisualMissileSetID"] else []:
            for key in ("ClutterLevel", "MinimumSpellVisualDensityFilterType", "ReducedSpellVisualDensityFilterType"):
                if missile[key]:
                    fields["missile." + key] += 1
    report["fields_named_by_visuals"] = dict(fields)
    report["kept335"] = [r[0] for r in rows if r[14] == "kept335"]
    report["cast_choosers"] = {"spells": len(w["shown"]), "rows": len(w["cast"]["rows"]), "conditions": len(w["cast"]["conditions"]), "never": sum(1 for c in w["cast"]["conditions"] if c[1])}
    return report


BASELINE = os.path.join(HERE, "offline", "spell_walk_baseline.json")
BASELINE_KEYS = ("status", "reason", "norow", "ignored", "procs", "events", "dropped_extras", "files_missing", "kept335", "m3_files")


def write_baseline(report, totals, rows):
    with open(BASELINE, "w", encoding="utf-8", newline="\n") as f:
        json.dump({k: report.get(k, {}) for k in BASELINE_KEYS}, f, indent=0, sort_keys=True)
    print("baseline written: %s" % BASELINE)


if __name__ == "__main__":
    main()
