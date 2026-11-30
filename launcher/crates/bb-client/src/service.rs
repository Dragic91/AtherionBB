//! Engine façade used by the Tauri shell and the `bb-launch` CLI: fetch + verify the release,
//! plan / download / apply (update, repair, verify, adopt, full install), the Play sequence
//! (§2.6), realm reachability, uninstall. Blocking work runs on `spawn_blocking`.

use std::collections::{BTreeSet, HashSet};
use std::path::{Path, PathBuf};
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, AtomicU32};
use std::time::Duration;

use bb_manifest::Manifest;
use bb_sign::TrustedKeys;
use bb_update::apply::{self, ApplyOptions, Recovery};
use bb_update::download::{self, DownloadOptions, DownloadReport, Progress, ProgressFn};
use bb_update::plan::{self, GraphicsToggles, Plan, PlanInput, PlanMode};
use bb_update::state::{Meta, State};
use bb_update::trust::{Request, TrustStore};
use serde::Serialize;

use crate::error::{ClientError, Result};

/// Where the feed is and how to authenticate (§2.3 owner bootstrap: pasted device token).
#[derive(Debug, Clone)]
pub struct FeedConfig {
    pub url: url::Url,
    pub token: Option<String>,
    pub channel: String,
    pub pinned: Option<String>,
    /// `feedCaPin` (LAUNCHER.md §2.8 / §5, `bb_update::tlspin`): every feed fetch and object download of
    /// this feed (and of its launcher-art sub-feed) accepts only a TLS chain holding this certificate.
    pub ca_pin: Option<String>,
}

/// Feed URL rule: https anywhere; plain http only for loopback or a private LAN / tailnet
/// address (the owner's LAN feed before TLS is set up, §5). No credentials, query or fragment.
pub fn feed_url_ok(s: &str) -> bool {
    let Ok(u) = url::Url::parse(s) else {
        return false;
    };
    if !u.username().is_empty()
        || u.password().is_some()
        || u.query().is_some()
        || u.fragment().is_some()
    {
        return false;
    }
    match u.scheme() {
        "https" => u.host_str().is_some(),
        "http" => match u.host() {
            Some(url::Host::Ipv4(ip)) => {
                ip.is_loopback() || ip.is_private() || {
                    let o = ip.octets();
                    o[0] == 100 && (64..128).contains(&o[1]) // tailnet CGNAT range
                }
            }
            Some(url::Host::Domain(d)) => d.eq_ignore_ascii_case("localhost"),
            Some(url::Host::Ipv6(ip)) => ip.is_loopback(),
            None => false,
        },
        _ => false,
    }
}

/// Trust anchors + the anti-rollback store + the offline manifest cache.
#[derive(Clone)]
pub struct Engine {
    pub keys: TrustedKeys,
    /// `%APPDATA%\Bronzebeard\Launcher\trust.json`.
    pub trust_file: PathBuf,
    /// `%APPDATA%\Bronzebeard\Launcher\manifests\` (last verified manifest per channel).
    pub cache_dir: PathBuf,
    /// Expected manifest product (`None` = the game client; the launcher-art layer sets `ART_PRODUCT`, D-036).
    pub product: Option<String>,
}

/// A verified release manifest with its exact bytes.
#[derive(Debug, Clone)]
pub struct Release {
    pub manifest: Manifest,
    pub bytes: Vec<u8>,
    pub sig: Vec<u8>,
    pub offline: bool,
}

/// The channel's current release plus the scheduled one (pre-download, LAUNCHER.md §3.13).
#[derive(Debug, Clone)]
pub struct Fetched {
    /// What to install now: the channel pointer, or the scheduled release once its `goLive` has passed.
    pub current: Release,
    /// A scheduled release that is not live yet (pre-download candidate).
    pub upcoming: Option<Release>,
    /// The feed answered for the scheduled pointer (found, absent or ignored); false when that request
    /// failed, so a pre-download is not discarded on a network error.
    pub scheduled_checked: bool,
}

impl Engine {
    pub fn new(keys: TrustedKeys, config_dir: &Path) -> Self {
        Self {
            keys,
            trust_file: config_dir.join("trust.json"),
            cache_dir: config_dir.join("manifests"),
            product: None,
        }
    }

    fn cache_name(feed: &FeedConfig) -> String {
        match &feed.pinned {
            Some(v) => format!("release-{v}"),
            None => format!("channel-{}", feed.channel),
        }
    }

    /// Fetch, verify signature + anti-rollback, persist `trust.json`, cache for offline use. Returns the
    /// release to install now: once a scheduled release's `goLive` has passed, that release (§3.13).
    pub async fn fetch(&self, feed: &FeedConfig) -> Result<Release> {
        Ok(self.fetch_full(feed).await?.current)
    }

    /// [`Self::fetch`] plus the scheduled release (§3.13). A pinned version or the launcher-art sub-feed has none.
    /// "Now" for `goLive` is the earlier of this PC's clock and the feed's `Date` header, so a clock set
    /// forward never applies a release early. The scheduled pointer's own failures never fail the fetch.
    pub async fn fetch_full(&self, feed: &FeedConfig) -> Result<Fetched> {
        let mut client = bb_update::feed::FeedClient::with_ca_pin(
            feed.url.clone(),
            feed.token.clone(),
            feed.ca_pin.as_deref(),
        )?;
        client.product = self.product.clone();
        let mut trust = TrustStore::load(&self.trust_file)?;
        let req = match &feed.pinned {
            Some(v) => Request::Pinned {
                channel: &feed.channel,
                version: v,
            },
            None => Request::Channel(&feed.channel),
        };
        let rel = match &req {
            Request::Channel(c) => format!("channels/{c}.json"),
            Request::Pinned { version, .. } => format!("releases/{version}/manifest.json"),
        };
        let local = time::OffsetDateTime::now_utc();
        let (m, bytes) = client
            .fetch_manifest(req, &self.keys, &mut trust, local)
            .await?;
        let sig = client.get(&format!("{rel}.sig")).await?;
        let mut current = Release {
            manifest: m,
            bytes,
            sig,
            offline: false,
        };
        let mut upcoming = None;
        let mut scheduled_checked = false;
        if feed.pinned.is_none() && self.product.is_none() {
            match client
                .fetch_scheduled(&current.manifest, &self.keys, &mut trust, local)
                .await
            {
                Ok(None) => scheduled_checked = true,
                Ok(Some(s)) => {
                    scheduled_checked = true;
                    let now = bb_update::predownload::effective_now(local, s.server_time);
                    let r = Release {
                        manifest: s.manifest,
                        bytes: s.bytes,
                        sig: s.sig,
                        offline: false,
                    };
                    match bb_update::predownload::select(Some(&r.manifest), now) {
                        bb_update::predownload::Selection::ScheduledLive => {
                            tracing::info!(
                                version = r.manifest.version,
                                "scheduled release is live"
                            );
                            current = r;
                        }
                        _ => upcoming = Some(r),
                    }
                }
                Err(e) => tracing::warn!(code = e.code(), "scheduled release ignored: {e}"),
            }
        }
        trust.save(&self.trust_file)?;
        let name = Self::cache_name(feed);
        bb_update::fsx::atomic_write(&self.cache_dir.join(format!("{name}.json")), &current.bytes)?;
        bb_update::fsx::atomic_write(
            &self.cache_dir.join(format!("{name}.json.sig")),
            &current.sig,
        )?;
        Ok(Fetched {
            current,
            upcoming,
            scheduled_checked,
        })
    }

