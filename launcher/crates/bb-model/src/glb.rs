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
    /// glTF `extras` of the part's node (a weapon's `bbGlow`).
    pub extras: Option<Value>,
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

    /// `metal`: the sub-mesh has an extra reflection pass in the client (armour plates, blades); glTF has no
    /// sphere-map layer, so it becomes a metallic surface that the viewer's environment light makes shine.
    fn material(&mut self, image: Option<&Rgba>, metal: bool) -> usize {
        let (metallic, rough) = if metal { (0.55, 0.38) } else { (0.0, 0.9) };
        let mut m = json!({"pbrMetallicRoughness": {"metallicFactor": metallic, "roughnessFactor": rough},
                           "alphaMode": "MASK", "alphaCutoff": 0.5, "doubleSided": true});
        if let Some(img) = image {
            let view = self.view(&png_bytes(img), None);
            self.images
                .push(json!({"bufferView": view, "mimeType": "image/png"}));
            m["pbrMetallicRoughness"]["baseColorTexture"] = json!({"index": self.images.len() - 1});
        } else {
            m["pbrMetallicRoughness"]["baseColorFactor"] = json!([0.6, 0.6, 0.6, 1.0]);
        }
        self.materials.push(m);
        self.materials.len() - 1
    }

    fn mesh(&mut self, part: &Part) -> Value {
        self.mesh_with(part, false)
    }

    fn mesh_with(&mut self, part: &Part, skinned: bool) -> Value {
        let f32s =
            |it: &mut dyn Iterator<Item = f32>| it.flat_map(f32::to_le_bytes).collect::<Vec<u8>>();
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
        let vn = self.view(
            &f32s(&mut part.model.vertices.iter().flat_map(|v| axes(v.normal))),
            Some(34962),
        );
        let vt = self.view(
            &f32s(&mut part.model.vertices.iter().flat_map(|v| v.uv)),
            Some(34962),
        );
        let ap = self.accessor(json!({"bufferView": vp, "componentType": 5126, "count": n, "type": "VEC3", "min": lo, "max": hi}));
        let an = self
            .accessor(json!({"bufferView": vn, "componentType": 5126, "count": n, "type": "VEC3"}));
        let at = self
            .accessor(json!({"bufferView": vt, "componentType": 5126, "count": n, "type": "VEC2"}));
        let skin_attrs = skinned.then(|| {
            let mut joints = Vec::with_capacity(n * 4);
            let mut weights = Vec::with_capacity(n * 4);
            for v in &part.model.vertices {
                let total: u32 = v.weights.iter().map(|&w| w as u32).sum();
                if total == 0 {
                    joints.extend([0u8; 4]);
                    weights.extend([255u8, 0, 0, 0]);
                } else {
                    joints.extend(v.bones);
                    // normalised to exactly 255 so the glTF weights sum to 1
                    let mut w: Vec<u8> = v.weights.iter().map(|&x| (x as u32 * 255 / total) as u8).collect();
                    let rest = 255 - w.iter().map(|&x| x as u32).sum::<u32>();
                    let max = (0..4).max_by_key(|&i| w[i]).unwrap_or(0);
                    w[max] = w[max].saturating_add(rest as u8);
                    weights.extend(w);
                }
            }
            let vj = self.view(&joints, Some(34962));
            let vw = self.view(&weights, Some(34962));
            let aj = self.accessor(json!({"bufferView": vj, "componentType": 5121, "count": n, "type": "VEC4"}));
            let aw = self.accessor(json!({"bufferView": vw, "componentType": 5121, "normalized": true, "count": n, "type": "VEC4"}));
            (aj, aw)
        });

        let mut material_of: std::collections::HashMap<(Option<usize>, bool), usize> =
            Default::default();
        let reflective: std::collections::HashSet<u16> = part
            .skin
            .batches
            .iter()
            .filter(|b| b.layer > 0)
            .map(|b| b.submesh)
            .collect();
        let mut drawn = std::collections::HashSet::new();
        let mut primitives = vec![];
        for batch in &part.skin.batches {
            let Some(sub) = part.skin.submeshes.get(batch.submesh as usize) else {
                continue;
            };
            if batch.layer > 0
                || part.geosets.is_some_and(|g| !g(sub.id))
                || !drawn.insert((batch.submesh, batch.texture_combo))
            {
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
            let tex = part
                .model
                .texture_lookup
                .get(batch.texture_combo as usize)
                .map(|&t| t as usize);
            let metal = reflective.contains(&batch.submesh);
            let mat = match material_of.get(&(tex, metal)) {
                Some(&m) => m,
                None => {
                    let img = tex
                        .and_then(|t| part.textures.get(t))
                        .and_then(Option::as_ref);
                    let m = self.material(img, metal);
                    material_of.insert((tex, metal), m);
                    m
                }
            };
            let view = self.view(
                &idx.iter()
                    .flat_map(|i| i.to_le_bytes())
                    .collect::<Vec<u8>>(),
                Some(34963),
            );
            let ai = self.accessor(json!({"bufferView": view, "componentType": 5125, "count": idx.len(), "type": "SCALAR"}));
            let mut attributes = json!({"POSITION": ap, "NORMAL": an, "TEXCOORD_0": at});
            if let Some((aj, aw)) = skin_attrs {
                attributes["JOINTS_0"] = json!(aj);
                attributes["WEIGHTS_0"] = json!(aw);
            }
            primitives.push(json!({"attributes": attributes, "indices": ai, "material": mat}));
        }
        json!({"name": part.name, "primitives": primitives})
    }
}

