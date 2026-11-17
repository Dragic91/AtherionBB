//! Weapon enchant glows (docs/systems/ARMORY-3D.md "Enchant glows"). The chain the client follows:
//! SpellItemEnchantment.ItemVisual (or, without an enchant, the item's own ItemDisplayInfo.ItemVisual) ->
//! ItemVisuals (5 effect slots) -> ItemVisualEffects (an effect model, `Spells\Enchantments\WhiteGlow_Low.mdx`).
//!
//! The launcher does not run M2 particle systems. It boils an effect down to one colour, an intensity and a kind
//! (glow or flame), which the viewer draws as an additive shell plus a few sparks. The colour comes, in order, from:
//! 1. the effect model's particle emitters (colour keys weighted by their opacity keys, tinted by the particle
//!    texture's average colour) - `source: "particles"`;
//! 2. keywords in the effect model's file name ([`keyword_color`], INFERRED table) - `source: "keyword"`;
//! 3. a soft blue-white default - `source: "default"`.

use std::collections::HashMap;

use serde::Serialize;

use crate::m2::{self, Emitter};
use crate::{ClientFiles, ModelError, enchant_visuals, item_visual_effects, item_visuals};

/// The three tables of the chain, read once (an absent table leaves its map empty: no glows, no error).
#[derive(Debug, Clone, Default)]
pub struct VisualTables {
    /// SpellItemEnchantment id -> ItemVisuals id
    pub enchant_visual: HashMap<u32, u32>,
    /// ItemVisuals id -> 5 ItemVisualEffects ids
    pub item_visuals: HashMap<u32, [u32; 5]>,
    /// ItemVisualEffects id -> effect model path
    pub effects: HashMap<u32, String>,
}

impl VisualTables {
    pub fn load(files: &mut ClientFiles) -> VisualTables {
        let mut read = |name: &str| files.dbc(name).ok();
        VisualTables {
            enchant_visual: read("SpellItemEnchantment")
                .map(|d| enchant_visuals(&d))
                .unwrap_or_default(),
            item_visuals: read("ItemVisuals")
                .map(|d| item_visuals(&d))
                .unwrap_or_default(),
            effects: read("ItemVisualEffects")
                .map(|d| item_visual_effects(&d))
                .unwrap_or_default(),
        }
    }

    /// The ItemVisuals row a weapon shows: the enchant's when it has one, else the item's own (0: none).
    pub fn visual_for(&self, item_visual: u32, enchant: u32) -> u32 {
        self.enchant_visual
            .get(&enchant)
            .copied()
            .filter(|_| enchant > 0)
            .unwrap_or(item_visual)
    }

    /// The distinct effect models (as `.m2` paths) of an ItemVisuals row, in slot order.
    pub fn effect_models(&self, visual: u32) -> Vec<String> {
        let mut out: Vec<String> = vec![];
        for id in self.item_visuals.get(&visual).into_iter().flatten() {
            if let Some(p) = self.effects.get(id).filter(|_| *id > 0) {
                let p = m2_path(p);
                if !out.iter().any(|o| o.eq_ignore_ascii_case(&p)) {
                    out.push(p);
                }
            }
        }
        out
    }
}

