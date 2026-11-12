//! Read-only names from the server's own DataDir/dbc (the same Ascension DBC set the worldserver loads; CLAUDE.md
//! §3.3). Only the enUS string columns we need are kept. Each file is checked against the stock 3.3.5a field count;
//! a mismatch disables that table (logged) instead of showing wrong names.

use std::collections::HashMap;
use std::path::Path;

#[derive(Default)]
pub struct Dbc {
    pub zones: HashMap<u32, Area>,
    pub races: HashMap<u32, String>,
    pub classes: HashMap<u32, String>,
    pub skills: HashMap<u32, Skill>,
    pub achievement_points: HashMap<u32, u32>,
    pub spells: Vec<Spell>,
    pub spell_index: HashMap<u32, usize>,
    pub item_icons: HashMap<u32, String>,
}

pub struct Area {
    pub id: u32,
    pub map: u32,
    pub parent: u32,
    pub name: String,
}

pub struct Skill {
    pub category: u32,
    pub name: String,
}

pub struct Spell {
    pub id: u32,
    pub name: String,
    pub rank: String,
    pub description: String,
}

struct Table<'a> {
    rows: usize,
    fields: usize,
    rec: usize,
    data: &'a [u8],
    strings: &'a [u8],
}

impl<'a> Table<'a> {
    fn parse(b: &'a [u8], expect_fields: usize) -> Result<Self, String> {
        if b.len() < 20 || &b[..4] != b"WDBC" {
            return Err("not a WDBC file".into());
        }
        let u = |o: usize| u32::from_le_bytes(b[o..o + 4].try_into().unwrap()) as usize;
        let (rows, fields, rec, ssize) = (u(4), u(8), u(12), u(16));
        if fields != expect_fields || rec != fields * 4 {
            return Err(format!("{fields} fields / {rec} bytes per record, expected {expect_fields}"));
        }
        let end = 20 + rows * rec;
        if b.len() < end + ssize {
            return Err("truncated".into());
        }
        Ok(Self {
            rows,
            fields,
            rec,
            data: &b[20..end],
            strings: &b[end..end + ssize],
        })
    }
    fn u(&self, row: usize, f: usize) -> u32 {
        debug_assert!(f < self.fields);
        let o = row * self.rec + f * 4;
        u32::from_le_bytes(self.data[o..o + 4].try_into().unwrap())
    }
    fn s(&self, row: usize, f: usize) -> String {
        let off = self.u(row, f) as usize;
        if off >= self.strings.len() {
            return String::new();
        }
        let end = self.strings[off..].iter().position(|&c| c == 0).map_or(self.strings.len(), |p| off + p);
        String::from_utf8_lossy(&self.strings[off..end]).into_owned()
    }
}

fn load<F: FnMut(&Table)>(dir: &Path, file: &str, fields: usize, mut f: F) {
    let p = dir.join(file);
    match std::fs::read(&p) {
        Ok(b) => match Table::parse(&b, fields) {
            Ok(t) => {
                f(&t);
                tracing::info!(file, rows = t.rows, "dbc loaded");
            }
            Err(e) => tracing::warn!(file, error = %e, "dbc layout differs from 3.3.5a; names from it are disabled"),
        },
        Err(e) => tracing::warn!(file, error = %e, "dbc not readable; names from it are disabled"),
    }
}

impl Dbc {
    /// Field positions are the 3.3.5a (build 12340) layouts, verified on the server DataDir 2026-11-11:
    /// AreaTable 36 (ID, ContinentID, ParentAreaID, …, AreaName_lang[0] = 11), ChrRaces 69 (Name_lang = 14),
    /// ChrClasses 60 (Name_lang = 4), SkillLine 56 (CategoryID = 1, DisplayName_lang = 3),
    /// Achievement 62 (Points = 39), Spell 234 (Name_lang = 136, NameSubtext_lang = 153, Description_lang = 170).
    pub fn load(dir: &Path, with_spells: bool) -> Self {
        let mut d = Dbc::default();
        if dir.as_os_str().is_empty() {
            return d;
        }
        load(dir, "AreaTable.dbc", 36, |t| {
            for r in 0..t.rows {
                let id = t.u(r, 0);
                d.zones.insert(
                    id,
                    Area {
                        id,
                        map: t.u(r, 1),
                        parent: t.u(r, 2),
                        name: t.s(r, 11),
                    },
                );
            }
        });
        load(dir, "ChrRaces.dbc", 69, |t| {
            for r in 0..t.rows {
                d.races.insert(t.u(r, 0), t.s(r, 14));
            }
        });
        load(dir, "ChrClasses.dbc", 60, |t| {
            for r in 0..t.rows {
                d.classes.insert(t.u(r, 0), t.s(r, 4));
            }
        });
        load(dir, "SkillLine.dbc", 56, |t| {
            for r in 0..t.rows {
                d.skills.insert(
                    t.u(r, 0),
                    Skill {
                        category: t.u(r, 1),
                        name: t.s(r, 3),
                    },
                );
            }
        });
        load(dir, "Achievement.dbc", 62, |t| {
            for r in 0..t.rows {
                d.achievement_points.insert(t.u(r, 0), t.u(r, 39));
            }
        });
        if with_spells {
            load(dir, "Spell.dbc", 234, |t| {
                d.spells.reserve(t.rows);
                for r in 0..t.rows {
                    let name = t.s(r, 136);
                    if name.is_empty() {
                        continue;
                    }
                    let id = t.u(r, 0);
                    d.spell_index.insert(id, d.spells.len());
                    d.spells.push(Spell {
                        id,
                        name,
                        rank: t.s(r, 153),
                        description: t.s(r, 170),
                    });
                }
            });
        }
        // ItemDisplayInfo 25 fields (ID = 0, InventoryIcon_1 = 5): the item's icon file name (Interface\Icons\<name>),
        // used by the shop catalog (P20) so every surface shows the same client icon.
        load(dir, "ItemDisplayInfo.dbc", 25, |t| {
            d.item_icons.reserve(t.rows);
            for r in 0..t.rows {
                let name = t.s(r, 5);
                if !name.is_empty() {
                    d.item_icons.insert(t.u(r, 0), name.to_ascii_lowercase());
                }
            }
        });
        d
    }

