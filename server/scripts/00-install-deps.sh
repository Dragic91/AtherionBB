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
  python3 python3-venv tmux curl unzip p7zip-full ripgrep

# CoA needs C++20 + Boost.PropertyTree (part of libboost-all-dev).
cmake --version | head -1
clang++ --version | head -1
python3 --version   # verify_all.py and the CoA data tools need Python 3.11+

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
