//! Atherion launcher 3D armory, data side (docs/systems/ARMORY-3D.md).
//!
//! [`ClientFiles`] opens the player's own client archives in the client's load order (the order
//! `bb_client::clientart::archives` uses) and reads files on demand, read-only. [`Dbc`] parses a WDBC table and
//! [`ItemDisplayInfo`] / [`CharSection`] give the 3.3.5a rows the dressing step needs. Nothing read here is written
//! into the repository, the installer or any upload (D-032): the launcher only renders it on the player's PC.

pub mod compose;
mod dbc;
pub mod dress;
pub mod glb;
pub mod glow;
pub mod m2;
pub mod pose;
pub mod spelltext;
mod tables;
pub mod talentcalc;
pub mod talents;

pub use dbc::{Dbc, DbcError, Record};
pub use tables::{
    CharSection, ENCHANT_ITEM_VISUAL, ItemDisplayInfo, char_sections, enchant_visuals,
    item_display_info, item_visual_effects, item_visuals,
};

use std::path::Path;

#[derive(Debug, thiserror::Error)]
pub enum ModelError {
    #[error("no MPQ archives under {0}")]
    NoArchives(String),
    #[error("archive {0}: {1}")]
    Archive(String, String),
    #[error("{0}: not in the client archives")]
    Missing(String),
    #[error("{0}: {1}")]
    Texture(String, String),
    #[error(transparent)]
    Dbc(#[from] DbcError),
}

/// The client's MPQ chain, highest priority last (a later archive overrides an earlier one, like the client).
pub struct ClientFiles {
    chain: wow_mpq::PatchChain,
    archives: Vec<String>,
}

impl ClientFiles {
    /// Opens every archive the client loads from `client` (the folder that holds `Data\`). Opening reads each
    /// archive's hash and block tables (seconds for a full Ascension client), so callers open once, off the UI thread.
    pub fn open(client: &Path) -> Result<Self, ModelError> {
        let archives = bb_client::clientart::archives(client);
        if archives.is_empty() {
            return Err(ModelError::NoArchives(client.display().to_string()));
        }
        let mut chain = wow_mpq::PatchChain::new();
        for (priority, rel) in archives.iter().enumerate() {
            let path = client.join("Data").join(rel);
            chain
                .add_archive(&path, priority as i32)
                .map_err(|e| ModelError::Archive(rel.clone(), e.to_string()))?;
        }
        Ok(Self { chain, archives })
    }

    /// The archives in load order (relative to `Data\`).
    pub fn archives(&self) -> &[String] {
        &self.archives
    }

    /// The winning copy of `path` (forward or back slashes, any case).
    pub fn read(&mut self, path: &str) -> Result<Vec<u8>, ModelError> {
        let name = path.replace('/', "\\");
        self.chain
            .read_file(&name)
            .map_err(|_| ModelError::Missing(name))
    }

    /// A BLP texture, decoded to RGBA (mip 0).
    pub fn texture(&mut self, path: &str) -> Result<bb_client::blp::Rgba, ModelError> {
        let bytes = self.read(path)?;
        bb_client::blp::decode(&bytes).map_err(|e| ModelError::Texture(path.to_string(), e))
    }

    /// The character body texture: the race/sex skin (CharSections section 0, `skin_color`) with every armour
    /// region of `items` drawn over it in slot order (the caller passes them shirt, chest, wrists, gloves, legs,
    /// boots, tabard order, so later ones cover earlier ones like in game). Missing textures are skipped.
    pub fn body_texture(
        &mut self,
        sections: &[CharSection],
        race: u32,
        female: bool,
        skin_color: u32,
        items: &[&ItemDisplayInfo],
    ) -> Result<bb_client::blp::Rgba, ModelError> {
        let sex = u32::from(female);
        let skin = sections
            .iter()
            .find(|s| s.race == race && s.sex == sex && s.section == 0 && s.color == skin_color)
            .or_else(|| {
                sections
                    .iter()
                    .find(|s| s.race == race && s.sex == sex && s.section == 0)
            })
            .ok_or_else(|| {
                ModelError::Missing(format!("CharSections skin race {race} sex {sex}"))
            })?;
        let mut body = self.texture(&skin.texture[0])?;
        for item in items {
            for (i, region) in compose::Region::ALL.into_iter().enumerate() {
                for path in region.item_texture_candidates(&item.texture[i], female) {
                    if let Ok(layer) = self.texture(&path) {
                        compose::draw(&mut body, region, &layer);
                        break;
                    }
                }
            }
        }
        Ok(body)
    }

    /// `DBFilesClient\<table>.dbc`, parsed.
    pub fn dbc(&mut self, table: &str) -> Result<Dbc, ModelError> {
        let bytes = self.read(&format!("DBFilesClient\\{table}.dbc"))?;
        Ok(Dbc::parse(bytes)?)
    }
}
