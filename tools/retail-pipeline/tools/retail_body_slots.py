"""Every texture slot a playable body's visible batch draws, against what fills it: the walk behind `M2RetailNoteEmptySlot`.

  python tools/retail_body_slots.py          -> out/retail_body_slots.json, the summary on stdout; exit 1 on a fault

Offline: retail's tables and files, the client's own rules ported from Customization.cpp (CustomizationDefaults,
CustomizationBuild: elements, related choices, LayerRect) and Character.cpp (s_geosetDefaults read from the source,
Effective, the visible list), Composite.cpp (a canvas with no layer builds nothing). No client is run: what a client
really binds is read there, by `ATHERION_DEV_BINDS`.

For every body of a playable race and sex and its other form, naked, a warrior:
  * the default look;
  * every choice of every option on it, with each related choice its elements name, so every element fires once.
Each look's visible sections, on the body and on the look's collections, give each batch's slots. A slot of type 0 is
the model's file; any other is filled when a canvas of that type has a layer with a file, or when an item gives it
(only for the groups a worn item shows; naked has none).

An empty slot is retail's too when retail's compositor builds nothing for it (0x100066E10 frees the surface when no layer
draws; 0x1000683A0 sets only what was built; 0x1010F8540 binds 0xFF707070 for the null). Whether it can be seen is a
question of geometry, so each is measured at the look that first shows it: its batch's vertices, and rays from its centre
through the look's other visible triangles, in the bind pose. `stub`: at most 16 vertices, under 6 cm across, every ray
stopped by the body. Anything else is a fault.

The port includes CustomizationBuild's two rules for a look wearing another class's choice (the hidden option's sibling,
a canvas left empty taking its first unconditional material). Not walked: the transmog body (a choice of ReqType 4 alone).
"""
import collections
import json
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_cdn  # noqa: E402
import retail_db2  # noqa: E402
import retail_files  # noqa: E402
from paths import OUT, ROOT  # noqa: E402

CHARACTER = os.path.join(ROOT, "..", "client", "WoW", "Source", "Retail", "Bodies", "Character.cpp")
CREATE, BARBER = 1, 2
WARRIOR = 1
STUB_VERTICES = 16
STUB_ACROSS = 0.06
RAYS = [(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1) if (x, y, z) != (0, 0, 0)]


def geoset_defaults():
    source = open(CHARACTER, encoding="utf-8").read()
    body = re.search(r"s_geosetDefaults\[54\]\[2\] = \{(.*?)\n\};", source, re.S).group(1)
    pairs = [(int(a), int(b)) for a, b in re.findall(r"\{\s*(-?\d+),\s*(-?\d+)\s*\}", body)]
    assert len(pairs) == 54
    return pairs


