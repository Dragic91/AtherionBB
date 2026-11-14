//! T-DL: downloader against the fault-injecting feed (§3.6).

use std::path::Path;
use std::sync::Arc;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::{Duration, Instant};

use bb_testkit::{Fault, FeedServer, det_bytes, sha256_hex};
use bb_update::Error;
use bb_update::download::{DownloadOptions, download_objects};
use bb_update::plan::ObjectReq;

const TOKEN: &str = "test-token-123";

struct Fx {
    _feed: tempfile::TempDir,
    dl: tempfile::TempDir,
    server: FeedServer,
    objs: Vec<(ObjectReq, Vec<u8>)>,
}

async fn fixture(sizes: &[usize]) -> Fx {
    let feed = tempfile::tempdir().unwrap();
    std::fs::create_dir_all(feed.path().join("objects")).unwrap();
    let mut objs = vec![];
    for (i, s) in sizes.iter().enumerate() {
        let data = det_bytes(1000 + i as u64, *s);
        let sha = sha256_hex(&data);
        std::fs::write(feed.path().join("objects").join(&sha), &data).unwrap();
        objs.push((
            ObjectReq {
                sha256: sha,
                size: *s as u64,
            },
            data,
        ));
    }
    let server = FeedServer::start(feed.path(), Some(TOKEN)).await;
    Fx {
        _feed: feed,
        dl: tempfile::tempdir().unwrap(),
        server,
        objs,
    }
}

impl Fx {
    fn opts(&self) -> DownloadOptions {
        let mut o = DownloadOptions::new(url::Url::parse(&self.server.url()).unwrap());
        o.token = Some(TOKEN.into());
        o.backoff_base = Duration::from_millis(5);
        o.stall_timeout = Duration::from_millis(400);
        o.first_byte_timeout = Duration::from_secs(5);
        o
    }
    fn reqs(&self) -> Vec<ObjectReq> {
        self.objs.iter().map(|(o, _)| o.clone()).collect()
    }
    fn assert_all_present(&self) {
        for (o, data) in &self.objs {
            let p = self.dl.path().join(format!("{}.obj", o.sha256));
            assert_eq!(&std::fs::read(&p).unwrap(), data);
            assert!(!self.dl.path().join(format!("{}.part", o.sha256)).exists());
        }
    }
    fn part(&self, i: usize) -> std::path::PathBuf {
        self.dl
            .path()
            .join(format!("{}.part", self.objs[i].0.sha256))
    }
    fn obj_path(&self, i: usize) -> String {
        format!("/objects/{}", self.objs[i].0.sha256)
    }
}

fn write_prefix(p: &Path, data: &[u8], n: usize) {
    std::fs::write(p, &data[..n]).unwrap();
}

#[tokio::test]
async fn parallel_download_respects_limit_and_auth_header() {
    let fx = fixture(&[60_000, 50_000, 40_000, 30_000, 20_000, 10_000]).await;
    fx.server.set_chunk_delay(Some(Duration::from_millis(15)));
    let mut o = fx.opts();
    o.parallel = 3;
    let r = download_objects(fx.dl.path(), &fx.reqs(), o).await.unwrap();
    fx.assert_all_present();
    assert_eq!(r.bytes_received, 210_000);
    let max = fx.server.max_inflight();
    assert!((2..=3).contains(&max), "max in flight {max}");
    assert!(
        fx.server
            .requests()
            .iter()
            .all(|r| r.authorization.as_deref() == Some("Bearer test-token-123"))
    );
}

/// P16.6 E2E-1: a full install (no seed) failed with "IO error at …/e3b0c442….obj: file not found" because a
/// zero-byte object never got a `.part` file to rename. The client release has empty files.
#[tokio::test]
async fn zero_byte_object_is_downloaded() {
    let fx = fixture(&[0, 5_000]).await;
    assert_eq!(
        fx.objs[0].0.sha256,
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    );
    download_objects(fx.dl.path(), &fx.reqs(), fx.opts())
        .await
        .unwrap();
    fx.assert_all_present();
    // and again (already complete objects are skipped, the empty one included)
    download_objects(fx.dl.path(), &fx.reqs(), fx.opts())
        .await
        .unwrap();
    fx.assert_all_present();
}