    /// Last verified manifest (offline mode): signature re-checked, sequence not raised.
    pub fn cached(&self, feed: &FeedConfig) -> Result<Release> {
        let name = Self::cache_name(feed);
        let bytes = std::fs::read(self.cache_dir.join(format!("{name}.json"))).map_err(|_| {
            ClientError::new("offline_no_cache", "feed unreachable and no cached release")
        })?;
        let sig = std::fs::read(self.cache_dir.join(format!("{name}.json.sig")))
            .map_err(|_| ClientError::new("offline_no_cache", "cached release has no signature"))?;
        self.keys.verify(&bytes, &sig)?;
        let opts = bb_manifest::ValidateOptions {
            product: self.product.clone(),
            ..Default::default()
        };
        let m = bb_manifest::parse_validated(&bytes, &opts)?;
        Ok(Release {
            manifest: m,
            bytes,
            sig,
            offline: true,
        })
    }

    /// Online fetch; on a network failure fall back to the cache (§2.3 offline mode).
    pub async fn fetch_or_cached(&self, feed: &FeedConfig) -> Result<Release> {
        match self.fetch(feed).await {
            Ok(r) => Ok(r),
            Err(e) if e.code == "feed_unreachable" || e.code == "feed_busy" => {
                tracing::warn!(error = %e, "feed unreachable; using the cached release");
                self.cached(feed)
            }
            Err(e) => Err(e),
        }
    }
}

impl Release {
    /// The release a profile last installed (`.bronzebeard\release.json` + `.sig`), re-verified.
    pub fn from_profile(root: &Path, keys: &TrustedKeys) -> Result<Release> {
        let meta = Meta::new(root);
        let bytes = std::fs::read(meta.dir.join("release.json")).map_err(|_| {
            ClientError::new("not_a_profile", "no release recorded in this profile")
        })?;
        let sig = std::fs::read(meta.dir.join("release.json.sig"))
            .map_err(|_| ClientError::new("not_a_profile", "release signature missing"))?;
        keys.verify(&bytes, &sig)?;
        let manifest =
            bb_manifest::parse_validated(&bytes, &bb_manifest::ValidateOptions::default())?;
        Ok(Release {
            manifest,
            bytes,
            sig,
            offline: true,
        })
    }
}

/// One profile on disk.
#[derive(Debug, Clone)]
pub struct ProfileSpec {
    /// `pristine` or `hd`.
    pub id: String,
    pub root: PathBuf,
    pub components: BTreeSet<String>,
    pub graphics: GraphicsToggles,
    /// Read-only adoption sources (seed by hash, never written).
    pub seeds: Vec<PathBuf>,
    /// Sibling profiles on the same volume (hard-link reuse).
    pub siblings: Vec<PathBuf>,
    pub allow_hardlinks: bool,
    /// Repair: restore patches / DLLs the player renamed to `.DISABLED` (Repair dialog, default on).
    pub restore_toggles: bool,
    /// Repair: also put back every `user-editable` file (dxvk.conf, …; Repair dialog, default off).
    pub restore_user_editable: bool,
}

impl ProfileSpec {
    pub fn new(id: &str, root: &Path) -> Self {
        Self {
            id: id.into(),
            root: root.into(),
            components: BTreeSet::new(),
            graphics: GraphicsToggles::default(),
            seeds: vec![],
            siblings: vec![],
            allow_hardlinks: true,
            restore_toggles: true,
            restore_user_editable: false,
        }
    }
}

/// Download knobs shared with the UI (live-adjustable).
#[derive(Clone)]
pub struct Transfer {
    pub parallel: usize,
    /// KiB/s, 0 = unlimited; read on every chunk.
    pub bandwidth_kbps: Arc<AtomicU32>,
    /// Set to pause: in-flight requests stop, `.part` files stay (resume = run again).
    pub cancel: Arc<AtomicBool>,
    pub progress: Option<ProgressFn>,
}

