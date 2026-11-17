//! Spell names and tooltip text from the player's Spell.dbc (3.3.5a, 234 fields), with the common `$` tokens
//! resolved from the spell's own fields: `$s1` `$m1` `$M1` (effect value), `$o1` (total over time), `$t1` (tick
//! period), `$d` (duration), `$a1` (radius), `$r` (range), `$h` (proc chance), `$n` (charges), `$u` (stacks),
//! `$x1` (chain targets), `$q1` (misc value), `$b1` (points per combo point), `$e1` (multiplier), `$12345s1`
//! (another spell's value), `$/1000;s1` and `$*2;s1` (scaled), `${...}` (simple arithmetic), `$lsingular:plural;`,
//! `$gmale:female;`, `$?cond[a][b]` (the "otherwise" text) and `$@spelldesc12345`. Anything else stays as written,
//! so an unknown token is still readable.

use std::collections::HashMap;

use crate::dbc::{Dbc, Record};

/// Spell.dbc field positions (build 12340). The Ascension client keeps this layout (234 fields), checked against
/// the real client by `tests/real_client.rs`.
pub mod field {
    pub const ID: usize = 0;
    pub const PROC_CHANCE: usize = 35;
    pub const PROC_CHARGES: usize = 36;
    pub const DURATION: usize = 40;
    pub const RANGE: usize = 46;
    pub const STACK: usize = 49;
    pub const DIE_SIDES: usize = 74;
    pub const BASE_POINTS: usize = 80;
    pub const RADIUS: usize = 92;
    pub const AMPLITUDE: usize = 98;
    pub const MULTIPLE_VALUE: usize = 101;
    pub const CHAIN_TARGETS: usize = 104;
    pub const MISC_VALUE: usize = 110;
    pub const POINTS_PER_COMBO: usize = 119;
    pub const ICON: usize = 133;
    pub const NAME: usize = 136;
    pub const RANK: usize = 153;
    pub const DESCRIPTION: usize = 170;
    pub const TOOLTIP: usize = 187;
}

/// Spell.dbc plus the small tables its tokens point into. Spell.dbc is large (about 200 MB in the Ascension
/// client): build what you need, then drop the book.
pub struct SpellBook {
    spells: Dbc,
    index: HashMap<u32, usize>,
    /// SpellDuration id -> base duration in ms (-1 = until cancelled)
    durations: HashMap<u32, i32>,
    /// SpellRadius id -> yards
    radius: HashMap<u32, f32>,
    /// SpellRange id -> max (hostile) range in yards
    range: HashMap<u32, f32>,
}

#[derive(Debug, Clone, Copy, PartialEq)]
enum Val {
    Num(f64),
    Range(f64, f64),
    /// a duration in ms (formatted as text)
    Ms(f64),
}

impl SpellBook {
    /// `duration`, `radius`, `range`: SpellDuration (id, ms), SpellRadius (id, yards), SpellRange (id, min, min, max).
    pub fn new(
        spells: Dbc,
        duration: Option<&Dbc>,
        radius: Option<&Dbc>,
        range: Option<&Dbc>,
    ) -> SpellBook {
        let index = spells
            .iter()
            .enumerate()
            .map(|(i, r)| (r.u32(field::ID), i))
            .collect();
        let durations = duration
            .map(|d| d.iter().map(|r| (r.u32(0), r.i32(1))).collect())
            .unwrap_or_default();
        let radius = radius
            .map(|d| d.iter().map(|r| (r.u32(0), r.f32(1))).collect())
            .unwrap_or_default();
        let range = range
            .map(|d| d.iter().map(|r| (r.u32(0), r.f32(3))).collect())
            .unwrap_or_default();
        SpellBook {
            spells,
            index,
            durations,
            radius,
            range,
        }
    }

    pub fn len(&self) -> usize {
        self.index.len()
    }

    pub fn is_empty(&self) -> bool {
        self.index.is_empty()
    }

