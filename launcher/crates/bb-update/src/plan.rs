//! Planner (§3.5): compare a verified manifest with the profile on disk and `state.json`.

use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet};
use std::path::{Path, PathBuf};

use bb_manifest::{FileEntry, Manifest, Mode, path::fold};
use serde::{Deserialize, Serialize};

use crate::error::{Error, Result};
use crate::fsx::{self, Fingerprint};
use crate::state::{Meta, State, StateFile};

/// Space margin required on top of download + stage bytes.
pub const SPACE_MARGIN: u64 = 512 * 1024 * 1024;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum PlanMode {
    Update,
    Repair,
    Verify,
}

/// Graphics settings (§2.6 step 3): when on, the matching `.DISABLED` twin is a wanted state.
#[derive(Debug, Clone, Copy, Default)]
pub struct GraphicsToggles {
    /// `graphicsCompatibility` → `d3d9.dll` disabled.
    pub d3d9_off: bool,
    /// `disableGraphicsEnhancements` → `dxgi.dll` disabled.
    pub dxgi_off: bool,
}

pub struct PlanInput<'a> {
    pub root: &'a Path,
    pub manifest: &'a Manifest,
    pub profile: &'a str,
    pub components: BTreeSet<String>,
    pub mode: PlanMode,
    pub graphics: GraphicsToggles,
    /// Repair: `user-editable` files the user ticked individually.
    pub restore_user_editable: BTreeSet<String>,
    /// Repair without "restore disabled patches": a renamed `X.MPQ` / `X.dll` (`.DISABLED` twin) is kept as in
    /// Update mode instead of being restored.
    pub keep_toggles: bool,
    /// Sibling profile roots on the same volume (hard-link / copy sources).
    pub siblings: Vec<PathBuf>,
    pub allow_hardlinks: bool,
    /// Tests: pretend this much space is free.
    pub free_space_override: Option<u64>,
    /// Read-only seed folders (adoption, §2.2): a file at the same relative path with equal size
    /// and SHA-256 is copied (never hard-linked, D-030) instead of downloaded. Never written.
    pub seeds: Vec<PathBuf>,
    /// Parallel readers for hashing (verify/repair/seed); default `min(4, cores)`.
    pub hash_threads: usize,
}

