//! glTF 2.0 binary (GLB) export of parsed M2 + skin parts: one node per part (the character body, a helm, each
//! shoulder, weapons ...), one primitive per visible batch, PNG textures embedded, WoW's Z-up axes turned into
//! glTF's Y-up (character facing +Z, toward a default camera). Static bind pose.

use bb_client::blp::Rgba;
use serde_json::{Value, json};

use crate::m2::{Model, Skin};

/// WoW (x forward, y left, z up) -> glTF (x right as seen from the front, y up, z forward). A cyclic permutation,
/// so handedness (and triangle winding) is kept.
pub fn axes(v: [f32; 3]) -> [f32; 3] {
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

/// One model placed in the scene.
pub struct Part<'a> {
    pub name: String,
    pub model: &'a Model,
    pub skin: &'a Skin,
    /// Sub-meshes to draw (None: all).
    pub geosets: Option<&'a dyn Fn(u16) -> bool>,
    /// Image per model texture index (None: untextured grey).
    pub textures: Vec<Option<Rgba>>,
    /// Translation in WoW model space (an attachment point of the body).
    pub offset: [f32; 3],
    /// Uniform scale (attachment models are authored at the body's scale: 1.0).
    pub scale: f32,
}

struct Writer {
    bin: Vec<u8>,
    views: Vec<Value>,
    accessors: Vec<Value>,
    images: Vec<Value>,
    materials: Vec<Value>,
}

impl Writer {
    fn view(&mut self, data: &[u8], target: Option<u32>) -> usize {
        while !self.bin.len().is_multiple_of(4) {
            self.bin.push(0);
        }
        let mut v = json!({"buffer": 0, "byteOffset": self.bin.len(), "byteLength": data.len()});
        if let Some(t) = target {
            v["target"] = json!(t);
        }
        self.bin.extend_from_slice(data);
        self.views.push(v);
        self.views.len() - 1
    }

    fn accessor(&mut self, a: Value) -> usize {
        self.accessors.push(a);
        self.accessors.len() - 1
    }

    fn material(&mut self, image: Option<&Rgba>) -> usize {
        let mut m = json!({"pbrMetallicRoughness": {"metallicFactor": 0.0, "roughnessFactor": 0.9},
                           "alphaMode": "MASK", "alphaCutoff": 0.5, "doubleSided": true});
        if let Some(img) = image {
            let view = self.view(&png_bytes(img), None);
            self.images.push(json!({"bufferView": view, "mimeType": "image/png"}));
            m["pbrMetallicRoughness"]["baseColorTexture"] = json!({"index": self.images.len() - 1});
        } else {
            m["pbrMetallicRoughness"]["baseColorFactor"] = json!([0.6, 0.6, 0.6, 1.0]);
        }
        self.materials.push(m);
        self.materials.len() - 1
    }

    fn mesh(&mut self, part: &Part) -> Value {
        let f32s = |it: &mut dyn Iterator<Item = f32>| it.flat_map(f32::to_le_bytes).collect::<Vec<u8>>();
        let pos: Vec<[f32; 3]> = part.model.vertices.iter().map(|v| axes(v.pos)).collect();
        let (mut lo, mut hi) = ([f32::MAX; 3], [f32::MIN; 3]);
        for p in &pos {
            for i in 0..3 {
                lo[i] = lo[i].min(p[i]);
                hi[i] = hi[i].max(p[i]);
            }
        }
        let n = pos.len();
        let vp = self.view(&f32s(&mut pos.iter().flatten().copied()), Some(34962));
        let vn = self.view(&f32s(&mut part.model.vertices.iter().flat_map(|v| axes(v.normal))), Some(34962));
        let vt = self.view(&f32s(&mut part.model.vertices.iter().flat_map(|v| v.uv)), Some(34962));
        let ap = self.accessor(json!({"bufferView": vp, "componentType": 5126, "count": n, "type": "VEC3", "min": lo, "max": hi}));
        let an = self.accessor(json!({"bufferView": vn, "componentType": 5126, "count": n, "type": "VEC3"}));
        let at = self.accessor(json!({"bufferView": vt, "componentType": 5126, "count": n, "type": "VEC2"}));

        let mut material_of: std::collections::HashMap<Option<usize>, usize> = Default::default();
        let mut drawn = std::collections::HashSet::new();
        let mut primitives = vec![];
        for batch in &part.skin.batches {
            let Some(sub) = part.skin.submeshes.get(batch.submesh as usize) else { continue };
            if batch.layer > 0 || part.geosets.is_some_and(|g| !g(sub.id)) || !drawn.insert((batch.submesh, batch.texture_combo)) {
                continue;
            }
            let (s, c) = (sub.triangle_start as usize, sub.triangle_count as usize);
            let idx: Vec<u32> = part
                .skin
                .triangles
                .get(s..s + c)
                .unwrap_or(&[])
                .iter()
                .filter_map(|&t| part.skin.indices.get(t as usize).map(|&v| v as u32))
                .collect();
            if idx.is_empty() {
                continue;
            }
            let tex = part.model.texture_lookup.get(batch.texture_combo as usize).map(|&t| t as usize);
            let mat = match material_of.get(&tex) {
                Some(&m) => m,
                None => {
                    let img = tex.and_then(|t| part.textures.get(t)).and_then(Option::as_ref);
                    let m = self.material(img);
                    material_of.insert(tex, m);
                    m
                }
            };
            let view = self.view(&idx.iter().flat_map(|i| i.to_le_bytes()).collect::<Vec<u8>>(), Some(34963));
            let ai = self.accessor(json!({"bufferView": view, "componentType": 5125, "count": idx.len(), "type": "SCALAR"}));
            primitives.push(json!({"attributes": {"POSITION": ap, "NORMAL": an, "TEXCOORD_0": at},
                                   "indices": ai, "material": mat}));
        }
        json!({"name": part.name, "primitives": primitives})
    }
}

