//! Talent trees of the 9 Warcraft Reborn classes, read from the player's own client (D-032: runtime only, never
//! bundled or uploaded).
//!
//! What the Ascension client holds (checked against the real client, `tests/real_client.rs`):
//! - `TalentTab.dbc` keeps the stock tabs (Arms 161, Fury 164, Protection 163, ...): no Reborn tab rows. The extra
//!   rows 450-453 belong to Conquest of Azeroth classes (masks 2048/4096), 409-411 to hunter pets.
//! - `Talent.dbc` holds every stock talent *and* a Reborn copy of each (talent id + 110000, rank spells =
//!   stock + 1,100,000), in the same stock tabs, often at other positions; its prerequisite columns still name the
//!   stock talent ids.
//! - On a Warcraft Reborn realm the server refuses stock talent learning (`OnPlayerCanLearnTalent` returns false for
//!   Reborn characters) and runs Ascension's Character Advancement instead (`AscensionFreepickRules.cpp`):
//!   `CharacterAdvancement.dbc` rows of type Talent / TalentAbility for the class types `Reborn<Class>`
//!   (CharacterAdvancementClassTypes), one Talent Essence (TE) per rank, a required level, a tab investment
//!   ("TabTEInvestment", 5 per row) and "connected" prerequisites (flag 0x200000 = the prerequisite at max rank).
//!   The TE budget per level is `CharacterAdvancementEssence.dbc` (1 at level 10 ... 51 at level 60).
//!
//! So the trees come from CharacterAdvancement (positions, ranks, gates), the tab names/icons/order from
//! TalentTab (a CA tab is mapped to the TalentTab its entries' Talent.dbc copies sit in), the text from Spell.dbc.
//! A client without CharacterAdvancement.dbc (a stock 3.3.5a client) falls back to Talent.dbc with the stock rules.

use std::collections::HashMap;

use serde::Serialize;

use crate::dbc::{Dbc, Record};
use crate::spelltext::SpellBook;

/// The 9 classes of the realm: (class id, token, name).
pub const CLASSES: [(u8, &str, &str); 9] = [
    (1, "warrior", "Warrior"),
    (2, "paladin", "Paladin"),
    (3, "hunter", "Hunter"),
    (4, "rogue", "Rogue"),
    (5, "priest", "Priest"),
    (7, "shaman", "Shaman"),
    (8, "mage", "Mage"),
    (9, "warlock", "Warlock"),
    (11, "druid", "Druid"),
];
/// Realm level cap (D-022).
pub const MAX_LEVEL: u32 = 60;
/// First level with a talent point.
pub const FIRST_TALENT_LEVEL: u32 = 10;

/// TalentTab.dbc (24 fields in 12340).
pub mod tab_field {
    pub const ID: usize = 0;
    pub const NAME: usize = 1;
    pub const ICON: usize = 18;
    pub const CLASS_MASK: usize = 20;
    pub const PET_MASK: usize = 21;
    pub const ORDER: usize = 22;
    pub const BACKGROUND: usize = 23;
}
/// Talent.dbc (23 fields in 12340).
pub mod talent_field {
    pub const ID: usize = 0;
    pub const TAB: usize = 1;
    pub const ROW: usize = 2;
    pub const COL: usize = 3;
    pub const RANKS: usize = 4;
    pub const PREREQ: usize = 13;
    pub const PREREQ_RANK: usize = 16;
}
/// CharacterAdvancement.dbc byte offsets (Ascension; the server's `AdvancementByte`, plus column/row found in the
/// client: 692-byte records in this client, the server reads the first 628).
pub mod ca_byte {
    pub const ID: usize = 0;
    pub const TYPE: usize = 4;
    pub const REQUIRED: usize = 8;
    pub const SPELLS: usize = 20;
    pub const TE_COST: usize = 60;
    pub const LEVEL: usize = 104;
    /// 1-based column (the trees start at column 1, the Death Knight's at 2)
    pub const COLUMN: usize = 120;
    /// 0-based row
    pub const ROW: usize = 124;
    pub const CLASS_TYPE: usize = 128;
    pub const TAB: usize = 132;
    pub const TAB_TE: usize = 156;
    pub const NAME: usize = 188;
    pub const CONNECTED: usize = 415;
    pub const FLAGS: usize = 479;
    /// 5 bytes: live, seasonal, league, ptr, development
    pub const REALMS: usize = 483;
    pub const REQUIRED_COUNT: usize = 3;
    pub const RANK_COUNT: usize = 9;
    pub const CONNECTED_COUNT: usize = 15;
    pub const FLAG_DEPRECATED: u32 = 0x1;
    pub const FLAG_DISABLED: u32 = 0x8;
    pub const FLAG_CONNECTED_AT_MAX_RANK: u32 = 0x20_0000;
}