    fn get(&self, id: u32) -> Option<Record<'_>> {
        self.index.get(&id).and_then(|&i| self.spells.record(i))
    }

    pub fn contains(&self, id: u32) -> bool {
        self.index.contains_key(&id)
    }

    pub fn name(&self, id: u32) -> Option<&str> {
        self.get(id).map(|r| r.str(field::NAME))
    }

    /// SpellIcon id.
    pub fn icon(&self, id: u32) -> u32 {
        self.get(id).map_or(0, |r| r.u32(field::ICON))
    }

    /// The description (or, when it is empty, the aura tooltip) with its tokens resolved.
    pub fn text(&self, id: u32) -> String {
        self.text_depth(id, 0)
    }

    fn text_depth(&self, id: u32, depth: u8) -> String {
        let Some(r) = self.get(id) else {
            return String::new();
        };
        let raw = match r.str(field::DESCRIPTION) {
            "" => r.str(field::TOOLTIP),
            d => d,
        };
        self.resolve(id, raw, depth)
    }

    /// Resolves the `$` tokens of `text` as spell `id` would show them.
    pub fn resolve(&self, id: u32, text: &str, depth: u8) -> String {
        Resolver {
            book: self,
            id,
            depth,
            last: None,
        }
        .run(text)
    }

    fn duration_ms(&self, r: &Record) -> Option<f64> {
        self.durations
            .get(&r.u32(field::DURATION))
            .map(|&d| f64::from(d))
    }

    fn value(&self, id: u32, token: char, i: usize) -> Option<Val> {
        let r = self.get(id)?;
        let i = i.min(2);
        let effect = |r: &Record| {
            let bp = f64::from(r.i32(field::BASE_POINTS + i));
            let die = f64::from(r.i32(field::DIE_SIDES + i));
            let (lo, hi) = if die > 0.0 {
                (bp + 1.0, bp + die)
            } else {
                (bp, bp)
            };
            (lo.abs().min(hi.abs()), lo.abs().max(hi.abs()))
        };
        Some(match token {
            's' | 'S' => match effect(&r) {
                (lo, hi) if lo == hi => Val::Num(lo),
                (lo, hi) => Val::Range(lo, hi),
            },
            'm' => Val::Num(effect(&r).0),
            'M' => Val::Num(effect(&r).1),
            'o' | 'O' => {
                let amp = f64::from(r.u32(field::AMPLITUDE + i));
                let dur = self.duration_ms(&r)?;
                if amp <= 0.0 || dur <= 0.0 {
                    return None;
                }
                Val::Num(effect(&r).0 * (dur / amp).floor())
            }
            't' | 'T' => Val::Num(f64::from(r.u32(field::AMPLITUDE + i)) / 1000.0),
            'd' | 'D' => Val::Ms(self.duration_ms(&r)?),
            'a' | 'A' => Val::Num(f64::from(*self.radius.get(&r.u32(field::RADIUS + i))?)),
            'r' | 'R' => Val::Num(f64::from(*self.range.get(&r.u32(field::RANGE))?)),
            'h' | 'H' => Val::Num(f64::from(r.u32(field::PROC_CHANCE))),
            'n' | 'N' => Val::Num(f64::from(r.u32(field::PROC_CHARGES))),
            'u' | 'U' => Val::Num(f64::from(r.u32(field::STACK))),
            'x' | 'X' => Val::Num(f64::from(r.u32(field::CHAIN_TARGETS + i))),
            'q' | 'Q' => Val::Num(f64::from(r.i32(field::MISC_VALUE + i)).abs()),
            'b' | 'B' => Val::Num(f64::from(r.f32(field::POINTS_PER_COMBO + i)).abs()),
            'e' | 'E' => Val::Num(f64::from(r.f32(field::MULTIPLE_VALUE + i))),
            _ => return None,
        })
    }
}

/// `12`, `1.5` (one decimal at most, no trailing zero).
pub fn num(v: f64) -> String {
    let r = (v * 10.0).round() / 10.0;
    if (r - r.round()).abs() < 1e-9 {
        format!("{}", r.round() as i64)
    } else {
        format!("{r:.1}")
    }
}

/// `30 sec`, `2 min`, `1.5 sec`, `1 hr`, `until cancelled`.
pub fn duration(ms: f64) -> String {
    if ms < 0.0 {
        return "until cancelled".into();
    }
    let s = ms / 1000.0;
    if s >= 3600.0 && (s % 3600.0) == 0.0 {
        let h = s / 3600.0;
        format!("{} hr{}", num(h), if h == 1.0 { "" } else { "s" })
    } else if s >= 60.0 && (s % 60.0) == 0.0 {
        format!("{} min", num(s / 60.0))
    } else {
        format!("{} sec", num(s))
    }
}

fn show(v: Val) -> String {
    match v {
        Val::Num(n) => num(n),
        Val::Range(a, b) => format!("{} to {}", num(a), num(b)),
        Val::Ms(ms) => duration(ms),
    }
}

fn scale(v: Val, k: f64) -> Val {
    match v {
        Val::Num(n) => Val::Num(n * k),
        Val::Range(a, b) => Val::Range(a * k, b * k),
        // a scaled duration is a number (`$/1000;d` style)
        Val::Ms(ms) => Val::Num(ms * k),
    }
}

