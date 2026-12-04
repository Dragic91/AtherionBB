"""Retail's guild tabard art: every texture retail draws a guild's tabard with, fetched and packed at
FileData\\<id>.blp.

  python tools/retail_guild_tabards.py <archive>

The emblems (GuildEmblem: a retail body's tabard model takes one as its texture type 18, the interface's guild
frames show them) and the tabard's and shirt's layers on the body's torso (GuildTabardBackground, GuildTabardBorder,
GuildTabardEmblem, GuildShirtBackground, GuildShirtBorder: retail's 0x100071010 / 0x100071410).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_files  # noqa: E402

TABLES = (("GuildEmblem", "TextureFileDataID"), ("GuildTabardBackground", "FileDataID"),
          ("GuildTabardBorder", "FileDataID"), ("GuildTabardEmblem", "FileDataID"),
          ("GuildShirtBackground", "FileDataID"), ("GuildShirtBorder", "FileDataID"))


def textures():
    from retail_db2 import Tables
    t = Tables()
    out = set()
    for table, column in TABLES:
        out.update(r[column] for r in t[table] if r[column])
    return sorted(out)


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return
    roots = textures()
    closure = retail_files.Closure()
    for fdid in roots:
        closure.add(fdid, "blp")
    failed = closure.fetch()
    count, size = retail_files.pack(sys.argv[1], closure)
    print("%s: %d textures, %.1f MiB%s" % (sys.argv[1], count, size / 1048576.0,
          "; %d the CDN could not give" % len(failed) if failed else ""))


if __name__ == "__main__":
    main()
