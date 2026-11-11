# Implementation notes — P16.2 / P16.3

Choices made where `docs/systems/LAUNCHER.md` was ambiguous or silent, smallest reasonable option each
time. Each is a candidate for a spec or D-entry update by the lead.

## Dependencies
1. **Pins.** Every Cargo dependency is `=x.y.z`, every npm dependency exact (`.npmrc save-exact`);
   `Cargo.lock` and `ui/package-lock.json` pin the rest. Rule used: newest stable release published
   before 2026-10-28 (two weeks before 2026-11-11), **within the major line the scaffold used** where a
   new major appeared shortly before the cutoff: SvelteKit 2.70.3 (not 3.x), adapter-static 3.0.10
   (not 4.x), TypeScript 6.0.3 (not 7.x), ed25519-dalek 2.2.0 + sha2 0.10.9 (not the July 2026
   3.0.0 / 0.11 majors). Tauri 2.12.5, tauri-build 2.7.4, Svelte 5.57.3, Vite 8.3.5.
2. **TLS.** reqwest 0.13 with `rustls-no-provider` + rustls 0.23 `ring` provider (no aws-lc: avoids
   cmake/NASM on Windows). `feedCaPin` is not wired into the client yet (P16.4/P16.5).
3. **cargo deny**: see the end of this file.

## Feed layout and publisher (§3.2, §4)
4. **History directory added:** `history/<channel>/<sequence:08>.json` (+ `.sig`) archives every channel
   pointer ever published. `releases/<v>/manifest.json` is the first publish of a version;
   `promote` and `rollback` write only a history entry + the channel pointer (same `version`, new
   `channel`/`sequence`). `verify` checks that each pointer equals the newest history entry.
5. **Pinned versions** fetch `releases/<v>/manifest.json`; for a pin, channel binding is replaced by an
   exact version match and a lower sequence is allowed (it does not raise `highestSequence`).
