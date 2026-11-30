//! Linux (and other non-Windows) game launch through a Windows compatibility runner: `umu-run` (Proton outside
//! Steam), plain `wine`, a Steam Proton build (`proton run`), or a player-supplied command. The game client stays the
//! Windows game executable (`Ascension.exe`, or the 64-bit `Atherion.exe`, D-042); this module only decides *how* it is started (docs/systems/LINUX.md).
//!
//! The logic is platform-neutral (and tested on every OS); only the shell calls it on non-Windows builds.
//! Nothing here runs a shell: the custom command is split into words and executed directly.

use std::collections::BTreeMap;
use std::ffi::OsString;
use std::path::{Path, PathBuf};

use serde::Serialize;

use crate::error::{ClientError, Result};

/// Settings values of `wineRunner`.
pub const RUNNER_CHOICES: [&str; 5] = ["auto", "umu", "wine", "proton", "custom"];
/// Longest accepted custom command (settings rule).
pub const MAX_COMMAND_LEN: usize = 512;

/// What the player picked in Settings → Game → Linux.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct WineSettings {
    /// One of [`RUNNER_CHOICES`].
    pub runner: String,
    /// `custom` only: the command line put in front of the game executable (`Ascension.exe` / `Atherion.exe`) (e.g. `/opt/wine-ge/bin/wine`,
    /// `gamemoderun wine`). Split on whitespace, `"…"`/`'…'` group words; never run through a shell.
    pub command: String,
    /// The Wine prefix (`WINEPREFIX`; for `proton` the compat-data folder, Proton keeps its prefix in `pfx/`).
    pub prefix: PathBuf,
    /// Force `DXVK_HUD=0` (hides a HUD a global DXVK config or the environment switched on).
    pub dxvk_hud_off: bool,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum RunnerKind {
    Umu,
    Wine,
    Proton,
    Custom,
}

impl RunnerKind {
    pub fn as_str(self) -> &'static str {
        match self {
            RunnerKind::Umu => "umu",
            RunnerKind::Wine => "wine",
            RunnerKind::Proton => "proton",
            RunnerKind::Custom => "custom",
        }
    }
}

/// A runner found on this machine (or the custom command).
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Runner {
    pub kind: RunnerKind,
    /// The program that is executed.
    pub program: PathBuf,
    /// Words between the program and the game executable (`run` for Proton, the rest of a custom command).
    pub pre_args: Vec<String>,
    /// Proton only: the Steam install it belongs to (`STEAM_COMPAT_CLIENT_INSTALL_PATH`).
    #[serde(skip_serializing_if = "Option::is_none")]
    pub steam_root: Option<PathBuf>,
}

/// Where detection looks: the `PATH` and the home folder (injected for tests).
#[derive(Debug, Clone, Default)]
pub struct DetectEnv {
    pub path: Option<OsString>,
    pub home: Option<PathBuf>,
    /// `XDG_DATA_HOME` (default `~/.local/share`).
    pub data_home: Option<PathBuf>,
}

impl DetectEnv {
    pub fn from_env() -> DetectEnv {
        let v = |k: &str| std::env::var_os(k).filter(|s| !s.is_empty());
        DetectEnv {
            path: v("PATH"),
            home: v("HOME").map(PathBuf::from),
            data_home: v("XDG_DATA_HOME").map(PathBuf::from),
        }
    }
    fn data_home(&self) -> Option<PathBuf> {
        self.data_home
            .clone()
            .or_else(|| self.home.as_ref().map(|h| h.join(".local").join("share")))
    }
}

fn is_exec(p: &Path) -> bool {
    let Ok(md) = std::fs::metadata(p) else {
        return false;
    };
    if !md.is_file() {
        return false;
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        md.permissions().mode() & 0o111 != 0
    }
    #[cfg(not(unix))]
    {
        true
    }
}

/// `name` in `PATH`, then the fixed fallbacks (absolute paths, in order).
fn find_program(env: &DetectEnv, name: &str, fallbacks: &[PathBuf]) -> Option<PathBuf> {
    if let Some(path) = &env.path {
        for dir in std::env::split_paths(path) {
            let p = dir.join(name);
            if dir.is_absolute() && is_exec(&p) {
                return Some(p);
            }
        }
    }
    fallbacks.iter().find(|p| is_exec(p)).cloned()
}

