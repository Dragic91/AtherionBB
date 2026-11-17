// Talent Builder rules + build code (mirror of bb-model talentcalc.rs; the same cases as its Rust tests).
// Runs under plain Node (type stripping): `npm test` in engine-ts.
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  canAddTalent as add,
  canRemoveTalent as remove,
  decodeTalents,
  emptyTalents,
  encodeTalents,
  fitTalents,
  levelNeeded,
  tabPoints,
  talentBlockText,
  talentBudget,
  talentSplit,
  talentsSpent,
  validateTalents,
} from "../src/facade/talents.ts";
import { parseDeepLink } from "../src/facade/deeplink.ts";
import type { TalentNode, TalentTree } from "../src/facade/types.ts";

function talent(id: number, row: number, col: number, max: number, requires: [number, number][] = []): TalentNode {
  return {
    id, row, col, name: `T${id}`, icon: 0, level: 10 + 5 * row, points: 5 * row, cost: 1, ability: false,
    requires: requires.map(([id, rank]) => ({ id, rank })),
    ranks: Array.from({ length: max }, (_, k) => ({ spell: id * 10 + k, text: "" })),
  };
}

/** Tab 0: 1 (r0, 5), 2 (r0, 5), 3 (r1, 5), 4 (r2, 1, needs 3 at 5), 5 (r2, 3), 6 (r10, 1); tab 1: 11 (r0, 5), 12 (r1, 3); tab 2: 21 (r0, 5) */
function tree(): TalentTree {
  const tab = (id: number, talents: TalentNode[]) => ({ id, name: `Tab${id}`, icon: 0, background: "", talents });
  return {
    classId: 1, class: "warrior", name: "Warrior", source: "reborn", maxLevel: 60,
    budget: Array.from({ length: 61 }, (_, l) => Math.max(0, l - 9)),
    tabs: [
      tab(161, [talent(1, 0, 0, 5), talent(2, 0, 1, 5), talent(3, 1, 0, 5), talent(4, 2, 0, 1, [[3, 5]]), talent(5, 2, 1, 3), talent(6, 10, 1, 1)]),
      tab(164, [talent(11, 0, 0, 5), talent(12, 1, 0, 3)]),
      tab(163, [talent(21, 0, 0, 5)]),
    ],
  };
}

test("build code round trips", () => {
  const t = tree();
  const r = emptyTalents(t);
  assert.equal(encodeTalents(1, 60, r), "1");
  r[0][0] = 5;
  r[0][2] = 3;
  assert.equal(encodeTalents(1, 60, r), "1-503");
  r[2][0] = 2;
  assert.equal(encodeTalents(1, 60, r), "1-503--2");
  assert.equal(encodeTalents(1, 45, r), "1-503--2.45");
  const c = decodeTalents("1-503--2.45");
  assert.deepEqual(c, { classId: 1, level: 45, ranks: [[5, 0, 3], [], [2]] });
  assert.deepEqual(fitTalents(c as Exclude<typeof c, string>, t), r);
  assert.equal((decodeTalents(" 11-0 ") as { classId: number }).classId, 11);
  assert.deepEqual((decodeTalents("8--0532.40") as { ranks: number[][] }).ranks, [[], [0, 5, 3, 2]]);
  assert.deepEqual(decodeTalents("1"), { classId: 1, level: 60, ranks: [] });
});

test("build code rejects bad input", () => {
  for (const [code, err] of [
    ["", "empty"], ["1-5a", "bad-char"], ["1-5 5", "bad-char"], ["x", "bad-char"], ["6-55", "bad-class"], ["10", "bad-class"],
    ["-55", "bad-class"], ["1-5.9", "bad-level"], ["1-5.61", "bad-level"], ["1-5.045", "bad-level"], ["1-5.", "bad-level"],
    ["1-5.4.5", "bad-level"], ["1-1-1-1-1", "too-many-tabs"],
  ]) assert.equal(decodeTalents(code), err, code);
  assert.equal(decodeTalents(`1-${"1".repeat(120)}`), "too-long");
  const t = tree();
  const fit = (c: string) => fitTalents(decodeTalents(c) as Exclude<ReturnType<typeof decodeTalents>, string>, t);
  assert.equal(fit("1-0000006"), "does-not-fit", "more talents than the tab");
  assert.equal(fit("1-0002"), "does-not-fit", "rank above max");
  assert.equal(fit("2-5"), "does-not-fit", "other class");
});

