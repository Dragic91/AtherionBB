//! `bb-publish build` (§4.3): hash layers, merge, validate (§4.4), copy new objects, write the
//! release manifest + sig, history entry, and the channel pointer last.

use std::collections::{BTreeMap, HashMap};
use std::path::{Path, PathBuf};

use bb_manifest::path::{addon_folder, fold};
use bb_manifest::{Component, DeleteEntry, FileEntry, Manifest, Mode, Origin, Requires};
use globset::{Glob, GlobBuilder, GlobMatcher, GlobSet, GlobSetBuilder};
use serde::{Deserialize, Serialize};

use crate::def::{ReleaseDef, resolve};
use crate::error::{PublishError, Result, io};
use crate::feeddir::{FeedDir, Signer};
use crate::mpq::{MpqLister, is_dbc_member};

pub struct BuildOptions<'a> {
    pub feed: &'a Path,
    pub dry_run: bool,
    pub public: bool,
    pub signer: Option<&'a Signer>,
    pub mpq: Option<&'a dyn MpqLister>,
    /// Override `createdAt` (tests); default now.
    pub now: Option<String>,
    /// Pre-download (§3.13): publish as a scheduled release that goes live at this RFC 3339 UTC time
    /// (`channels/<ch>.scheduled.json` only; see [`crate::ops::go_live`]). Must be in the future.
    pub go_live: Option<String>,
}

#[derive(Debug, Clone, Default, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct OriginCount {
    pub files: usize,
    pub bytes: u64,
}

#[derive(Debug, Clone, Default, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct BuildReport {
    pub version: String,
    pub channel: String,
    pub sequence: u64,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub go_live: Option<String>,
    pub dry_run: bool,
    pub files: usize,
    pub total_bytes: u64,
    pub new_objects: usize,
    pub new_object_bytes: u64,
    pub origins: BTreeMap<String, OriginCount>,
    pub overrides: Vec<String>,
    pub dropped_logs: Vec<String>,
    pub mpq_listings: BTreeMap<String, Vec<String>>,
    pub dbc_set: Option<String>,
    pub warnings: Vec<String>,
}

impl BuildReport {
    pub fn print(&self) {
        println!(
            "release {} → {} (sequence {}){}{}",
            self.version,
            self.channel,
            self.sequence,
            self.go_live
                .as_deref()
                .map(|g| format!(" scheduled, goes live {g}"))
                .unwrap_or_default(),
            if self.dry_run { " [dry run]" } else { "" }
        );
        println!("  files: {}  total: {} bytes", self.files, self.total_bytes);
        for (o, c) in &self.origins {
            println!(
                "  origin {o:<10} {:>7} files {:>14} bytes",
                c.files, c.bytes
            );
        }
        for w in &self.overrides {
            println!("  override: {w}");
        }
        for w in &self.warnings {
            println!("  warning: {w}");
        }
        if !self.dropped_logs.is_empty() {
            println!("  dropped runtime logs: {}", self.dropped_logs.len());
        }
        for (mpq, list) in &self.mpq_listings {
            println!("  mpq {mpq}: {} members", list.len());
        }
        let verb = if self.dry_run {
            "would upload"
        } else {
            "uploaded"
        };
        println!(
            "  {verb} {} objects, {} bytes",
            self.new_objects, self.new_object_bytes
        );
    }
}

/// A prepared (validated, unwritten) release.
pub struct Prepared {
    pub manifest: Manifest,
    /// sha256 → a source file with that content.
    pub sources: BTreeMap<String, PathBuf>,
    pub report: BuildReport,
}

#[derive(Debug, Clone)]
struct Collected {
    rel: String,
    src: PathBuf,
    size: u64,
    origin: Origin,
    profile: Option<Vec<String>>,
    component: Option<String>,
    layer: String,
}

#[derive(Default, Serialize, Deserialize)]
struct HashCache {
    entries: HashMap<String, (bb_update::fsx::Fingerprint, String)>,
}

fn glob(p: &str) -> Result<Glob> {
    GlobBuilder::new(p)
        .case_insensitive(true)
        .literal_separator(true)
        .build()
        .map_err(|e| PublishError::Validation(format!("bad glob {p:?}: {e}")))
}

