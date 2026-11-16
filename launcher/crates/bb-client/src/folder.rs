//! Folder validation for profiles and adoption sources (§2.2 step 4, CoA §2.6 parity, stricter).

use std::path::{Component, Path, PathBuf};

use serde::Serialize;

/// Marker written by `client/scripts/01-snapshot-client.ps1` into the baseline snapshot: the
/// launcher may read (seed from) such a folder but never manage it in place.
pub const BASELINE_MARKER: &str = ".bronzebeard-baseline";
/// Longest allowed profile path (leaves room for 220-char relative paths, §2.2).
pub const MAX_PATH_LEN: usize = 120;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "kebab-case")]
pub enum Purpose {
    /// New profile folder (adopt target or full install): empty, missing, or an existing profile.
    NewProfile,
    /// Make an existing client folder the profile (writes into it).
    ManageInPlace,
    /// Read-only seed source for adoption.
    AdoptSource,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "kebab-case")]
pub enum Contents {
    Missing,
    Empty,
    /// Has `Ascension.exe`.
    Client,
    /// Has `.bronzebeard\` (one of our profiles).
    Profile,
    Other,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Problem {
    pub code: &'static str,
    pub message: String,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct FolderReport {
    pub path: String,
    pub purpose: Purpose,
    pub ok: bool,
    pub problems: Vec<Problem>,
    pub contents: Contents,
    pub has_coa_metadata: bool,
    pub baseline: bool,
    /// Write/rename/delete probe passed (not run for `AdoptSource`).
    pub writable: bool,
    /// Hard links work inside the folder (decides seed + stage mode).
    pub hard_links: bool,
    pub free_bytes: Option<u64>,
}

/// Machine context for the forbidden-location rules.
#[derive(Debug, Clone, Default)]
pub struct FolderCtx {
    /// The launcher's own install folder.
    pub launcher_dir: Option<PathBuf>,
    /// Known baseline snapshots (never managed in place even without the marker).
    pub baselines: Vec<PathBuf>,
    /// Override of the environment-derived forbidden roots (tests).
    pub env: Option<EnvDirs>,
}

#[derive(Debug, Clone, Default)]
pub struct EnvDirs {
    pub user_profile: Option<PathBuf>,
    pub windir: Option<PathBuf>,
    pub program_files: Vec<PathBuf>,
    pub onedrive: Vec<PathBuf>,
}

impl EnvDirs {
    pub fn from_env() -> EnvDirs {
        let v = |k: &str| {
            std::env::var_os(k)
                .filter(|s| !s.is_empty())
                .map(PathBuf::from)
        };
        EnvDirs {
            user_profile: v("USERPROFILE"),
            windir: v("WINDIR").or_else(|| v("SystemRoot")),
            program_files: ["ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"]
                .iter()
                .filter_map(|k| v(k))
                .collect(),
            onedrive: ["OneDrive", "OneDriveConsumer", "OneDriveCommercial"]
                .iter()
                .filter_map(|k| v(k))
                .collect(),
        }
    }
}

/// Default known baselines: `<drive>:\Bronzebeard\game\client` on every fixed drive letter that
/// has one (the project's snapshot location, D-010).
pub fn default_baselines() -> Vec<PathBuf> {
    ('C'..='Z')
        .map(|d| PathBuf::from(format!("{d}:\\Bronzebeard\\game\\client")))
        .filter(|p| p.join("Ascension.exe").is_file())
        .collect()
}

fn fold(p: &Path) -> String {
    let s = p.to_string_lossy().replace('/', "\\").to_ascii_lowercase();
    s.trim_end_matches('\\').to_string()
}

/// `a` is `b` or inside `b` (case-insensitive, `\`-separated).
pub fn is_within(a: &Path, b: &Path) -> bool {
    let (a, b) = (fold(a), fold(b));
    a == b || a.starts_with(&format!("{b}\\"))
}

/// Absolute `X:\a\b` form, no `.`/`..`, no trailing separator, no forbidden characters.
pub fn normal_path_problem(s: &str) -> Option<&'static str> {
    let b = s.as_bytes();
    if s.starts_with("\\\\") || s.starts_with("//") {
        return Some("network");
    }
    if s.len() < 3 || !b[0].is_ascii_alphabetic() || b[1] != b':' || b[2] != b'\\' {
        return Some("not_absolute");
    }
    if s.len() == 3 {
        return Some("drive_root");
    }
    if s.len() > MAX_PATH_LEN {
        return Some("too_long");
    }
    let rest = &s[3..];
    if rest.ends_with('\\')
        || !rest.split('\\').all(|seg| {
            !seg.is_empty()
                && seg != "."
                && seg != ".."
                && !seg.ends_with('.')
                && !seg.ends_with(' ')
                && seg.chars().all(|c| {
                    !c.is_control() && !matches!(c, '/' | ':' | '*' | '?' | '"' | '<' | '>' | '|')
                })
        })
    {
        return Some("not_normalised");
    }
    None
}

#[cfg(windows)]
fn is_reparse(md: &std::fs::Metadata) -> bool {
    use std::os::windows::fs::MetadataExt;
    md.file_attributes() & 0x400 != 0 // FILE_ATTRIBUTE_REPARSE_POINT
}
#[cfg(not(windows))]
fn is_reparse(md: &std::fs::Metadata) -> bool {
    md.file_type().is_symlink()
}

/// First existing component of `p` (excluding the drive root) that is a junction/symlink.
pub fn reparse_component(p: &Path) -> Option<PathBuf> {
    let mut cur = PathBuf::new();
    for c in p.components() {
        cur.push(c.as_os_str());
        if matches!(c, Component::Prefix(_) | Component::RootDir) {
            continue;
        }
        match std::fs::symlink_metadata(&cur) {
            Ok(md) if is_reparse(&md) || md.file_type().is_symlink() => return Some(cur),
            Ok(_) => {}
            Err(_) => break,
        }
    }
    None
}

#[cfg(windows)]
fn is_network_drive(p: &Path) -> bool {
    use std::os::windows::ffi::OsStrExt;
    let s = p.to_string_lossy();
    if s.len() < 2 {
        return false;
    }
    let root: Vec<u16> = std::ffi::OsStr::new(&format!("{}\\", &s[..2]))
        .encode_wide()
        .chain(Some(0))
        .collect();
    // SAFETY: NUL-terminated wide string.
    let t = unsafe { windows_sys::Win32::Storage::FileSystem::GetDriveTypeW(root.as_ptr()) };
    t == 4 // DRIVE_REMOTE
}
#[cfg(not(windows))]
fn is_network_drive(_p: &Path) -> bool {
    false
}

fn contents(p: &Path) -> (Contents, bool, bool) {
    let coa = p.join(".coa-launcher").exists();
    let baseline = p.join(BASELINE_MARKER).exists();
    let c = match std::fs::read_dir(p) {
        Err(_) => Contents::Missing,
        Ok(mut rd) => {
            if p.join(bb_update::state::META_DIR).is_dir() {
                Contents::Profile
            } else if p.join("Ascension.exe").is_file() {
                Contents::Client
            } else if rd.next().is_none() {
                Contents::Empty
            } else {
                Contents::Other
            }
        }
    };
    (c, coa, baseline)
}

/// Write / rename / delete / hard-link probe in `dir` (or its nearest existing ancestor when it
/// does not exist yet). Returns (writable, hard_links).
pub fn probe(dir: &Path) -> (bool, bool) {
    let mut d = dir;
    while !d.exists() {
        match d.parent() {
            Some(p) => d = p,
            None => return (false, false),
        }
    }
    let a = d.join(format!(".bb-probe-{}", uuid::Uuid::new_v4()));
    let b = a.with_extension("renamed");
    let c = a.with_extension("link");
    let writable = std::fs::write(&a, b"probe").is_ok() && std::fs::rename(&a, &b).is_ok();
    let links = writable && std::fs::hard_link(&b, &c).is_ok();
    let _ = std::fs::remove_file(&c);
    let deleted = std::fs::remove_file(&b).is_ok();
    let _ = std::fs::remove_file(&a);
    (writable && deleted, links)
}

pub fn validate(path: &Path, purpose: Purpose, ctx: &FolderCtx) -> FolderReport {
    let s = path.to_string_lossy().to_string();
    let mut problems = vec![];
    let mut add = |code: &'static str, m: String| problems.push(Problem { code, message: m });
    if let Some(code) = normal_path_problem(&s) {
        let m = match code {
            "network" => "network shares are not supported".to_string(),
            "not_absolute" => "use a full path like D:\\Games\\Atherion\\Standard".into(),
            "drive_root" => "a drive root cannot be used; pick a folder on it".into(),
            "too_long" => format!("path is longer than {MAX_PATH_LEN} characters"),
            _ => "path is not in normal form (no .., no trailing \\)".into(),
        };
        add(code, m);
    }
    let env = ctx.env.clone().unwrap_or_else(EnvDirs::from_env);
    if let Some(up) = &env.user_profile {
        if fold(path) == fold(up) {
            add(
                "user_profile",
                "your user folder itself cannot be used".into(),
            );
        }
        for sub in ["Documents", "Desktop"] {
            if is_within(path, &up.join(sub)) {
                add(
                    "user_folder",
                    format!("folders inside {sub} are not allowed"),
                );
            }
        }
    }
    if let Some(w) = &env.windir
        && is_within(path, w)
    {
        add("windows_dir", "the Windows folder cannot be used".into());
    }
    for pf in &env.program_files {
        if is_within(path, pf) {
            add(
                "program_files",
                "Program Files needs admin rights; use another folder".into(),
            );
        }
    }
    for od in &env.onedrive {
        if is_within(path, od) {
            add("onedrive", "OneDrive-synced folders are not allowed".into());
        }
    }
    if let Some(l) = &ctx.launcher_dir
        && (is_within(path, l) || is_within(l, path))
    {
        add(
            "launcher_dir",
            "the launcher's own folder cannot hold a profile".into(),
        );
    }
    if is_network_drive(path) {
        add("network", "mapped network drives are not supported".into());
    }
    if let Some(r) = reparse_component(path) {
        add(
            "reparse_point",
            format!("{} is a junction or symbolic link", r.display()),
        );
    }
    let (c, coa, baseline_marker) = contents(path);
    let baseline = baseline_marker || ctx.baselines.iter().any(|b| fold(b) == fold(path));
    let mut writable = false;
    let mut hard_links = false;
    match purpose {
        Purpose::AdoptSource => {
            if c != Contents::Client && c != Contents::Profile {
                add(
                    "no_client",
                    "no game client in this folder (the game executable is missing)".into(),
                );
            }
        }
        Purpose::NewProfile => {
            if !matches!(c, Contents::Missing | Contents::Empty | Contents::Profile) {
                add(
                    "not_empty",
                    "the folder must be empty (or an existing Atherion profile)".into(),
                );
            }
            if baseline {
                add(
                    "baseline",
                    "this is the protected baseline client snapshot".into(),
                );
            }
        }
        Purpose::ManageInPlace => {
            if c != Contents::Client && c != Contents::Profile {
                add(
                    "no_client",
                    "no game client in this folder (the game executable is missing)".into(),
                );
            }
            if coa {
                add(
                    "coa_metadata",
                    "this folder is managed by the CoA launcher (.coa-launcher); adopt it instead"
                        .into(),
                );
            }
            if baseline {
                add(
                    "baseline",
                    "this is the protected baseline snapshot; adopt it into a new profile instead"
                        .into(),
                );
            }
        }
    }
    if purpose != Purpose::AdoptSource && problems.is_empty() {
        (writable, hard_links) = probe(path);
        if !writable {
            problems.push(Problem {
                code: "not_writable",
                message: "write/rename/delete test failed in this folder".into(),
            });
        }
    }
    let free_bytes = {
        let mut d = path;
        while !d.exists() {
            match d.parent() {
                Some(p) => d = p,
                None => break,
            }
        }
        bb_update::fsx::free_space(d).ok()
    };
    FolderReport {
        path: s,
        purpose,
        ok: problems.is_empty(),
        problems,
        contents: c,
        has_coa_metadata: coa,
        baseline,
        writable,
        hard_links,
        free_bytes,
    }
}

/// Folders worth offering as adoption sources (§2.2 "found in common places").
pub fn detect_clients() -> Vec<PathBuf> {
    let mut out = vec![];
    for d in 'C'..='Z' {
        for rel in [
            "Bronzebeard\\game\\client",
            "Bronzebeard\\Client",
            "Games\\Atherion\\Standard",
            "Games\\Bronzebeard\\Standard",
            "Games\\Ascension\\client",
        ] {
            let p = PathBuf::from(format!("{d}:\\{rel}"));
            if p.join("Ascension.exe").is_file() {
                out.push(p);
            }
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn ctx(root: &Path) -> FolderCtx {
        FolderCtx {
            launcher_dir: Some(root.join("Launcher")),
            baselines: vec![root.join("baseline")],
            env: Some(EnvDirs {
                user_profile: Some(PathBuf::from("C:\\Users\\bob")),
                windir: Some(PathBuf::from("C:\\Windows")),
                program_files: vec![
                    PathBuf::from("C:\\Program Files"),
                    PathBuf::from("C:\\Program Files (x86)"),
                ],
                onedrive: vec![PathBuf::from("C:\\Users\\bob\\OneDrive")],
            }),
        }
    }

    fn codes(r: &FolderReport) -> Vec<&'static str> {
        r.problems.iter().map(|p| p.code).collect()
    }

    #[test]
    fn forbidden_locations_table() {
        let t = tempfile::tempdir().unwrap();
        let c = ctx(t.path());
        let cases: &[(&str, &str)] = &[
            ("C:\\", "drive_root"),
            ("relative\\x", "not_absolute"),
            ("\\\\nas\\share\\x", "network"),
            ("C:\\Users\\bob", "user_profile"),
            ("C:\\Users\\bob\\Documents\\WoW", "user_folder"),
            ("C:\\Users\\bob\\Desktop\\WoW", "user_folder"),
            ("C:\\Windows\\Games", "windows_dir"),
            ("C:\\Program Files\\Bronzebeard", "program_files"),
            ("C:\\Program Files (x86)\\x", "program_files"),
            ("C:\\Users\\bob\\OneDrive\\Games", "onedrive"),
            ("C:\\Games\\a\\..\\b", "not_normalised"),
            ("C:\\Games\\b\\", "not_normalised"),
            ("C:\\Games\\b?", "not_normalised"),
        ];
        for (p, code) in cases {
            let r = validate(Path::new(p), Purpose::NewProfile, &c);
            assert!(codes(&r).contains(code), "{p}: {:?}", codes(&r));
            assert!(!r.ok);
        }
        let long = format!("C:\\{}", "a".repeat(130));
        assert!(codes(&validate(Path::new(&long), Purpose::NewProfile, &c)).contains(&"too_long"));
        // launcher folder: nested either way
        let l = t.path().join("Launcher").join("Profiles");
        assert!(codes(&validate(&l, Purpose::NewProfile, &c)).contains(&"launcher_dir"));
        assert!(codes(&validate(t.path(), Purpose::NewProfile, &c)).contains(&"launcher_dir"));
    }

    #[test]
    fn contents_rules_and_probe() {
        let t = tempfile::tempdir().unwrap();
        let c = ctx(t.path());
        let fresh = t.path().join("new\\Standard");
        let r = validate(&fresh, Purpose::NewProfile, &c);
        assert!(r.ok, "{:?}", r.problems);
        assert_eq!(r.contents, Contents::Missing);
        assert!(r.writable);
        assert!(!fresh.exists(), "probe does not create the folder");

        let other = t.path().join("other");
        std::fs::create_dir_all(&other).unwrap();
        std::fs::write(other.join("x.txt"), b"x").unwrap();
        assert!(codes(&validate(&other, Purpose::NewProfile, &c)).contains(&"not_empty"));
        assert!(codes(&validate(&other, Purpose::AdoptSource, &c)).contains(&"no_client"));

        let client = t.path().join("client");
        std::fs::create_dir_all(&client).unwrap();
        std::fs::write(client.join("Ascension.exe"), b"x").unwrap();
        let r = validate(&client, Purpose::AdoptSource, &c);
        assert!(r.ok && r.contents == Contents::Client && !r.writable);
        assert!(validate(&client, Purpose::ManageInPlace, &c).ok);

        std::fs::create_dir_all(client.join(".coa-launcher")).unwrap();
        assert!(codes(&validate(&client, Purpose::ManageInPlace, &c)).contains(&"coa_metadata"));
        std::fs::remove_dir(client.join(".coa-launcher")).unwrap();
        std::fs::write(client.join(BASELINE_MARKER), b"").unwrap();
        let r = validate(&client, Purpose::ManageInPlace, &c);
        assert!(codes(&r).contains(&"baseline") && r.baseline);
        assert!(
            validate(&client, Purpose::AdoptSource, &c).ok,
            "a baseline may be adopted"
        );

        // a configured baseline without marker
        let b = t.path().join("baseline");
        std::fs::create_dir_all(&b).unwrap();
        std::fs::write(b.join("Ascension.exe"), b"x").unwrap();
        assert!(codes(&validate(&b, Purpose::ManageInPlace, &c)).contains(&"baseline"));
    }

    #[cfg(windows)]
    #[test]
    fn junction_component_refused() {
        let t = tempfile::tempdir().unwrap();
        let real = t.path().join("real");
        std::fs::create_dir_all(&real).unwrap();
        let j = t.path().join("junc");
        let st = std::process::Command::new("cmd")
            .args(["/C", "mklink", "/J"])
            .arg(&j)
            .arg(&real)
            .output()
            .unwrap();
        assert!(st.status.success(), "{st:?}");
        let r = validate(&j.join("Standard"), Purpose::NewProfile, &ctx(t.path()));
        assert!(codes(&r).contains(&"reparse_point"), "{:?}", r.problems);
    }
}
