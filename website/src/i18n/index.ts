// UI strings (WEBSITE §6.4). English only today; new locales add <locale>.json with the same keys (and
// <locale>.security.json: two-factor strings, a separate catalog so only the login and security islands load them).
import en from './en.json' with { type: 'json' };

export type MessageKey = keyof typeof en;
const catalogs: Record<string, Record<string, string>> = { en };

export function t(key: MessageKey, vars: Record<string, string | number> = {}, locale = 'en'): string {
  return fill(catalogs[locale]?.[key] ?? en[key] ?? key, vars);
}

export function fill(msg: string, vars: Record<string, string | number> = {}): string {
  return msg.replace(/\{(\w+)\}/g, (_, k: string) => (k in vars ? String(vars[k]) : `{${k}}`));
}

export function formatDate(iso: string, locale = 'en', opts: Intl.DateTimeFormatOptions = { year: 'numeric', month: 'long', day: 'numeric' }): string {
  return new Intl.DateTimeFormat(locale, { timeZone: 'UTC', ...opts }).format(new Date(iso));
}
