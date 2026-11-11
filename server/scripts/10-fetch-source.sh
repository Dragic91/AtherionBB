#!/usr/bin/env bash
# Plan P3.1 — clone the CoA server source and check out the pinned commit.
#   ./10-fetch-source.sh            clone if missing, check out the pin
#   ./10-fetch-source.sh --update   fetch origin, move to the tip of COA_BRANCH, rewrite SOURCE_PIN
source "$(dirname "$0")/common.sh"
need git

update=0; [[ "${1:-}" == "--update" ]] && update=1
pin_file="$REPO_ROOT/core/SOURCE_PIN"
pin="${COA_COMMIT:-}"; [[ -z "$pin" && -f "$pin_file" ]] && pin="$(tr -d '[:space:]' < "$pin_file")"

if [[ ! -d "$SRC_DIR/.git" ]]; then
  log "cloning $COA_REPO_URL → $SRC_DIR (full clone: the world package and history are needed)"
  mkdir -p "$(dirname "$SRC_DIR")"
  git clone --branch "$COA_BRANCH" "$COA_REPO_URL" "$SRC_DIR"
  git -C "$SRC_DIR" remote add upstream https://github.com/azerothcore/azerothcore-wotlk.git 2>/dev/null || true
fi

cd "$SRC_DIR"
if [[ -n "$(git status --porcelain --untracked-files=no)" ]]; then
  die "the CoA checkout has uncommitted changes — commit/stash them on your bb/* branch first"
fi

git fetch origin "$COA_BRANCH"
if (( update )); then
  git switch "$COA_BRANCH" && git merge --ff-only "origin/$COA_BRANCH"
  git rev-parse HEAD > "$pin_file"
  log "pin moved to $(cat "$pin_file") — rebuild, start once, run 70-verify.sh, commit SOURCE_PIN"
elif [[ -n "$pin" && "$pin" != "HEAD" ]]; then
  current_branch="$(git branch --show-current)"
  if [[ "$current_branch" == bb/* ]]; then
    log "on working branch $current_branch — leaving it (pin $pin is the base)"
    git merge-base --is-ancestor "$pin" HEAD || warn "branch $current_branch does not contain the pin $pin"
  else
    git -c advice.detachedHead=false checkout "$pin"
  fi
else
  git switch "$COA_BRANCH" && git merge --ff-only "origin/$COA_BRANCH"
fi

log "source at $(git rev-parse --short HEAD) ($(git log -1 --format=%cd --date=short))"
# The world package must be present for AutoSetup (data/coa-world/*.zip + baseline.json).
ls data/coa-world/*.zip >/dev/null 2>&1 || die "data/coa-world/*.zip missing — the clone is incomplete"
log "world package: $(ls data/coa-world/*.zip | xargs -n1 basename)"
