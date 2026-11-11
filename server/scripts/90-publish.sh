#!/usr/bin/env bash
# Linux wrapper for the Bronzebeard publisher (docs/systems/LAUNCHER.md §4.1, plan P16.3/P17).
# Runs the same `bb-publish` binary as tools/publish/publish.ps1 and forwards every argument.
#
#   ./90-publish.sh list   --feed "$BB_FEED_DIR"
#   ./90-publish.sh verify --feed "$BB_FEED_DIR" --keys "$REPO_ROOT/launcher/keys/feed-keys.pub.json" --deep
#   ./90-publish.sh sync   --feed "$BB_FEED_DIR" --to bb@prod:/srv/bronzebeard/feed --keys "$REPO_ROOT/launcher/keys/feed-keys.pub.json"
#   ./90-publish.sh build  "$REPO_ROOT/tools/publish/releases/1.0.0.toml" --feed "$BB_FEED_DIR" --key <key> --mpqcli <mpqcli>
#
# Signing happens on the owner's main PC (§4.5): the production server only receives already-signed
# files through `sync` and never holds the private key. This wrapper refuses `build/promote/rollback/
# sign-file/keygen/key-export` unless BB_PUBLISH_ALLOW_SIGNING=1 (a signing workstation).
# Optional settings in bronzebeard.env:
#   BB_PUBLISH_BIN   prebuilt bb-publish (default: build launcher/ with cargo into launcher/target/release)
#   BB_FEED_DIR      feed root used in the examples above
source "$(dirname "$0")/common.sh"

[[ $# -ge 1 ]] || die "usage: $0 <bb-publish command> [args…]   (see bb-publish --help)"
case "$1" in
  build|promote|rollback|sign-file|keygen|key-export)
    [[ "${BB_PUBLISH_ALLOW_SIGNING:-0}" == "1" ]] || die "'$1' signs with the private feed key; run it on the signing PC (tools/publish/publish.ps1) or set BB_PUBLISH_ALLOW_SIGNING=1 there"
    ;;
esac

bin="${BB_PUBLISH_BIN:-$REPO_ROOT/launcher/target/release/bb-publish}"
if [[ ! -x "$bin" || "${BB_PUBLISH_REBUILD:-0}" == "1" ]]; then
  [[ -n "${BB_PUBLISH_BIN:-}" ]] && die "BB_PUBLISH_BIN=$bin is not executable"
  command -v cargo >/dev/null || die "cargo not found: install Rust (rustup) or set BB_PUBLISH_BIN to a prebuilt bb-publish"
  log "building bb-publish (release)"
  ( cd "$REPO_ROOT/launcher" && cargo build --release --locked -p bb-publish ) || die "cargo build failed"
fi
if [[ "$1" == "sync" ]] && ! command -v rsync >/dev/null; then
  warn "rsync not installed: only directory targets work (apt install rsync for user@host:/path targets)"
fi
exec "$bin" "$@"
