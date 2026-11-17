// Item tooltips (Armory, Database): one floating tooltip per page, fed by the world database (bb-api /v1/db/items).
// `use:itemTip={id}` on any element shows it on hover or keyboard focus; ItemTooltip.svelte renders it.

export const tip = $state<{ id: number; x: number; y: number; w: number; open: boolean }>({ id: 0, x: 0, y: 0, w: 0, open: false });

let hideTimer: ReturnType<typeof setTimeout> | undefined;

function show(el: HTMLElement, id: number) {
  clearTimeout(hideTimer);
  const r = el.getBoundingClientRect();
  tip.id = id;
  tip.x = r.right;
  tip.y = r.top;
  tip.w = r.width;
  tip.open = true;
}

function hide() {
  clearTimeout(hideTimer);
  hideTimer = setTimeout(() => (tip.open = false), 60);
}

export function itemTip(el: HTMLElement, id: number | null | undefined) {
  let current = id ?? 0;
  const on = () => current > 0 && show(el, current);
  el.addEventListener("mouseenter", on);
  el.addEventListener("focus", on);
  el.addEventListener("mouseleave", hide);
  el.addEventListener("blur", hide);
  return {
    update(next: number | null | undefined) {
      current = next ?? 0;
    },
    destroy() {
      el.removeEventListener("mouseenter", on);
      el.removeEventListener("focus", on);
      el.removeEventListener("mouseleave", hide);
      el.removeEventListener("blur", hide);
      if (tip.id === current) tip.open = false;
    },
  };
}

// ---- 3.3.5a item text (the client's own wording)

export const QUALITY = ["poor", "common", "uncommon", "rare", "epic", "legendary", "artifact", "heirloom"] as const;

export const BONDING: Record<number, string> = {
  1: "Binds when picked up",
  2: "Binds when equipped",
  3: "Binds when used",
  4: "Quest Item",
};

export const SLOT: Record<number, string> = {
  1: "Head", 2: "Neck", 3: "Shoulder", 4: "Shirt", 5: "Chest", 6: "Waist", 7: "Legs", 8: "Feet", 9: "Wrist",
  10: "Hands", 11: "Finger", 12: "Trinket", 13: "One-Hand", 14: "Off Hand", 15: "Ranged", 16: "Back", 17: "Two-Hand",
  18: "Bag", 19: "Tabard", 20: "Chest", 21: "Main Hand", 22: "Off Hand", 23: "Held In Off-hand", 25: "Thrown",
  26: "Ranged", 28: "Relic",
};

export const ARMOR_TYPE: Record<number, string> = { 1: "Cloth", 2: "Leather", 3: "Mail", 4: "Plate", 6: "Shield" };

export const WEAPON_TYPE: Record<number, string> = {
  0: "Axe", 1: "Axe", 2: "Bow", 3: "Gun", 4: "Mace", 5: "Mace", 6: "Polearm", 7: "Sword", 8: "Sword", 10: "Staff",
  13: "Fist Weapon", 15: "Dagger", 16: "Thrown", 18: "Crossbow", 19: "Wand", 20: "Fishing Pole",
};

/** Primary stats shown as "+N Stat"; everything else as a green "Equip:" line. */
export const PRIMARY: Record<number, string> = { 3: "Agility", 4: "Strength", 5: "Intellect", 6: "Spirit", 7: "Stamina" };

export const RATING: Record<number, string> = {
  12: "defense rating", 13: "dodge rating", 14: "parry rating", 15: "shield block rating", 16: "melee hit rating",
  17: "ranged hit rating", 18: "spell hit rating", 19: "melee critical strike rating", 20: "ranged critical strike rating",
  21: "spell critical strike rating", 28: "melee haste rating", 29: "ranged haste rating", 30: "spell haste rating",
  31: "hit rating", 32: "critical strike rating", 35: "resilience rating", 36: "haste rating", 37: "expertise rating",
  38: "attack power", 39: "ranged attack power", 43: "mana every 5 sec", 44: "armor penetration rating",
  45: "spell power", 46: "health every 5 sec", 47: "spell penetration", 48: "the block value of your shield",
};

export const SPELL_TRIGGER: Record<number, string> = { 0: "Use:", 1: "Equip:", 2: "Chance on hit:", 4: "Soulstone:", 5: "Use:", 6: "Learn:" };

export function equipLine(type: number, value: number): string {
  const what = RATING[type];
  if (!what) return `Equip: Increases stat ${type} by ${value}.`;
  if (type === 43 || type === 46) return `Equip: Restores ${value} ${what}.`;
  return `Equip: Increases ${what} by ${value}.`;
}

export function money(copper: number): { g: number; s: number; c: number } {
  return { g: Math.floor(copper / 10000), s: Math.floor((copper % 10000) / 100), c: copper % 100 };
}
