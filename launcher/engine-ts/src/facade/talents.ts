// Talent Builder rules and build code (pure). Mirror of bb-model `talentcalc` (launcher/crates/bb-model/src/
// talentcalc.rs): the UI runs these on every click, the shell uses the Rust copy for `atherion://talents/<code>`.
// Keep both in step; engine-ts/test/talents.test.ts and the Rust tests use the same cases.
//
// Rules (the server's Character Advancement checks): a rank needs the talent's level, `points` spent in the same tab
// on talents with a lower gate, every prerequisite at its rank, and a free point (budget[level]: 1 at 10 ... 51 at 60).
// Code: `<classId>[-<tab1>[-<tab2>[-<tab3>]]][.<level>]`, one digit (rank) per talent in tab order, trailing zeros and
// empty tabs dropped, level left out at 60. E.g. `1-35`, `8--0532.40`.
import type { TalentTree, TalentBlock } from "./types";

export const TALENT_MAX_LEVEL = 60;
export const TALENT_FIRST_LEVEL = 10;
export const TALENT_CODE_MAX = 120;
/** The 9 realm classes: id, token, name (same as bb-model `talents::CLASSES`). */
export const TALENT_CLASSES: { id: number; token: string; name: string }[] = [
  { id: 1, token: "warrior", name: "Warrior" },
  { id: 2, token: "paladin", name: "Paladin" },
  { id: 3, token: "hunter", name: "Hunter" },
  { id: 4, token: "rogue", name: "Rogue" },
  { id: 5, token: "priest", name: "Priest" },
  { id: 7, token: "shaman", name: "Shaman" },
  { id: 8, token: "mage", name: "Mage" },
  { id: 9, token: "warlock", name: "Warlock" },
  { id: 11, token: "druid", name: "Druid" },
];

/** Ranks per tab, in each tab's talent order. */
export type TalentRanks = number[][];

export interface TalentCode {
  classId: number;
  level: number;
  ranks: TalentRanks;
}

export type TalentCodeError = "empty" | "too-long" | "bad-char" | "bad-class" | "bad-level" | "too-many-tabs" | "does-not-fit";

export function encodeTalents(classId: number, level: number, ranks: TalentRanks): string {
  const tabs = ranks.map((t) => {
    let end = t.length;
    while (end > 0 && !t[end - 1]) end--;
    return t.slice(0, end).map((r) => String(Math.min(9, Math.max(0, r)))).join("");
  });
  while (tabs.length && !tabs[tabs.length - 1]) tabs.pop();
  let code = String(classId);
  for (const t of tabs) code += `-${t}`;
  if (level !== TALENT_MAX_LEVEL) code += `.${level}`;
  return code;
}

/** Syntax only; `fitTalents` lays the result over a class's trees. */
export function decodeTalents(input: string): TalentCode | TalentCodeError {
  const code = input.trim();
  if (!code) return "empty";
  if (code.length > TALENT_CODE_MAX) return "too-long";
  if (!/^[0-9.-]+$/.test(code)) return "bad-char";
  let body = code;
  let level = TALENT_MAX_LEVEL;
  const dot = code.indexOf(".");
  if (dot >= 0) {
    const l = code.slice(dot + 1);
    if (!/^[1-9][0-9]*$/.test(l)) return "bad-level";
    level = Number(l);
    if (level < TALENT_FIRST_LEVEL || level > TALENT_MAX_LEVEL) return "bad-level";
    body = code.slice(0, dot);
  }
  const parts = body.split("-");
  const cls = parts.shift() ?? "";
  if (!/^[0-9]+$/.test(cls) || !TALENT_CLASSES.some((c) => c.id === Number(cls))) return "bad-class";
  if (parts.length > 3) return "too-many-tabs";
  return { classId: Number(cls), level, ranks: parts.map((t) => [...t].map(Number)) };
}

export function fitTalents(code: TalentCode, tree: TalentTree): TalentRanks | "does-not-fit" {
  if (code.classId !== tree.classId || code.ranks.length > tree.tabs.length) return "does-not-fit";
  const out: TalentRanks = [];
  for (const [i, tab] of tree.tabs.entries()) {
    const given = code.ranks[i] ?? [];
    if (given.length > tab.talents.length || given.some((r, k) => r > tab.talents[k].ranks.length)) return "does-not-fit";
    out.push(tab.talents.map((_, k) => given[k] ?? 0));
  }
  return out;
}

export function emptyTalents(tree: TalentTree): TalentRanks {
  return tree.tabs.map((t) => t.talents.map(() => 0));
}

export function talentBudget(tree: TalentTree, level: number): number {
  return tree.budget[level] ?? tree.budget[tree.budget.length - 1] ?? 0;
}

