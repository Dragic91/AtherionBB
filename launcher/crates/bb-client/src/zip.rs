//! Minimal ZIP (store only, no ZIP64): enough for our own diagnostics and WTF archives without
//! another dependency. Entries and archive at most 4 GiB, names are relative `/` paths.

use crate::error::{ClientError, Result};

fn crc_table() -> [u32; 256] {
    let mut t = [0u32; 256];
    for (i, e) in t.iter_mut().enumerate() {
        let mut c = i as u32;
        for _ in 0..8 {
            c = if c & 1 != 0 {
                0xEDB8_8320 ^ (c >> 1)
            } else {
                c >> 1
            };
        }
        *e = c;
    }
    t
}

pub fn crc32(data: &[u8]) -> u32 {
    let t = crc_table();
    let mut c = 0xFFFF_FFFFu32;
    for &b in data {
        c = t[((c ^ b as u32) & 0xff) as usize] ^ (c >> 8);
    }
    c ^ 0xFFFF_FFFF
}

pub struct ZipWriter {
    buf: Vec<u8>,
    central: Vec<u8>,
    count: u16,
}

impl Default for ZipWriter {
    fn default() -> Self {
        Self::new()
    }
}

impl ZipWriter {
    pub fn new() -> Self {
        Self {
            buf: vec![],
            central: vec![],
            count: 0,
        }
    }

    pub fn add(&mut self, name: &str, data: &[u8]) -> Result<()> {
        if name.is_empty()
            || name.starts_with('/')
            || name.contains('\\')
            || name
                .split('/')
                .any(|s| s.is_empty() || s == "." || s == "..")
            || name.len() > 1024
        {
            return Err(ClientError::new(
                "bad_archive",
                format!("bad entry name {name:?}"),
            ));
        }
        if data.len() > u32::MAX as usize
            || self.buf.len() + data.len() > u32::MAX as usize
            || self.count == u16::MAX
        {
            return Err(ClientError::new("too_large", "archive too large"));
        }
        let crc = crc32(data);
        let off = self.buf.len() as u32;
        let n = name.as_bytes();
        // fixed DOS time 2026-01-01 00:00 (reproducible archives)
        let (dt, dd) = (0u16, (46u16 << 9) | (1 << 5) | 1);
        self.buf.extend_from_slice(&0x0403_4b50u32.to_le_bytes());
        for v in [20u16, 0x0800, 0, dt, dd] {
            self.buf.extend_from_slice(&v.to_le_bytes());
        }
        for v in [crc, data.len() as u32, data.len() as u32] {
            self.buf.extend_from_slice(&v.to_le_bytes());
        }
        self.buf.extend_from_slice(&(n.len() as u16).to_le_bytes());
        self.buf.extend_from_slice(&0u16.to_le_bytes());
        self.buf.extend_from_slice(n);
        self.buf.extend_from_slice(data);
        let c = &mut self.central;
        c.extend_from_slice(&0x0201_4b50u32.to_le_bytes());
        for v in [20u16, 20, 0x0800, 0, dt, dd] {
            c.extend_from_slice(&v.to_le_bytes());
        }
        for v in [crc, data.len() as u32, data.len() as u32] {
            c.extend_from_slice(&v.to_le_bytes());
        }
        for v in [n.len() as u16, 0, 0, 0, 0] {
            c.extend_from_slice(&v.to_le_bytes());
        }
        c.extend_from_slice(&0u32.to_le_bytes());
        c.extend_from_slice(&off.to_le_bytes());
        c.extend_from_slice(n);
        self.count += 1;
        Ok(())
    }

    pub fn finish(mut self) -> Vec<u8> {
        let cd_off = self.buf.len() as u32;
        let cd_len = self.central.len() as u32;
        let central = std::mem::take(&mut self.central);
        self.buf.extend_from_slice(&central);
        self.buf.extend_from_slice(&0x0605_4b50u32.to_le_bytes());
        for v in [0u16, 0, self.count, self.count] {
            self.buf.extend_from_slice(&v.to_le_bytes());
        }
        self.buf.extend_from_slice(&cd_len.to_le_bytes());
        self.buf.extend_from_slice(&cd_off.to_le_bytes());
        self.buf.extend_from_slice(&0u16.to_le_bytes());
        self.buf
    }
}

fn bad(m: &str) -> ClientError {
    ClientError::new("bad_archive", m.to_string())
}

