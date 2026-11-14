//! Parallel, resumable object downloader with streaming SHA-256 (§3.6).

use std::io::{Read, Seek, SeekFrom, Write};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, AtomicU64, AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use reqwest::StatusCode;
use reqwest::header::{ACCEPT_ENCODING, AUTHORIZATION, CONTENT_ENCODING, CONTENT_RANGE, RANGE};
use serde::Serialize;
use sha2::{Digest, Sha256};
use tokio::sync::Semaphore;

use crate::error::{Error, IoCtx, Result};
use crate::plan::ObjectReq;

#[derive(Debug, Clone, Serialize, Default)]
#[serde(rename_all = "camelCase")]
pub struct Progress {
    pub phase: &'static str,
    pub bytes_done: u64,
    pub bytes_total: u64,
    pub files_done: usize,
    pub files_total: usize,
    pub rate_bps: f64,
    pub eta_sec: Option<u64>,
    pub current: Vec<String>,
}

pub type ProgressFn = Arc<dyn Fn(&Progress) + Send + Sync>;

#[derive(Clone)]
pub struct DownloadOptions {
    /// Feed root URL (with trailing slash); objects are at `<base>objects/<sha256>`.
    pub base_url: url::Url,
    pub token: Option<String>,
    /// `feedCaPin` (SHA-256 hex of a certificate the feed presents, §5); `None` = system roots.
    pub ca_pin: Option<String>,
    pub parallel: usize,
    /// 0 = unlimited (KiB/s = 1024 bytes per second).
    pub bandwidth_kbps: u32,
    /// When set, the limit is read from here on every chunk (0 = unlimited), so the caller can
    /// change it mid-download (e.g. "limit while playing"). Overrides `bandwidth_kbps`.
    pub bandwidth_live: Option<Arc<std::sync::atomic::AtomicU32>>,
    pub attempts: u32,
    pub backoff_base: Duration,
    pub connect_timeout: Duration,
    pub first_byte_timeout: Duration,
    pub stall_timeout: Duration,
    pub progress: Option<ProgressFn>,
    pub progress_interval: Duration,
    /// Set to pause: in-flight requests stop, `.part` files are kept.
    pub cancel: Arc<AtomicBool>,
}

impl DownloadOptions {
    pub fn new(base_url: url::Url) -> Self {
        Self {
            base_url,
            token: None,
            ca_pin: None,
            parallel: 4,
            bandwidth_kbps: 0,
            bandwidth_live: None,
            attempts: 5,
            backoff_base: Duration::from_secs(1),
            connect_timeout: Duration::from_secs(15),
            first_byte_timeout: Duration::from_secs(30),
            stall_timeout: Duration::from_secs(30),
            progress: None,
            progress_interval: Duration::from_millis(200),
            cancel: Arc::new(AtomicBool::new(false)),
        }
    }
}

#[derive(Debug, Clone, Default, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct DownloadReport {
    pub objects: usize,
    /// Bytes received over the network (resumed prefixes not counted).
    pub bytes_received: u64,
    pub resumed: usize,
    pub retries: u32,
    pub elapsed_ms: u128,
}

/// HTTP client shared by feed fetches and downloads: rustls (ring), no redirects, no proxy env,
/// system roots. With a `feedCaPin` use [`crate::tlspin::http_client`].
pub fn http_client(connect_timeout: Duration) -> Result<reqwest::Client> {
    crate::tlspin::http_client(connect_timeout, None)
}

/// The builder every feed / download client starts from.
pub(crate) fn base_builder(connect_timeout: Duration) -> reqwest::ClientBuilder {
    reqwest::Client::builder()
        .redirect(reqwest::redirect::Policy::none())
        .connect_timeout(connect_timeout)
        .no_proxy()
}

/// Shared token bucket (`bandwidthLimitKbps`).
struct Bucket {
    rate: f64,
    cap: f64,
    tokens: f64,
    last: Instant,
}

impl Bucket {
    /// Returns how long to wait before `n` bytes may be sent.
    fn take(&mut self, n: usize) -> Duration {
        let now = Instant::now();
        self.tokens =
            (self.tokens + now.duration_since(self.last).as_secs_f64() * self.rate).min(self.cap);
        self.last = now;
        self.tokens -= n as f64;
        if self.tokens >= 0.0 {
            Duration::ZERO
        } else {
            Duration::from_secs_f64(-self.tokens / self.rate)
        }
    }
}

struct Shared {
    client: reqwest::Client,
    opts: DownloadOptions,
    dir: PathBuf,
    bytes_done: AtomicU64,
    bytes_received: AtomicU64,
    files_done: AtomicUsize,
    resumed: AtomicUsize,
    retries: AtomicU64,
    current: Mutex<Vec<String>>,
    bucket: Option<tokio::sync::Mutex<Bucket>>,
}

