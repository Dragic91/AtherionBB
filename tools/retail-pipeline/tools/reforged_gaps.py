"""The doodads Project Reforged's map objects place and its four world archives do not carry.

  python tools/reforged_gaps.py <archive>

The name says the first use; it also holds what they ship broken (TEXTURES).

Reforged's B, D, E and M replace the world's art (DEPLOY.md). Six doodads their taurentallhut.wmo and
winterspringfrostsaberrock.wmo place are in none of them nor in the game's archives, so each drew as the error cube and
was named in Logs/MissingModels.log. They are retail's own models: Blizzard's bytes, each at the path the map object
names (the client takes any file for a retail model by its content, M2Shared.cpp), what it names at FileData/<id>.<ext>.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_cdn  # noqa: E402
import retail_files  # noqa: E402

ROOTS = {
    "world/expansion06/doodads/tauren/7tr_tauren_wallhanging02.m2": 1255330,
    "world/expansion06/doodads/tauren/7tr_tauren_wallhanging03.m2": 1255329,
    "world/expansion06/doodads/tauren/7tr_tauren_wallhanging_large06.m2": 1313519,
    "world/expansion09/doodads/highlands/10hgl_caveicicle_c01.m2": 4325226,
    "world/expansion09/doodads/highlands/10hgl_caveicicle_c02.m2": 4325227,
    "world/expansion09/doodads/highlands/10hgl_groundivy_snow_b01.m2": 4096832,
}

# Three textures they ship broken, each read as a failed texture and drawn as the default colour: two are a web page saved
# as .blp (their download of it failed), one is BLP1, which no client of this age reads. Retail's own at the same path.
TEXTURES = {
    "world/expansion07/doodads/zuldazarzone/8zul_jungletreetrunk_01.blp": 1683980,
    "world/expansion07/doodads/zuldazarzone/8zul_jungletree_canopy_01.blp": 1683981,
    "dungeons/textures/hyjal/ce_spiderwebtop_directional.blp": 514941,
}


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 1
    import storm
    closure = retail_files.Closure()
    for fdid in ROOTS.values():
        closure.add(fdid, "m2")
    failed = closure.fetch()
    for fdid, reason in failed.items():
        print("FAIL", fdid, closure.files.get(fdid), reason)
    files = []
    for fdid, ext in sorted(closure.files.items()):
        cached = retail_files.source(fdid, ext)
        if cached:
            with open(cached, "rb") as f:
                files.append((retail_files.name(fdid, ext), f.read()))
    for path, fdid in ROOTS.items():
        with open(retail_cdn.path(fdid), "rb") as f:
            files.append((path, f.read()))
    retail_cdn.fetch(list(TEXTURES.values()))
    for path, fdid in TEXTURES.items():
        with open(retail_cdn.path(fdid), "rb") as f:
            data = f.read()
        if data[:4] != b"BLP2":
            print("FAIL", fdid, path, data[:4])
            failed[fdid] = "not BLP2"
        files.append((path, data))
    storm.write_archive(sys.argv[1], files)
    print("packed %d files, %.1f MiB, into %s" % (len(files), sum(len(d) for _, d in files) / 1048576.0, sys.argv[1]))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
