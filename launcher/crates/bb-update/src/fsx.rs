//! Filesystem helpers: atomic JSON writes, hashing, fingerprints, rename with retry, links.

use std::fs::File;
use std::io::{Read, Write};
use std::path::{Path, PathBuf};
use std::time::Duration;

use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};

use crate::error::{Error, IoCtx, Result};

/// `root` + `a/b/c` (manifest path) → OS path.
pub fn rel_path(root: &Path, rel: &str) -> PathBuf {
    let mut p = root.to_path_buf();
    for s in rel.split('/') {
        p.push(s);
    }
    p
}

pub fn sha256_hex(data: &[u8]) -> String {
    hex::encode(Sha256::digest(data))
}

pub fn sha256_file(path: &Path) -> Result<String> {
    let mut f = File::open(path).ctx(path)?;
    let mut h = Sha256::new();
    let mut buf = vec![0u8; 1 << 20];
    loop {
        let n = f.read(&mut buf).ctx(path)?;
        if n == 0 {
            break;
        }
        h.update(&buf[..n]);
    }
    Ok(hex::encode(h.finalize()))
}

/// Default reader count for verify/seed hashing (§2.9: `min(4, cores)`).
pub fn hash_threads() -> usize {
    std::thread::available_parallelism()
        .map(|n| n.get())
        .unwrap_or(1)
        .clamp(1, 4)
}

/// Hash many files with `threads` readers. Result order = input order; unreadable → `None`.
pub fn sha256_files_parallel(paths: &[PathBuf], threads: usize) -> Vec<Option<String>> {
    use std::sync::atomic::{AtomicUsize, Ordering};
    let next = AtomicUsize::new(0);
    let out: Vec<std::sync::Mutex<Option<String>>> =
        paths.iter().map(|_| std::sync::Mutex::new(None)).collect();
    std::thread::scope(|s| {
        for _ in 0..threads.clamp(1, 16).min(paths.len().max(1)) {
            s.spawn(|| {
                loop {
                    let i = next.fetch_add(1, Ordering::Relaxed);
                    if i >= paths.len() {
                        break;
                    }
                    *out[i].lock().expect("slot") = sha256_file(&paths[i]).ok();
                }
            });
        }
    });
    out.into_iter()
        .map(|m| m.into_inner().expect("slot"))
        .collect()
}

/// Flush a directory entry (no-op on Windows, where rename is durable once the handle is flushed).
pub fn fsync_dir(_dir: &Path) -> Result<()> {
    #[cfg(unix)]
    {
        File::open(_dir).and_then(|d| d.sync_all()).ctx(_dir)?;
    }
    Ok(())
}

/// tmp → fsync → rename → fsync dir (§3.7: "All JSON written atomically").
pub fn atomic_write(path: &Path, bytes: &[u8]) -> Result<()> {
    let dir = path
        .parent()
        .ok_or_else(|| Error::Internal("no parent".into()))?;
    std::fs::create_dir_all(dir).ctx(dir)?;
    let tmp = path.with_extension(format!("tmp-{}", std::process::id()));
    {
        let mut f = File::create(&tmp).ctx(&tmp)?;
        f.write_all(bytes).ctx(&tmp)?;
        f.sync_all().ctx(&tmp)?;
    }
    std::fs::rename(&tmp, path).ctx(path)?;
    fsync_dir(dir)
}

pub fn atomic_write_json<T: Serialize>(path: &Path, v: &T) -> Result<()> {
    let mut b = serde_json::to_vec_pretty(v).map_err(|e| Error::Internal(e.to_string()))?;
    b.push(b'\n');
    atomic_write(path, &b)
}

/// File fingerprint for the fast path (§3.5): size, last-write time, change time, file id.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct Fingerprint {
    pub size: u64,
    pub mtime: i64,
    pub ctime: i64,
    pub file_id: String,
}

#[cfg(windows)]
pub fn fingerprint(path: &Path) -> Result<Fingerprint> {
    use std::os::windows::io::AsRawHandle;
    use windows_sys::Win32::Storage::FileSystem::{
        BY_HANDLE_FILE_INFORMATION, FILE_BASIC_INFO, FileBasicInfo, GetFileInformationByHandle,
        GetFileInformationByHandleEx,
    };
    let f = File::open(path).ctx(path)?;
    let h = f.as_raw_handle();
    // SAFETY: zeroed POD structs filled by the API; handle is valid while `f` lives.
    unsafe {
        let mut bi: FILE_BASIC_INFO = std::mem::zeroed();
        if GetFileInformationByHandleEx(
            h as _,
            FileBasicInfo,
            &mut bi as *mut _ as *mut _,
            std::mem::size_of::<FILE_BASIC_INFO>() as u32,
        ) == 0
        {
            return Err(std::io::Error::last_os_error()).ctx(path);
        }
        let mut hi: BY_HANDLE_FILE_INFORMATION = std::mem::zeroed();
        if GetFileInformationByHandle(h as _, &mut hi) == 0 {
            return Err(std::io::Error::last_os_error()).ctx(path);
        }
        let size = ((hi.nFileSizeHigh as u64) << 32) | hi.nFileSizeLow as u64;
        Ok(Fingerprint {
            size,
            mtime: bi.LastWriteTime,
            ctime: bi.ChangeTime,
            file_id: format!(
                "{:08x}-{:08x}{:08x}",
                hi.dwVolumeSerialNumber, hi.nFileIndexHigh, hi.nFileIndexLow
            ),
        })
    }
}