enum Attempt {
    Fatal(Error),
    Retry(String),
}

impl From<Error> for Attempt {
    fn from(e: Error) -> Self {
        Attempt::Fatal(e)
    }
}

/// Download every object into `dir` as `<sha256>.obj`. Already complete objects are skipped.
pub async fn download_objects(
    dir: &Path,
    objects: &[ObjectReq],
    opts: DownloadOptions,
) -> Result<DownloadReport> {
    std::fs::create_dir_all(dir).ctx(dir)?;
    let started = Instant::now();
    let bucket = (opts.bandwidth_kbps > 0 || opts.bandwidth_live.is_some()).then(|| {
        let rate = (opts.bandwidth_kbps.max(1)) as f64 * 1024.0;
        tokio::sync::Mutex::new(Bucket {
            rate,
            cap: rate / 4.0,
            tokens: rate / 4.0,
            last: Instant::now(),
        })
    });
    let sh = Arc::new(Shared {
        client: crate::tlspin::http_client(opts.connect_timeout, opts.ca_pin.as_deref())?,
        opts: opts.clone(),
        dir: dir.to_path_buf(),
        bytes_done: AtomicU64::new(0),
        bytes_received: AtomicU64::new(0),
        files_done: AtomicUsize::new(0),
        resumed: AtomicUsize::new(0),
        retries: AtomicU64::new(0),
        current: Mutex::new(vec![]),
        bucket,
    });
    let total: u64 = objects.iter().map(|o| o.size).sum();
    let files_total = objects.len();

    // Progress ticker (EWMA over ~5 s).
    let ticker = sh.opts.progress.clone().map(|cb| {
        let sh = sh.clone();
        tokio::spawn(async move {
            let iv = sh.opts.progress_interval;
            let alpha = (iv.as_secs_f64() / 5.0).min(1.0);
            let mut last = sh.bytes_done.load(Ordering::Relaxed);
            let mut rate = 0.0f64;
            loop {
                tokio::time::sleep(iv).await;
                let done = sh.bytes_done.load(Ordering::Relaxed);
                let inst = (done - last.min(done)) as f64 / iv.as_secs_f64();
                rate += (inst - rate) * alpha;
                last = done;
                cb(&Progress {
                    phase: "downloading",
                    bytes_done: done,
                    bytes_total: total,
                    files_done: sh.files_done.load(Ordering::Relaxed),
                    files_total,
                    rate_bps: rate,
                    eta_sec: (rate > 1.0).then(|| ((total - done.min(total)) as f64 / rate) as u64),
                    current: sh.current.lock().unwrap().clone(),
                });
            }
        })
    });

    // Largest first (the plan already sorts; keep the guarantee here too).
    let mut order: Vec<ObjectReq> = objects.to_vec();
    order.sort_by(|a, b| b.size.cmp(&a.size).then(a.sha256.cmp(&b.sha256)));
    let sem = Arc::new(Semaphore::new(sh.opts.parallel.clamp(1, 8)));
    let mut set = tokio::task::JoinSet::new();
    for o in order {
        let sh = sh.clone();
        let sem = sem.clone();
        set.spawn(async move {
            let _permit = sem.acquire_owned().await.expect("semaphore open");
            if sh.opts.cancel.load(Ordering::SeqCst) {
                return Err(Error::Paused);
            }
            sh.current.lock().unwrap().push(o.sha256.clone());
            let r = fetch_one(&sh, &o).await;
            sh.current.lock().unwrap().retain(|s| s != &o.sha256);
            if r.is_ok() {
                sh.files_done.fetch_add(1, Ordering::SeqCst);
            }
            r
        });
    }
    let mut first_err: Option<Error> = None;
    while let Some(res) = set.join_next().await {
        let r = res.map_err(|e| Error::Internal(format!("download task: {e}")))?;
        if let Err(e) = r {
            if first_err.is_none() {
                // Stop the others; keep their .part files.
                sh.opts.cancel.store(true, Ordering::SeqCst);
                first_err = Some(e);
            } else if matches!(first_err, Some(Error::Paused)) && !matches!(e, Error::Paused) {
                first_err = Some(e);
            }
        }
    }
    if let Some(t) = ticker {
        t.abort();
    }
    if let Some(cb) = &sh.opts.progress {
        cb(&Progress {
            phase: "downloading",
            bytes_done: sh.bytes_done.load(Ordering::Relaxed),
            bytes_total: total,
            files_done: sh.files_done.load(Ordering::Relaxed),
            files_total,
            ..Default::default()
        });
    }
    if let Some(e) = first_err {
        return Err(e);
    }
    Ok(DownloadReport {
        objects: files_total,
        bytes_received: sh.bytes_received.load(Ordering::Relaxed),
        resumed: sh.resumed.load(Ordering::Relaxed),
        retries: sh.retries.load(Ordering::Relaxed) as u32,
        elapsed_ms: started.elapsed().as_millis(),
    })
}

