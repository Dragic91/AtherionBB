//! The player's own add-ons (`Interface\AddOns\<Folder>\`) and their per-character enable state
//! (`WTF\Account\<ACCOUNT>\<Realm>\<Character>\AddOns.txt`), as the 3.3.5a client keeps them.
//!
//! - Catalog: every non-`Blizzard_` folder with its `.toc` metadata (colour codes stripped), missing
//!   required dependencies, out-of-date Interface versions (the game is [`GAME_INTERFACE`]) and which
//!   installed add-ons require it. Folders installed by a release (feed components) are marked
//!   `managed` and are never deleted here.
//! - `AddOns.txt`: one `<Folder>: enabled` / `<Folder>: disabled` line per add-on. Lines we do not
//!   understand are kept as they are, the file's line ending is kept (CRLF when new), a missing entry
//!   means the add-on's default (enabled unless its `.toc` says `DefaultState: disabled`).
//! - Writes touch only `AddOns.txt` files below `WTF\Account\`, always tmp + rename. The caller backs
//!   up `WTF\` first and refuses while the game is running.
//! - Delete moves one add-on folder to the Recycle Bin (Windows) or, when that is not possible, to
//!   `.bronzebeard\deleted-addons\<ts>\` inside the profile; nothing is erased outright.

use std::collections::{BTreeMap, BTreeSet};
use std::path::{Path, PathBuf};

use serde::Serialize;

use crate::error::{ClientError, Result};

/// `## Interface:` of the 3.3.5a client (build 12340).
pub const GAME_INTERFACE: u32 = 30300;
/// `.toc` files larger than this are read only up to here (headers sit at the top).
const MAX_TOC: usize = 256 * 1024;
const MAX_FIELD: usize = 1024;

/// Remove WoW UI escapes: `|cAARRGGBB` colour starts, `|r` resets, `|T…|t` textures, `||` → `|`.
pub fn strip_codes(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    let mut it = s.chars().peekable();
    while let Some(c) = it.next() {
        if c != '|' {
            out.push(c);
            continue;
        }
        match it.peek().copied() {
            Some('c' | 'C') => {
                it.next();
                for _ in 0..8 {
                    if it.peek().is_some_and(|h| h.is_ascii_hexdigit()) {
                        it.next();
                    }
                }
            }
            Some('r' | 'R') => {
                it.next();
            }
            Some('T') => {
                it.next();
                // texture until the closing |t
                while let Some(x) = it.next() {
                    if x == '|' && it.peek() == Some(&'t') {
                        it.next();
                        break;
                    }
                }
            }
            Some('|') => {
                it.next();
                out.push('|');
            }
            _ => out.push('|'),
        }
    }
    out.trim().to_string()
}

/// The `## Key: Value` header of an add-on's `.toc`.
#[derive(Debug, Clone, Default, PartialEq, Eq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Toc {
    pub title: String,
    pub notes: String,
    pub version: String,
    pub author: String,
    /// `## Interface:` (None when missing or not a number)
    pub interface: Option<u32>,
    /// `Dependencies`, `RequiredDeps`, `Dep*`
    pub deps: Vec<String>,
    pub optional_deps: Vec<String>,
    pub saved_variables: Vec<String>,
    pub saved_variables_per_character: Vec<String>,
    pub load_on_demand: bool,
    /// false when the `.toc` says `## DefaultState: disabled`
    pub default_enabled: bool,
}

fn list(v: &str) -> Vec<String> {
    v.split(',')
        .map(strip_codes)
        .filter(|x| !x.is_empty())
        .collect()
}

fn push_unique(into: &mut Vec<String>, items: Vec<String>) {
    for i in items {
        if !into.iter().any(|x| x.eq_ignore_ascii_case(&i)) {
            into.push(i);
        }
    }
}