#[tokio::test]
async fn sequential_is_largest_first() {
    let fx = fixture(&[1_000, 9_000, 5_000]).await;
    let mut o = fx.opts();
    o.parallel = 1;
    download_objects(fx.dl.path(), &fx.reqs(), o).await.unwrap();
    let order: Vec<String> = fx.server.requests().into_iter().map(|r| r.path).collect();
    assert_eq!(order, vec![fx.obj_path(1), fx.obj_path(2), fx.obj_path(0)]);
    assert_eq!(fx.server.max_inflight(), 1);
}

#[tokio::test]
async fn resume_uses_range_and_rehashes_prefix() {
    let fx = fixture(&[100_000]).await;
    write_prefix(&fx.part(0), &fx.objs[0].1, 40_000);
    let r = download_objects(fx.dl.path(), &fx.reqs(), fx.opts())
        .await
        .unwrap();
    fx.assert_all_present();
    assert_eq!(r.resumed, 1);
    assert_eq!(r.bytes_received, 60_000);
    let reqs = fx.server.requests();
    assert_eq!(reqs[0].range.as_deref(), Some("bytes=40000-"));
    assert_eq!(reqs[0].status, 206);
}

#[tokio::test]
async fn corrupt_prefix_is_detected_and_restarted() {
    let fx = fixture(&[50_000]).await;
    let mut bad = fx.objs[0].1.clone();
    bad[10] ^= 0xFF;
    write_prefix(&fx.part(0), &bad, 20_000);
    download_objects(fx.dl.path(), &fx.reqs(), fx.opts())
        .await
        .unwrap();
    fx.assert_all_present();
    assert_eq!(
        fx.server.object_requests(),
        2,
        "resume, mismatch, then full restart"
    );
}

#[tokio::test]
async fn status_200_instead_of_206_restarts_at_zero() {
    let fx = fixture(&[50_000]).await;
    write_prefix(&fx.part(0), &fx.objs[0].1, 10_000);
    fx.server.add_fault("/objects/", Fault::IgnoreRange, 1);
    let r = download_objects(fx.dl.path(), &fx.reqs(), fx.opts())
        .await
        .unwrap();
    fx.assert_all_present();
    assert_eq!(r.bytes_received, 50_000);
    assert_eq!(r.resumed, 0);
}

#[tokio::test]
async fn bad_content_range_retries() {
    let fx = fixture(&[50_000]).await;
    write_prefix(&fx.part(0), &fx.objs[0].1, 10_000);
    fx.server.add_fault("/objects/", Fault::BadContentRange, 1);
    let r = download_objects(fx.dl.path(), &fx.reqs(), fx.opts())
        .await
        .unwrap();
    fx.assert_all_present();
    assert_eq!(r.retries, 1);
}

#[tokio::test]
async fn content_encoding_is_rejected() {
    let fx = fixture(&[5_000]).await;
    fx.server.add_fault("/objects/", Fault::ContentEncoding, 10);
    let e = download_objects(fx.dl.path(), &fx.reqs(), fx.opts())
        .await
        .unwrap_err();
    assert_eq!(e.code(), "feed_misconfigured", "{e}");
    assert_eq!(fx.server.object_requests(), 1, "no retry");
}

#[tokio::test]
async fn oversize_is_fatal() {
    let fx = fixture(&[5_000]).await;
    fx.server.add_fault("/objects/", Fault::Oversize(10), 10);
    let e = download_objects(fx.dl.path(), &fx.reqs(), fx.opts())
        .await
        .unwrap_err();
    assert!(matches!(e, Error::Oversize(_)), "{e}");
    assert!(!fx.part(0).exists());
}

#[tokio::test]
async fn stall_then_resume() {
    let fx = fixture(&[60_000]).await;
    fx.server
        .add_fault("/objects/", Fault::Stall(16_384, Duration::from_secs(3)), 1);
    let t = Instant::now();
    let r = download_objects(fx.dl.path(), &fx.reqs(), fx.opts())
        .await
        .unwrap();
    fx.assert_all_present();
    assert!(t.elapsed() < Duration::from_secs(3), "stall watchdog fired");
    let reqs = fx.server.requests();
    assert_eq!(reqs.len(), 2);
    assert_eq!(reqs[1].range.as_deref(), Some("bytes=16384-"));
    assert_eq!(r.resumed, 1);
}

#[tokio::test]
async fn truncated_body_resumes() {
    let fx = fixture(&[60_000]).await;
    fx.server.add_fault("/objects/", Fault::Truncate(25_000), 1);
    let r = download_objects(fx.dl.path(), &fx.reqs(), fx.opts())
        .await
        .unwrap();
    fx.assert_all_present();
    assert_eq!(r.resumed, 1);
}

