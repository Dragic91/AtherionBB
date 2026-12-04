# pipeline/tools

The tools that turn retail's files and the realm's data into archives, SQL and generated source, and the checks over them. Every tool's own header says how it runs: `python -I pipeline/tools/<tool>.py`. Machine locations are all in `paths.py`, and `ATHERION_WORKSPACE`, `ATHERION_GAME` move them.

Where the output goes: `pipeline/out/` for reports and SQL, `pipeline/work/` for downloads, `Data/Atherion` in the game folder for archives ([DEPLOY.md](../../docs/deploy/DEPLOY.md)). What a run writes and nobody reads again is in `.gitignore`.

Folders: `native_scans/`, the scans of our natives against retail's Lua and documentation ([ledger L](../../docs/ledger/L.md)). `verification_map/`, what builds [VERIFICATION_MAP.md](../../docs/verification/VERIFICATION_MAP.md): a new file needs its row in `rows.py`.

## The offline check

`offline_check.py`: every check that needs no game client and no GPU, one command, exit status 0 only if no check holds a fault. Its checks are `offline/check_*.py`; its waivers, each with its reason, `offline/waivers.txt`, `overrides_expected.txt`, `analyze_judged.txt`, `crash_lookups_judged.txt`, `crash_causes.txt`. `offline/crash_by_bytes.py` names a crash report by its code where the build is gone. `texture_gaps.py` packs what the texture walk finds missing. Ledger: [LR9](../../docs/ledger/LR9.md). On a client, `client/Tools/Parity/final_load_check.py` reads one short session the same way.

## Interface and its checks

| Tool | What it does |
|---|---|
| `addon_scope_frames.py` | Every frame and region 3.3.5's FrameXML names (its XML, templates' children expanded, $parent resolved), for the 3.3.5 add-on scope |
| `mount_camera_events.py` | The mounts whose model holds the camera event $CMA, read from the client's archives and retail's tables |
| `reproof_natives.py` | F354 |
| `retail_addon_names.py` | Retail's addon names as retail spells them, for the client's addon loader (client/WoW/Source/Retail/Core/AddOnNames.inc) |
| `retail_bindings_compare.py` | Every key binding, against retail and stock 3.3.5 |
| `retail_enums.py` | Retail's Enum table beyond what its API documentation describes, for the glue (and later the game) interface |
| `retail_game.py` | Retail's own interface code for the game (AGENTS.md, "Retail's game interface"), as retail ships it |
| `retail_game_errors.py` | Retail's game error table |
| `retail_glue.py` | Retail's own interface code for the glue screens (login, character selection and creation), as retail ships it |
| `retail_glue_sounds.py` | The sounds of retail's glue screens |
| `retail_interface.py` | Retail's interface art, and the archives that carry it |
| `retail_payloads.py` | Every event's payload as retail documents it, against what the client fires |
| `retail_returns.py` | How many values retail's interface takes from each function |
| `retail_settings_audit.py` | Every option of retail's Settings panel and who acts on it in this client |
| `retail_settings_compare.py` | Every option of docs/verification/SETTINGS_REVIEW.md, control to reader, against retail |
| `retail_settings_docs.py` | Writes docs/verification/SETTINGS_RETAIL.md and KEYBINDINGS_RETAIL.md from the evidence of retail_settings_compare.py and retail_bindings_compare.py,  |
| `retail_ui_compare.py` | Retail's panels against ours by code, with no client |
| `retail_ui_effects.py` | Retail's interface effects |
| `retail_ui_inventory.py` | The inventory of retail's whole game interface against ours |
| `retail_ui_sounds.py` | Retail's interface sounds |
| `retail_uimaps.py` | The game's maps by retail's numbers |
| `retail_widgets.py` | Retail's UI widgets for the realm's maps |

## Tables, files and the CDN

| Tool | What it does |
|---|---|
| `atherion_branding.py` | Atherion's own art for the client, made from client\Branding |
| `dbc.py` | WDBC tables |
| `disasm.py` | Disassemble Wow.exe (3.3.5a 12340) at a virtual address |
| `m2info.py` | Submesh geoset ids and textures of M2 models in the game client's archives (searched as the client searches them) |
| `paths.py` | Every machine location the pipeline touches, in one place |
| `references.py` | Keep up with the reference repositories we learn from (AGENTS.md, "What the references taught us") |
| `retail_art.py` | Retail's art in place of the game's |
| `retail_cdn.py` | The retail download cache |
| `retail_coverage.py` | How much of retail's items, transmog sets and mounts the realm has, from the ledgers and retail's tables (TASKS 16, ISSUES 74) |
| `retail_db2.py` | Retail DB2 tables (WDC5), read with their column names |
| `retail_db2_check.py` | Prove the DB2 reader |
| `retail_db2_cpp_check.py` | Prove the client's WDC5 decoder (client/WoW/Source/DB/Retail) |
| `retail_db2_meta_check.py` | Prove our table layouts against retail's own |
| `retail_db2_records.py` | Generate the client's retail table records |
| `retail_dbcache.py` | A retail client's Cache/ADB/<locale>/DBCache.bin, read from a copy |
| `retail_filedata.py` | Retail names a file by its FileDataID (a pet's icon, an item's, a texture its code sets by number); the client keeps files by path |
| `retail_files.py` | Every file a retail asset needs, and the archives that carry them |
| `retail_packs_check.py` | Prove the packs hold what the client reads |
| `retail_sparse_helper.py` | F264 |
| `retail_tact.py` | Retail files straight from Blizzard's CDN by HTTP range |
| `storm.py` | StormLib (ctypes) for reading and writing MPQ archives |
| `world_sql.py` | The realm's world tables read from SQL files, not from the database |

## The realm's data