/** Points in tab `tab` on talents gated below `below` (Infinity = all). */
export function tabPoints(tree: TalentTree, ranks: TalentRanks, tab: number, below = Infinity): number {
  let n = 0;
  tree.tabs[tab].talents.forEach((t, i) => {
    if (t.points < below) n += t.cost * (ranks[tab][i] ?? 0);
  });
  return n;
}

export function talentsSpent(tree: TalentTree, ranks: TalentRanks): number {
  return tree.tabs.reduce((n, _, i) => n + tabPoints(tree, ranks, i), 0);
}

export function rankOf(tree: TalentTree, ranks: TalentRanks, id: number): number {
  for (const [ti, tab] of tree.tabs.entries()) {
    const i = tab.talents.findIndex((t) => t.id === id);
    if (i >= 0) return ranks[ti][i] ?? 0;
  }
  return 0;
}

function gates(tree: TalentTree, ranks: TalentRanks, level: number, tab: number, idx: number): TalentBlock | null {
  const t = tree.tabs[tab].talents[idx];
  if (level < t.level) return { kind: "level", level: t.level };
  if (t.points > 0 && tabPoints(tree, ranks, tab, t.points) < t.points) return { kind: "tab-points", points: t.points };
  for (const r of t.requires) if (rankOf(tree, ranks, r.id) < r.rank) return { kind: "requires", id: r.id, rank: r.rank };
  return null;
}

/** null = the rank can be added. */
export function canAddTalent(tree: TalentTree, ranks: TalentRanks, level: number, tab: number, idx: number): TalentBlock | null {
  const t = tree.tabs[tab].talents[idx];
  if ((ranks[tab][idx] ?? 0) >= t.ranks.length) return { kind: "max-rank" };
  const g = gates(tree, ranks, level, tab, idx);
  if (g) return g;
  if (talentsSpent(tree, ranks) + t.cost > talentBudget(tree, level)) return { kind: "no-points" };
  return null;
}

export function canRemoveTalent(tree: TalentTree, ranks: TalentRanks, level: number, tab: number, idx: number): boolean {
  if (!ranks[tab][idx]) return false;
  const after = ranks.map((r) => r.slice());
  after[tab][idx]--;
  return validateTalents(tree, after, level) === null;
}

/** null = valid; otherwise the first talent that breaks a rule (tab -1 = over the budget). */
export function validateTalents(tree: TalentTree, ranks: TalentRanks, level: number): { tab: number; idx: number; block: TalentBlock } | null {
  for (const [ti, tab] of tree.tabs.entries()) {
    for (const [i, t] of tab.talents.entries()) {
      const r = ranks[ti][i] ?? 0;
      if (!r) continue;
      if (r > t.ranks.length) return { tab: ti, idx: i, block: { kind: "max-rank" } };
      const g = gates(tree, ranks, level, ti, i);
      if (g) return { tab: ti, idx: i, block: g };
    }
  }
  if (talentsSpent(tree, ranks) > talentBudget(tree, level)) return { tab: -1, idx: -1, block: { kind: "no-points" } };
  return null;
}

/** The lowest level a build needs (its points and its talents' levels); null when no level up to 60 fits. */
export function levelNeeded(tree: TalentTree, ranks: TalentRanks): number | null {
  for (let l = TALENT_FIRST_LEVEL; l <= TALENT_MAX_LEVEL; l++) if (validateTalents(tree, ranks, l) === null) return l;
  return null;
}

/** "31/20/0" */
export function talentSplit(tree: TalentTree, ranks: TalentRanks): string {
  return tree.tabs.map((_, i) => tabPoints(tree, ranks, i)).join("/");
}

/** A sentence for a blocked rank (tooltips). */
export function talentBlockText(tree: TalentTree, tab: number, b: TalentBlock): string {
  switch (b.kind) {
    case "max-rank":
      return "Maximum rank";
    case "level":
      return `Requires level ${b.level}`;
    case "tab-points":
      return `Requires ${b.points} points in ${tree.tabs[tab].name}`;
    case "requires": {
      const t = tree.tabs.flatMap((x) => x.talents).find((x) => x.id === b.id);
      const name = t?.name ?? `talent ${b.id}`;
      return t && t.ranks.length > 1 ? `Requires ${b.rank} point${b.rank > 1 ? "s" : ""} in ${name}` : `Requires ${name}`;
    }
    case "no-points":
      return "No talent points left";
  }
}

export function talentCodeErrorText(e: TalentCodeError): string {
  return {
    empty: "Paste a build code first.",
    "too-long": "That build code is too long.",
    "bad-char": "A build code has only digits, - and .",
    "bad-class": "That build code names no class of Atherion.",
    "bad-level": "The level in that build code is not 10 to 60.",
    "too-many-tabs": "That build code has more than three trees.",
    "does-not-fit": "That build code does not fit these talent trees (another client version?).",
  }[e];
}
