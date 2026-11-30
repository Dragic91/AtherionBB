//! Bronzebeard release manifest (`schema: 1`), LAUNCHER.md §3.3.
//!
//! The same code is used by the launcher (to accept a downloaded manifest) and by the publisher
//! (to refuse building a bad one). No Tauri, no Windows-only code: this crate builds on Linux.

pub mod path;

use std::collections::{BTreeMap, BTreeSet, HashSet};

use serde::{Deserialize, Serialize};
use thiserror::Error;
use time::OffsetDateTime;
use time::format_description::well_known::Rfc3339;

pub use path::{PathError, validate_path};

pub const SCHEMA: u32 = 1;
pub const PRODUCT: &str = "bronzebeard-client";
/// The launcher-art layer (D-036): the launcher's own UI art that is in no MPQ (hero loops), published to the
/// feed's `launcher-art/` sub-feed and installed into the launcher's local data folder, never into a game profile.
/// Same schema, signature and engine; flat file names, no components / profiles / required game files.
pub const ART_PRODUCT: &str = "bronzebeard-launcher-art";
/// Every product a manifest may name.
pub const PRODUCTS: [&str; 2] = [PRODUCT, ART_PRODUCT];
/// Fetch / parse cap for any manifest body (§3.3 "Fetch limits").
pub const MAX_BODY_BYTES: usize = 32 * 1024 * 1024;
pub const MAX_FILES: usize = 200_000;
pub const MAX_NOTES_BYTES: usize = 64 * 1024;
pub const MAX_SIZE: u64 = (1u64 << 53) - 1;
pub const CHANNELS: [&str; 2] = ["stable", "test"];
pub const PROFILES: [&str; 2] = ["pristine", "hd"];
/// Files that every release must contain (§3.3) while it starts the default game executable
/// ([`GameExe::Ascension`]). A release that starts [`GameExe::Atherion`] needs only `Atherion.exe`
/// ([`GameExe::required_files`]).
pub const REQUIRED_FILES: [&str; 2] = ["Ascension.exe", "Extensions.dll"];
/// Files a release that starts the native 64-bit client must contain: it is self-contained (no `Extensions.dll`).
pub const ATHERION_REQUIRED_FILES: [&str; 1] = ["Atherion.exe"];

/// The game executable the launcher starts for a release (manifest `gameExe`, D-042). Absent = Ascension.exe, so
/// every release published before the field (and every launcher that predates it, which ignores the unknown field)
/// keeps starting the 32-bit client. Both run from the same client folder (same `Data`, `WTF` and `Interface` folders).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Default, Serialize, Deserialize)]
pub enum GameExe {
    /// The 32-bit Ascension client (needs `Extensions.dll` beside it).
    #[default]
    #[serde(rename = "Ascension.exe")]
    Ascension,
    /// The native 64-bit client built from the private coa64 source (self-contained; `x64\d3d9.dll` optional).
    #[serde(rename = "Atherion.exe")]
    Atherion,
}

impl GameExe {
    pub const ALL: [GameExe; 2] = [GameExe::Ascension, GameExe::Atherion];

    /// File name in the profile root (case as published).
    pub fn file_name(self) -> &'static str {
        match self {
            GameExe::Ascension => "Ascension.exe",
            GameExe::Atherion => "Atherion.exe",
        }
    }

    /// Files a release that starts this executable must contain.
    pub fn required_files(self) -> &'static [&'static str] {
        match self {
            GameExe::Ascension => &REQUIRED_FILES,
            GameExe::Atherion => &ATHERION_REQUIRED_FILES,
        }
    }

    /// `Ascension.exe` / `Atherion.exe` in any case; anything else is `None`.
    pub fn parse(s: &str) -> Option<GameExe> {
        GameExe::ALL
            .into_iter()
            .find(|g| g.file_name().eq_ignore_ascii_case(s.trim()))
    }
}

impl std::fmt::Display for GameExe {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(self.file_name())
    }
}
const MAX_TEXT_FIELD: usize = 1024;
const MAX_COMPONENTS: usize = 1024;
const MAX_DELETES: usize = 100_000;

