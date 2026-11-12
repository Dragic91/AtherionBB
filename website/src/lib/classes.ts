// The nine original classes of Bronzebeard — Warcraft Reborn (class pages, home class strip, client-art selection).
// Facts only, each with its source (paths relative to the repo root). "stock" = the unchanged 3.3.5a client/DBC value
// (armor proficiency at level 60, resources, talent tab names: Reborn keeps the 27 stock tab IDs, docs/systems/A05.md:41).
// Races: docs/systems/A04-race-class-combos.md:302-311 ("new" = one of the 12 combos Reborn added).
// Reborn changes: docs/systems/A03.md, A05.md, A06.md, refs/bronzebeard-live/A04-A07.md. Spell IDs are not shown on the
// site (our own data-mining, not a published fact: refs/bronzebeard-live/A03.md:9).

export type Role = 'Tank' | 'Healer' | 'Damage';
export interface Spec { name: string; art: string; role: Role; text: string }
export interface ClassInfo {
  slug: string; name: string; color: string; heroSpec: string;
  roles: Role[]; armor: string; resource: string;
  races: Array<{ name: string; isNew?: boolean }>;
  intro: string; specs: Spec[]; reborn: string[]; sources: string[];
}

const r = (name: string, isNew = false) => ({ name, isNew });

