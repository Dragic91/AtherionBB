//! Foreign archive check (§2.9, same rule as `client/scripts/03-verify-client.ps1`): every
//! `*.MPQ` under `Data\` that is not in the manifest is listed; one with `DBFilesClient\` entries
//! is flagged red ("overrides client data; the server will disagree"). Offered actions: disable
//! (rename to `.DISABLED`) or keep. Listing goes through the pinned mpqcli v0.12.0 (D-017a).

use std::collections::HashSet;
use std::path::{Path, PathBuf};

use serde::Serialize;

use crate::error::{ClientError, Result};

pub trait MpqLister: Send + Sync {
    /// Entry names inside the archive (`DBFilesClient\Spell.dbc` style).
    fn list(&self, mpq: &Path) -> std::result::Result<Vec<String>, String>;
}

/// `mpqcli list <archive>` (v0.12.0 output: one name per line).
pub struct MpqCli {
    pub exe: PathBuf,
}

impl MpqLister for MpqCli {
    fn list(&self, mpq: &Path) -> std::result::Result<Vec<String>, String> {
        let mut c = std::process::Command::new(&self.exe);
        c.arg("list").arg(mpq);
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            c.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
        }
        let out = c.output().map_err(|e| format!("mpqcli: {e}"))?;
        if !out.status.success() {
            return Err(format!(
                "mpqcli list failed ({}): {}",
                out.status,
                String::from_utf8_lossy(&out.stderr).trim()
            ));
        }
        Ok(String::from_utf8_lossy(&out.stdout)
            .lines()
            .map(|l| l.trim().to_string())
            .filter(|l| !l.is_empty())
            .collect())
    }
}

/// Find mpqcli: `BB_MPQCLI`, `<launcher dir>\tools\mpqcli.exe`, then the owner PC's pinned path.
pub fn find_mpqcli(launcher_dir: Option<&Path>) -> Option<MpqCli> {
    let mut c: Vec<PathBuf> = vec![];
    if let Some(v) = std::env::var_os("BB_MPQCLI") {
        c.push(PathBuf::from(v));
    }
    if let Some(d) = launcher_dir {
        c.push(d.join("tools").join("mpqcli.exe"));
        // Linux build: the native mpqcli beside the launcher (bundle resource), else one in PATH
        #[cfg(not(windows))]
        c.push(d.join("tools").join("mpqcli"));
    }
    #[cfg(not(windows))]
    if let Some(path) = std::env::var_os("PATH") {
        c.extend(std::env::split_paths(&path).map(|d| d.join("mpqcli")));
    }
    #[cfg(windows)]
    for d in 'C'..='Z' {
        c.push(PathBuf::from(format!(
            "{d}:\\Bronzebeard\\tools\\mpqcli\\v0.12.0\\mpqcli-windows-x86_64.exe"
        )));
    }
    c.into_iter()
        .find(|p| p.is_file())
        .map(|exe| MpqCli { exe })
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ForeignMpq {
    /// Relative path with `/`.
    pub path: String,
    pub size: u64,
    /// `None` = not inspected (no mpqcli, or listing failed: see `error`).
    pub dbc_entries: Option<Vec<String>>,
    pub error: Option<String>,
    /// Red flag: overrides `DBFilesClient\`.
    pub overrides_dbc: bool,
}

#[derive(Debug, Clone, Default, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ForeignReport {
    pub archives: Vec<ForeignMpq>,
    /// Non-MPQ files under `Data\` that are not in the manifest (informational).
    pub unknown_files: Vec<String>,
    pub checked_with: Option<String>,
}

impl ForeignReport {
    pub fn flagged(&self) -> impl Iterator<Item = &ForeignMpq> {
        self.archives.iter().filter(|a| a.overrides_dbc)
    }
}

fn is_mpq(name: &str) -> bool {
    name.to_ascii_lowercase().ends_with(".mpq")
}

/// `known`: folded (`bb_manifest::path::fold`) paths of every manifest file of this profile.
pub fn scan(
    root: &Path,
    known: &HashSet<String>,
    lister: Option<&dyn MpqLister>,
) -> Result<ForeignReport> {
    let data = root.join("Data");
    let mut rep = ForeignReport::default();
    if !data.is_dir() {
        return Ok(rep);
    }
    for e in walkdir::WalkDir::new(&data)
        .follow_links(false)
        .sort_by_file_name()
    {
        let e = e.map_err(|x| ClientError::new("io", x.to_string()))?;
        if !e.file_type().is_file() {
            continue;
        }
        let rel = e
            .path()
            .strip_prefix(root)
            .expect("below root")
            .to_string_lossy()
            .replace('\\', "/");
        if known.contains(&bb_manifest::path::fold(&rel)) {
            continue;
        }
        let name = e.file_name().to_string_lossy().to_string();
        let lname = name.to_ascii_lowercase();
        if lname == "realmlist.wtf" || lname.ends_with(".disabled") {
            continue;
        }
        if !is_mpq(&name) {
            rep.unknown_files.push(rel);
            continue;
        }
        let size = e.metadata().map(|m| m.len()).unwrap_or(0);
        let (dbc, err) = match lister {
            None => (
                None,
                Some("mpqcli not available; not inspected".to_string()),
            ),
            Some(l) => match l.list(e.path()) {
                Ok(names) => (
                    Some(
                        names
                            .into_iter()
                            .filter(|n| {
                                n.replace('/', "\\")
                                    .to_ascii_lowercase()
                                    .starts_with("dbfilesclient\\")
                            })
                            .collect::<Vec<_>>(),
                    ),
                    None,
                ),
                Err(x) => (None, Some(x)),
            },
        };
        rep.archives.push(ForeignMpq {
            path: rel,
            size,
            overrides_dbc: dbc.as_ref().is_some_and(|d| !d.is_empty()),
            dbc_entries: dbc,
            error: err,
        });
    }
    Ok(rep)
}

