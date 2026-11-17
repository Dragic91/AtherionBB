//! Talent Builder rules and the shareable build code. The UI runs the same rules in TypeScript
//! (launcher/engine-ts/src/facade/talents.ts); both are tested with the same cases.
//!
//! Rules (the server's Character Advancement checks, `AscensionFreepickRules.cpp` `Build::BuildRuleOk`, for the
//! parts a planner can know): a rank needs the talent's level, `points` spent in the same tab on talents of earlier
//! rows (those with a lower `points` gate), every prerequisite at its rank, and a free point; the points available
//! are the class budget at the chosen level (1 at level 10, +1 per level: 51 at 60).
//!
//! Build code: `<classId>[-<tab1>[-<tab2>[-<tab3>]]][.<level>]`. Each tab is one digit per talent (its rank, in the
//! tab's row/column order) with trailing zeros dropped; trailing empty tabs are dropped too; the level is left out
//! at 60. Warrior 3/5 in the first Arms talents: `1-35`; a level 40 Mage with only Frost: `8--0532.40`.
//! Only digits, `-` and `.`, so it fits in a URL and in `atherion://talents/<code>`.

use crate::talents::{ClassTalents, FIRST_TALENT_LEVEL, MAX_LEVEL, Talent};

/// Longest accepted code (3 tabs of up to 31 talents fit with room to spare).
pub const MAX_CODE_LEN: usize = 120;

