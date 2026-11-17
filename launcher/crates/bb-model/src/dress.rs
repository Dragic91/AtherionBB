//! Dressing: a character's race, sex, appearance and equipped display ids -> the parts of a GLB (body with its
//! geosets and composited texture, helm, shoulders, weapons at their attachment points).
//!
//! Geoset rules follow the 3.3.5a client as documented by the open WoW modding references (group = id / 100):
//! 0 hair (CharHairGeosets), 1/2/3 facial hair (CharacterFacialHairStyles), 4 gloves, 5 boots, 7 ears, 8 sleeves,
//! 9 kneepads, 10 chest, 12 tabard, 13 robe/trousers, 15 cape, 18 belt. Each group shows variant 1 by default
//! (bare skin) and 1 + ItemDisplayInfo.geoset_group[n] when an item sets it.

use std::collections::HashMap;

use bb_client::blp::Rgba;

use crate::compose::{self, Region};
use crate::glb::{Part, Rider, Skeleton};
use crate::glow::{self, Glow, VisualTables};
use crate::m2::{self, Model, Skin};
use crate::pose;
use crate::{
    CharSection, ClientFiles, ItemDisplayInfo, ModelError, char_sections, item_display_info,
};

/// Equipment slots as the armory names them.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum Slot {
    Head,
    Shoulders,
    Shirt,
    Chest,
    Waist,
    Legs,
    Feet,
    Wrists,
    Hands,
    Back,
    MainHand,
    OffHand,
    Tabard,
}

impl Slot {
    pub fn from_armory(name: &str) -> Option<Slot> {
        Some(match name {
            "Head" => Slot::Head,
            "Shoulders" | "Shoulder" => Slot::Shoulders,
            "Shirt" => Slot::Shirt,
            "Chest" => Slot::Chest,
            "Waist" => Slot::Waist,
            "Legs" => Slot::Legs,
            "Feet" => Slot::Feet,
            "Wrists" | "Wrist" => Slot::Wrists,
            "Hands" => Slot::Hands,
            "Back" => Slot::Back,
            "Main hand" => Slot::MainHand,
            "Off hand" => Slot::OffHand,
            "Tabard" => Slot::Tabard,
            _ => return None,
        })
    }
}

/// Texture drawing order on the body: later covers earlier, as in game.
const BODY_ORDER: [Slot; 8] = [
    Slot::Shirt,
    Slot::Wrists,
    Slot::Legs,
    Slot::Feet,
    Slot::Chest,
    Slot::Hands,
    Slot::Tabard,
    Slot::Waist,
];

/// (directory, model-file prefix suffix) per playable race id (ChrRaces).
pub fn race_files(race: u32) -> Option<(&'static str, &'static str)> {
    Some(match race {
        1 => ("Human", "Hu"),
        2 => ("Orc", "Or"),
        3 => ("Dwarf", "Dw"),
        4 => ("NightElf", "Ni"),
        5 => ("Scourge", "Sc"),
        6 => ("Tauren", "Ta"),
        7 => ("Gnome", "Gn"),
        8 => ("Troll", "Tr"),
        10 => ("BloodElf", "Be"),
        11 => ("Draenei", "Dr"),
        _ => return None,
    })
}

pub fn race_id(name: &str) -> Option<u32> {
    Some(match name.to_lowercase().replace([' ', '-'], "").as_str() {
        "human" => 1,
        "orc" => 2,
        "dwarf" => 3,
        "nightelf" => 4,
        "undead" | "scourge" | "forsaken" => 5,
        "tauren" => 6,
        "gnome" => 7,
        "troll" => 8,
        "bloodelf" => 10,
        "draenei" => 11,
        _ => return None,
    })
}

#[derive(Debug, Clone, Default)]
pub struct Look {
    pub race: u32,
    pub female: bool,
    pub skin: u32,
    pub face: u32,
    pub hair_style: u32,
    pub hair_color: u32,
    pub facial_style: u32,
    pub items: Vec<(Slot, u32)>,
    /// SpellItemEnchantment id per weapon slot (its ItemVisual replaces the item's own glow).
    pub enchants: Vec<(Slot, u32)>,
}