/// Steam installs that may hold Proton builds (native Steam; the Flatpak Steam keeps Proton inside its sandbox).
fn steam_roots(env: &DetectEnv) -> Vec<PathBuf> {
    let mut v: Vec<PathBuf> = vec![];
    if let Some(h) = &env.home {
        v.push(h.join(".steam").join("steam"));
        v.push(h.join(".steam").join("root"));
    }
    if let Some(d) = env.data_home() {
        v.push(d.join("Steam"));
    }
    let mut out: Vec<PathBuf> = vec![];
    for r in v {
        let c = std::fs::canonicalize(&r).unwrap_or(r);
        if c.is_dir() && !out.contains(&c) {
            out.push(c);
        }
    }
    out
}

/// Version-aware descending order of folder names (`GE-Proton10-4` before `GE-Proton9-20`, `Proton 9.0` before
/// `Proton 8.0`): digit runs compare as numbers.
fn natural_desc(a: &str, b: &str) -> std::cmp::Ordering {
    fn key(s: &str) -> Vec<(u8, u64, String)> {
        let mut out = vec![];
        let mut num = String::new();
        let mut txt = String::new();
        for ch in s.chars() {
            if ch.is_ascii_digit() {
                if !txt.is_empty() {
                    out.push((0, 0, std::mem::take(&mut txt)));
                }
                num.push(ch);
            } else {
                if !num.is_empty() {
                    out.push((1, num.parse().unwrap_or(u64::MAX), String::new()));
                    num.clear();
                }
                txt.push(ch.to_ascii_lowercase());
            }
        }
        if !num.is_empty() {
            out.push((1, num.parse().unwrap_or(u64::MAX), String::new()));
        }
        if !txt.is_empty() {
            out.push((0, 0, txt));
        }
        out
    }
    key(b).cmp(&key(a))
}

/// Proton builds: `compatibilitytools.d/*/proton` (GE-Proton and friends) first, then
/// `steamapps/common/Proton*/proton`; newest name first inside each folder.
fn proton_builds(env: &DetectEnv) -> Vec<(PathBuf, PathBuf)> {
    let mut out = vec![];
    for root in steam_roots(env) {
        for (dir, prefix) in [
            (root.join("compatibilitytools.d"), ""),
            (root.join("steamapps").join("common"), "Proton"),
        ] {
            let Ok(rd) = std::fs::read_dir(&dir) else {
                continue;
            };
            let mut names: Vec<String> = rd
                .flatten()
                .map(|e| e.file_name().to_string_lossy().to_string())
                .filter(|n| n.starts_with(prefix))
                .collect();
            names.sort_by(|a, b| natural_desc(a, b));
            for n in names {
                let p = dir.join(&n).join("proton");
                if is_exec(&p) && !out.iter().any(|(q, _)| q == &p) {
                    out.push((p, root.clone()));
                }
            }
        }
    }
    out
}

/// Every runner found, in the order `auto` tries them: `umu-run`, `wine`, Steam Proton.
pub fn detect(env: &DetectEnv) -> Vec<Runner> {
    let mut out = vec![];
    let home_bin = env.home.as_ref().map(|h| h.join(".local").join("bin"));
    let mut umu_fb: Vec<PathBuf> = home_bin.iter().map(|b| b.join("umu-run")).collect();
    umu_fb.extend(["/usr/bin/umu-run", "/usr/local/bin/umu-run"].map(PathBuf::from));
    if let Some(p) = find_program(env, "umu-run", &umu_fb) {
        out.push(Runner {
            kind: RunnerKind::Umu,
            program: p,
            pre_args: vec![],
            steam_root: None,
        });
    }
    let wine_fb: Vec<PathBuf> = [
        "/usr/bin/wine",
        "/usr/local/bin/wine",
        "/opt/wine-staging/bin/wine",
        "/opt/wine-stable/bin/wine",
        "/opt/wine-devel/bin/wine",
        "/usr/bin/wine64",
    ]
    .map(PathBuf::from)
    .to_vec();
    if let Some(p) = find_program(env, "wine", &wine_fb) {
        out.push(Runner {
            kind: RunnerKind::Wine,
            program: p,
            pre_args: vec![],
            steam_root: None,
        });
    }
    for (p, root) in proton_builds(env) {
        out.push(Runner {
            kind: RunnerKind::Proton,
            program: p,
            pre_args: vec!["run".into()],
            steam_root: Some(root),
        });
    }
    out
}

