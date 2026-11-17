// Shared i18n types. Kept free of runes and $lib imports so node scripts (scripts/i18n-check.mjs) can load the dictionaries.
import type { en } from "./en";

export const LANGS = ["en", "de", "fr", "es", "ru"] as const;
export type Lang = (typeof LANGS)[number];

/** Native names for the language select (never translated). */
export const LANG_NAMES: Record<Lang, string> = { en: "English", de: "Deutsch", fr: "Français", es: "Español", ru: "Русский" };

/** BCP 47 locale used for Intl (dates, numbers, plural rules). */
export const LOCALES: Record<Lang, string> = { en: "en-US", de: "de-DE", fr: "fr-FR", es: "es-ES", ru: "ru-RU" };

/** Plural forms (CLDR categories). `other` is required; Russian also uses one/few/many. */
export type Plural = { zero?: string; one?: string; two?: string; few?: string; many?: string; other: string };
export type Entry = string | Plural;

type Source = typeof en;
export type Key = keyof Source;
/** Keys whose English entry is a plural object (use `tn`). */
export type PluralKey = { [K in Key]: Source[K] extends string ? never : K }[Key];
export type TextKey = Exclude<Key, PluralKey>;

/** A translation: same keys as en (missing ones fall back to English; scripts/i18n-check.mjs fails on them). */
export type Dict = { [K in Key]?: Source[K] extends string ? string : Plural };

export type Params = Record<string, string | number>;