/// The client tables dressing needs, read once.
pub struct Tables {
    pub display: HashMap<u32, ItemDisplayInfo>,
    pub sections: Vec<CharSection>,
    /// (race, sex, variation) -> (hair geoset, show scalp)
    pub hair: HashMap<(u32, u32, u32), (u32, bool)>,
    /// (race, sex, variation) -> facial hair geosets [group 1, group 3, group 2]
    pub facial: HashMap<(u32, u32, u32), [u32; 3]>,
    /// Enchant / item visual chain (weapon glows).
    pub visuals: VisualTables,
}

impl Tables {
    pub fn load(files: &mut ClientFiles) -> Result<Tables, ModelError> {
        let display = item_display_info(&files.dbc("ItemDisplayInfo")?);
        let sections = char_sections(&files.dbc("CharSections")?);
        let hair = files
            .dbc("CharHairGeosets")?
            .iter()
            .map(|r| ((r.u32(1), r.u32(2), r.u32(3)), (r.u32(4), r.u32(5) != 0)))
            .collect();
        let facial = files
            .dbc("CharacterFacialHairStyles")?
            .iter()
            .map(|r| {
                (
                    (r.u32(0), r.u32(1), r.u32(2)),
                    [r.u32(3), r.u32(4), r.u32(5)],
                )
            })
            .collect();
        Ok(Tables {
            display,
            sections,
            hair,
            facial,
            visuals: VisualTables::load(files),
        })
    }

    fn section(
        &self,
        look: &Look,
        section: u32,
        variation: u32,
        color: u32,
    ) -> Option<&CharSection> {
        let sex = u32::from(look.female);
        let pick = |v: u32, c: u32| {
            self.sections.iter().find(|s| {
                s.race == look.race
                    && s.sex == sex
                    && s.section == section
                    && s.variation == v
                    && s.color == c
            })
        };
        pick(variation, color)
            .or_else(|| pick(variation, 0))
            .or_else(|| pick(0, 0))
    }
}

/// Visible geoset ids for a look.
pub fn geosets(t: &Tables, look: &Look) -> HashMap<u32, u32> {
    let sex = u32::from(look.female);
    let mut g: HashMap<u32, u32> = (1..=18).map(|group| (group, 1)).collect();
    let (hair, _) = t
        .hair
        .get(&(look.race, sex, look.hair_style))
        .copied()
        .unwrap_or((1, false));
    g.insert(0, hair);
    if let Some(f) = t.facial.get(&(look.race, sex, look.facial_style)) {
        g.insert(1, f[0].max(1));
        g.insert(3, f[1].max(1));
        g.insert(2, f[2].max(1));
    }
    let item = |slot: Slot| {
        look.items
            .iter()
            .find(|(s, _)| *s == slot)
            .and_then(|(_, d)| t.display.get(d))
    };
    let set = |g: &mut HashMap<u32, u32>, group: u32, value: u32| {
        if value > 0 {
            g.insert(group, 1 + value);
        }
    };
    if let Some(i) = item(Slot::Hands) {
        set(&mut g, 4, i.geoset_group[0]);
    }
    if let Some(i) = item(Slot::Feet) {
        set(&mut g, 5, i.geoset_group[0]);
    }
    for slot in [Slot::Shirt, Slot::Chest] {
        if let Some(i) = item(slot) {
            set(&mut g, 8, i.geoset_group[0]);
            set(&mut g, 10, i.geoset_group[1]);
            set(&mut g, 13, i.geoset_group[2]);
        }
    }
    if let Some(i) = item(Slot::Legs) {
        set(&mut g, 9, i.geoset_group[0]);
        set(&mut g, 13, i.geoset_group[2]);
    }
    if item(Slot::Tabard).is_some() {
        g.insert(12, 2);
    }
    if let Some(i) = item(Slot::Back) {
        g.insert(15, 1 + i.geoset_group[0].max(1));
    }
    if let Some(i) = item(Slot::Waist) {
        set(&mut g, 18, i.geoset_group[0]);
    }
    if item(Slot::Head).is_some() {
        g.insert(0, 0);
    }
    g
}

