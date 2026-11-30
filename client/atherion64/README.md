# client/atherion64: the native 64-bit client (Atherion.exe) in the feed

`Atherion.exe` is a self-contained x64 build of the game client. It runs from the same client folder as `Ascension.exe`,
with the same `Data\`, `WTF\` and `Interface\` layout, the same command line (`-hd 0`, `-windowed`, `-d3d9`, `-console`)
and the same `Config.wtf` autologin line (`SET accountList "BBLT1:<ticket>"`). It needs no `Extensions.dll`.
`x64\d3d9.dll` (DXVK x64) is optional and only matters for the Ultra-HD archives. Atherion.exe ignores the 32-bit DXVK
`d3d9.dll` in the client root.

Decision: D-042. The launcher can start Atherion.exe. **Ascension.exe stays the default** until the owner switches the
`test` channel.

## Source: private, never in this repo

- Source: `E:\Bronzebeard\work\coa64` (private git repo; later possibly `E:\Bronzebeard\external\atherion64` or a
  private remote). It holds decompiled code under a third-party licence. It never goes into `repo\` or any public
  remote (AtherionBB).
- Build output: `E:\Bronzebeard\work\coa64\bin\Win\Atherion.exe` (+ `x64\d3d9.dll`).
- Only text is committed here: `README.md`, `build.ps1` and `SOURCE_PIN`. `*.exe` and `*.dll` are ignored repo-wide
  (`.gitignore`).

## Files

| File | What |
|---|---|
| `build.ps1` | 1. Refuses a dirty source checkout (`-AllowDirty` marks the pin dirty instead).<br>2. Runs `BuildAtherion.bat` (targets `Wow` + `dxvk`), then `Tools\coa\check.bat` (build + CoATests + Tools/coa unittest).<br>3. Checks that both images are x64.<br>4. Copies `Atherion.exe` and `x64\d3d9.dll` into `E:\Bronzebeard\build\client-overlay\<Version>\`. It deletes before copying, because overlay folders share files with earlier versions by hard link.<br>5. Compares the hashes and writes `SOURCE_PIN`.<br>`-Verify <dir>` checks staged files against the pin. **It never publishes.** |
| `SOURCE_PIN` | coa64 commit + SHA-256 (and size) of `Atherion.exe`, SHA-256 of `x64\d3d9.dll`, build/staging times, and whether it was rebuilt and checked |

The current `SOURCE_PIN` (2026-11-30 18:00) is a full pinned build:
- coa64 frozen at `33eab6f`, clean tree; `rebuilt=true`, `checks_run=true` (CoATests 919/0, Tools/coa unittest 29 OK with 5 skipped).
- `Atherion.exe` SHA-256 `4a3fb0e1e63ebfc8499dc100503abd378f561edb33f1bf7ec12fa173fd20c410`, 15 657 472 bytes.
- `x64\d3d9.dll` SHA-256 `fb40ca82…6d70a`.
- It was staged into a scratch overlay (`0.5.0-pin33eab6f`), not a release folder. `-Verify` passed.

For a release, rerun `build.ps1 -Version <release version>` at the same commit. The exe hash should then match the pin;
if it does not, the build is not reproducible and needs a look before publishing. The first pin (`7cac2aa`,
`rebuilt=false`, exe `2bcc2eb0…`) predated coa64 commits `d89e81e`/`e3c54b0` and is superseded.

## How it ships (existing publish flow, layer 2 = client overlay)

1. Stage the files:

   ```powershell
   client\atherion64\build.ps1 -Version 0.5.0
   ```

   This puts `Atherion.exe` (+ `x64\d3d9.dll`) in `E:\Bronzebeard\build\client-overlay\0.5.0\`.
2. Write the release definition `tools\publish\releases\0.5.0-atherion64.toml`. Base it on the newest client release,
   and keep its layers so Ascension.exe and Extensions.dll stay in the release (rollback = switch the exe back). Then
   add:

   ```toml
   gameExe = "Atherion.exe"            # top level, next to clearCache

   [[layer]]                           # after the existing overlay layer
   source = "E:/Bronzebeard/build/client-overlay/0.5.0"
   origin = "client"                   # never "own": --public refuses it, it is never on a public feed

   [modes]
   "Atherion.exe" = "required"         # keep "Ascension.exe" / "Extensions.dll" = "required" as they are
   ```

3. Dry run first: `tools\publish\publish.ps1 build <toml> --feed E:\Bronzebeard\feed --dry-run`. Then do the normal
   signed build on the `test` channel (launcher README, "Owner PC quick reference"). Only the owner publishes.

Checked on 2026-11-30 without touching the real feed: a release with only the scratch overlay and
`gameExe = "Atherion.exe"` passes `bb-publish build --dry-run` into an empty scratch feed (2 files, 18 573 824 bytes,
origin client). Nothing was written.

## Flipping a channel (owner)

- **Switch `test` to the 64-bit client:** publish a release with `gameExe = "Atherion.exe"` on `test` (above).
  - Every profile on `test` updates as usual.
  - `state.json` then records `gameExe`, and Play starts `Atherion.exe`.
  - Launchers older than D-042 ignore the field and keep starting `Ascension.exe`, which is still in the release.
- **Switch back:** publish the next version without `gameExe` (or with `gameExe = "Ascension.exe"`). No reinstall
  happens, because both exes are in the profile.
- **One PC only (no publish):** add `"gameExe": "Atherion.exe"` (or `"Ascension.exe"`) to that profile in the
  launcher's `settings.json`:

  ```json
  "profiles": {"pristine": {"path": "...", "components": [], "gameExe": "Atherion.exe"}}
  ```

  - This override beats the release.
  - Remove the key (or set it to `null`) to follow the release again.
  - The CLI equivalent is `bb-launch play --root <profile> --game-exe Atherion.exe`.
  - The exe must be in the profile.
- **Stable:** promote only after the in-game pass on `test` (`publish.ps1 promote`).
- **Later, when 64-bit becomes the only client:** drop `Ascension.exe`/`Extensions.dll` from the release. A release
  with `gameExe = "Atherion.exe"` needs only `Atherion.exe`. `REQUIRED_FILES` for Ascension releases is unchanged.

## Launcher side (for reference)

Exe selection: per-profile override (`settings.json` `profiles.<id>.gameExe`) > installed release `gameExe`
(`state.json`) > `Ascension.exe` (`bb_client::process::resolve_game_exe`).

| Part | Behaviour |
|---|---|
| Running check | `GAME_EXES` = `ascension.exe`, `atherion.exe`, `wow.exe` |
| Preflight | `service::preflight` checks the selected exe only. `Extensions.dll` is never checked there: it is the release's and Repair's job |
| Folder detection | `folder::has_game_exe`: either exe counts |
| UI | Settings → Game & launch → "Game executable (<profile>)": Follow release (default) / Ascension.exe (32-bit) / Atherion.exe (64-bit), with a "Play starts …" preview; saved as `profiles.<id>.gameExe` |