/// Parse `.toc` text (UTF-8 with or without BOM, CRLF or LF). Unknown and localised tags
/// (`Title-deDE`, `X-*`) are ignored; file lines are not read.
pub fn parse_toc(text: &str) -> Toc {
    let mut t = Toc {
        default_enabled: true,
        ..Toc::default()
    };
    let text = text.strip_prefix('\u{feff}').unwrap_or(text);
    for line in text.lines() {
        let Some(h) = line.trim_start().strip_prefix("##") else {
            continue;
        };
        let Some((k, v)) = h.split_once(':') else {
            continue;
        };
        let key = k.trim().to_ascii_lowercase();
        let v: String = v.trim().chars().take(MAX_FIELD).collect();
        match key.as_str() {
            "title" => t.title = strip_codes(&v),
            "notes" => t.notes = strip_codes(&v),
            "version" => t.version = strip_codes(&v),
            "author" => t.author = strip_codes(&v),
            "interface" => {
                t.interface = v
                    .split(|c: char| !c.is_ascii_digit())
                    .next()
                    .and_then(|n| n.parse().ok())
            }
            "optionaldeps" => push_unique(&mut t.optional_deps, list(&v)),
            "savedvariables" => push_unique(&mut t.saved_variables, list(&v)),
            "savedvariablespercharacter" => {
                push_unique(&mut t.saved_variables_per_character, list(&v))
            }
            "loadondemand" => t.load_on_demand = v.trim() == "1",
            "defaultstate" => t.default_enabled = !v.trim().eq_ignore_ascii_case("disabled"),
            k if k == "requireddeps" || (k.starts_with("dep") && !k.contains('-')) => {
                push_unique(&mut t.deps, list(&v))
            }
            _ => {}
        }
    }
    t
}

/// One folder in `Interface\AddOns\`.
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct AddonInfo {
    pub folder: String,
    /// `<Folder>\<Folder>.toc` exists (without it the client ignores the folder)
    pub has_toc: bool,
    #[serde(flatten)]
    pub toc: Toc,
    /// installed by a release (feed): kept by updates, never deleted from here
    pub managed: bool,
    /// the feed component that installed it, when known
    pub component: Option<String>,
    /// Interface missing or older than the game's
    pub outdated: bool,
    /// Interface newer than the game's
    pub too_new: bool,
    /// required dependencies that are not installed
    pub missing_deps: Vec<String>,
    /// installed add-ons that require this one
    pub dependents: Vec<String>,
}

/// Folders a release installed: lowercase folder → component id (None = core / managed folder).
pub type Owned = BTreeMap<String, Option<String>>;

pub fn addons_dir(root: &Path) -> PathBuf {
    root.join("Interface").join("AddOns")
}

fn read_capped(p: &Path) -> Option<String> {
    use std::io::Read;
    let f = std::fs::File::open(p).ok()?;
    let mut b = Vec::new();
    f.take(MAX_TOC as u64).read_to_end(&mut b).ok()?;
    Some(String::from_utf8_lossy(&b).into_owned())
}

/// Every add-on folder of the profile (no `Blizzard_*`: those live in the client's MPQs), sorted
/// by folder name without case.
pub fn scan(root: &Path, owned: &Owned) -> Vec<AddonInfo> {
    let dir = addons_dir(root);
    let mut out: Vec<AddonInfo> = vec![];
    for e in std::fs::read_dir(&dir).into_iter().flatten().flatten() {
        let folder = e.file_name().to_string_lossy().to_string();
        if !e.file_type().is_ok_and(|t| t.is_dir())
            || folder.starts_with('.')
            || folder.to_ascii_lowercase().starts_with("blizzard_")
        {
            continue;
        }
        let toc_text = read_capped(&e.path().join(format!("{folder}.toc")));
        let mut toc = toc_text.as_deref().map(parse_toc).unwrap_or(Toc {
            default_enabled: true,
            ..Toc::default()
        });
        if toc.title.is_empty() {
            toc.title = folder.clone();
        }
        let own = owned.get(&folder.to_ascii_lowercase());
        out.push(AddonInfo {
            has_toc: toc_text.is_some(),
            outdated: toc.interface.is_none_or(|v| v < GAME_INTERFACE),
            too_new: toc.interface.is_some_and(|v| v > GAME_INTERFACE),
            managed: own.is_some(),
            component: own.cloned().flatten(),
            folder,
            toc,
            missing_deps: vec![],
            dependents: vec![],
        });
    }
    out.sort_by_key(|a| a.folder.to_ascii_lowercase());
    let have: BTreeSet<String> = out.iter().map(|a| a.folder.to_ascii_lowercase()).collect();
    let deps: Vec<(String, Vec<String>)> = out
        .iter()
        .map(|a| (a.folder.clone(), a.toc.deps.clone()))
        .collect();
    for a in &mut out {
        a.missing_deps = a
            .toc
            .deps
            .iter()
            .filter(|d| {
                let l = d.to_ascii_lowercase();
                !have.contains(&l) && !l.starts_with("blizzard_")
            })
            .cloned()
            .collect();
        a.dependents = deps
            .iter()
            .filter(|(_, ds)| ds.iter().any(|d| d.eq_ignore_ascii_case(&a.folder)))
            .map(|(f, _)| f.clone())
            .collect();
    }
    out
}