pub fn export(parts: &[Part]) -> Vec<u8> {
    let mut w = Writer { bin: vec![], views: vec![], accessors: vec![], images: vec![], materials: vec![] };
    let mut meshes = vec![];
    let mut nodes = vec![];
    for (i, part) in parts.iter().enumerate() {
        meshes.push(w.mesh(part));
        nodes.push(json!({"name": part.name, "mesh": i, "translation": axes(part.offset),
                          "scale": [part.scale, part.scale, part.scale]}));
    }
    while !w.bin.len().is_multiple_of(4) {
        w.bin.push(0);
    }
    let textures: Vec<Value> = (0..w.images.len()).map(|i| json!({"source": i, "sampler": 0})).collect();
    let doc = json!({
        "asset": {"version": "2.0", "generator": "Atherion launcher bb-model"},
        "scene": 0, "scenes": [{"nodes": (0..nodes.len()).collect::<Vec<_>>()}], "nodes": nodes,
        "meshes": meshes, "materials": w.materials, "textures": textures, "images": w.images,
        "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}],
        "accessors": w.accessors, "bufferViews": w.views,
        "buffers": [{"byteLength": w.bin.len()}],
    });
    let mut text = serde_json::to_vec(&doc).expect("gltf json");
    while !text.len().is_multiple_of(4) {
        text.push(b' ');
    }
    let total = 12 + 8 + text.len() + 8 + w.bin.len();
    let mut out = Vec::with_capacity(total);
    out.extend(b"glTF");
    out.extend(2u32.to_le_bytes());
    out.extend((total as u32).to_le_bytes());
    out.extend((text.len() as u32).to_le_bytes());
    out.extend(b"JSON");
    out.extend(text);
    out.extend((w.bin.len() as u32).to_le_bytes());
    out.extend(b"BIN\0");
    out.extend(w.bin);
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::m2::{Batch, Submesh, Texture, Vertex};

    #[test]
    fn writes_a_valid_glb_with_only_visible_geosets() {
        let v = |x: f32| Vertex { pos: [x, 0.0, 1.0], normal: [0.0, 0.0, 1.0], uv: [0.0, 0.0], bones: [0; 4], weights: [0; 4] };
        let model = Model {
            vertices: vec![v(0.0), v(1.0), v(2.0)],
            textures: vec![Texture { kind: 1, file: String::new() }],
            texture_lookup: vec![0],
            attachments: vec![],
            bone_pivots: vec![],
            bone_parents: vec![],
            stand: vec![],
        };
        let skin = Skin {
            indices: vec![0, 1, 2],
            triangles: vec![0, 1, 2, 2, 1, 0],
            submeshes: vec![
                Submesh { id: 0, triangle_start: 0, triangle_count: 3 },
                Submesh { id: 402, triangle_start: 3, triangle_count: 3 },
            ],
            batches: vec![Batch { submesh: 0, texture_combo: 0, layer: 0 }, Batch { submesh: 1, texture_combo: 0, layer: 0 }],
        };
        let only_body = |id: u16| id == 0;
        let white = Rgba { width: 1, height: 1, rgba: vec![255; 4] };
        let glb = export(&[
            Part { name: "body".into(), model: &model, skin: &skin, geosets: Some(&only_body), textures: vec![Some(white)], offset: [0.0; 3], scale: 1.0 },
            Part { name: "helm".into(), model: &model, skin: &skin, geosets: None, textures: vec![None], offset: [0.0, 0.0, 2.0], scale: 1.0 },
        ]);
        assert_eq!(&glb[..4], b"glTF");
        assert_eq!(u32::from_le_bytes(glb[8..12].try_into().unwrap()) as usize, glb.len());
        let json_len = u32::from_le_bytes(glb[12..16].try_into().unwrap()) as usize;
        let doc: Value = serde_json::from_slice(&glb[20..20 + json_len]).unwrap();
        assert_eq!(doc["meshes"][0]["primitives"].as_array().unwrap().len(), 1, "geoset 402 hidden on the body");
        assert_eq!(doc["meshes"][1]["primitives"].as_array().unwrap().len(), 2, "the helm part draws every sub-mesh");
        assert_eq!(doc["images"].as_array().unwrap().len(), 1);
        assert_eq!(doc["accessors"][0]["max"], json!([0.0, 1.0, 2.0]), "z-up turned y-up");
        assert_eq!(doc["nodes"][1]["translation"], json!([0.0, 2.0, 0.0]));
    }
}
