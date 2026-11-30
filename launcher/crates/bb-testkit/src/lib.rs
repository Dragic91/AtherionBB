//! Test support for the Bronzebeard engine (LAUNCHER.md §6.4). Synthetic data only, never client files.
//!
//! - [`FeedServer`]: an in-process HTTP/1.1 static feed with bearer-token auth, Range support and
//!   fault injection (status codes, 200-instead-of-206, bad Content-Range, Content-Encoding,
//!   oversize, truncation, stalls, corrupt bytes, redirects), plus concurrency and request logs.
//! - [`FixtureFeed`]: builds signed releases into a feed directory without the publisher.
//! - [`tree_hashes`] / [`write_tree`] / [`det_bytes`]: deterministic trees and exact tree compare.

use std::collections::BTreeMap;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use bb_manifest::{FileEntry, Manifest, Origin};
use bb_sign::ed25519_dalek::SigningKey;
use sha2::{Digest, Sha256};
use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::net::{TcpListener, TcpStream};

pub fn sha256_hex(data: &[u8]) -> String {
    hex::encode(Sha256::digest(data))
}

/// Deterministic pseudo-random bytes (xorshift64*), so fixtures are reproducible.
pub fn det_bytes(seed: u64, len: usize) -> Vec<u8> {
    let mut x = seed.wrapping_mul(0x9E37_79B9_7F4A_7C15) | 1;
    let mut out = Vec::with_capacity(len);
    while out.len() < len {
        x ^= x >> 12;
        x ^= x << 25;
        x ^= x >> 27;
        let v = x.wrapping_mul(0x2545_F491_4F6C_DD1D);
        out.extend_from_slice(&v.to_le_bytes());
    }
    out.truncate(len);
    out
}

pub fn rel_path(root: &Path, rel: &str) -> PathBuf {
    let mut p = root.to_path_buf();
    for s in rel.split('/') {
        p.push(s);
    }
    p
}

/// Write `(relative path, bytes)` pairs below `root`.
pub fn write_tree(root: &Path, files: &[(&str, Vec<u8>)]) {
    for (rel, data) in files {
        let p = rel_path(root, rel);
        std::fs::create_dir_all(p.parent().unwrap()).unwrap();
        std::fs::write(p, data).unwrap();
    }
}

/// `relative path → sha256` of every file below `root`, skipping `.bronzebeard/`.
pub fn tree_hashes(root: &Path) -> BTreeMap<String, String> {
    let mut out = BTreeMap::new();
    if !root.exists() {
        return out;
    }
    for e in walkdir::WalkDir::new(root)
        .into_iter()
        .filter_entry(|e| e.file_name() != ".bronzebeard")
    {
        let e = e.unwrap();
        if e.file_type().is_file() {
            let rel = e
                .path()
                .strip_prefix(root)
                .unwrap()
                .to_string_lossy()
                .replace('\\', "/");
            out.insert(rel, sha256_hex(&std::fs::read(e.path()).unwrap()));
        }
    }
    out
}

/// Every directory below `root` (relative, '/'-separated), skipping `.bronzebeard/`.
pub fn tree_dirs(root: &Path) -> Vec<String> {
    let mut out = vec![];
    for e in walkdir::WalkDir::new(root)
        .min_depth(1)
        .into_iter()
        .filter_entry(|e| e.file_name() != ".bronzebeard")
    {
        let e = e.unwrap();
        if e.file_type().is_dir() {
            out.push(
                e.path()
                    .strip_prefix(root)
                    .unwrap()
                    .to_string_lossy()
                    .replace('\\', "/"),
            );
        }
    }
    out.sort();
    out
}

// ---------------------------------------------------------------------------------------------
// Fixture feed
// ---------------------------------------------------------------------------------------------

/// One file of a fixture release.
#[derive(Clone, Debug)]
pub struct FixFile {
    pub path: String,
    pub data: Vec<u8>,
    pub entry: FileEntry,
}

