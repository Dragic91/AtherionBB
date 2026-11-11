// Same-origin client for bb-api (WEBSITE §5.3/§5.6): /api/v1/*, cookie session, CSRF header from memory only.
import { t, type MessageKey } from '../i18n/index.ts';

export const API = '/api/v1';

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public field?: string, public retryAfter?: number, public fields?: Array<{ field: string; message: string }>) {
    super(message);
  }
}

let csrfToken: string | null = null;

export interface Session { account: { id: number; name: string }; expiresAt: string; csrfToken?: string }

export async function getSession(): Promise<Session | null> {
  try {
    const s = await request<Session>('GET', '/auth/session');
    csrfToken = s.csrfToken ?? null;
    return s;
  } catch (e) {
    if (e instanceof ApiError && e.status === 401) return null;
    throw e;
  }
}

export function setCsrf(token: string | null) { csrfToken = token; }

export async function request<T = unknown>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  const init: RequestInit = { method, credentials: 'same-origin', headers, cache: 'no-cache' }; // revalidate; live data must be live
  if (method !== 'GET') {
    headers['Content-Type'] = 'application/json';
    if (csrfToken) headers['X-CSRF-Token'] = csrfToken;
    init.body = JSON.stringify(body ?? {});
  }
  let res: Response;
  try {
    res = await fetch(`${API}${path}`, init);
  } catch {
    throw new ApiError(0, 'network', t('error.network'));
  }
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const e = data?.error ?? {};
    const retry = Number(res.headers.get('Retry-After') ?? e.retryAfter) || undefined;
    throw new ApiError(res.status, e.code ?? 'unavailable', e.message ?? res.statusText, e.field, retry, e.fields);
  }
  return data as T;
}

/** Localised message for an API error code (API `message` is an English fallback only, §6.4). */
export function errorText(e: unknown): string {
  if (e instanceof ApiError) {
    const key = `error.${e.code}` as MessageKey;
    const msg = t(key, { seconds: e.retryAfter ?? 60 });
    return msg === key ? e.message : msg;
  }
  return t('error.unavailable');
}

/** Account pages: redirect to log in when there is no session. */
export async function requireSession(): Promise<Session | null> {
  const s = await getSession().catch(() => null);
  if (!s) {
    const next = encodeURIComponent(location.pathname);
    location.assign(`/account/login/?next=${next}`);
    return null;
  }
  return s;
}

export function readFragmentToken(key = 't'): string | null {
  const m = new RegExp(`(?:^#|&)${key}=([^&]+)`).exec(location.hash);
  if (m) history.replaceState(null, '', location.pathname + location.search); // keep the token out of history
  return m ? decodeURIComponent(m[1]) : null;
}
