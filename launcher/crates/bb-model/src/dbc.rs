//! WDBC (3.3.5a client tables): a 20-byte header, fixed-size records of 4-byte fields, then a string block.

#[derive(Debug, thiserror::Error, PartialEq)]
pub enum DbcError {
    #[error("not a WDBC table")]
    Magic,
    #[error("table truncated: header says {need} bytes, file has {have}")]
    Truncated { need: usize, have: usize },
    #[error("record size {record_size} does not hold {fields} fields of 4 bytes")]
    Layout { fields: u32, record_size: u32 },
}

pub struct Dbc {
    bytes: Vec<u8>,
    records: usize,
    fields: usize,
    record_size: usize,
}

const HEADER: usize = 20;

impl Dbc {
    pub fn parse(bytes: Vec<u8>) -> Result<Self, DbcError> {
        if bytes.len() < HEADER || &bytes[..4] != b"WDBC" {
            return Err(DbcError::Magic);
        }
        let u = |o: usize| u32::from_le_bytes(bytes[o..o + 4].try_into().unwrap());
        let (records, fields, record_size, strings) = (u(4), u(8), u(12), u(16));
        // Ascension tables with byte-packed fields (CharacterAdvancement: 179 fields in 692-byte records) report
        // fewer fields than 4-byte words; a record still has to hold whole words.
        if record_size == 0 || record_size % 4 != 0 {
            return Err(DbcError::Layout {
                fields,
                record_size,
            });
        }
        let need = HEADER + records as usize * record_size as usize + strings as usize;
        if bytes.len() < need {
            return Err(DbcError::Truncated {
                need,
                have: bytes.len(),
            });
        }
        Ok(Self {
            bytes,
            records: records as usize,
            fields: fields as usize,
            record_size: record_size as usize,
        })
    }

    pub fn len(&self) -> usize {
        self.records
    }

    pub fn is_empty(&self) -> bool {
        self.records == 0
    }

    pub fn field_count(&self) -> usize {
        self.fields
    }

    /// Bytes per record (`field_count() * 4` except in byte-packed Ascension tables).
    pub fn record_size(&self) -> usize {
        self.record_size
    }

    pub fn record(&self, index: usize) -> Option<Record<'_>> {
        (index < self.records).then_some(Record {
            dbc: self,
            offset: HEADER + index * self.record_size,
        })
    }

    pub fn iter(&self) -> impl Iterator<Item = Record<'_>> {
        (0..self.records).filter_map(|i| self.record(i))
    }

    fn string_at(&self, offset: u32) -> &str {
        let start = HEADER + self.records * self.record_size + offset as usize;
        let tail = self.bytes.get(start..).unwrap_or(&[]);
        let end = tail.iter().position(|&b| b == 0).unwrap_or(tail.len());
        std::str::from_utf8(&tail[..end]).unwrap_or("")
    }
}

#[derive(Clone, Copy)]
pub struct Record<'a> {
    dbc: &'a Dbc,
    offset: usize,
}

impl<'a> Record<'a> {
    /// Field `i` as u32; 0 past the end of the record (a shorter table than the layout expects).
    pub fn u32(&self, i: usize) -> u32 {
        if i >= self.dbc.fields || (i + 1) * 4 > self.dbc.record_size {
            return 0;
        }
        let o = self.offset + i * 4;
        u32::from_le_bytes(self.dbc.bytes[o..o + 4].try_into().unwrap())
    }

    /// Field `i` as a string-block reference.
    pub fn str(&self, i: usize) -> &'a str {
        if i >= self.dbc.fields {
            return "";
        }
        self.dbc.string_at(self.u32(i))
    }

    /// Field `i` as f32.
    pub fn f32(&self, i: usize) -> f32 {
        f32::from_bits(self.u32(i))
    }

    /// Field `i` as i32 (base points and other signed values).
    pub fn i32(&self, i: usize) -> i32 {
        self.u32(i) as i32
    }

    /// The u32 at byte `at` of the record (Ascension tables pack some fields at unaligned offsets); 0 past the end.
    pub fn u32_at(&self, at: usize) -> u32 {
        if at + 4 > self.dbc.record_size {
            return 0;
        }
        let o = self.offset + at;
        u32::from_le_bytes(self.dbc.bytes[o..o + 4].try_into().unwrap())
    }

    /// The byte at `at` of the record; 0 past the end.
    pub fn u8_at(&self, at: usize) -> u8 {
        if at >= self.dbc.record_size {
            return 0;
        }
        self.dbc.bytes[self.offset + at]
    }

    /// The string-block reference at byte `at` of the record.
    pub fn str_at(&self, at: usize) -> &'a str {
        if at + 4 > self.dbc.record_size {
            return "";
        }
        self.dbc.string_at(self.u32_at(at))
    }
}

#[cfg(test)]
pub(crate) fn build(fields: u32, rows: &[Vec<u32>], strings: &[u8]) -> Vec<u8> {
    let mut b = b"WDBC".to_vec();
    for v in [rows.len() as u32, fields, fields * 4, strings.len() as u32] {
        b.extend(v.to_le_bytes());
    }
    for r in rows {
        assert_eq!(r.len(), fields as usize);
        for v in r {
            b.extend(v.to_le_bytes());
        }
    }
    b.extend(strings);
    b
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_fields_and_strings() {
        let dbc = Dbc::parse(build(
            3,
            &[vec![7, 1, 42], vec![9, 6, 0]],
            b"\0Helm\0Robe\0",
        ))
        .unwrap();
        assert_eq!((dbc.len(), dbc.field_count()), (2, 3));
        let r = dbc.record(0).unwrap();
        assert_eq!((r.u32(0), r.str(1), r.u32(2)), (7, "Helm", 42));
        assert_eq!(dbc.record(1).unwrap().str(1), "Robe");
        assert_eq!(r.u32(9), 0, "past the record");
        assert!(dbc.record(2).is_none());
        assert_eq!(
            (r.u32_at(8), r.u8_at(8), r.u8_at(12), r.u32_at(10)),
            (42, 42, 0, 0),
            "byte offsets"
        );
        assert_eq!(r.str_at(4), "Helm");
    }

    #[test]
    fn rejects_bad_tables() {
        assert_eq!(Dbc::parse(b"WDB2".to_vec()).err(), Some(DbcError::Magic));
        let mut bad = build(2, &[vec![1, 2]], b"\0");
        bad[12] = 6;
        assert!(matches!(Dbc::parse(bad), Err(DbcError::Layout { .. })));
        let short = build(2, &[vec![1, 2]], b"\0abc\0")[..30].to_vec();
        assert!(matches!(Dbc::parse(short), Err(DbcError::Truncated { .. })));
        // byte-packed: 3 fields in 16-byte records
        let mut packed = b"WDBC".to_vec();
        for v in [1u32, 3, 16, 1] {
            packed.extend(v.to_le_bytes());
        }
        packed.extend([7, 0, 0, 0, 0, 9, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]);
        let p = Dbc::parse(packed).unwrap();
        assert_eq!((p.field_count(), p.record_size()), (3, 16));
        let r = p.record(0).unwrap();
        assert_eq!(
            (r.u32(0), r.u8_at(5), r.u32_at(5), r.u32_at(12)),
            (7, 9, 9, 0)
        );
    }
}