/// Ranks per tab, in each tab's talent order.
pub type Ranks = Vec<Vec<u8>>;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Code {
    pub class_id: u8,
    pub level: u32,
    pub ranks: Ranks,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum CodeError {
    Empty,
    TooLong,
    BadChar,
    BadClass,
    BadLevel,
    TooManyTabs,
    /// the code names more talents than the tab has, or a rank above a talent's max
    DoesNotFit,
}

/// Why a rank cannot be added (or why a build is not valid).
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Block {
    MaxRank,
    Level(u32),
    /// points needed in the tab's earlier rows
    TabPoints(u32),
    /// talent id, rank
    Requires(u32, u32),
    NoPoints,
}

pub fn encode(class_id: u8, level: u32, ranks: &Ranks) -> String {
    let mut tabs: Vec<String> = ranks
        .iter()
        .map(|t| {
            let end = t.iter().rposition(|&r| r != 0).map_or(0, |i| i + 1);
            t[..end]
                .iter()
                .map(|r| char::from(b'0' + r.min(&9)))
                .collect()
        })
        .collect();
    while tabs.last().is_some_and(String::is_empty) {
        tabs.pop();
    }
    let mut code = class_id.to_string();
    for t in tabs {
        code.push('-');
        code.push_str(&t);
    }
    if level != MAX_LEVEL {
        code.push('.');
        code.push_str(&level.to_string());
    }
    code
}

/// Syntax only (the class's trees are not needed): see [`fit`] for the trees.
pub fn decode(code: &str) -> Result<Code, CodeError> {
    let code = code.trim();
    if code.is_empty() {
        return Err(CodeError::Empty);
    }
    if code.len() > MAX_CODE_LEN {
        return Err(CodeError::TooLong);
    }
    if !code
        .bytes()
        .all(|b| b.is_ascii_digit() || b == b'-' || b == b'.')
    {
        return Err(CodeError::BadChar);
    }
    let (body, level) = match code.split_once('.') {
        Some((b, l)) => {
            let level: u32 = l.parse().map_err(|_| CodeError::BadLevel)?;
            if !(FIRST_TALENT_LEVEL..=MAX_LEVEL).contains(&level) || l.starts_with('0') {
                return Err(CodeError::BadLevel);
            }
            (b, level)
        }
        None => (code, MAX_LEVEL),
    };
    let mut parts = body.split('-');
    let class: u8 = parts
        .next()
        .unwrap_or("")
        .parse()
        .map_err(|_| CodeError::BadClass)?;
    if !crate::talents::CLASSES.iter().any(|c| c.0 == class) {
        return Err(CodeError::BadClass);
    }
    let ranks: Ranks = parts
        .map(|t| t.bytes().map(|b| b - b'0').collect())
        .collect();
    if ranks.len() > 3 {
        return Err(CodeError::TooManyTabs);
    }
    Ok(Code {
        class_id: class,
        level,
        ranks,
    })
}

/// The code's ranks laid over `tree` (padded with zeros); refused when it names talents or ranks the tree lacks.
pub fn fit(code: &Code, tree: &ClassTalents) -> Result<Ranks, CodeError> {
    if code.class_id != tree.class_id || code.ranks.len() > tree.tabs.len() {
        return Err(CodeError::DoesNotFit);
    }
    tree.tabs
        .iter()
        .enumerate()
        .map(|(i, tab)| {
            let given = code.ranks.get(i).map_or(&[][..], Vec::as_slice);
            if given.len() > tab.talents.len()
                || given
                    .iter()
                    .zip(&tab.talents)
                    .any(|(&r, t)| usize::from(r) > t.ranks.len())
            {
                return Err(CodeError::DoesNotFit);
            }
            Ok((0..tab.talents.len())
                .map(|k| given.get(k).copied().unwrap_or(0))
                .collect())
        })
        .collect()
}

pub fn empty(tree: &ClassTalents) -> Ranks {
    tree.tabs.iter().map(|t| vec![0; t.talents.len()]).collect()
}

/// Points available at `level`.
pub fn budget(tree: &ClassTalents, level: u32) -> u32 {
    tree.budget
        .get(level as usize)
        .copied()
        .unwrap_or_else(|| *tree.budget.last().unwrap_or(&0))
}

/// Points spent in tab `tab` on talents gated below `below` (u32::MAX = all).
pub fn tab_points(tree: &ClassTalents, ranks: &Ranks, tab: usize, below: u32) -> u32 {
    tree.tabs[tab]
        .talents
        .iter()
        .zip(&ranks[tab])
        .filter(|(t, _)| t.points < below)
        .map(|(t, &r)| t.cost * u32::from(r))
        .sum()
}

pub fn spent(tree: &ClassTalents, ranks: &Ranks) -> u32 {
    (0..tree.tabs.len())
        .map(|t| tab_points(tree, ranks, t, u32::MAX))
        .sum()
}

fn rank_of(tree: &ClassTalents, ranks: &Ranks, id: u32) -> u32 {
    for (tab, r) in tree.tabs.iter().zip(ranks) {
        if let Some(i) = tab.talents.iter().position(|t| t.id == id) {
            return u32::from(r[i]);
        }
    }
    0
}

/// The gates of holding any rank of `t` (in tab `tab`), apart from the points left.
fn gates(
    tree: &ClassTalents,
    ranks: &Ranks,
    level: u32,
    tab: usize,
    t: &Talent,
) -> Result<(), Block> {
    if level < t.level {
        return Err(Block::Level(t.level));
    }
    if t.points > 0 && tab_points(tree, ranks, tab, t.points) < t.points {
        return Err(Block::TabPoints(t.points));
    }
    for req in &t.requires {
        if rank_of(tree, ranks, req.id) < req.rank {
            return Err(Block::Requires(req.id, req.rank));
        }
    }
    Ok(())
}

pub fn can_add(
    tree: &ClassTalents,
    ranks: &Ranks,
    level: u32,
    tab: usize,
    idx: usize,
) -> Result<(), Block> {
    let t = &tree.tabs[tab].talents[idx];
    if usize::from(ranks[tab][idx]) >= t.ranks.len() {
        return Err(Block::MaxRank);
    }
    gates(tree, ranks, level, tab, t)?;
    if spent(tree, ranks) + t.cost > budget(tree, level) {
        return Err(Block::NoPoints);
    }
    Ok(())
}

/// A rank can go when the build without it is still valid (nothing above it loses its tab points or prerequisite).
pub fn can_remove(tree: &ClassTalents, ranks: &Ranks, level: u32, tab: usize, idx: usize) -> bool {
    if ranks[tab][idx] == 0 {
        return false;
    }
    let mut after = ranks.clone();
    after[tab][idx] -= 1;
    validate(tree, &after, level).is_ok()
}

/// Every held talent passes its gates and the points fit the budget; Err names the first that does not.
pub fn validate(
    tree: &ClassTalents,
    ranks: &Ranks,
    level: u32,
) -> Result<(), (usize, usize, Block)> {
    for (ti, tab) in tree.tabs.iter().enumerate() {
        for (i, t) in tab.talents.iter().enumerate() {
            let r = ranks[ti][i];
            if r == 0 {
                continue;
            }
            if usize::from(r) > t.ranks.len() {
                return Err((ti, i, Block::MaxRank));
            }
            gates(tree, ranks, level, ti, t).map_err(|b| (ti, i, b))?;
        }
    }
    if spent(tree, ranks) > budget(tree, level) {
        return Err((0, 0, Block::NoPoints));
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::talents::{Rank, Require, Tab, stock_budget};

    fn talent(id: u32, row: u32, col: u32, max: usize, requires: &[(u32, u32)]) -> Talent {
        Talent {
            id,
            row,
            col,
            name: format!("T{id}"),
            icon: 0,
            level: 10 + 5 * row,
            points: 5 * row,
            cost: 1,
            ability: false,
            requires: requires
                .iter()
                .map(|&(id, rank)| Require { id, rank })
                .collect(),
            ranks: (0..max)
                .map(|k| Rank {
                    spell: id * 10 + k as u32,
                    text: String::new(),
                })
                .collect(),
        }
    }

    /// Tab 0: 1 (r0, 5 ranks), 2 (r0, 5), 3 (r1, 5), 4 (r2, 1, needs 3 at 5), 5 (r2, 3), 6 (r10, 1)
    /// Tab 1: 11 (r0, 5), 12 (r1, 3); Tab 2: 21 (r0, 5)
    fn tree() -> ClassTalents {
        let tab = |id, talents| Tab {
            id,
            name: format!("Tab{id}"),
            icon: 0,
            background: String::new(),
            talents,
        };
        ClassTalents {
            class_id: 1,
            class: "warrior".into(),
            name: "Warrior".into(),
            source: "reborn".into(),
            max_level: 60,
            budget: stock_budget(),
            tabs: vec![
                tab(
                    161,
                    vec![
                        talent(1, 0, 0, 5, &[]),
                        talent(2, 0, 1, 5, &[]),
                        talent(3, 1, 0, 5, &[]),
                        talent(4, 2, 0, 1, &[(3, 5)]),
                        talent(5, 2, 1, 3, &[]),
                        talent(6, 10, 1, 1, &[]),
                    ],
                ),
                tab(
                    164,
                    vec![talent(11, 0, 0, 5, &[]), talent(12, 1, 0, 3, &[])],
                ),
                tab(163, vec![talent(21, 0, 0, 5, &[])]),
            ],
        }
    }

    #[test]
    fn code_round_trips() {
        let t = tree();
        let mut r = empty(&t);
        assert_eq!(encode(1, 60, &r), "1");
        r[0][0] = 5;
        r[0][2] = 3;
        assert_eq!(encode(1, 60, &r), "1-503");
        r[2][0] = 2;
        assert_eq!(encode(1, 60, &r), "1-503--2");
        assert_eq!(encode(1, 45, &r), "1-503--2.45");
        let c = decode("1-503--2.45").unwrap();
        assert_eq!((c.class_id, c.level), (1, 45));
        assert_eq!(c.ranks, vec![vec![5, 0, 3], vec![], vec![2]]);
        assert_eq!(fit(&c, &t).unwrap(), r);
        assert_eq!(decode(" 11-0 ").unwrap().class_id, 11, "trimmed; druid");
        assert_eq!(
            decode("8--0532.40").unwrap().ranks,
            vec![vec![], vec![0, 5, 3, 2]]
        );
        assert_eq!(
            decode("1").unwrap(),
            Code {
                class_id: 1,
                level: 60,
                ranks: vec![]
            }
        );
    }

    #[test]
    fn code_rejects_bad_input() {
        use CodeError::*;
        for (code, err) in [
            ("", Empty),
            ("1-5a", BadChar),
            ("1-5 5", BadChar),
            ("x", BadChar),
            ("6-55", BadClass),
            ("10", BadClass),
            ("-55", BadClass),
            ("1-5.9", BadLevel),
            ("1-5.61", BadLevel),
            ("1-5.045", BadLevel),
            ("1-5.", BadLevel),
            ("1-5.4.5", BadLevel),
            ("1-1-1-1-1", TooManyTabs),
        ] {
            assert_eq!(decode(code), Err(err), "{code}");
        }
        assert_eq!(
            decode(&format!("1-{}", "1".repeat(MAX_CODE_LEN))),
            Err(TooLong)
        );
        let t = tree();
        assert_eq!(
            fit(&decode("1-0000006").unwrap(), &t),
            Err(DoesNotFit),
            "more talents than the tab"
        );
        assert_eq!(
            fit(&decode("1-0002").unwrap(), &t),
            Err(DoesNotFit),
            "rank above max"
        );
        assert_eq!(
            fit(&decode("2-5").unwrap(), &t),
            Err(DoesNotFit),
            "other class"
        );
    }

    #[test]
    fn point_rules() {
        let t = tree();
        let mut r = empty(&t);
        assert_eq!(
            (
                budget(&t, 9),
                budget(&t, 10),
                budget(&t, 60),
                budget(&t, 99)
            ),
            (0, 1, 51, 51)
        );
        // level 10: one point, row 0 only
        assert_eq!(can_add(&t, &r, 10, 0, 0), Ok(()));
        assert_eq!(can_add(&t, &r, 9, 0, 0), Err(Block::Level(10)));
        assert_eq!(
            can_add(&t, &r, 60, 0, 2),
            Err(Block::TabPoints(5)),
            "row 1 needs 5 in the tab"
        );
        r[0][0] = 4;
        assert_eq!(can_add(&t, &r, 60, 0, 2), Err(Block::TabPoints(5)));
        r[0][1] = 1;
        assert_eq!(can_add(&t, &r, 60, 0, 2), Ok(()));
        assert_eq!(can_add(&t, &r, 14, 0, 2), Err(Block::Level(15)));
        assert_eq!(
            can_add(&t, &r, 13, 0, 0),
            Err(Block::NoPoints),
            "level 13 = 4 points, 5 spent"
        );
        r[0][0] = 5;
        assert_eq!(can_add(&t, &r, 60, 0, 0), Err(Block::MaxRank));
        // row 1 points do not count for row 1, they do for row 2
        r[0][0] = 4;
        r[0][2] = 5;
        assert_eq!(can_add(&t, &r, 60, 0, 4), Ok(()), "4+1+5 = 10 below row 2");
        assert_eq!(can_add(&t, &r, 60, 0, 3), Ok(()), "prerequisite 3 at 5");
        r[0][2] = 4;
        r[0][0] = 5;
        assert_eq!(can_add(&t, &r, 60, 0, 3), Err(Block::Requires(3, 5)));
        // removing: a rank that row 2 depends on cannot go; a top-row rank can
        r[0][2] = 5;
        r[0][3] = 1;
        assert!(validate(&t, &r, 60).is_ok());
        assert!(!can_remove(&t, &r, 60, 0, 2), "prerequisite of 4");
        assert!(can_remove(&t, &r, 60, 0, 0), "4+1+5 = 10 still below row 2");
        assert!(can_remove(&t, &r, 60, 0, 3));
        assert!(!can_remove(&t, &r, 60, 1, 0), "nothing there");
        r[0][1] = 0;
        assert!(!can_remove(&t, &r, 60, 0, 0), "4 < 5 below row 1");
        r[0][3] = 0;
        assert!(!can_remove(&t, &r, 60, 0, 0), "row 1 still holds 5");
        assert!(can_remove(&t, &r, 60, 0, 2), "nothing in row 2 any more");
        // tabs are independent
        r[1][0] = 5;
        assert_eq!(can_add(&t, &r, 60, 1, 1), Ok(()));
        assert_eq!(spent(&t, &r), 5 + 5 + 5);
        // the 51st point: the bottom row needs 50 in the tab and level 60
        let mut deep = empty(&t);
        deep[0] = vec![5, 5, 5, 1, 3, 0];
        assert_eq!(tab_points(&t, &deep, 0, u32::MAX), 19);
        assert_eq!(can_add(&t, &deep, 60, 0, 5), Err(Block::TabPoints(50)));
        // validate reports level and budget problems of an imported code
        let mut r2 = empty(&t);
        r2[0][2] = 1;
        assert_eq!(validate(&t, &r2, 60), Err((0, 2, Block::TabPoints(5))));
        let mut r3 = empty(&t);
        r3[0][0] = 5;
        r3[0][1] = 5;
        assert_eq!(
            validate(&t, &r3, 18),
            Err((0, 0, Block::NoPoints)),
            "10 points at level 18 (9 available)"
        );
        assert!(validate(&t, &r3, 19).is_ok());
    }
}
