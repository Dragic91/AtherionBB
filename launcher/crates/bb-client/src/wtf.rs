//! `WTF\Config.wtf` edits (§2.6 step 6, §2.8 CVar presets, launch options) and `WTF\` backup /
//! restore to a local archive (QoL "settings sync").
//!
//! Only these edits exist: remove a stale `SET realmList` line (`fixConfigRealmlist`), set
//! `accountName` (`prefillAccountName`, never a password), and explicit CVars the user chose
//! (window mode / resolution / presets). The original file is backed up once to
//! `.bronzebeard\config-backups\Config.wtf.orig` before the first change.

use std::path::{Path, PathBuf};

use serde::Serialize;

use crate::error::{ClientError, Result};

pub fn config_path(root: &Path) -> PathBuf {
    root.join("WTF").join("Config.wtf")
}

fn cvar_name(line: &str) -> Option<String> {
    let t = line.trim_start();
    t.get(..4).filter(|p| p.eq_ignore_ascii_case("set "))?;
    let name = t[4..].split_whitespace().next()?;
    Some(name.to_ascii_lowercase())
}

fn cvar_value(line: &str) -> Option<String> {
    let t = line.trim_start();
    let after = t[4..].trim_start();
    let v = after.split_once(char::is_whitespace)?.1.trim();
    Some(v.trim_matches('"').to_string())
}

/// CVar names/values we are willing to write: `[A-Za-z0-9_]`, values printable ASCII without `"`.
pub fn valid_cvar(name: &str, value: &str) -> bool {
    !name.is_empty()
        && name.len() <= 64
        && name.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_')
        && value.len() <= 256
        && value
            .bytes()
            .all(|b| (0x20..0x7f).contains(&b) && b != b'"')
}

#[derive(Debug, Clone, Default, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ConfigEdit {
    pub changed: bool,
    pub removed: Vec<String>,
    pub set: Vec<String>,
    pub backed_up: bool,
}

/// Apply edits to Config.wtf text. `remove_realmlist_unless`: drop `SET realmList` lines whose
/// value differs from it. `set`: (name, value) pairs set or replaced.
pub fn edit_text(
    old: &str,
    remove_realmlist_unless: Option<&str>,
    set: &[(&str, &str)],
) -> (String, ConfigEdit) {
    let crlf = old.contains("\r\n") || !old.contains('\n');
    let nl = if crlf { "\r\n" } else { "\n" };
    let mut e = ConfigEdit::default();
    let mut out: Vec<String> = vec![];
    let mut done: Vec<bool> = vec![false; set.len()];
    for line in old.split('\n') {
        let l = line.strip_suffix('\r').unwrap_or(line).to_string();
        if l.is_empty() {
            continue;
        }
        match cvar_name(&l) {
            Some(n) if n == "realmlist" && remove_realmlist_unless.is_some() => {
                let keep = cvar_value(&l).as_deref() == remove_realmlist_unless;
                if keep {
                    out.push(l);
                } else {
                    e.removed.push(l);
                }
            }
            Some(n) => {
                if let Some(i) = set.iter().position(|(k, _)| k.eq_ignore_ascii_case(&n)) {
                    let want = format!("SET {} \"{}\"", set[i].0, set[i].1);
                    if !done[i] {
                        if l != want {
                            e.set.push(want.clone());
                        }
                        out.push(want);
                        done[i] = true;
                    }
                } else {
                    out.push(l);
                }
            }
            None => out.push(l),
        }
    }
    for (i, (k, v)) in set.iter().enumerate() {
        if !done[i] {
            let want = format!("SET {k} \"{v}\"");
            e.set.push(want.clone());
            out.push(want);
        }
    }
    let mut s = out.join(nl);
    if !s.is_empty() {
        s.push_str(nl);
    }
    e.changed = !e.removed.is_empty() || !e.set.is_empty();
    (s, e)
}

/// Edit `WTF\Config.wtf` (created only when something must be set).
pub fn edit_config(
    root: &Path,
    remove_realmlist_unless: Option<&str>,
    set: &[(&str, &str)],
) -> Result<ConfigEdit> {
    for (k, v) in set {
        if !valid_cvar(k, v) {
            return Err(ClientError::new(
                "invalid_cvar",
                format!("refusing CVar {k}={v:?}"),
            ));
        }
    }
    let p = config_path(root);
    let old_bytes = std::fs::read(&p).ok();
    if old_bytes.is_none() && set.is_empty() {
        return Ok(ConfigEdit::default());
    }
    let old = String::from_utf8_lossy(old_bytes.as_deref().unwrap_or(b"")).to_string();
    let (new, mut e) = edit_text(&old, remove_realmlist_unless, set);
    if !e.changed {
        return Ok(e);
    }
    if let Some(o) = &old_bytes {
        let b = root
            .join(bb_update::state::META_DIR)
            .join("config-backups")
            .join("Config.wtf.orig");
        if !b.exists() {
            crate::replace_file(&b, o)?;
            e.backed_up = true;
        }
    }
    crate::replace_file(&p, new.as_bytes())?;
    Ok(e)
}

