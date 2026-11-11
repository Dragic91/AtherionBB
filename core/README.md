# core/

`azerothcore-wotlk-coa/` is a full git clone of https://github.com/Conquest-of-AzerothCore/azerothcore-wotlk-coa,
checked out at the commit in `SOURCE_PIN` by `server/scripts/10-fetch-source.sh`. It is gitignored here and has
its own history.

- Bronzebeard work happens on `bb/<feature>` branches inside that clone, following its `AGENTS.md`
  (SQL only in `data/sql/updates/pending_db_*`, verify with `python -B tools/verify_all.py`).
- `SOURCE_PIN` is committed in this repo. Change it only with `10-fetch-source.sh --update`, followed by
  the pin-update workflow in `CLAUDE.md`.
- Remotes: `origin` = CoA fork, `upstream` = azerothcore/azerothcore-wotlk.
