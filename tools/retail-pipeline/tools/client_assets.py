"""The game folder's manifest: every file of it that is ours or needed, by name, size and date, and what produces it.

  python -I pipeline/tools/client_assets.py          write docs/deploy/CLIENT_ASSETS.md from the game folder (paths.GAME)
  python -I pipeline/tools/client_assets.py --print  print it instead

GitHub holds none of these files. This page says where each comes from. Sizes and dates only, nothing is hashed or read
inside an archive. Run it after an archive is packed or a client is deployed. A new file no rule below takes is listed as
UNVERIFIED, not dropped: give it its rule here.
"""
import collections
import datetime
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths  # noqa: E402

OUT = os.path.join(paths.ROOT, "..", "docs", "deploy", "CLIENT_ASSETS.md")

BUILT, STOCK, RETAIL, OURS, REFORGED, UNKNOWN = "built from source", "stock 3.3.5 client", "retail, by the pipeline", "ours, by the pipeline", "Project Reforged", "UNVERIFIED"
ORDER = [BUILT, OURS, RETAIL, REFORGED, STOCK, UNKNOWN]

BIN = r"`client\BuildAtherion.bat`, into `client\bin\Win`"
SPELLS = "`retail_spells.py pack %s <archive>`"
FILES = "`retail_spells.py files %s <archive>`"
UNTRACED = "no tool, document or commit names this archive"

