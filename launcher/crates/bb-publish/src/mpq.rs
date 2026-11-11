//! MPQ member listing for the `DBFilesClient\` rules (§4.4), via the pinned mpqcli v0.12.0 (D-017a).

use std::path::{Path, PathBuf};
use std::process::Command;

use crate::error::{PublishError, Result};

pub trait MpqLister {
    /// Member names of an archive (as stored, `\`-separated).
    fn list(&self, archive: &Path) -> Result<Vec<String>>;
    /// SHA-256 of one member's content.
    fn member_sha256(&self, archive: &Path, member: &str) -> Result<String>;
}

pub fn is_dbc_member(name: &str) -> bool {
    let n = name.replace('/', "\\").to_ascii_lowercase();
    n.starts_with("dbfilesclient\\")
}

/// The real tool: `mpqcli list <archive>` / `mpqcli extract -f <member> -o <dir> <archive>`.
/// UNVERIFIED against a real archive in this step (P16.3 tests use [`FakeMpq`]).
pub struct MpqCli {
    pub exe: PathBuf,
}

impl MpqLister for MpqCli {
    fn list(&self, archive: &Path) -> Result<Vec<String>> {
        let out = Command::new(&self.exe)
            .arg("list")
            .arg(archive)
            .output()
            .map_err(|e| PublishError::Io(format!("mpqcli: {e}")))?;
        if !out.status.success() {
            return Err(PublishError::Validation(format!(
                "mpqcli list {} failed: {}",
                archive.display(),
                String::from_utf8_lossy(&out.stderr)
            )));
        }
        Ok(String::from_utf8_lossy(&out.stdout)
            .lines()
            .map(|l| l.trim().to_string())
            .filter(|l| !l.is_empty())
            .collect())
    }

    fn member_sha256(&self, archive: &Path, member: &str) -> Result<String> {
        let dir = std::env::temp_dir().join(format!("bb-publish-mpq-{}", std::process::id()));
        std::fs::create_dir_all(&dir).map_err(|e| PublishError::Io(e.to_string()))?;
        let out = Command::new(&self.exe)
            .args(["extract", "-f", member, "-o"])
            .arg(&dir)
            .arg(archive)
            .output()
            .map_err(|e| PublishError::Io(format!("mpqcli: {e}")))?;
        if !out.status.success() {
            return Err(PublishError::Validation(format!(
                "mpqcli extract {member} failed"
            )));
        }
        let name = member.replace('\\', "/");
        let file = name.rsplit('/').next().unwrap_or(&name);
        let candidates = [dir.join(&name), dir.join(file)];
        for c in candidates {
            if c.is_file() {
                let h =
                    bb_update::fsx::sha256_file(&c).map_err(|e| PublishError::Io(e.to_string()))?;
                let _ = std::fs::remove_dir_all(&dir);
                return Ok(h);
            }
        }
        Err(PublishError::Io(format!(
            "mpqcli extracted nothing for {member}"
        )))
    }
}

/// Test double: a file starting with `FAKEMPQ\n` followed by `member<TAB>sha256` lines.
pub struct FakeMpq;

impl FakeMpq {
    pub fn bytes(members: &[(&str, &str)]) -> Vec<u8> {
        let mut s = String::from("FAKEMPQ\n");
        for (m, h) in members {
            s.push_str(&format!("{m}\t{h}\n"));
        }
        s.into_bytes()
    }

    fn read(archive: &Path) -> Result<Vec<(String, String)>> {
        let b = std::fs::read(archive).map_err(|e| PublishError::Io(e.to_string()))?;
        let s = String::from_utf8_lossy(&b);
        let mut lines = s.lines();
        if lines.next() != Some("FAKEMPQ") {
            return Ok(vec![]);
        }
        Ok(lines
            .filter_map(|l| l.split_once('\t'))
            .map(|(a, b)| (a.to_string(), b.to_string()))
            .collect())
    }
}

impl MpqLister for FakeMpq {
    fn list(&self, archive: &Path) -> Result<Vec<String>> {
        Ok(Self::read(archive)?.into_iter().map(|(m, _)| m).collect())
    }
    fn member_sha256(&self, archive: &Path, member: &str) -> Result<String> {
        Self::read(archive)?
            .into_iter()
            .find(|(m, _)| m == member)
            .map(|(_, h)| h)
            .ok_or_else(|| PublishError::Io(format!("no member {member}")))
    }
}
