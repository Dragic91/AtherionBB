#!/usr/bin/env bash
# Plan P3.1 — get the Bronzebeard core (D-009) into SRC_DIR and check out BB_BRANCH.
#   ./10-fetch-source.sh            clone if missing, fetch our branch, check it out (fast-forward only)
#   ./10-fetch-source.sh --coa      also fetch CoA main and list the CoA commits we don't have (nothing is merged)
#
# Remotes in SRC_DIR:
#   bb       = our codebase (BB_REMOTE_URL; default: the repo's Windows clone core/azerothcore-wotlk-coa)
#   coa      = Conquest-of-AzerothCore on GitHub, read-only source for cherry-picks
#   upstream = azerothcore/azerothcore-wotlk
# core/SOURCE_PIN = the CoA commit bronzebeard/main was based on (D-013). It only moves when we rebase on CoA on purpose.
source "$(dirname "$0")/common.sh"
need git

coa=0; [[ "${1:-}" == "--coa" ]] && coa=1
BB_BRANCH="${BB_BRANCH:-bronzebeard/main}"
BB_REMOTE_URL="${BB_REMOTE_URL:-$REPO_ROOT/core/azerothcore-wotlk-coa}"
pin_file="$REPO_ROOT/core/SOURCE_PIN"
# core/azerothcore-wotlk-coa is gitignored, so a fresh clone of this repo has no default bb remote (P14.4).
if [[ "$BB_REMOTE_URL" != *://* && "$BB_REMOTE_URL" != *@*:* ]] && ! git -C "$BB_REMOTE_URL" rev-parse --git-dir >/dev/null 2>&1; then
  die "BB_REMOTE_URL=$BB_REMOTE_URL is not a git repository — set BB_REMOTE_URL in $ENV_FILE to the clone/remote that holds $BB_BRANCH"
fi
pin="$(tr -d '[:space:]' < "$pin_file" 2>/dev/null || true)"

if [[ ! -d "$SRC_DIR/.git" ]]; then
  # Full clone from GitHub: history and the world package are needed. Our own commits come from the bb remote.
  log "cloning $COA_REPO_URL -> $SRC_DIR"
  mkdir -p "$(dirname "$SRC_DIR")"
  git clone --origin coa "$COA_REPO_URL" "$SRC_DIR"
  git -C "$SRC_DIR" remote add upstream https://github.com/azerothcore/azerothcore-wotlk.git
fi

cd "$SRC_DIR"
if [[ "$(realpath -m "$BB_REMOTE_URL")" != "$(realpath -m "$SRC_DIR")" ]]; then
  if git remote get-url bb >/dev/null 2>&1; then git remote set-url bb "$BB_REMOTE_URL"; else git remote add bb "$BB_REMOTE_URL"; fi
  git fetch bb "$BB_BRANCH"
  ref="bb/$BB_BRANCH"
else
  ref="$BB_BRANCH"   # SRC_DIR is the bb clone itself
fi

if [[ -n "$(git status --porcelain --untracked-files=no)" ]]; then
  die "the core checkout has uncommitted changes — commit them on a bb/* branch first"
fi

current="$(git branch --show-current)"
if [[ "$current" == bb/* ]]; then
  log "on working branch $current — leaving it"
  git merge-base --is-ancestor "$ref" HEAD || warn "$current does not contain $ref"
elif [[ "$ref" != "$BB_BRANCH" ]]; then
  if git show-ref --verify --quiet "refs/heads/$BB_BRANCH"; then
    git switch "$BB_BRANCH" && git merge --ff-only "$ref"
  else
    git switch -c "$BB_BRANCH" --track "$ref"
  fi
else
  git switch "$BB_BRANCH"
fi

[[ -n "$pin" ]] && { git merge-base --is-ancestor "$pin" HEAD || warn "HEAD does not contain the CoA base $pin (core/SOURCE_PIN)"; }
log "source at $(git rev-parse --short HEAD) on $(git branch --show-current) ($(git log -1 --format=%cd --date=short))"

if (( coa )); then
  git fetch coa main
  n="$(git rev-list --count HEAD..coa/main)"
  log "CoA main has $n commit(s) we don't have (review, then cherry-pick on a bb/* branch; nothing was merged):"
  git log --format='  %h %cs %s' HEAD..coa/main | head -50
fi

# The world package must be present for AutoSetup (data/coa-world/*.zip + baseline.json).
ls data/coa-world/*.zip >/dev/null 2>&1 || die "data/coa-world/*.zip missing — the clone is incomplete"
log "world package: $(ls data/coa-world/*.zip | xargs -n1 basename)"