#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ClassTalents {
    pub class_id: u8,
    pub class: String,
    pub name: String,
    /// "reborn" (CharacterAdvancement) or "stock" (Talent.dbc)
    pub source: String,
    pub max_level: u32,
    /// Talent points at each level, index = level (0..=MAX_LEVEL).
    pub budget: Vec<u32>,
    pub tabs: Vec<Tab>,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Tab {
    /// TalentTab id
    pub id: u32,
    pub name: String,
    /// SpellIcon id
    pub icon: u32,
    pub background: String,
    /// in build-code order: row, column
    pub talents: Vec<Talent>,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Talent {
    /// CharacterAdvancement entry (reborn) or Talent id (stock)
    pub id: u32,
    pub row: u32,
    pub col: u32,
    pub name: String,
    /// SpellIcon id of the first rank
    pub icon: u32,
    /// character level needed
    pub level: u32,
    /// points spent in this tab's earlier rows needed
    pub points: u32,
    /// points per rank
    pub cost: u32,
    /// grants an ability (CharacterAdvancement type TalentAbility)
    pub ability: bool,
    pub requires: Vec<Require>,
    pub ranks: Vec<Rank>,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Require {
    /// talent id in the same class
    pub id: u32,
    /// rank of it needed
    pub rank: u32,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Rank {
    pub spell: u32,
    pub text: String,
}

/// The client tables the trees are built from (CharacterAdvancement* absent = stock client).
pub struct Sources<'a> {
    pub talent_tab: &'a Dbc,
    pub talent: &'a Dbc,
    pub advancement: Option<&'a Dbc>,
    pub class_types: Option<&'a Dbc>,
    pub essence: Option<&'a Dbc>,
    pub spells: &'a SpellBook,
}

fn class_mask(class_id: u8) -> u32 {
    1 << (class_id - 1)
}

/// The class's tabs, in their order (pet tabs excluded).
fn class_tabs<'a>(tt: &'a Dbc, class_id: u8) -> Vec<Record<'a>> {
    let mut tabs: Vec<Record> = tt
        .iter()
        .filter(|r| {
            r.u32(tab_field::CLASS_MASK) & class_mask(class_id) != 0
                && r.u32(tab_field::PET_MASK) == 0
        })
        .collect();
    tabs.sort_by_key(|r| (r.u32(tab_field::ORDER), r.u32(tab_field::ID)));
    tabs
}

fn empty_tab(r: &Record) -> Tab {
    Tab {
        id: r.u32(tab_field::ID),
        name: r.str(tab_field::NAME).to_string(),
        icon: r.u32(tab_field::ICON),
        background: r.str(tab_field::BACKGROUND).to_string(),
        talents: Vec::new(),
    }
}

/// Stock budget: one point at level 10, one more per level.
pub fn stock_budget() -> Vec<u32> {
    (0..=MAX_LEVEL)
        .map(|l| l.saturating_sub(FIRST_TALENT_LEVEL - 1))
        .collect()
}

/// TE per level for `class_id` from CharacterAdvancementEssence (field 1 level, 2 class, 3-6 game modes = 0 for
/// the plain realm, 8 TE), the newest row at or below each level; None without rows for the class.
pub fn essence_budget(essence: &Dbc, class_id: u8) -> Option<Vec<u32>> {
    let rows: Vec<(u32, u32)> = essence
        .iter()
        .filter(|r| r.u32(2) == u32::from(class_id) && (3..=6).all(|f| r.u32(f) == 0))
        .map(|r| (r.u32(1), r.u32(8)))
        .collect();
    if rows.is_empty() {
        return None;
    }
    Some(
        (0..=MAX_LEVEL)
            .map(|l| {
                rows.iter()
                    .filter(|(lv, _)| *lv <= l)
                    .max_by_key(|(lv, _)| *lv)
                    .map_or(0, |(_, te)| *te)
            })
            .collect(),
    )
}

