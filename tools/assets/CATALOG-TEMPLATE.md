# Bronzebeard private asset pack - CATALOG TEMPLATE (commit-safe)

Structure of `E:\Bronzebeard\assets-private\CATALOG.md`. **No client art here** - the real catalog, images and videos stay outside the repo (D-032). Regenerate with:

```bash
# WSL; needs ffmpeg, python3-pil
cd /mnt/e/Bronzebeard/repo/tools/assets
python3 -I make_hero_loops.py --client /mnt/e/Bronzebeard/game/client --list hero-loops.list --out /mnt/e/Bronzebeard/assets-private/video
python3 -I extract_asset_pack.py --client /mnt/e/Bronzebeard/game/client \
    --mpqcli /mnt/e/Bronzebeard/tools/mpqcli/v0.12.0/mpqcli-windows-x86_64.exe \
    --listings /mnt/e/Bronzebeard/game/listings --list asset-pack.list --out /mnt/e/Bronzebeard/assets-private
python3 -I make_catalog.py --pack /mnt/e/Bronzebeard/assets-private --template CATALOG-TEMPLATE.md
```

Folder layout (all under assets-private/):

| folder | content | count (last build) |
|---|---|---|
| video/ | hero loops `<name>-{1280,1920}.{webm,mp4}`, posters `<name>-poster-{1280,1920}.{jpg,webp}`, loops.json, TIMESTAMPS.md | 11 loops |
| realm/ | Realm card art & realm titles | 28 |
| logos/ | Logos, brand, class crests | 47 |
| maps/ | Zone paintings (stitched world-map art) | 238 |
| dungeonmaps/ | Dungeon & raid floor maps (stitched) | 207 |
| loading/ | Loading screens | 303 |
| glue/ | Character select / creation / login-scene art | 34 |
| credits/ | Credits concept art (stitched) | 167 |
| lfg/ | Dungeon & raid art (LFG) | 169 |
| achieve/ | Achievement frame art | 19 |
| ascui/ | Ascension UI art (Character Advancement, Collections, Store, systems) | 666 |
| tutorial/ | Path to Ascension tutorial images | 967 |
| icons/ | Icons (selected sets) | 1207 |
| contact-sheets/ | 6 labelled JPG grids | 6 |
| pack-manifest.json | machine-readable list (source, archive, version, size, uses) | - |

Catalog sections and columns:

1. **Hero video loops** - loop | source clip | segments (s) | length | files (bytes, CRF) | posters | uses
2..N. **One section per folder** - file | size (W x H, bytes) | source (archive : MPQ path) | version | uses (+ feature-inventory row ids)

Version values: `winner` (load-order winner), `pre-coa` (newest copy before the Conquest-of-AzerothCore rewrite, Z03), `blizzard-stock` (Blizzard original preferred over an Ascension-framed loading screen), `stitched` (tiles), `coa-reference` (post-shutdown copy kept for reference only - do not use).

Hero loop selection (cinematic segments, seconds) - see `hero-loops.list`:

| loop | clip | segments | use |
|---|---|---|---|
| bb-dwarf-hunter | WOW_Intro_1024.avi | 37.8-50.2 | Dwarf hunter close-up in a Dun Morogh blizzard (WoW intro) - website hero, launcher home |
| bb-dunmorogh-ironforge | WOW_Intro_1024.avi | 49.6-63.3 | Dwarf rides his bear up the snowy slope to the gates of Ironforge - website hero, launcher home |
| bb-horde-fire | WOW_Intro_1024.avi | 124.6-131.0 + 132.6-139.2 | Orc warrior in a burning field, then the siege of a Horde tower - battle / PvP / E04 hero |
| bb-mulgore-tauren | WOW_Intro_1024.avi | 109.0-118.0 | Tauren warrior at sunset over the plains (Mulgore/Barrens) - Kalimdor / leveling hero |
| bb-kalimdor-nightelf | WOW_Intro_1024.avi | 66.5-80.0 | Night elf huntress in a moonlit Kalimdor forest - Kalimdor / exploration hero |
| bb-lichking-throne | WOW_Intro_LK_1024.avi | 12.4-30.3 | Slow push-in on the Frozen Throne, Lich King close-up - progression (A10) / Wrath teaser |
| bb-northrend-wastes | WOW_Intro_LK_1024.avi | 37.6-48.0 | Wind-swept Northrend ice plains, the Lich King's cloak passes - Wrath / winter hero |
| bb-frostwyrm-icecrown | WOW_Intro_LK_1024.avi | 144.6-160.4 | Frost wyrm lands on an Icecrown spire over the Scourge host - raid / epic-battle hero |
| bb-bloodelf-sunwell | WOW_Intro_BC_1024.avi | 79.0-96.0 | Blood elf sorceress draws arcane energy at sunset - TBC / magic hero |
| bb-wrathgate-dragons | WOW_Wrathgate_1024.avi | 243.4-258.6 | Red dragonflight burns the plague at the Wrathgate - epic battle (in-engine) |
| bb-frozen-throne-stairs | WOW_FotLK_1024.avi | 114.0-120.8 + 218.0-225.3 | Tirion before the Lich King's throne, then the ice stairs of the Frozen Throne - raid / endgame hero |