| Tool | What it does |
|---|---|
| `against_335_hunks.py` | Our changes to stock files against the base, hunk by hunk |
| `realm_boss_kits.py` | What a creature of the realm really casts, read offline |
| `realm_customizations.py` | The realm's customization rules |
| `realm_faction_races.py` | Retail's starting reputations for the realm's retail races, into the server's RaceMgr.cpp |
| `realm_races.py` | The realm's races for AzerothCore |
| `server_console.py` | Send one command to an existing worldserver console without desktop keystrokes |

## Bodies, items, collections

| Tool | What it does |
|---|---|
| `retail_arachnophobia.py` | Retail's arachnophobia mode |
| `retail_body_audit.py` | Every playable body against what item models and looks ask of it, from retail's own files and tables |
| `retail_collections.py` | The collections journal's mounts and companions over the realm (client/WoW/Source/Retail/Wardrobe/CollectionData.inc) |
| `retail_creator_kits.py` | The creator's class animations |
| `retail_guild_tabards.py` | Retail's guild tabard art |
| `retail_item_classes.py` | Retail's item classes and subclasses the realm's tables have not got (client/WoW/Source/Retail/Game/Character/ItemClassData.inc) |
| `retail_item_specs.py` | Retail's item specializations, as the client's filters read them (client/WoW/Source/Retail/Game/World/ItemSpec.cpp) |
| `retail_item_sweep.py` | Every retail item display the realm carries, swept |
| `retail_items.py` | Retail's items, their displays and their files for the realm |
| `retail_journal.py` | The adventure guide's journal |
| `retail_journal_models.py` | F134 |
| `retail_model_sweep.py` | Every retail model the client can load, swept |
| `retail_mount_skins.py` | The files of every creature display dressed by retail's customization system (the customizable mounts) |
| `retail_mounts.py` | Retail's mounts on the realm, natively |
| `retail_preview_gear.py` | The creator's preview gear (CharacterLoadout Purpose 1, retail's 0x1017c7e20) |
| `retail_questlines.py` | Generates client/WoW/Source/Retail/Game/World/QuestLineData.inc |
| `retail_race_sweep.py` | Every playable body retail draws, swept |
| `retail_races.py` | Every file retail's character customization needs, found through retail's own tables, and the archives that carry them |
| `retail_toys.py` | Retail's toys as the realm's items |
| `retail_toys_cosmetic.py` | The Toy Box holds cosmetics (the owner, 2026-11-01 |
| `retail_toys_dropped.py` | The toys the realm cannot make work, left out of the Toy Box (Aleksa, 2026-10-29 |
| `retail_transforms.py` | Retail's toys' creatures on the realm |
| `retail_wardrobe.py` | The wardrobe's catalogue over the realm (AGENTS.md, "Our own wardrobe") |
| `retail_weapon_subclass.py` | The realm's items a weapon camera frames as another subclass |
| `transmog_audit.py` | The wardrobe's every appearance against retail's tables and the game's archives, offline |

## Spells and visuals

| Tool | What it does |
|---|---|
| `retail_cooldowns.py` | Retail's cooldown manager sets |
| `retail_dissolve_files.py` | The textures of DissolveEffect |
| `retail_errorcube.py` | Retail's error cube for a model that cannot be had |
| `retail_flight_files.py` | Every file a flight's kits play that the game's archives lack |
| `retail_glide_events.py` | Retail's flight by mount |
| `retail_levelup.py` | The spells each class can learn first at each level under the realm's rules, for retail's level-up toast (client/WoW/Source/Retail/Game/Hud/EventToast |
| `retail_litsphere_files.py` | LitSphere's texture, which no pack held |
| `retail_m3.py` | Retail's M3 models |
| `retail_m3_pack.py` | Retail's M3 test subjects for the client |
| `retail_nameplate_auras.py` | Which auras retail's nameplates show |
| `retail_sky_files.py` | Retail's files for the sky that no pack held |
| `retail_skyriding_tree.py` | Retail's Skyriding talent tree (TraitTree 672), for the journal's tree shown all learned |
| `retail_spell_ledger.py` | Every aspect of retail's spells, recorded for porting them (the toys' first, every class spell later) |
| `retail_spell_visuals.py` | Retail's own spell visuals on the realm's spells |
| `retail_spells.py` | Retail's spells as the realm's |
| `retail_ground_assets.py` | Retail's ground and props in place of ours, file by file: every terrain layer, ground clutter, every placed doodad; retail's decoration on ground that is ours |
| `retail_water_check.py` | Every generated liquid program through the client's real shader path, with no client |
| `retail_water_files.py` | Retail's file for lava and slime that no pack held |
| `retail_water_hlsl.py` | Retail's liquid programs, as HLSL |
| `spell_visual_sweep_list.py` | The spells the spell-visual sweep casts (client/Tools/Parity/sweep/bot_spellvisuals.lua) |

## The project itself

| Tool | What it does |
|---|---|
| `client_assets.py` | The game folder's manifest |
| `doc_links.py` | Every relative link in the repository's own Markdown, checked |
| `final_report.py` | Fills the generated parts of docs/FINAL_REPORT.md from git and the documents |
| `organisation_scan.py` | What docs/ORGANISATION_LIST.md is measured by |
| `reforged_gaps.py` | The doodads Project Reforged's map objects place and its four world archives do not carry |
| `retail_world_assets.py` | Retail's map objects and the textures they name in place of ours, every check per file; Reforged's tiles and groups against the realm's ground |
| `restructure_moves.py` | The source restructure of docs/RESTRUCTURE_PLAN.md as one commit |

## Others

| Tool | What it does |
|---|---|
| `wxl_seams_map.py` | Write down WarcraftXL's seams as they stand |