# First match wins. Names are matched in lower case against the path under the game folder.
RULES = [
    (r"atherion\.exe$|warcraftxl\.dll$|xviddecoder\.dll$|atherion\.pdb$|warcraftxl\.pdb$", BUILT, BIN),
    (r"wow\.exe$", STOCK, "the 32-bit reference client; same size as `Wow.exe.stock`, a later date"),
    (r"version\.dll\.disabled$", UNKNOWN, "an injected DLL, switched off: Atherion.exe loads none. Not needed to play"),
    (r"[^/]+\.(exe|dll|stock)$", STOCK, "the 3.3.5a install"),
]
ATHERION = [
    (r"atherion-branding\.mpq", OURS, "`atherion_branding.py pack <archive>`"),
    (r"manastorm-tables\.mpq", OURS, "`manastorm_pack.py tables <dir>`: Ascension's Manastorm tables, ManastormEncounter.dbc, and the appendices "
                                     "of the shared tables (S5.4: `manastorm_dbc.py`); `manastorm_pack.py check <dir>`, `manastorm_dbc.py --check --archive <dir>`"),
    (r"manastorm-interface\.mpq", OURS, "`manastorm_pack.py interface <dir>`: the built-in add-on and its art"),
    (r"atherion-glyph-art\.mpq", STOCK, "`glyph_art.py <archive>`: 3.3.5's glyph wheel under its own path, retail-art.MPQ shadows the game's"),
    (r"retail-arachnophobia\.mpq", RETAIL, "`retail_arachnophobia.py <archive>`"),
    (r"retail-art\.mpq", RETAIL, "`retail_art.py pack <archive>`"),
    (r"retail-db2-helm\.mpq", RETAIL, "`retail_files.py` table pack, commit 1eeab396 (HelmetAnimScaling); command not recorded"),
    (r"retail-errorcube\.mpq", RETAIL, "`retail_errorcube.py`"),
    (r"retail-filedata\.mpq", RETAIL, "`retail_filedata.py`"),
    (r"retail-forms-tables\.mpq", RETAIL, SPELLS % "spells-68996-351239"),
    (r"retail-game\.mpq", RETAIL, "`retail_game.py pack <archive>`"),
    (r"retail-glide-visuals\.mpq", RETAIL, "`retail_glide_events.py <archive>`"),
    (r"retail-dissolve\.mpq", RETAIL, "`retail_dissolve_files.py <archive>`"),
    (r"retail-litsphere\.mpq", RETAIL, "`retail_litsphere_files.py <archive>`"),
    (r"retail-water\.mpq", RETAIL, "`retail_water_files.py <archive>`"),
    (r"retail-far-colors\.mpq", OURS, "`far_colors.py <archive>`: far terrain's colours on retail's three far land maps: dry vertices near land's own ground from the ADTs (ledger LR39), water 3.3.5's minimap tiles, ledger LR14; `far_colors.py --check <archive>`, `far_albedo.py --check <archive>`"),
    (r"retail-far-objects\.mpq", OURS, "`far_objects.py <archive>`: every placed object past its own model, cut down from the world's own models and placed by its ADTs' lists, ledger LR18; `far_objects.py --check <archive>`, `--mutate`"),
    (r"world-art-(tables|models|models-\d+|far-objects)\.mpq", OURS, "`world_art.py`: modern retail models and terrain layers on 3.3.5's placements, stock's collision kept, ledger LR33; removing the three brings back what stood"),
    (r"retail-name-fixes\.mpq", OURS, "`world_names_fix.py <archive>`: texture rows no file answers, mended by rule"),
    (r"retail-water-fields\.mpq", OURS, "`water_fields.py`: shore and flow baked from 3.3.5's heights, read only under `waterPbrFields`"),
    (r"retail-sky-(cities2|planets|resampled)\.mpq", RETAIL, "read by nothing any more or lose to retail-sky-lights and -sun: ledger LR4 says remove them at the deploy"),
    (r"retail-sky\.mpq", RETAIL, "`retail_sky_files.py <archive> noise`"),
    (r"retail-sky-textures\.mpq", RETAIL, "`retail_sky_files.py <archive> skies`"),
    (r"retail-sky-stars\.mpq", RETAIL, "`retail_sky_files.py <archive> stars`"),
    (r"retail-sky-lights\.mpq", RETAIL, "`rendering/sky_retail_lights.py pack <archive>`: every Light row's sets, retail's zone polygons, retail's skies"),
    (r"retail-sky-sun\.mpq", RETAIL, "retail's sun, moons, glares as they are: FileDataIDs 186220, 4629581, 4629582, 186221, 186182"),
    (r"retail-glue-sounds\.mpq", RETAIL, "`retail_glue_sounds.py <archive>`"),
    (r"retail-glue\.mpq", RETAIL, "`retail_glue.py pack <archive>`"),
    (r"retail-guild-tabards\.mpq", RETAIL, "`retail_guild_tabards.py <archive>`"),
    (r"retail-interface-\d+\.mpq", RETAIL, "`retail_interface.py pack <folder>`"),
    (r"retail-items-[a-z-]*tables\.mpq", RETAIL, "`retail_items.py pack <request> <archive>`"),
    (r"retail-items-[a-z-]+-\d+\.mpq", RETAIL, "`retail_items.py files <request> <stem>`"),
    (r"retail-journal-models\.mpq", RETAIL, "`retail_journal_models.py pack <mpq>`"),
    (r"retail-login\.mpq", RETAIL, "`retail_files.py pack`: the login scene's closure; command not recorded"),
    (r"retail-m3\.mpq", RETAIL, "`retail_m3_pack.py`"),
    (r"retail-markers-tables\.mpq", RETAIL, SPELLS % "spells-84996-84997-84998"),
    (r"retail-markers-files\.mpq", RETAIL, FILES % "spells-84996-84997-84998"),
    (r"retail-mounts-gaps\.mpq", RETAIL, "F257's gaps, 133 files by `retail_files.py pack`; command not recorded"),
    (r"retail-mounts-skins-\d+\.mpq", RETAIL, "`retail_mount_skins.py <archive>`"),
    (r"retail-mounts-tables\.mpq", RETAIL, "`retail_mounts.py pack <archive>`"),
    (r"retail-mounts-(visuals-)?\d+\.mpq", RETAIL, "`retail_mounts.py files <stem>`"),
    (r"retail-outfit-visual\.mpq", RETAIL, "commit 3f02b7b4, an outfit's kit; command not recorded"),
    (r"retail-outline\.mpq", UNKNOWN, UNTRACED),
    (r"retail-races-\d+\.mpq", RETAIL, "`retail_races.py pack <folder>`"),
    (r"retail-reforged-gaps\.mpq", RETAIL, "`reforged_gaps.py <archive>`"),
    (r"retail-skyriding-sounds\.mpq", RETAIL, "`retail_flight_files.py`"),
    (r"retail-items-tables2\.mpq", RETAIL, "`retail_items.py merge-tables <archive> retail-items-tables retail-items-named-tables retail-items-extra-tables`"),
    (r"retail-tables2\.mpq", RETAIL, "the four tables retail-tables holds a key behind, `retail_cdn.read` of each: ledger LR9"),
    (r"retail-texture-gaps\.mpq", RETAIL, "`texture_gaps.py pack <archive>`, offline_check.py's list"),
    (r"retail-ui-gaps\.mpq", RETAIL, "`retail_ui_gaps.py`"),
    (r"retail-skyriding-tables\.mpq", RETAIL, SPELLS % "skyriding"),
    (r"retail-skyriding-tree\.mpq", RETAIL, SPELLS % "skyriding-tree"),
    (r"retail-skyriding-visuals\.mpq", RETAIL, FILES % "skyriding"),
    (r"retail-spellvisuals-tables\.mpq", RETAIL, "`retail_spell_visuals.py pack <archive>`"),
    (r"retail-spellvisuals-([a-z]+-)?\d+\.mpq", RETAIL, "`retail_spell_visuals.py files <stem>`"),
    (r"retail-spell-overlays\.mpq", RETAIL, "`retail_spell_overlays.py pack <archive>`"),
    (r"retail-tables\.mpq", RETAIL, "`retail_files.py pack <archive> tables`"),
    (r"retail-visuals-tables\.mpq", RETAIL, "`retail_files.py pack <archive> 1284820.db2 1343605.db2 982461.db2 1239842.db2 1328721.db2`"),
    (r"retail-test\.mpq", UNKNOWN, UNTRACED),
    (r"retail-toys-items\.mpq", RETAIL, "`retail_toys.py pack <archive>`"),
    (r"retail-toys-tables\.mpq", RETAIL, SPELLS % "toys"),
    (r"retail-toys-visuals\.mpq", RETAIL, FILES % "toys"),
    (r"retail-creatures-tables2?\.mpq", RETAIL, "`retail_creatures.py tables <archive>`"),
    (r"retail-creatures-tables[3-5]\.mpq", RETAIL, "`retail_npc_textures.py`, runs left behind while clients held the pack open; only tables6 is needed: ledger LR6"),
    (r"retail-creatures-tables6\.mpq", RETAIL, "`retail_npc_textures.py`: ledger LR6"),
    (r"retail-itemvisual-models\.mpq", RETAIL, "`retail_files.py pack <archive> <id>.m2 ...`: ItemVisuals' models no archive held, offline_check.py's list: ledger LR9"),
    (r"retail-creatures-\d+\.mpq", RETAIL, "`retail_creatures.py pack <stem>`"),
    (r"retail-transforms-tables\.mpq", RETAIL, "`retail_transforms.py pack <archive>`"),
    (r"retail-transforms-files-\d+\.mpq", RETAIL, "`retail_transforms.py files <stem>`"),
    (r"retail-ui-effects\.mpq", RETAIL, "`retail_ui_effects.py <archive>`"),
    (r"retail-ui-sounds\.mpq", RETAIL, "`retail_ui_sounds.py pack <archive>`"),
    (r"retail-creator-kits\.mpq", RETAIL, "`retail_creator_kits.py pack <archive>`"),
    (r"retail-namegen-tables\.mpq", RETAIL, "`retail_db2_records.py pack <archive> NameGen`"),
    (r"retail-camp-ring\.mpq", RETAIL, "`retail_files.py pack <archive> 1246566.blp`"),
    (r"retail-warband\.mpq", RETAIL, "`retail_files.py pack <archive> warband`"),
    (r"retail-wardrobe\.mpq", RETAIL, "`retail_wardrobe.py`"),
    (r"retail-world-(textures|stock|wmo)(-\d+)?\.mpq", RETAIL, "`retail_world_assets.py pack`"),
    (r"retail-ground-(textures|models|tables)[23]?\.mpq", RETAIL, "`retail_ground_assets.py pack`"),
    (r"retail-world-icons\.mpq", RETAIL, "`retail_files.py pack`, ISSUES 42; command not recorded"),
]
# Each folder of the game that this page leaves out, and why: a machine's own state, never shipped.
LEFT_OUT = ".claude Cache DLL_Logs Eclipse Errors Logs Screenshots WTF WardrobeDev _removed".split()
FOLDERS = (("Fonts", UNKNOWN, "three fonts, JetBrainsMono among them; their origin is not traced"), ("Interface", STOCK, "the 3.3.5a install's add-on folder; ours arrive in the MPQs"))
NEEDED = re.compile(r"\.(exe|dll|pdb|disabled|stock)$", re.I)


