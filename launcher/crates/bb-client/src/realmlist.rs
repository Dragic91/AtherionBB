//! Realmlist writer at launch (§2.6 step 5).
//!
//! Every `set realmlist …` line (case-insensitive) in the root `realmlist.wtf` and every
//! `Data\<xxXX>\realmlist.wtf` is rewritten; the root file and one per locale folder are created
//! when missing (so `03-verify-client.ps1` finds them everywhere it looks). ASCII, no BOM, the
//! file's own CRLF/LF style kept, read-only bit cleared, tmp + rename (never in place). The first
//! change of a file backs up its original once to `.bronzebeard\realmlist-backups\`.

use std::path::{Path, PathBuf};

use serde::Serialize;

use crate::error::{ClientError, Result};

pub fn valid_host(h: &str) -> bool {
    (1..=253).contains(&h.len())
        && h.bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'.' || b == b'-')
}

fn is_locale(name: &str) -> bool {
    let b = name.as_bytes();
    b.len() == 4
        && b[0].is_ascii_lowercase()
        && b[1].is_ascii_lowercase()
        && b[2].is_ascii_uppercase()
        && b[3].is_ascii_uppercase()
}

/// Locale folders under `Data\` (`enUS`, …).
pub fn locales(root: &Path) -> Vec<String> {
    let mut v: Vec<String> = std::fs::read_dir(root.join("Data"))
        .map(|rd| {
            rd.flatten()
                .filter(|e| e.file_type().is_ok_and(|t| t.is_dir()))
                .map(|e| e.file_name().to_string_lossy().to_string())
                .filter(|n| is_locale(n))
                .collect()
        })
        .unwrap_or_default();
    v.sort();
    v
}