pub fn geoset_visible(groups: &HashMap<u32, u32>, id: u16) -> bool {
    let (group, variant) = (id as u32 / 100, id as u32 % 100);
    if id == 0 {
        return true;
    }
    groups.get(&group).is_some_and(|&v| v == variant)
}

/// A loaded model + skin.
pub struct Loaded {
    pub name: String,
    pub model: Model,
    pub skin: Skin,
    pub textures: Vec<Option<Rgba>>,
    pub offset: [f32; 3],
    /// For riders (helm, shoulders, weapons): the body bone they hang on and their origin relative to its pivot.
    pub bone: Option<(u16, [f32; 3])>,
    /// Weapons: the enchant (or the item's own) glow.
    pub glow: Option<Glow>,
}

fn load_model(files: &mut ClientFiles, path: &str) -> Option<(Model, Skin)> {
    let model = m2::parse_model(&files.read(path).ok()?).ok()?;
    let skin_path = format!("{}00.skin", path.strip_suffix(".m2").unwrap_or(path));
    let skin = m2::parse_skin(&files.read(&skin_path).ok()?).ok()?;
    Some((model, skin))
}

fn stem(model: &str) -> &str {
    model.rsplit_once('.').map_or(model, |(s, _)| s)
}

/// Body skin (with face, scalp, underwear and armour), hair texture and the item models of a look. `posed`: bake
/// the Stand pose into the vertices (static export); otherwise keep the bind pose for a skinned, animated export.
pub fn dress(
    files: &mut ClientFiles,
    t: &Tables,
    look: &Look,
    posed: bool,
) -> Result<(Vec<Loaded>, HashMap<u32, u32>), ModelError> {
    let (dir, prefix) =
        race_files(look.race).ok_or_else(|| ModelError::Missing(format!("race {}", look.race)))?;
    let sex_name = if look.female { "Female" } else { "Male" };
    let body_path = format!("Character\\{dir}\\{sex_name}\\{dir}{sex_name}.m2");
    let (mut model, skin) =
        load_model(files, &body_path).ok_or_else(|| ModelError::Missing(body_path.clone()))?;
    let globals = if posed {
        pose::globals(&model.stand)
    } else {
        vec![]
    };
    if !globals.is_empty() {
        for v in &mut model.vertices {
            (v.pos, v.normal) = pose::skin(&globals, v.pos, v.normal, v.bones, v.weights);
        }
    }

    let skin_row = t
        .section(look, 0, 0, look.skin)
        .ok_or_else(|| ModelError::Missing("skin".into()))?;
    let mut body = files.texture(&skin_row.texture[0])?;
    let layer = |files: &mut ClientFiles, body: &mut Rgba, region: Region, path: &str| {
        if !path.is_empty()
            && let Ok(img) = files.texture(path)
        {
            compose::draw(body, region, &img);
        }
    };
    if let Some(u) = t.section(look, 4, 0, look.skin) {
        layer(files, &mut body, Region::LegUpper, &u.texture[0].clone());
        layer(files, &mut body, Region::TorsoUpper, &u.texture[1].clone());
    }
    if let Some(f) = t.section(look, 1, look.face, look.skin) {
        layer(files, &mut body, Region::FaceLower, &f.texture[0].clone());
        layer(files, &mut body, Region::FaceUpper, &f.texture[1].clone());
    }
    if let Some(f) = t.section(look, 2, look.facial_style, look.hair_color) {
        layer(files, &mut body, Region::FaceLower, &f.texture[0].clone());
        layer(files, &mut body, Region::FaceUpper, &f.texture[1].clone());
    }
    let hair_row = t
        .section(look, 3, look.hair_style, look.hair_color)
        .cloned();
    if let Some(h) = &hair_row {
        layer(files, &mut body, Region::FaceLower, &h.texture[1]);
        layer(files, &mut body, Region::FaceUpper, &h.texture[2]);
    }
    let item = |slot: Slot| {
        look.items
            .iter()
            .find(|(s, _)| *s == slot)
            .and_then(|(_, d)| t.display.get(d))
    };
    for slot in BODY_ORDER {
        if let Some(i) = item(slot) {
            for (n, region) in Region::ALL.into_iter().enumerate() {
                for path in region.item_texture_candidates(&i.texture[n], look.female) {
                    if let Ok(img) = files.texture(&path) {
                        compose::draw(&mut body, region, &img);
                        break;
                    }
                }
            }
        }
    }
    let hair_tex = hair_row
        .as_ref()
        .and_then(|h| files.texture(&h.texture[0]).ok());
    let cape_tex = item(Slot::Back).and_then(|i| {
        files
            .texture(&format!(
                "Item\\ObjectComponents\\Cape\\{}.blp",
                stem(&i.model_texture[0])
            ))
            .ok()
    });
    let fur = t
        .section(look, 0, 0, look.skin)
        .and_then(|s| files.texture(&s.texture[1]).ok());
    let opaque = |img: Option<Rgba>| {
        img.map(|mut i| {
            i.rgba.iter_mut().skip(3).step_by(4).for_each(|a| *a = 255);
            i
        })
    };
    let textures = model
        .textures
        .iter()
        .map(|tx| match tx.kind {
            0 => files.texture(&tx.file).ok(),
            1 => opaque(Some(body.clone())),
            2 => cape_tex.clone(),
            6 => opaque(hair_tex.clone()),
            8 => opaque(fur.clone()),
            _ => None,
        })
        .collect();
    let groups = geosets(t, look);

    let mut parts = vec![];
    let mut attach = |files: &mut ClientFiles,
                      name: &str,
                      path: String,
                      tex: &str,
                      folder: &str,
                      attachment: u32| {
        let Some(a) = model
            .attachments
            .iter()
            .find(|a| a.id == attachment)
            .copied()
        else {
            return;
        };
        let Some((mut m, s)) = load_model(files, &path) else {
            return;
        };
        let bone = if posed {
            let place = match globals.get(a.bone as usize) {
                Some(g) => pose::mul(g, &pose::translate(a.pos)),
                None => pose::translate(model.attachment(attachment).unwrap_or(a.pos)),
            };
            for v in &mut m.vertices {
                (v.pos, v.normal) = (
                    pose::point(&place, v.pos),
                    pose::direction(&place, v.normal),
                );
            }
            None
        } else {
            let pivot = model
                .bone_pivots
                .get(a.bone as usize)
                .copied()
                .unwrap_or([0.0; 3]);
            Some((
                a.bone,
                [
                    a.pos[0] - pivot[0],
                    a.pos[1] - pivot[1],
                    a.pos[2] - pivot[2],
                ],
            ))
        };
        let item_tex = files
            .texture(&format!(
                "Item\\ObjectComponents\\{folder}\\{}.blp",
                stem(tex)
            ))
            .ok();
        let textures = m
            .textures
            .iter()
            .map(|tx| {
                if tx.kind == 0 {
                    files.texture(&tx.file).ok()
                } else {
                    item_tex.clone()
                }
            })
            .collect();
        parts.push(Loaded {
            name: name.into(),
            model: m,
            skin: s,
            textures,
            offset: [0.0; 3],
            bone,
            glow: None,
        });
    };
    if let Some(i) = item(Slot::Head) {
        let suffix = format!("{prefix}{}", if look.female { "F" } else { "M" });
        let path = format!(
            "Item\\ObjectComponents\\Head\\{}_{suffix}.m2",
            stem(&i.model[0])
        );
        attach(files, "helm", path, &i.model_texture[0], "Head", 11);
    }
    if let Some(i) = item(Slot::Shoulders) {
        for (n, attachment) in [(0usize, 6u32), (1, 5)] {
            if !i.model[n].is_empty() {
                let path = format!("Item\\ObjectComponents\\Shoulder\\{}.m2", stem(&i.model[n]));
                attach(
                    files,
                    if n == 0 {
                        "shoulder-left"
                    } else {
                        "shoulder-right"
                    },
                    path,
                    &i.model_texture[n],
                    "Shoulder",
                    attachment,
                );
            }
        }
    }
    let mut glows: Vec<(&str, Glow)> = vec![];
    for (slot, attachment) in [(Slot::MainHand, 1u32), (Slot::OffHand, 2)] {
        if let Some(i) = item(slot)
            && !i.model[0].is_empty()
        {
            let enchant = look
                .enchants
                .iter()
                .find(|(s, _)| *s == slot)
                .map_or(0, |e| e.1);
            if let Some(g) = glow::resolve(files, &t.visuals, i.item_visual, enchant) {
                glows.push((
                    if slot == Slot::MainHand {
                        "main-hand"
                    } else {
                        "off-hand"
                    },
                    g,
                ));
            }
            let weapon = format!("Item\\ObjectComponents\\Weapon\\{}.m2", stem(&i.model[0]));
            let shield = format!("Item\\ObjectComponents\\Shield\\{}.m2", stem(&i.model[0]));
            let (path, folder, at) = if files.read(&weapon).is_ok() {
                (weapon, "Weapon", attachment)
            } else {
                (shield, "Shield", 0)
            };
            attach(
                files,
                if slot == Slot::MainHand {
                    "main-hand"
                } else {
                    "off-hand"
                },
                path,
                &i.model_texture[0],
                folder,
                at,
            );
        }
    }
    for p in &mut parts {
        p.glow = glows
            .iter()
            .find(|(n, _)| *n == p.name)
            .map(|(_, g)| g.clone());
    }
    let mut all = vec![Loaded {
        name: "body".into(),
        model,
        skin,
        textures,
        offset: [0.0; 3],
        bone: None,
        glow: None,
    }];
    all.extend(parts);
    Ok((all, groups))
}