fn ranks(spells: &SpellBook, ids: impl Iterator<Item = u32>) -> Vec<Rank> {
    ids.take_while(|&s| s != 0)
        .map(|spell| Rank {
            spell,
            text: spells.text(spell),
        })
        .collect()
}

/// Every class's trees.
pub fn build_all(src: &Sources) -> Vec<ClassTalents> {
    CLASSES
        .iter()
        .map(|&(id, _, _)| build_class(src, id))
        .collect()
}

pub fn build_class(src: &Sources, class_id: u8) -> ClassTalents {
    let (_, token, name) = *CLASSES
        .iter()
        .find(|c| c.0 == class_id)
        .expect("one of the 9 classes");
    let reborn = match (src.advancement, src.class_types) {
        (Some(ca), Some(ct)) => reborn_tabs(src, ca, ct, class_id),
        _ => None,
    };
    let (source, tabs) = match reborn {
        Some(t) => ("reborn", t),
        None => ("stock", stock_tabs(src, class_id)),
    };
    let budget = match (source, src.essence) {
        ("reborn", Some(e)) => essence_budget(e, class_id).unwrap_or_else(stock_budget),
        _ => stock_budget(),
    };
    ClassTalents {
        class_id,
        class: token.into(),
        name: name.into(),
        source: source.into(),
        max_level: MAX_LEVEL,
        budget,
        tabs,
    }
}

fn sort_talents(tabs: &mut [Tab]) {
    for t in tabs {
        t.talents.sort_by_key(|x| (x.row, x.col, x.id));
    }
}

/// Talent.dbc trees with the stock rules (5 points per row, level 10 + 5 per row, prerequisite rank from the table).
fn stock_tabs(src: &Sources, class_id: u8) -> Vec<Tab> {
    let mut tabs: Vec<Tab> = class_tabs(src.talent_tab, class_id)
        .iter()
        .map(empty_tab)
        .collect();
    for r in src.talent.iter() {
        let Some(tab) = tabs.iter_mut().find(|t| t.id == r.u32(talent_field::TAB)) else {
            continue;
        };
        let first = r.u32(talent_field::RANKS);
        if first == 0 {
            continue;
        }
        let row = r.u32(talent_field::ROW);
        tab.talents.push(Talent {
            id: r.u32(talent_field::ID),
            row,
            col: r.u32(talent_field::COL),
            name: src.spells.name(first).unwrap_or_default().to_string(),
            icon: src.spells.icon(first),
            level: FIRST_TALENT_LEVEL + 5 * row,
            points: 5 * row,
            cost: 1,
            ability: false,
            requires: (0..3)
                .filter(|&k| r.u32(talent_field::PREREQ + k) != 0)
                .map(|k| Require {
                    id: r.u32(talent_field::PREREQ + k),
                    rank: r.u32(talent_field::PREREQ_RANK + k) + 1,
                })
                .collect(),
            ranks: ranks(src.spells, (0..9).map(|k| r.u32(talent_field::RANKS + k))),
        });
    }
    sort_talents(&mut tabs);
    tabs
}

