# Errata — `refs/REALM_SETUP_GUIDE.txt` (rig guide, 2026-10-14)

Checked against CoA `main` @ `fc1340ee` (2026-11-11) and public sources. Keep this list current.

| # | Guide says | Finding | Action here |
|---|---|---|---|
| E1 | Bronzebeard card description spell `1397607` | 7 digits; the other three cards use 8-digit `13977xxx` IDs. Probably a typo. | Default kept (it is what the rig ran). Plan P6.3 checks the card description spell; if it doesn't, look up the right ID with `coa-dbc-viewer search --table Spell`. |
| E2 | Logs: WC Reborn → `world-wildcard.out`, Wildcard → `world-wildcard-s10.out` | Looks mislabeled. | Not used here (one realm, log `server/run/logs/world.out`). |
| E3 | `stop-coac.bat` | Typo of `stop-coa.bat` (which stops everything). | Not used here. |
| E4 | `CoA.PlaintextWorldHeaders = 0` (else ~30 s stall) | The key isn't in `coa.conf.dist` or the source at `fc1340ee`; removed upstream. | Not set. A stall now is a new bug: capture the log. |
| E5 | Client "WITH Extensions.dll" | `Extensions.dll` is the Ascension client's own DLL (the server talks to its opcode table). It is not an add-on. | Snapshot must contain it; the verify script checks it. |
| E6 | DataDir "extracted from the Ascension client" | CoA: DBCs must be the original client set (`client_dbc.py extract --original`). `map_extractor` reads every `patch*.MPQ`, HD packs included. | DBCs via `client_dbc.py`. Maps/vmaps/mmaps from the pristine Ascension chain (it carries Bronzebeard's expanded-world terrain), never from the HD profile. Prefer copying the rig's known-good DataDir. |
| E7 | Multi-realm `Updates.EnableDatabases = 2` | Correct for secondary realms only. | Standalone: `7`. |
| E8 | Card index `3` | The page/index position among four realms. | Standalone: `1`. |
| E9 | Client from the launcher | Ascension shut down 2026-09-04; the launcher no longer serves WoW content. | Client comes only from an existing copy (`client/scripts/01-snapshot-client.ps1`). |
| E10 | Order "MySQL → authserver → worldserver" | Correct. | `60-start.sh` does exactly this. |
