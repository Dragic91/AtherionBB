//! Diagnostics export (§2.12): a redacted zip the user saves by hand; nothing is uploaded.
//! `preview()` lists the exact contents first; `export()` writes the same entries.

use std::path::{Path, PathBuf};

use serde::Serialize;

use crate::error::Result;

#[derive(Debug, Clone)]
pub struct DiagProfile {
    pub id: String,
    pub root: PathBuf,
}

#[derive(Debug, Clone)]
pub struct DiagInput {
    pub log_dir: PathBuf,
    /// Settings JSON as stored (settings.json never holds secrets; redacted again anyway).
    pub settings_json: String,
    pub profiles: Vec<DiagProfile>,
    /// Free-form lines: launcher version, release versions, feed / realm reachability.
    pub facts: Vec<(String, String)>,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct DiagEntry {
    pub name: String,
    pub bytes: u64,
}

/// Remove anything that looks like a secret: `Bearer <x>`, `token`/`password`/`secret` values.
pub fn redact(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    for line in text.split_inclusive('\n') {
        let mut l = line.to_string();
        let lower = l.to_ascii_lowercase();
        if let Some(i) = lower.find("bearer ") {
            let end = l[i + 7..]
                .find(|c: char| c.is_whitespace() || c == '"' || c == '\'')
                .map(|e| i + 7 + e)
                .unwrap_or(l.len());
            l.replace_range(i + 7..end, "[redacted]");
        }
        for key in ["token", "password", "secret", "passphrase"] {
            let lower = l.to_ascii_lowercase();
            if let Some(i) = lower.find(&format!("\"{key}\""))
                && let Some(colon) = l[i..].find(':')
            {
                let s = i + colon + 1;
                let end = l[s..]
                    .find([',', '}', '\n'])
                    .map(|e| s + e)
                    .unwrap_or(l.len());
                l.replace_range(s..end, " \"[redacted]\"");
            }
        }
        out.push_str(&l);
    }
    out
}

fn newest(dir: &Path, n: usize) -> Vec<PathBuf> {
    let mut v: Vec<(PathBuf, std::time::SystemTime)> = std::fs::read_dir(dir)
        .map(|rd| {
            rd.flatten()
                .filter_map(|e| {
                    let m = e.metadata().ok()?;
                    let t = m.modified().ok()?;
                    m.is_file().then(|| (e.path(), t))
                })
                .collect()
        })
        .unwrap_or_default();
    v.sort_by_key(|a| std::cmp::Reverse(a.1));
    v.into_iter().take(n).map(|x| x.0).collect()
}

/// Build all entries (name → bytes). Text entries are redacted; binaries from `Errors\`
/// (crash dumps) are capped at 8 MiB each.
pub fn collect(input: &DiagInput) -> Vec<(String, Vec<u8>)> {
    let mut e: Vec<(String, Vec<u8>)> = vec![];
    let txt = |b: Vec<u8>| redact(&String::from_utf8_lossy(&b)).into_bytes();
    for p in newest(&input.log_dir, 3) {
        if let Ok(b) = std::fs::read(&p) {
            e.push((
                format!(
                    "logs/{}",
                    p.file_name().unwrap_or_default().to_string_lossy()
                ),
                txt(b),
            ));
        }
    }
    e.push((
        "settings.json".into(),
        redact(&input.settings_json).into_bytes(),
    ));
    let si = crate::system::info();
    let mut summary = format!(
        "Bronzebeard diagnostics {}\nos: {} (build {})\ncpu: {} x{}\nram: {} MiB\n",
        crate::stamp(),
        si.os,
        si.os_build,
        si.cpu,
        si.logical_cpus,
        si.ram_bytes / (1024 * 1024)
    );
    for g in &si.gpus {
        summary.push_str(&format!("gpu: {g}\n"));
    }
    for (k, v) in &input.facts {
        summary.push_str(&format!("{k}: {v}\n"));
    }
    for p in &input.profiles {
        let meta = p.root.join(bb_update::state::META_DIR);
        let free = bb_update::fsx::free_space(&p.root).ok();
        summary.push_str(&format!(
            "profile {}: {} (free {} MiB)\n",
            p.id,
            p.root.display(),
            free.map(|f| f / (1024 * 1024)).unwrap_or(0)
        ));
        for f in [
            "state.json",
            "transaction.json",
            "last-verify.json",
            "last-play.json",
        ] {
            if let Ok(b) = std::fs::read(meta.join(f)) {
                e.push((format!("profiles/{}/{f}", p.id), txt(b)));
            }
        }
        for sub in ["Errors", "Logs"] {
            for f in newest(&p.root.join(sub), 3) {
                if let Ok(mut b) = std::fs::read(&f) {
                    b.truncate(8 << 20);
                    let name = format!(
                        "profiles/{}/{sub}/{}",
                        p.id,
                        f.file_name().unwrap_or_default().to_string_lossy()
                    );
                    let is_text = f.extension().is_some_and(|x| {
                        matches!(
                            x.to_string_lossy().to_ascii_lowercase().as_str(),
                            "txt" | "log"
                        )
                    });
                    e.push((name, if is_text { txt(b) } else { b }));
                }
            }
        }
    }
    e.insert(0, ("summary.txt".into(), summary.into_bytes()));
    e
}

pub fn preview(input: &DiagInput) -> Vec<DiagEntry> {
    collect(input)
        .into_iter()
        .map(|(name, b)| DiagEntry {
            name,
            bytes: b.len() as u64,
        })
        .collect()
}

/// Write `Bronzebeard-diagnostics-<ts>.zip` into `dest_dir` (the Desktop by default).
pub fn export(input: &DiagInput, dest_dir: &Path) -> Result<PathBuf> {
    let mut z = crate::zip::ZipWriter::new();
    for (n, b) in collect(input) {
        z.add(&n, &b)?;
    }
    let out = dest_dir.join(format!("Bronzebeard-diagnostics-{}.zip", crate::stamp()));
    crate::replace_file(&out, &z.finish())?;
    Ok(out)
}

/// The 10-line clipboard summary ("Copy summary").
pub fn summary_text(input: &DiagInput) -> String {
    let c = collect(input);
    String::from_utf8_lossy(&c[0].1)
        .lines()
        .take(10)
        .collect::<Vec<_>>()
        .join("\n")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn redaction() {
        let s = redact("Authorization: Bearer abc.def-123 ok\n{\"token\": \"xyz\", \"a\": 1}\n");
        assert!(!s.contains("abc.def-123") && !s.contains("xyz"), "{s}");
        assert!(s.contains("Bearer [redacted]") && s.contains("\"a\": 1"));
    }

    #[test]
    fn export_contains_expected_entries_and_no_secret() {
        let t = tempfile::tempdir().unwrap();
        let logs = t.path().join("logs");
        std::fs::create_dir_all(&logs).unwrap();
        for i in 0..5 {
            std::fs::write(
                logs.join(format!("launcher-2026111{i}.jsonl")),
                format!("{{\"msg\":\"Bearer secret{i}\"}}\n"),
            )
            .unwrap();
            std::thread::sleep(std::time::Duration::from_millis(15));
        }
        let root = t.path().join("p");
        std::fs::create_dir_all(root.join(".bronzebeard")).unwrap();
        std::fs::write(
            root.join(".bronzebeard/state.json"),
            b"{\"version\":\"1.0.0\"}",
        )
        .unwrap();
        std::fs::create_dir_all(root.join("Errors")).unwrap();
        std::fs::write(root.join("Errors/crash.txt"), b"ACCESS_VIOLATION").unwrap();
        let input = DiagInput {
            log_dir: logs,
            settings_json: "{\"channel\":\"test\"}".into(),
            profiles: vec![DiagProfile {
                id: "pristine".into(),
                root,
            }],
            facts: vec![("launcher".into(), "0.1.0".into())],
        };
        let names: Vec<String> = preview(&input).into_iter().map(|e| e.name).collect();
        assert_eq!(names[0], "summary.txt");
        assert_eq!(
            names.iter().filter(|n| n.starts_with("logs/")).count(),
            3,
            "last 3 logs"
        );
        assert!(names.contains(&"profiles/pristine/state.json".to_string()));
        assert!(names.contains(&"profiles/pristine/Errors/crash.txt".to_string()));
        let out = export(&input, t.path()).unwrap();
        let entries = crate::zip::read_all(&std::fs::read(out).unwrap()).unwrap();
        for (n, b) in &entries {
            assert!(!String::from_utf8_lossy(b).contains("secret4"), "{n} leaks");
        }
        assert!(summary_text(&input).lines().count() <= 10);
    }
}
