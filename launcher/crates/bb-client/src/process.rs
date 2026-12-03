//! Game process: double-launch refusal (ToolHelp snapshot + image path inside the profile, not
//! `tasklist`), detached spawn (§2.6 step 7) and an event-driven exit watch (step 8: a blocking
//! wait on the process handle in a worker thread, no polling) with crash detection.

use std::path::{Path, PathBuf};
use std::time::{Duration, Instant, SystemTime};

use serde::Serialize;

use bb_manifest::GameExe;

use crate::error::{ClientError, Result};

/// Image names (lower case) that count as "the game is running": both game executables the launcher can start
/// ([`GameExe`]: the 32-bit `Ascension.exe` and the native 64-bit `Atherion.exe`, D-042) and the stock `Wow.exe`.
pub const GAME_EXES: [&str; 3] = ["ascension.exe", "atherion.exe", "wow.exe"];

/// Minimum gap between a game exit and the next start from the same profile. With DXVK on AMD's Vulkan driver a
/// start within ~3 s of the previous process ending can hang forever in vkQueuePresent while the old swapchain is torn
/// down (2026-12-03, coa64 dump: dxvk-submit in amdvlk64!IcdPresentBuffers); waiting a few seconds avoids it.
pub const RELAUNCH_COOLDOWN: Duration = Duration::from_secs(6);

static LAST_EXIT: std::sync::Mutex<Vec<(PathBuf, Instant)>> = std::sync::Mutex::new(Vec::new());

fn note_exit(root: &Path, at: Instant) {
    let mut v = LAST_EXIT.lock().unwrap_or_else(|e| e.into_inner());
    v.retain(|(r, _)| r != root);
    v.push((root.to_path_buf(), at));
}

/// Time still to wait before starting the game from `root` again (zero when no recent exit is known).
pub fn relaunch_wait(root: &Path, now: Instant) -> Duration {
    let v = LAST_EXIT.lock().unwrap_or_else(|e| e.into_inner());
    v.iter()
        .find(|(r, _)| r == root)
        .map(|(_, at)| RELAUNCH_COOLDOWN.saturating_sub(now.saturating_duration_since(*at)))
        .unwrap_or(Duration::ZERO)
}

/// The executable Play starts in `root`: the per-profile override, else the installed release's `gameExe`
/// (`state.json`), else Ascension.exe. A missing or unreadable `state.json` falls back to the default.
pub fn resolve_game_exe(root: &Path, override_exe: Option<GameExe>) -> GameExe {
    override_exe
        .or_else(|| {
            bb_update::state::State::load(&bb_update::state::Meta::new(root))
                .ok()
                .flatten()
                .and_then(|s| s.game_exe)
        })
        .unwrap_or_default()
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct RunningGame {
    pub pid: u32,
    pub image: String,
}

#[cfg(windows)]
fn fold(p: &str) -> String {
    p.replace('/', "\\").to_ascii_lowercase()
}

/// Game processes whose image lies inside `root`.
#[cfg(windows)]
pub fn running_in(root: &Path) -> Vec<RunningGame> {
    use windows_sys::Win32::Foundation::{CloseHandle, INVALID_HANDLE_VALUE};
    use windows_sys::Win32::System::Diagnostics::ToolHelp::{
        CreateToolhelp32Snapshot, PROCESSENTRY32W, Process32FirstW, Process32NextW,
        TH32CS_SNAPPROCESS,
    };
    use windows_sys::Win32::System::Threading::{
        OpenProcess, PROCESS_QUERY_LIMITED_INFORMATION, QueryFullProcessImageNameW,
    };
    let want = format!("{}\\", fold(&root.to_string_lossy()).trim_end_matches('\\'));
    let mut out = vec![];
    // SAFETY: plain Win32 calls with owned, zero-initialised buffers; handles closed below.
    unsafe {
        let snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
        if snap == INVALID_HANDLE_VALUE {
            return out;
        }
        let mut e: PROCESSENTRY32W = std::mem::zeroed();
        e.dwSize = std::mem::size_of::<PROCESSENTRY32W>() as u32;
        let mut ok = Process32FirstW(snap, &mut e) != 0;
        while ok {
            let len = e
                .szExeFile
                .iter()
                .position(|&c| c == 0)
                .unwrap_or(e.szExeFile.len());
            let name = String::from_utf16_lossy(&e.szExeFile[..len]).to_ascii_lowercase();
            if GAME_EXES.contains(&name.as_str()) {
                let h = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, e.th32ProcessID);
                if !h.is_null() {
                    let mut buf = [0u16; 1024];
                    let mut n = buf.len() as u32;
                    if QueryFullProcessImageNameW(h, 0, buf.as_mut_ptr(), &mut n) != 0 {
                        let img = String::from_utf16_lossy(&buf[..n as usize]);
                        if fold(&img).starts_with(&want) {
                            out.push(RunningGame {
                                pid: e.th32ProcessID,
                                image: img,
                            });
                        }
                    }
                    CloseHandle(h);
                }
            }
            ok = Process32NextW(snap, &mut e) != 0;
        }
        CloseHandle(snap);
    }
    out
}

