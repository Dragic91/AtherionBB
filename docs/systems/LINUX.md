# LINUX — Atherion launcher on Linux (Wine / Proton game launch)

Status: **code complete, compiled and unit-tested on Linux (WSL Ubuntu 24.04); never run on a real Linux desktop.**
Branch `feat/linux-wine` (not merged, not published). Spec context: `docs/systems/LAUNCHER.md` §2.6 (Play), §2.8 (Settings).

The launcher itself is a native Linux app (Tauri 2 + WebKitGTK). The game stays the **Windows** client
(`Ascension.exe`, 3.3.5a build 12340) and is started through a Windows compatibility runner. The launcher never ships
the client, Wine or Proton (CLAUDE.md §1): the player installs the client (gate H1) and a runner themselves.

## 1. Supported setup

| Item | Supported / expected |
|---|---|
| Distribution | x86_64 glibc distributions with WebKitGTK 4.1 (Ubuntu 22.04+, Debian 12+, Fedora 39+, Arch, SteamOS desktop mode). Built on Ubuntu 24.04. |
| Packages | `.deb` (Debian / Ubuntu) and `.AppImage` (everything else). |
| Runner | one of: `umu-run` (umu-launcher, runs Proton outside Steam), system `wine` (8.0 or newer recommended), a Steam Proton build, or a custom command. |
| Game folder | a normal Linux folder (default `~/Games/Atherion/Standard` and `…/Ultra-HD`). Wine sees it through its `Z:` drive. |
| Data folders | config `$XDG_CONFIG_HOME/Bronzebeard/Launcher` (default `~/.config/…`), data/logs `$XDG_DATA_HOME/Bronzebeard/Launcher` (default `~/.local/share/…`). Portable mode (`portable.json`, `BB_LAUNCHER_HOME`) works as on Windows. |
| Wine prefix | default: launcher-managed `~/.local/share/Bronzebeard/Launcher/wine-prefix` (created on the first Play; Wine / Proton fill it). Settings → Game → Linux → Wine prefix overrides it. |

## 2. How Play starts the game

`bb_client::service::play` runs the normal steps (preflight, graphics toggles, cache, realmlist, Config.wtf,
login ticket) and then a **runner** step (`bb_client::wine`):

1. resolve the runner from `wineRunner` (below); failure = Play stops at step `runner` with
   `no_runner` / `bad_runner_command` (shown with a fix text in all five UI languages);
2. create the prefix folder;
3. execute `<runner program> <pre-args> <profile>/Ascension.exe <game args>` with cwd = the profile, in its own
   process group, stdio closed, **no shell** (the custom command is split into words by the launcher itself).

