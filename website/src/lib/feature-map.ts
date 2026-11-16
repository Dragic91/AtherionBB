// Planned page ↔ inventory mapping, WEBSITE §4.3 (49 candidate pages; 2026-11-14: the-world split per map row, G02/G07 own pages). Content files may only use these slugs.
export const CATEGORIES = ['classes', 'power', 'world', 'challenge', 'dungeons-pvp', 'professions', 'cosmetics', 'world-map'] as const;
export type Category = (typeof CATEGORIES)[number];

export const CATEGORY_LABELS: Record<Category, string> = {
  classes: 'Classes',
  power: 'Power systems',
  world: 'Open world',
  challenge: 'Challenge modes',
  'dungeons-pvp': 'Dungeons & PvP',
  professions: 'Professions',
  cosmetics: 'Cosmetics & QoL',
  'world-map': 'The world',
};

export interface Candidate { slug: string; category: Category; inventory: string[] }

const m = (category: Category, slug: string, ...inventory: string[]): Candidate => ({ slug, category, inventory });

export const CANDIDATES: Candidate[] = [
  m('classes', 'original-nine-classes', 'A01', 'A02', 'A08'),
  m('classes', 'warcraft-reborn-spells', 'A03'),
  m('classes', 'new-race-class-combos', 'A04'),
  m('classes', 'talents-from-level-10', 'A05'),
  m('classes', 'class-trainers-and-quests', 'A06'),
  m('classes', 'leveling-unlocks', 'A07'),
  m('classes', 'experience-rates', 'A09'),
  m('classes', 'progression', 'A10'),
  m('classes', 'prestige-mode', 'A11'),
  m('power', 'mystic-enchantments', 'B01'),
  m('power', 'mystic-scrolls-and-reforging', 'B02'),
  m('power', 'enchanting-altars', 'B03'),
  m('power', 'heirlooms', 'B04'),
  m('power', 'item-and-quest-scaling', 'B05'),
  m('power', 'adjustable-difficulty', 'B06'),
  m('world', 'expanded-azeroth', 'C01'),
  m('world', 'worldforged-items', 'C02'),
  m('world', 'creature-rpg-overhaul', 'C03'),
  m('world', 'creatures-drop-their-gear', 'C04'),
  m('world', 'world-bosses', 'C05'),
  m('challenge', 'hardcore-trials', 'D01'),
  m('challenge', 'hardcore-mode', 'D02'),
  m('challenge', 'adventure-mode', 'D03'),
  m('challenge', 'trial-architect', 'D04'),
  m('challenge', 'raid-trials', 'D05'),
  m('dungeons-pvp', 'mythic-plus', 'E01'),
  m('dungeons-pvp', 'raid-difficulties', 'E02'),
  m('dungeons-pvp', 'dungeon-difficulties', 'E03'),
  m('dungeons-pvp', 'hybrid-risk', 'E04'),
  m('dungeons-pvp', 'cross-faction-play', 'E05'),
  m('dungeons-pvp', 'battlegrounds-arenas-war-games', 'E06'),
  m('dungeons-pvp', 'blood-bowl', 'E07'),
  m('professions', 'crafting-overhaul', 'F01'),
  m('professions', 'woodcutting-and-woodworking', 'F02'),
  m('professions', 'book-of-artisans', 'F03'),
  m('professions', 'item-recovery', 'F04'),
  m('professions', 'realm-wide-bank', 'F05'),
  m('cosmetics', 'transmog-and-vanity', 'G01'),
  m('cosmetics', 'hide-custom-appearances', 'G02'),
  m('cosmetics', 'tutorial-book', 'G03'),
  m('cosmetics', 'travel-and-convenience', 'G04'),
  m('cosmetics', 'rotation-assist', 'G05'),
  m('cosmetics', 'no-solo-server-shortcuts', 'G07'),
  m('world-map', 'eastern-kingdoms-and-kalimdor', 'M01'),
  m('world-map', 'dungeons-and-raids', 'M02'),
  m('world-map', 'battleground-maps', 'M03'),
  m('world-map', 'outland-and-northrend', 'M04'),
  m('world-map', 'custom-maps', 'M05'),
  m('world-map', 'pathing', 'M06'),
];

/** Home "three pillars": each links to its first published slug; a pillar with none published is hidden (§2.3.1). */
export const PILLARS = [
  { key: 'reborn', title: 'Warcraft Reborn classes', blurb: 'The original nine classes, rebuilt with new spells, talents from level 10 and new race/class pairings.', slugs: ['original-nine-classes', 'warcraft-reborn-spells', 'talents-from-level-10', 'new-race-class-combos'] },
  { key: 'azeroth', title: 'Expanded Azeroth', blurb: 'New places, rares, world bosses and Worldforged items across the classic continents.', slugs: ['expanded-azeroth', 'worldforged-items', 'world-bosses'] },
  { key: 'challenge', title: 'Challenge modes', blurb: 'Hardcore Trials, Mythic+ and raid difficulties for those who want the long road.', slugs: ['hardcore-trials', 'hardcore-mode', 'mythic-plus', 'raid-difficulties'] },
] as const;