/// Linux: game processes under Wine / Proton whose image lies inside `root`. Wine names a Windows process after its
/// Windows path (`/proc/<pid>/cmdline` argv[0] = `Z:\home\…\Ascension.exe` or `…\Atherion.exe`, `Z:` = `/`); a process whose argv[0]
/// names the game and whose working folder is `root` (the launcher starts it there) also counts.
/// UNVERIFIED on a real desktop (argv[0] / cwd under every runner).
#[cfg(target_os = "linux")]
pub fn running_in(root: &Path) -> Vec<RunningGame> {
    let root = std::fs::canonicalize(root).unwrap_or_else(|_| root.to_path_buf());
    let mut out = vec![];
    let Ok(rd) = std::fs::read_dir("/proc") else {
        return out;
    };
    for e in rd.flatten() {
        let Some(pid) = e.file_name().to_str().and_then(|n| n.parse::<u32>().ok()) else {
            continue;
        };
        let Ok(cmd) = std::fs::read(e.path().join("cmdline")) else {
            continue;
        };
        let arg0 =
            String::from_utf8_lossy(cmd.split(|b| *b == 0).next().unwrap_or_default()).to_string();
        if !is_game_image(&arg0) {
            continue;
        }
        let unix = wine_to_unix(&arg0);
        let in_root = unix.as_deref().is_some_and(|p| p.starts_with(&root))
            || std::fs::read_link(e.path().join("cwd")).is_ok_and(|c| c == root);
        if in_root {
            out.push(RunningGame { pid, image: arg0 });
        }
    }
    out
}

#[cfg(not(any(windows, target_os = "linux")))]
pub fn running_in(_root: &Path) -> Vec<RunningGame> {
    vec![]
}

/// argv[0] (a Windows or Unix path) ends in one of [`GAME_EXES`].
#[cfg_attr(not(target_os = "linux"), allow(dead_code))]
fn is_game_image(arg0: &str) -> bool {
    let name = arg0
        .rsplit(['\\', '/'])
        .next()
        .unwrap_or(arg0)
        .to_ascii_lowercase();
    GAME_EXES.contains(&name.as_str())
}

/// `Z:\a\b` (Wine's default mapping of `/`) or an absolute Unix path → the Unix path; other drives → None.
#[cfg_attr(not(target_os = "linux"), allow(dead_code))]
fn wine_to_unix(p: &str) -> Option<PathBuf> {
    if p.starts_with('/') {
        return Some(PathBuf::from(p));
    }
    let rest = p.strip_prefix("Z:").or_else(|| p.strip_prefix("z:"))?;
    Some(PathBuf::from(rest.replace('\\', "/")))
}

/// Whether the game started as `pid` is still running (the login-ticket scrubber's "alive" check). Windows: a game
/// process with that pid inside `root`. Elsewhere `pid` is the runner process (`wine`, `umu-run`, `proton`), which
/// lives as long as the game: alive = `/proc/<pid>` exists and is not a zombie.
pub fn game_alive(root: &Path, pid: u32) -> bool {
    #[cfg(windows)]
    {
        running_in(root).iter().any(|g| g.pid == pid)
    }
    #[cfg(not(windows))]
    {
        let _ = root;
        match std::fs::read_to_string(format!("/proc/{pid}/stat")) {
            // state is the first field after the ")" that closes the command name
            Ok(st) => st
                .rsplit_once(')')
                .and_then(|(_, r)| r.split_whitespace().next())
                .is_some_and(|state| state != "Z" && state != "X"),
            Err(_) => false,
        }
    }
}

