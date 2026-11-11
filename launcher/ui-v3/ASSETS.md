# ui-v3 asset provenance

This file lists every bundled third-party file with its source, author and licence. Nothing is loaded from the network at runtime (strict CSP).

**Bundled (committed) files** contain no Blizzard or Ascension material: no logos, fonts or Battle.net assets. The app logo slot shows our own wordmark.

**Images** are real World of Warcraft / Ascension art, extracted from the player's own client at build time (owner decision D-032). They are not committed and not part of a public build; see "Client-origin art" below. No stock photography is used.

The Battle.net look comes only from layout, colour values, type roles and proportions (see `DESIGN-RESEARCH.md`).

## Original work (made for this project)

| File | What | Licence |
|---|---|---|
| `src/lib/components/Logo.svelte`, `static/favicon.svg` | Bronzebeard mark (flat bronze disc `#b87440` with two white peaks) and the wordmark, set in Plus Jakarta Sans 800 with a "WARCRAFT REBORN" caps line. Plain shapes, no gradients. | project-owned |
| Discord card glyph in `Icon.svelte` (`discord`) | A generic speech-bubble drawing, not Discord's logo | project-owned |

## Icons: Lucide (ISC)

| What | Source | Licence |
|---|---|---|
| 70 line icons (`src/lib/components/Icon.svelte`) | npm `lucide` **1.61.0** (released 2026-10-21), https://lucide.dev | ISC, © Lucide Contributors (and Feather, MIT, © Cole Bemis). The licence ships in `node_modules/lucide/LICENSE`. The icon path data is compiled into the bundle (tree-shaken); nothing is fetched at runtime. |

## Fonts: SIL Open Font License 1.1

The fonts come from the Fontsource npm packages, which repackage the Google Fonts releases. Only the WOFF2 Latin subset is bundled, unmodified. The licence texts are in `static/fonts/licenses/`.

| File | Family | Package | Copyright | Role |
|---|---|---|---|---|
| `plus-jakarta-sans-latin-wght-normal.woff2` | Plus Jakarta Sans (variable 200–800) | @fontsource-variable/plus-jakarta-sans 5.2.8 (2025-09-17) | The Plus Jakarta Sans Project Authors (Tokotype) | Headings, nav tabs, buttons, caps labels: the free stand-in for Battle.net's **Object Sans** |
| `noto-sans-latin-wght-normal.woff2` | Noto Sans (variable 100–900) | @fontsource-variable/noto-sans 5.2.10 (2025-09-17) | The Noto Project Authors | Body/UI text: the **same** face the Battle.net app uses for body text |
| `jetbrains-mono-latin-400-normal.woff2` | JetBrains Mono | @fontsource/jetbrains-mono 5.2.8 (copied from ui-v2) | The JetBrains Mono Project Authors | File paths, logs, error codes |

## Client-origin art (not committed, private feed only, D-032)

Real World of Warcraft / Ascension images, extracted from the player's own client (read-only) by
`launcher/tools/extract-client-art.py` using `launcher/tools/client-art.list`, into `static/client-art/`.
That folder is gitignored, never published and never part of a public build or feed (the publisher's `--public` refuses
`origin=client`; `static/client-art/manifest.json` marks every file `origin: client`). Copyright Blizzard Entertainment /
Ascension; used only on the owner's private feed. When the folder is missing, every image hides itself and the solid
surface behind it shows (`src/lib/art.ts`, `use:artFallback`).

**Inside the app (P16.6)** the same list is extracted at runtime by the shell (`bb_client::clientart`, a Rust port of the script: mpqcli + our BLP2 decoder, PNG output) into `%LOCALAPPDATA%\Bronzebeard\Launcher\client-art\` and served as `http://bbart.localhost/`; the release bundle contains none of it (`npm run build` strips `static/client-art`; src-tauri test `bundle_contains_no_client_art`).

Regenerate the dev copy on any PC from its own client:

```bash
python3 -I launcher/tools/extract-client-art.py --client <client folder> --mpqcli <mpqcli.exe> \
    --list launcher/tools/client-art.list --out launcher/ui-v3/static/client-art
```

WIDE loading screens are 2048×1024 in the client; we crop away the gold frame and the Ascension/Descension banner
(`crop=0,256,2048,870` → 2048×614) and add a 720-px `-sm` card copy. Nothing is upscaled.