/// CharacterAdvancement trees for the class's Reborn class type; None when the client has none for it.
fn reborn_tabs(src: &Sources, ca: &Dbc, ct: &Dbc, class_id: u8) -> Option<Vec<Tab>> {
    // CharacterAdvancementClassTypes: 0 id, 2 class, 5 "stock" (= the Reborn class types on a wcr realm)
    let types: Vec<u32> = ct
        .iter()
        .filter(|r| r.u32(5) != 0 && r.u32(2) == u32::from(class_id))
        .map(|r| r.u32(0))
        .collect();
    if types.is_empty() {
        return None;
    }
    let rows: Vec<Record> = ca
        .iter()
        .filter(|r| types.contains(&r.u32_at(ca_byte::CLASS_TYPE)))
        .filter(|r| matches!(r.str_at(ca_byte::TYPE), "Talent" | "TalentAbility"))
        .filter(|r| r.u8_at(ca_byte::REALMS) != 0)
        .filter(|r| {
            r.u32_at(ca_byte::FLAGS) & (ca_byte::FLAG_DEPRECATED | ca_byte::FLAG_DISABLED) == 0
        })
        .filter(|r| r.u32_at(ca_byte::SPELLS) != 0)
        .collect();
    if rows.is_empty() {
        return None;
    }
    let class_tabs = class_tabs(src.talent_tab, class_id);
    // CA tab -> TalentTab: where the Talent.dbc copies of its entries (same first rank spell) sit, by majority
    let tab_of_spell: HashMap<u32, u32> = src
        .talent
        .iter()
        .filter(|r| r.u32(talent_field::RANKS) != 0)
        .map(|r| (r.u32(talent_field::RANKS), r.u32(talent_field::TAB)))
        .collect();
    let mut votes: HashMap<u32, HashMap<u32, u32>> = HashMap::new();
    for r in &rows {
        if let Some(&t) = tab_of_spell.get(&r.u32_at(ca_byte::SPELLS))
            && class_tabs.iter().any(|c| c.u32(tab_field::ID) == t)
        {
            *votes
                .entry(r.u32_at(ca_byte::TAB))
                .or_default()
                .entry(t)
                .or_default() += 1;
        }
    }
    let map: HashMap<u32, u32> = votes
        .into_iter()
        .filter_map(|(ca_tab, v)| {
            v.into_iter()
                .max_by_key(|&(t, n)| (n, std::cmp::Reverse(t)))
                .map(|(t, _)| (ca_tab, t))
        })
        .collect();
    let min_col = rows
        .iter()
        .map(|r| r.u32_at(ca_byte::COLUMN))
        .min()
        .unwrap_or(0);
    let max_ranks: HashMap<u32, u32> = rows
        .iter()
        .map(|r| {
            (
                r.u32_at(ca_byte::ID),
                (0..ca_byte::RANK_COUNT)
                    .take_while(|&k| r.u32_at(ca_byte::SPELLS + 4 * k) != 0)
                    .count() as u32,
            )
        })
        .collect();
    let mut tabs: Vec<Tab> = class_tabs.iter().map(empty_tab).collect();
    for r in &rows {
        let Some(tab) = map
            .get(&r.u32_at(ca_byte::TAB))
            .and_then(|t| tabs.iter_mut().find(|x| x.id == *t))
        else {
            continue;
        };
        let first = r.u32_at(ca_byte::SPELLS);
        let at_max = r.u32_at(ca_byte::FLAGS) & ca_byte::FLAG_CONNECTED_AT_MAX_RANK != 0;
        let mut requires: Vec<Require> = (0..ca_byte::CONNECTED_COUNT)
            .map(|k| r.u32_at(ca_byte::CONNECTED + 4 * k))
            .filter_map(|id| {
                max_ranks.get(&id).map(|&max| Require {
                    id,
                    rank: if at_max { max } else { 1 },
                })
            })
            .collect();
        requires.extend(
            (0..ca_byte::REQUIRED_COUNT)
                .map(|k| r.u32_at(ca_byte::REQUIRED + 4 * k))
                .filter(|id| max_ranks.contains_key(id))
                .map(|id| Require { id, rank: 1 }),
        );
        let name = match r.str_at(ca_byte::NAME) {
            "" => src.spells.name(first).unwrap_or_default(),
            n => n,
        };
        tab.talents.push(Talent {
            id: r.u32_at(ca_byte::ID),
            row: r.u32_at(ca_byte::ROW),
            col: r.u32_at(ca_byte::COLUMN).saturating_sub(min_col),
            name: name.to_string(),
            icon: src.spells.icon(first),
            level: r.u32_at(ca_byte::LEVEL),
            points: r.u32_at(ca_byte::TAB_TE),
            cost: r.u32_at(ca_byte::TE_COST).max(1),
            ability: r.str_at(ca_byte::TYPE) == "TalentAbility",
            requires,
            ranks: ranks(
                src.spells,
                (0..ca_byte::RANK_COUNT).map(|k| r.u32_at(ca_byte::SPELLS + 4 * k)),
            ),
        });
    }
    tabs.retain(|t| !t.talents.is_empty());
    sort_talents(&mut tabs);
    (!tabs.is_empty()).then_some(tabs)
}

