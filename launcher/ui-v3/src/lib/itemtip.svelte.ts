// Item tooltips (Armory, Database): one floating tooltip per page, fed by the world database (bb-api /v1/db/items).
// `use:itemTip={id}` on any element shows it on hover or keyboard focus; ItemTooltip.svelte renders it.
import { t, type TextKey } from "./i18n";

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

// ---- 3.3.5a item text (the client's own wording, in the chosen language: dictionary keys item.*)
export const QUALITY = ["poor", "common", "uncommon", "rare", "epic", "legendary", "artifact", "heirloom"] as const;

const ids = (list: number[]) => new Set(list);
const BONDING_IDS = ids([1, 2, 3, 4]);
const SLOT_IDS = ids([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 25, 26, 28]);
const ARMOR_IDS = ids([1, 2, 3, 4, 6]);
const WEAPON_IDS = ids([0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 13, 15, 16, 18, 19, 20]);
const PRIMARY_IDS = ids([3, 4, 5, 6, 7]);
const RATING_IDS = ids([12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 28, 29, 30, 31, 32, 35, 36, 37, 38, 39, 43, 44, 45, 46, 47, 48]);
const TRIGGER_IDS = ids([0, 1, 2, 4, 5, 6]);
const look = (set: Set<number>, prefix: string, n: number): string => (set.has(n) ? t(`${prefix}${n}` as TextKey) : "");

export const bonding = (n: number) => look(BONDING_IDS, "item.bond.", n);
export const slotName = (n: number) => look(SLOT_IDS, "item.slot.", n);
export const armorType = (n: number) => look(ARMOR_IDS, "item.armor.", n);
export const weaponType = (n: number) => look(WEAPON_IDS, "item.weapon.", n);
/** Primary stats shown as "+N Stat"; everything else as a green "Equip:" line. */
export const isPrimary = (n: number) => PRIMARY_IDS.has(n);
export const primaryLine = (n: number, value: number) => t("item.primary", { n: value, stat: look(PRIMARY_IDS, "item.stat.", n) });
export const spellTrigger = (n: number) => look(TRIGGER_IDS, "item.trigger.", n) || t("item.trigger.1");

export function equipLine(type: number, value: number): string {
  if (!RATING_IDS.has(type)) return t("item.equipStat", { type, n: value });
  const what = look(RATING_IDS, "item.rating.", type);
  if (type === 43 || type === 46) return t("item.equipRestores", { n: value, what });
  return t("item.equipIncreases", { n: value, what });
}

export function money(copper: number): { g: number; s: number; c: number } {
  return { g: Math.floor(copper / 10000), s: Math.floor((copper % 10000) / 100), c: copper % 100 };
}
