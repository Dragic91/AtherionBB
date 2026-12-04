"""Retail's files for the sky that no pack held.

  python tools/retail_sky_files.py <archive> noise      Data/Atherion/retail-sky.MPQ
  python tools/retail_sky_files.py <archive> skies      Data/Atherion/retail-sky-textures.MPQ
  python tools/retail_sky_files.py <archive> stars      Data/Atherion/retail-sky-stars.MPQ

The sky's dither: environments/stars/bluenoise_r_128x128.blp, FileDataID 3492766, read at 0x1011f3180, copied to a 128 by 128 texture at
0x1011ed7f0 and bound by the sky 0x1005b5b50 and the clouds 0x1005a6540. At FileData\\<id>.blp, as retail_files.py packs everything.

The sky models of Reforged's patch-E name 30 textures that are in none of its archives nor the game's (client/Tools/Parity/rendering/
sky_models.py), so those skies draw with holes. 29 are retail's own files, listed here by the path the model names; the thirtieth,
environments/stars/7arg_argus_background01_noships.blp, has no name in the community listfile.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_cdn  # noqa: E402
import storm  # noqa: E402

NOISE = 3492766
ROOTS = {
    "environments/stars/4579925_4616089.blp": 4616089,
    "environments/stars/7arg_argus_background02.blp": 1523625,
    "environments/stars/7arg_argus_background03.blp": 1524616,
    "environments/stars/7arg_argus_cloud03.blp": 1671779,
    "environments/stars/7arg_argus_floatingrock01.blp": 1525580,
    "environments/stars/7arg_argus_s1_felfire.blp": 1674941,
    "environments/stars/7arg_lavaburst01.blp": 1525585,
    "environments/stars/7arg_lavaburst01_glow.blp": 1525586,
    "environments/stars/7arg_lavaburst03.blp": 1627739,
    "environments/stars/7arg_lavaburst04.blp": 1660848,
    "environments/stars/7arg_lavawaterfalls.blp": 1525583,
    "environments/stars/7arg_s3_lavabrust_mask01.blp": 1627738,
    "environments/stars/7arg_slimebubbles01.blp": 1608704,
    "environments/stars/7arg_watercascade_color.blp": 1569546,
    "environments/stars/8riv_backgroundclouds_night.blp": 1999395,
    "environments/stars/8riv_backgroundclouds_twilight.blp": 1999393,
    "environments/stars/8riv_cloudblanket_night.blp": 1999409,
    "environments/stars/8riv_cloudblanket_twilight.blp": 1999407,
    "environments/stars/8swa_sky_clouds01_night.blp": 1720445,
    "environments/stars/8swa_sky_clouds02_night.blp": 1720448,
    "environments/stars/8xp_lordaeronscenario_overcast.blp": 1886174,
    "environments/stars/9ard_ardenwealdsky01_3220728.blp": 3220728,
    "environments/stars/9cas_feralsky01_3454119.blp": 3454119,
    "environments/stars/sha_clouds.blp": 1608705,
    "environments/stars/sha_clouds_light02.blp": 1625423,
    "environments/stars/t_vfx_fire01_a.blp": 1607467,
    "environments/stars/t_vfx_fire_anim02_128_full_desat.blp": 1119973,
    "environments/stars/uldum_nightclouds01.blp": 375999,
    "environments/stars/uldum_sunsetclouds01.blp": 375998,
}


# Of the sky's 585 textures 415 have a name in retail; these three alone are larger there: 512 against 256 (file by file, 2026-11-01)
LARGER = {
    "environments/stars/stars.blp": 130628,
    "environments/stars/stars2.blp": 130630,
    "environments/stars/netherstormstream02.blp": 130595,
}


def main():
    archive, part = sys.argv[1:3]
    wanted = {"FileData/%d.blp" % NOISE: NOISE} if part == "noise" else (LARGER if part == "stars" else ROOTS)
    failed = retail_cdn.fetch(list(wanted.values()), lenient=True) or {}
    files = []
    for path, fdid in wanted.items():
        if fdid in failed or not os.path.exists(retail_cdn.path(fdid)):
            print("FAIL", path, fdid)
            continue
        with open(retail_cdn.path(fdid), "rb") as f:
            files.append((path.replace("/", "\\"), f.read()))
    storm.write_archive(archive, files)
    print("packed %d files, %.1f MiB, into %s" % (len(files), sum(len(d) for _, d in files) / 1048576.0, archive))


if __name__ == "__main__":
    main()