fn globset(pats: &[String]) -> Result<GlobSet> {
    let mut b = GlobSetBuilder::new();
    for p in pats {
        b.add(glob(p)?);
    }
    b.build()
        .map_err(|e| PublishError::Validation(e.to_string()))
}

fn is_runtime_log(rel: &str) -> bool {
    let name = rel.rsplit('/').next().unwrap_or(rel).to_ascii_lowercase();
    name == "memorybridge.log" || name == "ascension_d3d9.log" || name.ends_with(".log")
}

fn walk(dir: &Path) -> Result<Vec<(String, PathBuf, u64)>> {
    if !dir.is_dir() {
        return Err(PublishError::Validation(format!(
            "source folder {} does not exist",
            dir.display()
        )));
    }
    let mut out = vec![];
    for e in walkdir::WalkDir::new(dir).follow_links(false) {
        let e = e.map_err(|e| PublishError::Io(e.to_string()))?;
        let ft = e.file_type();
        if ft.is_symlink() {
            return Err(PublishError::Validation(format!(
                "symlink/junction in layer: {} (not supported)",
                e.path().display()
            )));
        }
        if !ft.is_file() {
            continue;
        }
        let rel = e
            .path()
            .strip_prefix(dir)
            .expect("inside walk root")
            .to_string_lossy()
            .replace('\\', "/");
        let size = e
            .metadata()
            .map_err(|e| PublishError::Io(e.to_string()))?
            .len();
        out.push((rel, e.path().to_path_buf(), size));
    }
    out.sort();
    Ok(out)
}

/// `dbcSet` = SHA-256 over sorted `lowercase-name<TAB>sha256\n` lines of every `*.dbc` in `dir`.
pub fn dbc_set(dir: &Path) -> Result<(String, BTreeMap<String, String>)> {
    let mut by_name = BTreeMap::new();
    let rd = std::fs::read_dir(dir).map_err(io(dir.display()))?;
    for e in rd.flatten() {
        let name = e.file_name().to_string_lossy().to_ascii_lowercase();
        if name.ends_with(".dbc") && e.path().is_file() {
            let h = bb_update::fsx::sha256_file(&e.path())
                .map_err(|e| PublishError::Io(e.to_string()))?;
            by_name.insert(name, h);
        }
    }
    if by_name.is_empty() {
        return Err(PublishError::Validation(format!(
            "no *.dbc files in {}",
            dir.display()
        )));
    }
    let mut s = String::new();
    for (n, h) in &by_name {
        s.push_str(&format!("{n}\t{h}\n"));
    }
    Ok((bb_update::fsx::sha256_hex(s.as_bytes()), by_name))
}

