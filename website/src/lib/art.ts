// Client-origin art (D-032/D-033b): real WoW/Ascension images converted from the owner's own client by
// launcher/tools/extract-client-art.py into the gitignored public/client-art/. Used only when the build is local
// (`astro dev`, BB_BUILD=dev) or explicitly private (PRIVATE_ART=1, output dist-private/). Every other build gets null
// here and renders neutral surfaces instead (no stock photos); the astro.config integration also deletes
// <outDir>/client-art and postbuild asserts that no client-art path or reference is left.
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

/** URL of a key-art file, or null (art off or file missing). `small` = the card-sized -sm variant when it exists. */
export function art(key: string | undefined, small = false): string | null {
  if (!ART_ON || !key) return null;
  if (small && existsSync(join(dir, `${key}-sm.webp`))) return `/client-art/${key}-sm.webp`;
  return existsSync(join(dir, `${key}.webp`)) ? `/client-art/${key}.webp` : null;
}

export const KEY_ART = {
  home: 'ls-blackrock-depths',
  showcase: 'ls-snowgrave',
  showcaseSmall: 'ls-molten-core',
  features: 'realm-bronzebeard',
  news: 'ls-eastern-kingdoms',
  timeline: 'ls-eastern-kingdoms',
  auth: 'ls-blackrock-spire',
  proof: 'ls-molten-core',
} as const;

const NEWS_BY_SLUG: Record<string, string> = {
  'the-restoration-begins': 'ls-eastern-kingdoms',
  'how-to-connect': 'ls-deeprun-tram',
  'website-preview': 'ls-gnomeregan',
};
const NEWS_BY_CATEGORY: Record<string, string> = {
  release: 'ls-blackrock-depths', maintenance: 'ls-deeprun-tram', event: 'ls-snowgrave', 'dev-diary': 'ls-uldaman', news: 'ls-eastern-kingdoms',
};
export const newsArtKey = (slug: string, category: string) => NEWS_BY_SLUG[slug] ?? NEWS_BY_CATEGORY[category];

const FEATURE_BY_CATEGORY: Record<Category, string> = {
  classes: 'ls-blackrock-spire', power: 'ls-ahnqiraj', world: 'ls-eastern-kingdoms', challenge: 'ls-molten-core',
  'dungeons-pvp': 'ls-blackrock-depths', professions: 'ls-gnomeregan', cosmetics: 'ls-zulgurub', 'world-map': 'ls-snowgrave',
};
export const featureArtKey = (category: Category, override?: string) => override ?? FEATURE_BY_CATEGORY[category];

const TIMELINE_BY_WORD: Array<[RegExp, string]> = [
  [/molten core/i, 'ls-molten-core'], [/zul'?gurub/i, 'ls-zulgurub'], [/blackwing/i, 'ls-blackwing-lair'], [/snowgrave|winter/i, 'ls-snowgrave'],
  [/dungeon|mythic/i, 'ls-blackrock-depths'], [/launch|shutdown/i, 'realm-bronzebeard'], [/alpha/i, 'ls-uldaman'], [/onyxia|atal/i, 'ls-blackrock-spire'],
  [/boss|setis/i, 'ls-ahnqiraj'], [/first boot|client/i, 'ls-gnomeregan'],
];
export const timelineArtKey = (title: string) => TIMELINE_BY_WORD.find(([re]) => re.test(title))?.[1];

const ICON_BY_CATEGORY: Record<Category, string> = {
  classes: 'class-paladin', power: 'icon-rune-old-clans', world: 'icon-zone-dun-morogh', challenge: 'icon-judgement',
  'dungeons-pvp': 'icon-bulwark', professions: 'icon-hammer-deepforge', cosmetics: 'icon-circlet-prophecy', 'world-map': 'icon-zone-ironforge',
};
export const featureIconKey = (category: Category) => ICON_BY_CATEGORY[category];
