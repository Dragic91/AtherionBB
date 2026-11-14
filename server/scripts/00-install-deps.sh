#!/usr/bin/env bash
# Plan P1.2 — install build + runtime dependencies on WSL2 Ubuntu 24.04 (needs sudo).
# This runs before bronzebeard.env exists, so it does not source common.sh.
set -euo pipefail

if ! grep -qi "ubuntu" /etc/os-release; then
  echo "[bb] WARN: tested on Ubuntu 24.04 (WSL2). Other distros: install the equivalents by hand." >&2
fi

sudo apt-get update
sudo apt-get install -y \
  git cmake make ninja-build clang lld gcc g++ \
  libmysqlclient-dev libssl-dev libbz2-dev libreadline-dev libncurses-dev \
  libboost-all-dev zlib1g-dev \
  mysql-server mysql-client \
  python3 python3-venv python3-pip tmux curl unzip p7zip-full ripgrep \
  logrotate cron shellcheck
# logrotate: 63-logrotate.sh runs it as the server user (no sudo at run time); cron: 81/63 schedule blocks; shellcheck: lint

# verify_all harness: the client Lua tests import lupa.lua51. Ubuntu's python3-lupa (1.14) lacks it, so use pip (P10 batch 10).
python3 -m pip install --user --break-system-packages 'lupa>=2.8'

# CoA needs C++20 + Boost.PropertyTree (part of libboost-all-dev).
cmake --version | head -1
clang++ --version | head -1
python3 --version   # verify_all.py and the CoA data tools need Python 3.11+

# The gameplay harness (verify_all.py) opens many prepared statements per simulated server; the default 16382 runs out
# when several test servers and the live server share MySQL (seen 2026-11-11, fix batch 2).
# innodb_redo_log_capacity: the 100 MB default stalls writers under parallel verify runs ("log_checkpointer lagging", 2026-11-12).
# binlog_expire_logs_seconds: no replication here (backups are mysqldumps), so keep 1 day of binlogs, not MySQL's 30 days
# (582 binlogs = 92 GB by 2026-11-14 from the verify test schemas).
printf '[mysqld]\nmax_prepared_stmt_count = 65528\ninnodb_redo_log_capacity = 2147483648\nbinlog_expire_logs_seconds = 86400\n' | sudo tee /etc/mysql/mysql.conf.d/zz-bronzebeard.cnf >/dev/null

# MySQL inside WSL: make sure it runs. WSL2 with systemd uses systemctl; without it, use service.
if command -v systemctl >/dev/null && systemctl is-system-running >/dev/null 2>&1; then
  sudo systemctl enable --now mysql
else
  sudo service mysql start
fi

cat <<'EOF'

[bb] Dependencies installed.
Next:
  cp server/bronzebeard.env.example server/bronzebeard.env   # and edit passwords + CLIENT_DIR
  ./scripts/10-fetch-source.sh

mpqcli (needed only to extract DBCs yourself): build it from https://github.com/TheGrayDot/mpqcli
and set MPQCLI=/path/to/mpqcli in bronzebeard.env. Not needed if you copy RIG_DATADIR.
EOF