pub fn prepare(def_path: &Path, opts: &BuildOptions<'_>) -> Result<Prepared> {
    let (def, base) = ReleaseDef::load(def_path)?;
    let feed = FeedDir::new(opts.feed);
    let mut report = BuildReport {
        version: def.version.clone(),
        channel: def.channel.clone(),
        dry_run: opts.dry_run,
        ..Default::default()
    };

    // 1. Collect layers (later layers override earlier ones) and components.
    let mut files: BTreeMap<String, Collected> = BTreeMap::new();
    let mut add = |c: Collected, report: &mut BuildReport| -> Result<()> {
        bb_manifest::validate_path(&c.rel)
            .map_err(|e| PublishError::Validation(format!("{} (from {}): {e}", c.rel, c.layer)))?;
        let k = fold(&c.rel);
        if let Some(prev) = files.get(&k) {
            if c.profile.is_some() && prev.profile.is_none() {
                return Err(PublishError::Validation(format!(
                    "{}: profile-restricted layer {} would remove it from other profiles (override of {})",
                    c.rel, c.layer, prev.layer
                )));
            }
            if prev.component.is_some() || c.component.is_some() {
                return Err(PublishError::Validation(format!(
                    "{}: component file collides with {}",
                    c.rel, prev.layer
                )));
            }
            report
                .overrides
                .push(format!("{} ({} replaces {})", c.rel, c.layer, prev.layer));
        }
        files.insert(k, c);
        Ok(())
    };
    for (i, l) in def.layers.iter().enumerate() {
        let src = resolve(&base, &l.source);
        let ex = globset(&l.exclude)?;
        let name = format!("layer {} ({})", i + 1, l.source);
        for (rel, abs, size) in walk(&src)? {
            if ex.is_match(&rel) {
                continue;
            }
            if is_runtime_log(&rel) {
                report.dropped_logs.push(rel);
                continue;
            }
            add(
                Collected {
                    rel,
                    src: abs,
                    size,
                    origin: l.origin,
                    profile: l.profile.clone(),
                    component: None,
                    layer: name.clone(),
                },
                &mut report,
            )?;
        }
    }
    let mut components = vec![];
    for c in &def.components {
        let src = resolve(&base, &c.source);
        let target = c.target.trim_end_matches('/');
        for (rel, abs, size) in walk(&src)? {
            if is_runtime_log(&rel) {
                report.dropped_logs.push(format!("{target}/{rel}"));
                continue;
            }
            add(
                Collected {
                    rel: format!("{target}/{rel}"),
                    src: abs,
                    size,
                    origin: c.origin,
                    profile: None,
                    component: Some(c.id.clone()),
                    layer: format!("component {}", c.id),
                },
                &mut report,
            )?;
        }
        components.push(Component {
            id: c.id.clone(),
            title: c.title.clone(),
            description: c.description.clone(),
            category: c.category.clone(),
            default: c.default,
            depends_on: c.depends_on.clone(),
            profiles: c.profiles.clone(),
        });
    }

    // 2. Boundary + addon rules.
    let core_addons: Vec<String> = def
        .core_addons
        .iter()
        .map(|s| s.to_ascii_lowercase())
        .collect();
    for c in files.values() {
        if opts.public && c.origin != Origin::Own {
            return Err(PublishError::Validation(format!(
                "--public refuses {} (origin {}): a public feed may carry only own files (D-011)",
                c.rel,
                c.origin.as_str()
            )));
        }
        if c.component.is_none()
            && let Some(folder) = addon_folder(&c.rel)
            && !core_addons.contains(&folder.to_ascii_lowercase())
        {
            return Err(PublishError::Validation(format!(
                "{}: Interface/AddOns/{folder}/ must be a component or listed in core_addons",
                c.rel
            )));
        }
    }

    // 3. Hash (with cache) and build entries.
    let cache_path = opts.feed.join(".publish-cache.json");
    let mut cache: HashCache = std::fs::read(&cache_path)
        .ok()
        .and_then(|b| serde_json::from_slice(&b).ok())
        .unwrap_or_default();
    let rules = def.mode_rules()?;
    let matchers: Vec<(GlobMatcher, &crate::def::ModeRule)> = rules
        .iter()
        .map(|r| Ok((glob(&r.pattern)?.compile_matcher(), r)))
        .collect::<Result<_>>()?;
    let mut entries = vec![];
    let mut sources = BTreeMap::new();
    for c in files.values() {
        let key = c.src.to_string_lossy().to_string();
        let fp =
            bb_update::fsx::fingerprint(&c.src).map_err(|e| PublishError::Io(e.to_string()))?;
        let sha = match cache.entries.get(&key) {
            Some((f, h)) if f == &fp => h.clone(),
            _ => {
                let h = bb_update::fsx::sha256_file(&c.src)
                    .map_err(|e| PublishError::Io(e.to_string()))?;
                cache.entries.insert(key, (fp, h.clone()));
                h
            }
        };
        let mut mode = None;
        let mut linkable = None;
        for (m, r) in &matchers {
            if m.is_match(&c.rel) {
                if r.mode.is_some() {
                    mode = r.mode;
                }
                if r.linkable.is_some() {
                    linkable = r.linkable;
                }
            }
        }
        if mode == Some(Mode::Managed) {
            mode = None;
        }
        if linkable == Some(true) {
            linkable = None;
        }
        sources.entry(sha.clone()).or_insert_with(|| c.src.clone());
        let oc = report.origins.entry(c.origin.as_str().into()).or_default();
        oc.files += 1;
        oc.bytes += c.size;
        entries.push(FileEntry {
            path: c.rel.clone(),
            size: c.size,
            sha256: sha,
            mode,
            optional: c.component.is_some(),
            component: c.component.clone(),
            profile: c.profile.clone(),
            origin: c.origin,
            linkable,
        });
    }
    entries.sort_by(|a, b| a.path.as_bytes().cmp(b.path.as_bytes()));

    // 4. Requires / DBC set.
    let mut requires = Requires {
        dbc_set: None,
        server_core: def.requires.server_core.clone(),
    };
    let dbc = match &def.dbc_dir {
        Some(d) => Some(dbc_set(&resolve(&base, d))?),
        None => None,
    };
    match def.requires.dbc_set.as_deref() {
        Some("auto") => {
            let (h, _) = dbc.as_ref().ok_or_else(|| {
                PublishError::Validation("requires.dbcSet = \"auto\" needs dbc_dir".into())
            })?;
            requires.dbc_set = Some(h.clone());
        }
        Some(v) => requires.dbc_set = Some(v.to_string()),
        None => {}
    }
    report.dbc_set = requires.dbc_set.clone();

    // D-036: the launcher-art layer lives in its own sub-feed folder `launcher-art`, the game never does.
    let art = def.product.as_deref() == Some(bb_manifest::ART_PRODUCT);
    let in_art_feed = feed
        .root
        .file_name()
        .is_some_and(|n| n.eq_ignore_ascii_case("launcher-art"));
    if art != in_art_feed {
        return Err(PublishError::Validation(format!(
            "product {} must be published to {} (feed folder {})",
            def.product.as_deref().unwrap_or(bb_manifest::PRODUCT),
            if art {
                "<feed>\\launcher-art"
            } else {
                "the feed root, not launcher-art"
            },
            feed.root.display()
        )));
    }

    // 5. Version / sequence against the channel.
    let current = feed.channel(&def.channel)?;
    let sequence = feed.next_sequence(&def.channel)?;
    report.sequence = sequence;
    let ver = bb_manifest::parse_version(&def.version)
        .ok_or_else(|| PublishError::Validation(format!("invalid version {:?}", def.version)))?;
    if let Some(cur) = &current
        && let Some(cv) = bb_manifest::parse_version(&cur.version)
        && ver <= cv
    {
        return Err(PublishError::Validation(format!(
            "version {} is not greater than channel {}'s current {} (use promote/rollback)",
            def.version, def.channel, cur.version
        )));
    }
    if feed.release(&def.version)?.is_some() {
        return Err(PublishError::Validation(format!(
            "release {} already exists in the feed",
            def.version
        )));
    }
    for ch in feed.scheduled_channels()? {
        if let Some(s) = feed.scheduled(&ch)?
            && s.version == def.version
        {
            return Err(PublishError::Validation(format!(
                "release {} is already scheduled on {ch} (goes live {})",
                def.version,
                s.go_live.unwrap_or_default()
            )));
        }
    }
    let go_live = match &opts.go_live {
        None => None,
        Some(g) => {
            let g = crate::ops::parse_go_live(g)?;
            let now = opts
                .now
                .as_deref()
                .map(crate::ops::parse_go_live)
                .transpose()?;
            let now = now.unwrap_or_else(bb_update::now_rfc3339);
            if g <= now {
                return Err(PublishError::Validation(format!(
                    "--go-live {g} is not in the future (now {now}); publish without it to release now"
                )));
            }
            if let Some(s) = feed.scheduled(&def.channel)? {
                return Err(PublishError::Validation(format!(
                    "channel {} already has release {} scheduled (goes live {}); run `unschedule --channel {}` first",
                    def.channel,
                    s.version,
                    s.go_live.unwrap_or_default(),
                    def.channel
                )));
            }
            report.go_live = Some(g.clone());
            Some(g)
        }
    };

    let notes = match (&def.notes_file, &def.notes) {
        (Some(f), _) => std::fs::read_to_string(resolve(&base, f)).map_err(io(f))?,
        (None, Some(n)) => n.clone(),
        (None, None) => String::new(),
    };
    let manifest = Manifest {
        schema: bb_manifest::SCHEMA,
        product: def
            .product
            .clone()
            .unwrap_or_else(|| bb_manifest::PRODUCT.into()),
        channel: def.channel.clone(),
        version: def.version.clone(),
        sequence,
        created_at: opts.now.clone().unwrap_or_else(bb_update::now_rfc3339),
        expires_at: def.expires_at.clone(),
        go_live,
        minimum_launcher_version: def.minimum_launcher_version.clone(),
        previous_version: current.map(|c| c.version),
        rollback_of: None,
        requires,
        clear_cache: def.clear_cache,
        game_exe: def.game_exe,
        notes,
        components,
        files: entries,
        deletes: def
            .deletes
            .iter()
            .map(|d| DeleteEntry {
                path: d.path.clone(),
                sha256: d.sha256.clone(),
                force: d.force,
            })
            .collect(),
    };
    bb_manifest::validate(
        &manifest,
        &bb_manifest::ValidateOptions::for_product_of(&manifest),
    )?;

    // 6. MPQ / DBC rules.
    for f in &manifest.files {
        if !f.path.to_ascii_lowercase().ends_with(".mpq") {
            continue;
        }
        let hd = f
            .profile
            .as_ref()
            .is_some_and(|p| p.iter().any(|x| x == "hd"));
        let check_foreign = hd || f.origin == Origin::Thirdparty;
        let check_own = f.origin == Origin::Own;
        if !check_foreign && !check_own {
            continue;
        }
        let lister = opts.mpq.ok_or_else(|| {
            PublishError::Validation(format!(
                "{} needs a DBFilesClient check: pass --mpqcli <path to mpqcli v0.12.0>",
                f.path
            ))
        })?;
        let src = &sources[&f.sha256];
        let members = lister.list(src)?;
        let dbcs: Vec<&String> = members.iter().filter(|m| is_dbc_member(m)).collect();
        if check_foreign && !dbcs.is_empty() {
            return Err(PublishError::Validation(format!(
                "{} ({}) contains DBFilesClient\\ entries ({}); HD/third-party MPQs must not override client data",
                f.path,
                f.origin.as_str(),
                dbcs.len()
            )));
        }
        if check_own && !dbcs.is_empty() {
            let (_, by_name) = dbc.as_ref().ok_or_else(|| {
                PublishError::Validation(format!(
                    "{} changes DBCs: dbc_dir is required to compare",
                    f.path
                ))
            })?;
            for m in &dbcs {
                let name = m
                    .replace('/', "\\")
                    .rsplit('\\')
                    .next()
                    .unwrap_or(m)
                    .to_ascii_lowercase();
                let got = lister.member_sha256(src, m)?;
                match by_name.get(&name) {
                    Some(h) if *h == got => {}
                    _ => {
                        return Err(PublishError::Validation(format!(
                            "{}: {m} differs from the server DataDir dbc ({name}); client and server DBCs must match",
                            f.path
                        )));
                    }
                }
            }
        }
        report.mpq_listings.insert(f.path.clone(), members);
    }

    report.files = manifest.files.len();
    report.total_bytes = manifest.total_size();
    let mut seen = std::collections::HashSet::new();
    for f in &manifest.files {
        if seen.insert(&f.sha256) && !feed.has_object(&f.sha256, f.size) {
            report.new_objects += 1;
            report.new_object_bytes += f.size;
        }
    }
    if !opts.dry_run {
        let b = serde_json::to_vec(&cache).map_err(|e| PublishError::Io(e.to_string()))?;
        bb_update::fsx::atomic_write(&cache_path, &b)
            .map_err(|e| PublishError::Io(e.to_string()))?;
    }
    Ok(Prepared {
        manifest,
        sources,
        report,
    })
}

/// Full build: prepare, then (unless dry run) objects → release → history → channel pointer; with
/// `go_live`, objects → scheduled pointer.
pub fn build(def_path: &Path, opts: &BuildOptions<'_>) -> Result<Prepared> {
    let p = prepare(def_path, opts)?;
    if opts.dry_run {
        return Ok(p);
    }
    let signer = opts
        .signer
        .ok_or_else(|| PublishError::Signing("a signing key is required (--key)".into()))?;
    let feed = FeedDir::new(opts.feed);
    for f in &p.manifest.files {
        feed.put_object(&p.sources[&f.sha256], &f.sha256, f.size)?;
    }
    if p.manifest.go_live.is_some() {
        // scheduled: objects + scheduled pointer only; release, history and channel pointer at go-live
        feed.publish_scheduled(&p.manifest, signer)?;
        return Ok(p);
    }
    let bytes = p.manifest.to_json_bytes();
    feed.write_signed(&FeedDir::release_rel(&p.manifest.version), &bytes, signer)?;
    feed.publish_channel(&p.manifest, signer)?;
    Ok(p)
}