// ------------------------------------------------------------------ AddOns.txt

pub const ADDONS_TXT: &str = "AddOns.txt";

/// `Name: enabled` / `Name: disabled` (any case, spaces around the colon allowed) → (name, on).
pub fn parse_line(line: &str) -> Option<(&str, bool)> {
    let (name, v) = line.rsplit_once(':')?;
    let name = name.trim();
    if name.is_empty() {
        return None;
    }
    match v.trim().to_ascii_lowercase().as_str() {
        "enabled" => Some((name, true)),
        "disabled" => Some((name, false)),
        _ => None,
    }
}

/// Entries of an `AddOns.txt` (name as written → enabled; the last line for a name wins).
pub fn read_entries(text: &str) -> BTreeMap<String, bool> {
    let mut m: BTreeMap<String, bool> = BTreeMap::new();
    let text = text.strip_prefix('\u{feff}').unwrap_or(text);
    for l in text.lines() {
        if let Some((n, on)) = parse_line(l) {
            m.retain(|k, _| !k.eq_ignore_ascii_case(n));
            m.insert(n.to_string(), on);
        }
    }
    m
}

/// Set the given add-ons in `AddOns.txt` text. Existing lines for them are rewritten in place
/// (name spelling kept), new ones are appended in the order given, every other line is kept byte
/// for byte. Line ending: the file's own (CRLF for an empty file). Returns (text, changed).
pub fn set_entries(old: &str, changes: &[(String, bool)]) -> (String, bool) {
    let nl = if old.contains("\r\n") || !old.contains('\n') {
        "\r\n"
    } else {
        "\n"
    };
    let state = |on: bool| if on { "enabled" } else { "disabled" };
    let mut done = vec![false; changes.len()];
    let mut out: Vec<String> = vec![];
    let body = old.strip_suffix('\n').unwrap_or(old);
    if !body.is_empty() {
        for raw in body.split('\n') {
            let l = raw.strip_suffix('\r').unwrap_or(raw);
            let hit = parse_line(l.strip_prefix('\u{feff}').unwrap_or(l)).and_then(|(n, _)| {
                changes
                    .iter()
                    .position(|(c, _)| c.eq_ignore_ascii_case(n))
                    .map(|i| (n.to_string(), i))
            });
            match hit {
                Some((n, i)) => {
                    done[i] = true;
                    let bom = if l.starts_with('\u{feff}') {
                        "\u{feff}"
                    } else {
                        ""
                    };
                    out.push(format!("{bom}{n}: {}", state(changes[i].1)));
                }
                None => out.push(l.to_string()),
            }
        }
    }
    for (i, (n, on)) in changes.iter().enumerate() {
        if !done[i] && !changes[..i].iter().any(|(c, _)| c.eq_ignore_ascii_case(n)) {
            out.push(format!("{n}: {}", state(*on)));
        }
    }
    let mut s = out.join(nl);
    if !s.is_empty() {
        s.push_str(nl);
    }
    let changed = s != old;
    (s, changed)
}