/// Disable a foreign archive (rename to `.DISABLED`). Refuses manifest files.
pub fn disable(root: &Path, rel: &str, known: &HashSet<String>) -> Result<String> {
    bb_manifest::path::validate_syntax(rel)
        .map_err(|e| ClientError::new("invalid_input", e.to_string()))?;
    if !rel.to_ascii_lowercase().starts_with("data/") || !is_mpq(rel) {
        return Err(ClientError::new(
            "invalid_input",
            "only Data\\*.MPQ archives can be disabled",
        ));
    }
    if known.contains(&bb_manifest::path::fold(rel)) {
        return Err(ClientError::new(
            "invalid_input",
            "this archive belongs to the release; use Repair instead",
        ));
    }
    let p = bb_update::fsx::rel_path(root, rel);
    let to = PathBuf::from(format!("{}.DISABLED", p.display()));
    if to.exists() {
        return Err(ClientError::new(
            "exists",
            format!("{} already exists", to.display()),
        ));
    }
    std::fs::rename(&p, &to).map_err(|e| ClientError::io(&p, e))?;
    Ok(format!("{rel}.DISABLED"))
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Test lister: an "MPQ" is a text file whose lines are its entry names.
    struct TextMpq;
    impl MpqLister for TextMpq {
        fn list(&self, mpq: &Path) -> std::result::Result<Vec<String>, String> {
            let s = std::fs::read_to_string(mpq).map_err(|e| e.to_string())?;
            Ok(s.lines().map(str::to_string).collect())
        }
    }

    #[test]
    fn flags_dbc_overrides_and_disables() {
        let t = tempfile::tempdir().unwrap();
        let r = t.path();
        std::fs::create_dir_all(r.join("Data").join("enUS")).unwrap();
        std::fs::write(r.join("Data").join("patch.MPQ"), "DBFilesClient\\Spell.dbc").unwrap();
        std::fs::write(r.join("Data").join("Patch-ZZ20.MPQ"), "Textures\\a.blp").unwrap();
        std::fs::write(
            r.join("Data").join("patch-X.mpq"),
            "DBFilesClient\\Item.dbc\nWorld\\x",
        )
        .unwrap();
        std::fs::write(
            r.join("Data").join("enUS").join("realmlist.wtf"),
            "set realmlist x",
        )
        .unwrap();
        std::fs::write(r.join("Data").join("notes.txt"), "x").unwrap();
        std::fs::write(r.join("Data").join("old.MPQ.DISABLED"), "DBFilesClient\\x").unwrap();
        let known: HashSet<String> = ["Data/patch.MPQ"]
            .iter()
            .map(|p| bb_manifest::path::fold(p))
            .collect();
        let rep = scan(r, &known, Some(&TextMpq)).unwrap();
        let names: Vec<&str> = rep.archives.iter().map(|a| a.path.as_str()).collect();
        assert_eq!(names, vec!["Data/Patch-ZZ20.MPQ", "Data/patch-X.mpq"]);
        let flagged: Vec<&str> = rep.flagged().map(|a| a.path.as_str()).collect();
        assert_eq!(flagged, vec!["Data/patch-X.mpq"]);
        assert_eq!(
            rep.archives[1].dbc_entries.as_ref().unwrap(),
            &vec!["DBFilesClient\\Item.dbc".to_string()]
        );
        assert_eq!(rep.unknown_files, vec!["Data/notes.txt"]);
        // without mpqcli: listed, not inspected, not flagged
        let rep = scan(r, &known, None).unwrap();
        assert!(
            rep.archives
                .iter()
                .all(|a| a.dbc_entries.is_none() && a.error.is_some())
        );
        // disable
        assert!(disable(r, "Data/patch.MPQ", &known).is_err());
        assert!(disable(r, "Data/notes.txt", &known).is_err());
        assert_eq!(
            disable(r, "Data/patch-X.mpq", &known).unwrap(),
            "Data/patch-X.mpq.DISABLED"
        );
        assert!(r.join("Data").join("patch-X.mpq.DISABLED").exists());
        assert!(
            scan(r, &known, Some(&TextMpq))
                .unwrap()
                .flagged()
                .next()
                .is_none()
        );
    }
}
