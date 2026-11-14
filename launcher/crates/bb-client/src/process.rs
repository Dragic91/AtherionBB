//! Game process: double-launch refusal (ToolHelp snapshot + image path inside the profile, not
//! `tasklist`), detached spawn (§2.6 step 7) and an event-driven exit watch (step 8: a blocking
//! wait on the process handle in a worker thread, no polling) with crash detection.

use std::path::{Path, PathBuf};
use std::time::{Duration, Instant, SystemTime};

use serde::Serialize;

use crate::error::{ClientError, Result};

pub const GAME_EXES: [&str; 2] = ["ascension.exe", "wow.exe"];

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct RunningGame {
    pub pid: u32,
    pub image: String,
}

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

#[cfg(not(windows))]
pub fn running_in(_root: &Path) -> Vec<RunningGame> {
    vec![]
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

/// Spawn `<root>\Ascension.exe` with cwd = root, `args`; detached, new process group, no
/// console, stdio closed, no shell, no elevation.
pub fn spawn(root: &Path, args: &[String]) -> Result<GameHandle> {
    let exe = root.join("Ascension.exe");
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
    let errors_before = error_files(root).into_iter().map(|e| e.0).collect();
    let mut c = std::process::Command::new(&exe);
    c.args(args)
        .current_dir(root)
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        // DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        c.creation_flags(0x0000_0008 | 0x0000_0200);
    }
    let child = c
        .spawn()
        .map_err(|e| ClientError::new("launch_failed", format!("{}: {e}", exe.display())))?;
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
        let h = spawn(&root, &["-n".into(), "4".into(), "127.0.0.1".into()]).unwrap();
        std::thread::sleep(Duration::from_millis(300));
        let running = running_in(&root);
        assert_eq!(running.len(), 1, "{running:?}");
        assert_eq!(running[0].pid, h.pid);
        let e = spawn(&root, &[]).err().expect("second launch refused");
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
        let ok = spawn(&root, &["-n".into(), "1".into(), "127.0.0.1".into()])
            .unwrap()
            .wait();
        assert_eq!(ok.exit_code, Some(0));
        assert!(!ok.crashed && ok.new_error_files.is_empty(), "{ok:?}");
        // non-zero exit (PING with an unknown option): crash
        let bad = spawn(&root, &["-badoption".into()]).unwrap().wait();
        assert_ne!(bad.exit_code, Some(0));
        assert!(bad.crashed, "{bad:?}");
        // exit 0 but the client's crash reporter wrote a new file: crash, and the file is named
        let h = spawn(&root, &["-n".into(), "2".into(), "127.0.0.1".into()]).unwrap();
        std::fs::write(root.join("Errors").join("new.txt"), "crash dump").unwrap();
        let e = h.wait();
        assert_eq!(e.exit_code, Some(0));
        assert!(e.crashed, "{e:?}");
        assert_eq!(e.new_error_files.len(), 1);
        assert!(e.new_error_files[0].ends_with("new.txt"));
    }
}