/// A character folder below `WTF\Account\`.
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct CharacterAddons {
    pub account: String,
    pub realm: String,
    pub name: String,
    /// `ACCOUNT/Realm/Name`: what the UI sends back as the target
    pub key: String,
    pub has_file: bool,
    /// the explicit lines of its AddOns.txt
    pub entries: BTreeMap<String, bool>,
}

fn subdirs(p: &Path) -> Vec<(String, PathBuf)> {
    let mut v: Vec<(String, PathBuf)> = std::fs::read_dir(p)
        .into_iter()
        .flatten()
        .flatten()
        .filter(|e| e.file_type().is_ok_and(|t| t.is_dir()))
        .map(|e| (e.file_name().to_string_lossy().to_string(), e.path()))
        .filter(|(n, _)| !n.starts_with('.') && !n.eq_ignore_ascii_case("SavedVariables"))
        .collect();
    v.sort_by_key(|(n, _)| n.to_ascii_lowercase());
    v
}

fn account_root(root: &Path) -> PathBuf {
    root.join("WTF").join("Account")
}

/// Every `WTF\Account\<ACCOUNT>\<Realm>\<Character>\` folder (a character the client has seen).
pub fn characters(root: &Path) -> Vec<CharacterAddons> {
    let mut out = vec![];
    for (acc, ap) in subdirs(&account_root(root)) {
        for (realm, rp) in subdirs(&ap) {
            for (name, cp) in subdirs(&rp) {
                let f = cp.join(ADDONS_TXT);
                let text = std::fs::read_to_string(&f).ok();
                out.push(CharacterAddons {
                    key: format!("{acc}/{realm}/{name}"),
                    has_file: text.is_some(),
                    entries: text.as_deref().map(read_entries).unwrap_or_default(),
                    account: acc.clone(),
                    realm: realm.clone(),
                    name,
                });
            }
        }
    }
    out
}

/// A folder name we accept from the UI: one plain path segment that can sit in AddOns.txt.
pub fn valid_folder(name: &str) -> bool {
    !name.is_empty()
        && name.len() <= 128
        && name.trim() == name
        && name != "."
        && name != ".."
        && !name.starts_with('.')
        && !name.chars().any(|c| {
            c.is_control() || matches!(c, '/' | '\\' | ':' | '*' | '?' | '"' | '<' | '>' | '|')
        })
}

#[derive(Debug, Clone, Default, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct EnableResult {
    /// AddOns.txt files written, relative to the profile (`WTF/Account/...`)
    pub files: Vec<String>,
}

/// Write enable states. `character`: a key from [`characters`], or None = every character of
/// every account (plus an account-level `WTF\Account\<ACCOUNT>\AddOns.txt` where one exists).
/// The caller has checked that the game is not running and backed up `WTF\`.
pub fn set_enabled(
    root: &Path,
    character: Option<&str>,
    changes: &[(String, bool)],
) -> Result<EnableResult> {
    if let Some((bad, _)) = changes.iter().find(|(n, _)| !valid_folder(n)) {
        return Err(ClientError::new(
            "invalid_input",
            format!("not an add-on folder name: {bad:?}"),
        ));
    }
    let chars = characters(root);
    let mut files: Vec<PathBuf> = match character {
        Some(k) => {
            let c = chars.iter().find(|c| c.key == k).ok_or_else(|| {
                ClientError::new("no_character", format!("no WTF folder for {k}"))
            })?;
            vec![
                account_root(root)
                    .join(&c.account)
                    .join(&c.realm)
                    .join(&c.name)
                    .join(ADDONS_TXT),
            ]
        }
        None => {
            if chars.is_empty() {
                return Err(ClientError::new(
                    "no_character",
                    "no character has logged in with this profile yet",
                ));
            }
            chars
                .iter()
                .map(|c| {
                    account_root(root)
                        .join(&c.account)
                        .join(&c.realm)
                        .join(&c.name)
                        .join(ADDONS_TXT)
                })
                .collect()
        }
    };
    if character.is_none() {
        for (_, ap) in subdirs(&account_root(root)) {
            let f = ap.join(ADDONS_TXT);
            if f.is_file() {
                files.push(f);
            }
        }
    }
    let mut res = EnableResult::default();
    for f in files {
        let old = match std::fs::read(&f) {
            Ok(b) => String::from_utf8_lossy(&b).into_owned(),
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => String::new(),
            Err(e) => return Err(ClientError::io(&f, e)),
        };
        let (new, changed) = set_entries(&old, changes);
        if changed {
            crate::replace_file(&f, new.as_bytes())?;
            res.files.push(
                f.strip_prefix(root)
                    .unwrap_or(&f)
                    .to_string_lossy()
                    .replace('\\', "/"),
            );
        }
    }
    Ok(res)
}