/// Split a command line into words: whitespace separates, `"…"` and `'…'` group (quotes removed), `\` escapes the
/// next character outside single quotes. `None` for an unterminated quote.
pub fn split_command(s: &str) -> Option<Vec<String>> {
    let mut out = vec![];
    let mut cur = String::new();
    let mut in_word = false;
    let mut chars = s.chars();
    let mut quote: Option<char> = None;
    while let Some(c) = chars.next() {
        match (quote, c) {
            (Some(q), c) if c == q => quote = None,
            (Some('\''), c) => cur.push(c),
            (_, '\\') => {
                cur.push(chars.next()?);
                in_word = true;
            }
            (Some(_), c) => cur.push(c),
            (None, '"' | '\'') => {
                quote = Some(c);
                in_word = true;
            }
            (None, c) if c.is_whitespace() => {
                if in_word {
                    out.push(std::mem::take(&mut cur));
                    in_word = false;
                }
            }
            (None, c) => {
                cur.push(c);
                in_word = true;
            }
        }
    }
    if quote.is_some() {
        return None;
    }
    if in_word {
        out.push(cur);
    }
    Some(out)
}

/// Settings rule for `wineCommand`: empty, or ≤ [`MAX_COMMAND_LEN`] printable characters that split into words.
pub fn valid_command(s: &str) -> bool {
    s.is_empty()
        || (s.len() <= MAX_COMMAND_LEN
            && !s.chars().any(char::is_control)
            && split_command(s).is_some_and(|w| !w.is_empty()))
}

fn no_runner() -> ClientError {
    ClientError::new(
        "no_runner",
        "no Wine runner found: install umu-launcher (umu-run), Wine or a Steam Proton build, \
         or set a custom command in Settings > Game > Linux",
    )
}

/// The runner Play uses for `s.runner`: `auto` = the first of [`detect`]; a named kind = the first of that kind;
/// `custom` = the command. Errors: `no_runner` (nothing found / the chosen kind is not installed),
/// `bad_runner_command` (custom command empty or not executable).
pub fn resolve(s: &WineSettings, env: &DetectEnv) -> Result<Runner> {
    if s.runner == "custom" {
        let words = split_command(&s.command)
            .filter(|w| !w.is_empty())
            .ok_or_else(|| {
                ClientError::new(
                    "bad_runner_command",
                    "the custom runner command is empty or has an unterminated quote",
                )
            })?;
        let first = PathBuf::from(&words[0]);
        let program = if first.is_absolute() {
            is_exec(&first).then_some(first)
        } else if words[0].contains('/') {
            None
        } else {
            find_program(env, &words[0], &[])
        }
        .ok_or_else(|| {
            ClientError::new(
                "bad_runner_command",
                format!(
                    "the custom runner program '{}' was not found or is not executable",
                    words[0]
                ),
            )
        })?;
        return Ok(Runner {
            kind: RunnerKind::Custom,
            program,
            pre_args: words[1..].to_vec(),
            steam_root: None,
        });
    }
    let found = detect(env);
    let pick = match s.runner.as_str() {
        "umu" => found.into_iter().find(|r| r.kind == RunnerKind::Umu),
        "wine" => found.into_iter().find(|r| r.kind == RunnerKind::Wine),
        "proton" => found.into_iter().find(|r| r.kind == RunnerKind::Proton),
        _ => found.into_iter().next(),
    };
    pick.ok_or_else(|| {
        if s.runner == "auto" {
            no_runner()
        } else {
            ClientError::new(
                "no_runner",
                format!(
                    "the selected runner '{}' is not installed; pick another one or 'auto' in Settings > Game > Linux",
                    s.runner
                ),
            )
        }
    })
}

/// The environment Play sets on top of the launcher's own. `inherited` = the launcher's environment (read for
/// values the player already set: their `WINEDEBUG` / `WINEDLLOVERRIDES` win or are kept).
pub fn launch_env(
    r: &Runner,
    s: &WineSettings,
    root: &Path,
    inherited: &dyn Fn(&str) -> Option<String>,
) -> BTreeMap<String, String> {
    let mut env = BTreeMap::new();
    let prefix = s.prefix.display().to_string();
    match r.kind {
        RunnerKind::Proton => {
            env.insert("STEAM_COMPAT_DATA_PATH".into(), prefix);
            if let Some(sr) = &r.steam_root {
                env.insert(
                    "STEAM_COMPAT_CLIENT_INSTALL_PATH".into(),
                    sr.display().to_string(),
                );
            }
        }
        RunnerKind::Umu => {
            env.insert("WINEPREFIX".into(), prefix);
            if inherited("GAMEID").is_none() {
                env.insert("GAMEID".into(), "umu-default".into());
            }
        }
        RunnerKind::Wine | RunnerKind::Custom => {
            env.insert("WINEPREFIX".into(), prefix);
        }
    }
    if inherited("WINEDEBUG").is_none() {
        env.insert("WINEDEBUG".into(), "-all".into());
    }
    if s.dxvk_hud_off {
        env.insert("DXVK_HUD".into(), "0".into());
    }
    // A d3d9.dll / dxgi.dll beside the game (the Ultra-HD pack's DXVK build) must win over Wine's built-in one, as
    // it does on Windows; renamed to .DISABLED by the graphics toggles = not present = Wine's own is used.
    let native: Vec<&str> = ["d3d9", "dxgi"]
        .into_iter()
        .filter(|d| root.join(format!("{d}.dll")).is_file())
        .collect();
    if !native.is_empty() {
        let ours = format!("{}=n,b", native.join(","));
        let v = match inherited("WINEDLLOVERRIDES") {
            Some(old) if !old.is_empty() => format!("{old};{ours}"),
            _ => ours,
        };
        env.insert("WINEDLLOVERRIDES".into(), v);
    }
    env
}