6. **Rollback manifest** keeps `version = <X>` (the content's version), new `sequence`,
   `rollbackOf = X`, `previousVersion` = the version it replaced.
7. **Versions:** `releases/<v>` is unique per feed; `build` refuses a version ≤ the channel's current one.
8. **gc --keep N:** keeps the N newest releases (createdAt, then semver) plus every release a channel
   currently points at; deletes the other release folders and the objects only they referenced.
   History entries of collected releases stay as audit records (`verify` skips their objects).
9. **Hash cache:** `<feed>/.publish-cache.json`, keyed by absolute path + fingerprint (size, mtime,
   change time, file id). Not written by `--dry-run`.
10. **`dbcSet = "auto"`** = SHA-256 over the sorted lines `lowercase-name<TAB>sha256\n` of every `*.dbc`
    in `dbc_dir`.
11. **MPQ checks** go through a `MpqLister` trait: `MpqCli` runs `mpqcli list` / `mpqcli extract -f -o`
    (v0.12.0 syntax, D-017a; **UNVERIFIED** against a real archive — tests use `FakeMpq`). Every
    `own`, `thirdparty` or `profile:["hd"]` MPQ is inspected; without `--mpqcli`/`BB_MPQCLI` such a
    release is refused. `client` MPQs (pristine baseline) are not inspected.
12. **Modes:** `[modes]` maps a glob (case-insensitive, `/` literal) to a mode string or
    `{ mode = "...", linkable = false }`; later patterns win.
13. **Core addons:** release.toml `core_addons = ["Folder"]` lists `Interface/AddOns/<Folder>` shipped
    without a component; the launcher-side rule is "AddOns file without component must be
    `managed`/`required`".
14. **Layer rules added:** a profile-restricted layer may not override a file of an unrestricted layer
    (schema 1 has no per-profile variants of one path; it would vanish from the other profile);
    component files may not collide with layer files; symlinks/junctions in a layer are refused.
15. **Manifest rules made explicit:** `optional` and `component` must be set together; `profile` /
    `profiles` values are `pristine` / `hd`; channel is `stable` / `test`; timestamps must end in `Z`;
    build metadata (`+x`) is not allowed in versions (it does not order).
16. **Not implemented in P16.3:** `bb-publish sync`, `server/scripts/90-publish.sh` (outside `launcher/`),
    the Caddy feed host and the live LAN install timing. `tests/e2e` has a synthetic stand-in
    (`e2e0_parallel_vs_sequential_timing`: 1 vs 4 parallel downloads against a latency-injecting feed).

## Engine (§3.5–§3.8)
17. **Download errors:** `Content-Encoding` other than identity and any 3xx are fatal
    (`feed_misconfigured`), not retried; 416 deletes the `.part` and retries; a bad `Content-Range`
    deletes the `.part` and retries from 0; a truncated body or stall keeps the `.part` and resumes.
18. **Bandwidth:** KiB = 1024 bytes; one shared token bucket with a ¼-second burst.
19. **Progress:** EWMA with α = interval / 5 s. `bytesDone` can double-count a resumed prefix after an
    in-run retry (cosmetic); to be tidied when the UI consumes it (P16.4).
20. **Fingerprint refresh:** deleting the `.obj` hard link during cleanup changes the NTFS change time of
    the placed file, so cleanup refreshes the fingerprints and rewrites `state.json` once more. A
    crash in between costs only a re-hash.
21. **Player changes:** repair of a toggled MPQ deletes the `.DISABLED` twin and restores the file
    (reusing the twin's bytes when identical). Obsolete **modified DLLs** stay in place ("custom DLLs
    are kept"); other modified obsolete files move to `preserved/<fromVersion>/`. For kept player
    files `state.json` records the installed/manifest hash, never the player's, so a later obsolete
    pass still sees them as modified.
22. **Failpoints:** cargo feature `failpoints` on `bb-update`. A hook returning true makes the step
    return `Error::Failpoint` with no in-process cleanup (a simulated crash). Apply steps: `staged`,
    `journal-written`, `dir-created:i`, `backed-up:n`, `placed:n`, `state-new-written`,
    `journal-committed`, `state-renamed`, `preserved`, `cleaned`, `journal-deleted`; recovery adds
    `rb-restored:n`, `rb-removed:n`, `rb-cleaned`, `rb-journal-deleted`.
23. **Verify/plan hashing** is sequential for now (spec: parallel, `min(4, cores)`), P16.4.
24. **Not implemented in P16.3** (belong to P16.4+): foreign-MPQ scan, unknown files in `Data\`,
    adoption/seeding from `game\client`, fake `Ascension.exe` (argv/cwd recorder), `feedCaPin`.

## Shell and settings (§2.8, §2.12, §6)
25. **Settings sanitiser:** invalid → default **per key** (an invalid entry inside `profiles` resets the
    whole `profiles` object); `extraLaunchArgs` allow-list is exactly the spec's
    `-console`, `-windowed`, `-d3d9`; `feedUrl` `""` = not configured; `libraryRoot` default
    `%SystemDrive%\Games\Bronzebeard`; profile paths must be normalised `X:\…` (no UNC, no `..`,
    ≤ 120 chars); `window.x/y` null = centred, min 1040×680; `schemaVersion` ≠ 1 → 1 (no migrations
    yet). The installer's `feed.json` goes through the same sanitiser.
26. **Logs:** UTC date in the file name and `ts`; keys are emitted alphabetically; redaction covers
    field names containing token/password/authorization/secret/passphrase/session/cookie and
    `Bearer …` / `key=…` / `key: …` patterns in messages.
27. **Window:** created in code (not `tauri.conf.json`) so the WebView2 data dir is
    `%LOCALAPPDATA%\Bronzebeard\Launcher\WebView2`; navigation limited to our own assets (plus the dev
    server in debug builds); the opener plugin is called from Rust only (the UI has no opener
    permission); the four app commands are gated by an app manifest + capability. Geometry is saved
    on close.
28. **Debug builds load `devUrl`.** The embedded-asset smoke run used
    `cargo build -p bronzebeard-launcher --features tauri/custom-protocol`.
29. **CSP** is the spec's string; components avoid inline `style` attributes (Svelte `style:` uses CSSOM).
30. **Theme:** only Direction B's dark palette exists; `theme = light/system` render it until a light
    variant is designed after the owner picks a direction.
31. **Mocks** are plain HTML/CSS/JS (open from `file://`; Chromium blocks `file://` fonts, so
    `npm run mocks` serves them with the bundled fonts). `#progress=NN` opens a paused mid-update state.
32. **Keys not generated.** Feed and updater key pairs are a human gate (`E:\Bronzebeard\secrets\signing\`
    + offline backup). `keys/feed-keys.pub.json` has an empty key list, so a launcher built now trusts
    no feed. `bb-publish keygen --key-id bb-feed-2026a --out E:\Bronzebeard\secrets\signing --pub-file
    launcher\keys\feed-keys.pub.json` does it (DPAPI-protected by default on Windows).
33. **CI:** no GitHub repo yet, so `ci.ps1` (Windows) is the CI. The Linux run of the engine crates is not
    done here (the code has `cfg(unix)` paths for fingerprints/fsync but they were not compiled).
34. **Not done in P16.2:** tray, updater plugin, `vitest`/Playwright UI tests, `tauri-driver` smoke, the
    owner's direction choice and its D-entry, the "Tauri 2 + Svelte 5" D-entry (docs/ is the lead's).

## cargo deny
35. `cargo-deny 0.20.2` (2026-07-09) installed with `cargo install --locked`; `deny.toml` checks the
    shipped target `x86_64-pc-windows-msvc`. The first run found RUSTSEC-2026-0194 / -0195 (quick-xml
    0.38.4 via plist 1.8.0 ← tauri-utils; the MSRV-aware resolver had held plist back for
    rust-version 1.85). Fixed with `cargo update -p plist --precise 1.10.3` (2026-10-21), which brings
    quick-xml 0.42.0 (2026-08-22), and the workspace `rust-version` raised to 1.88 (also the MSRV of
    the let-chains the code uses). Now: advisories ok, bans ok, licenses ok, sources ok.