// ------------------------------------------------------------------ delete

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Deleted {
    pub folder: String,
    /// moved to the Windows Recycle Bin
    pub recycled: bool,
    /// otherwise: where it was moved inside the profile
    pub moved_to: Option<String>,
}

fn is_link(md: &std::fs::Metadata) -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        if md.file_attributes() & 0x400 != 0 {
            return true; // FILE_ATTRIBUTE_REPARSE_POINT (symlink, junction)
        }
    }
    md.file_type().is_symlink()
}

/// Delete one of the player's own add-on folders: Recycle Bin when `recycle` and possible,
/// otherwise moved to `.bronzebeard\deleted-addons\<ts>\<Folder>`. Refuses `Blizzard_*`, folders
/// a release installed, links and anything that is not a direct sub-folder of `Interface\AddOns`.
pub fn delete(root: &Path, folder: &str, owned: &Owned, recycle: bool) -> Result<Deleted> {
    if !valid_folder(folder) || folder.to_ascii_lowercase().starts_with("blizzard_") {
        return Err(ClientError::new(
            "invalid_input",
            format!("not a user add-on folder: {folder:?}"),
        ));
    }
    if owned.contains_key(&folder.to_ascii_lowercase()) {
        return Err(ClientError::new(
            "managed_addon",
            format!("{folder} is installed by the release; turn its component off instead"),
        ));
    }
    let dir = addons_dir(root).join(folder);
    let md = std::fs::symlink_metadata(&dir).map_err(|e| ClientError::io(&dir, e))?;
    if is_link(&md) || !md.is_dir() {
        return Err(ClientError::new(
            "reparse_point",
            format!("{} is not a plain folder", dir.display()),
        ));
    }
    for e in walkdir::WalkDir::new(&dir).follow_links(false) {
        let e = e.map_err(|x| ClientError::new("io", x.to_string()))?;
        if e.metadata().is_ok_and(|m| is_link(&m)) {
            return Err(ClientError::new(
                "reparse_point",
                format!("{} is a link", e.path().display()),
            ));
        }
    }
    if recycle && recycle_bin(&dir) {
        return Ok(Deleted {
            folder: folder.to_string(),
            recycled: true,
            moved_to: None,
        });
    }
    let aside = root
        .join(bb_update::state::META_DIR)
        .join("deleted-addons")
        .join(crate::stamp());
    std::fs::create_dir_all(&aside).map_err(|e| ClientError::io(&aside, e))?;
    let to = aside.join(folder);
    std::fs::rename(&dir, &to).map_err(|e| ClientError::io(&dir, e))?;
    Ok(Deleted {
        folder: folder.to_string(),
        recycled: false,
        moved_to: Some(to.display().to_string()),
    })
}

