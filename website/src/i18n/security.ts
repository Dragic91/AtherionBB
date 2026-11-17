// Two-factor UI strings (WEBSITE §6.4), same rules as index.ts; imported only by the login and security islands.
import en from './en.security.json' with { type: 'json' };
import { fill } from './index.ts';

export type SecurityKey = keyof typeof en;
const catalogs: Record<string, Record<string, string>> = { en };

export function ts(key: SecurityKey, vars: Record<string, string | number> = {}, locale = 'en'): string {
  return fill(catalogs[locale]?.[key] ?? en[key] ?? key, vars);
}
