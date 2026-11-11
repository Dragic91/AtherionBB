//! Minimal BLP2 decoder (the client's texture format) for the launcher's client-art cache (D-032).
//! Decodes mip level 0 of BLP2 palette (encoding 1, alpha depth 0/1/4/8), DXT1/DXT3/DXT5 (encoding 2)
//! and raw BGRA (encoding 3) into RGBA8. BLP1 (JPEG) is not used by the art list and is refused.

/// Decoded image: `rgba.len() == width * height * 4`.
#[derive(Debug, Clone, PartialEq)]
pub struct Rgba {
    pub width: u32,
    pub height: u32,
    pub rgba: Vec<u8>,
}

fn u32le(b: &[u8], at: usize) -> Result<u32, String> {
    b.get(at..at + 4)
        .map(|s| u32::from_le_bytes([s[0], s[1], s[2], s[3]]))
        .ok_or_else(|| "BLP header truncated".to_string())
}

pub fn decode(b: &[u8]) -> Result<Rgba, String> {
    match b.get(..4) {
        Some(b"BLP2") => {}
        Some(b"BLP1") => return Err("BLP1 (JPEG/palette) is not supported".into()),
        _ => return Err("not a BLP file".into()),
    }
    if b.len() < 148 {
        return Err("BLP header truncated".into());
    }
    let encoding = b[8];
    let alpha_depth = b[9];
    let alpha_type = b[10];
    let width = u32le(b, 12)?;
    let height = u32le(b, 16)?;
    if width == 0 || height == 0 || width > 8192 || height > 8192 {
        return Err(format!("BLP size {width}x{height} out of range"));
    }
    let off = u32le(b, 20)? as usize;
    let size = u32le(b, 84)? as usize;
    let data = b
        .get(off..off.checked_add(size).ok_or("BLP offset overflow")?)
        .ok_or("BLP mip 0 outside the file")?;
    let (w, h) = (width as usize, height as usize);
    let mut out = vec![0u8; w * h * 4];
    match encoding {
        1 => {
            let pal = b.get(148..148 + 1024).ok_or("BLP palette truncated")?;
            let n = w * h;
            let idx = data.get(..n).ok_or("BLP palette indices truncated")?;
            let alpha = &data[n..];
            for i in 0..n {
                let p = idx[i] as usize * 4;
                out[i * 4] = pal[p + 2];
                out[i * 4 + 1] = pal[p + 1];
                out[i * 4 + 2] = pal[p];
                out[i * 4 + 3] = match alpha_depth {
                    0 => 255,
                    1 => {
                        let byte = *alpha.get(i / 8).ok_or("BLP alpha truncated")?;
                        if (byte >> (i % 8)) & 1 == 1 { 255 } else { 0 }
                    }
                    4 => {
                        let byte = *alpha.get(i / 2).ok_or("BLP alpha truncated")?;
                        let nib = if i % 2 == 0 { byte & 0x0f } else { byte >> 4 };
                        nib * 17
                    }
                    8 => *alpha.get(i).ok_or("BLP alpha truncated")?,
                    d => return Err(format!("BLP alpha depth {d} not supported")),
                };
            }
        }
        2 => {
            // alpha_type 0 = DXT1, 1 = DXT3, 7 = DXT5 (alpha depth 0/1 with type 0 = DXT1)
            let kind = match (alpha_type, alpha_depth) {
                (0, _) => Dxt::D1,
                (1, _) => Dxt::D3,
                (7, _) => Dxt::D5,
                (t, d) => return Err(format!("BLP DXT alpha type {t} (depth {d}) not supported")),
            };
            decode_dxt(data, w, h, kind, alpha_depth > 0, &mut out)?;
        }
        3 => {
            let n = w * h * 4;
            let px = data.get(..n).ok_or("BLP raw data truncated")?;
            for i in 0..w * h {
                out[i * 4] = px[i * 4 + 2];
                out[i * 4 + 1] = px[i * 4 + 1];
                out[i * 4 + 2] = px[i * 4];
                out[i * 4 + 3] = px[i * 4 + 3];
            }
        }
        e => return Err(format!("BLP encoding {e} not supported")),
    }
    Ok(Rgba {
        width,
        height,
        rgba: out,
    })
}

#[derive(Clone, Copy, PartialEq)]
enum Dxt {
    D1,
    D3,
    D5,
}

fn rgb565(c: u16) -> [u8; 3] {
    let r = ((c >> 11) & 31) as u32;
    let g = ((c >> 5) & 63) as u32;
    let b = (c & 31) as u32;
    [
        ((r * 527 + 23) >> 6) as u8,
        ((g * 259 + 33) >> 6) as u8,
        ((b * 527 + 23) >> 6) as u8,
    ]
}

