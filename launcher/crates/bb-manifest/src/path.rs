//! Path rules for manifest entries (LAUNCHER.md §3.3 "File entry fields" + "Protected paths").

use thiserror::Error;

/// Longest relative path allowed in a manifest (leaves room under the 120-char profile root, §2.2).
pub const MAX_PATH_LEN: usize = 220;

#[derive(Debug, Clone, PartialEq, Eq, Error)]
pub enum PathError {
    #[error("path is empty")]
    Empty,
    #[error("path longer than {MAX_PATH_LEN} characters")]
    TooLong,
    #[error("path is absolute or starts with '/'")]
    Absolute,
    #[error("path contains a backslash")]
    Backslash,
    #[error("path contains a non-printable or non-ASCII character")]
    NotPrintableAscii,
    #[error("path contains a forbidden character ({0:?})")]
    ForbiddenChar(char),
    #[error("path has an empty segment")]
    EmptySegment,
    #[error("path has a '.' or '..' segment")]
    DotSegment,
    #[error("path segment ends with a dot or a space")]
    TrailingDotOrSpace,
    #[error("path segment is a Windows reserved name ({0})")]
    ReservedName(String),
    #[error("path is protected (player data or launcher metadata): {0}")]
    Protected(&'static str),
}

const RESERVED: [&str; 4] = ["CON", "PRN", "AUX", "NUL"];

fn is_reserved(segment: &str) -> bool {
    // Reserved with any extension: "NUL.txt", "com1.dll", ...
    let stem = segment.split('.').next().unwrap_or("").to_ascii_uppercase();
    if RESERVED.contains(&stem.as_str()) {
        return true;
    }
    if stem.len() == 4 && (stem.starts_with("COM") || stem.starts_with("LPT")) {
        let d = stem.as_bytes()[3];
        return (b'1'..=b'9').contains(&d);
    }
    false
}

/// Syntax rules only (no protected-path rule).
pub fn validate_syntax(path: &str) -> Result<(), PathError> {
    if path.is_empty() {
        return Err(PathError::Empty);
    }
    if path.len() > MAX_PATH_LEN {
        return Err(PathError::TooLong);
    }
    for c in path.chars() {
        if !(' '..='~').contains(&c) {
            return Err(PathError::NotPrintableAscii);
        }
        if c == '\\' {
            return Err(PathError::Backslash);
        }
        if matches!(c, ':' | '*' | '?' | '"' | '<' | '>' | '|') {
            return Err(PathError::ForbiddenChar(c));
        }
    }
    if path.starts_with('/') {
        return Err(PathError::Absolute);
    }
    for seg in path.split('/') {
        if seg.is_empty() {
            return Err(PathError::EmptySegment);
        }
        if seg == "." || seg == ".." {
            return Err(PathError::DotSegment);
        }
        if seg.ends_with('.') || seg.ends_with(' ') {
            return Err(PathError::TrailingDotOrSpace);
        }
        if is_reserved(seg) {
            return Err(PathError::ReservedName(seg.to_string()));
        }
    }
    Ok(())
}

/// Protected-path rule (§3.3): player data, caches, launcher metadata, dot-files.
pub fn protected_reason(path: &str) -> Option<&'static str> {
    let segs: Vec<&str> = path.split('/').collect();
    let first = segs[0];
    let tops: [(&str, &'static str); 5] = [
        ("WTF", "WTF/"),
        ("Cache", "Cache/"),
        ("Logs", "Logs/"),
        ("Errors", "Errors/"),
        ("Screenshots", "Screenshots/"),
    ];
    for (top, reason) in tops {
        if first.eq_ignore_ascii_case(top) {
            return Some(reason);
        }
    }
    if segs.iter().any(|s| s.starts_with('.')) {
        return Some("dot-file or dot-dir (.bronzebeard/, .coa-launcher/, ...)");
    }
    if segs
        .iter()
        .any(|s| s.eq_ignore_ascii_case("SavedVariables"))
    {
        return Some("SavedVariables/");
    }
    if segs
        .last()
        .is_some_and(|s| s.eq_ignore_ascii_case("realmlist.wtf"))
    {
        return Some("realmlist.wtf");
    }
    None
}

/// Full rule set for a manifest file or delete path.
pub fn validate_path(path: &str) -> Result<(), PathError> {
    validate_syntax(path)?;
    if let Some(r) = protected_reason(path) {
        return Err(PathError::Protected(r));
    }
    Ok(())
}

/// Case-insensitive key used for duplicate and file/dir clash detection.
pub fn fold(path: &str) -> String {
    path.to_ascii_lowercase()
}

/// `Interface/AddOns/<Folder>/...` → `Some("<Folder>")`.
pub fn addon_folder(path: &str) -> Option<&str> {
    let mut it = path.split('/');
    let a = it.next()?;
    let b = it.next()?;
    let folder = it.next()?;
    it.next()?; // must be a file inside the folder
    (a.eq_ignore_ascii_case("Interface") && b.eq_ignore_ascii_case("AddOns")).then_some(folder)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn accepts_normal_paths() {
        for p in [
            "Ascension.exe",
            "Data/patch-BB.MPQ",
            "Interface/AddOns/Questie/Questie.toc",
            "a b/c-d_e.f",
            "Data/enUS/patch-enUS-4.MPQ",
        ] {
            assert_eq!(validate_path(p), Ok(()), "{p}");
        }
    }

    #[test]
    fn rejects_syntax() {
        let long = "a".repeat(221);
        let cases: &[(&str, PathError)] = &[
            ("", PathError::Empty),
            (&long, PathError::TooLong),
            ("/abs", PathError::Absolute),
            ("Data\\x.MPQ", PathError::Backslash),
            ("Data/\u{e9}.MPQ", PathError::NotPrintableAscii),
            ("Data/\tx", PathError::NotPrintableAscii),
            ("C:/x", PathError::ForbiddenChar(':')),
            ("a*b", PathError::ForbiddenChar('*')),
            ("a?b", PathError::ForbiddenChar('?')),
            ("a\"b", PathError::ForbiddenChar('"')),
            ("a<b", PathError::ForbiddenChar('<')),
            ("a>b", PathError::ForbiddenChar('>')),
            ("a|b", PathError::ForbiddenChar('|')),
            ("a//b", PathError::EmptySegment),
            ("a/", PathError::EmptySegment),
            ("a/./b", PathError::DotSegment),
            ("a/../b", PathError::DotSegment),
            ("..", PathError::DotSegment),
            ("a./b", PathError::TrailingDotOrSpace),
            ("a /b", PathError::TrailingDotOrSpace),
        ];
        for (p, e) in cases {
            assert_eq!(validate_path(p).as_ref(), Err(e), "{p:?}");
        }
        assert_eq!(validate_path(&"a".repeat(220)), Ok(()));
    }

    #[test]
    fn rejects_reserved_names() {
        for p in [
            "CON", "con.txt", "Data/PRN", "aux.dll", "NUL.MPQ", "COM1", "com9.x", "LPT1",
            "lpt5.dll",
        ] {
            assert!(
                matches!(validate_path(p), Err(PathError::ReservedName(_))),
                "{p}"
            );
        }
        for p in ["COM0", "COM10", "LPT", "CONSOLE.txt", "nul2"] {
            assert_eq!(validate_path(p), Ok(()), "{p}");
        }
    }

    #[test]
    fn rejects_protected() {
        for p in [
            "WTF/Config.wtf",
            "wtf/x",
            "Cache/WDB/x",
            "Logs/a.log",
            "Errors/x.txt",
            "Screenshots/a.jpg",
            "Interface/AddOns/X/SavedVariables/a.lua",
            "realmlist.wtf",
            "Data/enUS/REALMLIST.WTF",
            ".bronzebeard/state.json",
            ".coa-launcher/x",
            "Data/.hidden",
        ] {
            assert!(
                matches!(validate_path(p), Err(PathError::Protected(_))),
                "{p}"
            );
        }
        // Interface/ itself is allowed (we ship UI fixes and addons).
        assert_eq!(validate_path("Interface/FrameXML/x.lua"), Ok(()));
    }

    #[test]
    fn addon_folder_detection() {
        assert_eq!(addon_folder("Interface/AddOns/Q/Q.toc"), Some("Q"));
        assert_eq!(addon_folder("interface/addons/Q/sub/x.lua"), Some("Q"));
        assert_eq!(addon_folder("Interface/AddOns/Q"), None);
        assert_eq!(addon_folder("Interface/FrameXML/x.lua"), None);
    }
}