class Model:
    """One M2 and its first skin, what the walk asks of them."""

    def __init__(self, fdid):
        self.fdid = fdid
        chunks = dict(retail_files.chunks(retail_cdn.read(fdid)))
        self.md = md = chunks["MD21"]
        self.txid = struct.unpack_from("<%dI" % (len(chunks.get("TXID", b"")) // 4), chunks.get("TXID", b""))
        sfid = struct.unpack_from("<%dI" % (len(chunks["SFID"]) // 4), chunks["SFID"])
        n, o = struct.unpack_from("<II", md, 0x50)
        self.types = [struct.unpack_from("<I", md, o + i * 16)[0] for i in range(n)]
        cn, co = struct.unpack_from("<II", md, 0x80)
        combos = struct.unpack_from("<%dH" % cn, md, co) if cn else ()
        self.vertices_at = struct.unpack_from("<I", md, 0x40)[0]
        self.skin = skin = retail_cdn.read(sfid[0])
        sn, so = struct.unpack_from("<II", skin, 28)
        self.sections = [struct.unpack_from("<HHHHHH", skin, so + i * 48) for i in range(sn)]
        vn, vo = struct.unpack_from("<II", skin, 4)
        tn, to = struct.unpack_from("<II", skin, 12)
        self.lookup = struct.unpack_from("<%dH" % vn, skin, vo)
        self.indices = struct.unpack_from("<%dH" % tn, skin, to)
        bn, bo = struct.unpack_from("<II", skin, 36)
        self.batches = []
        for b in range(bn):
            row = struct.unpack_from("<BbHHHHHHHHHHH", skin, bo + b * 24)
            section, count, combo = row[3], row[8], row[9]
            slots = [combos[combo + k] for k in range(count) if combo + k < len(combos)]
            self.batches.append((b, section, slots))

    def geoset(self, section):
        return self.sections[section][0]

    def point(self, v):
        return struct.unpack_from("<3f", self.md, self.vertices_at + v * 48)

    def section_points(self, section):
        s = self.sections[section]
        return [self.point(self.lookup[s[2] + i]) for i in range(s[3])]

    def section_triangles(self, section):
        s = self.sections[section]
        start = s[4] + (s[1] << 16)
        pts = [self.lookup[self.indices[start + i]] for i in range(s[5])]
        return [(self.point(pts[i]), self.point(pts[i + 1]), self.point(pts[i + 2])) for i in range(0, len(pts) - 2, 3)]


def ray_hits(origin, direction, triangles):
    for a, b, c in triangles:
        e1 = [b[i] - a[i] for i in range(3)]
        e2 = [c[i] - a[i] for i in range(3)]
        p = [direction[1] * e2[2] - direction[2] * e2[1], direction[2] * e2[0] - direction[0] * e2[2], direction[0] * e2[1] - direction[1] * e2[0]]
        det = sum(e1[i] * p[i] for i in range(3))
        if abs(det) < 1e-12:
            continue
        s = [origin[i] - a[i] for i in range(3)]
        u = sum(s[i] * p[i] for i in range(3)) / det
        if u < 0 or u > 1:
            continue
        q = [s[1] * e1[2] - s[2] * e1[1], s[2] * e1[0] - s[0] * e1[2], s[0] * e1[1] - s[1] * e1[0]]
        v = sum(direction[i] * q[i] for i in range(3)) / det
        if v < 0 or u + v > 1:
            continue
        if sum(e2[i] * q[i] for i in range(3)) / det > 1e-5:
            return True
    return False


class Walk:
    def __init__(self):
        self.t = t = retail_db2.Tables()
        self.defaults = geoset_defaults()
        self.options = collections.defaultdict(list)
        for o in t["ChrCustomizationOption"]:
            self.options[o["ChrModelID"]].append(o)
        for v in self.options.values():
            v.sort(key=lambda o: (o["OrderIndex"], o["ID"]))
        self.choices = collections.defaultdict(list)
        for c in t["ChrCustomizationChoice"]:
            self.choices[c["ChrCustomizationOptionID"]].append(c)
        for v in self.choices.values():
            v.sort(key=lambda c: (c["OrderIndex"], c["ID"]))
        self.elements = collections.defaultdict(list)
        for e in t["ChrCustomizationElement"]:
            self.elements[e["ChrCustomizationChoiceID"]].append(e)
        for v in self.elements.values():
            v.sort(key=lambda e: e["ID"])
        self.layers = collections.defaultdict(list)
        for r in t["ChrModelTextureLayer"]:
            self.layers[r["CharComponentTextureLayoutsID"]].append(r)
        self.canvases = collections.defaultdict(dict)
        for r in t["ChrModelMaterial"]:
            self.canvases[r["CharComponentTextureLayoutsID"]][r["TextureType"]] = r
        self.sections = collections.defaultdict(list)
        for r in t["CharComponentTextureSections"]:
            self.sections[r["CharComponentTextureLayoutID"]].append(r)
        self.files = {}
        for r in t["TextureFileData"]:
            self.files.setdefault((r["MaterialResourcesID"], r["UsageType"]), r["FileDataID"])
        self.bit = {r["ID"]: r["PlayableRaceBit"] for r in t["ChrRaces"]}
        self.models = {}
        self.stood_in = 0

    def model(self, fdid):
        if fdid not in self.models:
            self.models[fdid] = Model(fdid)
        return self.models[fdid]

    def allowed(self, choice, race, klass, context):
        req = self.t["ChrCustomizationReq"].get(choice["ChrCustomizationReqID"])
        if not req:
            return True
        if not req["ReqType"] & context:
            return False
        if req["ClassMask"] and not (req["ClassMask"] & 0xFFFFFFFF) & (1 << (klass - 1)):
            return False
        mask = (req["RaceMasks"][0] & 0xFFFFFFFF) | (req["RaceMasks"][1] & 0xFFFFFFFF) << 32
        if mask and mask != (1 << 64) - 1:
            bit = self.bit.get(race, -1)
            if bit < 0 or bit >= 64 or not mask & (1 << bit):
                return False
        return True

    def for_players(self, choice):
        req = self.t["ChrCustomizationReq"].get(choice["ChrCustomizationReqID"])
        return not req or req["ReqType"] & (CREATE | BARBER)

    def default_look(self, model_id, race):
        look = {}
        for option in self.options[model_id]:
            for choice in self.choices[option["ID"]]:
                if self.allowed(choice, race, WARRIOR, CREATE):
                    look[option["ID"]] = choice
                    break
        return look

    def layer_ok(self, layout, layer, canvas):
        if layer["TextureSectionTypeBitMask"] == -1:
            return True
        mask = layer["TextureSectionTypeBitMask"] & 0xFFFFFFFF
        return any(0 <= s["SectionType"] < 32 and mask & (1 << s["SectionType"]) and s["Width"] > 0 and s["Height"] > 0
                   for s in self.sections[layout])

    def build(self, model_id, layout, look, race):
        """(group -> (value, modifier)), collections, types with a drawn layer: CustomizationBuild's output the walk reads."""
        t = self.t
        locked = []
        for choice in look.values():
            req = t["ChrCustomizationReq"].get(choice["ChrCustomizationReqID"])
            if req and req["ClassMask"] and not (req["ClassMask"] & 0xFFFFFFFF) & (1 << (WARRIOR - 1)):
                locked.append(req["ID"])
        if locked:
            look = dict(look)
            for option_id, choice in list(look.items()):
                req = t["ChrCustomizationReq"].get(choice["ChrCustomizationReqID"])
                if not req or req["ClassMask"] in (0, -1) or self.elements[choice["ID"]]:
                    continue
                for sibling in self.choices[option_id]:
                    other = t["ChrCustomizationReq"].get(sibling["ChrCustomizationReqID"])
                    if other and not (other["ClassMask"] & req["ClassMask"] & 0xFFFFFFFF) and self.elements[sibling["ID"]] and other["ID"] in locked:
                        look[option_id] = sibling
                        self.stood_in += 1
                        break
        taken = {c["ID"] for c in look.values()}
        values = {}
        modifiers = {}
        collections_ = []
        filled = set()
        unfiled = set()
        for choice in look.values():
            elements = self.elements[choice["ID"]]
            fallback = set()
            if not self.allowed(choice, race, WARRIOR, CREATE):
                variants = collections.defaultdict(list)
                for e in elements:
                    target = self.variant_target(e)
                    if e["RelatedChrCustomizationChoiceID"] and target:
                        variants[target].append(e)
                for group in variants.values():
                    options = {self.related_option(e) for e in group}
                    if len(group) >= 2 and len(options) == 1 and 0 not in options and \
                            not any(e["RelatedChrCustomizationChoiceID"] in taken for e in group):
                        fallback.add(group[0]["RelatedChrCustomizationChoiceID"])
            for e in elements:
                related = e["RelatedChrCustomizationChoiceID"]
                if related and related not in taken and related not in fallback:
                    continue
                g = t["ChrCustomizationGeoset"].get(e["ChrCustomizationGeosetID"])
                if g:
                    group = g["GeosetType"] & 0xFF
                    values[group] = -1 if g["GeosetID"] < 0 else g["GeosetID"]
                    if g["Modifier"] >= 0:
                        modifiers[group] = g["Modifier"]
                s = t["ChrCustomizationSkinnedModel"].get(e["ChrCustomizationSkinnedModelID"])
                if s:
                    collections_.append(s)
                m = t["ChrCustomizationMaterial"].get(e["ChrCustomizationMaterialID"])
                if m:
                    for layer in self.layers[layout]:
                        if m["ChrModelTextureTargetID"] not in layer["ChrModelTextureTargetID"]:
                            continue
                        canvas = self.canvases[layout].get(layer["TextureType"])
                        if not canvas or not self.layer_ok(layout, layer, canvas):
                            continue
                        if self.files.get((m["MaterialResourcesID"], 0)):
                            filled.add(layer["TextureType"])
                        else:
                            unfiled.add(layer["TextureType"])
        if locked:
            for canvas in self.canvases[layout].values():
                if canvas["Flags"] & 1 or canvas["TextureType"] in filled:
                    continue
                if self.canvas_rule(model_id, layout, canvas):
                    filled.add(canvas["TextureType"])
        for s in collections_:
            group = s["GeosetType"] & 0xFF
            values[group] = -1 if s["GeosetID"] < 0 else s["GeosetID"]
            if s["Modifier"] >= 0:
                modifiers[group] = s["Modifier"]
        visible = {0}
        for group in range(54):
            value = values.get(group, -2)
            if value == -2:
                value = self.defaults[group][1]
            elif value == -1:
                value = modifiers.get(group, -1)
                value = value if value != -1 else self.defaults[group][0]
            if 0 < value < 100:
                visible.add(group * 100 + value)
        return visible, collections_, filled

    def canvas_rule(self, model_id, layout, canvas):
        for layer in self.layers[layout]:
            if layer["TextureType"] != canvas["TextureType"] or not self.layer_ok(layout, layer, canvas):
                continue
            for option in self.options[model_id]:
                for choice in self.choices[option["ID"]]:
                    for e in self.elements[choice["ID"]]:
                        m = self.t["ChrCustomizationMaterial"].get(e["ChrCustomizationMaterialID"])
                        if m and not e["RelatedChrCustomizationChoiceID"] and m["ChrModelTextureTargetID"] and                                 m["ChrModelTextureTargetID"] in layer["ChrModelTextureTargetID"] and                                 self.files.get((m["MaterialResourcesID"], 0)):
                            return True
        return False

    def variant_target(self, e):
        t = self.t
        m = t["ChrCustomizationMaterial"].get(e["ChrCustomizationMaterialID"])
        if m:
            return (1, m["ChrModelTextureTargetID"])
        g = t["ChrCustomizationGeoset"].get(e["ChrCustomizationGeosetID"])
        if g:
            return (2, g["GeosetType"] & 0xFF)
        s = t["ChrCustomizationSkinnedModel"].get(e["ChrCustomizationSkinnedModelID"])
        if s:
            return (3, s["GeosetType"] & 0xFF)
        return None

    def related_option(self, e):
        c = self.t["ChrCustomizationChoice"].get(e["RelatedChrCustomizationChoiceID"])
        return c["ChrCustomizationOptionID"] if c else 0

    def empties(self, model, visible, filled):
        """(batch, slot, type, geoset) of each visible batch's slot nothing fills."""
        out = []
        for b, section, slots in model.batches:
            if model.geoset(section) not in visible:
                continue
            for slot in slots:
                ty = model.types[slot] if slot < len(model.types) else -1
                if ty == 0:
                    if not (slot < len(model.txid) and model.txid[slot]):
                        out.append((b, slot, ty, model.geoset(section)))
                elif ty not in filled:
                    out.append((b, slot, ty, model.geoset(section)))
        return out

    def measure(self, body, drawn, visible, section):
        """Size of a batch's section and how many of the rays from its centre the look's other triangles stop."""
        points = body.section_points(section)
        centre = [sum(p[i] for p in points) / len(points) for i in range(3)]
        across = max(max(p[i] for p in points) - min(p[i] for p in points) for i in range(3))
        triangles = []
        for model in drawn:
            for s in range(len(model.sections)):
                if model.geoset(s) in visible and not (model is body and s == section):
                    if len(model.sections[s]) and model.sections[s][3] > STUB_VERTICES:
                        triangles.extend(model.section_triangles(s))
        stopped = sum(1 for r in RAYS if ray_hits(centre, r, triangles))
        return len(points), across, stopped, centre


def main():
    w = Walk()
    t = w.t
    races = [r for r in t["ChrRaces"] if 0 <= r["PlayableRaceBit"] < 32]
    ids = sorted({r["ID"] for r in races} | {r["UnalteredVisualRaceID"] for r in races if r["UnalteredVisualRaceID"] > 0})
    by_model = {}
    for link in t["ChrRaceXChrModel"]:
        if link["ChrRacesID"] in ids:
            by_model.setdefault(link["ChrModelID"], (link["ChrRacesID"], link["Sex"]))

    looks = batches_seen = slots_seen = 0
    faults = {}
    bodies = 0
    report = []
    for model_id, (race, sex) in sorted(by_model.items()):
        chr_model = t["ChrModel"].get(model_id)
        display = t["CreatureDisplayInfo"].get(chr_model["DisplayID"])
        data = t["CreatureModelData"].get(display["ModelID"]) if display else None
        name = "%s %s (ChrModel %d)" % (t["ChrRaces"].get(race)["ClientFileString"], "MF"[sex], model_id)
        if not data or not data["FileDataID"]:
            faults[(name, "no model")] = {"look": "default"}
            continue
        bodies += 1
        layout = chr_model["CharComponentTextureLayoutID"]
        body = w.model(data["FileDataID"])
        base = w.default_look(model_id, race)
        variants = [("default", dict(base))]
        for option in w.options[model_id]:
            for choice in w.choices[option["ID"]]:
                if not w.for_players(choice):
                    continue
                relateds = {e["RelatedChrCustomizationChoiceID"] for e in w.elements[choice["ID"]]} or {0}
                for related in relateds:
                    look = dict(base)
                    look[option["ID"]] = choice
                    r = t["ChrCustomizationChoice"].get(related) if related else None
                    if r and not w.for_players(r):
                        continue
                    if r:
                        look[r["ChrCustomizationOptionID"]] = r
                    variants.append(("%s=%d%s" % (option["Name_lang"] or option["ID"], choice["ID"], "+%d" % related if r else ""), look))
        for label, look in variants:
            looks += 1
            visible, skinned, filled = w.build(model_id, layout, look, race)
            drawn = [body]
            for s in skinned:
                if s["CollectionsFileDataID"]:
                    try:
                        drawn.append(w.model(s["CollectionsFileDataID"]))
                    except Exception as e:  # a file the build does not have
                        faults.setdefault((name, "collection %d unreadable" % s["CollectionsFileDataID"]), {"look": label, "why": str(e)})
            for model in drawn:
                batches_seen += sum(1 for _, section, _s in model.batches if model.geoset(section) in visible)
                slots_seen += sum(len(_s) for _, section, _s in model.batches if model.geoset(section) in visible)
                for b, slot, ty, geoset in w.empties(model, visible, filled):
                    key = (name, model.fdid, slot, ty, geoset)
                    if key in faults:
                        faults[key]["looks"] += 1
                        continue
                    section = next(s for x, s, _s in model.batches if x == b)
                    verts, across, stopped, centre = w.measure(model, drawn, visible, section)
                    faults[key] = {"look": label, "looks": 1, "batch": b, "vertices": verts, "across": round(across, 4),
                                   "rays_stopped": stopped, "rays": len(RAYS), "centre": [round(x, 3) for x in centre]}
    stubs = {}
    real = {}
    for key, row in faults.items():
        if "vertices" in row and row["vertices"] <= STUB_VERTICES and row["across"] < STUB_ACROSS and row["rays_stopped"] == row["rays"]:
            stubs[key] = row
        else:
            real[key] = row
    print("%d bodies, %d looks, %d visible batches, %d slots read, %d stand-ins" % (bodies, looks, batches_seen, slots_seen, w.stood_in))
    print("empty, a stub no ray reaches: %d" % len(stubs))
    for key, row in sorted(stubs.items(), key=str):
        print("  ", key, row)
    print("empty, anything else: %d" % len(real))
    for key, row in sorted(real.items(), key=str):
        print("  ", key, row)
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "retail_body_slots.json"), "w", encoding="utf-8") as f:
        json.dump({"bodies": bodies, "looks": looks, "batches": batches_seen, "slots": slots_seen,
                   "stubs": [dict(zip(("body", "model", "slot", "type", "geoset"), k), **v) for k, v in stubs.items()],
                   "faults": [dict(zip(("body", "model", "slot", "type", "geoset"), k), **v) for k, v in real.items()]}, f, indent=1)
    return 1 if real else 0


if __name__ == "__main__":
    sys.exit(main())