impl<'a> PlanInput<'a> {
    pub fn new(root: &'a Path, manifest: &'a Manifest, profile: &'a str) -> Self {
        Self {
            root,
            manifest,
            profile,
            components: BTreeSet::new(),
            mode: PlanMode::Update,
            graphics: GraphicsToggles::default(),
            restore_user_editable: BTreeSet::new(),
            keep_toggles: false,
            siblings: vec![],
            allow_hardlinks: true,
            free_space_override: None,
            seeds: vec![],
            hash_threads: fsx::hash_threads(),
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Op {
    Add,
    Replace,
    Delete,
    /// Move a modified obsolete file to `.bronzebeard/preserved/<version>/`.
    Preserve,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
#[serde(rename_all = "camelCase", tag = "kind", content = "path")]
pub enum Source {
    /// Must be downloaded from the feed.
    Feed,
    /// Already in `.bronzebeard/downloads/<sha>.obj`.
    Downloaded,
    /// An identical file already on disk (this profile or a sibling).
    Local(PathBuf),
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Change {
    pub path: String,
    pub op: Op,
    /// New content (add/replace).
    pub sha256: Option<String>,
    pub size: u64,
    pub source: Option<Source>,
    pub linkable: bool,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "kebab-case")]
pub enum KeepReason {
    UpToDate,
    /// Player renamed `X.MPQ` / `X.dll` to `.DISABLED`.
    Toggle,
    /// d3d9/dxgi disabled by the matching setting, or the always-disabled DXVK d3d11.dll.
    GraphicsToggle,
    /// A non-required DLL replaced by the player.
    PlayerDll,
    /// `user-editable` file changed by the player.
    UserModified,
    /// `seed` file present (never updated).
    Seed,
    /// Obsolete file that is toggled or a custom DLL: left alone.
    ObsoleteKept,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Keep {
    pub path: String,
    pub reason: KeepReason,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct ObjectReq {
    pub sha256: String,
    pub size: u64,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Plan {
    pub mode: PlanMode,
    pub from_version: Option<String>,
    pub to_version: String,
    pub add: Vec<Change>,
    pub replace: Vec<Change>,
    pub delete: Vec<Change>,
    pub keep: Vec<Keep>,
    pub warnings: Vec<String>,
    /// Unique objects to fetch from the feed (largest first).
    pub objects: Vec<ObjectReq>,
    pub download_bytes: u64,
    pub stage_bytes: u64,
    pub space_needed: u64,
    pub space_free: u64,
    pub hard_links: bool,
    /// Files / bytes taken from a seed folder instead of the feed.
    pub seed_files: usize,
    pub seed_bytes: u64,
    /// Any file operation to do.
    pub needs_update: bool,
    /// `state.json` differs from what this plan would write (version, components, fingerprints).
    pub needs_state_write: bool,
    #[serde(skip)]
    pub new_state: State,
}

impl Plan {
    pub fn changes(&self) -> impl Iterator<Item = &Change> {
        self.add.iter().chain(&self.replace).chain(&self.delete)
    }
}

fn file_name_lower(rel: &str) -> String {
    rel.rsplit('/').next().unwrap_or(rel).to_ascii_lowercase()
}

fn is_mpq(rel: &str) -> bool {
    file_name_lower(rel).ends_with(".mpq")
}

fn is_dll(rel: &str) -> bool {
    file_name_lower(rel).ends_with(".dll")
}

fn disabled_twin(rel: &str) -> String {
    format!("{rel}.DISABLED")
}

struct Hasher<'a> {
    meta: &'a Meta,
    cache: HashMap<String, String>,
}

impl Hasher<'_> {
    fn hash(&mut self, rel: &str) -> Result<String> {
        if let Some(h) = self.cache.get(rel) {
            return Ok(h.clone());
        }
        let h = fsx::sha256_file(&self.meta.target(rel))?;
        self.cache.insert(rel.to_string(), h.clone());
        Ok(h)
    }
}

pub fn plan(input: &PlanInput<'_>, state: Option<&State>) -> Result<Plan> {
    let meta = Meta::new(input.root);
    let m = input.manifest;
    let components = m.resolve_components(&input.components);
    let targets: Vec<&FileEntry> = m.targets(input.profile, &components).collect();
    let target_fold: HashSet<String> = targets.iter().map(|t| fold(&t.path)).collect();
    let s_files: BTreeMap<String, StateFile> = state.map(|s| s.files.clone()).unwrap_or_default();
    let mode = input.mode;
    let mut hasher = Hasher {
        meta: &meta,
        cache: HashMap::new(),
    };
    // Parallel pre-hash of every present target that will need its full hash (§2.9).
    {
        let mut want: Vec<(String, PathBuf)> = vec![];
        for t in &targets {
            let l = meta.target(&t.path);
            let Ok(md) = std::fs::metadata(&l) else {
                continue;
            };
            if !md.is_file() || md.len() != t.size || t.mode() == Mode::Seed {
                continue;
            }
            let fast = mode == PlanMode::Update
                && t.mode() != Mode::Required
                && s_files.get(&t.path).is_some_and(|s| {
                    s.sha256 == t.sha256
                        && s.fingerprint.is_some()
                        && fsx::fingerprint(&l).ok().as_ref() == s.fingerprint.as_ref()
                });
            if !fast {
                want.push((t.path.clone(), l));
            }
        }
        if want.len() > 1 {
            let paths: Vec<PathBuf> = want.iter().map(|w| w.1.clone()).collect();
            for ((rel, _), h) in want
                .into_iter()
                .zip(fsx::sha256_files_parallel(&paths, input.hash_threads))
            {
                if let Some(h) = h {
                    hasher.cache.insert(rel, h);
                }
            }
        }
    }

    let mut add = vec![];
    let mut replace = vec![];
    let mut delete = vec![];
    let mut keep = vec![];
    let mut warnings = vec![];
    let mut new_files: BTreeMap<String, StateFile> = BTreeMap::new();
    // sha → an on-disk path holding that content (local reuse, §3.5 step 5)
    let mut local_content: HashMap<String, PathBuf> = HashMap::new();
    let mut scheduled_delete: HashSet<String> = HashSet::new();

    let change = |t: &FileEntry, op: Op| Change {
        path: t.path.clone(),
        op,
        sha256: Some(t.sha256.clone()),
        size: t.size,
        source: None,
        linkable: t.linkable(),
    };

    for t in &targets {
        let l = meta.target(&t.path);
        let s = s_files.get(&t.path);
        let tmode = t.mode();
        let installed = |fp: Option<Fingerprint>| StateFile {
            sha256: t.sha256.clone(),
            size: t.size,
            mode: tmode,
            fingerprint: fp,
            component: t.component.clone(),
        };
        let kept_entry = || StateFile {
            sha256: s
                .map(|s| s.sha256.clone())
                .unwrap_or_else(|| t.sha256.clone()),
            size: s.map(|s| s.size).unwrap_or(t.size),
            mode: tmode,
            fingerprint: None,
            component: t.component.clone(),
        };
        let exists = l.is_file();
        if !exists {
            let twin = disabled_twin(&t.path);
            let twin_exists = meta.target(&twin).is_file();
            if tmode != Mode::Required && tmode != Mode::Seed && twin_exists {
                let name = file_name_lower(&t.path);
                let gfx = (name == "d3d9.dll" && input.graphics.d3d9_off)
                    || (name == "dxgi.dll" && input.graphics.dxgi_off)
                    || name == "d3d11.dll";
                if gfx {
                    keep.push(Keep {
                        path: t.path.clone(),
                        reason: KeepReason::GraphicsToggle,
                    });
                    new_files.insert(t.path.clone(), kept_entry());
                    continue;
                }
                if (mode == PlanMode::Update || input.keep_toggles)
                    && (is_mpq(&t.path) || is_dll(&t.path))
                {
                    keep.push(Keep {
                        path: t.path.clone(),
                        reason: KeepReason::Toggle,
                    });
                    new_files.insert(t.path.clone(), kept_entry());
                    continue;
                }
                // Repair restores the renamed patch: the twin goes away, its bytes may be reused.
                if let Ok(h) = hasher.hash(&twin) {
                    local_content
                        .entry(h.clone())
                        .or_insert_with(|| meta.target(&twin));
                }
                delete.push(Change {
                    path: twin.clone(),
                    op: Op::Delete,
                    sha256: None,
                    size: 0,
                    source: None,
                    linkable: true,
                });
                scheduled_delete.insert(fold(&twin));
            }
            add.push(change(t, Op::Add));
            new_files.insert(t.path.clone(), installed(None));
            continue;
        }

        if tmode == Mode::Seed {
            keep.push(Keep {
                path: t.path.clone(),
                reason: KeepReason::Seed,
            });
            new_files.insert(t.path.clone(), kept_entry());
            continue;
        }

        // Fast path (§3.5): same hash in state and identical fingerprint.
        if mode == PlanMode::Update
            && tmode != Mode::Required
            && let Some(s) = s
            && s.sha256 == t.sha256
            && s.fingerprint.is_some()
        {
            let fp = fsx::fingerprint(&l)?;
            if s.fingerprint.as_ref() == Some(&fp) {
                keep.push(Keep {
                    path: t.path.clone(),
                    reason: KeepReason::UpToDate,
                });
                local_content
                    .entry(t.sha256.clone())
                    .or_insert_with(|| l.clone());
                new_files.insert(t.path.clone(), installed(Some(fp)));
                continue;
            }
        }

        // Slow path: size + full hash.
        let fp = fsx::fingerprint(&l)?;
        let h = hasher.hash(&t.path)?;
        local_content.entry(h.clone()).or_insert_with(|| l.clone());
        if fp.size == t.size && h == t.sha256 {
            keep.push(Keep {
                path: t.path.clone(),
                reason: KeepReason::UpToDate,
            });
            new_files.insert(t.path.clone(), installed(Some(fp)));
            continue;
        }

        match tmode {
            Mode::UserEditable => {
                let unmodified = s.is_some_and(|s| s.sha256 == h);
                let restore = match mode {
                    PlanMode::Update => unmodified,
                    _ => input.restore_user_editable.contains(&t.path),
                };
                if restore {
                    replace.push(change(t, Op::Replace));
                    new_files.insert(t.path.clone(), installed(None));
                } else {
                    keep.push(Keep {
                        path: t.path.clone(),
                        reason: KeepReason::UserModified,
                    });
                    if mode == PlanMode::Update {
                        warnings.push(format!("{} was changed locally and is kept", t.path));
                    }
                    new_files.insert(t.path.clone(), kept_entry());
                }
            }
            Mode::Managed if mode == PlanMode::Update && is_dll(&t.path) => {
                keep.push(Keep {
                    path: t.path.clone(),
                    reason: KeepReason::PlayerDll,
                });
                new_files.insert(t.path.clone(), kept_entry());
            }
            _ => {
                replace.push(change(t, Op::Replace));
                new_files.insert(t.path.clone(), installed(None));
            }
        }
    }

    // Obsolete: owned before, not a target now (§3.5 step 3).
    if mode != PlanMode::Verify {
        for (p, s) in &s_files {
            if target_fold.contains(&fold(p)) {
                continue;
            }
            let l = meta.target(p);
            if l.is_file() {
                let h = hasher.hash(p)?;
                local_content.entry(h.clone()).or_insert_with(|| l.clone());
                let op = if h == s.sha256 {
                    Op::Delete
                } else if is_dll(p) {
                    keep.push(Keep {
                        path: p.clone(),
                        reason: KeepReason::ObsoleteKept,
                    });
                    continue;
                } else {
                    Op::Preserve
                };
                delete.push(Change {
                    path: p.clone(),
                    op,
                    sha256: None,
                    size: s.size,
                    source: None,
                    linkable: true,
                });
                scheduled_delete.insert(fold(p));
            } else if meta.target(&disabled_twin(p)).is_file() {
                keep.push(Keep {
                    path: p.clone(),
                    reason: KeepReason::ObsoleteKept,
                });
            }
        }

        // Explicit retirements (§3.5 step 4).
        for d in &m.deletes {
            let f = fold(&d.path);
            if target_fold.contains(&f) || scheduled_delete.contains(&f) {
                continue;
            }
            let l = meta.target(&d.path);
            if !l.is_file() {
                continue;
            }
            let h = hasher.hash(&d.path)?;
            if d.force || d.sha256.contains(&h) {
                local_content.entry(h.clone()).or_insert_with(|| l.clone());
                delete.push(Change {
                    path: d.path.clone(),
                    op: Op::Delete,
                    sha256: None,
                    size: 0,
                    source: None,
                    linkable: true,
                });
                scheduled_delete.insert(f);
            } else {
                warnings.push(format!(
                    "{} is listed for deletion but differs from the retired versions; kept",
                    d.path
                ));
            }
        }
    }

    // Sibling profiles: trust their state where the fingerprint still matches.
    let mut sibling_content: HashMap<String, PathBuf> = HashMap::new();
    for sib in &input.siblings {
        let sm = Meta::new(sib);
        if let Ok(Some(ss)) = State::load(&sm) {
            for (p, f) in ss.files {
                let l = sm.target(&p);
                if let Some(fp) = &f.fingerprint
                    && fsx::fingerprint(&l).is_ok_and(|x| &x == fp)
                {
                    sibling_content.entry(f.sha256.clone()).or_insert(l);
                }
            }
        }
    }

    // Seed folders (adoption): same relative path, same size, same hash (hashed in parallel).
    let mut seed_content: HashMap<String, PathBuf> = HashMap::new();
    if !input.seeds.is_empty() {
        let mut cand: Vec<(String, PathBuf)> = vec![];
        let mut seen: HashSet<String> = HashSet::new();
        for c in add.iter().chain(replace.iter()) {
            let sha = c.sha256.clone().expect("content");
            if local_content.contains_key(&sha)
                || sibling_content.contains_key(&sha)
                || seen.contains(&sha)
                || std::fs::metadata(meta.object(&sha)).is_ok_and(|md| md.len() == c.size)
            {
                continue;
            }
            for sd in &input.seeds {
                let p = fsx::rel_path(sd, &c.path);
                if std::fs::metadata(&p).is_ok_and(|md| md.is_file() && md.len() == c.size) {
                    cand.push((sha.clone(), p));
                    seen.insert(sha.clone());
                    break;
                }
            }
        }
        let paths: Vec<PathBuf> = cand.iter().map(|c| c.1.clone()).collect();
        for ((sha, p), h) in cand
            .into_iter()
            .zip(fsx::sha256_files_parallel(&paths, input.hash_threads))
        {
            if h.as_deref() == Some(sha.as_str()) {
                seed_content.insert(sha, p);
            }
        }
    }

    // Sources (§3.5 step 5) and byte counts.
    let hard_links = input.allow_hardlinks && fsx::hard_links_work(&meta.dir);
    let mut feed: BTreeMap<String, u64> = BTreeMap::new();
    let mut stage_bytes = 0u64;
    let mut seed_files = 0usize;
    let mut seed_bytes = 0u64;
    for c in add.iter_mut().chain(replace.iter_mut()) {
        let sha = c.sha256.clone().expect("add/replace has content");
        let obj = meta.object(&sha);
        let src = if std::fs::metadata(&obj).is_ok_and(|md| md.len() == c.size) {
            Source::Downloaded
        } else if let Some(p) = local_content
            .get(&sha)
            .or_else(|| sibling_content.get(&sha))
        {
            Source::Local(p.clone())
        } else if let Some(p) = seed_content.get(&sha) {
            // D-030: a seed (adoption source, e.g. the `.bronzebeard-baseline` snapshot) is not a
            // launcher-managed profile, so its files are always COPIED, never hard-linked: a write
            // into the profile file must never reach the source. Links stay allowed between
            // profiles (siblings), where repair can always restore a file.
            seed_files += 1;
            seed_bytes += c.size;
            c.linkable = false;
            Source::Local(p.clone())
        } else {
            feed.insert(sha.clone(), c.size);
            Source::Feed
        };
        if !hard_links || !c.linkable {
            stage_bytes += c.size;
        }
        c.source = Some(src);
    }
    let mut objects: Vec<ObjectReq> = feed
        .into_iter()
        .map(|(sha256, size)| ObjectReq { sha256, size })
        .collect();
    objects.sort_by(|a, b| b.size.cmp(&a.size).then(a.sha256.cmp(&b.sha256)));
    let download_bytes: u64 = objects.iter().map(|o| o.size).sum();

    let needs_update = !(add.is_empty() && replace.is_empty() && delete.is_empty());
    let mut space_needed = 0;
    let mut space_free = 0;
    if needs_update && mode != PlanMode::Verify {
        space_needed = download_bytes + stage_bytes + SPACE_MARGIN;
        space_free = match input.free_space_override {
            Some(v) => v,
            None => fsx::free_space(input.root)?,
        };
        if space_free < space_needed {
            return Err(Error::DiskSpace {
                needed: space_needed,
                free: space_free,
            });
        }
    }

    let new_state = State {
        schema: crate::state::STATE_SCHEMA,
        channel: m.channel.clone(),
        version: m.version.clone(),
        sequence: m.sequence,
        profile: input.profile.to_string(),
        components: components.clone(),
        pending_clear_cache: (m.clear_cache && state.is_none_or(|s| s.version != m.version))
            || state.is_some_and(|s| s.pending_clear_cache),
        game_exe: m.game_exe,
        updated_at: crate::now_rfc3339(),
        files: new_files,
    };
    let needs_state_write = needs_update
        || match state {
            None => true,
            Some(s) => {
                s.version != new_state.version
                    || s.sequence != new_state.sequence
                    || s.channel != new_state.channel
                    || s.components != new_state.components
                    || s.game_exe != new_state.game_exe
                    || s.files != new_state.files
            }
        };

    Ok(Plan {
        mode,
        from_version: state.map(|s| s.version.clone()),
        to_version: m.version.clone(),
        add,
        replace,
        delete,
        keep,
        warnings,
        objects,
        download_bytes,
        stage_bytes,
        space_needed,
        space_free,
        hard_links,
        seed_files,
        seed_bytes,
        needs_update,
        needs_state_write,
        new_state,
    })
}