impl Default for Transfer {
    fn default() -> Self {
        Self {
            parallel: 4,
            bandwidth_kbps: Arc::new(AtomicU32::new(0)),
            cancel: Arc::new(AtomicBool::new(false)),
            progress: None,
        }
    }
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct RunReport {
    pub mode: PlanMode,
    pub version: String,
    pub recovered: String,
    pub plan: Plan,
    pub download: Option<DownloadReport>,
    pub applied: bool,
    pub elapsed_ms: u128,
}

fn emit(t: &Transfer, phase: &'static str) {
    if let Some(p) = &t.progress {
        p(&Progress {
            phase,
            ..Default::default()
        });
    }
}

fn plan_input<'a>(p: &'a ProfileSpec, m: &'a Manifest, mode: PlanMode) -> PlanInput<'a> {
    let mut i = PlanInput::new(&p.root, m, &p.id);
    i.components = p.components.clone();
    i.mode = mode;
    i.graphics = p.graphics;
    i.siblings = p.siblings.clone();
    i.seeds = p.seeds.clone();
    i.allow_hardlinks = p.allow_hardlinks;
    if mode == PlanMode::Repair {
        i.keep_toggles = !p.restore_toggles;
        if p.restore_user_editable {
            i.restore_user_editable = m
                .files
                .iter()
                .filter(|f| f.mode() == bb_manifest::Mode::UserEditable)
                .map(|f| f.path.clone())
                .collect();
        }
    }
    i
}

/// Plan only (check / repair preview / verify).
pub async fn check(p: &ProfileSpec, rel: &Release, mode: PlanMode) -> Result<Plan> {
    let p = p.clone();
    let m = rel.manifest.clone();
    tokio::task::spawn_blocking(move || -> Result<Plan> {
        let meta = Meta::new(&p.root);
        apply::recover(&p.root, &Default::default())?;
        let st = State::load(&meta)?;
        let i = plan_input(&p, &m, mode);
        Ok(plan::plan(&i, st.as_ref())?)
    })
    .await
    .map_err(|e| ClientError::new("internal", e.to_string()))?
}

/// Recover → plan → download → apply. Used for update, repair, adopt and full install.
pub async fn run(
    p: &ProfileSpec,
    rel: &Release,
    mode: PlanMode,
    feed: Option<&FeedConfig>,
    t: &Transfer,
) -> Result<RunReport> {
    let started = std::time::Instant::now();
    std::fs::create_dir_all(&p.root).map_err(|e| ClientError::io(&p.root, e))?;
    emit(t, "checking");
    let (recovery, plan) = {
        let p = p.clone();
        let m = rel.manifest.clone();
        tokio::task::spawn_blocking(move || -> Result<(Recovery, Plan)> {
            let meta = Meta::new(&p.root);
            let r = apply::recover(&p.root, &Default::default())?;
            let st = State::load(&meta)?;
            let plan = plan::plan(&plan_input(&p, &m, mode), st.as_ref())?;
            if mode != PlanMode::Verify {
                bb_update::engine::prune_parts(&meta, &plan);
            }
            Ok((r, plan))
        })
        .await
        .map_err(|e| ClientError::new("internal", e.to_string()))??
    };
    let recovered = format!("{recovery:?}");
    if mode == PlanMode::Verify {
        return Ok(RunReport {
            mode,
            version: rel.manifest.version.clone(),
            recovered,
            plan,
            download: None,
            applied: false,
            elapsed_ms: started.elapsed().as_millis(),
        });
    }
    let mut dl = None;
    if !plan.objects.is_empty() {
        let f = feed.ok_or_else(|| {
            ClientError::new(
                "offline",
                "files must be downloaded but the feed is unreachable",
            )
        })?;
        let o = download_options(f, t);
        let meta = Meta::new(&p.root);
        dl = Some(download::download_objects(&meta.downloads(), &plan.objects, o).await?);
    }
    emit(t, "applying");
    let applied = plan.needs_state_write;
    let plan = {
        let root = p.root.clone();
        let allow = p.allow_hardlinks;
        let bytes = rel.bytes.clone();
        let sig = rel.sig.clone();
        let m_applied = rel.manifest.clone();
        tokio::task::spawn_blocking(move || -> Result<Plan> {
            let meta = Meta::new(&root);
            let ao = ApplyOptions {
                allow_hardlinks: allow,
                ..Default::default()
            };
            apply::apply(&meta, &plan, &ao)?;
            bb_update::predownload::after_apply(&meta, &m_applied)?;
            // the release this profile now holds (offline verify / diagnostics)
            bb_update::fsx::atomic_write(&meta.dir.join("release.json"), &bytes)?;
            bb_update::fsx::atomic_write(&meta.dir.join("release.json.sig"), &sig)?;
            Ok(plan)
        })
        .await
        .map_err(|e| ClientError::new("internal", e.to_string()))??
    };
    emit(t, "done");
    Ok(RunReport {
        mode,
        version: rel.manifest.version.clone(),
        recovered,
        plan,
        download: dl,
        applied,
        elapsed_ms: started.elapsed().as_millis(),
    })
}

fn download_options(f: &FeedConfig, t: &Transfer) -> DownloadOptions {
    let mut o = DownloadOptions::new(f.url.clone());
    o.token = f.token.clone();
    o.ca_pin = f.ca_pin.clone();
    o.parallel = t.parallel.clamp(1, 8);
    o.bandwidth_live = Some(t.bandwidth_kbps.clone());
    o.cancel = t.cancel.clone();
    o.progress = t.progress.clone();
    o
}

/// Pre-download state of a profile for an upcoming (scheduled) release, LAUNCHER.md §3.13.
#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct PredownloadStatus {
    pub version: String,
    pub go_live: String,
    /// Bytes this release takes from the feed (already downloaded ones included).
    pub bytes_total: u64,
    /// Of those, bytes already in `downloads/` (complete objects + `.part` prefixes).
    pub bytes_present: u64,
    /// Every object downloaded and hash-verified: go-live applies without downloading.
    pub complete: bool,
    pub notes: String,
}

/// What pre-downloading `up` would take / has taken for this profile (plan only, no download).
pub async fn predownload_status(p: &ProfileSpec, up: &Release) -> Result<PredownloadStatus> {
    let p = p.clone();
    let m = up.manifest.clone();
    tokio::task::spawn_blocking(move || -> Result<PredownloadStatus> {
        let meta = Meta::new(&p.root);
        let st = State::load(&meta)?;
        let plan = plan::plan(&plan_input(&p, &m, PlanMode::Update), st.as_ref())?;
        let rec = bb_update::predownload::Record::for_plan(&m, &plan);
        let present = rec.bytes_present(&meta);
        Ok(PredownloadStatus {
            version: m.version.clone(),
            go_live: m.go_live.clone().unwrap_or_default(),
            bytes_total: rec.bytes,
            bytes_present: present,
            complete: plan.objects.is_empty(),
            notes: m.notes.clone(),
        })
    })
    .await
    .map_err(|e| ClientError::new("internal", e.to_string()))?
}