fn backoff(base: Duration, attempt: u32) -> Duration {
    // 1, 2, 4, 8, 16 × base, ± 20 % jitter
    let mult = 1u32 << (attempt - 1).min(4);
    let nanos = uuid::Uuid::new_v4().as_u128() as u64;
    let jitter = 0.8 + (nanos % 1000) as f64 / 1000.0 * 0.4;
    base.mul_f64(mult as f64 * jitter)
}

async fn fetch_one(sh: &Shared, o: &ObjectReq) -> Result<()> {
    let obj = sh.dir.join(format!("{}.obj", o.sha256));
    if std::fs::metadata(&obj).is_ok_and(|m| m.len() == o.size) {
        sh.bytes_done.fetch_add(o.size, Ordering::Relaxed);
        return Ok(());
    }
    let mut last = String::new();
    for attempt in 1..=sh.opts.attempts {
        if sh.opts.cancel.load(Ordering::SeqCst) {
            return Err(Error::Paused);
        }
        match try_once(sh, o).await {
            Ok(()) => return Ok(()),
            Err(Attempt::Fatal(e)) => return Err(e),
            Err(Attempt::Retry(msg)) => {
                tracing::warn!(sha256 = %o.sha256, attempt, "download attempt failed: {msg}");
                last = msg;
                if attempt < sh.opts.attempts {
                    sh.retries.fetch_add(1, Ordering::Relaxed);
                    tokio::time::sleep(backoff(sh.opts.backoff_base, attempt)).await;
                }
            }
        }
    }
    Err(Error::DownloadFailed {
        sha256: o.sha256.clone(),
        attempts: sh.opts.attempts,
        last,
    })
}

fn hash_prefix(path: &Path, len: u64) -> Result<Sha256> {
    let mut f = std::fs::File::open(path).ctx(path)?;
    let mut h = Sha256::new();
    let mut buf = vec![0u8; 1 << 20];
    let mut left = len;
    while left > 0 {
        let want = left.min(buf.len() as u64) as usize;
        let n = f.read(&mut buf[..want]).ctx(path)?;
        if n == 0 {
            break;
        }
        h.update(&buf[..n]);
        left -= n as u64;
    }
    Ok(h)
}

