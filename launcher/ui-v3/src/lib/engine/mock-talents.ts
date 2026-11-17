// Mock Talent Builder trees (`npm run dev` / `npm run build:mock`). Invented names and text, no client data (D-032):
// the real trees are read from the player's own client by the shell (src-tauri/src/model.rs `talent_data`).
// One small layout for every class: three trees of 9 talents with a prerequisite, an ability and a deep talent.
import type { TalentNode, TalentTree } from "$engine/facade/types";
import { TALENT_CLASSES } from "$engine/facade/talents";

const TABS = ["Valor", "Ember", "Bulwark"];
// [row, col, name, ranks, text with {v} = value per rank, ability, requires (index in the tab), required rank]
type Spec = [number, number, string, number, string, boolean?, number?, number?];
const NODES: Spec[] = [
  [0, 0, "Keen Focus", 5, "Increases your critical strike chance by {v}%.", false],
  [0, 1, "Steady Hands", 3, "Reduces the cost of your basic abilities by {v}.", false],
  [0, 2, "Second Breath", 2, "Restores {v}% of your health when you drop below 30% health.", false],
  [1, 1, "Tempered Will", 5, "Increases your Stamina by {v}%.", false],
  [1, 2, "Quick Recovery", 3, "Reduces the cooldown of your defensive abilities by {v} sec.", false],
  [2, 1, "Rising Tide", 1, "Unleashes a burst of power that deals 120% weapon damage to all nearby enemies.", true, 3, 5],
  [3, 0, "Long Reach", 2, "Increases the range of your attacks by {v} yards.", false],
  [3, 2, "Battle Rhythm", 3, "Your attacks have a {v}% chance to grant an extra attack.", false, 4, 3],
  [10, 1, "Final Form", 1, "Transforms you for 20 sec, increasing all damage you deal by 15%.", true],
];

function node(tab: number, i: number, s: Spec): TalentNode {
  const [row, col, name, ranks, text, ability, req, reqRank] = s;
  const id = 9000 + tab * 100 + i;
  return {
    id,
    row,
    col,
    name,
    icon: 0,
    level: 10 + 5 * row,
    points: 5 * row,
    cost: 1,
    ability: !!ability,
    requires: req === undefined ? [] : [{ id: 9000 + tab * 100 + req, rank: reqRank ?? 1 }],
    ranks: Array.from({ length: ranks }, (_, k) => ({ spell: id * 10 + k, text: text.replace("{v}", String((k + 1) * (ranks > 3 ? 1 : 2))) })),
  };
}

export function mockTalentTree(classId: number): TalentTree | null {
  const c = TALENT_CLASSES.find((x) => x.id === classId);
  if (!c) return null;
  return {
    classId,
    class: c.token,
    name: c.name,
    source: "reborn",
    maxLevel: 60,
    budget: Array.from({ length: 61 }, (_, l) => Math.max(0, l - 9)),
    tabs: TABS.map((name, t) => ({ id: 900 + t, name, icon: 0, background: "", talents: NODES.map((s, i) => node(t, i, s)) })),
  };
}
