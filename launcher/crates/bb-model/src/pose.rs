//! A posed skeleton: the bones' transforms at one moment of one animation sequence (embedded sequences only:
//! flag 0x20, like Stand), CPU skinning of the vertices, and attachment transforms. All in WoW model space.

pub type Mat4 = [[f32; 4]; 4];

pub const IDENTITY: Mat4 = [
    [1.0, 0.0, 0.0, 0.0],
    [0.0, 1.0, 0.0, 0.0],
    [0.0, 0.0, 1.0, 0.0],
    [0.0, 0.0, 0.0, 1.0],
];

pub fn mul(a: &Mat4, b: &Mat4) -> Mat4 {
    let mut m = [[0.0; 4]; 4];
    for (r, row) in m.iter_mut().enumerate() {
        for (c, cell) in row.iter_mut().enumerate() {
            *cell = (0..4).map(|k| a[r][k] * b[k][c]).sum();
        }
    }
    m
}

pub fn translate(t: [f32; 3]) -> Mat4 {
    let mut m = IDENTITY;
    m[0][3] = t[0];
    m[1][3] = t[1];
    m[2][3] = t[2];
    m
}

fn scale(s: [f32; 3]) -> Mat4 {
    let mut m = IDENTITY;
    m[0][0] = s[0];
    m[1][1] = s[1];
    m[2][2] = s[2];
    m
}

/// Rotation matrix of a unit quaternion (x, y, z, w).
fn rotate(q: [f32; 4]) -> Mat4 {
    let [x, y, z, w] = q;
    [
        [
            1.0 - 2.0 * (y * y + z * z),
            2.0 * (x * y - z * w),
            2.0 * (x * z + y * w),
            0.0,
        ],
        [
            2.0 * (x * y + z * w),
            1.0 - 2.0 * (x * x + z * z),
            2.0 * (y * z - x * w),
            0.0,
        ],
        [
            2.0 * (x * z - y * w),
            2.0 * (y * z + x * w),
            1.0 - 2.0 * (x * x + y * y),
            0.0,
        ],
        [0.0, 0.0, 0.0, 1.0],
    ]
}

pub fn point(m: &Mat4, p: [f32; 3]) -> [f32; 3] {
    [0, 1, 2].map(|r| m[r][0] * p[0] + m[r][1] * p[1] + m[r][2] * p[2] + m[r][3])
}

pub fn direction(m: &Mat4, v: [f32; 3]) -> [f32; 3] {
    let d = [0, 1, 2].map(|r| m[r][0] * v[0] + m[r][1] * v[1] + m[r][2] * v[2]);
    let len = (d[0] * d[0] + d[1] * d[1] + d[2] * d[2]).sqrt().max(1e-6);
    d.map(|c| c / len)
}

/// M2CompQuat: four i16, mapped the way the client does ((v < 0 ? v + 32768 : v - 32767) / 32767), normalised.
pub fn comp_quat(v: [i16; 4]) -> [f32; 4] {
    let q = v.map(|c| {
        if c < 0 {
            (c as i32 + 32768) as f32 / 32767.0
        } else {
            (c as i32 - 32767) as f32 / 32767.0
        }
    });
    let len = q.iter().map(|c| c * c).sum::<f32>().sqrt();
    if len < 1e-6 {
        [0.0, 0.0, 0.0, 1.0]
    } else {
        q.map(|c| c / len)
    }
}

/// One bone's local animation values at the posed moment.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct BoneKey {
    pub parent: i16,
    pub pivot: [f32; 3],
    pub translation: [f32; 3],
    pub rotation: [f32; 4],
    pub scale: [f32; 3],
}

impl Default for BoneKey {
    fn default() -> Self {
        BoneKey {
            parent: -1,
            pivot: [0.0; 3],
            translation: [0.0; 3],
            rotation: [0.0, 0.0, 0.0, 1.0],
            scale: [1.0; 3],
        }
    }
}

