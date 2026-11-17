// Two-factor code input (login + security page): early, specific feedback; the API checks the code.
import { ts } from '../i18n/security.ts';

/** Authenticator code: 6 digits; spaces the app shows between groups are dropped. */
export const normaliseOtp = (s: string) => s.replace(/\s/g, '');
export const otpError = (s: string): string | null => (/^\d{6}$/.test(normaliseOtp(s)) ? null : ts('validate.otp'));

/** Recovery code ABCDE-FGH23: case and the dash are optional when typing. */
export function normaliseRecovery(s: string): string {
  const c = s.toUpperCase().replace(/[\s-]/g, '');
  return c.length === 10 ? `${c.slice(0, 5)}-${c.slice(5)}` : c;
}
export const recoveryError = (s: string): string | null => (/^[A-Z0-9]{5}-[A-Z0-9]{5}$/.test(normaliseRecovery(s)) ? null : ts('validate.recoveryCode'));