/// The whole look as GLB bytes.
pub fn glb(files: &mut ClientFiles, t: &Tables, look: &Look) -> Result<Vec<u8>, ModelError> {
    let (loaded, groups) = dress(files, t, look, true)?;
    let body_geosets = |id: u16| geoset_visible(&groups, id);
    let parts: Vec<Part> = loaded
        .iter()
        .map(|l| Part {
            name: l.name.clone(),
            model: &l.model,
            skin: &l.skin,
            geosets: if l.name == "body" {
                Some(&body_geosets)
            } else {
                None
            },
            textures: l.textures.clone(),
            offset: l.offset,
            scale: 1.0,
            extras: glow_extras(l),
        })
        .collect();
    Ok(crate::glb::export(&parts))
}

/// The animations the viewer offers (AnimationData ids embedded in the 3.3.5a character models), with labels.
pub const CLIPS: [(u32, &str); 12] = [
    (0, "Stand"),
    (4, "Walk"),
    (5, "Run"),
    (25, "Ready (unarmed)"),
    (26, "Ready (one-hand)"),
    (27, "Ready (two-hand)"),
    (17, "Attack (one-hand)"),
    (18, "Attack (two-hand)"),
    (54, "Cast"),
    (55, "Battle roar"),
    (115, "Kneel"),
    (1, "Death"),
];