| File (`static/client-art/`) | Size | Source (archive : MPQ path) | Use |
|---|---|---|---|
| `realm-bronzebeard.webp` (+`-sm`) | 2048×2048 | `Data/patch-A.MPQ` : `Interface\GLUES\RealmList\Bronzebeard.blp` | Bronzebeard realm-card art (Magni): home slide 1, game hero, welcome, character page |
| `ls-blackrock-depths.webp` (+`-sm`) | 2048×614 | `Data/patch-B.MPQ` : `Interface\GLUES\LOADINGSCREENS\loadscreenblackrockdepthsWIDE.blp` | news: 1.2.0 Deepforge; patch notes; screenshot sample |
| `ls-molten-core.webp` (+`-sm`) | 2048×614 | `Data/patch-B.MPQ` : `Interface\GLUES\LOADINGSCREENS\loadscreenmoltencoreWIDE.blp` | home slide 3 (Ultra-HD); wizard Ultra-HD tile; screenshot sample |
| `ls-blackwing-lair.webp` (+`-sm`) | 2048×614 | `Data/patch-B.MPQ` : `Interface\GLUES\LOADINGSCREENS\loadscreenblackwinglairWIDE.blp` | news: Ultra-HD profile |
| `ls-zulgurub.webp` (+`-sm`) | 2048×614 | `Data/patch-B.MPQ` : `Interface\GLUES\LOADINGSCREENS\loadscreenzulgurubWIDE.blp` | screenshot sample |
| `ls-ahnqiraj.webp` (+`-sm`) | 2048×614 | `Data/patch-B.MPQ` : `Interface\GLUES\LOADINGSCREENS\loadscreenahnqiraj40manWIDE.blp` | screenshot sample |
| `ls-blackrock-spire.webp` (+`-sm`) | 2048×614 | `Data/patch-B.MPQ` : `Interface\GLUES\LOADINGSCREENS\loadscreenblackrockspireWIDE.blp` | armory backdrop key |
| `ls-uldaman.webp` (+`-sm`) | 2048×614 | `Data/patch-B.MPQ` : `Interface\GLUES\LOADINGSCREENS\loadscreenuldamanWIDE.blp` | news: Runestones of the Old Clans (Khaz Modan); screenshot sample |
| `ls-gnomeregan.webp` (+`-sm`) | 2048×614 | `Data/patch-B.MPQ` : `Interface\GLUES\LOADINGSCREENS\loadscreengnomereganWIDE.blp` | news: feed moved (Dun Morogh tech) |
| `ls-deeprun-tram.webp` (+`-sm`) | 2048×614 | `Data/patch-B.MPQ` : `Interface\GLUES\LOADINGSCREENS\loadscreendeepruntramWIDE.blp` | news: Thursday maintenance (Ironforge tram) ; screenshot sample |
| `ls-eastern-kingdoms.webp` (+`-sm`) | 2048×614 | `Data/patch-B.MPQ` : `Interface\GLUES\LOADINGSCREENS\loadscreeneasternkingdom2WIDE.blp` | wizard Standard tile; news page key; screenshot sample |
| `ls-snowgrave.webp` (+`-sm`) | 2048×614 | `Data/patch-B.MPQ` : `Interface\GLUES\LOADINGSCREENS\LoadScreenSnowgraveWIDE.blp` | home slide 2 + news: Winter in Dun Morogh; screenshot sample |
| `class-warrior.webp` | 224×289 | `Data/patch-A.MPQ` : `Interface\AddOns\AwAddons\Textures\CardFrame\ClassIcons\warrior.blp` | class crest on character cards and armory |
| `class-paladin.webp` | 195×242 | `Data/patch-A.MPQ` : `Interface\AddOns\AwAddons\Textures\CardFrame\ClassIcons\paladin.blp` | class crest on character cards and armory |
| `class-hunter.webp` | 230×247 | `Data/patch-A.MPQ` : `Interface\AddOns\AwAddons\Textures\CardFrame\ClassIcons\hunter.blp` | class crest on character cards and armory |
| `class-rogue.webp` | 228×193 | `Data/patch-A.MPQ` : `Interface\AddOns\AwAddons\Textures\CardFrame\ClassIcons\rogue.blp` | class crest on character cards and armory |
| `class-priest.webp` | 241×215 | `Data/patch-A.MPQ` : `Interface\AddOns\AwAddons\Textures\CardFrame\ClassIcons\priest.blp` | class crest on character cards and armory |
| `class-shaman.webp` | 227×232 | `Data/patch-A.MPQ` : `Interface\AddOns\AwAddons\Textures\CardFrame\ClassIcons\shaman.blp` | class crest on character cards and armory |
| `class-mage.webp` | 231×209 | `Data/patch-A.MPQ` : `Interface\AddOns\AwAddons\Textures\CardFrame\ClassIcons\mage.blp` | class crest on character cards and armory |
| `class-warlock.webp` | 234×208 | `Data/patch-A.MPQ` : `Interface\AddOns\AwAddons\Textures\CardFrame\ClassIcons\warlock.blp` | class crest on character cards and armory |
| `class-druid.webp` | 200×209 | `Data/patch-A.MPQ` : `Interface\AddOns\AwAddons\Textures\CardFrame\ClassIcons\druid.blp` | class crest on character cards and armory |
| `icon-hammer-deepforge.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_hammer_17.blp` | item: Hammer of the Deepforge |
| `icon-rhokdelar.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_weapon_bow_13.blp` | item: Rhok'delar |
| `icon-sulfuras.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_hammer_unique_sulfuras.blp` | item: Sulfuras, Hand of Ragnaros |
| `icon-lionheart-helm.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_helmet_36.blp` | item: Lionheart Helm |
| `icon-bulwark.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_shield_09.blp` | item: Bronzebeard Bulwark |
| `icon-pauldrons-might.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_shoulder_29.blp` | item: Pauldrons of Might |
| `icon-breastplate-wrath.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_chest_plate09.blp` | item: Breastplate of Wrath |
| `icon-gauntlets-might.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_gauntlets_20.blp` | item: Gauntlets of Might |
| `icon-legplates-wrath.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_pants_04.blp` | item: Legplates of Wrath |
| `icon-rune-old-clans.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_misc_rune_06.blp` | item: Rune of the Old Clans |
| `icon-beaststalker-cap.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_helmet_05.blp` | item: Beaststalker's Cap |
| `icon-beaststalker-tunic.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_chest_chain_05.blp` | item: Beaststalker's Tunic |
| `icon-circlet-prophecy.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_crown_01.blp` | item: Circlet of Prophecy |
| `icon-benediction.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_staff_30.blp` | item: Benediction |
| `icon-embersilk-coronet.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_crown_02.blp` | item: Embersilk Coronet |
| `icon-quest.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_misc_note_01.blp` | quest results |
| `icon-quest-lore.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_misc_book_09.blp` | quest results (lore) |
| `icon-npc-magni.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_misc_head_dwarf_01.blp` | NPC: King Magni Bronzebeard |
| `icon-npc-dwarf.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\achievement_character_dwarf_male.blp` | NPC: dwarf quest giver |
| `icon-fear-ward.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\spell_holy_excorcism.blp` | spell: Fear Ward |
| `icon-judgement.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\spell_holy_righteousfury.blp` | spell: Judgement |
| `icon-zone-dun-morogh.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\achievement_zone_dunmorogh.blp` | zone: Dun Morogh |
| `icon-zone-ironforge.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\Achievement_Zone_Ironforge.blp` | zone: Ironforge |
| `icon-unknown.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_misc_questionmark.blp` | fallback icon |

## Sound: CC0 (reused from ui-v2)

| Files | Source | Licence |
|---|---|---|
| `sfx/*.ogg` | Kenney "Interface Sounds", https://kenney.nl/assets/interface-sounds | CC0 1.0 (`sfx/KENNEY-LICENSE.txt`) |

**Removed:** all Unsplash/Pexels stock photography (the former `static/img/`), the film grain, and the Cinzel, Cinzel Decorative, Cormorant and Inter fonts.

## Reference images (not shipped, git-ignored)

`screenshots/compare-*.png` place our screens next to Battle.net screenshots and next to ui-v2, for internal review only.
- Some Battle.net shots are public, from Blizzard's 2021 news post.
- Others are the owner's own captures, with the friends panel blurred.

These files are listed in `.gitignore`. They must never be committed, published or bundled.

All `screenshots/*.png` are git-ignored as well: since D-032 every page shows client-origin art. Only `screenshots/SHOTS.txt` (the list of what was shot) is kept.
