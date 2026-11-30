//! Release definition `release.toml` (§4.2).

use std::path::{Path, PathBuf};

use bb_manifest::{Mode, Origin};
use serde::Deserialize;

use crate::error::{PublishError, Result, io};

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ReleaseDef {
    pub schema: u32,
    /// Manifest product: omitted = the game client; `"bronzebeard-launcher-art"` = the launcher-art layer (D-036),
    /// published to the feed's `launcher-art/` sub-feed.
    pub product: Option<String>,
    pub version: String,
    pub channel: String,
    #[serde(rename = "minimumLauncherVersion")]
    pub minimum_launcher_version: Option<String>,
    #[serde(rename = "clearCache", default)]
    pub clear_cache: bool,
    /// The game executable the launcher starts (manifest `gameExe`, D-042): `"Ascension.exe"` or `"Atherion.exe"`.
    /// Omitted = the field is left out of the manifest and launchers start Ascension.exe.
    #[serde(rename = "gameExe")]
    pub game_exe: Option<bb_manifest::GameExe>,
    pub notes_file: Option<String>,
    pub notes: Option<String>,
    #[serde(rename = "expiresAt")]
    pub expires_at: Option<String>,
    #[serde(default)]
    pub requires: RequiresDef,
    pub dbc_dir: Option<String>,
    #[serde(default, rename = "layer")]
    pub layers: Vec<LayerDef>,
    /// glob → mode string, or `{ mode = "...", linkable = false }`. Later patterns win.
    #[serde(default)]
    pub modes: toml::Table,
    #[serde(default, rename = "component")]
    pub components: Vec<ComponentDef>,
    #[serde(default, rename = "delete")]
    pub deletes: Vec<DeleteDef>,
    /// `Interface/AddOns/<Folder>` names that ship as managed core addons (no component).
    #[serde(default)]
    pub core_addons: Vec<String>,
}

#[derive(Debug, Clone, Default, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct RequiresDef {
    /// `"auto"` = computed from `dbc_dir`, or a literal value.
    #[serde(rename = "dbcSet")]
    pub dbc_set: Option<String>,
    #[serde(rename = "serverCore")]
    pub server_core: Option<String>,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct LayerDef {
    pub source: String,
    pub origin: Origin,
    #[serde(default)]
    pub exclude: Vec<String>,
    pub profile: Option<Vec<String>>,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ComponentDef {
    pub id: String,
    pub title: String,
    #[serde(default)]
    pub description: String,
    pub category: Option<String>,
    #[serde(default)]
    pub default: bool,
    #[serde(default, rename = "dependsOn")]
    pub depends_on: Vec<String>,
    pub profiles: Option<Vec<String>>,
    pub source: String,
    pub origin: Origin,
    pub target: String,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct DeleteDef {
    pub path: String,
    #[serde(default)]
    pub sha256: Vec<String>,
    #[serde(default)]
    pub force: bool,
}

#[derive(Debug, Clone)]
pub struct ModeRule {
    pub pattern: String,
    pub mode: Option<Mode>,
    pub linkable: Option<bool>,
}

impl ReleaseDef {
    pub fn load(path: &Path) -> Result<(ReleaseDef, PathBuf)> {
        let text = std::fs::read_to_string(path).map_err(io(path.display()))?;
        let def: ReleaseDef = toml::from_str(&text)
            .map_err(|e| PublishError::Validation(format!("{}: {e}", path.display())))?;
        if def.schema != 1 {
            return Err(PublishError::Validation(format!(
                "release.toml schema {} unsupported",
                def.schema
            )));
        }
        let dir = path
            .parent()
            .map(Path::to_path_buf)
            .unwrap_or_else(|| PathBuf::from("."));
        Ok((def, dir))
    }

    pub fn mode_rules(&self) -> Result<Vec<ModeRule>> {
        let parse_mode = |s: &str| -> Result<Mode> {
            serde_json::from_value(serde_json::Value::String(s.into()))
                .map_err(|_| PublishError::Validation(format!("unknown mode {s:?}")))
        };
        let mut out = vec![];
        for (k, v) in &self.modes {
            let rule = match v {
                toml::Value::String(s) => ModeRule {
                    pattern: k.clone(),
                    mode: Some(parse_mode(s)?),
                    linkable: None,
                },
                toml::Value::Table(t) => {
                    for key in t.keys() {
                        if key != "mode" && key != "linkable" {
                            return Err(PublishError::Validation(format!(
                                "modes.{k}: unknown key {key}"
                            )));
                        }
                    }
                    ModeRule {
                        pattern: k.clone(),
                        mode: t
                            .get("mode")
                            .and_then(|m| m.as_str())
                            .map(parse_mode)
                            .transpose()?,
                        linkable: t.get("linkable").and_then(|l| l.as_bool()),
                    }
                }
                _ => {
                    return Err(PublishError::Validation(format!(
                        "modes.{k}: string or table expected"
                    )));
                }
            };
            out.push(rule);
        }
        Ok(out)
    }
}

/// Resolve a path from release.toml relative to the folder holding it.
pub fn resolve(base: &Path, p: &str) -> PathBuf {
    let pb = PathBuf::from(p);
    if pb.is_absolute() { pb } else { base.join(pb) }
}