/// The whole look as an animated GLB: skinned body, riders on their bones, one animation per CLIPS entry the model
/// embeds (Stand first, so a viewer starts there).
pub fn glb_animated(
    files: &mut ClientFiles,
    t: &Tables,
    look: &Look,
) -> Result<Vec<u8>, ModelError> {
    let (dir, _) =
        race_files(look.race).ok_or_else(|| ModelError::Missing(format!("race {}", look.race)))?;
    let sex_name = if look.female { "Female" } else { "Male" };
    let raw = files.read(&format!("Character\\{dir}\\{sex_name}\\{dir}{sex_name}.m2"))?;
    let (loaded, groups) = dress(files, t, look, false)?;
    let body_geosets = |id: u16| geoset_visible(&groups, id);
    let body = &loaded[0];
    let riders: Vec<Rider> = loaded[1..]
        .iter()
        .filter_map(|l| {
            l.bone.map(|(bone, offset)| Rider {
                part: part_of(l, None),
                bone,
                offset,
            })
        })
        .collect();
    let ids: Vec<u32> = CLIPS.iter().map(|c| c.0).collect();
    let clips: Vec<(String, m2::Clip)> = m2::clips(&raw, &ids)
        .into_iter()
        .map(|c| {
            (
                CLIPS
                    .iter()
                    .find(|x| x.0 == c.anim_id)
                    .map_or("", |x| x.1)
                    .to_string(),
                c,
            )
        })
        .collect();
    let skel = Skeleton {
        parents: &body.model.bone_parents,
        pivots: &body.model.bone_pivots,
    };
    Ok(crate::glb::export_animated(
        &part_of(body, Some(&body_geosets)),
        &skel,
        &riders,
        &clips,
    ))
}

