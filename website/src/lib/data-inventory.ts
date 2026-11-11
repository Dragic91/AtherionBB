// What the site and bb-api keep (WEBSITE §6.3). Rendered into /privacy/ so the policy cannot drift from this list,
// and used by the mock API's /v1/account/export to shape the export.
export interface DataItem { what: string; why: string; retention: string }

export const DATA_ITEMS: DataItem[] = [
  { what: 'Account name and email address', why: 'Log-in, account recovery and service email', retention: 'Until you delete the account' },
  { what: 'Password salt and verifier (SRP6). Never the password itself', why: 'Checking your password in game, in the launcher and on this site', retention: 'Until you delete the account' },
  { what: 'Account creation date and last game login', why: 'Shown to you; abuse handling', retention: 'Until you delete the account' },
  { what: 'Web and launcher sessions: token hash, device name, IP address truncated to /24 (IPv4) or /48 (IPv6), timestamps', why: 'Keeping you signed in; letting you see and revoke devices', retention: 'Until the session expires or is revoked' },
  { what: 'Accepted rules version', why: 'Proof that the current rules were accepted', retention: 'Until you delete the account' },
  { what: 'Privacy settings (Armory visibility, hidden characters)', why: 'Respecting your choice', retention: 'Until you delete the account' },
  { what: 'Pending email/reset tokens (hashed)', why: 'Email verification and password reset links', retention: '24 hours (verification) or 1 hour (reset), single use' },
  { what: 'Security events: log-in success/failure, password and email changes', why: 'Detecting abuse and helping you if your account is attacked', retention: '90 days' },
  { what: 'Realm status samples (no personal data)', why: 'The uptime history on the status page', retention: '30 days' },
  { what: 'Web server access logs: IP truncated to /24 or /48, no query strings', why: 'Operating and protecting the site', retention: '14 days' },
];

export const COOKIES = [{ name: '__Host-bb_session', purpose: 'Keeps you logged in on this site (strictly necessary)', lifetime: '7 days idle, 30 days at most' }];