/// Files in `<profile>\Errors\` (crash dumps / reports), newest first.
pub fn error_files(root: &Path) -> Vec<(PathBuf, SystemTime)> {
    let mut v: Vec<(PathBuf, SystemTime)> = std::fs::read_dir(root.join("Errors"))
        .map(|rd| {
            rd.flatten()
                .filter_map(|e| {
                    let m = e.metadata().ok()?;
                    m.is_file()
                        .then(|| (e.path(), m.modified().unwrap_or(SystemTime::UNIX_EPOCH)))
                })
                .collect()
        })
        .unwrap_or_default();
    v.sort_by_key(|a| std::cmp::Reverse(a.1));
    v
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct GameExit {
    pub pid: u32,
    pub exit_code: Option<i32>,
    pub run_secs: u64,
    pub new_error_files: Vec<String>,
    /// Non-zero exit or a new file in `Errors\`: offer "Export diagnostics".
    pub crashed: bool,
}

pub struct GameHandle {
    pub pid: u32,
    pub started: Instant,
    child: std::process::Child,
    root: PathBuf,
    errors_before: Vec<PathBuf>,
}

/// How the game executable is started: directly (Windows) or through a Wine runner (Linux, [`crate::wine`]).
#[derive(Debug, Clone, Copy, Default)]
pub enum Launcher<'a> {
    #[default]
    Direct,
    Wine(&'a crate::wine::Runner, &'a crate::wine::WineSettings),
}

/// Spawn `<root>\<exe>` (`Ascension.exe` or `Atherion.exe`) with cwd = root, `args`; detached, new process
/// group, no console, stdio closed, no shell, no elevation.
pub fn spawn(root: &Path, exe: GameExe, args: &[String]) -> Result<GameHandle> {
    spawn_with(root, exe, args, Launcher::Direct)
}

/// [`spawn`] through `how` (the Wine runner on Linux).
pub fn spawn_with(
    root: &Path,
    exe: GameExe,
    args: &[String],
    how: Launcher<'_>,
) -> Result<GameHandle> {
    let exe = root.join(exe.file_name());
    if !exe.is_file() {
        return Err(ClientError::new(
            "no_game",
            format!("{} is missing", exe.display()),
        ));
    }
    let running = running_in(root);
    if let Some(r) = running.first() {
        return Err(ClientError::new(
            "game_running",
            format!(
                "the game is already running from this profile (pid {})",
                r.pid
            ),
        ));
    }
    let wait = relaunch_wait(root, Instant::now());
    if !wait.is_zero() {
        std::thread::sleep(wait);
    }
    let errors_before = error_files(root).into_iter().map(|e| e.0).collect();
    let mut c = match how {
        Launcher::Direct => {
            let mut c = std::process::Command::new(&exe);
            c.args(args).current_dir(root);
            c
        }
        Launcher::Wine(r, ws) => {
            crate::wine::ensure_prefix(ws)?;
            crate::wine::command(r, ws, root, &exe, args)
        }
    };
    c.stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        // DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        c.creation_flags(0x0000_0008 | 0x0000_0200);
    }
    #[cfg(unix)]
    {
        use std::os::unix::process::CommandExt;
        // own process group: closing the launcher (or its terminal) does not take the game down
        c.process_group(0);
    }
    let program = PathBuf::from(c.get_program());
    let child = c
        .spawn()
        .map_err(|e| ClientError::new("launch_failed", format!("{}: {e}", program.display())))?;
    Ok(GameHandle {
        pid: child.id(),
        started: Instant::now(),
        child,
        root: root.to_path_buf(),
        errors_before,
    })
}

impl GameHandle {
    /// Block until the game exits (run this on a worker thread).
    pub fn wait(mut self) -> GameExit {
        let st = self.child.wait();
        note_exit(&self.root, Instant::now());
        let run_secs = self.started.elapsed().as_secs();
        // give the client's crash reporter a moment to write its file
        std::thread::sleep(Duration::from_millis(500));
        let new_error_files: Vec<String> = error_files(&self.root)
            .into_iter()
            .map(|e| e.0)
            .filter(|p| !self.errors_before.contains(p))
            .map(|p| p.display().to_string())
            .collect();
        let exit_code = st.ok().and_then(|s| s.code());
        GameExit {
            pid: self.pid,
            crashed: exit_code.is_none_or(|c| c != 0) || !new_error_files.is_empty(),
            exit_code,
            run_secs,
            new_error_files,
        }
    }
}