impl FixFile {
    pub fn new(path: &str, data: Vec<u8>) -> Self {
        let entry = FileEntry {
            path: path.into(),
            size: data.len() as u64,
            sha256: sha256_hex(&data),
            mode: None,
            optional: false,
            component: None,
            profile: None,
            origin: Origin::Own,
            linkable: None,
        };
        Self {
            path: path.into(),
            data,
            entry,
        }
    }
    pub fn mode(mut self, m: bb_manifest::Mode) -> Self {
        self.entry.mode = Some(m);
        self
    }
    pub fn profile(mut self, p: &[&str]) -> Self {
        self.entry.profile = Some(p.iter().map(|s| s.to_string()).collect());
        self
    }
    pub fn component(mut self, c: &str) -> Self {
        self.entry.optional = true;
        self.entry.component = Some(c.into());
        self
    }
    pub fn origin(mut self, o: Origin) -> Self {
        self.entry.origin = o;
        self
    }
}

/// Minimal valid manifest around a file list (sorted, with required files supplied by caller).
pub fn manifest_for(channel: &str, version: &str, sequence: u64, files: &[FixFile]) -> Manifest {
    let mut entries: Vec<FileEntry> = files.iter().map(|f| f.entry.clone()).collect();
    entries.sort_by(|a, b| a.path.as_bytes().cmp(b.path.as_bytes()));
    Manifest {
        schema: 1,
        product: bb_manifest::PRODUCT.into(),
        channel: channel.into(),
        version: version.into(),
        sequence,
        created_at: "2026-11-11T12:00:00Z".into(),
        expires_at: None,
        go_live: None,
        minimum_launcher_version: None,
        previous_version: None,
        rollback_of: None,
        requires: Default::default(),
        clear_cache: false,
        game_exe: None,
        notes: String::new(),
        components: vec![],
        files: entries,
        deletes: vec![],
    }
}

/// Builds a static feed directory: objects/, releases/<v>/manifest.json(+sig), channels/<ch>.json(+sig).
pub struct FixtureFeed {
    pub root: PathBuf,
    pub key: SigningKey,
    pub key_id: String,
}

impl FixtureFeed {
    pub fn new(root: &Path) -> Self {
        Self {
            root: root.to_path_buf(),
            key: bb_sign::generate_key(),
            key_id: "bb-feed-test".into(),
        }
    }

    pub fn trusted_keys(&self) -> bb_sign::TrustedKeys {
        let mut t = bb_sign::TrustedKeys::new();
        t.insert(&self.key_id, self.key.verifying_key());
        t
    }

    pub fn put_objects(&self, files: &[FixFile]) {
        let dir = self.root.join("objects");
        std::fs::create_dir_all(&dir).unwrap();
        for f in files {
            std::fs::write(dir.join(&f.entry.sha256), &f.data).unwrap();
        }
    }

    pub fn write_signed(&self, rel: &str, bytes: &[u8]) {
        let p = rel_path(&self.root, rel);
        std::fs::create_dir_all(p.parent().unwrap()).unwrap();
        std::fs::write(&p, bytes).unwrap();
        let sig = bb_sign::sign(bytes, &self.key, &self.key_id).to_json_bytes();
        std::fs::write(rel_path(&self.root, &format!("{rel}.sig")), sig).unwrap();
    }

    /// Publish a scheduled release (pre-download, §3.13): objects + `channels/<ch>.scheduled.json` only.
    pub fn schedule(&self, m: &Manifest, files: &[FixFile]) -> Vec<u8> {
        assert!(m.go_live.is_some(), "a scheduled release needs goLive");
        self.put_objects(files);
        let bytes = m.to_json_bytes();
        self.write_signed(&format!("channels/{}.scheduled.json", m.channel), &bytes);
        bytes
    }

    /// Publish a manifest: objects, release copy, channel pointer last. Returns the manifest bytes.
    pub fn publish(&self, m: &Manifest, files: &[FixFile]) -> Vec<u8> {
        self.put_objects(files);
        let bytes = m.to_json_bytes();
        self.write_signed(&format!("releases/{}/manifest.json", m.version), &bytes);
        self.write_signed(&format!("channels/{}.json", m.channel), &bytes);
        bytes
    }
}