struct Resolver<'a> {
    book: &'a SpellBook,
    id: u32,
    depth: u8,
    /// last number written (for `$l`)
    last: Option<f64>,
}

const TOKENS: &str = "sSmMoOtTdDaArRhHnNuUxXqQbBeE";

impl Resolver<'_> {
    fn run(&mut self, text: &str) -> String {
        let c: Vec<char> = text.chars().collect();
        let mut out = String::with_capacity(text.len());
        let mut i = 0;
        while i < c.len() {
            if c[i] != '$' {
                out.push(c[i]);
                i += 1;
                continue;
            }
            match self.token(&c, i + 1) {
                Some((s, next)) => {
                    out.push_str(&s);
                    i = next;
                }
                None => {
                    out.push('$');
                    i += 1;
                }
            }
        }
        out
    }

    fn put(&mut self, v: Val) -> String {
        if let Val::Num(n) | Val::Range(_, n) = v {
            self.last = Some(n);
        }
        show(v)
    }

    /// One token after a `$` at `i`: the text and the index after it.
    fn token(&mut self, c: &[char], i: usize) -> Option<(String, usize)> {
        let ch = *c.get(i)?;
        match ch {
            '{' => {
                let end = close(c, i, '{', '}')?;
                let inner: String = c[i + 1..end].iter().collect();
                let resolved = Resolver {
                    book: self.book,
                    id: self.id,
                    depth: self.depth,
                    last: None,
                }
                .run(&inner);
                let s = match eval(&resolved) {
                    Some(v) => self.put(Val::Num(v)),
                    None => resolved,
                };
                // `${...}.1` style precision suffixes are dropped
                let mut next = end + 1;
                if c.get(next) == Some(&'.') && c.get(next + 1).is_some_and(|d| d.is_ascii_digit())
                {
                    next += 2;
                }
                Some((s, next))
            }
            '?' => {
                // $?cond[a][b], $?cond[a]?cond2[b][c]: the last group = what a character without the condition sees
                let mut j = i + 1;
                let mut last = None;
                loop {
                    while j < c.len() && c[j] != '[' && c[j] != ' ' && c[j] != '\n' {
                        j += 1;
                    }
                    if c.get(j) != Some(&'[') {
                        break;
                    }
                    let end = close(c, j, '[', ']')?;
                    last = Some((j + 1, end));
                    j = end + 1;
                    match c.get(j) {
                        Some('[') => continue,
                        Some('?') => {
                            j += 1;
                            continue;
                        }
                        _ => break,
                    }
                }
                let (a, b) = last?;
                let inner: String = c[a..b].iter().collect();
                Some((self.run(&inner), j))
            }
            '@' => {
                let rest: String = c[i + 1..].iter().take(20).collect();
                for key in ["spelldesc", "spelltooltip"] {
                    if let Some(tail) = rest.strip_prefix(key) {
                        let digits: String =
                            tail.chars().take_while(char::is_ascii_digit).collect();
                        let id: u32 = digits.parse().ok()?;
                        let s = if self.depth < 2 {
                            self.book.text_depth(id, self.depth + 1)
                        } else {
                            String::new()
                        };
                        return Some((s, i + 1 + key.len() + digits.len()));
                    }
                }
                None
            }
            'l' | 'L' | 'g' | 'G' => {
                let end = (i + 1..c.len()).find(|&j| c[j] == ';')?;
                let body: String = c[i + 1..end].iter().collect();
                let (a, b) = body.split_once(':')?;
                let pick = if matches!(ch, 'g' | 'G') || self.last == Some(1.0) {
                    a
                } else {
                    b
                };
                Some((pick.to_string(), end + 1))
            }
            '/' | '*' => {
                let end = (i + 1..c.len().min(i + 12)).find(|&j| c[j] == ';')?;
                let k: f64 = c[i + 1..end].iter().collect::<String>().parse().ok()?;
                let (spell, tok, idx, next) = self.reference(c, end + 1)?;
                let v = self.book.value(spell, tok, idx)?;
                let k = if ch == '/' {
                    if k == 0.0 { return None } else { 1.0 / k }
                } else {
                    k
                };
                Some((self.put(scale(v, k)), next))
            }
            _ if ch.is_ascii_digit() || TOKENS.contains(ch) => {
                let (spell, tok, idx, next) = self.reference(c, i)?;
                let v = self.book.value(spell, tok, idx)?;
                Some((self.put(v), next))
            }
            _ => None,
        }
    }

    /// `[spellId]letter[1-3]` at `i` -> (spell, letter, effect index, next).
    fn reference(&self, c: &[char], i: usize) -> Option<(u32, char, usize, usize)> {
        let mut j = i;
        while j < c.len() && c[j].is_ascii_digit() && j - i < 8 {
            j += 1;
        }
        let spell = if j > i {
            c[i..j].iter().collect::<String>().parse().ok()?
        } else {
            self.id
        };
        let tok = *c.get(j).filter(|t| TOKENS.contains(**t))?;
        j += 1;
        let idx = match c.get(j) {
            Some(d @ '1'..='3') => {
                j += 1;
                d.to_digit(10).unwrap() as usize - 1
            }
            _ => 0,
        };
        Some((spell, tok, idx, j))
    }
}