def rule(rel):
    low = rel.lower().replace("\\", "/")
    if low.startswith("data/atherion/"):
        name = low.rsplit("/", 1)[1]
        for rx, origin, step in ATHERION:
            if re.fullmatch(rx, name):
                return origin, step
        return UNKNOWN, "no rule in `client_assets.py`"
    if re.fullmatch(r"data/patch-[a-z]\.mpq", low):
        return REFORGED, "the site's download, as it is ([DEPLOY.md](DEPLOY.md))"
    if low.startswith("data/"):
        return STOCK, "the 3.3.5a install"
    for rx, origin, step in RULES:
        if re.fullmatch(rx, low):
            return origin, step
    return UNKNOWN, "no rule in `client_assets.py`"


def stat(path):
    s = os.stat(path)
    return s.st_size, datetime.datetime.fromtimestamp(s.st_mtime).strftime("%Y-%m-%d %H:%M")


def listing():
    rows, game = [], paths.GAME
    for f in sorted(os.listdir(game)):
        if os.path.isfile(os.path.join(game, f)) and NEEDED.search(f):
            rows.append((f,) + stat(os.path.join(game, f)) + rule(f))
    for sub in ("Data", "Data/enUS", "Data/Atherion"):
        folder = os.path.join(game, sub)
        for f in sorted(os.listdir(folder)):
            if f.lower().endswith(".mpq"):
                rows.append((sub + "/" + f,) + stat(os.path.join(folder, f)) + rule(sub + "/" + f))
    for sub, origin, step in FOLDERS:
        size, newest, count = 0, 0, 0
        for d, _, names in os.walk(os.path.join(game, sub)):
            for n in names:
                s = os.stat(os.path.join(d, n))
                size, newest, count = size + s.st_size, max(newest, s.st_mtime), count + 1
        date = datetime.datetime.fromtimestamp(newest).strftime("%Y-%m-%d %H:%M") if count else "-"
        rows.append(("%s/ (%d files)" % (sub, count), size, date, origin, step))
    return rows