fn pack(w: Writer, mut doc: Value) -> Vec<u8> {
    let mut bin = w.bin;
    while !bin.len().is_multiple_of(4) {
        bin.push(0);
    }
    let textures: Vec<Value> = (0..w.images.len())
        .map(|i| json!({"source": i, "sampler": 0}))
        .collect();
    doc["asset"] = json!({"version": "2.0", "generator": "Atherion launcher bb-model"});
    doc["materials"] = json!(w.materials);
    doc["textures"] = json!(textures);
    doc["images"] = json!(w.images);
    doc["samplers"] =
        json!([{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}]);
    doc["accessors"] = json!(w.accessors);
    doc["bufferViews"] = json!(w.views);
    doc["buffers"] = json!([{"byteLength": bin.len()}]);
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

/// The bone hierarchy of the body model.
pub struct Skeleton<'a> {
    pub parents: &'a [i16],
    pub pivots: &'a [[f32; 3]],
}

/// A rigid model riding on a bone (helm, shoulders, weapons): `offset` is its origin relative to the bone pivot.
pub struct Rider<'a> {
    pub part: Part<'a>,
    pub bone: u16,
    pub offset: [f32; 3],
}

type Keys = Vec<(u32, Vec<f32>)>;

/// Strictly increasing times (seconds) and flattened values, clamped to the clip length.
fn key_arrays(list: &Keys, dur: u32) -> (Vec<f32>, Vec<f32>) {
    let mut t = vec![];
    let mut v = vec![];
    let mut last: Option<u32> = None;
    for (ms, val) in list {
        let ms = (*ms).min(dur);
        if last.is_some_and(|l| ms <= l) {
            continue;
        }
        last = Some(ms);
        t.push(ms as f32 / 1000.0);
        v.extend(val);
    }
    (t, v)
}