export const CLASSES: ClassInfo[] = [
  {
    slug: 'warrior', name: 'Warrior', color: '#C79C6E', heroSpec: 'fury',
    roles: ['Tank', 'Damage'], armor: 'Plate, shields', resource: 'Rage',
    races: [r('Human'), r('Dwarf'), r('Night Elf'), r('Gnome'), r('Draenei'), r('Orc'), r('Undead'), r('Tauren'), r('Troll'), r('Blood Elf', true)],
    intro: 'Warriors fight in plate at the front of the group and build rage by dealing and taking damage. On Bronzebeard they learn their stances and Taunt from the trainer at level 10, and their talent trees end in the Wrath of the Lich King capstones.',
    specs: [
      { name: 'Arms', art: 'arms', role: 'Damage', text: 'Two-handed weapons. The tree ends in Bladestorm, reachable at level 60; Arms gains the new Endless Rage talent.' },
      { name: 'Fury', art: 'fury', role: 'Damage', text: 'Dual wielding. Titan\'s Grip is the capstone; Reborn adds Dual Wield Specialization, Flurry and Precision to the tree.' },
      { name: 'Protection', art: 'protection', role: 'Tank', text: 'Shield and one-hand weapon. Defensive Stance, Taunt and Sunder Armor come at level 10; the tree gains Toughness and Vitality.' },
    ],
    reborn: ['Heroic Throw becomes a baseline ability at level 46.', 'Defensive Stance, Taunt and Sunder Armor are all learned at level 10.'],
    sources: ['docs/systems/A03.md:28-31', 'docs/systems/A05.md:45-49'],
  },
  {
    slug: 'paladin', name: 'Paladin', color: '#F58CBA', heroSpec: 'holy',
    roles: ['Tank', 'Healer', 'Damage'], armor: 'Plate, shields', resource: 'Mana',
    races: [r('Human'), r('Dwarf'), r('Draenei'), r('Blood Elf'), r('Undead', true), r('Tauren', true)],
    intro: 'Paladins wear plate, heal with the Light and fight with seals and judgements. On Bronzebeard Crusader Strike is part of the kit from level 1, and the Undead and Tauren can be paladins too.',
    specs: [
      { name: 'Holy', art: 'holy', role: 'Healer', text: 'The healing tree of the Light, built on mana and short heals.' },
      { name: 'Protection', art: 'protection', role: 'Tank', text: 'Shield tanking with Righteous Fury from level 10; Reborn adds One-Handed Weapon Specialization and Toughness.' },
      { name: 'Retribution', art: 'retribution', role: 'Damage', text: 'Two-handed melee. The tree ends in Divine Storm at level 60.' },
    ],
    reborn: ['Crusader Strike is learned at level 1, Righteous Fury at level 10.', 'Undead paladins ride their own mounts: Undead Warhorse at 20, Undead Charger at 40.'],
    sources: ['docs/systems/A03.md:29-31', 'docs/systems/A05.md:46', 'docs/systems/A04-race-class-combos.md:388-396'],
  },
  {
    slug: 'hunter', name: 'Hunter', color: '#ABD473', heroSpec: 'marksman',
    roles: ['Damage'], armor: 'Mail', resource: 'Mana',
    races: [r('Dwarf'), r('Night Elf'), r('Draenei'), r('Human', true), r('Orc'), r('Tauren'), r('Troll'), r('Blood Elf'), r('Undead', true)],
    intro: 'Hunters fight from range with bows, guns and crossbows and bring a tamed pet. On Bronzebeard they get Quick Shot from level 1, and Survival hunters can fight in melee next to their pet.',
    specs: [
      { name: 'Beast Mastery', art: 'beastmaster', role: 'Damage', text: 'The pet does the heavy work; the tree strengthens the bond between hunter and beast.' },
      { name: 'Marksmanship', art: 'marksman', role: 'Damage', text: 'Ranged weapon damage and shots. Quick Shot is a new baseline ability from level 1.' },
      { name: 'Survival', art: 'survival', role: 'Damage', text: 'Traps and close combat. Explosive Shot is the capstone; Reborn adds Deadly Focus, Deflection, Hunting for Sport, Improved Tracking and Relentless.' },
    ],
    reborn: ['Quick Shot is a new baseline ability at level 1.', 'Survival can melee alongside its pet.'],
    sources: ['docs/systems/A03.md:28-29', 'docs/systems/A05.md:43', 'refs/bronzebeard-live/A05.md:7'],
  },
  {
    slug: 'rogue', name: 'Rogue', color: '#FFF569', heroSpec: 'combat',
    roles: ['Damage'], armor: 'Leather', resource: 'Energy',
    races: [r('Human'), r('Dwarf'), r('Night Elf'), r('Gnome'), r('Orc'), r('Undead'), r('Troll'), r('Blood Elf')],
    intro: 'Rogues fight in leather with daggers, swords and maces, spend energy and combo points, and strike from stealth. On Bronzebeard their trees end in the Wrath of the Lich King capstones such as Killing Spree.',
    specs: [
      { name: 'Assassination', art: 'assassination', role: 'Damage', text: 'Poisons and finishing moves.' },
      { name: 'Combat', art: 'combat', role: 'Damage', text: 'Sustained melee. Killing Spree is the capstone; Reborn adds Lightning Reflexes, Precision, Reinforced Leather and Repartee.' },
      { name: 'Subtlety', art: 'subtlety', role: 'Damage', text: 'Stealth and openers; the tree gains Improved Ambush.' },
    ],
    reborn: ['Cloak of Shadows is learned at level 60.', 'Combat gains four new talents.'],
    sources: ['docs/systems/A03.md:29-30', 'docs/systems/A05.md:46-49'],
  },
  {
    slug: 'priest', name: 'Priest', color: '#FFFFFF', heroSpec: 'holy',
    roles: ['Healer', 'Damage'], armor: 'Cloth', resource: 'Mana',
    races: [r('Human'), r('Dwarf'), r('Night Elf'), r('Draenei'), r('Gnome', true), r('Undead'), r('Troll'), r('Blood Elf')],
    intro: 'Priests wear cloth and use holy and shadow magic to heal or to deal damage. On Bronzebeard the Holy tree adds talents for a Smite damage style, and Gnomes can be priests.',
    specs: [
      { name: 'Discipline', art: 'discipline', role: 'Healer', text: 'Shields and damage prevention.' },
      { name: 'Holy', art: 'holy', role: 'Healer', text: 'Healing and holy damage. Reborn adds Afterkindling, Blessed Vengeance, Divine Accuracy, Epiphany of Light, Holy Specialization and Radiant Fury.' },
      { name: 'Shadow', art: 'shadow', role: 'Damage', text: 'Damage over time and shadow magic; the tree gains Focused Mind.' },
    ],
    reborn: ['Six new Holy talents support a Smite damage playstyle.', 'Gnome priests are a new race/class combination.'],
    sources: ['docs/systems/A05.md:44-49', 'refs/bronzebeard-live/A05.md:7'],
  },
  {
    slug: 'shaman', name: 'Shaman', color: '#0070DE', heroSpec: 'enhancement',
    roles: ['Tank', 'Healer', 'Damage'], armor: 'Mail, shields', resource: 'Mana',
    races: [r('Draenei'), r('Dwarf', true), r('Orc'), r('Tauren'), r('Troll')],
    intro: 'Shamans wear mail, call on the elements through totems and can heal, fight in melee or cast. On Bronzebeard Enhancement shamans can tank with two-handed weapons, and Dwarves can be shamans.',
    specs: [
      { name: 'Elemental', art: 'elemental', role: 'Damage', text: 'Lightning and fire from range; the tree gains Improved Fire Nova.' },
      { name: 'Enhancement', art: 'enhancement', role: 'Damage', text: 'Melee with totems. Reborn adds Dual Wield, Earthen Attunement, Improved Windfury Totem, Shield Specialization, Spirit Guard, Totemic Bond and Weapon Mastery.' },
      { name: 'Restoration', art: 'restoration', role: 'Healer', text: 'Healing with water and totems; the tree gains Healing Focus.' },
    ],
    reborn: ['Call of the Elements, the Ancestors and the Spirits arrive at levels 30, 40 and 50.', 'Enhancement can tank with two-handed weapons.'],
    sources: ['docs/systems/A05.md:43-48', 'docs/systems/A06.md:31-32', 'refs/bronzebeard-live/A05.md:7'],
  },
  {
    slug: 'mage', name: 'Mage', color: '#69CCF0', heroSpec: 'frost',
    roles: ['Damage'], armor: 'Cloth', resource: 'Mana',
    races: [r('Human'), r('Gnome'), r('Draenei'), r('Dwarf', true), r('Night Elf', true), r('Undead'), r('Troll'), r('Blood Elf'), r('Orc', true)],
    intro: 'Mages wear cloth and deal damage with arcane, fire and frost spells from range. On Bronzebeard Arcane Blast is one of the essential spells unlocked early, and Dwarves, Night Elves and Orcs can be mages.',
    specs: [
      { name: 'Arcane', art: 'arcane', role: 'Damage', text: 'Arcane magic and mana management; Reborn adds five new talents to the tree.' },
      { name: 'Fire', art: 'fire', role: 'Damage', text: 'Burning damage and critical strikes.' },
      { name: 'Frost', art: 'frost', role: 'Damage', text: 'Control and frost damage. Deep Freeze is the capstone; the tree gains Empowered Frostbolt.' },
    ],
    reborn: ['Arcane Blast is an essential spell unlocked early.', 'Three new race/class combinations: Dwarf, Night Elf and Orc mages.'],
    sources: ['refs/bronzebeard-live/A07.md:4', 'docs/systems/A03.md:28', 'docs/systems/A05.md:47-48'],
  },
  {
    slug: 'warlock', name: 'Warlock', color: '#9482C9', heroSpec: 'destruction',
    roles: ['Damage'], armor: 'Cloth', resource: 'Mana',
    races: [r('Human'), r('Gnome'), r('Orc'), r('Undead'), r('Blood Elf'), r('Troll', true)],
    intro: 'Warlocks wear cloth, curse and burn their enemies and command demons. On Bronzebeard the demons come from the class trainer, and Trolls can be warlocks.',
    specs: [
      { name: 'Affliction', art: 'affliction', role: 'Damage', text: 'Curses and damage over time.' },
      { name: 'Demonology', art: 'demonology', role: 'Damage', text: 'Demons and Metamorphosis as the capstone; the tree gains Dark Fixation and Taste for Torment.' },
      { name: 'Destruction', art: 'destruction', role: 'Damage', text: 'Direct fire and shadow damage.' },
    ],
    reborn: ['Demons are learned from the trainer: Imp at 1, Voidwalker at 10, Succubus at 20, Felhunter at 30.', 'Life Tap uses a new Reborn coefficient.'],
    sources: ['docs/systems/A06.md:34-35', 'docs/systems/A03.md:26,30', 'docs/systems/A05.md:47'],
  },
  {
    slug: 'druid', name: 'Druid', color: '#FF7D0A', heroSpec: 'balance',
    roles: ['Tank', 'Healer', 'Damage'], armor: 'Leather', resource: 'Mana (Rage and Energy in forms)',
    races: [r('Night Elf'), r('Tauren'), r('Troll', true)],
    intro: 'Druids wear leather and shapeshift to tank as a bear, fight as a cat, cast as a moonkin or heal. On Bronzebeard Trolls can be druids, the pairing the alpha led with.',
    specs: [
      { name: 'Balance', art: 'balance', role: 'Damage', text: 'Arcane and nature spells. Starfall is the capstone; the tree gains Improved Insect Swarm.' },
      { name: 'Feral Combat', art: 'cat', role: 'Tank', text: 'Bear and cat forms for tanking and melee damage; the tree gains Thick Hide.' },
      { name: 'Restoration', art: 'restoration', role: 'Healer', text: 'Healing over time; Reborn adds Empowered Rejuvenation and Nature\'s Swiftness.' },
    ],
    reborn: ['Troll druids are a new race/class combination.', 'Starfall is reachable at level 60.'],
    sources: ['docs/systems/A03.md:28', 'docs/systems/A05.md:47-48', 'refs/bronzebeard-live/A04.md:7'],
  },
];

export const classBySlug = (slug: string) => CLASSES.find((c) => c.slug === slug);

/** Realm-wide facts for the Classes index (each sourced). */
export const REBORN_FACTS = [
  { value: '9', label: 'original classes, no hero class', source: 'refs/bronzebeard-live/A02.md:5-6' },
  { value: '60', label: 'level cap (Vanilla+)', source: 'refs/bronzebeard-live/A10.md:4-11' },
  { value: '64', label: 'race/class combinations, 12 of them new', source: 'docs/systems/A04-race-class-combos.md:285-291' },
  { value: '10', label: 'first talent point, one point per rank', source: 'docs/systems/A05.md:39-40' },
];
