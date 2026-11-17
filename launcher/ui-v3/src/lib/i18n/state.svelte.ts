// Reactive i18n (Svelte 5 runes). `t()` reads the current language, so templates and $derived re-run on a switch.
import { en } from "./en";
import { de } from "./de";
import { fr } from "./fr";
import { es } from "./es";
import { ru } from "./ru";
import { LANGS, LOCALES, type Dict, type Entry, type Lang, type Params, type Plural, type PluralKey, type TextKey } from "./types";

const DICTS: Record<Lang, Dict> = { en: en as Dict, de, fr, es, ru };

class I18n {
  lang = $state<Lang>("en");
  get locale(): string {
    return LOCALES[this.lang];
  }
}
export const i18n = new I18n();

export function isLang(v: unknown): v is Lang {
  return typeof v === "string" && (LANGS as readonly string[]).includes(v);
}

/** First supported language in the OS/browser list (`de-AT` → `de`), else English. */
export function detectLang(list: readonly string[] = typeof navigator !== "undefined" ? (navigator.languages?.length ? navigator.languages : [navigator.language]) : []): Lang {
  for (const l of list) {
    const base = (l ?? "").toLowerCase().split(/[-_]/)[0];
    if (isLang(base)) return base;
  }
  return "en";
}

export function setLang(l: Lang) {
  i18n.lang = l;
  if (typeof document !== "undefined") document.documentElement.lang = l;
}

function lookup(key: string): Entry {
  return (DICTS[i18n.lang] as Record<string, Entry | undefined>)[key] ?? (en as Record<string, Entry>)[key] ?? key;
}

function fill(s: string, params?: Params): string {
  if (!params) return s;
  return s.replace(/\{(\w+)\}/g, (m, k: string) => {
    const v = params[k];
    if (v === undefined) return m;
    return typeof v === "number" ? num(v) : v;
  });
}

/** Translate `key`; `{name}` placeholders are filled from `params` (numbers are locale-formatted). */
export function t(key: TextKey, params?: Params): string {
  const e = lookup(key);
  return fill(typeof e === "string" ? e : e.other, params);
}

/** Dynamic key (engine codes → dictionary): the translation when `key` exists in en, else `fallback`. */
export function tk(key: string, fallback: string, params?: Params): string {
  if (!(key in en)) return fallback;
  return t(key as TextKey, params);
}

const rules = new Map<string, Intl.PluralRules>();
/** Plural: picks the CLDR form for `n` in the current language; `{n}` is the formatted count. */
export function tn(key: PluralKey, n: number, params?: Params): string {
  const e = lookup(key);
  if (typeof e === "string") return fill(e, { n, ...params });
  const loc = i18n.locale;
  let r = rules.get(loc);
  if (!r) rules.set(loc, (r = new Intl.PluralRules(loc)));
  const form = (e as Plural)[r.select(n) as keyof Plural] ?? e.other;
  return fill(form, { n, ...params });
}

/** Locale number (grouping, decimal separator). */
export function num(n: number, opts?: Intl.NumberFormatOptions): string {
  return n.toLocaleString(i18n.locale, opts);
}
/** Locale date/time. */
export function dt(d: string | number | Date, opts: Intl.DateTimeFormatOptions): string {
  return new Date(d).toLocaleString(i18n.locale, opts);
}
