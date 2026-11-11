# Progress log (append-only, newest last)

Format: `YYYY-MM-DD HH:MM | phase.step | what was done | evidence (path) | result`
2026-11-11 | P0.1 | Appendix A extracted (49 files + 6 .gitkeep) into E:\Bronzebeard\repo; paths moved to E:\Bronzebeard\game (D-005) | docs/evidence/P0-files.txt | done
2026-11-11 | P0.2 | git init (main), .gitattributes (D-008), first commit | `git log` | done
2026-11-11 | P0.3 | docs/PLAN.md generated from §6 + P10 rows from the inventory | docs/PLAN.md | done
2026-11-11 | P0.4 | H1 posted with the launcher path; client still downloading. H8 (WSL) added, B-001/B-002 opened | docs/HUMAN_GATES.md | done
2026-11-11 | P3.1(part) | CoA core cloned (blob:none) to core/azerothcore-wotlk-coa at main 4c45493; pin kept at fc1340ee (D-007) | `git -C core/azerothcore-wotlk-coa log -1` | partial — not yet checked out at the pin