/// The body as a skinned mesh on a joint hierarchy, riders parented to their joints, and one glTF animation per
/// clip (named), so a viewer can play Stand, Walk, attacks ... Joint origins sit at the bone pivots.
pub fn export_animated(
    body: &Part,
    skel: &Skeleton,
    riders: &[Rider],
    clips: &[(String, crate::m2::Clip)],
) -> Vec<u8> {
    let mut w = Writer {
        bin: vec![],
        views: vec![],
        accessors: vec![],
        images: vec![],
        materials: vec![],
    };
    let n = skel.pivots.len();
    let parent_of = |i: usize| -> Option<usize> {
        let p = skel.parents.get(i).copied().unwrap_or(-1);
        (p >= 0 && (p as usize) < n && p as usize != i).then_some(p as usize)
    };
    let rel = |i: usize| -> [f32; 3] {
        let p = skel.pivots[i];
        let q = parent_of(i).map_or([0.0; 3], |j| skel.pivots[j]);
        [p[0] - q[0], p[1] - q[1], p[2] - q[2]]
    };
    let mut meshes = vec![w.mesh_with(body, true)];
    for rider in riders {
        meshes.push(w.mesh(&rider.part));
    }
    let mut nodes: Vec<Value> = vec![
        json!({"name": "character", "children": []}),
        json!({"name": body.name, "mesh": 0, "skin": 0}),
    ];
    let joint0 = nodes.len();
    let mut children: Vec<Vec<usize>> = vec![vec![]; n];
    let mut roots = vec![];
    for i in 0..n {
        nodes.push(json!({"name": format!("bone{i}"), "translation": axes(rel(i))}));
        match parent_of(i) {
            Some(p) => children[p].push(joint0 + i),
            None => roots.push(joint0 + i),
        }
    }
    for (r, rider) in riders.iter().enumerate() {
        let node = nodes.len();
        let mut rn =
            json!({"name": rider.part.name, "mesh": 1 + r, "translation": axes(rider.offset)});
        if let Some(x) = &rider.part.extras {
            rn["extras"] = x.clone();
        }
        nodes.push(rn);
        if (rider.bone as usize) < n {
            children[rider.bone as usize].push(node);
        } else {
            roots.push(node);
        }
    }
    for (i, c) in children.iter().enumerate() {
        if !c.is_empty() {
            nodes[joint0 + i]["children"] = json!(c);
        }
    }
    let mut top = vec![1];
    top.extend(&roots);
    nodes[0]["children"] = json!(top);
    let ibm: Vec<u8> = (0..n)
        .flat_map(|i| {
            let p = axes(skel.pivots[i]);
            [
                1.0f32, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, -p[0], -p[1], -p[2],
                1.0,
            ]
        })
        .flat_map(f32::to_le_bytes)
        .collect();
    let vi = w.view(&ibm, None);
    let ai =
        w.accessor(json!({"bufferView": vi, "componentType": 5126, "count": n, "type": "MAT4"}));
    let skin =
        json!({"joints": (joint0..joint0 + n).collect::<Vec<_>>(), "inverseBindMatrices": ai});

    let mut animations = vec![];
    for (name, clip) in clips {
        let mut samplers = vec![];
        let mut channels = vec![];
        let dur = clip.duration_ms.max(1);
        let mut add = |w: &mut Writer, node: usize, path: &str, keys: &Keys, kind: &str| {
            let (times, values) = key_arrays(keys, dur);
            if times.is_empty() {
                return;
            }
            let tv = w.view(
                &times
                    .iter()
                    .flat_map(|t| t.to_le_bytes())
                    .collect::<Vec<u8>>(),
                None,
            );
            let ta = w.accessor(json!({"bufferView": tv, "componentType": 5126, "count": times.len(), "type": "SCALAR",
                                      "min": [times[0]], "max": [times[times.len() - 1]]}));
            let vv = w.view(
                &values
                    .iter()
                    .flat_map(|t| t.to_le_bytes())
                    .collect::<Vec<u8>>(),
                None,
            );
            let va = w.accessor(json!({"bufferView": vv, "componentType": 5126, "count": times.len(), "type": kind}));
            samplers.push(json!({"input": ta, "output": va, "interpolation": "LINEAR"}));
            channels.push(
                json!({"sampler": samplers.len() - 1, "target": {"node": node, "path": path}}),
            );
        };
        for (i, track) in clip.bones.iter().enumerate().take(n) {
            let node = joint0 + i;
            let base = rel(i);
            let tr: Keys = if track.translation.is_empty() {
                vec![(0, axes(base).to_vec())]
            } else {
                track
                    .translation
                    .iter()
                    .map(|(ms, t)| {
                        (
                            *ms,
                            axes([base[0] + t[0], base[1] + t[1], base[2] + t[2]]).to_vec(),
                        )
                    })
                    .collect()
            };
            add(&mut w, node, "translation", &tr, "VEC3");
            let mut prev = [0.0f32, 0.0, 0.0, 1.0];
            let rot: Keys = if track.rotation.is_empty() {
                vec![(0, vec![0.0, 0.0, 0.0, 1.0])]
            } else {
                track
                    .rotation
                    .iter()
                    .map(|(ms, q)| {
                        let mut g = [q[1], q[2], q[0], q[3]];
                        if g.iter().zip(prev).map(|(a, b)| a * b).sum::<f32>() < 0.0 {
                            g = g.map(|c| -c);
                        }
                        prev = g;
                        (*ms, g.to_vec())
                    })
                    .collect()
            };
            add(&mut w, node, "rotation", &rot, "VEC4");
            if !track.scale.is_empty() {
                let sc: Keys = track
                    .scale
                    .iter()
                    .map(|(ms, s)| (*ms, axes(*s).to_vec()))
                    .collect();
                add(&mut w, node, "scale", &sc, "VEC3");
            }
        }
        animations.push(json!({"name": name, "samplers": samplers, "channels": channels}));
    }
    let doc = json!({"scene": 0, "scenes": [{"nodes": [0]}], "nodes": nodes, "meshes": meshes, "skins": [skin],
                     "animations": animations});
    pack(w, doc)
}