fn decode_dxt(
    data: &[u8],
    w: usize,
    h: usize,
    kind: Dxt,
    dxt1_alpha: bool,
    out: &mut [u8],
) -> Result<(), String> {
    let block = if kind == Dxt::D1 { 8 } else { 16 };
    let bw = w.div_ceil(4);
    let bh = h.div_ceil(4);
    if data.len() < bw * bh * block {
        return Err("BLP DXT data truncated".into());
    }
    for by in 0..bh {
        for bx in 0..bw {
            let blk = &data[(by * bw + bx) * block..][..block];
            let (abytes, cbytes) = if kind == Dxt::D1 {
                (&blk[..0], &blk[..8])
            } else {
                (&blk[..8], &blk[8..16])
            };
            let c0 = u16::from_le_bytes([cbytes[0], cbytes[1]]);
            let c1 = u16::from_le_bytes([cbytes[2], cbytes[3]]);
            let (p0, p1) = (rgb565(c0), rgb565(c1));
            let mut pal = [[0u8; 4]; 4];
            pal[0] = [p0[0], p0[1], p0[2], 255];
            pal[1] = [p1[0], p1[1], p1[2], 255];
            if c0 > c1 || kind != Dxt::D1 {
                for k in 0..3 {
                    pal[2][k] = ((2 * p0[k] as u32 + p1[k] as u32) / 3) as u8;
                    pal[3][k] = ((p0[k] as u32 + 2 * p1[k] as u32) / 3) as u8;
                }
                pal[2][3] = 255;
                pal[3][3] = 255;
            } else {
                for k in 0..3 {
                    pal[2][k] = ((p0[k] as u32 + p1[k] as u32) / 2) as u8;
                }
                pal[2][3] = 255;
                pal[3] = [0, 0, 0, if dxt1_alpha { 0 } else { 255 }];
            }
            let bits = u32::from_le_bytes([cbytes[4], cbytes[5], cbytes[6], cbytes[7]]);
            // DXT5 alpha palette
            let mut a5 = [0u8; 8];
            let mut a5bits = 0u64;
            if kind == Dxt::D5 {
                let (a0, a1) = (abytes[0] as u32, abytes[1] as u32);
                a5[0] = a0 as u8;
                a5[1] = a1 as u8;
                if a0 > a1 {
                    for i in 1..7 {
                        a5[i + 1] = (((7 - i as u32) * a0 + i as u32 * a1) / 7) as u8;
                    }
                } else {
                    for i in 1..5 {
                        a5[i + 1] = (((5 - i as u32) * a0 + i as u32 * a1) / 5) as u8;
                    }
                    a5[6] = 0;
                    a5[7] = 255;
                }
                for (i, b) in abytes[2..8].iter().enumerate() {
                    a5bits |= (*b as u64) << (8 * i);
                }
            }
            for py in 0..4 {
                for px in 0..4 {
                    let (x, y) = (bx * 4 + px, by * 4 + py);
                    if x >= w || y >= h {
                        continue;
                    }
                    let i = py * 4 + px;
                    let mut c = pal[((bits >> (2 * i)) & 3) as usize];
                    match kind {
                        Dxt::D3 => {
                            let nib = (abytes[i / 2] >> ((i % 2) * 4)) & 0x0f;
                            c[3] = nib * 17;
                        }
                        Dxt::D5 => c[3] = a5[((a5bits >> (3 * i)) & 7) as usize],
                        Dxt::D1 => {}
                    }
                    out[(y * w + x) * 4..][..4].copy_from_slice(&c);
                }
            }
        }
    }
    Ok(())
}

impl Rgba {
    /// true when every pixel is opaque (the image is then written as RGB).
    pub fn opaque(&self) -> bool {
        self.rgba.as_chunks::<4>().0.iter().all(|p| p[3] == 255)
    }

    /// Crop to `[x0, y0, x1)` x `[y0, y1)` (clamped).
    pub fn crop(&self, x0: u32, y0: u32, x1: u32, y1: u32) -> Rgba {
        let (x1, y1) = (x1.min(self.width), y1.min(self.height));
        let (x0, y0) = (x0.min(x1), y0.min(y1));
        let (nw, nh) = ((x1 - x0) as usize, (y1 - y0) as usize);
        let mut out = Vec::with_capacity(nw * nh * 4);
        for y in y0 as usize..y1 as usize {
            let row = (y * self.width as usize + x0 as usize) * 4;
            out.extend_from_slice(&self.rgba[row..row + nw * 4]);
        }
        Rgba {
            width: nw as u32,
            height: nh as u32,
            rgba: out,
        }
    }

    /// Bounding box of pixels with alpha > 8 (`trim` in the art list), or None if all transparent.
    pub fn opaque_bbox(&self) -> Option<(u32, u32, u32, u32)> {
        let (w, h) = (self.width as usize, self.height as usize);
        let (mut x0, mut y0, mut x1, mut y1) = (w, h, 0usize, 0usize);
        for y in 0..h {
            for x in 0..w {
                if self.rgba[(y * w + x) * 4 + 3] > 8 {
                    x0 = x0.min(x);
                    y0 = y0.min(y);
                    x1 = x1.max(x + 1);
                    y1 = y1.max(y + 1);
                }
            }
        }
        (x1 > x0).then_some((x0 as u32, y0 as u32, x1 as u32, y1 as u32))
    }

