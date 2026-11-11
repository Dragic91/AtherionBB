// Client-side form validation (WEBSITE §2.3.9). The API validates again; this only gives early, specific feedback.
import { t } from '../i18n/index.ts';

/** A small bundled list of the most common breached passwords (the API holds the full list). */
export const BREACHED = new Set(['password', 'password1', '12345678', '123456789', '1234567890', 'qwertyuiop', 'iloveyou', 'letmein1', 'azeroth1', 'bronzebeard', '11111111', 'abc12345', 'qwerty123', 'welcome1', 'sunshine', 'princess', 'football', 'baseball', 'dragon12', 'monkey12', 'trustno1', 'passw0rd']);

export const normaliseAccount = (s: string) => s.trim().toUpperCase();

export function accountError(name: string): string | null {
  return /^[A-Z0-9]{3,17}$/.test(normaliseAccount(name)) ? null : t('validate.accountFormat');
}

export function emailError(email: string): string | null {
  const e = email.trim();
  return e.length <= 255 && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(e) ? null : t('validate.email');
}

/** 8–16 chars, not the account name, not breached. Comparison is case-insensitive like the 3.3.5a login. */
export function passwordError(password: string, account = ''): string | null {
  if (password.length < 8 || password.length > 16) return t('validate.passwordLength');
  if (account && password.toUpperCase() === normaliseAccount(account)) return t('validate.passwordName');
  if (BREACHED.has(password.toLowerCase())) return t('validate.passwordBreached');
  return null;
}

export function confirmError(password: string, confirm: string): string | null {
  return password.toUpperCase() === confirm.toUpperCase() ? null : t('validate.passwordMatch');
}

export type Errors = Record<string, string | null>;
export const hasErrors = (e: Errors) => Object.values(e).some(Boolean);