/// Move `path` to the Recycle Bin. Never deletes permanently without asking: when the bin
/// cannot take it, Windows asks the player (FOF_WANTNUKEWARNING); a "no" returns false.
#[cfg(windows)]
fn recycle_bin(path: &Path) -> bool {
    use std::os::windows::ffi::OsStrExt;
    use windows_sys::Win32::UI::Shell::{
        FO_DELETE, FOF_ALLOWUNDO, FOF_NOCONFIRMATION, FOF_NOERRORUI, FOF_SILENT,
        FOF_WANTNUKEWARNING, SHFILEOPSTRUCTW, SHFileOperationW,
    };
    let Ok(abs) = std::path::absolute(path) else {
        return false;
    };
    // double-NUL-terminated list with one entry
    let from: Vec<u16> = abs.as_os_str().encode_wide().chain([0, 0]).collect();
    let mut op = SHFILEOPSTRUCTW {
        wFunc: FO_DELETE,
        pFrom: from.as_ptr(),
        fFlags: (FOF_ALLOWUNDO
            | FOF_NOCONFIRMATION
            | FOF_SILENT
            | FOF_NOERRORUI
            | FOF_WANTNUKEWARNING) as u16,
        ..Default::default()
    };
    // SAFETY: `op` points at `from`, a NUL-NUL-terminated UTF-16 buffer that outlives the call.
    let rc = unsafe { SHFileOperationW(&mut op) };
    rc == 0 && op.fAnyOperationsAborted == 0 && !path.exists()
}

