# Blockers

Format: `## B-NNN title` · opened date · phase/step · what is blocked · why · what was tried · workaround in place · what unblocks it · closed date.
Never stop the whole run for a blocker: record it here, mark the step `[!]` in PLAN.md, and continue with the next independent step.

## B-001 WSL2 is not installed
2026-11-11 · P1.1 · Blocks: P1.2–P1.4, P3 build-side, P4–P8 (all bash/server work). · Why: `wsl.exe -l -v` → "The Windows
Subsystem for Linux is not installed". · Tried: nothing (needs admin + reboot). · Workaround: Windows-side work continues
(client scripts review, launcher study, research P9, core source reading P3.2/P3.3 on the Windows clone).
· Unblocks: gate H8. · Closed: 2026-11-11 (D-016: Ubuntu 24.04 installed, user bronzebeard)

## B-002 No Python on Windows
2026-11-11 · P3.2 (Windows-side reading of core tools) · `python` resolves to the Microsoft Store stub. Not a blocker for the
server (Python comes from apt inside WSL); only matters if we want to run core tools on Windows. · Closed: —
