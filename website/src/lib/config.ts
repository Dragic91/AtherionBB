// Build flags (read once at build time; never shipped as secrets).
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import yaml from 'js-yaml';
import type { BuildMode } from './gate.ts';
import { assertArtAllowed, privateArt } from '../../scripts/out-dir.mjs';

const truthy = (v: string | undefined) => v !== undefined && ['1', 'true', 'yes', 'on'].includes(v.toLowerCase());

/** PUBLIC_MODE (WEBSITE §0 gate P17.6): off by default → no Register, no Download. */
export const PUBLIC_MODE = truthy(process.env.PUBLIC_MODE);
export const BUILD_MODE = (process.env.BB_BUILD ?? 'production') as BuildMode;
export const THEME = 'w1'; // one theme: the P18.2b reference look (design/tokens.json)
/** PRIVATE_ART=1: include client-origin art (D-032/D-033b); never with PUBLIC_MODE. Output goes to dist-private/. */
export const PRIVATE_ART = privateArt();
assertArtAllowed();
export const BUILD_DATE = new Date().toISOString().slice(0, 10);

const pkg = JSON.parse(readFileSync(join(process.cwd(), 'package.json'), 'utf8')) as { version: string };
export const VERSION = pkg.version;

export interface SiteConfig {
  siteUrl: string; realmName: string; realmHost: string; realmBuild: number; realmTimeZone: string;
  discordInviteUrl: string | null; bugTrackerUrl: string; securityContact: string; evidenceBaseUrl: string | null;
  rulesUrlPath: string; social: Array<{ name: string; url: string }>;
}

const KEYS: Array<keyof SiteConfig> = ['siteUrl', 'realmName', 'realmHost', 'realmBuild', 'realmTimeZone', 'discordInviteUrl', 'bugTrackerUrl', 'securityContact', 'evidenceBaseUrl', 'rulesUrlPath', 'social'];

export function loadSite(text: string): SiteConfig {
  const data = yaml.load(text) as Record<string, unknown>;
  for (const k of Object.keys(data)) if (!KEYS.includes(k as keyof SiteConfig)) throw new Error(`site.yaml: unknown key ${k}`);
  for (const k of KEYS) if (!(k in data)) throw new Error(`site.yaml: missing key ${k}`);
  for (const k of ['siteUrl', 'bugTrackerUrl'] as const) {
    if (!/^https:\/\//.test(String(data[k]))) throw new Error(`site.yaml: ${k} must be an https URL`);
  }
  if (data.discordInviteUrl && !/^https:\/\//.test(String(data.discordInviteUrl))) throw new Error('site.yaml: discordInviteUrl must be an https URL or empty');
  return data as unknown as SiteConfig;
}

export const SITE = loadSite(readFileSync(join(process.cwd(), 'content/data/site.yaml'), 'utf8'));
export const SITE_URL = (process.env.BB_SITE_URL ?? SITE.siteUrl).replace(/\/$/, '');

/** Discord invite (D-028a): env DISCORD_INVITE_URL overrides site.yaml; empty → no Discord page, nav item or footer link. */
export const DISCORD_URL: string | null = (process.env.DISCORD_INVITE_URL ?? SITE.discordInviteUrl ?? '').trim() || null;
if (DISCORD_URL && !/^https:\/\//.test(DISCORD_URL)) throw new Error('DISCORD_INVITE_URL must be an https URL');

/** World database search (/database/, bb-api /v1/db/*): on unless DATABASE=0. */
export const DATABASE_ENABLED = process.env.DATABASE === undefined || truthy(process.env.DATABASE);
