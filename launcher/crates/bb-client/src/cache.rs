//! `Cache\` clear (§2.6 step 4): refused if the tree holds a junction or symlink (a link could
//! point outside the profile).

use std::path::Path;

use serde::Serialize;

use crate::error::{ClientError, Result};

#[derive(Debug, Clone, Default, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct CacheReport {
    pub existed: bool,
    pub files: usize,
    pub bytes: u64,
}

#[cfg(windows)]
fn is_reparse(md: &std::fs::Metadata) -> bool {
    use std::os::windows::fs::MetadataExt;
    md.file_attributes() & 0x400 != 0
}
#[cfg(not(windows))]
fn is_reparse(_md: &std::fs::Metadata) -> bool {
    false
}

pub fn clear(root: &Path) -> Result<CacheReport> {
    let c = root.join("Cache");
    let md = match std::fs::symlink_metadata(&c) {
        Err(_) => return Ok(CacheReport::default()),
        Ok(m) => m,
    };
    if md.file_type().is_symlink() || is_reparse(&md) || !md.is_dir() {
        return Err(ClientError::new(
            "cache_reparse",
            "Cache is a link or not a folder; not touched",
        ));
    }
    let mut rep = CacheReport {
        existed: true,
        ..Default::default()
    };
    for e in walkdir::WalkDir::new(&c).follow_links(false) {
        let e = e.map_err(|x| ClientError::new("io", x.to_string()))?;
        let m = std::fs::symlink_metadata(e.path()).map_err(|x| ClientError::io(e.path(), x))?;
        if m.file_type().is_symlink() || is_reparse(&m) {
            return Err(ClientError::new(
                "cache_reparse",
                format!("{} is a link; Cache not cleared", e.path().display()),
            ));
        }
        if m.is_file() {
            rep.files += 1;
            rep.bytes += m.len();
        }
    }
    std::fs::remove_dir_all(&c).map_err(|e| ClientError::io(&c, e))?;
    Ok(rep)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn clears_and_refuses_links() {
        let t = tempfile::tempdir().unwrap();
        let r = t.path().join("p");
        assert!(!clear(&r).unwrap().existed);
        std::fs::create_dir_all(r.join("Cache").join("WDB").join("enUS")).unwrap();
        std::fs::write(
            r.join("Cache")
                .join("WDB")
                .join("enUS")
                .join("itemcache.wdb"),
            b"1234",
        )
        .unwrap();
        let rep = clear(&r).unwrap();
        assert_eq!((rep.files, rep.bytes), (1, 4));
        assert!(!r.join("Cache").exists());

        #[cfg(windows)]
        {
            let outside = t.path().join("outside");
            std::fs::create_dir_all(&outside).unwrap();
            std::fs::write(outside.join("keep.txt"), b"k").unwrap();
            std::fs::create_dir_all(r.join("Cache")).unwrap();
            let st = std::process::Command::new("cmd")
                .args(["/C", "mklink", "/J"])
                .arg(r.join("Cache").join("j"))
                .arg(&outside)
                .output()
                .unwrap();
            assert!(st.status.success());
            assert_eq!(clear(&r).unwrap_err().code, "cache_reparse");
            assert!(outside.join("keep.txt").exists());
        }
    }
}