Environment added for the game (the launcher's own environment is inherited):

| Variable | Value | When |
|---|---|---|
| `WINEPREFIX` | the prefix | `wine`, `umu`, `custom` |
| `STEAM_COMPAT_DATA_PATH` | the prefix (Proton keeps the real prefix in `<prefix>/pfx`) | `proton` |
| `STEAM_COMPAT_CLIENT_INSTALL_PATH` | the Steam install the Proton build belongs to | `proton` |
| `GAMEID` | `umu-default` | `umu`, unless already set |
| `WINEDEBUG` | `-all` | unless the player already set `WINEDEBUG` |
| `DXVK_HUD` | `0` | setting "Hide the DXVK overlay" (default on) |
| `WINEDLLOVERRIDES` | `d3d9=n,b` and/or `dxgi=n,b`, appended to an existing value | only when `d3d9.dll` / `dxgi.dll` sit beside `Ascension.exe` (the Ultra-HD pack's DXVK build), so the game-folder DLL wins as it does on Windows. The graphics-compatibility toggles rename the DLL to `.DISABLED`, then no override is set and Wine's built-in one is used. |

`DXVK_ASYNC` is deliberately **not** set (not needed; current DXVK ignores it).

## 3. Runner detection order (`wineRunner = auto`)

`bb_client::wine::detect` returns every runner found, in this order; `auto` takes the first:

1. **`umu-run`**: `PATH`, then `~/.local/bin/umu-run`, `/usr/bin/umu-run`, `/usr/local/bin/umu-run`.
   umu downloads its default Proton (UMU-Proton) itself on first use unless `PROTONPATH` is set by the player.
2. **`wine`**: `PATH`, then `/usr/bin/wine`, `/usr/local/bin/wine`, `/opt/wine-staging/bin/wine`,
   `/opt/wine-stable/bin/wine`, `/opt/wine-devel/bin/wine`, `/usr/bin/wine64`.
3. **Steam Proton** (`proton run`): for each Steam root (`~/.steam/steam`, `~/.steam/root`,
   `$XDG_DATA_HOME/Steam`, de-duplicated after resolving links): `compatibilitytools.d/*/proton` (GE-Proton etc.)
   first, then `steamapps/common/Proton*/proton`; newest name first (version-aware: `GE-Proton10-4` before
   `GE-Proton9-20`). Flatpak Steam is not searched (its Proton runs inside the Flatpak sandbox).

`umu`, `wine`, `proton` pick the first detected runner of that kind; `custom` uses `wineCommand`
(first word = a program: an absolute path, or a bare name looked up in `PATH`; the other words go between it and
`Ascension.exe`, e.g. `gamemoderun wine`, `/opt/wine-ge/bin/wine`, `mangohud wine`). Quotes group words; nothing is
passed to a shell.

Settings keys (all sanitised by `src-tauri/src/settings.rs`, ignored on Windows):
`wineRunner` (`auto`|`umu`|`wine`|`proton`|`custom`, default `auto`), `wineCommand` (≤ 512 printable chars,
quotes closed), `winePrefix` (`""` or an absolute path without `.`/`..`), `wineDxvkHudOff` (default `true`).
UI: Settings → Game → "Linux (Wine / Proton)" (shown only when `bootstrap.platform == "linux"`; the mock shows it
with `?platform=linux`), with a live "Play uses …" line from the `wine_status` command.

## 4. Other platform differences (audit, 2026-11-17)

| Area | Windows | Linux (this branch) |
|---|---|---|
| Profile / library paths | `X:\a\b`, ≤ 120 chars | absolute `/a/b`, ≤ 120 chars, none of `\ : * ? " < > \|` (Wine's `Z:` mapping must name them); `/`, system folders (`/usr`, `/etc`, …), `$HOME` itself and `~/Documents`, `~/Desktop` refused; case-sensitive. `bb_client::folder` |
| Default library | `C:\Games\Atherion` | `~/Games/Atherion` |
| Client detection (wizard) | `X:\Bronzebeard\game\client` etc. on every drive | the same names below `$HOME`, plus `~/.wine/drive_c/Games/{Atherion/Standard,Ascension/client}` |
| Running-game check | ToolHelp snapshot + image path | `/proc/*/cmdline` argv[0] ends in `ascension.exe`/`wow.exe` and its Wine path (`Z:\…`) or cwd lies in the profile |
| Login-ticket scrub "alive" | game pid in the snapshot | the runner pid (`wine`/`umu-run`/`proton` lives as long as the game) is alive and not a zombie |
| Saved session / device token | DPAPI (unchanged) | `bb_sign::userseal`: XChaCha20-Poly1305, random key `userseal.key` (0600) in the config folder; same threat model as DPAPI (binds to the user's files, not a password). Release-signing keys still require DPAPI or a passphrase. |
| Start with the OS | HKCU Run key | XDG autostart `~/.config/autostart/atherion-launcher.desktop` (`$APPIMAGE` when run as AppImage) |
| `atherion://` links | NSIS writes HKCU\Software\Classes | `tauri-plugin-deep-link` `register_all()` at start (writes the `x-scheme-handler` desktop entry) |
| Launcher self-update | signed NSIS via `tauri-plugin-updater` | **off**: `launcher_update_check` answers `reason: "unsupported_platform"`; the feed has no signed Linux artifact. Update = install the next `.deb` / AppImage by hand. |
| Crash detection | exit code ≠ 0 or a new file in `Errors\` | same rule; the exit code is the runner's (Wine forwards the game's) |
| Diagnostics system info | registry (OS, CPU, GPU driver) | `/etc/os-release`, kernel, `/proc/cpuinfo`, `/proc/meminfo`, DRM PCI ids |
| Client-art extraction (mpqcli) | `tools\mpqcli.exe` | `tools/mpqcli` beside the launcher or `mpqcli` in `PATH` (not bundled on Linux yet: until then the art falls back to the bundled UI art) |
| Code signing, Defender, firewall, LocalDumps | Authenticode signing lives only in the publish scripts (`tools/publish/sign-authenticode.ps1`, `trust-codesign-cert.ps1`); the launcher code has no Defender, firewall or LocalDumps helper (grep, 2026-11-17) | not applicable (the `.deb` / AppImage are unsigned) |
| Recycle Bin (add-on delete) | Shell API | moved into `.bronzebeard\` (existing non-Windows fallback) |

Dependency fix found by the Linux build: `tauri-plugin-deep-link 2.6.2` does not compile against `rust-ini 0.21.3`
(new `ParseOption` fields); `Cargo.lock` pins `rust-ini 0.21.1` (a Linux-only dependency, no effect on Windows).

## 5. Building the Linux packages

On Ubuntu 24.04 (WSL works; the owner's WSL was used):

```bash
sudo apt-get install -y build-essential pkg-config libssl-dev libwebkit2gtk-4.1-dev libgtk-3-dev \
  librsvg2-dev libayatana-appindicator3-dev libxdo-dev file curl wget patchelf
cargo install tauri-cli --version =2.12.4 --locked      # same version as installer/package.json
# UI: build it on Windows (npm run build in launcher/ui-v3) or on Linux with Node >= 23, then:
cd launcher/src-tauri
CARGO_TARGET_DIR=$HOME/bb-linux-target cargo tauri build --ci --config '{"build":{"beforeBuildCommand":""}}'
# -> $CARGO_TARGET_DIR/release/bundle/deb/*.deb and bundle/appimage/*.AppImage
```

Result on 2026-11-17 (WSL Ubuntu 24.04, 3 min 35 s): `Atherion Launcher_0.6.4_amd64.deb` (5.65 MiB; `Depends:
libwebkit2gtk-4.1-0, libgtk-3-0`, `Section: games`, desktop entry with `MimeType=x-scheme-handler/atherion`) and
`Atherion Launcher_0.6.4_amd64.AppImage` (80.57 MiB; the AppImage step downloads linuxdeploy from GitHub). The
packages stay in the WSL target dir; nothing was published. The generated `Exec=AtherionLauncher` line has no `%u`:
whether a clicked `atherion://` link reaches the app through the `.deb` entry, or only through the entry
`register_all()` writes at start, is UNVERIFIED.

`src-tauri/tauri.linux.conf.json` is merged by the Tauri CLI only on Linux (targets `deb` + `appimage`, PNG icons,
category Game). The Windows pipeline (`tools/publish/build-launcher.ps1`, `--bundles nsis`, `tauri.conf.json`) is
unchanged. Checks without the full bundle: `cargo check --workspace --all-targets`, `cargo clippy … -D warnings`,
`cargo test --workspace --features bb-update/failpoints` (all run on Linux, see §7).

## 6. Known limitations

- No signed Linux release channel: the feed publishes the Windows installer only; Linux self-update is disabled.
- mpqcli is not bundled for Linux, so client-art extraction needs `mpqcli` in `PATH`.
- The Ultra-HD pack's ReShade is a Windows injector; under Wine/Proton it is UNVERIFIED (likely unsupported).
- The CoA launcher is not involved; the client must already be on disk (copied from a Windows install or installed
  under Wine by the player).
- Flatpak Steam's Proton is not detected (use `umu-run` or a custom command).
- The settings "Start with Windows" switch is labelled "Start when I sign in" on Linux; it writes an XDG autostart
  entry, which every desktop environment honours differently.

## 7. Verified vs UNVERIFIED

Verified (2026-11-17, WSL Ubuntu 24.04, rustc 1.99):
- whole workspace incl. `src-tauri` compiles for `x86_64-unknown-linux-gnu`; `cargo clippy --workspace --all-targets
  -- -D warnings` clean; `cargo test --workspace` passes (Wine detection order, env rules, command splitting, `/proc`
  liveness, POSIX path rules, userseal round trip/tamper, settings sanitiser for the new keys, XDG autostart entry,
  and `spawn_through_a_runner_script`: a stand-in runner script receives `<pre-args> <profile>/Ascension.exe <args>`,
  cwd = profile, `WINEPREFIX` created, `WINEDEBUG=-all`, exit code forwarded): 328 passed, 0 failed;
- `cargo tauri build` produced the `.deb` and the AppImage (§5);
- Windows: clippy -D warnings clean, `cargo test --workspace` 334 passed / 0 failed, release-bundle client-art test,
  engine-ts tsc + tests, ui-v3 `npm run check`, `npm run i18n`, `npm run build`, shop UI tests 15/15.
- Pre-existing on the base commit (not caused by this branch): `cargo fmt --check` flags `crates/bb-model/src/glb.rs`,
  and ui-v3 `axe.mjs` reports 1 serious `label-content-name-mismatch` on `shop-order-placed` (`.bal`).

UNVERIFIED (never run on a real Linux desktop):
- the app window, tray icon, notifications and deep links on GNOME / KDE / SteamOS;
- starting `Ascension.exe` under each runner (umu-run, wine, Proton, custom), the 3.3.5a client's behaviour under
  Wine (DXVK d3d9 from the Ultra-HD pack, `-d3d9`, windowed modes), the Wine-specific `/proc` argv[0] / cwd match of
  the running-game check, and that the runner pid lives exactly as long as the game under umu-run / Proton;
- autologin ticket scrub timing under Wine (GlueXML.log written by the client inside the profile);
- the produced `.deb` / AppImage on a non-Ubuntu distribution.