test("point rules", () => {
  const t = tree();
  const r = emptyTalents(t);
  assert.deepEqual([talentBudget(t, 9), talentBudget(t, 10), talentBudget(t, 60), talentBudget(t, 99)], [0, 1, 51, 51]);
  assert.equal(add(t, r, 10, 0, 0), null);
  assert.deepEqual(add(t, r, 9, 0, 0), { kind: "level", level: 10 });
  assert.deepEqual(add(t, r, 60, 0, 2), { kind: "tab-points", points: 5 }, "row 1 needs 5 in the tab");
  r[0][0] = 4;
  assert.deepEqual(add(t, r, 60, 0, 2), { kind: "tab-points", points: 5 });
  r[0][1] = 1;
  assert.equal(add(t, r, 60, 0, 2), null);
  assert.deepEqual(add(t, r, 14, 0, 2), { kind: "level", level: 15 });
  assert.deepEqual(add(t, r, 13, 0, 0), { kind: "no-points" }, "level 13 = 4 points, 5 spent");
  r[0][0] = 5;
  assert.deepEqual(add(t, r, 60, 0, 0), { kind: "max-rank" });
  r[0][0] = 4;
  r[0][2] = 5;
  assert.equal(add(t, r, 60, 0, 4), null, "4+1+5 = 10 below row 2");
  assert.equal(add(t, r, 60, 0, 3), null, "prerequisite 3 at 5");
  r[0][2] = 4;
  r[0][0] = 5;
  assert.deepEqual(add(t, r, 60, 0, 3), { kind: "requires", id: 3, rank: 5 });
  r[0][2] = 5;
  r[0][3] = 1;
  assert.equal(validateTalents(t, r, 60), null);
  assert.equal(remove(t, r, 60, 0, 2), false, "prerequisite of 4");
  assert.equal(remove(t, r, 60, 0, 0), true, "4+1+5 = 10 still below row 2");
  assert.equal(remove(t, r, 60, 0, 3), true);
  assert.equal(remove(t, r, 60, 1, 0), false, "nothing there");
  r[0][1] = 0;
  assert.equal(remove(t, r, 60, 0, 0), false, "4 < 5 below row 1");
  r[0][3] = 0;
  assert.equal(remove(t, r, 60, 0, 0), false, "row 1 still holds 5");
  assert.equal(remove(t, r, 60, 0, 2), true, "nothing in row 2 any more");
  r[1][0] = 5;
  assert.equal(add(t, r, 60, 1, 1), null);
  assert.equal(talentsSpent(t, r), 15);
  assert.equal(talentSplit(t, r), "10/5/0");
  const deep = emptyTalents(t);
  deep[0] = [5, 5, 5, 1, 3, 0];
  assert.equal(tabPoints(t, deep, 0), 19);
  assert.deepEqual(add(t, deep, 60, 0, 5), { kind: "tab-points", points: 50 });
  const r2 = emptyTalents(t);
  r2[0][2] = 1;
  assert.deepEqual(validateTalents(t, r2, 60), { tab: 0, idx: 2, block: { kind: "tab-points", points: 5 } });
  const r3 = emptyTalents(t);
  r3[0][0] = 5;
  r3[0][1] = 5;
  assert.deepEqual(validateTalents(t, r3, 18), { tab: -1, idx: -1, block: { kind: "no-points" } }, "10 points at level 18");
  assert.equal(validateTalents(t, r3, 19), null);
  assert.equal(levelNeeded(t, r3), 19);
  assert.equal(levelNeeded(t, emptyTalents(t)), 10);
});

test("block texts", () => {
  const t = tree();
  assert.equal(talentBlockText(t, 0, { kind: "tab-points", points: 10 }), "Requires 10 points in Tab161");
  assert.equal(talentBlockText(t, 0, { kind: "requires", id: 3, rank: 5 }), "Requires 5 points in T3");
  assert.equal(talentBlockText(t, 0, { kind: "requires", id: 4, rank: 1 }), "Requires T4");
  assert.equal(talentBlockText(t, 0, { kind: "level", level: 25 }), "Requires level 25");
});

test("atherion://talents/<code> (same cases as src-tauri deeplink.rs)", () => {
  assert.deepEqual(parseDeepLink("atherion://talents/1-3052-55.45"), { kind: "talents", code: "1-3052-55.45" });
  assert.deepEqual(parseDeepLink("atherion://talents/11/"), { kind: "talents", code: "11" });
  for (const c of ["", "6-55", "1-5a", "1-5.61", "1-1-1-1-1", "1%2D5", "1-5/x"]) assert.equal(parseDeepLink(`atherion://talents/${c}`), null, c);
  assert.equal(parseDeepLink("atherion://talents"), null);
  assert.equal(parseDeepLink(`atherion://talents/1-${"5".repeat(120)}`), null);
  // the deep-link regex agrees with decodeTalents
  for (const c of ["1", "1-35", "8--0532.40", "1-5.10", "1-5.59", "2---", "1-5.9", "1-5.045", "9-1-1-1-1", "12", "1-5.60"]) {
    assert.equal(parseDeepLink(`atherion://talents/${c}`) !== null, typeof decodeTalents(c) !== "string", c);
  }
});