    /// Area-average downscale to width `nw` (keeps the aspect ratio; never upscales).
    pub fn downscale(&self, nw: u32) -> Rgba {
        if nw >= self.width {
            return self.clone();
        }
        let nh = ((self.height as u64 * nw as u64 + self.width as u64 / 2) / self.width as u64)
            .max(1) as u32;
        let (sw, sh) = (
            self.width as f64 / nw as f64,
            self.height as f64 / nh as f64,
        );
        let mut out = vec![0u8; (nw * nh * 4) as usize];
        for oy in 0..nh as usize {
            let ys = (oy as f64 * sh) as usize;
            let ye = (((oy + 1) as f64 * sh).ceil() as usize)
                .min(self.height as usize)
                .max(ys + 1);
            for ox in 0..nw as usize {
                let xs = (ox as f64 * sw) as usize;
                let xe = (((ox + 1) as f64 * sw).ceil() as usize)
                    .min(self.width as usize)
                    .max(xs + 1);
                let mut acc = [0u64; 4];
                for y in ys..ye {
                    for x in xs..xe {
                        let p = &self.rgba[(y * self.width as usize + x) * 4..][..4];
                        for k in 0..4 {
                            acc[k] += p[k] as u64;
                        }
                    }
                }
                let n = ((ye - ys) * (xe - xs)) as u64;
                for k in 0..4 {
                    out[(oy * nw as usize + ox) * 4 + k] = ((acc[k] + n / 2) / n) as u8;
                }
            }
        }
        Rgba {
            width: nw,
            height: nh,
            rgba: out,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn header(enc: u8, adepth: u8, atype: u8, w: u32, h: u32, data_len: u32) -> Vec<u8> {
        let mut b = vec![0u8; 148 + 1024];
        b[..4].copy_from_slice(b"BLP2");
        b[4..8].copy_from_slice(&1u32.to_le_bytes());
        b[8] = enc;
        b[9] = adepth;
        b[10] = atype;
        b[12..16].copy_from_slice(&w.to_le_bytes());
        b[16..20].copy_from_slice(&h.to_le_bytes());
        b[20..24].copy_from_slice(&(148u32 + 1024).to_le_bytes());
        b[84..88].copy_from_slice(&data_len.to_le_bytes());
        b
    }

    #[test]
    fn dxt1_solid_block() {
        // one 4x4 block, c0 = pure red (0xF800), c1 = black, all indices 0
        let mut b = header(2, 0, 0, 4, 4, 8);
        b.extend_from_slice(&[0x00, 0xF8, 0, 0, 0, 0, 0, 0]);
        let img = decode(&b).unwrap();
        assert_eq!((img.width, img.height), (4, 4));
        assert!(
            img.rgba
                .as_chunks::<4>()
                .0
                .iter()
                .all(|p| *p == [255, 0, 0, 255])
        );
        assert!(img.opaque());
    }

    #[test]
    fn dxt5_alpha_and_raw_and_palette() {
        // DXT5: alpha0 = 0, alpha1 = 0 → all alpha 0; colour white
        let mut b = header(2, 8, 7, 4, 4, 16);
        b.extend_from_slice(&[0, 0, 0, 0, 0, 0, 0, 0, 0xFF, 0xFF, 0, 0, 0, 0, 0, 0]);
        let img = decode(&b).unwrap();
        assert!(
            img.rgba
                .as_chunks::<4>()
                .0
                .iter()
                .all(|p| *p == [255, 255, 255, 0])
        );
        assert!(!img.opaque());
        assert_eq!(img.opaque_bbox(), None);
        // raw BGRA 1x1
        let mut r = header(3, 8, 8, 1, 1, 4);
        r.extend_from_slice(&[1, 2, 3, 4]);
        assert_eq!(decode(&r).unwrap().rgba, vec![3, 2, 1, 4]);
        // palette 2x1, alpha depth 8
        let mut p = header(1, 8, 8, 2, 1, 4);
        p[148..152].copy_from_slice(&[10, 20, 30, 0]); // BGRA entry 0
        p.extend_from_slice(&[0, 0, 200, 100]);
        assert_eq!(
            decode(&p).unwrap().rgba,
            vec![30, 20, 10, 200, 30, 20, 10, 100]
        );
    }

    #[test]
    fn refuses_bad_input() {
        assert!(decode(b"nope").is_err());
        assert!(decode(b"BLP1aaaa").unwrap_err().contains("BLP1"));
        let b = header(2, 0, 0, 64, 64, 8); // claims 64x64 but has no data
        assert!(decode(&b).is_err());
    }

    #[test]
    fn crop_trim_downscale() {
        let img = Rgba {
            width: 4,
            height: 2,
            rgba: (0..32)
                .map(|i| if i % 4 == 3 { 255 } else { i as u8 })
                .collect(),
        };
        let c = img.crop(1, 0, 3, 2);
        assert_eq!((c.width, c.height), (2, 2));
        assert_eq!(&c.rgba[..4], &img.rgba[4..8]);
        assert_eq!(img.opaque_bbox(), Some((0, 0, 4, 2)));
        let d = img.downscale(2);
        assert_eq!((d.width, d.height), (2, 1));
        assert_eq!(img.downscale(8), img);
    }
}
