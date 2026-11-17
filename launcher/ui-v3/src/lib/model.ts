// Armory 3D: an armory character -> the shell's `bbmodel` URL (src-tauri/src/model.rs). The GLB is built on the
// player's PC from their own client (D-032); this file only names the look.
import type { ArmoryResult } from "$lib/engine";

/** ChrRaces ids (bb-model `dress::race_id`). */
const RACES: Record<string, number> = {
  human: 1, orc: 2, dwarf: 3, nightelf: 4, undead: 5, scourge: 5, forsaken: 5, tauren: 6, gnome: 7, troll: 8, bloodelf: 10, draenei: 11,
};

/** Armory slot names (bb-api `slot_name`, plus the mock's) -> `items=` keys. Rings, trinkets, neck and ranged draw nothing. */
const SLOTS: Record<string, string> = {
  head: "head", shoulder: "shoulders", shoulders: "shoulders", shirt: "shirt", chest: "chest", waist: "waist", legs: "legs",
  feet: "feet", wrist: "wrists", wrists: "wrists", hands: "hands", back: "back", "main hand": "mainhand", "two-hand": "mainhand",
  "off hand": "offhand", tabard: "tabard",
};

/** Item icon from the player's own client (bbmodel scheme, ItemDisplayInfo -> Interface\Icons), or null. */
export function itemIconUrl(displayId: number | undefined | null): string | null {
  return displayId && displayId > 0 ? `http://bbmodel.localhost/icon/${displayId}.png` : null;
}

/** Svelte action for a client item icon: while the shell is still opening the client (503), retry every 3 s
 *  (at most 20 times), then show the unknown-item icon. */
export function clientIcon(img: HTMLImageElement, fallback: string) {
  let tries = 0;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const onLoad = () => (img.style.visibility = "");
  const onError = () => {
    if (!img.src.startsWith("http://bbmodel.localhost/")) return;
    // no broken-image frame while the shell is still opening the client
    img.style.visibility = "hidden";
    if (tries++ >= 20) {
      img.src = fallback;
      return;
    }
    const base = img.src.split("?")[0];
    timer = setTimeout(() => (img.src = `${base}?r=${tries}`), 3000);
  };
  img.addEventListener("error", onError);
  img.addEventListener("load", onLoad);
  return { destroy: () => { img.removeEventListener("error", onError); img.removeEventListener("load", onLoad); clearTimeout(timer); } };
}

/** item_template.InventoryType -> `items=` slot key (the dressing room); null for what the 3D view does not draw. */
const INVTYPE_SLOT: Record<number, string> = {
  1: "head", 3: "shoulders", 4: "shirt", 5: "chest", 20: "chest", 6: "waist", 7: "legs", 8: "feet", 9: "wrists", 10: "hands",
  16: "back", 19: "tabard", 13: "mainhand", 17: "mainhand", 21: "mainhand", 14: "offhand", 22: "offhand", 23: "offhand",
};
export const tryOnSlot = (inventoryType: number) => INVTYPE_SLOT[inventoryType] ?? null;

/** Playable races of the dressing room (ChrRaces id, i18n race key). */
export const TRY_ON_RACES: [number, string][] = [
  [1, "human"], [3, "dwarf"], [4, "nightelf"], [7, "gnome"], [11, "draenei"],
  [2, "orc"], [5, "undead"], [6, "tauren"], [8, "troll"], [10, "bloodelf"],
];

/** `look.glb?...` for one item worn by a default character of `race`/sex; null when the item has no 3D slot. */
export function tryOnQuery(race: number, female: boolean, inventoryType: number, displayId: number | undefined): string | null {
  const slot = tryOnSlot(inventoryType);
  if (!slot || !displayId) return null;
  const p = new URLSearchParams({ race: String(race), female: female ? "1" : "0", skin: "0", face: "0", hair: "1", haircolor: "0", facial: "0", items: `${slot}:${displayId}` });
  return `look.glb?${p.toString()}`;
}

export function raceId(race: string): number | undefined {
  return RACES[race.toLowerCase().replace(/[\s-]/g, "")];
}

/** `look.glb?...` for a character, or null when the armory has no appearance for it (older bb-api, hits beyond 8). */
export function lookQuery(c: Pick<ArmoryResult, "race" | "gender" | "appearance" | "equipment">): string | null {
  const race = raceId(c.race);
  if (!race || !c.appearance) return null;
  const a = c.appearance;
  const items = c.equipment
    .map((e) => [SLOTS[e.slot.toLowerCase()], e.displayId] as const)
    .filter(([s, d]) => s && d && d > 0)
    .map(([s, d]) => `${s}:${d}`);
  const p = new URLSearchParams({
    race: String(race),
    female: c.gender === "female" ? "1" : "0",
    skin: String(a.skin),
    face: String(a.face),
    hair: String(a.hairStyle),
    haircolor: String(a.hairColor),
    facial: String(a.facialStyle),
    items: items.join(","),
  });
  return `look.glb?${p}`;
}
