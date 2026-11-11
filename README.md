# Bronzebeard — Warcraft Reborn, restored (local)

A self-hosted restoration of Project Ascension's **Bronzebeard** (Warcraft Reborn) realm on the
Conquest-of-AzerothCore server, for the Ascension 3.3.5a client (build 12340). Private, local preservation.

| Folder | What |
|---|---|
| `core/` | pinned CoA server source (cloned by `server/scripts/10-fetch-source.sh`) |
| `server/` | build, configure, run and verify scripts (WSL2 Ubuntu 24.04) |
| `client/` | client snapshot, configuration, verification and Ultra-HD tooling (Windows PowerShell) |
| `website/` | our public website (plan P18; not started) |
| `launcher/` | our own Bronzebeard launcher (plan P16; not started) |
| `docs/` | plan with ticks, feature inventory, progress, decisions, blockers, human gates |
| `refs/` | verified facts, the original rig guide and its errata, sources |

## Workspace on this machine (D-005)

```
E:Bronzebeard\n├── Client        CoA launcher install (theirs — never modified)
├── repo          this git repository
└── game\n    ├── client     pristine snapshot (P2.2)
    └── client-hd  Ultra-HD profile (P13)
```

**Operating rules: `CLAUDE.md`. Full mission and plan: `docs/MASTER_PROMPT.md`. Current state: `docs/PLAN.md`.**

```bash
# WSL, once
cd ~/bronzebeard/server && ./scripts/00-install-deps.sh
cp bronzebeard.env.example bronzebeard.env && nano bronzebeard.env
./scripts/10-fetch-source.sh && ./scripts/20-build.sh && ./scripts/30-extract-data.sh
./scripts/40-configure.sh && ./scripts/50-databases.sh
# every day
./scripts/60-start.sh && ./scripts/70-verify.sh      # … play …   ./scripts/61-stop.sh
```
```powershell
# Windows, once (PowerShell, from \\wsl$\Ubuntu-24.04\home\<you>\bronzebeard\client\scripts)
powershell -ExecutionPolicy Bypass -File .\01-snapshot-client.ps1 -Source "<your existing Ascension client folder>"
powershell -ExecutionPolicy Bypass -File .\02-configure-client.ps1
powershell -ExecutionPolicy Bypass -File .\03-verify-client.ps1
```
Never commit client files, game data or `server/bronzebeard.env`.