def render(rows):
    by = collections.defaultdict(list)
    for r in rows:
        by[r[3]].append(r)
    out = ["# Client assets", "",
           "Generated by `python -I pipeline/tools/client_assets.py`: do not edit. Every file of the game folder that is ours or needed, by name, size and date, and what "
           "produces it. Sizes and dates only: nothing is hashed. None of these files is in the repository (`.gitignore`). Tools are in `pipeline/tools/`. "
           "[DEPLOY.md](DEPLOY.md) says how they reach a game folder.", "",
           "\"Command not recorded\" means the tool is known and the arguments of the run are not. UNVERIFIED means what the row says, and nothing more is claimed.", "",
           "| Origin | Files | Bytes |", "|---|---:|---:|"]
    for o in ORDER:
        if by[o]:
            out.append("| %s | %d | %s |" % (o, len(by[o]), format(sum(r[1] for r in by[o]), ",")))
    out.append("")
    for o in ORDER:
        if by[o]:
            out += ["## " + o, "", "| File | Bytes | Date | Produced by |", "|---|---:|---|---|"]
            out += ["| `%s` | %s | %s | %s |" % (r[0], format(r[1], ","), r[2], r[4]) for r in by[o]]
            out.append("")
    out += ["## Left out", "", "A machine's own state, or nothing a client needs: " + ", ".join("`%s/`" % f for f in LEFT_OUT) + "; logs.", ""]
    return "\n".join(out)


def main():
    rows = listing()
    text = render(rows)
    if "--print" in sys.argv:
        print(text)
        return
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf8", newline="\n") as f:
        f.write(text)
    print(len(rows), "rows,", sum(1 for r in rows if r[3] == UNKNOWN), "UNVERIFIED")


main()
