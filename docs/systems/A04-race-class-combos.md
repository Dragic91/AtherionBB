# A04 — Race/class combinations (client side proven 2026-11-11)

Evidence: `docs/evidence/A04-charbaseinfo-diff.txt` (CharBaseInfo.dbc = list of (race, class) pairs, parsed by
scratch tool `charbase.py`; three versions extracted with mpqcli 0.12.0 from the pristine snapshot).

| Version | Archive / date | Pairs | Pairs for races 1–11 × original 9 classes | DK pairs |
|---|---|---|---|---|
| Stock 3.3.5a | enUS/locale-enUS.MPQ | 62 | 52 | 10 |
| **Ascension (Bronzebeard era)** | patch-M.MPQ, 2026-08-19 | 208 | **64** | 10 |
| CoA (effective in client) | patch-T.MPQ, 2026-09-17 | 294 | 64 (identical to Ascension) | 10 |

- **Ascension added exactly 12 original-class combos:** Human Hunter, Orc Mage, Dwarf Shaman, Dwarf Mage, Night Elf Mage,
  Undead Paladin, Undead Hunter, Tauren Paladin, Gnome Priest, Troll Warlock, Troll Druid, Blood Elf Warrior. Matches
  refs/bronzebeard-live/A04.md ("12 new race/class combos"). Combined with stock = 64 combos.
- **CoA's change only adds 86 pairs for its custom classes 12–32**; the 64 original-class combos are unchanged, so the
  effective client table is correct for Bronzebeard. (The Z03 CharBaseInfo change is not a Bronzebeard regression.)
- Death Knight pairs stay in the table (10, stock): blocking DK creation is server-side (D-015) + client UI (Z03).
- Server side still to prove (P10.A04): `playercreateinfo*` rows exist for all 64 combos (A00-wcr-map says the extra combos
  come from pending migration `rev_20260917_02`), and character creation succeeds for each of the 12 new combos.

Final 64 combos (original 9 classes):

| Race | Classes |
|---|---|
| Human | Warrior, Paladin, Hunter, Rogue, Priest, Mage, Warlock |
| Orc | Warrior, Hunter, Rogue, Shaman, Mage, Warlock |
| Dwarf | Warrior, Paladin, Hunter, Rogue, Priest, Shaman, Mage |
| Night Elf | Warrior, Hunter, Rogue, Priest, Mage, Druid |
| Undead | Warrior, Paladin, Hunter, Rogue, Priest, Mage, Warlock |
| Tauren | Warrior, Paladin, Hunter, Shaman, Druid |
| Gnome | Warrior, Rogue, Priest, Mage, Warlock |
| Troll | Warrior, Hunter, Rogue, Priest, Shaman, Mage, Warlock, Druid |
| Blood Elf | Warrior, Paladin, Hunter, Rogue, Priest, Mage, Warlock |
| Draenei | Warrior, Paladin, Hunter, Priest, Shaman, Mage |