#[derive(
    Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash, Serialize, Deserialize, Default,
)]
#[serde(rename_all = "kebab-case")]
pub enum Mode {
    #[default]
    Managed,
    Required,
    UserEditable,
    Seed,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Origin {
    Own,
    Client,
    Thirdparty,
}

impl Origin {
    pub fn as_str(self) -> &'static str {
        match self {
            Origin::Own => "own",
            Origin::Client => "client",
            Origin::Thirdparty => "thirdparty",
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize, Default)]
#[serde(rename_all = "camelCase")]
pub struct Requires {
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub dbc_set: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub server_core: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct Component {
    pub id: String,
    pub title: String,
    #[serde(default, skip_serializing_if = "String::is_empty")]
    pub description: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub category: Option<String>,
    #[serde(default)]
    pub default: bool,
    #[serde(default)]
    pub depends_on: Vec<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub profiles: Option<Vec<String>>,
}

/// One file of a release. Unknown fields are rejected (§3.3: "unknown file fields → reject").
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct FileEntry {
    pub path: String,
    pub size: u64,
    pub sha256: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub mode: Option<Mode>,
    #[serde(default, skip_serializing_if = "is_false")]
    pub optional: bool,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub component: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub profile: Option<Vec<String>>,
    pub origin: Origin,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub linkable: Option<bool>,
}

fn is_false(b: &bool) -> bool {
    !*b
}

impl FileEntry {
    pub fn mode(&self) -> Mode {
        self.mode.unwrap_or_default()
    }
    pub fn linkable(&self) -> bool {
        self.linkable.unwrap_or(true)
    }
    /// Profile filter + component filter (§3.5 "M∩P").
    pub fn applies_to(&self, profile: &str, enabled: &BTreeSet<String>) -> bool {
        if let Some(p) = &self.profile
            && !p.iter().any(|x| x == profile)
        {
            return false;
        }
        if self.optional {
            return self.component.as_ref().is_some_and(|c| enabled.contains(c));
        }
        true
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct DeleteEntry {
    pub path: String,
    #[serde(default)]
    pub sha256: Vec<String>,
    #[serde(default, skip_serializing_if = "is_false")]
    pub force: bool,
}

/// The release manifest. Unknown top-level fields are ignored (forward compatibility).
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct Manifest {
    pub schema: u32,
    pub product: String,
    pub channel: String,
    pub version: String,
    pub sequence: u64,
    pub created_at: String,
    #[serde(default)]
    pub expires_at: Option<String>,
    /// Pre-download (scheduled release): RFC 3339 UTC time from which the release may be applied. Only a
    /// scheduled pointer (`channels/<channel>.scheduled.json`, see `bb_update::predownload`) uses it to hold the
    /// release back; launchers that predate the field ignore it (unknown top-level field) and never fetch the
    /// scheduled pointer. Absent = live as soon as published.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub go_live: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub minimum_launcher_version: Option<String>,
    #[serde(default)]
    pub previous_version: Option<String>,
    #[serde(default)]
    pub rollback_of: Option<String>,
    #[serde(default)]
    pub requires: Requires,
    #[serde(default)]
    pub clear_cache: bool,
    /// The game executable to start (D-042). Absent = [`GameExe::Ascension`]; launchers that predate the field ignore
    /// it (unknown top-level field) and start Ascension.exe, which therefore stays in the release while it ships.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub game_exe: Option<GameExe>,
    #[serde(default)]
    pub notes: String,
    #[serde(default)]
    pub components: Vec<Component>,
    pub files: Vec<FileEntry>,
    #[serde(default)]
    pub deletes: Vec<DeleteEntry>,
}

#[derive(Debug, Clone, PartialEq, Eq, Error)]
pub enum ManifestError {
    #[error("manifest body is larger than {MAX_BODY_BYTES} bytes")]
    TooLarge,
    #[error("manifest is not valid JSON for schema 1: {0}")]
    Json(String),
    #[error("manifest schema {0} is newer than this launcher understands (launcher too old)")]
    LauncherTooOld(u32),
    #[error("manifest product is {0:?}, not the requested product")]
    Product(String),
    #[error("launcher-art manifest: {0}")]
    ArtLayer(String),
    #[error("manifest channel {0:?} is not stable/test")]
    UnknownChannel(String),
    #[error("manifest is for channel {found:?} but channel {expected:?} was requested")]
    WrongChannel { expected: String, found: String },
    #[error("invalid version {0:?} (semver MAJOR.MINOR.PATCH[-pre] required)")]
    Version(String),
    #[error("invalid {field} timestamp {value:?} (RFC 3339 UTC required)")]
    Timestamp { field: &'static str, value: String },
    #[error("manifest expired at {0} (feed stale)")]
    Expired(String),
    #[error("text field {0} is too long")]
    TextTooLong(&'static str),
    #[error("manifest has {0} files (1..=200000 allowed)")]
    FileCount(usize),
    #[error("files are not sorted by path (byte order) at {0:?}")]
    NotSorted(String),
    #[error("bad path {path:?}: {err}")]
    Path { path: String, err: PathError },
    #[error("duplicate path (case-insensitive) {0:?}")]
    DuplicatePath(String),
    #[error("path {0:?} is used both as a file and as a directory")]
    FileDirClash(String),
    #[error("file {0:?} has an out-of-range size")]
    Size(String),
    #[error("file {0:?} has an invalid sha256 (64 lowercase hex required)")]
    Sha256(String),
    #[error("required file {0} is missing")]
    MissingRequired(&'static str),
    #[error("unknown profile {profile:?} on {path:?}")]
    Profile { path: String, profile: String },
    #[error("file {0:?}: optional and component must be set together")]
    OptionalComponent(String),
    #[error("file {path:?} names unknown component {component:?}")]
    UnknownComponent { path: String, component: String },
    #[error("addon file {0:?} must be part of a component or a managed core addon")]
    AddonMode(String),
    #[error("invalid component id {0:?}")]
    ComponentId(String),
    #[error("duplicate component id {0:?}")]
    DuplicateComponent(String),
    #[error("component {component:?} depends on unknown {dep:?}")]
    UnknownDependency { component: String, dep: String },
    #[error("component dependency cycle involving {0:?}")]
    DependencyCycle(String),
    #[error("too many components or deletes")]
    TooMany,
    #[error("delete entry {0:?}: needs at least one sha256 or force:true")]
    DeleteNoHash(String),
    #[error("delete entry {0:?} is also a file of this release")]
    DeleteIsFile(String),
}

impl ManifestError {
    /// Stable error code for UI/logs.
    pub fn code(&self) -> &'static str {
        match self {
            ManifestError::LauncherTooOld(_) => "launcher_too_old",
            ManifestError::WrongChannel { .. } => "wrong_channel",
            ManifestError::Expired(_) => "feed_stale",
            ManifestError::TooLarge => "manifest_too_large",
            _ => "manifest_invalid",
        }
    }
}

/// Context-dependent checks. `Default` = structure only.
#[derive(Debug, Clone, Default)]
pub struct ValidateOptions {
    /// Requested channel; the manifest must match it (stops a test manifest served as stable).
    pub expected_channel: Option<String>,
    /// Current time for `expiresAt`; `None` skips the expiry check.
    pub now: Option<OffsetDateTime>,
    /// Expected `product`; `None` = the game client ([`PRODUCT`]). A launcher fetching the art layer asks for
    /// [`ART_PRODUCT`], so a game manifest can never be installed as art or the other way round.
    pub product: Option<String>,
}

impl ValidateOptions {
    /// Structure only, for a manifest of the product it names (publisher tools reading their own feed).
    pub fn for_product_of(m: &Manifest) -> ValidateOptions {
        ValidateOptions {
            product: Some(m.product.clone()),
            ..Default::default()
        }
    }
}

#[derive(Deserialize)]
struct Header {
    schema: u32,
}

/// Parse with the body cap and the schema gate. Does not run [`validate`].
pub fn parse(bytes: &[u8]) -> Result<Manifest, ManifestError> {
    if bytes.len() > MAX_BODY_BYTES {
        return Err(ManifestError::TooLarge);
    }
    let h: Header =
        serde_json::from_slice(bytes).map_err(|e| ManifestError::Json(e.to_string()))?;
    if h.schema != SCHEMA {
        return Err(ManifestError::LauncherTooOld(h.schema));
    }
    serde_json::from_slice(bytes).map_err(|e| ManifestError::Json(e.to_string()))
}

/// Parse and fully validate.
pub fn parse_validated(bytes: &[u8], opts: &ValidateOptions) -> Result<Manifest, ManifestError> {
    let m = parse(bytes)?;
    validate(&m, opts)?;
    Ok(m)
}

pub fn is_sha256_hex(s: &str) -> bool {
    s.len() == 64
        && s.bytes()
            .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

pub fn is_component_id(s: &str) -> bool {
    let b = s.as_bytes();
    !b.is_empty()
        && b.len() <= 64
        && (b[0].is_ascii_lowercase() || b[0].is_ascii_digit())
        && b[1..].iter().all(|c| {
            c.is_ascii_lowercase() || c.is_ascii_digit() || matches!(c, b'.' | b'_' | b'-')
        })
}

pub fn parse_version(s: &str) -> Option<semver::Version> {
    let v = semver::Version::parse(s).ok()?;
    // MAJOR.MINOR.PATCH[-pre]; build metadata is not allowed (it does not order).
    v.build.is_empty().then_some(v)
}

fn parse_ts(field: &'static str, s: &str) -> Result<OffsetDateTime, ManifestError> {
    let bad = || ManifestError::Timestamp {
        field,
        value: s.to_string(),
    };
    if !s.ends_with('Z') {
        return Err(bad());
    }
    OffsetDateTime::parse(s, &Rfc3339).map_err(|_| bad())
}

/// Every structural rule of §3.3.
pub fn validate(m: &Manifest, opts: &ValidateOptions) -> Result<(), ManifestError> {
    if m.schema != SCHEMA {
        return Err(ManifestError::LauncherTooOld(m.schema));
    }
    let expected = opts.product.as_deref().unwrap_or(PRODUCT);
    if !PRODUCTS.contains(&m.product.as_str()) || m.product != expected {
        return Err(ManifestError::Product(m.product.clone()));
    }
    if !CHANNELS.contains(&m.channel.as_str()) {
        return Err(ManifestError::UnknownChannel(m.channel.clone()));
    }
    if let Some(exp) = &opts.expected_channel
        && exp != &m.channel
    {
        return Err(ManifestError::WrongChannel {
            expected: exp.clone(),
            found: m.channel.clone(),
        });
    }
    if parse_version(&m.version).is_none() {
        return Err(ManifestError::Version(m.version.clone()));
    }
    for v in [
        &m.minimum_launcher_version,
        &m.previous_version,
        &m.rollback_of,
    ]
    .into_iter()
    .flatten()
    {
        if parse_version(v).is_none() {
            return Err(ManifestError::Version(v.clone()));
        }
    }
    parse_ts("createdAt", &m.created_at)?;
    if let Some(g) = &m.go_live {
        parse_ts("goLive", g)?;
    }
    if let Some(e) = &m.expires_at {
        let t = parse_ts("expiresAt", e)?;
        if let Some(now) = opts.now
            && now >= t
        {
            return Err(ManifestError::Expired(e.clone()));
        }
    }
    if m.notes.len() > MAX_NOTES_BYTES {
        return Err(ManifestError::TextTooLong("notes"));
    }
    for (name, v) in [
        ("requires.dbcSet", &m.requires.dbc_set),
        ("requires.serverCore", &m.requires.server_core),
    ] {
        if v.as_ref().is_some_and(|s| s.len() > MAX_TEXT_FIELD) {
            return Err(ManifestError::TextTooLong(name));
        }
    }
    if m.components.len() > MAX_COMPONENTS || m.deletes.len() > MAX_DELETES {
        return Err(ManifestError::TooMany);
    }
    validate_components(&m.components)?;
    validate_files(m)?;
    validate_deletes(m)?;
    Ok(())
}

fn check_profiles(path: &str, profiles: &Option<Vec<String>>) -> Result<(), ManifestError> {
    if let Some(ps) = profiles {
        for p in ps {
            if !PROFILES.contains(&p.as_str()) {
                return Err(ManifestError::Profile {
                    path: path.to_string(),
                    profile: p.clone(),
                });
            }
        }
    }
    Ok(())
}

fn validate_components(cs: &[Component]) -> Result<(), ManifestError> {
    let mut ids = BTreeSet::new();
    for c in cs {
        if !is_component_id(&c.id) {
            return Err(ManifestError::ComponentId(c.id.clone()));
        }
        if !ids.insert(c.id.as_str()) {
            return Err(ManifestError::DuplicateComponent(c.id.clone()));
        }
        if c.title.len() > MAX_TEXT_FIELD || c.description.len() > 8 * MAX_TEXT_FIELD {
            return Err(ManifestError::TextTooLong("component.title/description"));
        }
        check_profiles(&c.id, &c.profiles)?;
    }
    for c in cs {
        for d in &c.depends_on {
            if !ids.contains(d.as_str()) {
                return Err(ManifestError::UnknownDependency {
                    component: c.id.clone(),
                    dep: d.clone(),
                });
            }
        }
    }
    // Cycle detection (DFS with colours).
    let graph: BTreeMap<&str, Vec<&str>> = cs
        .iter()
        .map(|c| {
            (
                c.id.as_str(),
                c.depends_on.iter().map(String::as_str).collect(),
            )
        })
        .collect();
    let mut colour: BTreeMap<&str, u8> = BTreeMap::new();
    fn dfs<'a>(
        n: &'a str,
        g: &BTreeMap<&'a str, Vec<&'a str>>,
        colour: &mut BTreeMap<&'a str, u8>,
    ) -> Result<(), ManifestError> {
        match colour.get(n) {
            Some(1) => return Err(ManifestError::DependencyCycle(n.to_string())),
            Some(2) => return Ok(()),
            _ => {}
        }
        colour.insert(n, 1);
        for d in &g[n] {
            dfs(d, g, colour)?;
        }
        colour.insert(n, 2);
        Ok(())
    }
    for id in graph.keys() {
        dfs(id, &graph, &mut colour)?;
    }
    Ok(())
}

fn validate_files(m: &Manifest) -> Result<(), ManifestError> {
    let n = m.files.len();
    if !(1..=MAX_FILES).contains(&n) {
        return Err(ManifestError::FileCount(n));
    }
    let comp_ids: BTreeSet<&str> = m.components.iter().map(|c| c.id.as_str()).collect();
    let mut folded: HashSet<String> = HashSet::with_capacity(n);
    let mut prev: Option<&str> = None;
    for f in &m.files {
        if let Some(p) = prev
            && p.as_bytes() >= f.path.as_bytes()
        {
            return Err(ManifestError::NotSorted(f.path.clone()));
        }
        prev = Some(&f.path);
        validate_path(&f.path).map_err(|err| ManifestError::Path {
            path: f.path.clone(),
            err,
        })?;
        if f.size > MAX_SIZE {
            return Err(ManifestError::Size(f.path.clone()));
        }
        if !is_sha256_hex(&f.sha256) {
            return Err(ManifestError::Sha256(f.path.clone()));
        }
        check_profiles(&f.path, &f.profile)?;
        match (&f.component, f.optional) {
            (Some(c), true) => {
                if !comp_ids.contains(c.as_str()) {
                    return Err(ManifestError::UnknownComponent {
                        path: f.path.clone(),
                        component: c.clone(),
                    });
                }
            }
            (None, false) => {}
            _ => return Err(ManifestError::OptionalComponent(f.path.clone())),
        }
        if path::addon_folder(&f.path).is_some()
            && f.component.is_none()
            && !matches!(f.mode(), Mode::Managed | Mode::Required)
        {
            return Err(ManifestError::AddonMode(f.path.clone()));
        }
        if !folded.insert(path::fold(&f.path)) {
            return Err(ManifestError::DuplicatePath(f.path.clone()));
        }
    }
    // A path may not be both a file and a directory prefix of another file.
    for f in &m.files {
        let lf = path::fold(&f.path);
        for (i, _) in lf.match_indices('/') {
            if folded.contains(&lf[..i]) {
                return Err(ManifestError::FileDirClash(f.path[..i].to_string()));
            }
        }
    }
    if m.product == ART_PRODUCT {
        return validate_art(m);
    }
    for req in m.game_exe().required_files().iter().copied() {
        if !m.files.iter().any(|f| f.path.eq_ignore_ascii_case(req)) {
            return Err(ManifestError::MissingRequired(req));
        }
    }
    Ok(())
}

/// Launcher-art layer: flat `[a-z0-9-]+.<ext>` files only, no components or profile-restricted files.
fn validate_art(m: &Manifest) -> Result<(), ManifestError> {
    if !m.components.is_empty() {
        return Err(ManifestError::ArtLayer("components are not allowed".into()));
    }
    if m.game_exe.is_some() {
        return Err(ManifestError::ArtLayer("gameExe is not allowed".into()));
    }
    for f in &m.files {
        let flat = f.path.split_once('.').is_some_and(|(stem, ext)| {
            !stem.is_empty()
                && stem
                    .bytes()
                    .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-')
                && !ext.is_empty()
                && ext
                    .bytes()
                    .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit())
        });
        if !flat || f.profile.is_some() || f.component.is_some() {
            return Err(ManifestError::ArtLayer(format!(
                "not a flat art file: {}",
                f.path
            )));
        }
    }
    Ok(())
}

fn validate_deletes(m: &Manifest) -> Result<(), ManifestError> {
    let files: HashSet<String> = m.files.iter().map(|f| path::fold(&f.path)).collect();
    for d in &m.deletes {
        validate_path(&d.path).map_err(|err| ManifestError::Path {
            path: d.path.clone(),
            err,
        })?;
        if d.sha256.is_empty() && !d.force {
            return Err(ManifestError::DeleteNoHash(d.path.clone()));
        }
        if d.sha256.iter().any(|h| !is_sha256_hex(h)) {
            return Err(ManifestError::Sha256(d.path.clone()));
        }
        if files.contains(&path::fold(&d.path)) {
            return Err(ManifestError::DeleteIsFile(d.path.clone()));
        }
    }
    Ok(())
}

impl Manifest {
    /// The game executable this release starts ([`Manifest::game_exe`] or the default).
    pub fn game_exe(&self) -> GameExe {
        self.game_exe.unwrap_or_default()
    }

    /// Canonical serialisation used by the publisher (the signature covers these exact bytes).
    pub fn to_json_bytes(&self) -> Vec<u8> {
        let mut v = serde_json::to_vec_pretty(self).expect("manifest serialises");
        v.push(b'\n');
        v
    }

    /// Files for one profile with the given enabled components.
    pub fn targets<'a>(
        &'a self,
        profile: &'a str,
        enabled: &'a BTreeSet<String>,
    ) -> impl Iterator<Item = &'a FileEntry> + 'a {
        self.files
            .iter()
            .filter(move |f| f.applies_to(profile, enabled))
    }

    /// Requested components plus their transitive dependencies; unknown ids are ignored.
    pub fn resolve_components(&self, requested: &BTreeSet<String>) -> BTreeSet<String> {
        let by_id: BTreeMap<&str, &Component> =
            self.components.iter().map(|c| (c.id.as_str(), c)).collect();
        let mut out = BTreeSet::new();
        let mut stack: Vec<&str> = requested.iter().map(String::as_str).collect();
        while let Some(id) = stack.pop() {
            if let Some(c) = by_id.get(id)
                && out.insert(id.to_string())
            {
                stack.extend(c.depends_on.iter().map(String::as_str));
            }
        }
        out
    }

    pub fn total_size(&self) -> u64 {
        self.files.iter().map(|f| f.size).sum()
    }

    /// `goLive` as a time (`None` when absent or not RFC 3339 UTC; [`validate`] rejects the latter).
    pub fn go_live_time(&self) -> Option<OffsetDateTime> {
        self.go_live
            .as_deref()
            .and_then(|g| parse_ts("goLive", g).ok())
    }

    /// True when the release may be applied at `now`: no `goLive`, or `goLive` ≤ `now`.
    pub fn is_live_at(&self, now: OffsetDateTime) -> bool {
        match &self.go_live {
            None => true,
            Some(_) => self.go_live_time().is_some_and(|t| t <= now),
        }
    }
}

#[cfg(test)]
mod tests;