/// Launch options that map to Config.wtf CVars (QoL "launch options").
pub fn launch_cvars(window_mode: &str, resolution: &str) -> Vec<(&'static str, String)> {
    let mut v = vec![];
    match window_mode {
        "windowed" => {
            v.push(("gxWindow", "1".to_string()));
            v.push(("gxMaximize", "0".to_string()));
        }
        "fullscreen" => {
            v.push(("gxWindow", "0".to_string()));
        }
        "windowed-fullscreen" => {
            v.push(("gxWindow", "1".to_string()));
            v.push(("gxMaximize", "1".to_string()));
        }
        _ => {}
    }
    if !resolution.is_empty() {
        v.push(("gxResolution", resolution.to_string()));
    }
    v
}

pub fn valid_resolution(s: &str) -> bool {
    s.is_empty()
        || s.split_once('x').is_some_and(|(w, h)| {
            w.parse::<u32>().is_ok_and(|w| (640..=15360).contains(&w))
                && h.parse::<u32>().is_ok_and(|h| (480..=8640).contains(&h))
        })
}

// ------------------------------------------------------------------ WTF backup / restore

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct WtfBackup {
    pub path: String,
    pub files: usize,
    pub bytes: u64,
}

/// Zip `<root>\WTF\` into `<dest_dir>\WTF-<label>-<ts>.zip`.
pub fn backup(root: &Path, dest_dir: &Path, label: &str) -> Result<WtfBackup> {
    let wtf = root.join("WTF");
    if !wtf.is_dir() {
        return Err(ClientError::new(
            "no_wtf",
            "this profile has no WTF folder yet",
        ));
    }
    let mut w = crate::zip::ZipWriter::new();
    let mut n = 0;
    for e in walkdir::WalkDir::new(&wtf)
        .follow_links(false)
        .sort_by_file_name()
    {
        let e = e.map_err(|x| ClientError::new("io", x.to_string()))?;
        if e.file_type().is_symlink() {
            return Err(ClientError::new(
                "reparse_point",
                format!("{} is a link", e.path().display()),
            ));
        }
        if !e.file_type().is_file() {
            continue;
        }
        let rel = e
            .path()
            .strip_prefix(root)
            .expect("below root")
            .to_string_lossy()
            .replace('\\', "/");
        let data = std::fs::read(e.path()).map_err(|x| ClientError::io(e.path(), x))?;
        w.add(&rel, &data)?;
        n += 1;
    }
    let label: String = label
        .chars()
        .map(|c| {
            if c.is_ascii_alphanumeric() || c == '-' {
                c
            } else {
                '_'
            }
        })
        .collect();
    let out = dest_dir.join(format!("WTF-{label}-{}.zip", crate::stamp()));
    let bytes = w.finish();
    crate::replace_file(&out, &bytes)?;
    Ok(WtfBackup {
        path: out.display().to_string(),
        files: n,
        bytes: bytes.len() as u64,
    })
}

