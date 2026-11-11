// Realm status → beacon state (WEBSITE §2.3.7, LAUNCHER §2.3.1 `/v1/realm/status`).

export interface RealmStatus { name: string; online: boolean; flags: number; population: number; uptimeSec: number; playersOnline: number; build: number; dbcSet?: string; authOnline?: boolean }
export type BeaconState = 'online' | 'login-only' | 'offline' | 'unknown' | 'checking';

/**
 * online = worldserver up (realm flag not offline); login-only = authserver answers but the world is down
 * (API reports authOnline true, online false); offline = neither; unknown = the API did not answer.
 */
export function beaconState(s: RealmStatus | null | undefined): BeaconState {
  if (!s || typeof s.online !== 'boolean') return 'unknown';
  if (s.online) return 'online';
  return s.authOnline ? 'login-only' : 'offline';
}

export interface BeaconLabels { online: string; loginOnly: string; offline: string; unknown: string; checking: string; players: string }

/** labels.players contains "{count}". Labels come from i18n (pages) or data-l-* attributes (site.ts), keeping JS small. */
export function beaconLabel(state: BeaconState, players: number | undefined, labels: BeaconLabels): string {
  switch (state) {
    case "online": return labels.online + (typeof players === "number" ? " · " + labels.players.replace("{count}", String(players)) : "");
    case "login-only": return labels.loginOnly;
    case "offline": return labels.offline;
    case "checking": return labels.checking;
    default: return labels.unknown;
  }
}

export function formatUptime(sec: number): string {
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  return h >= 24 ? `${Math.floor(h / 24)} d ${h % 24} h` : `${h} h ${m} m`;
}
