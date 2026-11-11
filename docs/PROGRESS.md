# Progress log (append-only, newest last)

Format: `YYYY-MM-DD HH:MM | phase.step | what was done | evidence (path) | result`
2026-11-11 | P0.1 | Appendix A extracted (49 files + 6 .gitkeep) into E:\Bronzebeard\repo; paths moved to E:\Bronzebeard\game (D-005) | docs/evidence/P0-files.txt | done
2026-11-11 | P0.2 | git init (main), .gitattributes (D-008), first commit | `git log` | done
2026-11-11 | P0.3 | docs/PLAN.md generated from §6 + P10 rows from the inventory | docs/PLAN.md | done
2026-11-11 | P0.4 | H1 posted with the launcher path; client still downloading. H8 (WSL) added, B-001/B-002 opened | docs/HUMAN_GATES.md | done
2026-11-11 | P3.1(part) | CoA core cloned (blob:none) to core/azerothcore-wotlk-coa at main 4c45493; pin kept at fc1340ee (D-007) | `git -C core/azerothcore-wotlk-coa log -1` | partial — not yet checked out at the pin
2026-11-11 | P3.2 | facts re-verified at 4c45493; 8 script bugs found and fixed (S1 verify-all settings, S2/S7 realm card via RealmCards.* (D-014), S3 mmaps --config, S4 console log level, S5 exact key_to_env port, S6 case-insensitive client mount guard, S8 coa_test_* grants) + duplicate-key check now fatal | docs/evidence/P3.2-facts-reverify.md | done — scripts still unrun (needs WSL)
2026-11-11 | P3.3 | Reborn code map + core classification (146 areas). Findings: DK not blocked on wcr (→ D-015 config fix), E07 Blood Bowl MISSING, D04/G02 no server owner, Reborn flags can diverge if DBCs fail, ClassModel read in 5 places (exact string) | docs/systems/A00-*.md | done