/// Restore a WTF archive: the current `WTF\` is first moved aside to
/// `.bronzebeard\wtf-before-restore-<ts>\` (nothing is lost), then the archive is extracted.
/// Entries must be below `WTF/` with plain names.
pub fn restore(root: &Path, archive: &Path) -> Result<PathBuf> {
    let bytes = std::fs::read(archive).map_err(|e| ClientError::io(archive, e))?;
    let entries = crate::zip::read_all(&bytes)?;
    for (name, _) in &entries {
        let ok = name.starts_with("WTF/")
            && bb_manifest::path::validate_syntax(name).is_ok()
            && !name.split('/').any(|s| s.starts_with('.'));
        if !ok {
            return Err(ClientError::new(
                "bad_archive",
                format!("unexpected entry {name:?}"),
            ));
        }
    }
    let wtf = root.join("WTF");
    let aside = root
        .join(bb_update::state::META_DIR)
        .join(format!("wtf-before-restore-{}", crate::stamp()));
    if wtf.exists() {
        std::fs::create_dir_all(aside.parent().expect("parent"))
            .map_err(|e| ClientError::io(&aside, e))?;
        std::fs::rename(&wtf, &aside).map_err(|e| ClientError::io(&wtf, e))?;
    }
    for (name, data) in entries {
        crate::replace_file(&bb_update::fsx::rel_path(root, &name), &data)?;
    }
    Ok(aside)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// QoL "launch options (windowed/fullscreen, resolution)", audit L8.
    #[test]
    fn launch_cvars_map_window_modes_and_resolution() {
        let c = |m, r| {
            launch_cvars(m, r)
                .into_iter()
                .map(|(k, v)| format!("{k}={v}"))
                .collect::<Vec<_>>()
        };
        assert_eq!(c("windowed", ""), ["gxWindow=1", "gxMaximize=0"]);
        assert_eq!(
            c("fullscreen", "1920x1080"),
            ["gxWindow=0", "gxResolution=1920x1080"]
        );
        assert_eq!(c("windowed-fullscreen", ""), ["gxWindow=1", "gxMaximize=1"]);
        assert!(
            c("default", "").is_empty(),
            "default leaves Config.wtf alone"
        );
        for ok in ["", "640x480", "1920x1080", "15360x8640"] {
            assert!(valid_resolution(ok), "{ok}");
        }
        for bad in [
            "639x480",
            "1920x479",
            "1920",
            "x1080",
            "1920x1080x2",
            "abcxdef",
            "-1x-1",
            "15361x8640",
        ] {
            assert!(!valid_resolution(bad), "{bad}");
        }
    }

    #[test]
    fn config_edits() {
        let old = "SET locale \"enUS\"\r\nSET realmList \"logon.coa-development.org\"\r\nSET accountName \"OLD\"\r\n";
        let (s, e) = edit_text(old, Some("127.0.0.1"), &[("accountName", "BOB")]);
        assert_eq!(s, "SET locale \"enUS\"\r\nSET accountName \"BOB\"\r\n");
        assert_eq!(e.removed.len(), 1);
        assert!(e.changed);
        let (s2, e2) = edit_text(&s, Some("127.0.0.1"), &[("accountName", "BOB")]);
        assert_eq!(s2, s);
        assert!(!e2.changed, "idempotent");
        // a realmList equal to the host is kept
        let (s3, _) = edit_text("SET realmList \"127.0.0.1\"\n", Some("127.0.0.1"), &[]);
        assert_eq!(s3, "SET realmList \"127.0.0.1\"\n");
        // appended when missing, LF kept
        let (s4, _) = edit_text("SET a \"1\"\n", None, &[("gxWindow", "1")]);
        assert_eq!(s4, "SET a \"1\"\nSET gxWindow \"1\"\n");
        assert!(
            !valid_cvar("bad name", "1")
                && !valid_cvar("x", "a\"b")
                && valid_cvar("gxResolution", "1920x1080")
        );
        assert!(
            valid_resolution("1920x1080")
                && valid_resolution("")
                && !valid_resolution("10x10")
                && !valid_resolution("abc")
        );
    }

    #[test]
    fn edit_config_backs_up_once() {
        let t = tempfile::tempdir().unwrap();
        let r = t.path();
        assert!(
            !edit_config(r, Some("h"), &[]).unwrap().changed,
            "no Config.wtf, nothing to do"
        );
        assert!(!config_path(r).exists());
        std::fs::create_dir_all(r.join("WTF")).unwrap();
        std::fs::write(
            config_path(r),
            b"SET realmList \"x\"\r\nSET gxWindow \"0\"\r\n",
        )
        .unwrap();
        let e = edit_config(r, Some("h"), &[("gxWindow", "1")]).unwrap();
        assert!(e.backed_up && e.changed);
        assert_eq!(
            std::fs::read_to_string(config_path(r)).unwrap(),
            "SET gxWindow \"1\"\r\n"
        );
        let e = edit_config(r, Some("h"), &[("gxWindow", "0")]).unwrap();
        assert!(!e.backed_up);
        let orig = r.join(".bronzebeard/config-backups/Config.wtf.orig");
        assert_eq!(
            std::fs::read(orig).unwrap(),
            b"SET realmList \"x\"\r\nSET gxWindow \"0\"\r\n"
        );
        assert!(edit_config(r, None, &[("x y", "1")]).is_err());
    }

    #[test]
    fn wtf_backup_restore_round_trip() {
        let t = tempfile::tempdir().unwrap();
        let r = t.path().join("p");
        let files: &[(&str, &[u8])] = &[
            ("WTF/Config.wtf", b"SET a \"1\"\r\n"),
            ("WTF/Account/BOB/macros-cache.txt", b"MACRO 1"),
            ("WTF/Account/BOB/SavedVariables/Questie.lua", b"Q = {}"),
        ];
        for (p, d) in files {
            let f = bb_update::fsx::rel_path(&r, p);
            std::fs::create_dir_all(f.parent().unwrap()).unwrap();
            std::fs::write(f, d).unwrap();
        }
        let b = backup(&r, &t.path().join("backups"), "pristine").unwrap();
        assert_eq!(b.files, 3);
        // change and add things, then restore
        std::fs::write(r.join("WTF/Config.wtf"), b"changed").unwrap();
        std::fs::write(r.join("WTF/new.txt"), b"new").unwrap();
        let aside = restore(&r, Path::new(&b.path)).unwrap();
        for (p, d) in files {
            assert_eq!(
                &std::fs::read(bb_update::fsx::rel_path(&r, p)).unwrap()[..],
                *d
            );
        }
        assert!(!r.join("WTF/new.txt").exists());
        assert_eq!(
            std::fs::read(aside.join("new.txt")).unwrap(),
            b"new",
            "old WTF kept aside"
        );
        // a hostile archive is refused
        let mut w = crate::zip::ZipWriter::new();
        assert!(w.add("WTF/../evil.txt", b"x").is_err());
        let mut w2 = crate::zip::ZipWriter::new();
        w2.add("Data/x.MPQ", b"x").unwrap();
        let bad = t.path().join("bad.zip");
        std::fs::write(&bad, w2.finish()).unwrap();
        assert!(restore(&r, &bad).is_err());
    }
}
