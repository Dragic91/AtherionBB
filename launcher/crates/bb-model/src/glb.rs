//! glTF 2.0 binary (GLB) export of a parsed M2 + skin: one primitive per visible batch, PNG textures embedded,
//! WoW's Z-up axes turned into glTF's Y-up (character facing +Z, toward a default camera). Static bind pose.

use bb_client::blp::Rgba;
use serde_json::{Value, json};

use crate::m2::{Model, Skin};

/// WoW (x forward, y left, z up) -> glTF (x right as seen from the front, y up, z forward). A cyclic permutation,
/// so handedness (and triangle winding) is kept.
fn axes(v: [f32; 3]) -> [f32; 3] {
    [v[1], v[2], v[0]]
}

pub fn png_bytes(img: &Rgba) -> Vec<u8> {
    let mut out = vec![];
    {
        let mut enc = png::Encoder::new(&mut out, img.width, img.height);
        enc.set_color(png::ColorType::Rgba);
        enc.set_depth(png::BitDepth::Eight);
        let mut w = enc.write_header().expect("png header");
        w.write_image_data(&img.rgba).expect("png data");
    }
    out
}

/// `visible(geoset id)` picks sub-meshes; `texture(model texture index)` gives each texture's image (None: the
/// batch is drawn untextured grey).
pub fn export(
    model: &Model,
    skin: &Skin,
    visible: impl Fn(u16) -> bool,
    mut texture: impl FnMut(usize) -> Option<Rgba>,
) -> Vec<u8> {
    let mut bin: Vec<u8> = vec![];
    let mut views: Vec<Value> = vec![];
    let mut accessors: Vec<Value> = vec![];
    let mut push_view = |bin: &mut Vec<u8>, data: &[u8], target: Option<u32>| -> usize {
        while !bin.len().is_multiple_of(4) {
            bin.push(0);
        }
        let mut v = json!({"buffer": 0, "byteOffset": bin.len(), "byteLength": data.len()});
        if let Some(t) = target {
            v["target"] = json!(t);
        }
        bin.extend_from_slice(data);
        views.push(v);
        views.len() - 1
    };

    let pos: Vec<[f32; 3]> = model.vertices.iter().map(|v| axes(v.pos)).collect();
    let (mut lo, mut hi) = ([f32::MAX; 3], [f32::MIN; 3]);
    for p in &pos {
        for i in 0..3 {
            lo[i] = lo[i].min(p[i]);
            hi[i] = hi[i].max(p[i]);
        }
    }
    let f32s = |it: &mut dyn Iterator<Item = f32>| it.flat_map(f32::to_le_bytes).collect::<Vec<u8>>();
    let n = model.vertices.len();
    let vp = push_view(&mut bin, &f32s(&mut pos.iter().flatten().copied()), Some(34962));
    let vn = push_view(&mut bin, &f32s(&mut model.vertices.iter().flat_map(|v| axes(v.normal))), Some(34962));
    let vt = push_view(&mut bin, &f32s(&mut model.vertices.iter().flat_map(|v| v.uv)), Some(34962));
    accessors.push(json!({"bufferView": vp, "componentType": 5126, "count": n, "type": "VEC3", "min": lo, "max": hi}));
    accessors.push(json!({"bufferView": vn, "componentType": 5126, "count": n, "type": "VEC3"}));
    accessors.push(json!({"bufferView": vt, "componentType": 5126, "count": n, "type": "VEC2"}));

    let mut images: Vec<Value> = vec![];
    let mut materials: Vec<Value> = vec![];
    let mut material_of: std::collections::HashMap<Option<usize>, usize> = Default::default();
    let mut primitives: Vec<Value> = vec![];
    let mut drawn = std::collections::HashSet::new();
    for batch in &skin.batches {
        let Some(sub) = skin.submeshes.get(batch.submesh as usize) else { continue };
        if !visible(sub.id) || !drawn.insert((batch.submesh, batch.texture_combo)) {
            continue;
        }
        let tex = model.texture_lookup.get(batch.texture_combo as usize).map(|&t| t as usize);
        let mat = match material_of.get(&tex) {
            Some(&m) => m,
            None => {
                let image = tex.and_then(&mut texture).map(|img| {
                    let view = push_view(&mut bin, &png_bytes(&img), None);
                    images.push(json!({"bufferView": view, "mimeType": "image/png"}));
                    images.len() - 1
                });
                let mut m = json!({"pbrMetallicRoughness": {"metallicFactor": 0.0, "roughnessFactor": 0.9},
                                   "alphaMode": "MASK", "alphaCutoff": 0.5, "doubleSided": true});
                if let Some(i) = image {
                    m["pbrMetallicRoughness"]["baseColorTexture"] = json!({"index": i});
                } else {
                    m["pbrMetallicRoughness"]["baseColorFactor"] = json!([0.6, 0.6, 0.6, 1.0]);
                }
                materials.push(m);
                material_of.insert(tex, materials.len() - 1);
                materials.len() - 1
            }
        };
        let (s, c) = (sub.triangle_start as usize, sub.triangle_count as usize);
        let idx: Vec<u32> = skin
            .triangles
            .get(s..s + c)
            .unwrap_or(&[])
            .iter()
            .filter_map(|&t| skin.indices.get(t as usize).map(|&v| v as u32))
            .collect();
        if idx.is_empty() {
            continue;
        }
        let view = push_view(&mut bin, &idx.iter().flat_map(|i| i.to_le_bytes()).collect::<Vec<u8>>(), Some(34963));
        accessors.push(json!({"bufferView": view, "componentType": 5125, "count": idx.len(), "type": "SCALAR"}));
        primitives.push(json!({"attributes": {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2},
                               "indices": accessors.len() - 1, "material": mat}));
    }
    while !bin.len().is_multiple_of(4) {
        bin.push(0);
    }
    let textures: Vec<Value> = (0..images.len()).map(|i| json!({"source": i, "sampler": 0})).collect();
    let doc = json!({
        "asset": {"version": "2.0", "generator": "Atherion launcher bb-model"},
        "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": primitives}],
        "materials": materials, "textures": textures, "images": images,
        "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}],
        "accessors": accessors, "bufferViews": views,
        "buffers": [{"byteLength": bin.len()}],
    });
    let mut text = serde_json::to_vec(&doc).expect("gltf json");
    while !text.len().is_multiple_of(4) {
        text.push(b' ');
    }
    let total = 12 + 8 + text.len() + 8 + bin.len();
    let mut out = Vec::with_capacity(total);
    out.extend(b"glTF");
    out.extend(2u32.to_le_bytes());
    out.extend((total as u32).to_le_bytes());
    out.extend((text.len() as u32).to_le_bytes());
    out.extend(b"JSON");
    out.extend(text);
    out.extend((bin.len() as u32).to_le_bytes());
    out.extend(b"BIN\0");
    out.extend(bin);
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::m2::{Batch, Submesh, Texture, Vertex};

    #[test]
    fn writes_a_valid_glb_with_only_visible_geosets() {
        let v = |x: f32| Vertex { pos: [x, 0.0, 1.0], normal: [0.0, 0.0, 1.0], uv: [0.0, 0.0] };
        let model = Model {
            vertices: vec![v(0.0), v(1.0), v(2.0)],
            textures: vec![Texture { kind: 1, file: String::new() }],
            texture_lookup: vec![0],
        };
        let skin = Skin {
            indices: vec![0, 1, 2],
            triangles: vec![0, 1, 2, 2, 1, 0],
            submeshes: vec![
                Submesh { id: 0, triangle_start: 0, triangle_count: 3 },
                Submesh { id: 402, triangle_start: 3, triangle_count: 3 },
            ],
            batches: vec![Batch { submesh: 0, texture_combo: 0 }, Batch { submesh: 1, texture_combo: 0 }],
        };
        let glb = export(&model, &skin, |id| id == 0, |_| Some(Rgba { width: 1, height: 1, rgba: vec![255; 4] }));
        assert_eq!(&glb[..4], b"glTF");
        assert_eq!(u32::from_le_bytes(glb[8..12].try_into().unwrap()) as usize, glb.len());
        let json_len = u32::from_le_bytes(glb[12..16].try_into().unwrap()) as usize;
        let doc: Value = serde_json::from_slice(&glb[20..20 + json_len]).unwrap();
        assert_eq!(doc["meshes"][0]["primitives"].as_array().unwrap().len(), 1, "geoset 402 hidden");
        assert_eq!(doc["images"].as_array().unwrap().len(), 1);
        assert_eq!(doc["accessors"][0]["max"], json!([0.0, 1.0, 2.0]), "z-up turned y-up");
    }
}