/// Global bone matrices: parent * T(pivot) * T(translation) * R(rotation) * S(scale) * T(-pivot).
pub fn globals(bones: &[BoneKey]) -> Vec<Mat4> {
    let mut out: Vec<Option<Mat4>> = vec![None; bones.len()];
    fn resolve(i: usize, bones: &[BoneKey], out: &mut Vec<Option<Mat4>>, depth: usize) -> Mat4 {
        if let Some(m) = out[i] {
            return m;
        }
        let b = &bones[i];
        let local = mul(
            &mul(
                &mul(&translate(b.pivot), &translate(b.translation)),
                &mul(&rotate(b.rotation), &scale(b.scale)),
            ),
            &translate(b.pivot.map(|v| -v)),
        );
        let parent = b.parent;
        let m = if parent >= 0
            && (parent as usize) < bones.len()
            && parent as usize != i
            && depth < 256
        {
            mul(&resolve(parent as usize, bones, out, depth + 1), &local)
        } else {
            local
        };
        out[i] = Some(m);
        m
    }
    (0..bones.len())
        .map(|i| resolve(i, bones, &mut out, 0))
        .collect()
}

/// Linear-blend skinning of one vertex.
pub fn skin(
    globals: &[Mat4],
    pos: [f32; 3],
    normal: [f32; 3],
    bones: [u8; 4],
    weights: [u8; 4],
) -> ([f32; 3], [f32; 3]) {
    let (mut p, mut n, mut total) = ([0.0f32; 3], [0.0f32; 3], 0.0f32);
    for k in 0..4 {
        let w = weights[k] as f32 / 255.0;
        if w <= 0.0 {
            continue;
        }
        let Some(m) = globals.get(bones[k] as usize) else {
            continue;
        };
        let (pp, nn) = (point(m, pos), direction(m, normal));
        for c in 0..3 {
            p[c] += pp[c] * w;
            n[c] += nn[c] * w;
        }
        total += w;
    }
    if total <= 0.0 {
        return (pos, normal);
    }
    let len = (n[0] * n[0] + n[1] * n[1] + n[2] * n[2]).sqrt().max(1e-6);
    (p.map(|c| c / total), n.map(|c| c / len))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn close(a: [f32; 3], b: [f32; 3]) -> bool {
        a.iter().zip(b).all(|(x, y)| (x - y).abs() < 1e-4)
    }

    #[test]
    fn quaternions_decode_like_the_client() {
        assert_eq!(
            comp_quat([32767, 32767, 32767, -1]),
            [0.0, 0.0, 0.0, 1.0],
            "identity"
        );
        let q = comp_quat([0, 32767, 32767, 32767]);
        assert!((q[0] + 1.0).abs() < 1e-6 && q[1..].iter().all(|c| c.abs() < 1e-6));
    }

    #[test]
    fn child_bones_rotate_around_their_pivot_under_their_parent() {
        let quarter_z = [
            0.0,
            0.0,
            (std::f32::consts::FRAC_PI_4).sin(),
            (std::f32::consts::FRAC_PI_4).cos(),
        ];
        let bones = [
            BoneKey {
                translation: [0.0, 0.0, 1.0],
                ..Default::default()
            },
            BoneKey {
                parent: 0,
                pivot: [1.0, 0.0, 0.0],
                rotation: quarter_z,
                ..Default::default()
            },
        ];
        let g = globals(&bones);
        assert!(
            close(point(&g[0], [0.0; 3]), [0.0, 0.0, 1.0]),
            "root moved up"
        );
        assert!(
            close(point(&g[1], [1.0, 0.0, 0.0]), [1.0, 0.0, 1.0]),
            "the pivot stays put (then lifted by the parent)"
        );
        assert!(
            close(point(&g[1], [2.0, 0.0, 0.0]), [1.0, 1.0, 1.0]),
            "a point beyond the pivot turns 90 degrees about z"
        );
    }

    #[test]
    fn skinning_blends_by_weight() {
        let g = vec![IDENTITY, translate([0.0, 0.0, 2.0])];
        let (p, _) = skin(
            &g,
            [1.0, 0.0, 0.0],
            [0.0, 0.0, 1.0],
            [0, 1, 0, 0],
            [128, 127, 0, 0],
        );
        assert!((p[2] - 2.0 * 127.0 / 255.0).abs() < 1e-3);
        let (p, n) = skin(&g, [1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0; 4], [0; 4]);
        assert_eq!(
            (p, n),
            ([1.0, 0.0, 0.0], [0.0, 0.0, 1.0]),
            "unweighted vertices stay"
        );
    }
}
