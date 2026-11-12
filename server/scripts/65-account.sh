#!/usr/bin/env bash
# Create a game account through the running worldserver console.
#   ./65-account.sh <name> <password> [gmlevel 0-3]
# The worldserver hashes the password (SRP6) itself, so accounts are never written by hand-made SQL.
# The console echoes the command into world.out and the tmux scrollback; this script scrubs the password from both
# (in place, so the running tee keeps its file) right after the account is created.
source "$(dirname "$0")/common.sh"
need tmux

[[ $# -ge 2 ]] || die "usage: $0 <name> <password> [gmlevel]"
name="$1"; pass="$2"; gm="${3:-0}"
[[ "$name" =~ ^[A-Za-z0-9]{3,16}$ ]] || die "account name: 3–16 letters/digits"
[[ "$pass" != *" "* && ${#pass} -le 16 ]] || die "password: no spaces, max 16 characters"
[[ "$gm" =~ ^[0-3]$ ]] || die "gmlevel must be 0–3"
running worldserver || die "worldserver not running — 60-start.sh"
guard_session "$TMUX_WORLD"

tmux send-keys -t "=$TMUX_WORLD:" "account create $name $pass" Enter
sleep 2
if (( gm > 0 )); then tmux send-keys -t "=$TMUX_WORLD:" "account set gmlevel $name $gm -1" Enter; sleep 1; fi
# The tmux console echoes the typed command (password included) into world.out and the pane scrollback.
sleep 1
scrub_secret "$pass" "$LOGS_DIR/world.out" "$LOGS_DIR/Server.log"
tmux clear-history -t "=$TMUX_WORLD:" 2>/dev/null || true
up="$(printf '%s' "$name" | tr '[:lower:]' '[:upper:]')"
id="$(bb_mysql -e "SELECT id FROM account WHERE username='$up'" "$DB_AUTH")"
[[ -n "$id" ]] || die "account not found after creation — read: tmux attach -t $TMUX_WORLD"
log "account $up (id $id) ready, gmlevel $gm"
