"""The files of every creature display dressed by retail's customization system (the customizable mounts): the baked
skin of each mount display (CreatureDisplayInfoExtra.BakeMaterialResourcesID, HDBakeMaterialResourcesID), each choice its
CreatureDisplayInfoOption rows name, and for those choices' elements the textures of their materials and the skinned
models, less what the game's archives hold.

  python tools/retail_mount_skins.py <archive>
"""
import collections
import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from retail_db2 import Tables  # noqa: E402
import retail_files  # noqa: E402
from paths import GAME_DATA  # noqa: E402
from retail_items import held_names  # noqa: E402


def main():
    t = Tables()
    choices = {r["ChrCustomizationChoiceID"] for r in t["CreatureDisplayInfoOption"]}
    textures = collections.defaultdict(list)
    for r in t["TextureFileData"]:
        textures[r["MaterialResourcesID"]].append(r["FileDataID"])
    materials = {r["ID"]: r for r in t["ChrCustomizationMaterial"]}
    skinned = {r["ID"]: r for r in t["ChrCustomizationSkinnedModel"]}
    files = set()
    models = set()
    for e in t["ChrCustomizationElement"]:
        if e["ChrCustomizationChoiceID"] not in choices:
            continue
        material = materials.get(e["ChrCustomizationMaterialID"])
        if material:
            files.update(textures[material["MaterialResourcesID"]])
        model = skinned.get(e["ChrCustomizationSkinnedModelID"])
        if model and model["CollectionsFileDataID"]:
            models.add(model["CollectionsFileDataID"])
    displays = {r["ID"]: r for r in t["CreatureDisplayInfo"]}
    extras = t["CreatureDisplayInfoExtra"]
    baked = 0
    for r in t["MountXDisplay"]:
        display = displays.get(r["CreatureDisplayInfoID"])
        extra = extras.get(display["ExtendedDisplayInfoID"]) if display and display["ExtendedDisplayInfoID"] else None
        if extra:
            for key in ("BakeMaterialResourcesID", "HDBakeMaterialResourcesID"):
                for fdid in textures.get(extra[key], []):
                    files.add(fdid)
                    baked += 1
    print("%d baked skins" % baked)
    held = held_names([p for p in glob.glob(os.path.join(GAME_DATA, "Atherion", "*.MPQ"))
                       if os.path.basename(p).lower() != os.path.basename(sys.argv[1]).lower()])
    closure = retail_files.Closure()
    missing = 0
    for fdid in sorted(files):
        if retail_files.name(fdid, "blp").lower() not in held:
            closure.add(fdid, "blp")
            missing += 1
    for fdid in sorted(models):
        closure.add(fdid, "m2")
    print("%d choices, %d textures (%d missing), %d skinned models" % (len(choices), len(files), missing, len(models)))
    failed = closure.fetch()
    closure.files = {k: v for k, v in closure.files.items() if retail_files.name(k, v).lower() not in held}
    count, size = retail_files.pack(sys.argv[1], closure)
    print("%s: %d files, %.1f MiB%s" % (sys.argv[1], count, size / 1048576.0, "; %d not given" % len(failed) if failed else ""))


main()