/// New content for one file: every realmlist line replaced, one added on top if there was none.
pub fn rewrite(old: &[u8], host: &str) -> Vec<u8> {
    let text: String = old
        .strip_prefix(b"\xEF\xBB\xBF")
        .unwrap_or(old)
        .iter()
        .map(|&b| if b.is_ascii() { b as char } else { '?' })
        .collect();
    let crlf = text.contains("\r\n") || !text.contains('\n');
    let nl = if crlf { "\r\n" } else { "\n" };
    let want = format!("set realmlist {host}");
    let mut out: Vec<String> = vec![];
    let mut found = false;
    for line in text.split('\n') {
        let l = line.strip_suffix('\r').unwrap_or(line);
        let t = l.trim_start().to_ascii_lowercase();
        let is_rl = t.starts_with("set ")
            && t[4..].trim_start().starts_with("realmlist")
            && t[4..]
                .trim_start()
                .get(9..10)
                .is_none_or(|c| c == " " || c == "\t");
        if is_rl {
            if !found {
                out.push(want.clone());
                found = true;
            }
            // duplicate realmlist lines collapse into the first
        } else {
            out.push(l.to_string());
        }
    }
    while out.last().is_some_and(|l| l.is_empty()) {
        out.pop();
    }
    if !found {
        out.insert(0, want);
    }
    let mut s = out.join(nl);
    s.push_str(nl);
    s.into_bytes()
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct RealmlistReport {
    pub host: String,
    pub written: Vec<String>,
    pub unchanged: Vec<String>,
    pub backed_up: Vec<String>,
}

fn backup_name(rel: &str) -> String {
    rel.replace(['\\', '/'], "__")
}

pub fn write_all(root: &Path, host: &str) -> Result<RealmlistReport> {
    if !valid_host(host) {
        return Err(ClientError::new(
            "invalid_host",
            format!("realm host {host:?} is not valid"),
        ));
    }
    let mut files: Vec<(String, PathBuf)> =
        vec![("realmlist.wtf".into(), root.join("realmlist.wtf"))];
    let mut locs = locales(root);
    if locs.is_empty() {
        locs.push("enUS".into());
    }
    for l in locs {
        files.push((
            format!("Data\\{l}\\realmlist.wtf"),
            root.join("Data").join(&l).join("realmlist.wtf"),
        ));
    }
    let backups = root
        .join(bb_update::state::META_DIR)
        .join("realmlist-backups");
    let mut rep = RealmlistReport {
        host: host.into(),
        written: vec![],
        unchanged: vec![],
        backed_up: vec![],
    };
    for (rel, p) in files {
        let old = std::fs::read(&p).ok();
        let new = rewrite(old.as_deref().unwrap_or(b""), host);
        if old.as_deref() == Some(&new[..]) {
            rep.unchanged.push(rel);
            continue;
        }
        let b = backups.join(backup_name(&rel));
        let created = backups.join(format!("{}.created", backup_name(&rel)));
        if !b.exists() && !created.exists() {
            match &old {
                Some(o) => {
                    crate::replace_file(&b, o)?;
                    rep.backed_up.push(rel.clone());
                }
                // we create it: remember that there was no original to back up
                None => crate::replace_file(&created, b"")?,
            }
        }
        crate::replace_file(&p, &new)?;
        rep.written.push(rel);
    }
    Ok(rep)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rewrite_cases() {
        assert_eq!(rewrite(b"", "127.0.0.1"), b"set realmlist 127.0.0.1\r\n");
        assert_eq!(
            rewrite(b"set realmlist logon.example.org\n", "h"),
            b"set realmlist h\n",
            "LF kept"
        );
        assert_eq!(
            rewrite(
                b"SET REALMLIST a\r\nset patchlist x\r\nset realmlist b\r\n",
                "h"
            ),
            b"set realmlist h\r\nset patchlist x\r\n",
            "case-insensitive, duplicates collapse, other lines kept"
        );
        assert_eq!(
            rewrite(b"\xEF\xBB\xBFset realmlist a\r\n", "h"),
            b"set realmlist h\r\n",
            "BOM dropped"
        );
        assert_eq!(
            rewrite(b"set realmlistx a\nset portal eu\n", "h"),
            b"set realmlist h\nset realmlistx a\nset portal eu\n",
            "realmlistx is not a realmlist line"
        );
        assert_eq!(
            rewrite(b"  set   realmlist\ta\n", "h"),
            b"set realmlist h\n"
        );
        assert!(valid_host("bb.tail1234.ts.net") && valid_host("192.168.0.32"));
        assert!(!valid_host("a b") && !valid_host("") && !valid_host("x;y"));
    }

    #[test]
    fn write_all_creates_rewrites_backs_up_once_and_clears_readonly() {
        let t = tempfile::tempdir().unwrap();
        let r = t.path();
        std::fs::create_dir_all(r.join("Data/enUS")).unwrap();
        std::fs::create_dir_all(r.join("Data/deDE")).unwrap();
        std::fs::create_dir_all(r.join("Data/Content")).unwrap();
        std::fs::write(
            r.join("Data/deDE/realmlist.wtf"),
            b"set realmlist old.host\n",
        )
        .unwrap();
        let ro = r.join("Data/deDE/realmlist.wtf");
        let mut p = std::fs::metadata(&ro).unwrap().permissions();
        p.set_readonly(true);
        std::fs::set_permissions(&ro, p).unwrap();

        let rep = write_all(r, "127.0.0.1").unwrap();
        assert_eq!(rep.written.len(), 3, "{rep:?}");
        assert_eq!(rep.backed_up, vec!["Data\\deDE\\realmlist.wtf"]);
        assert_eq!(
            std::fs::read(r.join("realmlist.wtf")).unwrap(),
            b"set realmlist 127.0.0.1\r\n"
        );
        assert_eq!(
            std::fs::read(r.join("Data/enUS/realmlist.wtf")).unwrap(),
            b"set realmlist 127.0.0.1\r\n"
        );
        assert_eq!(std::fs::read(&ro).unwrap(), b"set realmlist 127.0.0.1\n");
        assert!(!r.join("Data/Content/realmlist.wtf").exists());
        let bk = r.join(".bronzebeard/realmlist-backups/Data__deDE__realmlist.wtf");
        assert_eq!(std::fs::read(&bk).unwrap(), b"set realmlist old.host\n");

        let rep = write_all(r, "127.0.0.1").unwrap();
        assert!(rep.written.is_empty() && rep.unchanged.len() == 3);
        let rep = write_all(r, "10.0.0.5").unwrap();
        assert!(rep.backed_up.is_empty(), "original backed up only once");
        assert_eq!(std::fs::read(&bk).unwrap(), b"set realmlist old.host\n");
        assert!(write_all(r, "bad host").is_err());
    }

    #[test]
    fn hard_linked_target_is_replaced_not_written_through() {
        let t = tempfile::tempdir().unwrap();
        let seed = t.path().join("seed.wtf");
        std::fs::write(&seed, b"set realmlist seed\r\n").unwrap();
        let r = t.path().join("p");
        std::fs::create_dir_all(r.join("Data/enUS")).unwrap();
        std::fs::hard_link(&seed, r.join("realmlist.wtf")).unwrap();
        write_all(&r, "h").unwrap();
        assert_eq!(std::fs::read(&seed).unwrap(), b"set realmlist seed\r\n");
        assert_eq!(
            std::fs::read(r.join("realmlist.wtf")).unwrap(),
            b"set realmlist h\r\n"
        );
    }
}
