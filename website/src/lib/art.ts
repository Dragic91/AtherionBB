// Client-origin art (D-032/D-033b): real WoW/Ascension images and cinematic loops from the owner's private asset pack
// (E:\Bronzebeard\assets-private), copied by scripts/copy-client-art.ts into the gitignored public/client-art/. Used only
// when the build is local (`astro dev`, BB_BUILD=dev) or explicitly private (PRIVATE_ART=1, output dist-private/). Every
// other build gets null here and renders neutral surfaces instead (no stock photos); the astro.config integration also
// deletes <outDir>/client-art and postbuild asserts that no client-art path or reference is left.
import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { privateArt } from '../../scripts/out-dir.mjs';
import type { Category } from './feature-map.ts';

const dir = join(process.cwd(), 'public/client-art');
const wanted = privateArt() || process.env.BB_BUILD === 'dev';
const manifest: Record<string, unknown> = wanted && existsSync(join(dir, 'manifest.json'))
  ? (JSON.parse(readFileSync(join(dir, 'manifest.json'), 'utf8')) as { files: Record<string, unknown> }).files
  : {};

/** True when this build shows client art. */
export const ART_ON = Object.keys(manifest).length > 0;

/** URL of an image, or null (art off or file missing). `small` = the card-sized -sm variant when it exists. */
export function art(key: string | undefined, small = false): string | null {
  if (!ART_ON || !key) return null;
  if (small && existsSync(join(dir, `${key}-sm.webp`))) return `/client-art/${key}-sm.webp`;
  return existsSync(join(dir, `${key}.webp`)) ? `/client-art/${key}.webp` : null;
}

export interface VideoArt { poster: string; posterSm: string; webm: string; webmSm: string; mp4: string }
/** A cinematic loop (CATALOG §1) with its posters, or null. */
export function video(key: string): VideoArt | null {
  if (!ART_ON || !existsSync(join(dir, `${key}-1920.webm`))) return null;
  const u = (f: string) => `/client-art/${key}${f}`;
  return { poster: u('-poster-1920.webp'), posterSm: u('-poster-1280.webp'), webm: u('-1920.webm'), webmSm: u('-1280.webm'), mp4: u('-1280.mp4') };
}

export const KEY_ART = {
  realm: 'realm-art',
  features: 'ls-blackrock-spire',
  classes: 'ls-blackwing-lair',
  news: 'ls-eastern-kingdoms',
  timeline: 'ls-kalimdor',
  connect: 'ls-deeprun-tram',
  download: 'ls-gnomeregan',
  armory: 'ls-blackrock-depths',
  database: 'ls-uldaman',
  status: 'ls-snowgrave',
  auth: 'ls-blackrock-spire',
  account: 'ls-blackrock-depths',
  pages: 'map-dunmorogh',
  error: 'ls-scholomance',
} as const;

/**
 * Shop art handed to the shop islands as a prop (P20 spec §3.4): null in every build without client art, so public
 * bundles never contain a client-art path. `icon` keys are item icon names (Interface\Icons, lower-case, `_` → `-`).
 */
export interface ShopArt { base: string; dp: boolean; vp: boolean; promo: boolean; cats: string[]; banners: string[]; sides: string[]; scenes: string[]; renders: Record<string, string> }
export function shopArt(): ShopArt | null {
  if (!ART_ON) return null;
  const keys = Object.keys(manifest);
  const pick = (p: string) => keys.filter((k) => k.startsWith(p)).map((k) => k.slice(p.length));
  // per-offer renders (assets-private/shop-renders/<sku>/, copied as shop-render-<sku>-card|hero|cut[-f].webp + [-f].glb): sku → "c" "h" "x" "m", upper case = the female variant
  const renders: Record<string, string> = {};
  for (const k of pick('shop-render-')) {
    const m = /^(.+?)(?:-(card|hero|cut)(-f)?|(-f)?\.glb)$/.exec(k);
    if (!m) continue;
    const flag = m[2] === 'card' ? 'c' : m[2] === 'hero' ? 'h' : m[2] === 'cut' ? 'x' : 'm';
    renders[m[1]] = (renders[m[1]] ?? '') + (m[3] || m[4] ? flag.toUpperCase() : flag); // upper case = female variant
  }
  return {
    base: '/client-art/', dp: keys.includes('shop-dp'), vp: keys.includes('shop-vp'), promo: keys.includes('shop-promo'),
    cats: pick('shop-cat-'), banners: pick('shop-banner-'), sides: pick('shop-side-'), scenes: keys.filter((k) => k.startsWith('ls-')), renders,
  };
}

