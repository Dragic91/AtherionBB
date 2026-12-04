"""Every file retail's character customization needs, found through retail's own tables, and the archives that
carry them.

  python tools/retail_races.py list                      the races, their bodies and the files they reach, by kind
  python tools/retail_races.py pack <folder>             fetch everything and pack it into <folder>\\retail-races-N.MPQ

The races are every ChrRaces row with a playable bit (PlayableRaceBit 0..31), and every race those name as a
form or fallback (UnalteredVisualRaceID, UnalteredVisualCustomizationRaceID, NeutralRaceID, the model, texture and
helmet-animation fallbacks), followed to the end: Worgen bring their human form (23), Dracthyr their visage
(75 / 76), the allied races the bodies they fall back to. Their bodies are ChrRaceXChrModel -> ChrModel (and its
model, texture and helmet fallbacks) -> CreatureDisplayInfo -> CreatureModelData, with ChrModel's own skeleton.
Beside the races, every other ChrModel retail customizes is taken too: the druid forms (bear, cat, aquatic, travel,
flight, moonkin, treant), the warlock demons (imp to wrathguard) and the dragonriding mounts -- no table ties them to
a class, their choices are gated by ChrCustomizationReq. Their customization is every ChrCustomizationOption of
those bodies -> choices -> elements, each element's files:
materials (MaterialResourcesID -> every TextureFileData variant), skinned collections, bone sets, conditional
models and display infos. retail_files.Closure then follows every model and skeleton to its skins, textures,
animations, skeletons, bone sets, physics and particle models. Nothing is chosen by hand.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_db2  # noqa: E402
import retail_files  # noqa: E402

RACE_LINKS = ["UnalteredVisualRaceID", "UnalteredVisualCustomizationRaceID", "NeutralRaceID",
              "MaleModelFallbackRaceID", "FemaleModelFallbackRaceID", "MaleTextureFallbackRaceID",
              "FemaleTextureFallbackRaceID", "HelmetAnimScalingRaceID"]
MODEL_LINKS = ["ModelFallbackChrModelID", "TextureFallbackChrModelID", "HelmVisFallbackChrModelID"]
ARCHIVE_LIMIT = 1536 << 20  # bytes of files per archive: well inside what Storm's 32-bit archive offsets reach


def playable(race):
    return 0 <= race["PlayableRaceBit"] < 32


def races(t):
    found = sorted(r["ID"] for r in t["ChrRaces"] if playable(r))
    pending = list(found)
    while pending:
        r = t["ChrRaces"].get(pending.pop())
        for key in RACE_LINKS:
            other = r[key]
            if other and other not in found and t["ChrRaces"].get(other):
                found.append(other)
                pending.append(other)
    return sorted(found)


def bodies(t, race_ids, every_customized=True):
    """The races' bodies and their fallbacks; `every_customized` adds every other ChrModel with options (druid forms,
    demons, mounts): retail's whole set, not wanted when only some races are walked (forever_merge: Skyborne)."""
    models = sorted({x["ChrModelID"] for x in t["ChrRaceXChrModel"] if x["ChrRacesID"] in race_ids} |
                    ({o["ChrModelID"] for o in t["ChrCustomizationOption"] if t["ChrModel"].get(o["ChrModelID"])}
                     if every_customized else set()))
    pending = list(models)
    while pending:
        m = t["ChrModel"].get(pending.pop())
        for key in MODEL_LINKS:
            other = m[key]
            if other and other not in models and t["ChrModel"].get(other):
                models.append(other)
                pending.append(other)
    return sorted(models)


class Roots:
    """The files the races name directly, with why (for the listing)."""

    def __init__(self, t):
        self.t = t
        self.files = {}   # fdid -> ext
        self.why = {}     # kind -> count
        self.missing = []
        self._mrid = None

    def add(self, fdid, ext, why):
        if fdid and fdid not in self.files:
            self.files[fdid] = ext
            self.why[why] = self.why.get(why, 0) + 1

    def display(self, display_id, why):
        d = self.t["CreatureDisplayInfo"].get(display_id)
        if not d:
            if display_id:
                self.missing.append("%s: CreatureDisplayInfo %d" % (why, display_id))
            return
        self.model_data(d["ModelID"], why)
        for texture in d["TextureVariationFileDataID"]:
            self.add(texture, "blp", why + " texture")

    def model_data(self, model_data_id, why):
        m = self.t["CreatureModelData"].get(model_data_id)
        if not m:
            if model_data_id:
                self.missing.append("%s: CreatureModelData %d" % (why, model_data_id))
            return
        self.add(m["FileDataID"], "m2", why)

    def material(self, mrid, why):
        if self._mrid is None:
            self._mrid = {}
            for row in self.t["TextureFileData"]:
                self._mrid.setdefault(row["MaterialResourcesID"], []).append(row["FileDataID"])
        textures = self._mrid.get(mrid, [])
        if not textures and mrid:
            self.missing.append("%s: MaterialResources %d has no texture" % (why, mrid))
        for fdid in textures:
            self.add(fdid, "blp", why)