/// Index of the bracket that closes the one at `open`.
fn close(c: &[char], open: usize, a: char, b: char) -> Option<usize> {
    let mut depth = 0;
    for (j, &ch) in c.iter().enumerate().skip(open) {
        if ch == a {
            depth += 1;
        } else if ch == b {
            depth -= 1;
            if depth == 0 {
                return Some(j);
            }
        }
    }
    None
}

/// `+ - * /` and parentheses over plain numbers; None for anything else.
fn eval(s: &str) -> Option<f64> {
    let t: Vec<char> = s.chars().filter(|c| !c.is_whitespace()).collect();
    if t.is_empty() {
        return None;
    }
    let mut p = 0;
    let v = expr(&t, &mut p)?;
    (p == t.len() && v.is_finite()).then_some(v)
}

fn expr(t: &[char], p: &mut usize) -> Option<f64> {
    let mut v = term(t, p)?;
    while let Some(&op @ ('+' | '-')) = t.get(*p) {
        *p += 1;
        let r = term(t, p)?;
        v = if op == '+' { v + r } else { v - r };
    }
    Some(v)
}

fn term(t: &[char], p: &mut usize) -> Option<f64> {
    let mut v = atom(t, p)?;
    while let Some(&op @ ('*' | '/')) = t.get(*p) {
        *p += 1;
        let r = atom(t, p)?;
        v = if op == '*' { v * r } else { v / r };
    }
    Some(v)
}

