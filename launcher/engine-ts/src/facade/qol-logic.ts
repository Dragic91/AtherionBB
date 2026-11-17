// Unread markers for news and patch notes (pure; the seen ids live in the shell's launcher-state.json, per account).
// Ids: `news:<id>` for news articles, `pn:<version>` for patch notes. Only items from the last UNREAD_DAYS can be
// unread, so a new account (or a new PC) does not start with every old article marked.

export const UNREAD_DAYS = 30;
const DAY_MS = 86_400_000;

export const newsSeenId = (id: string): string => `news:${id}`;
export const patchSeenId = (version: string): string => `pn:${version}`;

/** Unread = not seen and dated within the last UNREAD_DAYS (an unparsable date counts as old). */
export function isUnread(seenId: string, date: string, seen: ReadonlySet<string>, now: number): boolean {
  if (seen.has(seenId)) return false;
  const t = Date.parse(date);
  return Number.isFinite(t) && now - t < UNREAD_DAYS * DAY_MS;
}

export function unreadNewsCount(items: readonly { id: string; date: string }[], seen: ReadonlySet<string>, now: number): number {
  return items.filter((n) => isUnread(newsSeenId(n.id), n.date, seen, now)).length;
}

/** Ids not yet in `seen` (what a mark call has to send). */
export function newlySeen(ids: readonly string[], seen: ReadonlySet<string>): string[] {
  return [...new Set(ids)].filter((i) => i && !seen.has(i));
}
