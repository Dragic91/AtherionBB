// "Report a bug" (pure; bb-api routes/bugs.rs is the authority): categories, statuses, the form checks the UI shows
// before sending, and the mapping of GET /v1/bugs/mine rows onto the facade's BugReport.
import type { BugCategory, BugForm, BugReport, BugStatus } from "./types";

export const BUG_CATEGORIES: readonly BugCategory[] = ["gameplay", "quest", "item", "npc", "launcher", "website", "other"];
export const BUG_STATUSES: readonly BugStatus[] = ["open", "confirmed", "fixed", "wontfix"];
export const BUG_TITLE = { min: 5, max: 120 } as const;
export const BUG_BODY = { min: 10, max: 8000 } as const;
export const BUG_ZONE_MAX = 64;

export const BUG_CATEGORY_LABEL: Record<BugCategory, string> = {
  gameplay: "Gameplay",
  quest: "Quest",
  item: "Item",
  npc: "NPC",
  launcher: "Launcher",
  website: "Website",
  other: "Other",
};
export const BUG_STATUS_LABEL: Record<BugStatus, string> = { open: "Open", confirmed: "Confirmed", fixed: "Fixed", wontfix: "Won’t fix" };

export type BugField = "category" | "title" | "body" | "zone";

const len = (s: string) => [...s].length;
const oneLine = (s: string) => s.split(/\s+/).filter(Boolean).join(" ");

/** Field → message for every problem (empty object = OK to send). Same limits as bb-api, counted in code points. */
export function bugFormErrors(f: BugForm): Partial<Record<BugField, string>> {
  const e: Partial<Record<BugField, string>> = {};
  if (!BUG_CATEGORIES.includes(f.category as BugCategory)) e.category = "Choose a category.";
  const t = len(oneLine(f.title));
  if (t < BUG_TITLE.min || t > BUG_TITLE.max) e.title = `Use ${BUG_TITLE.min}–${BUG_TITLE.max} characters for the title.`;
  const b = len(f.body.trim());
  if (b < BUG_BODY.min || b > BUG_BODY.max) e.body = `Describe the problem in ${BUG_BODY.min}–${BUG_BODY.max} characters.`;
  if (len(oneLine(f.zone ?? "")) > BUG_ZONE_MAX) e.zone = `At most ${BUG_ZONE_MAX} characters.`;
  return e;
}

/** One row of GET /v1/bugs/mine → BugReport (unknown categories/statuses fall back to other/open). */
export function normalizeBugReport(r: Record<string, unknown>): BugReport {
  const str = (k: string) => (typeof r[k] === "string" ? (r[k] as string) : null);
  const cat = str("category") as BugCategory;
  const st = str("status") as BugStatus;
  return {
    id: Number(r.id) || 0,
    category: BUG_CATEGORIES.includes(cat) ? cat : "other",
    title: str("title") ?? "",
    body: str("body") ?? "",
    character: str("character"),
    zone: str("zone"),
    status: BUG_STATUSES.includes(st) ? st : "open",
    staffNote: str("staffNote"),
    source: str("source") === "web" ? "web" : "launcher",
    diagnosticsAttached: r.diagnosticsAttached === true,
    createdAt: str("createdAt") ?? "",
    updatedAt: str("updatedAt") ?? str("createdAt") ?? "",
  };
}
