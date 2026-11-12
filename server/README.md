# server/

Bash scripts for WSL2 Ubuntu 24.04. Each script sources `scripts/common.sh`, which loads `bronzebeard.env`.

| Step | Script | Result |
|---|---|---|
| 0 | `00-install-deps.sh` | compilers, Boost, MySQL 8, tmux, Python |
| 1 | `10-fetch-source.sh [--update]` | `core/azerothcore-wotlk-coa` at `core/SOURCE_PIN` |
| 2 | `20-build.sh [--clean]` | `install/bin` (authserver, worldserver, dbimport, extractors), `install/etc` |
| 3 | `30-extract-data.sh [--force]` | `run/data/{dbc,maps,vmaps,mmaps,Cameras}` (copied from RIG_DATADIR, or extracted from the pristine client) |
| 4 | `40-configure.sh` | generated worldserver/authserver/dbimport/modules confs (never hand-edit) |
| 5 | `50-databases.sh [--import\|--recreate-world]` | user + schemas + dbimport + realmlist |
| 5b | `55-realmlist.sh` | realm row + realm card |
| run | `60-start.sh` / `61-stop.sh [--world] [--force]` | tmux sessions `<BB_TMUX_PREFIX>-auth`, `-world` (default `bb-`); graceful stop |
| acct | `65-account.sh <name> <pass> [gm]` | account via the worldserver console |
| check | `70-verify.sh` | `VERIFY: PASSED` / `FAILED (n)` |
| verify build | `25-build-verify.sh [--clean]` | `build-verify` for `verify_all.py` (own CONF_DIR, D-023) |
| backup | `80-backup.sh [all\|auth\|characters\|world\|web]` | `run/backups/*.sql.gz`, rotated (default auth+characters+web; `all` adds world) |
| schedule | `81-backup-schedule.sh [--show\|--remove]` | crontab: daily `80-backup.sh`, weekly `all` → `run/logs/backup.log` |
| drill | `82-restore-drill.sh [--keep]` | newest dumps → `bb_restore_*` scratch schemas, compared with live, dropped → `RESTORE DRILL: PASSED` |
| api | `85-api.sh …` | bb-api (`api/README.md`) |
| feed | `90-publish.sh …` | bb-publish wrapper (signing only on the owner PC) |

Operations (deploy, backups, accounts, remote play, troubleshooting): `docs/RUNBOOK.md`.
Second install on the same host: its own env file (`BB_ENV_FILE=…`) with other DB names + user, ports,
`SRC/BUILD/INSTALL/RUN_DIR` and `BB_TMUX_PREFIX` (RUNBOOK §10).

Per-realm CoA keys: `conf/realm.conf`, exported as `AC_*` environment variables (the worldserver ignores CoA keys in
worldserver.conf). Shared module values: `conf/coa.overrides.conf`, `conf/modules/*.overrides.conf`.

WSL tip: if the servers stop when you close the last WSL window, keep one WSL terminal open, or start them
from `windows/start-bronzebeard.bat` and leave that window open.
