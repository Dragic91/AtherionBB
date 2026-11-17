//! The subset of the WotLK M2 (MD20, version 264) and .skin formats a static character render needs: vertices,
//! textures with their type, the texture lookup, and the skin profile's indices, triangles, sub-meshes (geosets)
//! and batches (which texture a sub-mesh draws with).

#[derive(Debug, thiserror::Error, PartialEq)]
pub enum M2Error {
    #[error("not an MD20 model")]
    Magic,
    #[error("M2 version {0} (expected 264, WotLK)")]
    Version(u32),
    #[error("not a SKIN profile")]
    SkinMagic,
    #[error("{0} out of range")]
    Range(&'static str),
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Vertex {
    pub pos: [f32; 3],
    pub normal: [f32; 3],
    pub uv: [f32; 2],
    pub bones: [u8; 4],
    pub weights: [u8; 4],
}

#[derive(Debug, Clone, PartialEq)]
pub struct Texture {
    /// 0 = the file name below; 1 = character body skin; 2 = cape; 6 = hair; 8 = skin extra (fur), ...
    pub kind: u32,
    pub file: String,
}

/// A point where another model attaches (helm, shoulders, weapons ...), in model space at the bind pose.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Attachment {
    /// 0 shield/left wrist, 1 right hand, 2 left hand, 5 right shoulder, 6 left shoulder, 11 helm, ...
    pub id: u32,
    pub bone: u16,
    pub pos: [f32; 3],
}

#[derive(Debug, Clone)]
pub struct Model {
    pub vertices: Vec<Vertex>,
    pub textures: Vec<Texture>,
    pub texture_lookup: Vec<u16>,
    pub attachments: Vec<Attachment>,
    /// Bone pivots (model space, bind pose).
    pub bone_pivots: Vec<[f32; 3]>,
    /// Parent bone per bone (-1: root).
    pub bone_parents: Vec<i16>,
    /// Every bone at the first keyframe of the Stand animation (empty: no bones / no embedded Stand).
    pub stand: Vec<crate::pose::BoneKey>,
}

impl Model {
    /// An attachment's model-space position. Some attachments (the hands, for one) store (0, 0, 0) on a bone whose
    /// own pivot is also 0 in the bind pose: their position is then the nearest ancestor bone's pivot.
    pub fn attachment(&self, id: u32) -> Option<[f32; 3]> {
        let a = self.attachments.iter().find(|a| a.id == id)?;
        let zero = |p: &[f32; 3]| p.iter().all(|v| v.abs() < 1e-5);
        if zero(&a.pos) {
            let mut bone = a.bone as i32;
            for _ in 0..self.bone_pivots.len() {
                let Some(p) = self.bone_pivots.get(bone as usize) else {
                    break;
                };
                if !zero(p) {
                    return Some(*p);
                }
                bone = self
                    .bone_parents
                    .get(bone as usize)
                    .map_or(-1, |&b| b as i32);
                if bone < 0 {
                    break;
                }
            }
        }
        Some(a.pos)
    }
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Submesh {
    /// Geoset id: group * 100 + variant (0 = always-on body).
    pub id: u16,
    pub triangle_start: u32,
    pub triangle_count: u32,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Batch {
    pub submesh: u16,
    pub texture_combo: u16,
    /// 0 = the base pass; higher layers are extra passes over the same geometry (reflections, glows).
    pub layer: u16,
}

#[derive(Debug, Clone)]
pub struct Skin {
    /// Skin vertex index -> model vertex.
    pub indices: Vec<u16>,
    /// Triangle corners as skin vertex indices.
    pub triangles: Vec<u16>,
    pub submeshes: Vec<Submesh>,
    pub batches: Vec<Batch>,
}

struct Reader<'a>(&'a [u8]);

impl Reader<'_> {
    fn u16(&self, o: usize) -> Result<u16, M2Error> {
        self.0
            .get(o..o + 2)
            .map(|b| u16::from_le_bytes([b[0], b[1]]))
            .ok_or(M2Error::Range("u16"))
    }
    fn u32(&self, o: usize) -> Result<u32, M2Error> {
        self.0
            .get(o..o + 4)
            .map(|b| u32::from_le_bytes(b.try_into().unwrap()))
            .ok_or(M2Error::Range("u32"))
    }
    fn f32(&self, o: usize) -> Result<f32, M2Error> {
        Ok(f32::from_bits(self.u32(o)?))
    }
    /// An M2Array header (count, offset) at `o`, checked against the file for `stride`-byte elements.
    fn array(
        &self,
        o: usize,
        stride: usize,
        what: &'static str,
    ) -> Result<(usize, usize), M2Error> {
        let (n, off) = (self.u32(o)? as usize, self.u32(o + 4)? as usize);
        if off
            .checked_add(n.checked_mul(stride).ok_or(M2Error::Range(what))?)
            .is_none_or(|end| end > self.0.len())
        {
            return Err(M2Error::Range(what));
        }
        Ok((n, off))
    }
    fn u16s(&self, o: usize, what: &'static str) -> Result<Vec<u16>, M2Error> {
        let (n, off) = self.array(o, 2, what)?;
        (0..n).map(|i| self.u16(off + i * 2)).collect()
    }
}

const V264_VERTICES: usize = 0x3C;
const V264_TEXTURES: usize = 0x50;
const V264_TEXTURE_LOOKUP: usize = 0x80;
const V264_ATTACHMENTS: usize = 0xF0;
const V264_BONES: usize = 0x2C;
const V264_BONE_SIZE: usize = 88;
const V264_BONE_PIVOT: usize = 76;

pub fn parse_model(bytes: &[u8]) -> Result<Model, M2Error> {
    let r = Reader(bytes);
    if bytes.get(..4) != Some(b"MD20") {
        return Err(M2Error::Magic);
    }
    let version = r.u32(4)?;
    if version != 264 {
        return Err(M2Error::Version(version));
    }
    let (nv, ov) = r.array(V264_VERTICES, 48, "vertices")?;
    let vertices = (0..nv)
        .map(|i| {
            let o = ov + i * 48;
            Ok(Vertex {
                pos: [r.f32(o)?, r.f32(o + 4)?, r.f32(o + 8)?],
                normal: [r.f32(o + 20)?, r.f32(o + 24)?, r.f32(o + 28)?],
                uv: [r.f32(o + 32)?, r.f32(o + 36)?],
                weights: [bytes[o + 12], bytes[o + 13], bytes[o + 14], bytes[o + 15]],
                bones: [bytes[o + 16], bytes[o + 17], bytes[o + 18], bytes[o + 19]],
            })
        })
        .collect::<Result<_, M2Error>>()?;
    let (nt, ot) = r.array(V264_TEXTURES, 16, "textures")?;
    let textures = (0..nt)
        .map(|i| {
            let o = ot + i * 16;
            let (len, at) = r.array(o + 8, 1, "texture name")?;
            let name = &bytes[at..at + len];
            let end = name.iter().position(|&b| b == 0).unwrap_or(len);
            Ok(Texture {
                kind: r.u32(o)?,
                file: String::from_utf8_lossy(&name[..end]).into_owned(),
            })
        })
        .collect::<Result<_, M2Error>>()?;
    let attachments = match r.array(V264_ATTACHMENTS, 40, "attachments") {
        Ok((na, oa)) => (0..na)
            .map(|i| {
                let o = oa + i * 40;
                Ok(Attachment {
                    id: r.u32(o)?,
                    bone: r.u16(o + 4)?,
                    pos: [r.f32(o + 8)?, r.f32(o + 12)?, r.f32(o + 16)?],
                })
            })
            .collect::<Result<_, M2Error>>()?,
        Err(_) => vec![],
    };
    let (bone_pivots, bone_parents) = match r.array(V264_BONES, V264_BONE_SIZE, "bones") {
        Ok((nb, ob)) => {
            let pivots = (0..nb)
                .map(|i| {
                    let o = ob + i * V264_BONE_SIZE + V264_BONE_PIVOT;
                    Ok([r.f32(o)?, r.f32(o + 4)?, r.f32(o + 8)?])
                })
                .collect::<Result<_, M2Error>>()?;
            let parents = (0..nb)
                .map(|i| Ok(r.u16(ob + i * V264_BONE_SIZE + 8)? as i16))
                .collect::<Result<_, M2Error>>()?;
            (pivots, parents)
        }
        Err(_) => (vec![], vec![]),
    };
    Ok(Model {
        vertices,
        textures,
        texture_lookup: r.u16s(V264_TEXTURE_LOOKUP, "texture lookup")?,
        attachments,
        stand: stand_pose(&r, &bone_pivots, &bone_parents).unwrap_or_default(),
        bone_pivots,
        bone_parents,
    })
}

const V264_SEQUENCES: usize = 0x1C;
const SEQUENCE_SIZE: usize = 64;
const SEQUENCE_EMBEDDED: u32 = 0x20;

/// The first embedded sequence of animation 0 (Stand), keyframe 0 of every bone track.
fn stand_pose(
    r: &Reader,
    pivots: &[[f32; 3]],
    parents: &[i16],
) -> Result<Vec<crate::pose::BoneKey>, M2Error> {
    let (ns, os) = r.array(V264_SEQUENCES, SEQUENCE_SIZE, "sequences")?;
    let seq = (0..ns)
        .find(|&i| {
            r.u16(os + i * SEQUENCE_SIZE).ok() == Some(0)
                && r.u32(os + i * SEQUENCE_SIZE + 12)
                    .is_ok_and(|f| f & SEQUENCE_EMBEDDED != 0)
        })
        .ok_or(M2Error::Range("stand sequence"))?;
    let (nb, ob) = r.array(V264_BONES, V264_BONE_SIZE, "bones")?;
    let first = |track: usize, size: usize| -> Option<usize> {
        let global = r.u16(track + 2).ok()? as i16;
        let (n, off) = r.array(track + 12, 8, "track values").ok()?;
        let s = if global >= 0 { 0 } else { seq };
        if s >= n {
            return None;
        }
        let (count, at) = r.array(off + s * 8, size, "keyframes").ok()?;
        (count > 0).then_some(at)
    };
    (0..nb)
        .map(|i| {
            let b = ob + i * V264_BONE_SIZE;
            let mut key = crate::pose::BoneKey {
                parent: parents[i],
                pivot: pivots[i],
                ..Default::default()
            };
            if let Some(at) = first(b + 16, 12) {
                key.translation = [r.f32(at)?, r.f32(at + 4)?, r.f32(at + 8)?];
            }
            if let Some(at) = first(b + 36, 8) {
                let q = [
                    r.u16(at)? as i16,
                    r.u16(at + 2)? as i16,
                    r.u16(at + 4)? as i16,
                    r.u16(at + 6)? as i16,
                ];
                key.rotation = crate::pose::comp_quat(q);
            }
            if let Some(at) = first(b + 56, 12) {
                key.scale = [r.f32(at)?, r.f32(at + 4)?, r.f32(at + 8)?];
            }
            Ok(key)
        })
        .collect()
}

/// One bone's keyframes in one sequence (milliseconds from the sequence start).
#[derive(Debug, Clone, Default, PartialEq)]
pub struct BoneTrack {
    pub translation: Vec<(u32, [f32; 3])>,
    pub rotation: Vec<(u32, [f32; 4])>,
    pub scale: Vec<(u32, [f32; 3])>,
}

/// An embedded animation sequence with every bone's keyframes.
#[derive(Debug, Clone)]
pub struct Clip {
    pub anim_id: u32,
    pub duration_ms: u32,
    pub bones: Vec<BoneTrack>,
}

/// The first embedded (flag 0x20) variation of each wanted animation id, in the order asked; ids the model lacks
/// or keeps in external .anim files are skipped.
pub fn clips(bytes: &[u8], wanted: &[u32]) -> Vec<Clip> {
    let r = Reader(bytes);
    let Ok((ns, os)) = r.array(V264_SEQUENCES, SEQUENCE_SIZE, "sequences") else {
        return vec![];
    };
    let Ok((nb, ob)) = r.array(V264_BONES, V264_BONE_SIZE, "bones") else {
        return vec![];
    };
    let keys = |track: usize, seq: usize, size: usize| -> Option<(Vec<u32>, usize)> {
        let global = r.u16(track + 2).ok()? as i16;
        let s = if global >= 0 { 0 } else { seq };
        let (nt, ot) = r.array(track + 4, 8, "track times").ok()?;
        let (nv, ov) = r.array(track + 12, 8, "track values").ok()?;
        if s >= nt || s >= nv {
            return None;
        }
        let (ct, at) = r.array(ot + s * 8, 4, "times").ok()?;
        let (cv, av) = r.array(ov + s * 8, size, "values").ok()?;
        let n = ct.min(cv);
        if n == 0 {
            return None;
        }
        Some(((0..n).filter_map(|i| r.u32(at + i * 4).ok()).collect(), av))
    };
    let vec3 = |at: usize| -> [f32; 3] { [0, 4, 8].map(|o| r.f32(at + o).unwrap_or(0.0)) };
    wanted
        .iter()
        .filter_map(|&id| {
            let seq = (0..ns).find(|&i| {
                let o = os + i * SEQUENCE_SIZE;
                r.u16(o).ok() == Some(id as u16)
                    && r.u32(o + 12).is_ok_and(|f| f & SEQUENCE_EMBEDDED != 0)
            })?;
            let duration_ms = r.u32(os + seq * SEQUENCE_SIZE + 4).ok()?;
            let bones = (0..nb)
                .map(|b| {
                    let o = ob + b * V264_BONE_SIZE;
                    let mut t = BoneTrack::default();
                    if let Some((times, at)) = keys(o + 16, seq, 12) {
                        t.translation = times
                            .iter()
                            .enumerate()
                            .map(|(i, &ms)| (ms, vec3(at + i * 12)))
                            .collect();
                    }
                    if let Some((times, at)) = keys(o + 36, seq, 8) {
                        t.rotation = times
                            .iter()
                            .enumerate()
                            .map(|(i, &ms)| {
                                let q =
                                    [0, 2, 4, 6].map(|k| r.u16(at + i * 8 + k).unwrap_or(0) as i16);
                                (ms, crate::pose::comp_quat(q))
                            })
                            .collect();
                    }
                    if let Some((times, at)) = keys(o + 56, seq, 12) {
                        t.scale = times
                            .iter()
                            .enumerate()
                            .map(|(i, &ms)| (ms, vec3(at + i * 12)))
                            .collect();
                    }
                    t
                })
                .collect();
            Some(Clip {
                anim_id: id,
                duration_ms,
                bones,
            })
        })
        .collect()
}

pub fn parse_skin(bytes: &[u8]) -> Result<Skin, M2Error> {
    let r = Reader(bytes);
    if bytes.get(..4) != Some(b"SKIN") {
        return Err(M2Error::SkinMagic);
    }
    let (ns, os) = r.array(28, 48, "submeshes")?;
    let submeshes = (0..ns)
        .map(|i| {
            let o = os + i * 48;
            // triangle_start is a u16 that wraps on big models; level (+2) carries the high part
            let level = r.u16(o + 2)? as u32;
            Ok(Submesh {
                id: r.u16(o)?,
                triangle_start: r.u16(o + 8)? as u32 + (level << 16),
                triangle_count: r.u16(o + 10)? as u32,
            })
        })
        .collect::<Result<_, M2Error>>()?;
    let (nb, ob) = r.array(36, 24, "batches")?;
    let batches = (0..nb)
        .map(|i| {
            let o = ob + i * 24;
            Ok(Batch {
                submesh: r.u16(o + 4)?,
                texture_combo: r.u16(o + 16)?,
                layer: r.u16(o + 12)?,
            })
        })
        .collect::<Result<_, M2Error>>()?;
    Ok(Skin {
        indices: r.u16s(4, "skin indices")?,
        triangles: r.u16s(12, "triangles")?,
        submeshes,
        batches,
    })
}

/// Default geosets of a naked character: the body (0), hairstyle `hair` in group 0, and variant 1 of every other
/// group (bare hands, feet, no cape ...). The full dressing rules replace this per equipped item.
pub fn default_geoset(id: u16, hair: u16) -> bool {
    match id / 100 {
        0 => id == 0 || id == hair,
        _ => id % 100 == 1,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn put(b: &mut Vec<u8>, o: usize, v: &[u8]) {
        if b.len() < o + v.len() {
            b.resize(o + v.len(), 0);
        }
        b[o..o + v.len()].copy_from_slice(v);
    }

    #[test]
    fn parses_a_minimal_model_and_skin() {
        let mut m = b"MD20".to_vec();
        put(&mut m, 4, &264u32.to_le_bytes());
        put(
            &mut m,
            V264_VERTICES,
            &[1u32.to_le_bytes(), 0x100u32.to_le_bytes()].concat(),
        );
        put(
            &mut m,
            V264_TEXTURES,
            &[1u32.to_le_bytes(), 0x200u32.to_le_bytes()].concat(),
        );
        put(
            &mut m,
            V264_TEXTURE_LOOKUP,
            &[1u32.to_le_bytes(), 0x300u32.to_le_bytes()].concat(),
        );
        let vert: Vec<u8> = [1.0f32, 2.0, 3.0]
            .iter()
            .flat_map(|f| f.to_le_bytes())
            .collect();
        put(&mut m, 0x100, &vert);
        put(
            &mut m,
            0x100 + 32,
            &[0.25f32.to_le_bytes(), 0.75f32.to_le_bytes()].concat(),
        );
        put(
            &mut m,
            0x200,
            &[
                1u32.to_le_bytes(),
                0u32.to_le_bytes(),
                5u32.to_le_bytes(),
                0x280u32.to_le_bytes(),
            ]
            .concat(),
        );
        put(&mut m, 0x280, b"Body\0");
        put(&mut m, 0x300, &0u16.to_le_bytes());
        let model = parse_model(&m).unwrap();
        assert_eq!(model.vertices[0].pos, [1.0, 2.0, 3.0]);
        assert_eq!(model.vertices[0].uv, [0.25, 0.75]);
        assert_eq!(
            model.textures,
            [Texture {
                kind: 1,
                file: "Body".into()
            }]
        );
        assert_eq!(model.texture_lookup, [0]);

        let mut s = b"SKIN".to_vec();
        put(
            &mut s,
            4,
            &[1u32.to_le_bytes(), 0x100u32.to_le_bytes()].concat(),
        );
        put(
            &mut s,
            12,
            &[3u32.to_le_bytes(), 0x110u32.to_le_bytes()].concat(),
        );
        put(
            &mut s,
            28,
            &[1u32.to_le_bytes(), 0x120u32.to_le_bytes()].concat(),
        );
        put(
            &mut s,
            36,
            &[1u32.to_le_bytes(), 0x160u32.to_le_bytes()].concat(),
        );
        put(&mut s, 0x100, &0u16.to_le_bytes());
        put(&mut s, 0x110, &[0u8, 0, 0, 0, 0, 0]);
        put(
            &mut s,
            0x120,
            &[
                &401u16.to_le_bytes()[..],
                &[0, 0, 0, 0, 0, 0],
                &0u16.to_le_bytes(),
                &1u16.to_le_bytes(),
            ]
            .concat(),
        );
        put(&mut s, 0x160, &[0u8; 24]);
        put(&mut s, 0x177, &[0]);
        let skin = parse_skin(&s).unwrap();
        assert_eq!(
            skin.submeshes[0],
            Submesh {
                id: 401,
                triangle_start: 0,
                triangle_count: 1
            }
        );
        assert_eq!(skin.batches.len(), 1);
        assert_eq!(skin.triangles.len(), 3);
    }

    #[test]
    fn refuses_other_versions_and_bad_offsets() {
        let mut m = b"MD20".to_vec();
        put(&mut m, 4, &256u32.to_le_bytes());
        assert_eq!(parse_model(&m).err(), Some(M2Error::Version(256)));
        let mut m = b"MD20".to_vec();
        put(&mut m, 4, &264u32.to_le_bytes());
        put(
            &mut m,
            V264_VERTICES,
            &[1000u32.to_le_bytes(), 0x10u32.to_le_bytes()].concat(),
        );
        put(&mut m, V264_TEXTURE_LOOKUP + 8, &[0u8; 8]);
        assert_eq!(parse_model(&m).err(), Some(M2Error::Range("vertices")));
    }

    #[test]
    fn naked_geosets() {
        assert!(default_geoset(0, 5));
        assert!(default_geoset(5, 5));
        assert!(!default_geoset(4, 5));
        assert!(default_geoset(401, 5));
        assert!(!default_geoset(402, 5));
    }
}