// ---------------------------------------------------------------------------------------------
// HTTP feed server with fault injection
// ---------------------------------------------------------------------------------------------

#[derive(Clone, Debug)]
pub enum Fault {
    /// Reply with this status and an empty body.
    Status(u16),
    /// Ignore the Range header and send 200 with the full body.
    IgnoreRange,
    /// Send 206 with a Content-Range whose start is off by one.
    BadContentRange,
    /// Add `Content-Encoding: gzip` (body unchanged).
    ContentEncoding,
    /// Append this many extra bytes to the body.
    Oversize(usize),
    /// Declare the full length, send only this many body bytes, then close.
    Truncate(usize),
    /// Send this many body bytes, then go silent for the duration, then close.
    Stall(usize, Duration),
    /// Flip the byte at this absolute offset of the file.
    CorruptByte(usize),
    /// 302 to another path.
    Redirect,
}

#[derive(Clone, Debug)]
struct Rule {
    path_contains: String,
    fault: Fault,
    remaining: usize,
}

#[derive(Clone, Debug)]
pub struct RequestLog {
    pub path: String,
    pub range: Option<String>,
    pub authorization: Option<String>,
    pub status: u16,
}

struct Shared {
    root: PathBuf,
    token: Option<String>,
    rules: Mutex<Vec<Rule>>,
    log: Mutex<Vec<RequestLog>>,
    inflight: AtomicUsize,
    max_inflight: AtomicUsize,
    chunk_delay: Mutex<Option<Duration>>,
    /// `Date` header on every 200/206 (the feed's clock, pre-download go-live tests).
    date: Mutex<Option<String>>,
}

pub struct FeedServer {
    addr: std::net::SocketAddr,
    shared: Arc<Shared>,
    task: tokio::task::JoinHandle<()>,
}

impl Drop for FeedServer {
    fn drop(&mut self) {
        self.task.abort();
    }
}

impl FeedServer {
    /// Serve `root` on 127.0.0.1 (random port). With `token`, every path except
    /// `/launcher/`, `/news/`, `/keys/` requires `Authorization: Bearer <token>` (§1.3, §5).
    pub async fn start(root: &Path, token: Option<&str>) -> Self {
        let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
        let addr = listener.local_addr().unwrap();
        let shared = Arc::new(Shared {
            root: root.to_path_buf(),
            token: token.map(str::to_string),
            rules: Mutex::new(vec![]),
            log: Mutex::new(vec![]),
            inflight: AtomicUsize::new(0),
            max_inflight: AtomicUsize::new(0),
            chunk_delay: Mutex::new(None),
            date: Mutex::new(None),
        });
        let sh = shared.clone();
        let task = tokio::spawn(async move {
            loop {
                let Ok((sock, _)) = listener.accept().await else {
                    continue;
                };
                let sh = sh.clone();
                tokio::spawn(async move {
                    let _ = handle(sock, sh).await;
                });
            }
        });
        Self { addr, shared, task }
    }

    /// Base URL with trailing slash.
    pub fn url(&self) -> String {
        format!("http://{}/", self.addr)
    }

    /// Inject `fault` for the next `times` requests whose path contains `path_contains`.
    pub fn add_fault(&self, path_contains: &str, fault: Fault, times: usize) {
        self.shared.rules.lock().unwrap().push(Rule {
            path_contains: path_contains.into(),
            fault,
            remaining: times,
        });
    }

    pub fn clear_faults(&self) {
        self.shared.rules.lock().unwrap().clear();
    }

    /// Sleep between 8 KiB body chunks (makes concurrency and pause observable).
    /// Send `Date: <value>` (IMF-fixdate, e.g. `Fri, 20 Nov 2026 18:00:00 GMT`) on every file response.
    pub fn set_date(&self, d: Option<&str>) {
        *self.shared.date.lock().unwrap() = d.map(str::to_string);
    }

