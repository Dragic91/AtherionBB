// P16.5 (server API, docs/systems/LAUNCHER.md §2.3.1) — NOT IMPLEMENTED YET.
// These keep the shape ui-v2 can code against. Every function rejects with code
// "not_implemented" until server/api (bb-api) and the matching shell commands exist.
import type { Character, CommandError, NewsItem, Session } from "./types";

const todo = (what: string): Promise<never> =>
  Promise.reject({ code: "not_implemented", message: `${what}: arrives with P16.5 (server API)` } as CommandError);

export const auth = {
  // TODO(P16.5): POST /v1/auth/login → DPAPI session.bin; password never stored.
  login: (_account: string, _password: string): Promise<Session> => todo("login"),
  // TODO(P16.5): POST /v1/auth/logout (revokes session + device feed token).
  logout: (): Promise<void> => todo("logout"),
  // TODO(P16.5): GET /v1/auth/session.
  session: (): Promise<Session | null> => todo("session"),
  // TODO(P16.5): multiple saved accounts + quick switch (DPAPI per account, QoL "Accounts").
  savedAccounts: (): Promise<{ name: string; lastUsed: string }[]> => todo("saved accounts"),
  switchAccount: (_name: string): Promise<Session> => todo("switch account"),
};

export const account = {
  // TODO(P16.5): GET /v1/account/characters.
  characters: (): Promise<Character[]> => todo("characters"),
};

export const news = {
  // TODO(P16.5): signed news/news.json from the feed (cached offline), sanitised Markdown.
  list: (): Promise<NewsItem[]> => todo("news"),
};

export const notifications = {
  // TODO(P16.5): bell feed for updates / news / maintenance (+ restart countdown). The local part
  // already exists: the `notices` store (update-available, update-scheduled, crash, play-failed).
  list: (): Promise<{ id: string; kind: string; title: string; at: string }[]> => todo("notifications"),
};

export const realmApi = {
  // TODO(P16.5): GET /v1/realm/status (name, population, uptime). Until then use realm.status()
  // in api.ts (TCP probe).
  status: (): Promise<never> => todo("realm API"),
};