def roots(t, race_ids=None):
    """Every file the races' customization names. `t` is any tables object (retail_db2.Tables, or
    realm_customizations.ForeverTables for Forever's); `race_ids` walks those races only (their bodies' fallbacks still
    followed), not every playable race and every customized body."""
    every = race_ids is None
    race_ids = races(t) if every else sorted(race_ids)
    model_ids = bodies(t, race_ids, every)
    out = Roots(t)
    for m in model_ids:
        model = t["ChrModel"].get(m)
        out.display(model["DisplayID"], "body")
        out.add(model["SkeletonFileDataID"], "skel", "body skeleton")

    options = {o["ID"] for o in t["ChrCustomizationOption"] if o["ChrModelID"] in model_ids}
    choices = {c["ID"] for c in t["ChrCustomizationChoice"] if c["ChrCustomizationOptionID"] in options}
    elements = [e for e in t["ChrCustomizationElement"] if e["ChrCustomizationChoiceID"] in choices]
    for e in elements:
        if e["ChrCustomizationMaterialID"]:
            m = t["ChrCustomizationMaterial"].get(e["ChrCustomizationMaterialID"])
            if m:
                out.material(m["MaterialResourcesID"], "customization texture")
        if e["ChrCustomizationSkinnedModelID"]:
            s = t["ChrCustomizationSkinnedModel"].get(e["ChrCustomizationSkinnedModelID"])
            if s:
                out.add(s["CollectionsFileDataID"], "m2", "skinned collection")
        if e["ChrCustomizationBoneSetID"]:
            b = t["ChrCustomizationBoneSet"].get(e["ChrCustomizationBoneSetID"])
            if b:
                out.add(b["BoneFileDataID"], "bone", "bone set")
                out.add(b["ModelFileDataID"], "m2", "bone set model")
        if e["ChrCustomizationCondModelID"]:
            c = t["ChrCustomizationCondModel"].get(e["ChrCustomizationCondModelID"])
            if c:
                out.model_data(c["CreatureModelDataID"], "conditional model")
        if e["ChrCustomizationDisplayInfoID"]:
            d = t["ChrCustomizationDisplayInfo"].get(e["ChrCustomizationDisplayInfoID"])
            if d:
                out.display(d["CreatureDisplayInfoID"], "display info (form)")
    return race_ids, model_ids, len(options), len(choices), len(elements), out


def main():
    args = sys.argv[1:]
    if not args or args[0] not in ("list", "pack") or (args[0] == "pack" and len(args) != 2):
        print(__doc__)
        sys.exit(2)
    t = retail_db2.Tables()
    race_ids, model_ids, options, choices, elements, found = roots(t)
    print("races (%d): %s" % (len(race_ids), " ".join("%d %s" % (r, t["ChrRaces"].get(r)["ClientFileString"])
                                                      for r in race_ids)))
    print("bodies (%d): %s" % (len(model_ids), " ".join(map(str, model_ids))))
    print("customization: %d options, %d choices, %d elements" % (options, choices, elements))
    print("files named by the tables: %d %s" % (len(found.files), found.why))
    for m in found.missing:
        print("  not in the tables:", m)

    closure = retail_files.Closure()
    for fdid, ext in found.files.items():
        closure.add(fdid, ext)
    failed = closure.fetch()
    kinds = {}
    for ext in closure.files.values():
        kinds[ext] = kinds.get(ext, 0) + 1
    print("files reached: %d %s" % (len(closure.files), kinds))
    for fdid, reason in sorted(failed.items()):
        print("  FAIL %d.%s %s" % (fdid, closure.files.get(fdid), reason))

    if args[0] == "pack":
        os.makedirs(args[1], exist_ok=True)
        batch, size, n = retail_files.Closure(), 0, 0
        for fdid, ext in sorted(closure.files.items()):
            source = retail_files.source(fdid, ext)
            if not source:
                continue
            length = os.path.getsize(source)
            if batch.files and size + length > ARCHIVE_LIMIT:
                n += 1
                count, total = retail_files.pack(os.path.join(args[1], "retail-races-%d.MPQ" % n), batch)
                print("packed %d files (%.1f MiB) into retail-races-%d.MPQ" % (count, total / 1048576.0, n))
                batch, size = retail_files.Closure(), 0
            batch.files[fdid] = ext
            size += length
        if batch.files:
            n += 1
            count, total = retail_files.pack(os.path.join(args[1], "retail-races-%d.MPQ" % n), batch)
            print("packed %d files (%.1f MiB) into retail-races-%d.MPQ" % (count, total / 1048576.0, n))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