/// `.mdx` (the name the tables keep from the Warcraft III days) -> the `.m2` file the client loads.
pub fn m2_path(path: &str) -> String {
    let p = path.replace('/', "\\");
    match p.rsplit_once('.') {
        Some((stem, ext)) if ext.eq_ignore_ascii_case("mdx") || ext.eq_ignore_ascii_case("mdl") => {
            format!("{stem}.m2")
        }
        _ => p,
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum GlowKind {
    /// a soft aura along the blade (`*Glow*`)
    Glow,
    /// rising flames (`*Flame*`, `*Fire*`)
    Flame,
}

/// What the GLB carries on a weapon node as `extras.bbGlow`.
#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Glow {
    /// sRGB 0-1, brightest channel 1
    pub color: [f32; 3],
    /// 0.5-1.3, how strongly the viewer draws it
    pub intensity: f32,
    pub kind: GlowKind,
    /// "particles" | "keyword" | "default"
    pub source: &'static str,
    pub visual: u32,
    pub enchant: u32,
    /// effect model file names (no folders), for the record
    pub effects: Vec<String>,
}

const DEFAULT_COLOR: [f32; 3] = [0.75, 0.85, 1.0];

/// INFERRED: effect-name keywords -> colour, for effect models whose particles cannot be read (another layout,
/// geometry-only effects, black/alpha-blended emitters). First match wins; colour words before themes.
const KEYWORDS: [(&[&str], [f32; 3]); 20] = [
    (&["darkblue"], [0.2, 0.35, 1.0]),
    (&["darkpurple"], [0.45, 0.15, 0.75]),
    (&["purple", "violet"], [0.7, 0.35, 1.0]),
    (&["pink"], [1.0, 0.45, 0.75]),
    (&["blue"], [0.35, 0.6, 1.0]),
    (&["green"], [0.35, 1.0, 0.35]),
    (&["yellow", "gold", "amber"], [1.0, 0.85, 0.35]),
    (&["white", "sparkle"], [0.9, 0.95, 1.0]),
    (
        &["black", "shadow", "void", "skull", "sha_"],
        [0.5, 0.3, 0.75],
    ),
    (&["redglow", "redflame", "_red", "blood"], [1.0, 0.22, 0.1]),
    (&["holy", "battlemaster"], [1.0, 0.86, 0.55]),
    (&["fel"], [0.45, 1.0, 0.25]),
    (&["frost", "icy", "ice_", "soulfrost"], [0.55, 0.8, 1.0]),
    (&["arcane", "spellsurge", "disintigrate"], [0.75, 0.45, 1.0]),
    (
        &["nature", "jade", "poison", "acid", "earthen"],
        [0.4, 1.0, 0.4],
    ),
    (&["lightning", "storm", "wind", "sonic"], [0.6, 0.8, 1.0]),
    (
        &["sunfire", "fire", "flame", "lava", "immolate"],
        [1.0, 0.5, 0.15],
    ),
    (&["mongoose", "executioner"], [0.65, 0.85, 1.0]),
    (&["savagery", "berserk"], [1.0, 0.3, 0.2]),
    (&["water"], [0.4, 0.7, 1.0]),
];

/// INFERRED colour for an effect model name (any case, folders ignored), or None.
pub fn keyword_color(path: &str) -> Option<[f32; 3]> {
    let name = file_name(path).to_ascii_lowercase();
    KEYWORDS
        .iter()
        .find(|(words, _)| words.iter().any(|w| name.contains(w)))
        .map(|(_, c)| *c)
}

pub fn kind_of(path: &str) -> GlowKind {
    let name = file_name(path).to_ascii_lowercase();
    if ["flame", "fire", "lava", "immolate"]
        .iter()
        .any(|w| name.contains(w))
    {
        GlowKind::Flame
    } else {
        GlowKind::Glow
    }
}

fn file_name(path: &str) -> &str {
    path.rsplit(['\\', '/']).next().unwrap_or(path)
}

/// Brightest channel 1 (None for black: an additive glow of it would not show).
fn normalise(c: [f32; 3]) -> Option<[f32; 3]> {
    let m = c[0].max(c[1]).max(c[2]);
    (m > 0.08).then(|| c.map(|v| (v / m).clamp(0.0, 1.0)))
}

/// One colour and an intensity for a set of emitters. `tints[i]`: the average colour (0-1) of emitter i's texture.
/// Each colour key counts with its opacity key (keys line up in the 3.3.5a enchant models); an emitter counts
/// with its peak opacity.
pub fn emitter_color(emitters: &[Emitter], tints: &[Option<[f32; 3]>]) -> Option<([f32; 3], f32)> {
    let (mut acc, mut total, mut peak) = ([0.0f32; 3], 0.0f32, 0.0f32);
    for (i, e) in emitters.iter().enumerate() {
        let w = |k: usize| {
            if e.alpha.len() == e.colors.len() {
                e.alpha[k] + 0.02
            } else {
                1.0
            }
        };
        let sum: f32 = (0..e.colors.len()).map(w).sum();
        if sum <= 0.0 {
            continue;
        }
        let mut c = [0.0f32; 3];
        for (k, col) in e.colors.iter().enumerate() {
            for ch in 0..3 {
                c[ch] += col[ch] / 255.0 * w(k) / sum;
            }
        }
        if let Some(t) = tints.get(i).copied().flatten().and_then(normalise) {
            for ch in 0..3 {
                c[ch] *= t[ch];
            }
        }
        let p = e.alpha.iter().copied().fold(0.0f32, f32::max);
        let weight = if e.alpha.is_empty() { 1.0 } else { p.max(0.05) };
        for ch in 0..3 {
            acc[ch] += c[ch] * weight;
        }
        total += weight;
        peak = peak.max(if e.alpha.is_empty() { 1.0 } else { p });
    }
    if total <= 0.0 {
        return None;
    }
    let color = normalise(acc.map(|v| v / total))?;
    Some((color, (0.6 + 0.6 * peak).clamp(0.5, 1.3)))
}

/// Alpha-weighted average colour (0-1) of a texture.
pub fn average_color(img: &bb_client::blp::Rgba) -> Option<[f32; 3]> {
    let (mut acc, mut w) = ([0.0f64; 3], 0.0f64);
    for px in img.rgba.as_chunks::<4>().0 {
        let a = px[3] as f64 / 255.0;
        for c in 0..3 {
            acc[c] += px[c] as f64 / 255.0 * a;
        }
        w += a;
    }
    (w > 0.0).then(|| acc.map(|v| (v / w) as f32))
}

fn intensity_of(name: &str) -> f32 {
    let n = name.to_ascii_lowercase();
    if n.contains("high") || n.contains("uber") {
        1.0
    } else {
        0.85
    }
}

/// The glow a weapon shows, read from the client (None: no visual, or a visual row without effect models).
pub fn resolve(
    files: &mut ClientFiles,
    t: &VisualTables,
    item_visual: u32,
    enchant: u32,
) -> Option<Glow> {
    let visual = t.visual_for(item_visual, enchant);
    if visual == 0 {
        return None;
    }
    let models = t.effect_models(visual);
    if models.is_empty() {
        return None;
    }
    let mut found: Vec<([f32; 3], f32)> = vec![];
    for path in &models {
        if let Ok(c) = particle_color(files, path) {
            found.extend(c);
        }
    }
    let first = &models[0];
    let (color, intensity, source) = if !found.is_empty() {
        let n = found.len() as f32;
        let sum = found.iter().fold([0.0f32; 3], |a, (c, _)| {
            [a[0] + c[0], a[1] + c[1], a[2] + c[2]]
        });
        let color = normalise(sum.map(|v| v / n)).unwrap_or(DEFAULT_COLOR);
        let intensity = found.iter().map(|f| f.1).sum::<f32>() / n;
        (color, intensity, "particles")
    } else if let Some(c) = models.iter().find_map(|m| keyword_color(m)) {
        (c, intensity_of(first), "keyword")
    } else {
        (DEFAULT_COLOR, intensity_of(first), "default")
    };
    let kind = if models.iter().any(|m| kind_of(m) == GlowKind::Flame) {
        GlowKind::Flame
    } else {
        GlowKind::Glow
    };
    Some(Glow {
        color,
        intensity,
        kind,
        source,
        visual,
        enchant: if t.enchant_visual.contains_key(&enchant) {
            enchant
        } else {
            0
        },
        effects: models.iter().map(|m| file_name(m).to_string()).collect(),
    })
}

fn particle_color(
    files: &mut ClientFiles,
    path: &str,
) -> Result<Option<([f32; 3], f32)>, ModelError> {
    let bytes = files.read(path)?;
    let emitters = m2::particle_emitters(&bytes).unwrap_or_default();
    if emitters.is_empty() {
        return Ok(None);
    }
    let textures = m2::parse_model(&bytes)
        .map(|m| m.textures)
        .unwrap_or_default();
    let mut cache: HashMap<u16, Option<[f32; 3]>> = HashMap::new();
    let tints: Vec<Option<[f32; 3]>> = emitters
        .iter()
        .map(|e| {
            *cache.entry(e.texture).or_insert_with(|| {
                textures
                    .get(e.texture as usize)
                    .filter(|t| t.kind == 0 && !t.file.is_empty())
                    .and_then(|t| files.texture(&t.file).ok())
                    .and_then(|img| average_color(&img))
            })
        })
        .collect();
    Ok(emitter_color(&emitters, &tints))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn tables() -> VisualTables {
        VisualTables {
            enchant_visual: [(1900, 103), (803, 25)].into(),
            item_visuals: [
                (103, [123, 123, 123, 0, 123]),
                (25, [45, 0, 0, 0, 46]),
                (155, [0; 5]),
            ]
            .into(),
            effects: [
                (123, "Spells\\Enchantments\\WhiteGlow_Low.mdx".to_string()),
                (45, "Spells\\Enchantments\\RedFlame_Low.mdx".to_string()),
                (46, "spells/enchantments/redflame_low.MDX".to_string()),
            ]
            .into(),
        }
    }

    #[test]
    fn the_enchant_visual_overrides_the_items_own() {
        let t = tables();
        assert_eq!(t.visual_for(25, 1900), 103, "enchant wins");
        assert_eq!(t.visual_for(25, 0), 25, "no enchant: the item's own glow");
        assert_eq!(
            t.visual_for(25, 1891),
            25,
            "an enchant without a visual keeps the item's"
        );
        assert_eq!(t.visual_for(0, 0), 0);
        assert_eq!(
            t.effect_models(103),
            ["Spells\\Enchantments\\WhiteGlow_Low.m2"]
        );
        assert_eq!(
            t.effect_models(25),
            ["Spells\\Enchantments\\RedFlame_Low.m2"],
            "slots naming the same model (any case, any slash) count once"
        );
        assert!(t.effect_models(155).is_empty());
        assert!(t.effect_models(9999).is_empty());
        assert_eq!(m2_path("Spells\\X.m2"), "Spells\\X.m2");
    }

    #[test]
    fn keywords_and_kinds() {
        assert_eq!(
            keyword_color("Spells\\Enchantments\\RedFlame_Low.m2"),
            Some([1.0, 0.22, 0.1])
        );
        assert_eq!(
            keyword_color("Customfx_weaponenchant_DarkBlue.m2"),
            Some([0.2, 0.35, 1.0])
        );
        assert_eq!(
            keyword_color("Spells\\Enchantments\\Holy_Missile_Low.m2"),
            Some([1.0, 0.86, 0.55])
        );
        assert_eq!(keyword_color("Spells\\Kobold.m2"), None);
        assert_eq!(
            kind_of("Spells\\Enchantments\\RedFlame_Low.m2"),
            GlowKind::Flame
        );
        assert_eq!(
            kind_of("Spells\\Enchantments\\WhiteGlow_Low.m2"),
            GlowKind::Glow
        );
    }

    #[test]
    fn emitter_colours_follow_the_opaque_keys() {
        // RedFlame_Low as read from the client: red-orange keys, opaque only in the middle
        let red = Emitter {
            texture: 0,
            blend: 4,
            colors: vec![[195.0, 14.0, 0.0], [211.0, 70.0, 0.0], [242.0, 177.0, 0.0]],
            alpha: vec![0.0, 1.0, 0.0],
        };
        let (c, i) = emitter_color(std::slice::from_ref(&red), &[None]).unwrap();
        assert!(
            c[0] == 1.0 && c[1] > 0.3 && c[1] < 0.45 && c[2] == 0.0,
            "{c:?}"
        );
        assert!((i - 1.2).abs() < 1e-4);
        // a neutral grey texture does not shift the hue, a blue one does
        let (g, _) = emitter_color(std::slice::from_ref(&red), &[Some([0.4, 0.4, 0.4])]).unwrap();
        assert!((g[1] - c[1]).abs() < 1e-4);
        let white = Emitter {
            colors: vec![[255.0; 3]],
            alpha: vec![],
            ..red.clone()
        };
        let (b, _) = emitter_color(&[white], &[Some([0.2, 0.4, 0.8])]).unwrap();
        assert_eq!(b, [0.25, 0.5, 1.0]);
        // black emitters give no additive colour
        let black = Emitter {
            colors: vec![[0.0; 3]],
            ..red
        };
        assert!(emitter_color(&[black], &[None]).is_none());
        assert!(emitter_color(&[], &[]).is_none());
    }

    #[test]
    fn glow_serialises_for_the_viewer() {
        let g = Glow {
            color: [1.0, 0.5, 0.0],
            intensity: 1.0,
            kind: GlowKind::Flame,
            source: "particles",
            visual: 25,
            enchant: 803,
            effects: vec!["RedFlame_Low.m2".into()],
        };
        let v = serde_json::to_value(&g).unwrap();
        assert_eq!(v["kind"], "flame");
        assert_eq!(v["color"], serde_json::json!([1.0, 0.5, 0.0]));
        assert_eq!(v["source"], "particles");
    }
}