/** Home hero "game versions" tabs: one cinematic loop each. */
// reborn: the Dun Morogh -> Ironforge ride (wide snowscape, rider right of centre; the dwarf-hunter loop's poster is a
// face close-up that crops badly behind the hero text)
export const HERO_VIDEOS = { reborn: 'bb-dunmorogh-ironforge', live: 'bb-horde-fire', restoration: 'bb-lichking-throne' } as const;
/** Account pages (log in, register, forgot): full-screen cinematic loop behind the panel (poster only with reduced motion / small screens). */
export const AUTH_VIDEO = 'bb-dunmorogh-ironforge';
/** Closing call-to-action band: the dwarf riding up to the gates of Ironforge (WoW intro). */
export const CTA_VIDEO = 'bb-dunmorogh-ironforge';

const NEWS_BY_SLUG: Record<string, string> = {
  'the-restoration-begins': 'ls-eastern-kingdoms',
  'how-to-connect': 'ls-deeprun-tram',
  'the-nine-classes-are-back': 'realm-art',
  'blood-bowl-and-raid-trials': 'ls-molten-core',
  'warcraft-reborn-boots': 'ls-blackrock-depths',
};
const NEWS_BY_CATEGORY: Record<string, string> = {
  release: 'ls-blackrock-depths', maintenance: 'ls-deeprun-tram', event: 'ls-zulgurub', 'dev-diary': 'ls-uldaman', news: 'ls-eastern-kingdoms',
};
export const newsArtKey = (slug: string, category: string) => NEWS_BY_SLUG[slug] ?? NEWS_BY_CATEGORY[category];

const FEATURE_BY_CATEGORY: Record<Category, string> = {
  classes: 'ls-blackrock-spire', power: 'ls-ahnqiraj', world: 'ls-eastern-kingdoms', challenge: 'ls-molten-core',
  'dungeons-pvp': 'ls-alterac-valley', professions: 'ls-gnomeregan', cosmetics: 'ls-zulgurub', 'world-map': 'ls-kalimdor',
};
export const featureArtKey = (category: Category, override?: string) => override ?? FEATURE_BY_CATEGORY[category];

const TIMELINE_BY_WORD: Array<[RegExp, string]> = [
  [/molten core/i, 'ls-molten-core'], [/zul'?gurub/i, 'ls-zulgurub'], [/blackwing/i, 'ls-blackwing-lair'], [/snowgrave|winter/i, 'ls-snowgrave'],
  [/alterac/i, 'ls-alterac-valley'], [/dungeon|mythic/i, 'ls-blackrock-depths'], [/launch|shut/i, 'realm-art'], [/alpha/i, 'ls-uldaman'],
  [/onyxia|atal/i, 'ls-blackrock-spire'], [/boss|setis/i, 'ls-ahnqiraj'], [/first boot/i, 'ls-blackrock-depths'], [/client/i, 'ls-gnomeregan'], [/restoration/i, 'ls-uldaman'], [/hardcore/i, 'ls-scholomance'],
  [/level|xp|experience/i, 'ls-eastern-kingdoms'],
];
export const timelineArtKey = (title: string) => TIMELINE_BY_WORD.find(([re]) => re.test(title))?.[1];