/// Download `up`'s objects into the profile's `downloads/` without applying anything (§3.13). Pause =
/// `t.cancel` (the `.part` files stay); progress through `t.progress` with phase `downloading`.
pub async fn predownload(
    p: &ProfileSpec,
    up: &Release,
    feed: &FeedConfig,
    t: &Transfer,
) -> Result<bb_update::engine::PredownloadOutcome> {
    std::fs::create_dir_all(&p.root).map_err(|e| ClientError::io(&p.root, e))?;
    let input = plan_input(p, &up.manifest, PlanMode::Update);
    let out = bb_update::engine::predownload(&input, download_options(feed, t)).await?;
    emit(t, "done");
    Ok(out)
}

/// Drop a pre-download the feed no longer schedules (or that is installed). Only call after an online
/// fetch whose `scheduled_checked` is true.
pub fn reconcile_predownload(p: &ProfileSpec, f: &Fetched) -> Result<bool> {
    let meta = Meta::new(&p.root);
    Ok(bb_update::predownload::reconcile(
        &meta,
        &f.current.manifest,
        f.upcoming.as_ref().map(|u| &u.manifest),
    )?)
}

/// Folded paths of every manifest file for this profile (foreign check).
pub fn known_paths(m: &Manifest, p: &ProfileSpec) -> HashSet<String> {
    let comps = m.resolve_components(&p.components);
    m.files
        .iter()
        .filter(|f| f.applies_to(&p.id, &comps) || f.profile.is_none())
        .map(|f| bb_manifest::path::fold(&f.path))
        .collect()
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct VerifyReport {
    pub version: String,
    pub ok: bool,
    pub files: usize,
    pub missing: Vec<String>,
    pub modified: Vec<String>,
    pub kept: Vec<(String, String)>,
    pub foreign: crate::foreign::ForeignReport,
    pub checked_at: String,
    pub elapsed_ms: u128,
}

/// Full read-only verify (§2.9) + foreign archive check; saved to `.bronzebeard\last-verify.json`.
pub async fn verify(
    p: &ProfileSpec,
    rel: &Release,
    lister: Option<Arc<dyn crate::foreign::MpqLister>>,
) -> Result<VerifyReport> {
    let started = std::time::Instant::now();
    let plan = check(p, rel, PlanMode::Verify).await?;
    let known = known_paths(&rel.manifest, p);
    let root = p.root.clone();
    let foreign =
        tokio::task::spawn_blocking(move || crate::foreign::scan(&root, &known, lister.as_deref()))
            .await
            .map_err(|e| ClientError::new("internal", e.to_string()))??;
    let r = VerifyReport {
        version: rel.manifest.version.clone(),
        ok: plan.add.is_empty() && plan.replace.is_empty() && foreign.flagged().next().is_none(),
        files: plan.add.len() + plan.replace.len() + plan.keep.len(),
        missing: plan.add.iter().map(|c| c.path.clone()).collect(),
        modified: plan.replace.iter().map(|c| c.path.clone()).collect(),
        kept: plan
            .keep
            .iter()
            .filter(|k| k.reason != plan::KeepReason::UpToDate)
            .map(|k| (k.path.clone(), format!("{:?}", k.reason)))
            .collect(),
        foreign,
        checked_at: bb_update::now_rfc3339(),
        elapsed_ms: started.elapsed().as_millis(),
    };
    let meta = Meta::new(&p.root);
    if meta.dir.is_dir() {
        bb_update::fsx::atomic_write_json(&meta.dir.join("last-verify.json"), &r)?;
    }
    Ok(r)
}

/// Seed files the release does not contain (adopt report, §2.2: listed, never copied).
pub fn seed_extras(seed: &Path, m: &Manifest, profile: &str) -> Vec<String> {
    let comps = m.resolve_components(&BTreeSet::new());
    let known: HashSet<String> = m
        .targets(profile, &comps)
        .map(|f| bb_manifest::path::fold(&f.path))
        .collect();
    let mut out = vec![];
    for e in walkdir::WalkDir::new(seed)
        .follow_links(false)
        .sort_by_file_name()
        .into_iter()
        .flatten()
    {
        if !e.file_type().is_file() {
            continue;
        }
        if let Ok(r) = e.path().strip_prefix(seed) {
            let rel = r.to_string_lossy().replace('\\', "/");
            if !known.contains(&bb_manifest::path::fold(&rel)) {
                out.push(rel);
            }
        }
    }
    out
}

// --------------------------------------------------------------------------- realm

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "kebab-case")]
pub enum RealmProbe {
    Online,
    LoginOnly,
    Offline,
}

pub async fn tcp_open(host: &str, port: u16, timeout: Duration) -> bool {
    matches!(
        tokio::time::timeout(timeout, tokio::net::TcpStream::connect((host, port))).await,
        Ok(Ok(_))
    )
}

/// Fallback realm status without the API (§2.4): auth 3724 + world 8085, 3 s each.
pub async fn probe_realm(host: &str) -> RealmProbe {
    let t = Duration::from_secs(3);
    let (a, w) = tokio::join!(tcp_open(host, 3724, t), tcp_open(host, 8085, t));
    match (a, w) {
        (true, true) => RealmProbe::Online,
        (true, false) => RealmProbe::LoginOnly,
        _ => RealmProbe::Offline,
    }
}

/// Realm host for Play: the override, else the first candidate answering on 3724, else the
/// first candidate (`realm.json` endpoints arrive with P16.5; until then `127.0.0.1`).
pub async fn resolve_realm_host(override_host: Option<&str>, candidates: &[String]) -> String {
    if let Some(h) = override_host {
        return h.to_string();
    }
    for c in candidates {
        if tcp_open(c, 3724, Duration::from_secs(3)).await {
            return c.clone();
        }
    }
    candidates
        .first()
        .cloned()
        .unwrap_or_else(|| "127.0.0.1".into())
}

// --------------------------------------------------------------------------- play

