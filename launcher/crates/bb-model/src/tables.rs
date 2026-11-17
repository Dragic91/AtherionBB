//! The 3.3.5a (build 12340) rows the dressing step reads. Field positions follow the 12340 layouts; a client table
//! with extra trailing fields still reads (fields are taken by position), a shorter one reads missing fields as 0.

use std::collections::HashMap;

use crate::dbc::Dbc;

/// ItemDisplayInfo.dbc (25 fields in 12340).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ItemDisplayInfo {
    pub id: u32,
    /// Left/right model (helm, shoulders, weapons, shields): `Item\ObjectComponents\<slot>\<name>.m2`.
    pub model: [String; 2],
    pub model_texture: [String; 2],
    pub icon: String,
    /// Geoset groups (gloves/sleeves, bracers/legs, robe/boots, depending on the slot).
    pub geoset_group: [u32; 3],
    pub flags: u32,
    /// HelmetGeosetVisData rows (male, female): which hair/ear/beard geosets a helm hides.
    pub helmet_geoset_vis: [u32; 2],
    /// Body texture regions: arm upper, arm lower, hand, torso upper, torso lower, leg upper, leg lower, foot.
    pub texture: [String; 8],
    /// ItemVisuals row (weapon enchant glow attachments).
    pub item_visual: u32,
}

pub fn item_display_info(dbc: &Dbc) -> HashMap<u32, ItemDisplayInfo> {
    dbc.iter()
        .map(|r| {
            let s = |i| r.str(i).to_string();
            let row = ItemDisplayInfo {
                id: r.u32(0),
                model: [s(1), s(2)],
                model_texture: [s(3), s(4)],
                icon: s(5),
                geoset_group: [r.u32(7), r.u32(8), r.u32(9)],
                flags: r.u32(10),
                helmet_geoset_vis: [r.u32(13), r.u32(14)],
                texture: std::array::from_fn(|i| s(15 + i)),
                item_visual: r.u32(23),
            };
            (row.id, row)
        })
        .collect()
}

/// SpellItemEnchantment.dbc (38 fields in 12340): enchant id -> its ItemVisuals row (0 = no glow), every row.
/// Field 31 is ItemVisual: 14-29 are the localised name, 30 its locale flags (0x00FF01FE in the Ascension client),
/// checked on the real table (Crusader 1900 -> ItemVisual 103 -> WhiteGlow_Low; Fiery Weapon 803 -> 25 -> RedFlame_Low).
pub const ENCHANT_ITEM_VISUAL: usize = 31;

pub fn enchant_visuals(dbc: &Dbc) -> HashMap<u32, u32> {
    dbc.iter()
        .map(|r| (r.u32(0), r.u32(ENCHANT_ITEM_VISUAL)))
        .filter(|(_, v)| *v > 0)
        .collect()
}

/// ItemVisuals.dbc (6 fields): id + 5 ItemVisualEffects ids, one per weapon effect attachment slot (0 = none).
pub fn item_visuals(dbc: &Dbc) -> HashMap<u32, [u32; 5]> {
    dbc.iter()
        .map(|r| (r.u32(0), std::array::from_fn(|i| r.u32(1 + i))))
        .collect()
}

/// ItemVisualEffects.dbc (2 fields): id + effect model path (`Spells\Enchantments\WhiteGlow_Low.mdx`).
pub fn item_visual_effects(dbc: &Dbc) -> HashMap<u32, String> {
    dbc.iter()
        .map(|r| (r.u32(0), r.str(1).to_string()))
        .filter(|(_, p)| !p.is_empty())
        .collect()
}

/// CharSections.dbc (10 fields in 12340): skin, face, facial hair, hair and underwear textures per race/sex/colour.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CharSection {
    pub id: u32,
    pub race: u32,
    pub sex: u32,
    /// 0 skin, 1 face, 2 facial hair, 3 hair, 4 underwear.
    pub section: u32,
    pub texture: [String; 3],
    pub flags: u32,
    pub variation: u32,
    pub color: u32,
}

pub fn char_sections(dbc: &Dbc) -> Vec<CharSection> {
    dbc.iter()
        .map(|r| CharSection {
            id: r.u32(0),
            race: r.u32(1),
            sex: r.u32(2),
            section: r.u32(3),
            texture: [
                r.str(4).to_string(),
                r.str(5).to_string(),
                r.str(6).to_string(),
            ],
            flags: r.u32(7),
            variation: r.u32(8),
            color: r.u32(9),
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::dbc::build;

    #[test]
    fn item_display_info_by_position() {
        let strings = b"\0Helm_Plate_D_02.m2\0Helm_Plate_D_02.blp\0INV_Helmet_03\0Plate_A_01Silver_Chest_TU\0";
        let mut row = vec![0u32; 25];
        row[0] = 12345;
        row[1] = 1;
        row[3] = 20;
        row[5] = 40;
        row[7] = 2;
        row[13] = 31;
        row[14] = 32;
        row[18] = 54;
        row[23] = 155;
        let dbc = Dbc::parse(build(25, &[row], strings)).unwrap();
        let info = &item_display_info(&dbc)[&12345];
        assert_eq!(info.model[0], "Helm_Plate_D_02.m2");
        assert_eq!(info.model_texture[0], "Helm_Plate_D_02.blp");
        assert_eq!(info.icon, "INV_Helmet_03");
        assert_eq!(info.geoset_group, [2, 0, 0]);
        assert_eq!(info.helmet_geoset_vis, [31, 32]);
        assert_eq!(info.texture[3], "Plate_A_01Silver_Chest_TU");
        assert_eq!(info.item_visual, 155);
    }

    #[test]
    fn enchant_visual_chain_by_position() {
        let mut crusader = vec![0u32; 38];
        crusader[0] = 1900;
        crusader[14] = 1;
        crusader[30] = 0x00FF_01FE;
        crusader[31] = 103;
        let mut plain = vec![0u32; 38];
        plain[0] = 1891;
        let sie = Dbc::parse(build(38, &[crusader, plain], b"\0Crusader\0")).unwrap();
        let v = enchant_visuals(&sie);
        assert_eq!(v.get(&1900), Some(&103));
        assert!(!v.contains_key(&1891), "no visual, no entry");

        let iv = Dbc::parse(build(6, &[vec![103, 123, 123, 0, 0, 123]], b"\0")).unwrap();
        assert_eq!(item_visuals(&iv)[&103], [123, 123, 0, 0, 123]);

        let ive = Dbc::parse(build(
            2,
            &[vec![123, 1], vec![124, 0]],
            b"\0Spells\\Enchantments\\WhiteGlow_Low.mdx\0",
        ))
        .unwrap();
        let e = item_visual_effects(&ive);
        assert_eq!(e[&123], "Spells\\Enchantments\\WhiteGlow_Low.mdx");
        assert!(!e.contains_key(&124), "empty path dropped");
    }

    #[test]
    fn char_sections_by_position() {
        let dbc = Dbc::parse(build(
            10,
            &[vec![1, 1, 0, 3, 1, 0, 0, 0, 4, 7]],
            b"\0Character\\Human\\Hair00_07.blp\0",
        ))
        .unwrap();
        let s = &char_sections(&dbc)[0];
        assert_eq!(
            (s.race, s.sex, s.section, s.variation, s.color),
            (1, 0, 3, 4, 7)
        );
        assert_eq!(s.texture[0], "Character\\Human\\Hair00_07.blp");
    }
}