async fn try_once(sh: &Shared, o: &ObjectReq) -> std::result::Result<(), Attempt> {
    let part = sh.dir.join(format!("{}.part", o.sha256));
    let obj = sh.dir.join(format!("{}.obj", o.sha256));
    let mut len = std::fs::metadata(&part).map(|m| m.len()).unwrap_or(0);
    if len > o.size {
        std::fs::remove_file(&part).ctx(&part)?;
        len = 0;
    }
    let mut hasher = if len > 0 {
        hash_prefix(&part, len)?
    } else {
        Sha256::new()
    };
    if len == o.size {
        // a zero-byte object never gets a .part from a response body: make the empty file here
        // (P16.6 E2E-1: a full install without a seed failed at the first empty file)
        if o.size == 0 && !part.exists() {
            std::fs::File::create(&part).ctx(&part)?;
        }
        return finish(sh, o, &part, &obj, hasher);
    }

    let url = sh
        .opts
        .base_url
        .join(&format!("objects/{}", o.sha256))
        .map_err(|e| Error::Internal(e.to_string()))?;
    let mut req = sh.client.get(url).header(ACCEPT_ENCODING, "identity");
    if let Some(t) = &sh.opts.token {
        req = req.header(AUTHORIZATION, format!("Bearer {t}"));
    }
    if len > 0 {
        req = req.header(RANGE, format!("bytes={len}-"));
    }
    let resp = match tokio::time::timeout(sh.opts.first_byte_timeout, req.send()).await {
        Err(_) => return Err(Attempt::Retry("no response (first-byte timeout)".into())),
        Ok(Err(e)) => {
            return Err(Attempt::Retry(format!(
                "request: {}",
                crate::tlspin::error_chain(&e)
            )));
        }
        Ok(Ok(r)) => r,
    };
    let status = resp.status();
    match status.as_u16() {
        200 => {
            if len > 0 {
                // Server ignored Range: restart at 0 with this body.
                len = 0;
                hasher = Sha256::new();
                std::fs::remove_file(&part).ctx(&part)?;
            }
        }
        206 => {
            let want = format!("bytes {}-{}/{}", len, o.size - 1, o.size);
            let got = resp
                .headers()
                .get(CONTENT_RANGE)
                .and_then(|v| v.to_str().ok())
                .unwrap_or("");
            if len == 0 || got != want {
                let _ = std::fs::remove_file(&part);
                return Err(Attempt::Retry(format!(
                    "bad Content-Range {got:?}, expected {want:?}"
                )));
            }
            sh.resumed.fetch_add(1, Ordering::Relaxed);
            sh.bytes_done.fetch_add(len, Ordering::Relaxed);
        }
        401 | 403 => return Err(Attempt::Fatal(Error::Auth(status.as_u16()))),
        404 => return Err(Attempt::Fatal(Error::FeedIncomplete(o.sha256.clone()))),
        300..=399 => {
            return Err(Attempt::Fatal(Error::FeedMisconfigured(format!(
                "redirect {status} (redirects are not allowed)"
            ))));
        }
        416 => {
            let _ = std::fs::remove_file(&part);
            return Err(Attempt::Retry("416 range not satisfiable".into()));
        }
        _ if status == StatusCode::TOO_MANY_REQUESTS || status.is_server_error() => {
            return Err(Attempt::Retry(format!("feed busy ({status})")));
        }
        _ => return Err(Attempt::Retry(format!("unexpected status {status}"))),
    }
    if let Some(enc) = resp.headers().get(CONTENT_ENCODING)
        && enc.as_bytes() != b"identity"
    {
        return Err(Attempt::Fatal(Error::FeedMisconfigured(format!(
            "Content-Encoding {:?} on objects/ (disable compression)",
            enc
        ))));
    }
    if let Some(cl) = resp.content_length()
        && len + cl > o.size
    {
        let _ = std::fs::remove_file(&part);
        return Err(Attempt::Fatal(Error::Oversize(o.sha256.clone())));
    }

    let mut f = std::fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(&part)
        .ctx(&part)?;
    f.seek(SeekFrom::End(0)).ctx(&part)?;
    let mut resp = resp;
    loop {
        if sh.opts.cancel.load(Ordering::SeqCst) {
            f.sync_all().ctx(&part)?;
            return Err(Attempt::Fatal(Error::Paused));
        }
        let chunk = match tokio::time::timeout(sh.opts.stall_timeout, resp.chunk()).await {
            Err(_) => {
                f.sync_all().ctx(&part)?;
                return Err(Attempt::Retry(
                    "stalled (no data for the stall timeout)".into(),
                ));
            }
            Ok(Err(e)) => {
                f.sync_all().ctx(&part)?;
                return Err(Attempt::Retry(format!("body: {e}")));
            }
            Ok(Ok(None)) => break,
            Ok(Ok(Some(c))) => c,
        };
        if len + chunk.len() as u64 > o.size {
            drop(f);
            let _ = std::fs::remove_file(&part);
            return Err(Attempt::Fatal(Error::Oversize(o.sha256.clone())));
        }
        if let Some(b) = &sh.bucket {
            let wait = {
                let mut g = b.lock().await;
                let kbps = match &sh.opts.bandwidth_live {
                    Some(l) => l.load(Ordering::Relaxed),
                    None => sh.opts.bandwidth_kbps,
                };
                if kbps == 0 {
                    g.last = Instant::now();
                    Duration::ZERO
                } else {
                    let rate = kbps as f64 * 1024.0;
                    if (rate - g.rate).abs() > f64::EPSILON {
                        g.rate = rate;
                        g.cap = rate / 4.0;
                        g.tokens = g.tokens.min(g.cap);
                    }
                    g.take(chunk.len())
                }
            };
            if !wait.is_zero() {
                tokio::time::sleep(wait).await;
            }
        }
        f.write_all(&chunk).ctx(&part)?;
        hasher.update(&chunk);
        len += chunk.len() as u64;
        sh.bytes_done
            .fetch_add(chunk.len() as u64, Ordering::Relaxed);
        sh.bytes_received
            .fetch_add(chunk.len() as u64, Ordering::Relaxed);
    }
    f.sync_all().ctx(&part)?;
    drop(f);
    if len < o.size {
        return Err(Attempt::Retry(format!(
            "connection closed at {len}/{} bytes",
            o.size
        )));
    }
    finish(sh, o, &part, &obj, hasher)
}

fn finish(
    sh: &Shared,
    o: &ObjectReq,
    part: &Path,
    obj: &Path,
    hasher: Sha256,
) -> std::result::Result<(), Attempt> {
    let got = hex::encode(hasher.finalize());
    if got != o.sha256 {
        std::fs::remove_file(part).ctx(part)?;
        // Undo progress for the bad bytes; the retry starts at 0.
        sh.bytes_done.fetch_sub(
            o.size.min(sh.bytes_done.load(Ordering::Relaxed)),
            Ordering::Relaxed,
        );
        return Err(Attempt::Retry(format!("hash mismatch (got {got})")));
    }
    std::fs::rename(part, obj).ctx(obj)?;
    Ok(())
}