/// Launch settings taken from `settings.json` (§2.8).
#[derive(Debug, Clone)]
pub struct LaunchOptions {
    pub realm_host: String,
    pub ascension_hd_patches: bool,
    pub clear_cache_on_launch: bool,
    pub fix_config_realmlist: bool,
    pub account_name: Option<String>,
    /// P21 automatic login: the one-time ticket (and account) handed to the client through Config.wtf.
    pub launch_ticket: Option<crate::autologin::TicketLaunch>,
    pub extra_args: Vec<String>,
    /// `default`, `windowed`, `fullscreen`, `windowed-fullscreen`.
    pub window_mode: String,
    /// `""` or `WxH`.
    pub resolution: String,
    /// Linux / non-Windows: start the game executable through this Wine runner choice ([`crate::wine`]).
    /// `None` = start it directly (Windows).
    pub wine: Option<crate::wine::WineSettings>,
    /// Per-profile game executable override (settings `profiles.<id>.gameExe`, D-042). `None` = what the installed
    /// release says (`state.json` `gameExe`), else Ascension.exe ([`crate::process::resolve_game_exe`]).
    pub game_exe: Option<bb_manifest::GameExe>,
}

pub const LAUNCH_ARGS: [&str; 3] = ["-console", "-windowed", "-d3d9"];