    pub fn set_chunk_delay(&self, d: Option<Duration>) {
        *self.shared.chunk_delay.lock().unwrap() = d;
    }

    pub fn requests(&self) -> Vec<RequestLog> {
        self.shared.log.lock().unwrap().clone()
    }

    pub fn clear_requests(&self) {
        self.shared.log.lock().unwrap().clear();
    }

    /// Highest number of concurrent `/objects/` responses seen.
    pub fn max_inflight(&self) -> usize {
        self.shared.max_inflight.load(Ordering::SeqCst)
    }

    pub fn object_requests(&self) -> usize {
        self.requests()
            .iter()
            .filter(|r| r.path.starts_with("/objects/"))
            .count()
    }
}

struct InflightGuard(Arc<Shared>);
impl Drop for InflightGuard {
    fn drop(&mut self) {
        self.0.inflight.fetch_sub(1, Ordering::SeqCst);
    }
}

async fn write_head(
    sock: &mut TcpStream,
    status: u16,
    headers: &[(String, String)],
) -> std::io::Result<()> {
    let reason = match status {
        200 => "OK",
        206 => "Partial Content",
        302 => "Found",
        401 => "Unauthorized",
        403 => "Forbidden",
        404 => "Not Found",
        416 => "Range Not Satisfiable",
        429 => "Too Many Requests",
        _ => "Status",
    };
    let mut s = format!("HTTP/1.1 {status} {reason}\r\nConnection: close\r\n");
    for (k, v) in headers {
        s.push_str(&format!("{k}: {v}\r\n"));
    }
    s.push_str("\r\n");
    sock.write_all(s.as_bytes()).await
}

async fn simple(sock: &mut TcpStream, status: u16) -> std::io::Result<()> {
    write_head(sock, status, &[("Content-Length".into(), "0".into())]).await
}