    /// Lower-cased icon name of an item display id (`inv_misc_rune_06`), if the DBC knows it.
    pub fn item_icon(&self, display_id: i64) -> Option<&str> {
        self.item_icons.get(&(display_id as u32)).map(String::as_str)
    }

    pub fn race(&self, id: i64) -> String {
        self.races.get(&(id as u32)).cloned().unwrap_or_else(|| stock_race(id).to_string())
    }

    pub fn class(&self, id: i64) -> String {
        self.classes.get(&(id as u32)).cloned().unwrap_or_else(|| stock_class(id).to_string())
    }

    pub fn zone(&self, id: i64) -> Option<String> {
        self.zones.get(&(id as u32)).map(|a| a.name.clone()).filter(|n| !n.is_empty())
    }

    pub fn skill_name(&self, id: i64) -> Option<String> {
        self.skills.get(&(id as u32)).map(|s| s.name.clone()).or_else(|| stock_profession(id).map(String::from))
    }
}

/// Stock names (fallback when the DBC is absent).
pub fn stock_race(id: i64) -> &'static str {
    match id {
        1 => "Human",
        2 => "Orc",
        3 => "Dwarf",
        4 => "Night Elf",
        5 => "Undead",
        6 => "Tauren",
        7 => "Gnome",
        8 => "Troll",
        10 => "Blood Elf",
        11 => "Draenei",
        _ => "Unknown",
    }
}

pub fn stock_class(id: i64) -> &'static str {
    match id {
        1 => "Warrior",
        2 => "Paladin",
        3 => "Hunter",
        4 => "Rogue",
        5 => "Priest",
        6 => "Death Knight",
        7 => "Shaman",
        8 => "Mage",
        9 => "Warlock",
        11 => "Druid",
        _ => "Unknown",
    }
}

/// Primary + secondary professions of 3.3.5a (SkillLine IDs).
pub const PROFESSIONS: &[(i64, &str)] = &[
    (164, "Blacksmithing"),
    (165, "Leatherworking"),
    (171, "Alchemy"),
    (182, "Herbalism"),
    (186, "Mining"),
    (197, "Tailoring"),
    (202, "Engineering"),
    (333, "Enchanting"),
    (393, "Skinning"),
    (755, "Jewelcrafting"),
    (773, "Inscription"),
    (129, "First Aid"),
    (185, "Cooking"),
    (356, "Fishing"),
];

pub fn stock_profession(id: i64) -> Option<&'static str> {
    PROFESSIONS.iter().find(|(i, _)| *i == id).map(|(_, n)| *n)
}

/// Alliance races (for faction display).
pub fn is_alliance(race: i64) -> bool {
    matches!(race, 1 | 3 | 4 | 7 | 11)
}

/// Equipment slot names (EQUIPMENT_SLOT_* 0..18).
pub fn slot_name(slot: i64) -> &'static str {
    match slot {
        0 => "Head",
        1 => "Neck",
        2 => "Shoulders",
        3 => "Shirt",
        4 => "Chest",
        5 => "Waist",
        6 => "Legs",
        7 => "Feet",
        8 => "Wrist",
        9 => "Hands",
        10 => "Finger 1",
        11 => "Finger 2",
        12 => "Trinket 1",
        13 => "Trinket 2",
        14 => "Back",
        15 => "Main hand",
        16 => "Off hand",
        17 => "Ranged",
        18 => "Tabard",
        _ => "Other",
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[allow(clippy::type_complexity)]
    fn fake_dbc(fields: usize, rows: &[(Vec<u32>, Vec<(usize, &str)>)]) -> Vec<u8> {
        let mut strings = vec![0u8];
        let mut data = Vec::new();
        for (vals, strs) in rows {
            let mut rec = vec![0u32; fields];
            for (i, v) in vals.iter().enumerate() {
                rec[i] = *v;
            }
            for (f, s) in strs {
                rec[*f] = strings.len() as u32;
                strings.extend_from_slice(s.as_bytes());
                strings.push(0);
            }
            for v in rec {
                data.extend_from_slice(&v.to_le_bytes());
            }
        }
        let mut b = b"WDBC".to_vec();
        for v in [rows.len() as u32, fields as u32, (fields * 4) as u32, strings.len() as u32] {
            b.extend_from_slice(&v.to_le_bytes());
        }
        b.extend(data);
        b.extend(strings);
        b
    }

    #[test]
    fn reads_names_and_rejects_foreign_layouts() {
        let dir = std::env::temp_dir().join(format!("bbapi-dbc-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        std::fs::write(dir.join("AreaTable.dbc"), fake_dbc(36, &[(vec![1, 0, 0], vec![(11, "Dun Morogh")])])).unwrap();
        std::fs::write(dir.join("ChrRaces.dbc"), fake_dbc(68, &[(vec![3], vec![(14, "Dwarf")])])).unwrap(); // wrong layout
        let d = Dbc::load(&dir, false);
        assert_eq!(d.zone(1).as_deref(), Some("Dun Morogh"));
        assert!(d.races.is_empty());
        assert_eq!(d.race(3), "Dwarf"); // stock fallback
        std::fs::remove_dir_all(&dir).ok();
    }
}
