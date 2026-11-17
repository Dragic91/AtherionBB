//! Body texture compositing: armour textures drawn over the character's skin, region by region, the way the 3.3.5a
//! client builds a character texture. Regions are in a 256x256 layout and scale with the skin's size (HD skins).

use bb_client::blp::Rgba;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Region {
    ArmUpper,
    ArmLower,
    Hand,
    TorsoUpper,
    TorsoLower,
    LegUpper,
    LegLower,
    Foot,
    /// Face and scalp textures (CharSections), not item regions.
    FaceUpper,
    FaceLower,
}

impl Region {
    /// ItemDisplayInfo.texture order.
    pub const ALL: [Region; 8] = [
        Region::ArmUpper,
        Region::ArmLower,
        Region::Hand,
        Region::TorsoUpper,
        Region::TorsoLower,
        Region::LegUpper,
        Region::LegLower,
        Region::Foot,
    ];

    /// x, y, width, height in the 256x256 layout.
    pub fn rect(self) -> (u32, u32, u32, u32) {
        match self {
            Region::ArmUpper => (0, 0, 128, 64),
            Region::ArmLower => (0, 64, 128, 64),
            Region::Hand => (0, 128, 128, 32),
            Region::TorsoUpper => (128, 0, 128, 64),
            Region::TorsoLower => (128, 64, 128, 32),
            Region::LegUpper => (128, 96, 128, 64),
            Region::LegLower => (128, 160, 128, 64),
            Region::Foot => (128, 224, 128, 32),
            Region::FaceUpper => (0, 160, 128, 32),
            Region::FaceLower => (0, 192, 128, 64),
        }
    }

    fn folder(self) -> &'static str {
        match self {
            Region::ArmUpper => "ArmUpperTexture",
            Region::ArmLower => "ArmLowerTexture",
            Region::Hand => "HandTexture",
            Region::TorsoUpper => "TorsoUpperTexture",
            Region::TorsoLower => "TorsoLowerTexture",
            Region::LegUpper => "LegUpperTexture",
            Region::LegLower => "LegLowerTexture",
            Region::Foot => "FootTexture",
            Region::FaceUpper | Region::FaceLower => "",
        }
    }

    /// Archive paths to try for an ItemDisplayInfo texture name, most specific first: the sex variant
    /// (`_M`/`_F`), then the unisex one (`_U`).
    pub fn item_texture_candidates(self, name: &str, female: bool) -> Vec<String> {
        if name.is_empty() {
            return vec![];
        }
        let dir = format!("Item\\TextureComponents\\{}\\{name}", self.folder());
        vec![
            format!("{dir}_{}.blp", if female { "F" } else { "M" }),
            format!("{dir}_U.blp"),
        ]
    }
}

/// Draws `layer` (resized to the region) over `base` with alpha blending.
pub fn draw(base: &mut Rgba, region: Region, layer: &Rgba) {
    let scale = base.width as f32 / 256.0;
    let (rx, ry, rw, rh) = region.rect();
    let (x0, y0) = ((rx as f32 * scale) as u32, (ry as f32 * scale) as u32);
    let (w, h) = ((rw as f32 * scale) as u32, (rh as f32 * scale) as u32);
    if layer.width == 0 || layer.height == 0 {
        return;
    }
    for y in 0..h.min(base.height.saturating_sub(y0)) {
        for x in 0..w.min(base.width.saturating_sub(x0)) {
            let sx = (x * layer.width / w).min(layer.width - 1);
            let sy = (y * layer.height / h).min(layer.height - 1);
            let s = ((sy * layer.width + sx) * 4) as usize;
            let d = (((y0 + y) * base.width + x0 + x) * 4) as usize;
            let a = layer.rgba[s + 3] as u32;
            for c in 0..3 {
                let v = (layer.rgba[s + c] as u32 * a + base.rgba[d + c] as u32 * (255 - a)) / 255;
                base.rgba[d + c] = v as u8;
            }
            base.rgba[d + 3] = base.rgba[d + 3].max(layer.rgba[s + 3]);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn solid(w: u32, h: u32, px: [u8; 4]) -> Rgba {
        Rgba {
            width: w,
            height: h,
            rgba: px.repeat((w * h) as usize),
        }
    }

    #[test]
    fn regions_tile_the_layout_without_overlap() {
        let mut cover = vec![0u8; 256 * 256];
        for r in Region::ALL {
            let (x, y, w, h) = r.rect();
            for yy in y..y + h {
                for xx in x..x + w {
                    cover[(yy * 256 + xx) as usize] += 1;
                }
            }
        }
        assert!(cover.iter().all(|&c| c <= 1), "regions overlap");
        assert_eq!(
            cover.iter().filter(|&&c| c == 1).count(),
            256 * 256 - 128 * 96,
            "face area left free"
        );
        let (_, fy, _, fh) = Region::FaceUpper.rect();
        let (_, ly, _, lh) = Region::FaceLower.rect();
        assert_eq!(
            (fy, fh + lh, ly + lh),
            (160, 96, 256),
            "face regions fill that area"
        );
    }

    #[test]
    fn draws_into_the_scaled_region_only() {
        let mut base = solid(512, 512, [10, 10, 10, 255]);
        draw(
            &mut base,
            Region::TorsoUpper,
            &solid(4, 4, [200, 0, 0, 255]),
        );
        let at = |x: u32, y: u32| base.rgba[((y * 512 + x) * 4) as usize];
        assert_eq!(at(256, 0), 200, "torso upper starts at x=256 on a 512 skin");
        assert_eq!(at(511, 127), 200);
        assert_eq!(at(255, 0), 10, "arm region untouched");
        assert_eq!(at(256, 128), 10, "torso lower untouched");
    }

    #[test]
    fn blends_by_layer_alpha_and_skips_names() {
        let mut base = solid(256, 256, [100, 100, 100, 255]);
        draw(&mut base, Region::Foot, &solid(1, 1, [200, 200, 200, 0]));
        assert_eq!(
            base.rgba[((230 * 256 + 130) * 4) as usize],
            100,
            "transparent layer keeps skin"
        );
        assert!(Region::Hand.item_texture_candidates("", false).is_empty());
        assert_eq!(
            Region::Hand.item_texture_candidates("Plate_A_01", true),
            [
                "Item\\TextureComponents\\HandTexture\\Plate_A_01_F.blp",
                "Item\\TextureComponents\\HandTexture\\Plate_A_01_U.blp"
            ]
        );
    }
}