/// Game executable arguments (the same for `Ascension.exe` and `Atherion.exe`): `-hd 0` when the Ascension HD patches are off, then the allowed extra
/// arguments ([`LAUNCH_ARGS`]) once each, in the given order; anything else is dropped.
pub fn launch_args(ascension_hd_patches: bool, extra: &[String]) -> Vec<String> {
    let mut args: Vec<String> = vec![];
    if !ascension_hd_patches {
        args.extend(["-hd".to_string(), "0".to_string()]);
    }
    for a in extra {
        if LAUNCH_ARGS.contains(&a.as_str()) && !args.contains(a) {
            args.push(a.clone());
        }
    }
    args
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct PlayStep {
    pub step: &'static str,
    pub detail: String,
}

/// `Ok(handle, steps)` or `Err(steps done, failing step, error)`.
pub type PlayResult = std::result::Result<
    (crate::process::GameHandle, Vec<PlayStep>),
    (Vec<PlayStep>, &'static str, ClientError),
>;

/// Play step 1: the game is not running (either executable), no unfinished update, and the selected executable is
/// in the profile. Only the executable itself is checked: `Extensions.dll` (Ascension.exe's own DLL) is the
/// release's business ([`bb_manifest::GameExe::required_files`], Repair), and Atherion.exe never needs it.
pub fn preflight(root: &Path, meta: &Meta, exe: bb_manifest::GameExe) -> Result<String> {
    if let Some(r) = crate::process::running_in(root).first() {
        Err(ClientError::new(
            "game_running",
            format!("already running (pid {})", r.pid),
        ))
    } else if meta.journal().exists() {
        Err(ClientError::new(
            "repair_needed",
            "an unfinished update is pending; run Repair",
        ))
    } else if !root.join(exe.file_name()).is_file() {
        Err(ClientError::new(
            "no_game",
            format!("the game executable {exe} is missing; run Repair"),
        ))
    } else {
        Ok(format!("{exe}: game not running, journal clean"))
    }
}

/// Steps 1 and 3–7 of the launch sequence (step 2, the update, is the caller's). Every step is
/// recorded; any failure names its step. Returns the handle to watch (step 8).
pub fn play(p: &ProfileSpec, o: &LaunchOptions) -> PlayResult {
    let mut steps: Vec<PlayStep> = vec![];
    macro_rules! step {
        ($name:expr, $e:expr) => {
            match $e {
                Ok(d) => steps.push(PlayStep {
                    step: $name,
                    detail: d,
                }),
                Err(e) => return Err((steps, $name, e)),
            }
        };
    }
    let root = &p.root;
    let meta = Meta::new(root);
    let exe = crate::process::resolve_game_exe(root, o.game_exe);
    step!("preflight", preflight(root, &meta, exe));
    let runner = match &o.wine {
        None => None,
        Some(ws) => match crate::wine::resolve(ws, &crate::wine::DetectEnv::from_env()) {
            Ok(r) => {
                steps.push(PlayStep {
                    step: "runner",
                    detail: format!(
                        "{} {} (prefix {})",
                        r.kind.as_str(),
                        r.program.display(),
                        ws.prefix.display()
                    ),
                });
                Some((r, ws))
            }
            Err(e) => return Err((steps, "runner", e)),
        },
    };
    step!(
        "graphics",
        crate::toggles::apply(root, p.graphics.d3d9_off, p.graphics.dxgi_off).map(|r| {
            if r.renamed.is_empty() {
                "unchanged".into()
            } else {
                r.renamed.join(", ")
            }
        })
    );
    step!("cache", {
        let mut st = State::load(&meta).ok().flatten();
        let pending = st.as_ref().is_some_and(|s| s.pending_clear_cache);
        if o.clear_cache_on_launch || pending {
            crate::cache::clear(root).and_then(|r| {
                if let Some(s) = st.as_mut().filter(|s| s.pending_clear_cache) {
                    s.pending_clear_cache = false;
                    s.save_to(&meta.state())?;
                }
                Ok(format!(
                    "cleared {} files ({} bytes){}",
                    r.files,
                    r.bytes,
                    if pending { " [release flag]" } else { "" }
                ))
            })
        } else {
            Ok("kept".into())
        }
    });
    step!(
        "realmlist",
        crate::realmlist::write_all(root, &o.realm_host).map(|r| format!(
            "set realmlist {} (written {:?}, unchanged {:?})",
            r.host, r.written, r.unchanged
        ))
    );
    step!("config", {
        let mut set: Vec<(&str, String)> = crate::wtf::launch_cvars(&o.window_mode, &o.resolution);
        if let Some(a) = &o.account_name {
            set.push(("accountName", a.clone()));
        }
        let pairs: Vec<(&str, &str)> = set.iter().map(|(k, v)| (*k, v.as_str())).collect();
        crate::wtf::edit_config(
            root,
            o.fix_config_realmlist.then_some(o.realm_host.as_str()),
            &pairs,
        )
        .map(|e| {
            if e.changed {
                format!("removed {:?}, set {:?}", e.removed, e.set)
            } else {
                "unchanged".into()
            }
        })
    });
    // A ticket left by a crashed run is useless (single use, 60 s) and must not stay on disk.
    let stale = crate::autologin::scrub(root).unwrap_or(false);
    if let Some(t) = &o.launch_ticket {
        // Not fatal: without the ticket the client simply shows its login screen.
        let detail = match crate::autologin::write(root, t) {
            Ok(()) => format!(
                "one-time login ticket written for {} (value not logged)",
                t.account
            ),
            Err(e) => format!(
                "skipped ({}): the client will show its login screen",
                e.code
            ),
        };
        steps.push(PlayStep {
            step: "autologin",
            detail,
        });
    } else if stale {
        steps.push(PlayStep {
            step: "autologin",
            detail: "removed a stale login ticket".into(),
        });
    }
    let args = launch_args(o.ascension_hd_patches, &o.extra_args);
    let how = match &runner {
        Some((r, ws)) => crate::process::Launcher::Wine(r, ws),
        None => crate::process::Launcher::Direct,
    };
    let handle = match crate::process::spawn_with(root, exe, &args, how) {
        Ok(h) => h,
        Err(e) => {
            if o.launch_ticket.is_some() {
                let _ = crate::autologin::scrub(root);
            }
            return Err((steps, "spawn", e));
        }
    };
    steps.push(PlayStep {
        step: "spawn",
        detail: format!("{exe} pid {} args {:?}", handle.pid, args),
    });
    let _ = bb_update::fsx::atomic_write_json(&meta.dir.join("last-play.json"), &steps);
    Ok((handle, steps))
}

// --------------------------------------------------------------------------- uninstall

#[derive(Debug, Clone, Default, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct UninstallReport {
    pub removed_files: usize,
    pub kept_user_dirs: Vec<String>,
}

/// Remove the owned files and `.bronzebeard\`; `WTF`, `Screenshots`, `Interface\AddOns` (user
/// addons) stay unless `remove_user_data`. Refuses a baseline folder and a running game.
pub fn uninstall(root: &Path, remove_user_data: bool) -> Result<UninstallReport> {
    if root.join(crate::folder::BASELINE_MARKER).exists() {
        return Err(ClientError::new(
            "baseline",
            "refusing to uninstall the baseline snapshot",
        ));
    }
    if !crate::process::running_in(root).is_empty() {
        return Err(ClientError::new("game_running", "close the game first"));
    }
    let meta = Meta::new(root);
    let st =
        State::load(&meta)?.ok_or_else(|| ClientError::new("not_a_profile", "no state.json"))?;
    let mut rep = UninstallReport::default();
    let mut dirs: BTreeSet<PathBuf> = BTreeSet::new();
    for rel in st.files.keys() {
        let f = meta.target(rel);
        if f.is_file() {
            std::fs::remove_file(&f).map_err(|e| ClientError::io(&f, e))?;
            rep.removed_files += 1;
        }
        let mut d = f.parent();
        while let Some(x) = d {
            if x == root {
                break;
            }
            dirs.insert(x.to_path_buf());
            d = x.parent();
        }
    }
    bb_update::fsx::remove_dir_all_if_exists(&meta.dir)?;
    for d in dirs.iter().rev() {
        bb_update::fsx::remove_dir_if_empty(d);
    }
    for u in ["WTF", "Screenshots", "Interface", "Cache", "Logs", "Errors"] {
        let p = root.join(u);
        if !p.exists() {
            continue;
        }
        if remove_user_data {
            bb_update::fsx::remove_dir_all_if_exists(&p)?;
        } else {
            rep.kept_user_dirs.push(u.into());
        }
    }
    let _ = std::fs::remove_file(root.join("realmlist.wtf"));
    bb_update::fsx::remove_dir_if_empty(root);
    Ok(rep)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Repair dialog switches reach the planner: "restore disabled patches" off keeps `.DISABLED` twins, "also
    /// reset user-editable files" lists every user-editable file; Update ignores both.
    #[test]
    fn repair_dialog_options_reach_the_plan_input() {
        use bb_testkit::{FixFile, manifest_for};
        let files = vec![
            FixFile::new("Ascension.exe", b"exe".to_vec()),
            FixFile::new("dxvk.conf", b"conf".to_vec()).mode(bb_manifest::Mode::UserEditable),
            FixFile::new("Data/common.MPQ", b"mpq".to_vec()),
        ];
        let m = manifest_for("stable", "1.0.0", 1, &files);
        let mut p = ProfileSpec::new("pristine", Path::new("C:\\x"));
        let i = plan_input(&p, &m, PlanMode::Repair);
        assert!(
            !i.keep_toggles && i.restore_user_editable.is_empty(),
            "defaults = plain Repair"
        );
        p.restore_toggles = false;
        p.restore_user_editable = true;
        let i = plan_input(&p, &m, PlanMode::Repair);
        assert!(i.keep_toggles);
        assert_eq!(
            i.restore_user_editable.iter().collect::<Vec<_>>(),
            vec!["dxvk.conf"]
        );
        let i = plan_input(&p, &m, PlanMode::Update);
        assert!(!i.keep_toggles && i.restore_user_editable.is_empty());
    }

    /// QoL "launch options" (`-hd 0`, allow-listed extra arguments), audit L8.
    #[test]
    fn launch_args_hd_off_and_allow_list() {
        let v = |x: &[&str]| x.iter().map(|s| s.to_string()).collect::<Vec<_>>();
        assert!(launch_args(true, &[]).is_empty());
        assert_eq!(launch_args(false, &[]), v(&["-hd", "0"]));
        assert_eq!(
            launch_args(
                false,
                &v(&["-windowed", "-evil", "-d3d9", "-windowed", "-console"])
            ),
            v(&["-hd", "0", "-windowed", "-d3d9", "-console"])
        );
        assert_eq!(
            launch_args(true, &v(&["-hd", "0", "-console=x.dll"])),
            Vec::<String>::new()
        );
    }

    /// QoL "clean uninstall (keeps game files unless asked)", audit L8.
    #[test]
    fn uninstall_removes_owned_files_keeps_user_data_and_refuses_the_baseline() {
        use bb_update::state::{State, StateFile};
        let mk = |root: &Path| {
            for (rel, body) in [
                ("Ascension.exe", "exe"),
                ("Data/common.MPQ", "mpq"),
                ("WTF/Config.wtf", "SET x"),
                ("Interface/AddOns/Mine/Mine.toc", "toc"),
                ("Screenshots/a.jpg", "jpg"),
                ("realmlist.wtf", "set realmlist 127.0.0.1"),
            ] {
                let p = root.join(rel);
                std::fs::create_dir_all(p.parent().unwrap()).unwrap();
                std::fs::write(p, body).unwrap();
            }
            let meta = Meta::new(root);
            std::fs::create_dir_all(&meta.dir).unwrap();
            let f = |n: u64| StateFile {
                sha256: "0".repeat(64),
                size: n,
                mode: Default::default(),
                fingerprint: None,
                component: None,
            };
            State {
                schema: 1,
                channel: "stable".into(),
                version: "1.0.0".into(),
                sequence: 1,
                profile: "pristine".into(),
                components: Default::default(),
                pending_clear_cache: false,
                game_exe: None,
                updated_at: "2026-11-14T00:00:00Z".into(),
                files: [
                    ("Ascension.exe".to_string(), f(3)),
                    ("Data/common.MPQ".to_string(), f(3)),
                ]
                .into_iter()
                .collect(),
            }
            .save_to(&meta.state())
            .unwrap();
        };
        let d = tempfile::tempdir().unwrap();
        let root = d.path().join("p");
        mk(&root);
        let r = uninstall(&root, false).unwrap();
        assert_eq!(r.removed_files, 2);
        assert!(!root.join("Ascension.exe").exists() && !root.join("Data").exists());
        assert!(!root.join(bb_update::state::META_DIR).exists());
        assert!(!root.join("realmlist.wtf").exists());
        for u in [
            "WTF/Config.wtf",
            "Interface/AddOns/Mine/Mine.toc",
            "Screenshots/a.jpg",
        ] {
            assert!(root.join(u).exists(), "{u} kept");
        }
        assert_eq!(r.kept_user_dirs, ["WTF", "Screenshots", "Interface"]);
        // asked to remove user data too: nothing left
        let root2 = d.path().join("q");
        mk(&root2);
        uninstall(&root2, true).unwrap();
        assert!(!root2.exists() || std::fs::read_dir(&root2).unwrap().next().is_none());
        // the baseline snapshot is refused and untouched
        let base = d.path().join("base");
        mk(&base);
        std::fs::write(base.join(crate::folder::BASELINE_MARKER), "").unwrap();
        assert_eq!(uninstall(&base, false).unwrap_err().code, "baseline");
        assert!(base.join("Ascension.exe").exists());
    }

    /// P21: Play writes the ticket for the client, never into a step, last-play.json or a backup; a failed spawn
    /// removes it again; a stale ticket from a crashed run is removed before the next launch.
    #[cfg(windows)]
    #[test]
    fn play_hands_the_ticket_only_to_config_wtf() {
        const T: &str = "ABCDEFGHIJKLMNOPQRSTUVWX23";
        let d = tempfile::tempdir().unwrap();
        let root = d.path().join("profile");
        std::fs::create_dir_all(root.join("WTF")).unwrap();
        std::fs::write(
            root.join("WTF").join("Config.wtf"),
            "SET realmList \"10.0.0.9\"\r\n",
        )
        .unwrap();
        let windir = std::env::var("WINDIR").unwrap_or_else(|_| "C:\\Windows".into());
        std::fs::copy(
            Path::new(&windir).join("System32").join("PING.EXE"),
            root.join("Ascension.exe"),
        )
        .unwrap();
        let spec = ProfileSpec::new("pristine", &root);
        let mut o = LaunchOptions {
            realm_host: "127.0.0.1".into(),
            ascension_hd_patches: true,
            clear_cache_on_launch: false,
            fix_config_realmlist: true,
            account_name: Some("DRAGICGM".into()),
            launch_ticket: Some(crate::autologin::TicketLaunch::new("DRAGICGM", T, true)),
            extra_args: vec![],
            window_mode: "default".into(),
            resolution: String::new(),
            wine: None,
            game_exe: None,
        };
        let (h, steps) = play(&spec, &o).unwrap();
        let cfg = std::fs::read_to_string(root.join("WTF").join("Config.wtf")).unwrap();
        assert!(
            cfg.contains(&format!("SET accountList \"BBLT1:{T}:E\"")),
            "{cfg}"
        );
        assert!(cfg.contains("SET accountName \"DRAGICGM\""));
        let all = format!("{steps:?}{o:?}");
        assert!(!all.contains(T), "ticket in steps/options: {all}");
        assert!(steps.iter().any(|s| s.step == "autologin"));
        let last =
            std::fs::read_to_string(root.join(".bronzebeard").join("last-play.json")).unwrap();
        assert!(!last.contains(T));
        let backup = root
            .join(".bronzebeard")
            .join("config-backups")
            .join("Config.wtf.orig");
        assert!(
            !std::fs::read_to_string(backup)
                .unwrap_or_default()
                .contains(T)
        );
        let exit = h.wait();
        assert!(exit.exit_code.is_some());
        // next Play without a ticket: the stale line goes first
        o.launch_ticket = None;
        std::fs::remove_file(root.join("Ascension.exe")).unwrap();
        let err = play(&spec, &o).err().expect("no exe");
        assert_eq!(err.1, "preflight");
        assert!(
            std::fs::read_to_string(root.join("WTF").join("Config.wtf"))
                .unwrap()
                .contains("BBLT1"),
            "preflight failed before the scrub"
        );
        std::fs::copy(
            Path::new(&windir).join("System32").join("PING.EXE"),
            root.join("Ascension.exe"),
        )
        .unwrap();
        let (h, steps) = play(&spec, &o).unwrap();
        assert!(
            steps
                .iter()
                .any(|s| s.step == "autologin" && s.detail.contains("stale")),
            "{steps:?}"
        );
        assert!(
            !std::fs::read_to_string(root.join("WTF").join("Config.wtf"))
                .unwrap()
                .contains("BBLT1")
        );
        h.wait();
    }

    /// D-042 preflight per exe: the selected executable must be there; Atherion.exe needs no Extensions.dll (and no
    /// Ascension.exe); the Ascension.exe check is unchanged; an unfinished update still wins.
    #[test]
    fn preflight_checks_the_selected_exe_only() {
        use bb_manifest::GameExe;
        let d = tempfile::tempdir().unwrap();
        let asc = d.path().join("asc");
        std::fs::create_dir_all(&asc).unwrap();
        std::fs::write(asc.join("Ascension.exe"), b"MZ").unwrap();
        std::fs::write(asc.join("Extensions.dll"), b"MZ").unwrap();
        let m = Meta::new(&asc);
        let ok = preflight(&asc, &m, GameExe::Ascension).unwrap();
        assert!(ok.contains("Ascension.exe"), "{ok}");
        let e = preflight(&asc, &m, GameExe::Atherion).unwrap_err();
        assert_eq!(e.code, "no_game");
        assert!(e.message.contains("Atherion.exe"), "{}", e.message);

        // the 64-bit client alone: no Extensions.dll, no Ascension.exe
        let ath = d.path().join("ath");
        std::fs::create_dir_all(&ath).unwrap();
        std::fs::write(ath.join("Atherion.exe"), b"MZ").unwrap();
        let m = Meta::new(&ath);
        assert!(preflight(&ath, &m, GameExe::Atherion).is_ok());
        assert_eq!(
            preflight(&ath, &m, GameExe::Ascension).unwrap_err().code,
            "no_game"
        );
        // Ascension.exe without Extensions.dll still passes preflight exactly as before (Repair's job)
        std::fs::write(ath.join("Ascension.exe"), b"MZ").unwrap();
        assert!(preflight(&ath, &m, GameExe::Ascension).is_ok());

        std::fs::create_dir_all(&m.dir).unwrap();
        std::fs::write(m.journal(), b"{}").unwrap();
        for g in GameExe::ALL {
            assert_eq!(preflight(&ath, &m, g).unwrap_err().code, "repair_needed");
        }
    }

    /// D-042 end to end through Play: the default stays Ascension.exe; a profile whose installed release says
    /// `gameExe: Atherion.exe` (or whose override says so) starts Atherion.exe with the same arguments and the
    /// same Config.wtf autologin line.
    #[cfg(windows)]
    #[test]
    fn play_starts_the_selected_game_exe() {
        use bb_manifest::GameExe;
        const T: &str = "ZYXWVUTSRQPONMLKJIHGFEDC23";
        let d = tempfile::tempdir().unwrap();
        let root = d.path().join("profile");
        std::fs::create_dir_all(root.join("WTF")).unwrap();
        let windir = std::env::var("WINDIR").unwrap_or_else(|_| r"C:\Windows".into());
        let ping = Path::new(&windir).join("System32").join("PING.EXE");
        std::fs::copy(&ping, root.join("Atherion.exe")).unwrap();
        let spec = ProfileSpec::new("pristine", &root);
        let mut o = LaunchOptions {
            realm_host: "127.0.0.1".into(),
            ascension_hd_patches: false,
            clear_cache_on_launch: false,
            fix_config_realmlist: true,
            account_name: Some("DRAGICGM".into()),
            launch_ticket: Some(crate::autologin::TicketLaunch::new("DRAGICGM", T, false)),
            extra_args: vec![],
            window_mode: "default".into(),
            resolution: String::new(),
            wine: None,
            game_exe: None,
        };
        // no state.json, no override: Ascension.exe as today, and it is missing here
        let (_, step, e) = play(&spec, &o).err().expect("default is Ascension.exe");
        assert_eq!((step, e.code), ("preflight", "no_game"));
        assert!(e.message.contains("Ascension.exe"), "{}", e.message);

        // the installed release selects Atherion.exe
        let meta = Meta::new(&root);
        std::fs::create_dir_all(&meta.dir).unwrap();
        State {
            schema: 1,
            channel: "test".into(),
            version: "1.0.0".into(),
            sequence: 1,
            profile: "pristine".into(),
            components: Default::default(),
            pending_clear_cache: false,
            game_exe: Some(GameExe::Atherion),
            updated_at: "2026-11-30T00:00:00Z".into(),
            files: Default::default(),
        }
        .save_to(&meta.state())
        .unwrap();
        let (h, steps) = play(&spec, &o).unwrap();
        let spawn = steps.iter().find(|s| s.step == "spawn").unwrap();
        assert!(spawn.detail.starts_with("Atherion.exe pid"), "{spawn:?}");
        assert!(spawn.detail.contains(r#"["-hd", "0"]"#), "{spawn:?}");
        let cfg = std::fs::read_to_string(root.join("WTF").join("Config.wtf")).unwrap();
        assert!(
            cfg.contains(&format!("SET accountList \"BBLT1:{T}\"")),
            "{cfg}"
        );
        h.wait();

        // the per-profile override back to Ascension.exe wins over the release
        o.launch_ticket = None;
        o.game_exe = Some(GameExe::Ascension);
        let (_, step, e) = play(&spec, &o).err().expect("override to Ascension.exe");
        assert_eq!((step, e.code), ("preflight", "no_game"));
        std::fs::copy(&ping, root.join("Ascension.exe")).unwrap();
        let (h, steps) = play(&spec, &o).unwrap();
        assert!(
            steps
                .iter()
                .any(|s| s.step == "spawn" && s.detail.starts_with("Ascension.exe pid")),
            "{steps:?}"
        );
        h.wait();
    }

    #[test]
    fn feed_url_rule() {
        for ok in [
            "https://bb.tail1234.ts.net/",
            "http://127.0.0.1:8380/",
            "http://localhost:8380/",
            "http://192.168.0.32:8380/",
            "http://100.101.102.103/",
        ] {
            assert!(feed_url_ok(ok), "{ok}");
        }
        for bad in [
            "http://example.com/",
            "http://8.8.8.8/",
            "ftp://127.0.0.1/",
            "https://u:p@host/",
            "https://host/?x=1",
            "not a url",
        ] {
            assert!(!feed_url_ok(bad), "{bad}");
        }
    }
}