#[cfg(unix)]
pub fn fingerprint(path: &Path) -> Result<Fingerprint> {
    use std::os::unix::fs::MetadataExt;
    let m = std::fs::metadata(path).ctx(path)?;
    Ok(Fingerprint {
        size: m.len(),
        mtime: m.mtime() * 1_000_000_000 + m.mtime_nsec(),
        ctime: m.ctime() * 1_000_000_000 + m.ctime_nsec(),
        file_id: format!("{:x}-{:x}", m.dev(), m.ino()),
    })
}

/// Rename (same volume; `MoveFileExW` on Windows). A locked/denied source or target is retried
/// `retries` times with `delay` (§3.7: 3 × 500 ms), then reported as `Locked`.
pub fn rename_retry(from: &Path, to: &Path, retries: u32, delay: Duration) -> Result<()> {
    let mut attempt = 0;
    loop {
        match std::fs::rename(from, to) {
            Ok(()) => return Ok(()),
            Err(e) if is_lock_error(&e) && attempt < retries => {
                attempt += 1;
                std::thread::sleep(delay);
            }
            Err(e) if is_lock_error(&e) => return Err(Error::Locked(to.display().to_string())),
            Err(e) => return Err(e).ctx(from),
        }
    }
}

fn is_lock_error(e: &std::io::Error) -> bool {
    // ERROR_ACCESS_DENIED (5), ERROR_SHARING_VIOLATION (32), ERROR_LOCK_VIOLATION (33)
    matches!(e.raw_os_error(), Some(5) | Some(32) | Some(33))
        || e.kind() == std::io::ErrorKind::PermissionDenied
}

/// Hard link when allowed and supported, else copy. Returns true if a link was made.
pub fn link_or_copy(src: &Path, dst: &Path, allow_link: bool) -> Result<bool> {
    if let Some(d) = dst.parent() {
        std::fs::create_dir_all(d).ctx(d)?;
    }
    if dst.exists() {
        std::fs::remove_file(dst).ctx(dst)?;
    }
    if allow_link && std::fs::hard_link(src, dst).is_ok() {
        return Ok(true);
    }
    let tmp = dst.with_extension("copying");
    std::fs::copy(src, &tmp).ctx(src)?;
    std::fs::OpenOptions::new()
        .write(true)
        .open(&tmp)
        .and_then(|f| f.sync_all())
        .ctx(&tmp)?;
    std::fs::rename(&tmp, dst).ctx(dst)?;
    Ok(false)
}

/// Probe whether hard links work inside `dir`.
pub fn hard_links_work(dir: &Path) -> bool {
    let a = dir.join(format!(".probe-{}", uuid::Uuid::new_v4()));
    let b = a.with_extension("link");
    let ok = std::fs::create_dir_all(dir).is_ok()
        && std::fs::write(&a, b"probe").is_ok()
        && std::fs::hard_link(&a, &b).is_ok();
    let _ = std::fs::remove_file(&b);
    let _ = std::fs::remove_file(&a);
    ok
}

pub fn free_space(path: &Path) -> Result<u64> {
    let mut p = path;
    while !p.exists() {
        p = p
            .parent()
            .ok_or_else(|| Error::Internal("no existing ancestor".into()))?;
    }
    fs4::available_space(p).ctx(p)
}

/// Remove a directory if it exists and is empty; ignores "not empty" and "not found".
pub fn remove_dir_if_empty(p: &Path) {
    let _ = std::fs::remove_dir(p);
}

pub fn remove_file_if_exists(p: &Path) -> Result<()> {
    match std::fs::remove_file(p) {
        Ok(()) => Ok(()),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(()),
        Err(e) => Err(e).ctx(p),
    }
}

pub fn remove_dir_all_if_exists(p: &Path) -> Result<()> {
    match std::fs::remove_dir_all(p) {
        Ok(()) => Ok(()),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(()),
        Err(e) => Err(e).ctx(p),
    }
}