pub fn export(parts: &[Part]) -> Vec<u8> {
    let mut w = Writer {
        bin: vec![],
        views: vec![],
        accessors: vec![],
        images: vec![],
        materials: vec![],
    };
    let mut meshes = vec![];
    let mut nodes = vec![];
    for (i, part) in parts.iter().enumerate() {
        meshes.push(w.mesh(part));
        let mut n = json!({"name": part.name, "mesh": i, "translation": axes(part.offset),
                           "scale": [part.scale, part.scale, part.scale]});
        if let Some(x) = &part.extras {
            n["extras"] = x.clone();
        }
        nodes.push(n);
    }
    let doc = json!({"scene": 0, "scenes": [{"nodes": (0..nodes.len()).collect::<Vec<_>>()}], "nodes": nodes, "meshes": meshes});
    pack(w, doc)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::m2::{Batch, Submesh, Texture, Vertex};

    #[test]
    fn writes_a_valid_glb_with_only_visible_geosets() {
        let v = |x: f32| Vertex {
            pos: [x, 0.0, 1.0],
            normal: [0.0, 0.0, 1.0],
            uv: [0.0, 0.0],
            bones: [0; 4],
            weights: [0; 4],
        };
        let model = Model {
            vertices: vec![v(0.0), v(1.0), v(2.0)],
            textures: vec![Texture {
                kind: 1,
                file: String::new(),
            }],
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
                Submesh {
                    id: 0,
                    triangle_start: 0,
                    triangle_count: 3,
                },
                Submesh {
                    id: 402,
                    triangle_start: 3,
                    triangle_count: 3,
                },
            ],
            batches: vec![
                Batch {
                    submesh: 0,
                    texture_combo: 0,
                    layer: 0,
                },
                Batch {
                    submesh: 1,
                    texture_combo: 0,
                    layer: 0,
                },
            ],
        };
        let only_body = |id: u16| id == 0;
        let white = Rgba {
            width: 1,
            height: 1,
            rgba: vec![255; 4],
        };
        let glb = export(&[
            Part {
                name: "body".into(),
                model: &model,
                skin: &skin,
                geosets: Some(&only_body),
                textures: vec![Some(white)],
                offset: [0.0; 3],
                scale: 1.0,
                extras: None,
            },
            Part {
                name: "helm".into(),
                model: &model,
                skin: &skin,
                geosets: None,
                textures: vec![None],
                offset: [0.0, 0.0, 2.0],
                scale: 1.0,
                extras: Some(json!({"bbGlow": {"color": [1.0, 0.5, 0.0]}})),
            },
        ]);
        assert_eq!(&glb[..4], b"glTF");
        assert_eq!(
            u32::from_le_bytes(glb[8..12].try_into().unwrap()) as usize,
            glb.len()
        );
        let json_len = u32::from_le_bytes(glb[12..16].try_into().unwrap()) as usize;
        let doc: Value = serde_json::from_slice(&glb[20..20 + json_len]).unwrap();
        assert_eq!(
            doc["meshes"][0]["primitives"].as_array().unwrap().len(),
            1,
            "geoset 402 hidden on the body"
        );
        assert_eq!(
            doc["meshes"][1]["primitives"].as_array().unwrap().len(),
            2,
            "the helm part draws every sub-mesh"
        );
        assert_eq!(doc["images"].as_array().unwrap().len(), 1);
        assert_eq!(
            doc["accessors"][0]["max"],
            json!([0.0, 1.0, 2.0]),
            "z-up turned y-up"
        );
        assert_eq!(doc["nodes"][1]["translation"], json!([0.0, 2.0, 0.0]));
        assert_eq!(
            doc["nodes"][1]["extras"]["bbGlow"]["color"],
            json!([1.0, 0.5, 0.0])
        );
        assert!(doc["nodes"][0].get("extras").is_none());
    }
}