fn u16_at(b: &[u8], o: usize) -> Result<u16> {
    b.get(o..o + 2)
        .map(|s| u16::from_le_bytes([s[0], s[1]]))
        .ok_or_else(|| bad("truncated"))
}

fn u32_at(b: &[u8], o: usize) -> Result<u32> {
    b.get(o..o + 4)
        .map(|s| u32::from_le_bytes([s[0], s[1], s[2], s[3]]))
        .ok_or_else(|| bad("truncated"))
}

/// Read every entry of a store-only archive (CRC checked). Other methods are refused.
pub fn read_all(b: &[u8]) -> Result<Vec<(String, Vec<u8>)>> {
    if b.len() < 22 {
        return Err(bad("too short"));
    }
    let eocd = (0..=b.len() - 22)
        .rev()
        .find(|&i| u32_at(b, i).ok() == Some(0x0605_4b50))
        .ok_or_else(|| bad("no end of central directory"))?;
    let count = u16_at(b, eocd + 10)? as usize;
    let mut p = u32_at(b, eocd + 16)? as usize;
    let mut out = vec![];
    for _ in 0..count {
        if u32_at(b, p)? != 0x0201_4b50 {
            return Err(bad("bad central directory"));
        }
        let method = u16_at(b, p + 10)?;
        let crc = u32_at(b, p + 16)?;
        let csize = u32_at(b, p + 20)? as usize;
        let usize_ = u32_at(b, p + 24)? as usize;
        let nlen = u16_at(b, p + 28)? as usize;
        let elen = u16_at(b, p + 30)? as usize;
        let clen = u16_at(b, p + 32)? as usize;
        let off = u32_at(b, p + 42)? as usize;
        let raw = b
            .get(p + 46..p + 46 + nlen)
            .ok_or_else(|| bad("truncated"))?;
        let name = String::from_utf8(raw.to_vec()).map_err(|_| bad("name not UTF-8"))?;
        p += 46 + nlen + elen + clen;
        if name.ends_with('/') {
            continue;
        }
        if method != 0 || csize != usize_ {
            return Err(bad("only stored (uncompressed) entries are supported"));
        }
        if u32_at(b, off)? != 0x0403_4b50 {
            return Err(bad("bad local header"));
        }
        let start = off + 30 + u16_at(b, off + 26)? as usize + u16_at(b, off + 28)? as usize;
        let data = b
            .get(start..start + csize)
            .ok_or_else(|| bad("truncated data"))?
            .to_vec();
        if crc32(&data) != crc {
            return Err(bad("CRC mismatch"));
        }
        out.push((name, data));
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn crc_known_value() {
        assert_eq!(crc32(b"123456789"), 0xCBF4_3926);
    }

    #[test]
    fn round_trip_and_corruption() {
        let mut w = ZipWriter::new();
        w.add("a.txt", b"hello").unwrap();
        w.add("dir/b.bin", &[0u8, 1, 2, 255]).unwrap();
        w.add("empty", b"").unwrap();
        assert!(w.add("../x", b"").is_err());
        let z = w.finish();
        let r = read_all(&z).unwrap();
        assert_eq!(r.len(), 3);
        assert_eq!(r[0], ("a.txt".to_string(), b"hello".to_vec()));
        assert_eq!(r[1].1, vec![0u8, 1, 2, 255]);
        let mut corrupt = z.clone();
        let i = corrupt.windows(5).position(|w| w == b"hello").unwrap();
        corrupt[i] = b'j';
        assert!(read_all(&corrupt).is_err());
    }

    #[cfg(windows)]
    #[test]
    fn windows_tar_reads_it() {
        let t = tempfile::tempdir().unwrap();
        let mut w = ZipWriter::new();
        w.add("x/y.txt", b"from bb-client").unwrap();
        let zp = t.path().join("t.zip");
        std::fs::write(&zp, w.finish()).unwrap();
        let out = t.path().join("out");
        std::fs::create_dir_all(&out).unwrap();
        let st = std::process::Command::new("tar")
            .arg("-xf")
            .arg(&zp)
            .arg("-C")
            .arg(&out)
            .status()
            .unwrap();
        assert!(st.success());
        assert_eq!(
            std::fs::read(out.join("x").join("y.txt")).unwrap(),
            b"from bb-client"
        );
    }
}
