//! Graphics toggles at launch (§2.6 step 3): `graphicsCompatibility` turns `d3d9.dll` into
//! `d3d9.dll.DISABLED` (DXVK off), `disableGraphicsEnhancements` does the same for `dxgi.dll`.
//! `d3d11.dll` (the Ultra-HD pack's DXVK d3d11 build) is always kept as `d3d11.dll.DISABLED`: the d3d9 client never
//! loads it, but overlays that hook every graphics API (Discord's) load it from the game folder, and its Vulkan
//! device hangs the client about 35 s after start. Without it they load the system d3d11.dll and the overlay works.
//! Renames only (safe for hard-linked files). Both twins present is an error (CoA §3 parity).

use std::path::Path;

use serde::Serialize;

use crate::error::{ClientError, Result};

#[derive(Debug, Clone, Default, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ToggleReport {
    pub renamed: Vec<String>,
}

pub fn apply(root: &Path, d3d9_off: bool, dxgi_off: bool) -> Result<ToggleReport> {
    let mut rep = ToggleReport::default();
    // check both before renaming anything
    for name in ["d3d9.dll", "dxgi.dll", "d3d11.dll"] {
        if root.join(name).is_file() && root.join(format!("{name}.DISABLED")).is_file() {
            return Err(ClientError::new(
                "graphics_twins",
                format!(
                    "both {name} and {name}.DISABLED exist; remove one (Repair restores the right one)"
                ),
            ));
        }
    }
    for (name, off) in [
        ("d3d9.dll", d3d9_off),
        ("dxgi.dll", dxgi_off),
        ("d3d11.dll", true),
    ] {
        let on = root.join(name);
        let dis = root.join(format!("{name}.DISABLED"));
        let (from, to) = if off && on.is_file() {
            (&on, &dis)
        } else if !off && dis.is_file() {
            (&dis, &on)
        } else {
            continue;
        };
        std::fs::rename(from, to).map_err(|e| ClientError::io(from, e))?;
        rep.renamed.push(format!(
            "{} -> {}",
            from.file_name().unwrap_or_default().to_string_lossy(),
            to.file_name().unwrap_or_default().to_string_lossy()
        ));
    }
    Ok(rep)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn toggle_both_ways_and_twins_error() {
        let t = tempfile::tempdir().unwrap();
        let r = t.path();
        std::fs::write(r.join("d3d9.dll"), b"dxvk9").unwrap();
        std::fs::write(r.join("dxgi.dll"), b"dxgi").unwrap();
        assert!(apply(r, false, false).unwrap().renamed.is_empty());
        let rep = apply(r, true, false).unwrap();
        assert_eq!(rep.renamed, vec!["d3d9.dll -> d3d9.dll.DISABLED"]);
        assert!(r.join("d3d9.dll.DISABLED").is_file() && !r.join("d3d9.dll").exists());
        assert!(
            apply(r, true, false).unwrap().renamed.is_empty(),
            "idempotent"
        );
        apply(r, false, true).unwrap();
        assert!(r.join("d3d9.dll").is_file() && r.join("dxgi.dll.DISABLED").is_file());
        std::fs::write(r.join("dxgi.dll"), b"x").unwrap();
        let e = apply(r, false, false).unwrap_err();
        assert_eq!(e.code, "graphics_twins");
        assert!(r.join("d3d9.dll").is_file(), "nothing renamed on error");
    }

    #[test]
    fn dxvk_d3d11_always_disabled() {
        let t = tempfile::tempdir().unwrap();
        let r = t.path();
        std::fs::write(r.join("d3d11.dll"), b"dxvk11").unwrap();
        let rep = apply(r, false, false).unwrap();
        assert_eq!(rep.renamed, vec!["d3d11.dll -> d3d11.dll.DISABLED"]);
        assert!(r.join("d3d11.dll.DISABLED").is_file() && !r.join("d3d11.dll").exists());
        assert!(
            apply(r, false, false).unwrap().renamed.is_empty(),
            "idempotent"
        );
        std::fs::write(r.join("d3d11.dll"), b"x").unwrap();
        assert_eq!(apply(r, false, false).unwrap_err().code, "graphics_twins");
    }
}
