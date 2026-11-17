// $lib/i18n: t(key, params?), tn(key, n, params?), num(), dt(), language state + detection.
// English (en.ts) is the source dictionary; de/fr/es/ru fall back to it per key.
export { i18n, t, tn, tk, num, dt, setLang, detectLang, isLang } from "./state.svelte";
export { LANGS, LANG_NAMES, LOCALES, type Lang, type Key, type TextKey, type PluralKey } from "./types";
