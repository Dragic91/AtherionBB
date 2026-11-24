# UI parity (P12, MASTER_PROMPT §4.4)

Every client panel the Ascension client brings must be fed correct data by the server. One row per §4.4 panel: the
data and opcodes it needs (from the per-system audits `docs/systems/<ID>.md`), the server-side proof (inventory row and
its scenarios/harnesses) and the in-game proof (screenshots in `docs/evidence/private/`, git-ignored). 2026-11-23,
live core `b1649d094`, client 0.4.25.

| Panel | Data / opcodes the server sends | Server proof | In-game proof | State |
|---|---|---|---|---|
| Realm select card | authserver realm list with the card fields (`RealmCards.*`: game mode 12, image Atherion, description spell 1397607) | `70-verify.sh` RealmCards lines on every start | Z03 `Z03-13-login-current.png`, `Z03-15-charselect-current.png` | ✓ |
| Character create: 9 classes, race/class combos | CharBaseInfo (client patch, classes 1-11, D-0.4.14 crash fix), server race/class gates | A01, A04 VERIFIED | `H5-A04-chargen.png`, `H6-0.4.14-chargen-troll-classes.png` | ✓ |
| Character create: level-scaling and transmog choice | `CMSG_SET_LEVEL_SCALING`, `CoA.Ruleset.DisableLevelScaling`; `CMSG_SET_CAN_SEE_APPEARANCES` (0x06A3) | B06, G02 VERIFIED | `H5-B06-creation.png`, `H6-G02-creation-choice.png` | ✓ |
| Talents / Character Advancement (WCR) | `CMSG_LEARN_TALENT`, `CMSG_LEARN_PREVIEW_TALENTS`, CA state 0x0727 | A05 VERIFIED | `H6-A05-talents.png` | ✓ |
| Trainers / spellbook | trainer lists of the Reborn spells (stock + 1,100,000), Reborn tooltips | A03, A06 VERIFIED | `H5-A06-trainer.png`, `H5-A03-tooltips-grid.png` | ✓ |
| Mystic Enchanting (altar, reforge, extract, collection, Artifact tab) | `SMSG_COA_CONFIG` client configs, `C_Enchant` / `C_Altar` replies | B01, B02 VERIFIED | `H5-B01-B02-mystic-enchants.png` | ✓ |
| Collections / Vanity / Transmog (Wardrobe, Sets tab, Vanity Store) | appearance collection and `SMSG_CAN_SEE_APPEARANCES_INFO`, vanity collection rows, `BB_SHOP_*` addon events, streamed VanityCollection rows | G01, G02, G08 VERIFIED | `H6-G01-vanity-collection.png`, `H6-G01-G02-wardrobe.png`, `H6-G02-*.png`, `P20-19-*.png` | ✓ |
| Challenges / Trials journal | Challenger gossip (`SMSG_GOSSIP_MESSAGE`), trial state (CoA Challenges) | D01 VERIFIED | `H6-D01-challenger-trials-level1.png`, `H6-D01-trial-activated.png`, `H6-D01-trial-exclusive.png` | ✓ |
| Prestige | Chromie gossip, prestige state | A11 VERIFIED | `H5-A11-prestige.png` | ✓ |
| LFG / Mythic+ | LFG dungeon list and rewards, Mythic+ keystone state, dungeon tuning (0x09BD, `CoA.DungeonTuning.*`) | E01, E03, E05 AUTO-VERIFIED (scenarios incl. `lfg-final-boss-reward`, `lfg-shared-final-boss-*`) | `H6-P12-lfg.png`: Dungeons & Raids window, Random Classic Dungeon with its rewards (Rune of Atherion ×250, 10 silver), tabs Player vs. Player, PvP Ruleset, Mythic+ Dungeons (2026-11-24) | ✓ |
| High-Risk toggle | `CoA.RulesetLoginDefault`, ruleset state at login | E04 AUTO-VERIFIED | `H6-P12-high-risk.png`: PvP Ruleset tab of the LFG window with PvE Mode (current), War Mode and High-Risk Mode and their rules (2026-11-24) | ✓ |
| Path to Ascension book (Path to Atherion) | `SMSG_TUTORIAL_PATCH` (0x06A5) tutorial rows | G03 AUTO-VERIFIED | `H5-G03-pve-tab.png`, `H6-G03-onyxia-search-level60.png` | ✓ |
| Recovery service (Ameer) | item recovery list 0x05DA / 0x05DC / 0x05DF | F04 VERIFIED | `H5-F04-ameer-window.png`, `H5-F04-deleted-items.png` | ✓ |
| Map POIs | quest/creature query responses, altar markers (`DB_MapPOI`), call-board contracts | B03 VERIFIED, C01 AUTO-VERIFIED | `H5-B03-altars-map-ek.png`, `H5-B03-altars-map-kalimdor.png`, `H6-P12-quest-pois.png` (quest objective area and marker on the world map, 2026-11-24) | ✓ |

Result: every §4.4 panel is fed by the server and seen in game (✓). The last three windows (LFG, High-Risk ruleset, quest POIs)
were captured 2026-11-24 on a throwaway level-20 character (account deleted afterwards).