fn part_of<'a>(l: &'a Loaded, geosets: Option<&'a dyn Fn(u16) -> bool>) -> Part<'a> {
    Part {
        name: l.name.clone(),
        model: &l.model,
        skin: &l.skin,
        geosets,
        textures: l.textures.clone(),
        offset: l.offset,
        scale: 1.0,
        extras: glow_extras(l),
    }
}

/// `{"bbGlow": {color, intensity, kind, source, visual, enchant, effects}}` for a glowing weapon node.
fn glow_extras(l: &Loaded) -> Option<serde_json::Value> {
    let g = l.glow.as_ref()?;
    Some(serde_json::json!({ "bbGlow": serde_json::to_value(g).ok()? }))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn tables(display: Vec<ItemDisplayInfo>) -> Tables {
        Tables {
            display: display.into_iter().map(|d| (d.id, d)).collect(),
            sections: vec![],
            hair: [((1, 0, 4), (5, false))].into(),
            facial: [((1, 0, 2), [2, 0, 3])].into(),
            visuals: VisualTables::default(),
        }
    }

    fn display(id: u32, groups: [u32; 3]) -> ItemDisplayInfo {
        ItemDisplayInfo {
            id,
            model: Default::default(),
            model_texture: Default::default(),
            icon: String::new(),
            geoset_group: groups,
            flags: 0,
            helmet_geoset_vis: [0, 0],
            texture: Default::default(),
            item_visual: 0,
        }
    }

    #[test]
    fn naked_look_uses_hair_and_facial_tables() {
        let t = tables(vec![]);
        let g = geosets(
            &t,
            &Look {
                race: 1,
                hair_style: 4,
                facial_style: 2,
                ..Default::default()
            },
        );
        assert_eq!((g[&0], g[&1], g[&2], g[&3], g[&4]), (5, 2, 3, 1, 1));
        assert!(
            geoset_visible(&g, 0)
                && geoset_visible(&g, 5)
                && geoset_visible(&g, 401)
                && !geoset_visible(&g, 402)
        );
    }

    #[test]
    fn items_switch_their_groups_and_a_helm_hides_hair() {
        let t = tables(vec![
            display(10, [2, 0, 0]),
            display(11, [1, 0, 1]),
            display(12, [0, 0, 0]),
        ]);
        let look = Look {
            race: 1,
            hair_style: 4,
            items: vec![(Slot::Hands, 10), (Slot::Chest, 11), (Slot::Head, 12)],
            ..Default::default()
        };
        let g = geosets(&t, &look);
        assert_eq!(g[&4], 3, "gloves");
        assert_eq!((g[&8], g[&13]), (2, 2), "sleeves + robe");
        assert_eq!(g[&0], 0, "hair hidden under the helm");
    }

    #[test]
    fn names_map_to_races_and_slots() {
        assert_eq!(race_id("Night Elf"), Some(4));
        assert_eq!(race_id("Undead"), Some(5));
        assert_eq!(race_files(11), Some(("Draenei", "Dr")));
        assert_eq!(Slot::from_armory("Main hand"), Some(Slot::MainHand));
        assert_eq!(Slot::from_armory("Finger 1"), None);
    }
}