fn atom(t: &[char], p: &mut usize) -> Option<f64> {
    match t.get(*p)? {
        '(' => {
            *p += 1;
            let v = expr(t, p)?;
            (t.get(*p) == Some(&')')).then(|| *p += 1)?;
            Some(v)
        }
        '-' => {
            *p += 1;
            Some(-atom(t, p)?)
        }
        _ => {
            let start = *p;
            while *p < t.len() && (t[*p].is_ascii_digit() || t[*p] == '.') {
                *p += 1;
            }
            t[start..*p].iter().collect::<String>().parse().ok()
        }
    }
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;
    use crate::dbc::{Dbc, build};

    /// A Spell.dbc row (234 fields) with the given fields set and string offsets for name/description.
    pub(crate) fn spell_row(id: u32, set: &[(usize, u32)]) -> Vec<u32> {
        let mut r = vec![0u32; 234];
        r[field::ID] = id;
        for &(i, v) in set {
            r[i] = v;
        }
        r
    }

    fn book(rows: &[Vec<u32>], strings: &[u8]) -> SpellBook {
        let dur = Dbc::parse(build(
            4,
            &[
                vec![1, 10_000, 0, 10_000],
                vec![2, 120_000, 0, 0],
                vec![3, (-1i32) as u32, 0, 0],
            ],
            b"\0",
        ))
        .unwrap();
        let rad = Dbc::parse(build(4, &[vec![7, 8.0f32.to_bits(), 0, 0]], b"\0")).unwrap();
        let rng = Dbc::parse(build(5, &[vec![5, 0, 0, 30.0f32.to_bits(), 0]], b"\0")).unwrap();
        SpellBook::new(
            Dbc::parse(build(234, rows, strings)).unwrap(),
            Some(&dur),
            Some(&rad),
            Some(&rng),
        )
    }

    #[test]
    fn resolves_the_common_tokens() {
        let s = b"\0Rend\0Rank 1\0x\0";
        let rows = [
            spell_row(
                100,
                &[
                    (field::NAME, 1),
                    (field::BASE_POINTS, 4),
                    (field::DIE_SIDES, 1),
                    (field::BASE_POINTS + 1, (-11i32) as u32),
                    (field::DIE_SIDES + 1, 1),
                    (field::BASE_POINTS + 2, 9),
                    (field::DIE_SIDES + 2, 11),
                    (field::DURATION, 1),
                    (field::AMPLITUDE, 2000),
                    (field::RADIUS, 7),
                    (field::RANGE, 5),
                    (field::PROC_CHANCE, 15),
                    (field::STACK, 3),
                    (field::ICON, 245),
                ],
            ),
            spell_row(
                200,
                &[
                    (field::BASE_POINTS, 49),
                    (field::DIE_SIDES, 1),
                    (field::DURATION, 2),
                ],
            ),
            spell_row(300, &[(field::DURATION, 3)]),
        ];
        let b = book(&rows, s);
        let t = |text: &str| b.resolve(100, text, 0);
        assert_eq!(b.name(100), Some("Rend"));
        assert_eq!(b.icon(100), 245);
        assert_eq!(t("Deals $s1 damage"), "Deals 5 damage");
        assert_eq!(
            t("Reduces by $s2%."),
            "Reduces by 10%.",
            "negative base points read as their size"
        );
        assert_eq!(t("$s3 dmg"), "10 to 20 dmg", "die sides > 1 = a range");
        assert_eq!(t("$m3/$M3"), "10/20");
        assert_eq!(t("every $t1 sec for $d"), "every 2 sec for 10 sec");
        assert_eq!(t("$o1 total"), "25 total", "5 per tick x 5 ticks");
        assert_eq!(
            t("$a1 yd, $r yd, $h%, $u stacks"),
            "8 yd, 30 yd, 15%, 3 stacks"
        );
        assert_eq!(
            t("$200s1% for $200d"),
            "50% for 2 min",
            "another spell's values"
        );
        assert_eq!(t("$300d"), "until cancelled");
        assert_eq!(t("$/10;s3"), "1 to 2");
        assert_eq!(t("$/1000;200d sec"), "120 sec");
        assert_eq!(t("$*2;s1"), "10");
        assert_eq!(t("${$s1*3+1} and ${($s1+1)/4}"), "16 and 1.5");
        assert_eq!(
            t("$s1 $lpoint:points;, $u $lstack:stacks;"),
            "5 points, 3 stacks"
        );
        assert_eq!(t("$gHe:She; hits"), "He hits");
        assert_eq!(t("$?s12345[with glyph][$s1 base]"), "5 base");
        assert_eq!(t("$?a1[a]?a2[b][c]."), "c.");
        assert_eq!(
            t("${$m1*$<mult>} or $<mult> or $zz or 5$"),
            "5*$<mult> or $<mult> or $zz or 5$",
            "unknown tokens stay readable"
        );
        assert_eq!(t("$999s1 left"), "$999s1 left", "unknown spell");
        assert_eq!(t("Costs 20$"), "Costs 20$");
    }

    #[test]
    fn spelldesc_and_text_fallback() {
        // strings: 1 "A $s1 B" 9 "see $@spelldesc200" 28 "aura $s1"
        let s = b"\0A $s1 B\0see $@spelldesc200\0aura $s1\0";
        let rows = [
            spell_row(
                100,
                &[
                    (field::DESCRIPTION, 9),
                    (field::BASE_POINTS, 1),
                    (field::DIE_SIDES, 1),
                ],
            ),
            spell_row(
                200,
                &[
                    (field::DESCRIPTION, 1),
                    (field::BASE_POINTS, 6),
                    (field::DIE_SIDES, 1),
                ],
            ),
            spell_row(
                300,
                &[
                    (field::TOOLTIP, 28),
                    (field::BASE_POINTS, 2),
                    (field::DIE_SIDES, 1),
                ],
            ),
        ];
        let b = book(&rows, s);
        assert_eq!(b.text(100), "see A 7 B");
        assert_eq!(b.text(300), "aura 3", "empty description -> tooltip");
        assert_eq!(b.text(999), "");
        assert_eq!(b.len(), 3);
    }

    #[test]
    fn numbers_and_durations() {
        assert_eq!(
            (num(3.0), num(1.25), num(-2.0), num(0.04)),
            ("3".into(), "1.3".into(), "-2".into(), "0".into())
        );
        assert_eq!(duration(1500.0), "1.5 sec");
        assert_eq!(duration(60_000.0), "1 min");
        assert_eq!(duration(90_000.0), "90 sec");
        assert_eq!(duration(7_200_000.0), "2 hrs");
        assert_eq!(eval("1+2*3"), Some(7.0));
        assert_eq!(eval("(1+2)*3"), Some(9.0));
        assert_eq!(eval("2*x"), None);
        assert_eq!(eval("1/0"), None);
    }
}