#[tokio::test]
async fn server_errors_then_ok() {
    let fx = fixture(&[5_000]).await;
    fx.server.add_fault("/objects/", Fault::Status(503), 2);
    let r = download_objects(fx.dl.path(), &fx.reqs(), fx.opts())
        .await
        .unwrap();
    fx.assert_all_present();
    assert_eq!(r.retries, 2);
    fx.server.add_fault("/objects/", Fault::Status(429), 1);
}

#[tokio::test]
async fn persistent_5xx_gives_up_after_five_attempts() {
    let fx = fixture(&[5_000]).await;
    fx.server.add_fault("/objects/", Fault::Status(500), 100);
    let e = download_objects(fx.dl.path(), &fx.reqs(), fx.opts())
        .await
        .unwrap_err();
    assert!(
        matches!(e, Error::DownloadFailed { attempts: 5, .. }),
        "{e}"
    );
    assert_eq!(fx.server.object_requests(), 5);
}

#[tokio::test]
async fn unauthorized_is_fatal() {
    let fx = fixture(&[5_000]).await;
    let mut o = fx.opts();
    o.token = None;
    let e = download_objects(fx.dl.path(), &fx.reqs(), o)
        .await
        .unwrap_err();
    assert_eq!(e.code(), "login_required");
    assert_eq!(fx.server.object_requests(), 1);
    fx.server.add_fault("/objects/", Fault::Status(403), 1);
    let e = download_objects(fx.dl.path(), &fx.reqs(), fx.opts())
        .await
        .unwrap_err();
    assert_eq!(e.code(), "login_required");
}

#[tokio::test]
async fn missing_object_is_feed_incomplete() {
    let fx = fixture(&[5_000]).await;
    let mut reqs = fx.reqs();
    reqs.push(ObjectReq {
        sha256: "ab".repeat(32),
        size: 10,
    });
    let e = download_objects(fx.dl.path(), &reqs, fx.opts())
        .await
        .unwrap_err();
    assert_eq!(e.code(), "feed_incomplete");
}

#[tokio::test]
async fn redirect_is_refused() {
    let fx = fixture(&[5_000]).await;
    fx.server.add_fault("/objects/", Fault::Redirect, 1);
    let e = download_objects(fx.dl.path(), &fx.reqs(), fx.opts())
        .await
        .unwrap_err();
    assert_eq!(e.code(), "feed_misconfigured");
}

#[tokio::test]
async fn hash_mismatch_then_ok() {
    let fx = fixture(&[20_000]).await;
    fx.server
        .add_fault("/objects/", Fault::CorruptByte(1234), 1);
    let r = download_objects(fx.dl.path(), &fx.reqs(), fx.opts())
        .await
        .unwrap();
    fx.assert_all_present();
    assert_eq!(r.retries, 1);
    // second request started from zero, not resumed
    assert_eq!(fx.server.requests()[1].range, None);
}

#[tokio::test]
async fn hash_mismatch_forever_fails() {
    let fx = fixture(&[20_000]).await;
    fx.server.add_fault("/objects/", Fault::CorruptByte(5), 100);
    let e = download_objects(fx.dl.path(), &fx.reqs(), fx.opts())
        .await
        .unwrap_err();
    assert!(matches!(e, Error::DownloadFailed { .. }));
    assert!(
        !fx.dl
            .path()
            .join(format!("{}.obj", fx.objs[0].0.sha256))
            .exists()
    );
}

#[tokio::test]
async fn bandwidth_cap_is_respected() {
    let fx = fixture(&[200_000, 200_000]).await;
    let mut o = fx.opts();
    o.bandwidth_kbps = 256; // 262 144 B/s shared by both downloads
    o.parallel = 2;
    let t = Instant::now();
    download_objects(fx.dl.path(), &fx.reqs(), o).await.unwrap();
    let el = t.elapsed().as_secs_f64();
    fx.assert_all_present();
    // 400 000 B at 262 144 B/s minus the 64 KiB burst ≈ 1.28 s
    assert!(el >= 1.1, "elapsed {el}");
}