#[cfg(test)]
mod path_tests {
    use super::*;

    #[test]
    fn relaunch_waits_out_the_cooldown_per_profile() {
        let a = PathBuf::from("/profiles/relaunch-a");
        let b = PathBuf::from("/profiles/relaunch-b");
        let t0 = Instant::now();
        assert_eq!(relaunch_wait(&a, t0), Duration::ZERO);
        note_exit(&a, t0);
        assert_eq!(relaunch_wait(&a, t0), RELAUNCH_COOLDOWN);
        assert_eq!(
            relaunch_wait(&a, t0 + Duration::from_secs(2)),
            RELAUNCH_COOLDOWN - Duration::from_secs(2)
        );
        assert_eq!(
            relaunch_wait(&a, t0 + RELAUNCH_COOLDOWN + Duration::from_secs(1)),
            Duration::ZERO
        );
        assert_eq!(relaunch_wait(&b, t0), Duration::ZERO);
    }

    #[test]
    fn wine_image_names_and_paths() {
        assert!(is_game_image(
            r"Z:\home\bob\Games\Atherion\Standard\Ascension.exe"
        ));
        assert!(is_game_image("/home/bob/x/WOW.EXE"));
        assert!(!is_game_image(r"C:\windows\system32\explorer.exe"));
        assert_eq!(
            wine_to_unix(r"Z:\home\bob\Ascension.exe"),
            Some(PathBuf::from("/home/bob/Ascension.exe"))
        );
        assert_eq!(wine_to_unix(r"C:\Games\Ascension.exe"), None);
    }

    /// D-042: the running-game check recognises the 64-bit Atherion.exe as well as Ascension.exe (any case).
    #[test]
    fn both_game_exes_count_as_the_game() {
        for img in [
            r"Z:\home\bob\Games\Atherion\Standard\Atherion.exe",
            r"E:\Games\Atherion\Standard\ATHERION.EXE",
            "/home/bob/Games/Atherion/Standard/atherion.exe",
            r"Z:\home\bob\Ascension.exe",
        ] {
            assert!(is_game_image(img), "{img}");
        }
        for g in GameExe::ALL {
            assert!(
                GAME_EXES.contains(&g.file_name().to_ascii_lowercase().as_str()),
                "{g} missing from GAME_EXES"
            );
        }
        assert!(!is_game_image("/home/bob/AtherionLauncher.exe"));
        assert!(!is_game_image(r"C:\x\Atherion.exe.bak"));
    }

    fn write_state(root: &Path, body: &str) {
        let meta = bb_update::state::Meta::new(root);
        std::fs::create_dir_all(&meta.dir).unwrap();
        std::fs::write(meta.state(), body).unwrap();
    }

