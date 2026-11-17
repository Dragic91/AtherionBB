// UI copy that engine-ts (the shared facade) produces in English, translated here by code / id so the facade stays
// UI-agnostic. Every function falls back to the facade's own English text for a code this dictionary does not know.
import * as engine from "$lib/engine";
import type { BugCategory, BugForm, BugStatus, CommandError, ErrorCodeHelp, ShopLineState, ShopNotice, ShopOffer, ShopOrderState, ShopWallet } from "$lib/engine";
import { i18n, num, t, tk, tn, type TextKey } from "./index";

// ── "not connected yet" ──
export function notConnectedText(feature: keyof engine.Connected): string {
  return tk(`nc.${feature}`, engine.NOT_CONNECTED_TEXT[feature] ?? "");
}

// ── classes / races (the API and the client name them in English) ──
const norm = (s: string) => (s ?? "").toLowerCase().replace(/[^a-z]/g, "");
const capWord = (s: string) => (s ? s[0].toUpperCase() + s.slice(1) : s);
/** "warrior" / "Death Knight" → the class name in the chosen language (unknown classes as given, capitalised). */
export const className = (cls: string) => tk(`class.${norm(cls)}`, capWord(cls ?? ""));
export const raceName = (race: string) => tk(`race.${norm(race)}`, capWord(race ?? ""));

/** Armory paperdoll slot ("Main hand", "Head", …) in the chosen language. */
export const slotLabel = (slot: string) => tk(`eqslot.${norm(slot)}`, slot);

