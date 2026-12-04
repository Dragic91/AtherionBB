"""Retail's interface effects: every model retail's interface plays in its model scenes as a scripted animation effect
(UiScriptedAnimationEffect.Visual: the talents' purchase bursts, the toasts' and widgets' sparkles, ...), with all it
names (skins, textures, animations, skeletons), fetched and packed at FileData\\<id>.<ext>.

  python tools/retail_ui_effects.py <archive>      the effects' files into <archive>

Without its file a model scene draws the engine's error model (a checkered cube) where retail draws the effect.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_files  # noqa: E402


def visuals():
    from retail_db2 import Tables
    return sorted({r["Visual"] for r in Tables()["UiScriptedAnimationEffect"] if r["Visual"]})


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return
    roots = visuals()
    closure = retail_files.Closure()
    for fdid in roots:
        closure.add(fdid, "m2")
    failed = closure.fetch()
    count, size = retail_files.pack(sys.argv[1], closure)
    print("%s: %d effect models, %d files, %.1f MiB%s" % (sys.argv[1], len(roots), count, size / 1048576.0,
          "; %d the CDN could not give" % len(failed) if failed else ""))


if __name__ == "__main__":
    main()