/// Every class's trees from the player's client. Reads Spell.dbc (about 200 MB in the Ascension client, a few
/// seconds): call once, off the UI thread, and keep the result.
pub fn load(files: &mut crate::ClientFiles) -> Result<Vec<ClassTalents>, crate::ModelError> {
    let talent_tab = files.dbc("TalentTab")?;
    let talent = files.dbc("Talent")?;
    let advancement = files.dbc("CharacterAdvancement").ok();
    let class_types = files.dbc("CharacterAdvancementClassTypes").ok();
    let essence = files.dbc("CharacterAdvancementEssence").ok();
    let (duration, radius, range) = (
        files.dbc("SpellDuration").ok(),
        files.dbc("SpellRadius").ok(),
        files.dbc("SpellRange").ok(),
    );
    let spells = SpellBook::new(
        files.dbc("Spell")?,
        duration.as_ref(),
        radius.as_ref(),
        range.as_ref(),
    );
    Ok(build_all(&Sources {
        talent_tab: &talent_tab,
        talent: &talent,
        advancement: advancement.as_ref(),
        class_types: class_types.as_ref(),
        essence: essence.as_ref(),
        spells: &spells,
    }))
}

/// SpellIcon.dbc: id -> texture path (`Interface\Icons\...`, no extension).
pub fn spell_icons(dbc: &Dbc) -> HashMap<u32, String> {
    dbc.iter()
        .map(|r| (r.u32(0), r.str(1).to_string()))
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::dbc::build;
    use crate::spelltext::{field, tests::spell_row};

    /// strings block helper: returns (bytes, offsets in order)
    fn strings(list: &[&str]) -> (Vec<u8>, Vec<u32>) {
        let mut b = vec![0u8];
        let mut offs = Vec::new();
        for s in list {
            offs.push(b.len() as u32);
            b.extend(s.as_bytes());
            b.push(0);
        }
        (b, offs)
    }

    fn tab_row(id: u32, name: u32, cls: u32, order: u32, icon: u32) -> Vec<u32> {
        let mut r = vec![0u32; 24];
        r[tab_field::ID] = id;
        r[tab_field::NAME] = name;
        r[tab_field::ICON] = icon;
        r[tab_field::CLASS_MASK] = cls;
        r[tab_field::ORDER] = order;
        r
    }

    fn talent_row(
        id: u32,
        tab: u32,
        row: u32,
        col: u32,
        spells: &[u32],
        prereq: u32,
        prereq_rank: u32,
    ) -> Vec<u32> {
        let mut r = vec![0u32; 23];
        r[talent_field::ID] = id;
        r[talent_field::TAB] = tab;
        r[talent_field::ROW] = row;
        r[talent_field::COL] = col;
        for (k, s) in spells.iter().enumerate() {
            r[talent_field::RANKS + k] = *s;
        }
        r[talent_field::PREREQ] = prereq;
        r[talent_field::PREREQ_RANK] = prereq_rank;
        r
    }

    /// A CharacterAdvancement record (692 bytes) as 173 u32 words; byte fields are written into the words.
    struct Ca(Vec<u8>);
    impl Ca {
        fn new() -> Ca {
            Ca(vec![0; 692])
        }
        fn u32(mut self, at: usize, v: u32) -> Ca {
            self.0[at..at + 4].copy_from_slice(&v.to_le_bytes());
            self
        }
        fn u8(mut self, at: usize, v: u8) -> Ca {
            self.0[at] = v;
            self
        }
        fn words(&self) -> Vec<u32> {
            self.0
                .chunks(4)
                .map(|c| u32::from_le_bytes(c.try_into().unwrap()))
                .collect()
        }
    }

    #[allow(clippy::too_many_arguments)]
    fn ca(
        id: u32,
        ty: u32,
        cls_type: u32,
        tab: u32,
        col: u32,
        row: u32,
        spells: &[u32],
        connected: u32,
        flags: u32,
        name: u32,
    ) -> Vec<u32> {
        let mut c = Ca::new()
            .u32(ca_byte::ID, id)
            .u32(ca_byte::TYPE, ty)
            .u32(ca_byte::TE_COST, 1)
            .u32(ca_byte::LEVEL, 10 + 5 * row)
            .u32(ca_byte::COLUMN, col)
            .u32(ca_byte::ROW, row)
            .u32(ca_byte::CLASS_TYPE, cls_type)
            .u32(ca_byte::TAB, tab)
            .u32(ca_byte::TAB_TE, 5 * row)
            .u32(ca_byte::NAME, name)
            .u32(ca_byte::CONNECTED, connected)
            .u32(ca_byte::FLAGS, flags)
            .u8(ca_byte::REALMS, 1);
        for (k, s) in spells.iter().enumerate() {
            c = c.u32(ca_byte::SPELLS + 4 * k, *s);
        }
        c.words()
    }

    struct World {
        tt: Dbc,
        talent: Dbc,
        ca: Dbc,
        ct: Dbc,
        es: Dbc,
        book: SpellBook,
    }

    fn world() -> World {
        let (ts, to) = strings(&["Arms", "Fury", "Protection", "Fire"]);
        let tt = Dbc::parse(build(
            24,
            &[
                tab_row(161, to[0], 1, 0, 11),
                tab_row(164, to[1], 1, 1, 12),
                tab_row(163, to[2], 1, 2, 13),
                tab_row(41, to[3], 128, 1, 14),
            ],
            &ts,
        ))
        .unwrap();
        let talent = Dbc::parse(build(
            23,
            &[
                // stock rows + their Reborn copies (other positions)
                talent_row(124, 161, 0, 0, &[12282, 12663], 0, 0),
                talent_row(130, 161, 1, 1, &[16462], 124, 1),
                talent_row(110124, 161, 0, 1, &[1112282, 1112663, 1112664], 0, 0),
                talent_row(110130, 161, 1, 0, &[1116462], 0, 0),
                talent_row(110200, 164, 0, 0, &[1120000], 0, 0),
            ],
            b"\0",
        ))
        .unwrap();
        let (cs, co) = strings(&[
            "Talent",
            "TalentAbility",
            "Ability",
            "Improved Strike",
            "Deflect",
            "Rage",
            "Bash",
            "Gone",
        ]);
        let ca = Dbc::parse(build(
            173,
            &[
                ca(
                    5001,
                    co[0],
                    37,
                    6,
                    2,
                    0,
                    &[1112282, 1112663, 1112664],
                    0,
                    0,
                    co[3],
                ),
                ca(
                    5002,
                    co[0],
                    37,
                    6,
                    1,
                    1,
                    &[1116462],
                    5001,
                    ca_byte::FLAG_CONNECTED_AT_MAX_RANK,
                    co[4],
                ),
                ca(5003, co[0], 37, 5, 1, 0, &[1120000, 1120001], 0, 0, co[5]),
                // no Talent.dbc copy: placed by its CA tab (5 -> Fury) and its own row/column
                ca(5004, co[1], 37, 5, 3, 2, &[1120002], 5003, 0, 0),
                ca(5005, co[2], 37, 5, 2, 1, &[1120003], 0, 0, co[6]),
                ca(
                    5006,
                    co[0],
                    37,
                    5,
                    2,
                    1,
                    &[1120004],
                    0,
                    ca_byte::FLAG_DISABLED,
                    co[7],
                ),
                ca(5007, co[0], 99, 5, 2, 1, &[1120005], 0, 0, co[7]),
            ],
            &cs,
        ))
        .unwrap();
        let mut ct_rows = vec![vec![0u32; 6]; 2];
        ct_rows[0] = vec![37, 0, 1, 0, 0, 1];
        ct_rows[1] = vec![3, 0, 1, 1, 0, 0];
        let ct = Dbc::parse(build(6, &ct_rows, b"\0")).unwrap();
        let es = Dbc::parse(build(
            9,
            &[
                vec![1, 10, 1, 0, 0, 0, 0, 10, 1],
                vec![2, 11, 1, 0, 0, 0, 0, 11, 2],
                vec![3, 60, 1, 0, 0, 0, 0, 60, 51],
                vec![4, 60, 1, 1, 0, 0, 0, 60, 99],
            ],
            b"\0",
        ))
        .unwrap();
        let (ss, so) = strings(&[
            "Improved Strike",
            "Strike harder by $s1%.",
            "Bash",
            "Stock strike",
        ]);
        let spells = Dbc::parse(build(
            234,
            &[
                spell_row(
                    1112282,
                    &[
                        (field::NAME, so[0]),
                        (field::DESCRIPTION, so[1]),
                        (field::BASE_POINTS, 4),
                        (field::DIE_SIDES, 1),
                        (field::ICON, 77),
                    ],
                ),
                spell_row(
                    1112663,
                    &[
                        (field::DESCRIPTION, so[1]),
                        (field::BASE_POINTS, 9),
                        (field::DIE_SIDES, 1),
                    ],
                ),
                spell_row(1120002, &[(field::NAME, so[2]), (field::ICON, 78)]),
                spell_row(12282, &[(field::NAME, so[3]), (field::ICON, 5)]),
            ],
            &ss,
        ))
        .unwrap();
        World {
            tt,
            talent,
            ca,
            ct,
            es,
            book: SpellBook::new(spells, None, None, None),
        }
    }

    #[test]
    fn reborn_trees_come_from_character_advancement() {
        let w = world();
        let src = Sources {
            talent_tab: &w.tt,
            talent: &w.talent,
            advancement: Some(&w.ca),
            class_types: Some(&w.ct),
            essence: Some(&w.es),
            spells: &w.book,
        };
        let war = build_class(&src, 1);
        assert_eq!(
            (war.source.as_str(), war.class.as_str(), war.max_level),
            ("reborn", "warrior", 60)
        );
        assert_eq!(
            (
                war.budget[9],
                war.budget[10],
                war.budget[11],
                war.budget[59],
                war.budget[60]
            ),
            (0, 1, 2, 2, 51),
            "essence rows, newest at or below the level"
        );
        assert_eq!(
            war.tabs.iter().map(|t| t.name.as_str()).collect::<Vec<_>>(),
            ["Arms", "Fury"],
            "TalentTab order; empty Protection dropped"
        );
        let arms = &war.tabs[0];
        assert_eq!(
            arms.talents
                .iter()
                .map(|t| (t.id, t.row, t.col))
                .collect::<Vec<_>>(),
            [(5001, 0, 1), (5002, 1, 0)],
            "CA row/col, column 1-based -> 0-based"
        );
        let strike = &arms.talents[0];
        assert_eq!(
            (
                strike.name.as_str(),
                strike.icon,
                strike.ranks.len(),
                strike.level,
                strike.points,
                strike.cost
            ),
            ("Improved Strike", 77, 3, 10, 0, 1)
        );
        assert_eq!(strike.ranks[0].text, "Strike harder by 5%.");
        assert_eq!(strike.ranks[1].text, "Strike harder by 10%.");
        assert_eq!(
            arms.talents[1].requires,
            [Require { id: 5001, rank: 3 }],
            "connected at max rank"
        );
        let fury = &war.tabs[1];
        assert_eq!(
            fury.talents.iter().map(|t| t.id).collect::<Vec<_>>(),
            [5003, 5004],
            "Ability, disabled and other class rows left out"
        );
        let ta = &fury.talents[1];
        assert!(ta.ability);
        assert_eq!(
            (ta.name.as_str(), ta.row, ta.col, ta.level, ta.points),
            ("Bash", 2, 2, 20, 10),
            "no CA name -> spell name"
        );
        assert_eq!(ta.requires, [Require { id: 5003, rank: 1 }]);
        let json = serde_json::to_value(&war).unwrap();
        assert_eq!(json["tabs"][0]["talents"][1]["requires"][0]["rank"], 3);
        assert_eq!(json["classId"], 1);
    }

    #[test]
    fn falls_back_to_talent_dbc_without_character_advancement() {
        let w = world();
        let src = Sources {
            talent_tab: &w.tt,
            talent: &w.talent,
            advancement: None,
            class_types: None,
            essence: None,
            spells: &w.book,
        };
        let war = build_class(&src, 1);
        assert_eq!(war.source, "stock");
        assert_eq!((war.budget[10], war.budget[60]), (1, 51));
        assert_eq!(war.tabs.len(), 3, "every stock tab of the class");
        let arms = &war.tabs[0];
        // stock and Reborn copies alike (a stock client has only stock rows)
        assert_eq!(
            arms.talents.iter().map(|t| t.id).collect::<Vec<_>>(),
            [124, 110124, 110130, 130]
        );
        let stock = &arms.talents[3];
        assert_eq!((stock.level, stock.points), (15, 5));
        assert_eq!(
            stock.requires,
            [Require { id: 124, rank: 2 }],
            "prerequisite rank is 0-based in Talent.dbc"
        );
        // a class without Reborn class types falls back too
        let mage = build_class(
            &Sources {
                advancement: Some(&w.ca),
                class_types: Some(&w.ct),
                ..src
            },
            8,
        );
        assert_eq!((mage.source.as_str(), mage.tabs.len()), ("stock", 1));
        assert_eq!(build_all(&src).len(), 9);
    }
}