// ── stats tiles (engine-ts statsGet / the mock build English tiles; known labels are translated) ──
const TILE: Record<string, TextKey> = {
  characters: "stats.tile.characters",
  played: "stats.tile.played",
  timeplayed: "stats.tile.played",
  gold: "stats.tile.gold",
  totalgold: "stats.tile.gold",
  averagelevel: "stats.tile.avgLevel",
  honorablekills: "stats.tile.hk",
  achievements: "stats.tile.achievements",
  mostplayed: "stats.tile.mostPlayed",
  richest: "stats.tile.richest",
  guilds: "stats.tile.guilds",
  onlinenow: "stats.tile.onlineNow",
  accountage: "stats.tile.accountAge",
};
/** Re-format an English value from the facade ("1,234", "3 d 4 h", "12 h", "74 days", "1,234 g") for the chosen locale. */
function tileValue(v: string): string {
  let m: RegExpExecArray | null;
  if (/^[\d,]+$/.test(v)) return num(Number(v.replace(/,/g, "")));
  if (/^\d+\.\d+$/.test(v)) return num(Number(v), { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  if ((m = /^([\d,]+) g$/.exec(v))) return t("stats.goldValue", { n: num(Number(m[1].replace(/,/g, ""))) });
  if ((m = /^(\d+) d (\d+) h$/.exec(v))) return t("cd.dh", { d: m[1], h: m[2] });
  if ((m = /^(\d+) h (\d+) min$/.exec(v))) return t("fmt.hm", { h: m[1], m: m[2] });
  if ((m = /^(\d+) h$/.exec(v))) return t("stats.hours", { n: m[1] });
  if ((m = /^(\d+) days?$/.exec(v))) return tn("stats.days", Number(m[1]));
  return v;
}
export function statTile(x: { label: string; value: string; hint?: string }): { label: string; value: string; hint?: string } {
  const lv = /^Level (\d+)$/.exec(x.label);
  const label = lv ? t("stats.tile.level", { n: lv[1] }) : TILE[norm(x.label)] ? t(TILE[norm(x.label)]) : x.label;
  const hint = x.hint === "characters at the level cap" ? t("stats.tile.atCap") : x.hint ? tileValue(x.hint) : x.hint;
  return { label, value: tileValue(x.value), hint };
}

// ── news ──
export function newsCategory(c: string): string {
  return c === "release" ? t("news.cat.release") : c === "maintenance" ? t("news.cat.maintenance") : t("news.cat.news");
}

/** Home carousel copy the facade builds in English (newsSlides: kicker per category, "Read more"). */
export function slideKicker(k: string): string {
  return k === "New release" ? t("home.kicker.release") : k === "Maintenance" ? t("home.kicker.maintenance") : k === "News" ? t("news.cat.news") : k;
}
export const slideCta = (c: string) => (c === "Read more" ? t("home.readMore") : c);

// ── engine error codes (Dialogs, Diagnostics) ──
export function errHelp(h: ErrorCodeHelp): { title: string; fix: string } {
  return { title: tk(`err.${h.code}.title`, h.title), fix: tk(`err.${h.code}.fix`, h.fix) };
}

// ── shop ──
export const fmtDp = (n: number | null | undefined) => `${num(n ?? 0)} DP`;
export const fmtMoney = (minor: number, currency: string) => new Intl.NumberFormat(i18n.locale, { style: "currency", currency: currency || "USD" }).format(minor / 100);

/** Localised `engine.countdown`: "2 d 4 h" · "3 h 12 min" · "12 min 05 s"; "ended" stays the sentinel the UI compares against. */
export function countdown(endsAt: string | null | undefined, now: number): string {
  const c = engine.countdown(endsAt, now);
  if (!c || c === "ended") return c;
  const ts = Date.parse(endsAt!);
  let s = Math.floor((ts - now) / 1000);
  const d = Math.floor(s / 86400);
  s -= d * 86400;
  const h = Math.floor(s / 3600);
  s -= h * 3600;
  const m = Math.floor(s / 60);
  s -= m * 60;
  if (d) return t("cd.dh", { d: String(d), h: String(h) });
  if (h) return t("cd.hm", { h: String(h), m: String(m).padStart(2, "0") });
  return t("cd.ms", { m: String(m), s: String(s).padStart(2, "0") });
}

export function lockedText(r: string | null | undefined): string {
  const k = r && ["owned", "bundle_owned", "class", "window", "limit", "wallet_locked", "power", "signed_out"].includes(r) ? r : "other";
  return t(`shopLocked.${k}` as TextKey);
}

/** `engine.offerBadges` with labels and screen-reader text in the chosen language. */
export function offerBadges(o: ShopOffer, opts: { test?: boolean; now?: number } = {}): engine.Badge[] {
  return engine.offerBadges(o, opts).map((b) => {
    switch (b.id) {
      case "owned":
        return { ...b, label: t("badge.owned"), sr: t("badge.ownedSr") };
      case "locked":
        return { ...b, label: t("badge.locked"), sr: lockedText(o.lockedReason) };
      case "sale": {
        const pct = engine.salePct(o) ?? 0;
        return { ...b, label: `−${pct}%`, sr: t("badge.saleSr", { pct }) };
      }
      case "new":
        return { ...b, label: t("common.new"), sr: t("badge.newSr") };
      case "limited":
        return { ...b, label: t("badge.limited"), sr: o.availableTo ? t("badge.limitedUntil", { date: new Date(o.availableTo).toLocaleDateString(i18n.locale, { day: "numeric", month: "long", year: "numeric" }) }) : t("badge.limitedSr") };
      case "giftable":
        return { ...b, label: t("badge.gift"), sr: t("badge.giftSr") };
      case "test":
        return { ...b, label: t("badge.test"), sr: t("badge.testSr") };
    }
    return b;
  });
}

/** `engine.buyState` with the reason in the chosen language (same rules, see engine-ts shop-logic.ts). */
export function buyState(o: ShopOffer, ctx: { wallet: ShopWallet | null; signedIn: boolean; offline: boolean; gift?: boolean; cartDp?: number }): engine.BuyState {
  const r = engine.buyState(o, ctx);
  if (r.can) return r;
  let reason: string;
  if (ctx.offline) reason = t("buy.offline");
  else if (!ctx.signedIn) reason = t("shopLocked.signed_out");
  else if (o.priceDp == null) reason = t("shopLocked.power");
  else if (ctx.wallet?.locked) reason = t("shopLocked.wallet_locked");
  else if (ctx.gift && !r.giftable) reason = t("buy.noGift");
  else if (!ctx.gift && (!o.purchasable || o.owned)) reason = lockedText(o.owned ? "owned" : o.lockedReason);
  else reason = t("buy.needMore", { dp: fmtDp((ctx.cartDp ?? 0) + o.priceDp - (ctx.wallet?.dp ?? 0)) });
  return { ...r, reason };
}

export const orderState = (s: ShopOrderState): { label: string; tone: "ok" | "warn" | "err" | "info" } => ({ ...engine.ORDER_STATE[s], label: tk(`order.${s}`, engine.ORDER_STATE[s]?.label ?? s) });
export const lineState = (s: ShopLineState): string => tk(`line.${s}`, engine.LINE_STATE[s] ?? s);

export function shopErrorText(e: { code?: string; message?: string } | null | undefined): string {
  if (!e) return "";
  if (e.code === "invalid_input" && (e as { field?: string }).field === "toCharacter") return t("shopUi.unknownCharacter");
  if (e.code && engine.SHOP_ERRORS[e.code]) return tk(`shopErr.${e.code}`, engine.SHOP_ERRORS[e.code]);
  return e.message || t("shopErr.generic");
}

/** Text of a shop notice: the API's own title/body win (server content), else our wording. */
export function noticeText(n: ShopNotice, names: string[] = []): { title: string; body: string } {
  const what = names.length === 0 ? null : names.length === 1 ? names[0] : tn("notice.andMore", names.length - 1, { name: names[0] });
  let title = t("notice.default.title");
  let body = t("notice.default.body");
  switch (n.kind) {
    case "delivered":
      title = t("notice.delivered.title");
      body = what ? t("notice.delivered.bodyNamed", { what }) : t("notice.delivered.body");
      break;
    case "gift":
      title = t("notice.gift.title");
      body = what ? t("notice.gift.bodyNamed", { what }) : t("notice.gift.body");
      break;
    case "refund":
      title = t("notice.refund.title");
      body = t("notice.refund.body");
      break;
    case "sale":
      title = t("notice.sale.title");
      body = what ? t("notice.sale.bodyNamed", { what }) : t("notice.sale.body");
      break;
    case "balance":
      title = t("notice.balance.title");
      body = t("notice.balance.body");
      break;
    case "preview":
      title = t("notice.preview.title");
      body = what ? t("notice.preview.bodyNamed", { what }) : t("notice.preview.body");
      break;
  }
  return { title: n.title || title, body: n.body || body };
}

// ── bug reports ──
export const bugCategory = (c: BugCategory) => tk(`bug.cat.${c}`, engine.BUG_CATEGORY_LABEL[c] ?? c);
export const bugStatus = (s: BugStatus) => tk(`bug.status.${s}`, engine.BUG_STATUS_LABEL[s] ?? s);
export function bugFormErrors(f: BugForm): ReturnType<typeof engine.bugFormErrors> {
  const e = engine.bugFormErrors(f);
  const out: ReturnType<typeof engine.bugFormErrors> = {};
  if (e.category) out.category = t("bug.errCategory");
  if (e.title) out.title = t("bug.errTitle", { min: engine.BUG_TITLE.min, max: engine.BUG_TITLE.max });
  if (e.body) out.body = t("bug.errBody", { min: engine.BUG_BODY.min, max: engine.BUG_BODY.max });
  if (e.zone) out.zone = t("bug.errZone", { max: 64 /* bug-logic BUG_ZONE_MAX */ });
  return out;
}

// ── talents ──
export function talentBlockText(tree: engine.TalentTree, tab: number, b: engine.TalentBlock): string {
  switch (b.kind) {
    case "max-rank":
      return t("talent.maxRank");
    case "level":
      return t("talent.reqLevel", { n: b.level });
    case "tab-points":
      return tn("talent.reqTabPoints", b.points, { tree: tree.tabs[tab].name });
    case "requires": {
      const x = tree.tabs.flatMap((y) => y.talents).find((y) => y.id === b.id);
      const name = x?.name ?? t("talent.fallbackName", { id: b.id });
      return x && x.ranks.length > 1 ? tn("talent.reqPointsIn", b.rank, { name }) : t("talent.reqTalent", { name });
    }
    case "no-points":
      return t("talent.noPoints");
  }
}
export const talentCodeErrorText = (e: engine.TalentCodeError): string => tk(`talentErr.${e}`, engine.talentCodeErrorText(e));

export type { CommandError };