async fn handle(mut sock: TcpStream, sh: Arc<Shared>) -> std::io::Result<()> {
    let mut buf = Vec::with_capacity(2048);
    let mut tmp = [0u8; 2048];
    while !buf.windows(4).any(|w| w == b"\r\n\r\n") {
        let n = sock.read(&mut tmp).await?;
        if n == 0 || buf.len() > 16 * 1024 {
            return Ok(());
        }
        buf.extend_from_slice(&tmp[..n]);
    }
    let head = String::from_utf8_lossy(&buf).to_string();
    let mut lines = head.split("\r\n");
    let first = lines.next().unwrap_or("");
    let mut parts = first.split(' ');
    let _method = parts.next().unwrap_or("");
    let target = parts.next().unwrap_or("/");
    let path = target.split('?').next().unwrap_or("/").to_string();
    let mut headers = BTreeMap::new();
    for l in lines {
        if let Some((k, v)) = l.split_once(':') {
            headers.insert(k.trim().to_ascii_lowercase(), v.trim().to_string());
        }
    }
    let range = headers.get("range").cloned();
    let authorization = headers.get("authorization").cloned();
    let log = |status: u16| {
        sh.log.lock().unwrap().push(RequestLog {
            path: path.clone(),
            range: range.clone(),
            authorization: authorization.clone(),
            status,
        });
    };

    let public = ["/launcher/", "/news/", "/keys/"]
        .iter()
        .any(|p| path.starts_with(p));
    if let Some(tok) = &sh.token
        && !public
        && authorization.as_deref() != Some(&format!("Bearer {tok}"))
    {
        log(401);
        return simple(&mut sock, 401).await;
    }

    let fault = {
        let mut rules = sh.rules.lock().unwrap();
        let mut found = None;
        for r in rules.iter_mut() {
            if r.remaining > 0 && path.contains(&r.path_contains) {
                r.remaining -= 1;
                found = Some(r.fault.clone());
                break;
            }
        }
        found
    };
    if let Some(Fault::Status(code)) = fault {
        log(code);
        return simple(&mut sock, code).await;
    }
    if let Some(Fault::Redirect) = fault {
        log(302);
        return write_head(
            &mut sock,
            302,
            &[
                ("Location".into(), "/elsewhere".into()),
                ("Content-Length".into(), "0".into()),
            ],
        )
        .await;
    }

    if path.contains("..") || path.contains('\\') {
        log(400);
        return simple(&mut sock, 400).await;
    }
    let file = rel_path(&sh.root, path.trim_start_matches('/'));
    let Ok(mut data) = std::fs::read(&file) else {
        log(404);
        return simple(&mut sock, 404).await;
    };
    if let Some(Fault::CorruptByte(i)) = fault
        && i < data.len()
    {
        data[i] ^= 0xFF;
    }
    let size = data.len();

    let is_object = path.starts_with("/objects/");
    let mut guard = if is_object {
        let now = sh.inflight.fetch_add(1, Ordering::SeqCst) + 1;
        sh.max_inflight.fetch_max(now, Ordering::SeqCst);
        Some(InflightGuard(sh.clone()))
    } else {
        None
    };

    // Range: "bytes=N-" or "bytes=N-M"
    let mut start = 0usize;
    let mut end = size; // exclusive
    let mut status = 200;
    if let Some(r) = &range
        && !matches!(fault, Some(Fault::IgnoreRange))
        && let Some(spec) = r.strip_prefix("bytes=")
    {
        let (a, b) = spec.split_once('-').unwrap_or((spec, ""));
        let a: usize = a.parse().unwrap_or(0);
        let b: usize = if b.is_empty() {
            size.saturating_sub(1)
        } else {
            b.parse().unwrap_or(size)
        };
        if a >= size {
            log(416);
            return write_head(
                &mut sock,
                416,
                &[
                    ("Content-Range".into(), format!("bytes */{size}")),
                    ("Content-Length".into(), "0".into()),
                ],
            )
            .await;
        }
        start = a;
        end = (b + 1).min(size);
        status = 206;
    }
    let mut body = data[start..end].to_vec();
    let mut hdrs: Vec<(String, String)> = vec![
        ("Accept-Ranges".into(), "bytes".into()),
        (
            "Cache-Control".into(),
            if is_object {
                "public, max-age=31536000, immutable".into()
            } else {
                "no-store".into()
            },
        ),
    ];
    if status == 206 {
        let s = if matches!(fault, Some(Fault::BadContentRange)) {
            start + 1
        } else {
            start
        };
        hdrs.push((
            "Content-Range".into(),
            format!("bytes {s}-{}/{size}", end - 1),
        ));
    }
    if matches!(fault, Some(Fault::ContentEncoding)) {
        hdrs.push(("Content-Encoding".into(), "gzip".into()));
    }
    if let Some(Fault::Oversize(n)) = fault {
        body.extend(std::iter::repeat_n(0xAAu8, n));
    }
    hdrs.push(("Content-Length".into(), body.len().to_string()));
    if let Some(d) = sh.date.lock().unwrap().clone() {
        hdrs.push(("Date".into(), d));
    }
    log(status);
    write_head(&mut sock, status, &hdrs).await?;

    let send_limit = match fault {
        Some(Fault::Truncate(n)) => n.min(body.len()),
        Some(Fault::Stall(n, _)) => n.min(body.len()),
        _ => body.len(),
    };
    let delay = *sh.chunk_delay.lock().unwrap();
    let chunks: Vec<&[u8]> = body[..send_limit].chunks(8192).collect();
    let last = chunks.len().saturating_sub(1);
    for (i, chunk) in chunks.iter().enumerate() {
        if i == last && send_limit == body.len() {
            // The client cannot finish before this point, so the in-flight count never overlaps.
            guard.take();
        }
        sock.write_all(chunk).await?;
        if let Some(d) = delay
            && i != last
        {
            tokio::time::sleep(d).await;
        }
    }
    drop(guard);
    if let Some(Fault::Stall(_, d)) = fault {
        sock.flush().await?;
        tokio::time::sleep(d).await;
    }
    sock.flush().await?;
    let _ = sock.shutdown().await;
    Ok(())
}
