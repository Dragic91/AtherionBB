# Progress log (append-only, newest last)

Format: `YYYY-MM-DD HH:MM | phase.step | what was done | evidence (path) | result`
2026-11-11 | P0.1 | Appendix A extracted (49 files + 6 .gitkeep) into E:\Bronzebeard\repo; paths moved to E:\Bronzebeard\game (D-005) | docs/evidence/P0-files.txt | done
2026-11-11 | P0.2 | git init (main), .gitattributes (D-008), first commit | `git log` | done
2026-11-11 | P0.3 | docs/PLAN.md generated from §6 + P10 rows from the inventory | docs/PLAN.md | done
2026-11-11 | P0.4 | H1 posted with the launcher path; client still downloading. H8 (WSL) added, B-001/B-002 opened | docs/HUMAN_GATES.md | done
2026-11-11 | P3.1(part) | CoA core cloned (blob:none) to core/azerothcore-wotlk-coa at main 4c45493; pin kept at fc1340ee (D-007) | `git -C core/azerothcore-wotlk-coa log -1` | partial — not yet checked out at the pin
2026-11-11 | P3.2 | facts re-verified at 4c45493; 8 script bugs found and fixed (S1 verify-all settings, S2/S7 realm card via RealmCards.* (D-014), S3 mmaps --config, S4 console log level, S5 exact key_to_env port, S6 case-insensitive client mount guard, S8 coa_test_* grants) + duplicate-key check now fatal | docs/evidence/P3.2-facts-reverify.md | done — scripts still unrun (needs WSL)
2026-11-11 | P3.3 | Reborn code map + core classification (146 areas). Findings: DK not blocked on wcr (→ D-015 config fix), E07 Blood Bowl MISSING, D04/G02 no server owner, Reborn flags can diverge if DBCs fail, ClassModel read in 5 places (exact string) | docs/systems/A00-*.md | done
2026-11-11 | P1.1 | WSL Ubuntu 24.04.5 on E:\WSL, user bronzebeard, 16 CPU / 21 GB / 16 GB swap (D-016) | docs/evidence/P1-env.txt | done
2026-11-11 | P1.2 | deps installed, MySQL 8.0.46 running | docs/evidence/P1.2-install-deps.txt | done
2026-11-11 | P1.3 | mpqcli v0.13.0 Linux + Windows, sha256-verified (D-017) | E:\Bronzebeard\tools\mpqcli\v0.13.0 | done
2026-11-11 | P1.4 | bronzebeard.env created (runtime on ext4 ~/bb-runtime, D-006) | docs/evidence/P1.2-install-deps.txt | done
2026-11-11 | P4.1 | build OK at 4c45493 (clang 18, RelWithDebInfo, BUILD_TESTING=ON), 0 errors, 338 s | docs/evidence/P4-build.txt | done
2026-11-11 | P2.4+ | archive inventory (78 MPQs): CoA changed 323 members in 4 archives (patch-B UI + loading screens, 4 DBCs incl. CharBaseInfo); client README/JSON are stale | docs/systems/Z03-coa-client-changes.md, docs/evidence/P2.4-archive-inventory.md | done
2026-11-11 | P5.2(dbc) | 368 DBC tables extracted (client_dbc.py --original, mpqcli 0.12.0), check: 113 core tables, 0 problems; Reborn spells present (1100116 Frostbolt, 1101454 Life Tap with Reborn coefficient), Spell.dbc from patch-T.MPQ | docs/evidence/P5-reborn-dbc-probe.txt | dbc done; maps/vmaps/mmaps running
2026-11-11 | P6.3 | card description spell 1397607 = "Bronzebeard Overview" | docs/evidence/P5-reborn-dbc-probe.txt | done
2026-11-11 | P6.2 | DBs created + world package imported + 753 newer updates, 292 s; world_data.py audit: 0 missing tables, 150 changed / 109 added (newer migrations), *_dbc overrides emptied (CoA rule) | docs/evidence/P6.2-*.txt | done
2026-11-11 | P9 data | external data sources found: hertigservices/ascension-data warcraft-reborn caches (269 Bronzebeard cache files: 13.1k creatures, 79.3k items, 2.8k quests), 3,117 Bronzebeard Worldforged/scroll pins, 491 Bronzebeard Mystic Enchant IDs; downloaded to E:\Bronzebeard\refs-data | refs/external-data-sources.md | done
2026-11-11 | P7.1 | first boot OK after vmaps (first try exited: start-area map check needs vmaps); World Initialized in 27 s; Reborn loaded (314 ladders, 13081 trainer spells, 34 trainers, reborn armor for 284906 items) | docs/evidence/P7-verify-2026-11-11-first.txt | done
2026-11-11 | P7.2 | 70-verify: 26/28 PASS; FAIL mmaps (generating) + missing-property notices (fixed: BossProbe pinned, Manastorm path pinned, CoAGameplayTest allowed) | docs/evidence/P7-verify-2026-11-11-first.txt | pending re-run
2026-11-11 | P7.4 | accounts BBADMIN (gm 3) + BBPLAYER; found + fixed: console echoed passwords into world.out/tmux → 65-account.sh scrubs in place (same inode) and clears tmux; leaks removed | docs/evidence/P7.4-accounts.txt | done
2026-11-11 | P9.1 | live research complete for every inventory row (A–G, M, Z); key timeline: launch 2025-10-03, ZG 11/01, MC 12/13, M+ 1-10 12/27, Onyxia+ 2026-02-07, M+ 11-15 03/22, AV 04/03, Blood Bowl 04/05 (E07: no server code → must be built), Raid Trials 04/10, Kaldros 04/11; Manastorm never on BB; final XP x1, cap 60 | refs/bronzebeard-live/ | done
2026-11-11 | P7.2 | restart with mmaps + config fixes: World Initialized in 14 s; 70-verify PASSED | docs/evidence/P7-verify-2026-11-11.txt | done
2026-11-11 | P10 batch 1 | D-024 config parity batch applied (cap 60, cross-faction group/guild/AH/arena, rotation assist off, collect-to-unlock transmog, High Risk losses + Fel Commutation + Bloodforged + Crow's Cache, release stage 5, Manastorm off, class-change potion off); restart OK, VERIFY PASSED | docs/evidence/P10-config-batch1.txt | applied — row tests pending
2026-11-11 | P16.2/P16.3 | launcher skeleton (Tauri 2 + Svelte 5, design B), engine crates + publisher, ci.ps1 green, 116 tests pass | docs/evidence/P16.2-ci.txt, P16.3-tests.txt | P16.2 done, P16.3 partial