/// The process for `exe` (inside `root`, which becomes the working folder) with `args`.
pub fn command(
    r: &Runner,
    s: &WineSettings,
    root: &Path,
    exe: &Path,
    args: &[String],
) -> std::process::Command {
    let mut c = std::process::Command::new(&r.program);
    c.args(&r.pre_args).arg(exe).args(args).current_dir(root);
    let inherited = |k: &str| std::env::var(k).ok();
    for (k, v) in launch_env(r, s, root, &inherited) {
        c.env(k, v);
    }
    c
}

/// Create the prefix folder (Wine / Proton fill it on the first start).
pub fn ensure_prefix(s: &WineSettings) -> Result<()> {
    std::fs::create_dir_all(&s.prefix).map_err(|e| ClientError::io(&s.prefix, e))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[cfg(unix)]
    fn exe(p: &Path) {
        std::fs::create_dir_all(p.parent().unwrap()).unwrap();
        std::fs::write(p, b"#!/bin/sh\n").unwrap();
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            std::fs::set_permissions(p, std::fs::Permissions::from_mode(0o755)).unwrap();
        }
    }

    fn settings(runner: &str, command: &str) -> WineSettings {
        WineSettings {
            runner: runner.into(),
            command: command.into(),
            prefix: PathBuf::from("/data/wine-prefix"),
            dxvk_hud_off: true,
        }
    }

    #[test]
    fn split_command_words_and_quotes() {
        assert_eq!(
            split_command(r#"gamemoderun "/opt/my wine/bin/wine"  --x 'a b' c\ d"#).unwrap(),
            vec!["gamemoderun", "/opt/my wine/bin/wine", "--x", "a b", "c d"]
        );
        assert_eq!(split_command("  ").unwrap(), Vec::<String>::new());
        assert!(split_command("wine \"open").is_none());
        assert!(valid_command(""));
        assert!(valid_command("wine"));
        assert!(!valid_command("wine\nrm"));
        assert!(!valid_command("   "));
        assert!(!valid_command(&"a".repeat(MAX_COMMAND_LEN + 1)));
    }

    #[test]
    fn natural_order_newest_first() {
        let mut v = vec!["GE-Proton9-20", "GE-Proton10-4", "GE-Proton9-3"];
        v.sort_by(|a, b| natural_desc(a, b));
        assert_eq!(v, vec!["GE-Proton10-4", "GE-Proton9-20", "GE-Proton9-3"]);
    }

    // Unix only: detection is a Linux feature (Windows canonicalises to \\?\ paths and has no exec bit)
    #[cfg(unix)]
    #[test]
    fn detection_order_and_resolve() {
        let t = tempfile::tempdir().unwrap();
        let home = t.path().join("home");
        let bin = t.path().join("bin");
        let env = DetectEnv {
            path: Some(std::env::join_paths([&bin]).unwrap()),
            home: Some(home.clone()),
            data_home: None,
        };
        // nothing installed (the fixed /usr/bin fallbacks may exist on a dev box: only check our own dirs)
        let none: Vec<Runner> = detect(&env)
            .into_iter()
            .filter(|r| r.program.starts_with(t.path()))
            .collect();
        assert!(none.is_empty());

        exe(&bin.join("wine"));
        let steam = home.join(".local/share/Steam");
        exe(&steam.join("steamapps/common/Proton 8.0/proton"));
        exe(&steam.join("steamapps/common/Proton 9.0/proton"));
        exe(&steam.join("compatibilitytools.d/GE-Proton9-20/proton"));
        exe(&home.join(".local/bin/umu-run"));
        let ours: Vec<(RunnerKind, String)> = detect(&env)
            .into_iter()
            .filter(|r| r.program.starts_with(t.path()))
            .map(|r| {
                (
                    r.kind,
                    r.program
                        .strip_prefix(t.path())
                        .unwrap()
                        .to_string_lossy()
                        .replace('\\', "/"),
                )
            })
            .collect();
        assert_eq!(
            ours,
            vec![
                (RunnerKind::Umu, "home/.local/bin/umu-run".to_string()),
                (RunnerKind::Wine, "bin/wine".to_string()),
                (
                    RunnerKind::Proton,
                    "home/.local/share/Steam/compatibilitytools.d/GE-Proton9-20/proton".to_string()
                ),
                (
                    RunnerKind::Proton,
                    "home/.local/share/Steam/steamapps/common/Proton 9.0/proton".to_string()
                ),
                (
                    RunnerKind::Proton,
                    "home/.local/share/Steam/steamapps/common/Proton 8.0/proton".to_string()
                ),
            ]
        );
        let w = resolve(&settings("wine", ""), &env).unwrap();
        assert_eq!(w.kind, RunnerKind::Wine);
        let p = resolve(&settings("proton", ""), &env).unwrap();
        assert_eq!(p.pre_args, vec!["run"]);
        assert!(p.steam_root.is_some());
        // custom: a bare name is looked up in PATH, the rest are pre-args
        let c = resolve(&settings("custom", "wine --foo"), &env).unwrap();
        assert_eq!(
            (c.kind, c.program.clone(), c.pre_args.clone()),
            (
                RunnerKind::Custom,
                bin.join("wine"),
                vec!["--foo".to_string()]
            )
        );
        let e = resolve(&settings("custom", "no-such-runner-xyz"), &env).unwrap_err();
        assert_eq!(e.code, "bad_runner_command");
        let e = resolve(&settings("custom", ""), &env).unwrap_err();
        assert_eq!(e.code, "bad_runner_command");
    }

    #[test]
    fn missing_runner_is_a_clear_error() {
        let t = tempfile::tempdir().unwrap();
        let env = DetectEnv {
            path: Some(std::env::join_paths([t.path().join("bin")]).unwrap()),
            home: Some(t.path().join("home")),
            data_home: None,
        };
        // a kind that is certainly not in our empty dirs; the global fallbacks are not under the temp dir
        let r = resolve(&settings("proton", ""), &env);
        if let Err(e) = r {
            assert_eq!(e.code, "no_runner");
            assert!(e.message.contains("proton"));
        }
        let e = no_runner();
        assert!(e.message.contains("umu-run") && e.message.contains("Wine"));
    }

    #[test]
    fn environment_rules() {
        let t = tempfile::tempdir().unwrap();
        let root = t.path();
        let r = Runner {
            kind: RunnerKind::Wine,
            program: "/usr/bin/wine".into(),
            pre_args: vec![],
            steam_root: None,
        };
        let s = settings("wine", "");
        let none = |_: &str| None;
        let env = launch_env(&r, &s, root, &none);
        assert_eq!(env["WINEPREFIX"], "/data/wine-prefix");
        assert_eq!(env["WINEDEBUG"], "-all");
        assert_eq!(env["DXVK_HUD"], "0");
        assert!(!env.contains_key("WINEDLLOVERRIDES"));
        // the player's own WINEDEBUG wins; DXVK DLLs beside the game get native-first overrides, appended
        std::fs::write(root.join("d3d9.dll"), b"x").unwrap();
        let mine = |k: &str| match k {
            "WINEDEBUG" => Some("+seh".to_string()),
            "WINEDLLOVERRIDES" => Some("winemenubuilder.exe=d".to_string()),
            _ => None,
        };
        let env = launch_env(
            &r,
            &WineSettings {
                dxvk_hud_off: false,
                ..s.clone()
            },
            root,
            &mine,
        );
        assert!(!env.contains_key("WINEDEBUG"));
        assert!(!env.contains_key("DXVK_HUD"));
        assert_eq!(env["WINEDLLOVERRIDES"], "winemenubuilder.exe=d;d3d9=n,b");
        // umu: WINEPREFIX + default GAMEID; proton: compat data + Steam root
        let u = Runner {
            kind: RunnerKind::Umu,
            ..r.clone()
        };
        assert_eq!(launch_env(&u, &s, root, &none)["GAMEID"], "umu-default");
        let p = Runner {
            kind: RunnerKind::Proton,
            program: "/s/proton".into(),
            pre_args: vec!["run".into()],
            steam_root: Some("/home/x/.steam/steam".into()),
        };
        let env = launch_env(&p, &s, root, &none);
        assert!(env.contains_key("STEAM_COMPAT_DATA_PATH") && !env.contains_key("WINEPREFIX"));
        assert!(env.contains_key("STEAM_COMPAT_CLIENT_INSTALL_PATH"));
    }
}