/// QoL "limit while playing" (audit L8): the shell swaps `bandwidth_live` on Play/exit; a running download
/// follows the new limit chunk by chunk (here: unlimited -> 128 KiB/s -> unlimited again).
#[tokio::test]
async fn live_bandwidth_limit_changes_a_running_download() {
    use std::sync::atomic::AtomicU32;
    let fx = fixture(&[1_000_000]).await;
    fx.server.set_chunk_delay(Some(Duration::from_millis(2)));
    let live = Arc::new(AtomicU32::new(0));
    let mut o = fx.opts();
    o.bandwidth_live = Some(live.clone());
    o.bandwidth_kbps = 0;
    let reqs = fx.reqs();
    let dir = fx.dl.path().to_path_buf();
    let t = Instant::now();
    let h = tokio::spawn(async move { download_objects(&dir, &reqs, o).await });
    tokio::time::sleep(Duration::from_millis(30)).await;
    live.store(128, Ordering::SeqCst); // "game started"
    tokio::time::sleep(Duration::from_millis(1200)).await;
    let mid = std::fs::metadata(fx.part(0))
        .map(|m| m.len())
        .unwrap_or(1_000_000);
    live.store(0, Ordering::SeqCst); // "game closed"
    h.await.unwrap().unwrap();
    let el = t.elapsed().as_secs_f64();
    fx.assert_all_present();
    // 1.2 s at 131 072 B/s (+ the bucket burst) cannot have finished 1 000 000 B; after the limit is lifted it does at once
    assert!(mid < 1_000_000, "limited part {mid}");
    assert!(el < 5.0, "finished after the limit was lifted ({el} s)");
}

#[tokio::test]
async fn pause_keeps_part_and_resume_finishes() {
    let fx = fixture(&[400_000]).await;
    fx.server.set_chunk_delay(Some(Duration::from_millis(10)));
    let o = fx.opts();
    let cancel = o.cancel.clone();
    let reqs = fx.reqs();
    let dir = fx.dl.path().to_path_buf();
    let h = tokio::spawn(async move { download_objects(&dir, &reqs, o).await });
    tokio::time::sleep(Duration::from_millis(150)).await;
    cancel.store(true, Ordering::SeqCst);
    let e = h.await.unwrap().unwrap_err();
    assert!(matches!(e, Error::Paused), "{e}");
    let partial = std::fs::metadata(fx.part(0)).unwrap().len();
    assert!(partial > 0 && partial < 400_000, "partial {partial}");
    fx.server.set_chunk_delay(None);
    let r = download_objects(fx.dl.path(), &fx.reqs(), fx.opts())
        .await
        .unwrap();
    fx.assert_all_present();
    assert_eq!(r.bytes_received, 400_000 - partial);
}

#[tokio::test]
async fn progress_events_are_emitted() {
    let fx = fixture(&[100_000, 50_000]).await;
    fx.server.set_chunk_delay(Some(Duration::from_millis(5)));
    let n = Arc::new(AtomicUsize::new(0));
    let last = Arc::new(std::sync::Mutex::new(0u64));
    // QoL "clear progress (speed, ETA, file, MB)", audit L8: some event mid-download carries all of them
    let full = Arc::new(AtomicUsize::new(0));
    let mut o = fx.opts();
    o.progress_interval = Duration::from_millis(20);
    let (n2, last2, full2) = (n.clone(), last.clone(), full.clone());
    o.progress = Some(Arc::new(move |p| {
        n2.fetch_add(1, Ordering::SeqCst);
        assert_eq!(p.bytes_total, 150_000);
        assert_eq!(p.files_total, 2);
        if p.bytes_done < p.bytes_total
            && p.rate_bps > 0.0
            && p.eta_sec.is_some()
            && !p.current.is_empty()
        {
            full2.fetch_add(1, Ordering::SeqCst);
        }
        *last2.lock().unwrap() = p.bytes_done;
    }));
    download_objects(fx.dl.path(), &fx.reqs(), o).await.unwrap();
    assert!(n.load(Ordering::SeqCst) >= 2);
    assert!(
        full.load(Ordering::SeqCst) >= 1,
        "speed + ETA + current file reported mid-download"
    );
    assert_eq!(*last.lock().unwrap(), 150_000);
}

#[tokio::test]
async fn complete_objects_are_not_downloaded_again() {
    let fx = fixture(&[5_000, 6_000]).await;
    download_objects(fx.dl.path(), &fx.reqs(), fx.opts())
        .await
        .unwrap();
    fx.server.clear_requests();
    download_objects(fx.dl.path(), &fx.reqs(), fx.opts())
        .await
        .unwrap();
    assert_eq!(fx.server.object_requests(), 0);
}