    fn state_json(game_exe: Option<&str>) -> String {
        let g = game_exe
            .map(|g| format!(r#","gameExe":"{g}""#))
            .unwrap_or_default();
        format!(
            r#"{{"schema":1,"channel":"test","version":"1.0.0","sequence":1,"profile":"pristine","updatedAt":"2026-11-30T00:00:00Z","files":{{}}{g}}}"#
        )
    }

    /// D-042 exe selection: per-profile override > installed release's `gameExe` > Ascension.exe.
    #[test]
    fn game_exe_selection_order() {
        let t = tempfile::tempdir().unwrap();
        let root = t.path();
        // no state.json: the default, unless overridden
        assert_eq!(resolve_game_exe(root, None), GameExe::Ascension);
        assert_eq!(
            resolve_game_exe(root, Some(GameExe::Atherion)),
            GameExe::Atherion
        );
        // a state written before the field (every install today): Ascension.exe
        write_state(root, &state_json(None));
        assert_eq!(resolve_game_exe(root, None), GameExe::Ascension);
        // the release on the channel says Atherion.exe
        write_state(root, &state_json(Some("Atherion.exe")));
        assert_eq!(resolve_game_exe(root, None), GameExe::Atherion);
        // the per-profile override wins in both directions
        assert_eq!(
            resolve_game_exe(root, Some(GameExe::Ascension)),
            GameExe::Ascension
        );
        write_state(root, &state_json(Some("Ascension.exe")));
        assert_eq!(
            resolve_game_exe(root, Some(GameExe::Atherion)),
            GameExe::Atherion
        );
        // an unreadable / unknown state falls back to the default instead of failing here
        write_state(root, &state_json(Some("Evil.exe")));
        assert_eq!(resolve_game_exe(root, None), GameExe::Ascension);
        write_state(root, "{not json");
        assert_eq!(resolve_game_exe(root, None), GameExe::Ascension);
    }

    /// The Wine path end to end with a stand-in runner script: argv (pre-args, the exe, game args), cwd = profile,
    /// the prefix created and passed, WINEDEBUG set, the exit code forwarded.
    #[cfg(unix)]
    #[test]
    fn spawn_through_a_runner_script() {
        use std::os::unix::fs::PermissionsExt;
        let t = tempfile::tempdir().unwrap();
        let root = t.path().join("profile");
        std::fs::create_dir_all(&root).unwrap();
        std::fs::write(root.join("Ascension.exe"), b"MZ").unwrap();
        let script = t.path().join("fake-wine");
        std::fs::write(
            &script,
            "#!/bin/sh\nprintf '%s\\n' \"$@\" > \"$WINEPREFIX/argv\"\npwd > \"$WINEPREFIX/cwd\"\necho \"$WINEDEBUG\" > \"$WINEPREFIX/dbg\"\nexit 3\n",
        )
        .unwrap();
        std::fs::set_permissions(&script, std::fs::Permissions::from_mode(0o755)).unwrap();
        let r = crate::wine::Runner {
            kind: crate::wine::RunnerKind::Custom,
            program: script,
            pre_args: vec!["--pre".into()],
            steam_root: None,
        };
        let ws = crate::wine::WineSettings {
            runner: "custom".into(),
            command: String::new(),
            prefix: t.path().join("prefix"),
            dxvk_hud_off: true,
        };
        let h = spawn_with(
            &root,
            GameExe::Ascension,
            &["-hd".into(), "0".into()],
            Launcher::Wine(&r, &ws),
        )
        .unwrap();
        let exit = h.wait();
        assert_eq!(exit.exit_code, Some(3));
        assert!(exit.crashed, "non-zero exit counts as a crash");
        let argv = std::fs::read_to_string(ws.prefix.join("argv")).unwrap();
        let exe = root.join("Ascension.exe").display().to_string();
        assert_eq!(argv, format!("--pre\n{exe}\n-hd\n0\n"));
        let cwd = std::fs::read_to_string(ws.prefix.join("cwd")).unwrap();
        assert_eq!(
            std::fs::canonicalize(cwd.trim()).unwrap(),
            std::fs::canonicalize(&root).unwrap()
        );
        let dbg = std::fs::read_to_string(ws.prefix.join("dbg")).unwrap();
        if std::env::var_os("WINEDEBUG").is_none() {
            assert_eq!(dbg.trim(), "-all");
        }
    }

    #[cfg(target_os = "linux")]
    #[test]
    fn own_pid_is_alive_and_a_bogus_one_is_not() {
        assert!(game_alive(Path::new("/"), std::process::id()));
        assert!(!game_alive(Path::new("/"), u32::MAX - 1));
    }
}

#[cfg(all(test, windows))]
mod tests {
    use super::*;

    #[test]
    fn spawn_watch_and_double_launch_refusal() {
        // A copy of a harmless system exe named Ascension.exe stands in for the game.
        let t = tempfile::tempdir().unwrap();
        let root = t.path().join("profile");
        std::fs::create_dir_all(&root).unwrap();
        let windir = std::env::var("WINDIR").unwrap_or_else(|_| "C:\\Windows".into());
        std::fs::copy(
            Path::new(&windir).join("System32").join("PING.EXE"),
            root.join("Ascension.exe"),
        )
        .unwrap();
        let h = spawn(
            &root,
            GameExe::Ascension,
            &["-n".into(), "4".into(), "127.0.0.1".into()],
        )
        .unwrap();
        std::thread::sleep(Duration::from_millis(300));
        let running = running_in(&root);
        assert_eq!(running.len(), 1, "{running:?}");
        assert_eq!(running[0].pid, h.pid);
        let e = spawn(&root, GameExe::Ascension, &[])
            .err()
            .expect("second launch refused");
        assert_eq!(e.code, "game_running");
        let other = t.path().join("other");
        assert!(
            running_in(&other).is_empty(),
            "other folders are not matched"
        );
        let pid = h.pid;
        let exit = std::thread::spawn(move || h.wait()).join().unwrap();
        assert_eq!(exit.pid, pid);
        assert!(exit.exit_code.is_some());
        assert!(running_in(&root).is_empty());
    }

    /// D-042: Atherion.exe is spawned from the profile, seen by the running check, and blocks a second launch of
    /// either exe; selecting it when only Ascension.exe exists is `no_game`.
    #[test]
    fn atherion_exe_spawn_and_running_check() {
        let t = tempfile::tempdir().unwrap();
        let root = t.path().join("profile");
        std::fs::create_dir_all(&root).unwrap();
        let windir = std::env::var("WINDIR").unwrap_or_else(|_| r"C:\Windows".into());
        let ping = Path::new(&windir).join("System32").join("PING.EXE");
        std::fs::copy(&ping, root.join("Ascension.exe")).unwrap();
        let e = spawn(&root, GameExe::Atherion, &[])
            .err()
            .expect("Atherion.exe is missing");
        assert_eq!(e.code, "no_game");
        std::fs::copy(&ping, root.join("Atherion.exe")).unwrap();
        let h = spawn(
            &root,
            GameExe::Atherion,
            &["-n".into(), "4".into(), "127.0.0.1".into()],
        )
        .unwrap();
        std::thread::sleep(Duration::from_millis(300));
        let running = running_in(&root);
        assert_eq!(running.len(), 1, "{running:?}");
        assert_eq!(running[0].pid, h.pid);
        assert!(
            running[0]
                .image
                .to_ascii_lowercase()
                .ends_with("atherion.exe"),
            "{running:?}"
        );
        for g in GameExe::ALL {
            let e = spawn(&root, g, &[]).err().expect("second launch refused");
            assert_eq!(e.code, "game_running", "{g}");
        }
        let exit = std::thread::spawn(move || h.wait()).join().unwrap();
        assert!(exit.exit_code.is_some());
        assert!(running_in(&root).is_empty());
    }

    /// QoL "crash detection" (audit L8): exit code != 0, or exit 0 with a new file in `Errors\`, is a crash;
    /// a clean exit with only old error files is not.
    #[test]
    fn crash_rule_exit_code_or_new_error_file() {
        let t = tempfile::tempdir().unwrap();
        let root = t.path().join("profile");
        std::fs::create_dir_all(root.join("Errors")).unwrap();
        std::fs::write(root.join("Errors").join("old.txt"), "earlier crash").unwrap();
        let windir = std::env::var("WINDIR").unwrap_or_else(|_| r"C:\Windows".into());
        std::fs::copy(
            Path::new(&windir).join("System32").join("PING.EXE"),
            root.join("Ascension.exe"),
        )
        .unwrap();
        // clean exit, only the old error file: not a crash
        let ok = spawn(
            &root,
            GameExe::Ascension,
            &["-n".into(), "1".into(), "127.0.0.1".into()],
        )
        .unwrap()
        .wait();
        assert_eq!(ok.exit_code, Some(0));
        assert!(!ok.crashed && ok.new_error_files.is_empty(), "{ok:?}");
        // non-zero exit (PING with an unknown option): crash
        let bad = spawn(&root, GameExe::Ascension, &["-badoption".into()])
            .unwrap()
            .wait();
        assert_ne!(bad.exit_code, Some(0));
        assert!(bad.crashed, "{bad:?}");
        // exit 0 but the client's crash reporter wrote a new file: crash, and the file is named
        let h = spawn(
            &root,
            GameExe::Ascension,
            &["-n".into(), "2".into(), "127.0.0.1".into()],
        )
        .unwrap();
        std::fs::write(root.join("Errors").join("new.txt"), "crash dump").unwrap();
        let e = h.wait();
        assert_eq!(e.exit_code, Some(0));
        assert!(e.crashed, "{e:?}");
        assert_eq!(e.new_error_files.len(), 1);
        assert!(e.new_error_files[0].ends_with("new.txt"));
    }
}