#[cfg(not(windows))]
fn recycle_bin(_path: &Path) -> bool {
    false
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fixture() -> PathBuf {
        Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/fixtures/addons/profile")
    }
    /// Copy the fixture profile into a temp dir (tests never write the fixtures).
    fn copy_fixture() -> tempfile::TempDir {
        let t = tempfile::tempdir().unwrap();
        let src = fixture();
        for e in walkdir::WalkDir::new(&src) {
            let e = e.unwrap();
            let to = t.path().join(e.path().strip_prefix(&src).unwrap());
            if e.file_type().is_dir() {
                std::fs::create_dir_all(&to).unwrap();
            } else {
                std::fs::copy(e.path(), &to).unwrap();
            }
        }
        t
    }
    fn txt(root: &Path, rel: &str) -> String {
        std::fs::read_to_string(root.join(rel)).unwrap()
    }
    const THORGRIM: &str = "WTF/Account/BOB/Atherion - Warcraft Reborn/Thorgrim/AddOns.txt";
    const HILDRA: &str = "WTF/Account/BOB/Atherion - Warcraft Reborn/Hildra/AddOns.txt";
    const KAZREK: &str = "WTF/Account/ALT/Other Realm/Kazrek/AddOns.txt";

    #[test]
    fn strip_codes_removes_colours_textures_and_resets() {
        assert_eq!(strip_codes("|cff00ff00Questie|r v9"), "Questie v9");
        assert_eq!(strip_codes("|CFFFF0000Red|R"), "Red");
        assert_eq!(strip_codes("|TInterface\\Icons\\X:16|t Bags"), "Bags");
        assert_eq!(strip_codes("a || b"), "a | b");
        assert_eq!(strip_codes("plain"), "plain");
        assert_eq!(strip_codes("|cff12"), "", "short colour code at the end");
    }

    #[test]
    fn parses_toc_fixture_with_bom_crlf_and_colours() {
        let t = parse_toc(
            &std::fs::read_to_string(fixture().join("Interface/AddOns/DBM-Core/DBM-Core.toc"))
                .unwrap(),
        );
        assert_eq!(t.title, "<DBM> Core");
        assert_eq!(t.notes, "Deadly Boss Mods core");
        assert_eq!(t.version, "4.52 r4442");
        assert_eq!(t.author, "Tandanu & Nitram");
        assert_eq!(t.interface, Some(30300));
        assert!(t.deps.is_empty());
        assert_eq!(t.optional_deps, ["DBM-GUI"]);
        assert_eq!(t.saved_variables, ["DBM_SavedOptions", "DBT_SavedOptions"]);
        assert_eq!(t.saved_variables_per_character, ["DBM_UsedProfile"]);
        assert!(!t.load_on_demand && t.default_enabled);
    }

    #[test]
    fn toc_dependency_tags_and_default_state() {
        let t = parse_toc(
            "## Dependencies: A, B\n## RequiredDeps: b, C\n## Dep1: D\n## OptionalDeps: E,,F\n## LoadOnDemand: 1\n## DefaultState: Disabled\n## Interface: 20400 \n## Title-deDE: X\n## X-Dep: nope\n",
        );
        assert_eq!(
            t.deps,
            ["A", "B", "C", "D"],
            "deduplicated without case, in order"
        );
        assert_eq!(t.optional_deps, ["E", "F"]);
        assert!(t.load_on_demand && !t.default_enabled);
        assert_eq!(t.interface, Some(20400));
        assert_eq!(t.title, "", "localised titles are ignored");
        let empty = parse_toc("Some.lua\n# comment\n## Interface: abc\n");
        assert_eq!(empty.interface, None);
        assert!(empty.default_enabled);
    }

    #[test]
    fn scan_fixture_catalog() {
        let mut owned = Owned::new();
        owned.insert("questie".into(), Some("addon.questie".into()));
        let a = scan(&fixture(), &owned);
        let names: Vec<&str> = a.iter().map(|x| x.folder.as_str()).collect();
        assert_eq!(
            names,
            [
                "Bagnon",
                "Bagnon_Config",
                "DBM-Core",
                "DBM-GUI",
                "DBM-Party-WotLK",
                "NoToc",
                "OldMeter",
                "Questie"
            ],
            "Blizzard_* skipped, sorted"
        );
        let by = |f: &str| a.iter().find(|x| x.folder == f).unwrap();
        let core = by("DBM-Core");
        assert_eq!(core.dependents, ["DBM-GUI", "DBM-Party-WotLK"]);
        assert!(!core.outdated && !core.managed);
        let old = by("OldMeter");
        assert!(old.outdated && !old.too_new);
        assert_eq!(old.missing_deps, ["LibStub", "MissingLib"]);
        assert!(
            by("Bagnon").missing_deps.is_empty(),
            "optional deps are never missing"
        );
        assert_eq!(by("Bagnon_Config").toc.deps, ["Bagnon"]);
        assert!(!by("Bagnon_Config").toc.default_enabled);
        let nt = by("NoToc");
        assert!(!nt.has_toc && nt.outdated);
        assert_eq!(nt.toc.title, "NoToc", "title falls back to the folder");
        let q = by("Questie");
        assert!(q.managed);
        assert_eq!(q.component.as_deref(), Some("addon.questie"));
    }

    #[test]
    fn addons_txt_lines() {
        assert_eq!(parse_line("DBM-Core: enabled"), Some(("DBM-Core", true)));
        assert_eq!(parse_line("Bagnon :  DISABLED "), Some(("Bagnon", false)));
        assert_eq!(parse_line("not an addon line"), None);
        assert_eq!(parse_line(": enabled"), None);
        assert_eq!(parse_line("X: maybe"), None);
        let m = read_entries(&txt(&fixture(), THORGRIM));
        assert_eq!(m.len(), 5);
        assert_eq!(m.get("OldMeter"), Some(&false));
        assert_eq!(m.get("SomethingUninstalled"), Some(&true));
    }

    #[test]
    fn set_entries_keeps_unknown_lines_order_and_crlf() {
        let old = txt(&fixture(), THORGRIM);
        let (new, changed) = set_entries(
            &old,
            &[
                ("oldmeter".into(), true),
                ("Bagnon".into(), false),
                ("NewOne".into(), false),
            ],
        );
        assert!(changed);
        assert_eq!(
            new,
            "DBM-Core: enabled\r\nDBM-GUI: enabled\r\nOldMeter: enabled\r\nSomethingUninstalled: enabled\r\nnot an addon line\r\nBagnon: disabled\r\nNewOne: disabled\r\n",
            "name spelling kept, unknown lines kept, new entries appended"
        );
        let (again, changed) = set_entries(&new, &[("OldMeter".into(), true)]);
        assert!(!changed, "idempotent");
        assert_eq!(again, new);
        // LF files stay LF; empty files become CRLF; a missing final newline is added
        let (lf, _) = set_entries("A: enabled\n", &[("B".into(), true)]);
        assert_eq!(lf, "A: enabled\nB: enabled\n");
        let (fresh, _) = set_entries("", &[("A".into(), false), ("a".into(), true)]);
        assert_eq!(
            fresh, "A: disabled\r\n",
            "first of duplicate names wins when appending"
        );
        let (nofinal, _) = set_entries("A: enabled", &[("A".into(), false)]);
        assert_eq!(nofinal, "A: disabled\r\n");
        let (bom, _) = set_entries("\u{feff}A: enabled\r\n", &[("A".into(), false)]);
        assert_eq!(bom, "\u{feff}A: disabled\r\n");
    }

    #[test]
    fn characters_of_fixture() {
        let c = characters(&fixture());
        let keys: Vec<&str> = c.iter().map(|x| x.key.as_str()).collect();
        assert_eq!(
            keys,
            [
                "ALT/Other Realm/Kazrek",
                "BOB/Atherion - Warcraft Reborn/Hildra",
                "BOB/Atherion - Warcraft Reborn/Thorgrim"
            ],
            "SavedVariables is not a realm"
        );
        assert!(!c[1].has_file && c[1].entries.is_empty());
        assert_eq!(c[0].entries.get("Bagnon"), Some(&false));
    }

    #[test]
    fn set_enabled_for_one_character_and_for_all() {
        let t = copy_fixture();
        let r = t.path();
        let res = set_enabled(
            r,
            Some("BOB/Atherion - Warcraft Reborn/Hildra"),
            &[("Bagnon".into(), false)],
        )
        .unwrap();
        assert_eq!(res.files, [HILDRA]);
        assert_eq!(txt(r, HILDRA), "Bagnon: disabled\r\n", "created with CRLF");
        assert_eq!(
            txt(r, THORGRIM),
            txt(&fixture(), THORGRIM),
            "others untouched"
        );

        let res = set_enabled(
            r,
            None,
            &[("DBM-Core".into(), false), ("Bagnon".into(), true)],
        )
        .unwrap();
        assert_eq!(res.files.len(), 3);
        assert_eq!(
            txt(r, KAZREK),
            "Bagnon: enabled\nDBM-Core: disabled\n",
            "LF kept"
        );
        assert!(txt(r, THORGRIM).starts_with("DBM-Core: disabled\r\n"));
        assert!(txt(r, THORGRIM).contains("not an addon line\r\n"));
        // an account-level file is edited for "all characters" when it exists
        std::fs::write(r.join("WTF/Account/BOB/AddOns.txt"), "Bagnon: disabled\r\n").unwrap();
        let res = set_enabled(r, None, &[("Bagnon".into(), true)]).unwrap();
        assert_eq!(res.files, ["WTF/Account/BOB/AddOns.txt"]);

        assert!(set_enabled(r, Some("BOB/Nope/Nobody"), &[("A".into(), true)]).is_err());
        assert!(set_enabled(r, Some("../x"), &[("A".into(), true)]).is_err());
        for bad in [
            "../Evil",
            "a/b",
            "a\\b",
            "x: enabled",
            "",
            " lead",
            "line\nbreak",
        ] {
            assert!(
                set_enabled(r, None, &[(bad.into(), true)]).is_err(),
                "{bad:?}"
            );
        }
        let empty = tempfile::tempdir().unwrap();
        assert_eq!(
            set_enabled(empty.path(), None, &[("A".into(), true)])
                .unwrap_err()
                .code,
            "no_character"
        );
    }

    #[test]
    fn delete_moves_aside_and_refuses_what_is_not_ours() {
        let t = copy_fixture();
        let r = t.path();
        let mut owned = Owned::new();
        owned.insert("questie".into(), Some("addon.questie".into()));
        let d = delete(r, "OldMeter", &owned, false).unwrap();
        assert!(!d.recycled);
        let to = PathBuf::from(d.moved_to.unwrap());
        assert!(to.join("OldMeter.toc").is_file());
        assert!(to.starts_with(r.join(".bronzebeard/deleted-addons")));
        assert!(!r.join("Interface/AddOns/OldMeter").exists());
        assert_eq!(
            delete(r, "Questie", &owned, false).unwrap_err().code,
            "managed_addon"
        );
        for bad in ["Blizzard_Calendar", "..", "../WTF", "Missing", "Data"] {
            assert!(delete(r, bad, &owned, false).is_err(), "{bad}");
        }
        assert!(r.join("WTF/Config.wtf").is_file());
    }
}
