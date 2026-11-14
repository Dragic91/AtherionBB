// Product groups for art direction, QA thresholds and review sheets (v3). One group per offer:
//   mounts    - Mounts (kept from round 2 unless QA fails)
//   armor     - anything worn on the character (sets, single pieces, tabards, capes)
//   weapons   - single weapons, shields, held items, weapon illusions
//   pets      - companions and tamed hunter pets (creature alone)
//   spells    - transforms, incarnations, spell looks (creature / effect / worn look)
//   toys      - toys, convenience and misc objects (the object alone)
//   bundles   - bundles and warchests (designed grid of the bundle's contents)
//   services  - services, guild services, tokens, icon-only items (designed card art)
export const GROUP_ORDER = ['mounts', 'armor', 'weapons', 'pets', 'spells', 'toys', 'bundles', 'services'];

export function groupOf(x, st) {
  const r = x.plan?.render;
  if (x.kind === 'bundle' || x.category === 'bundles') return 'bundles';
  if (x.category === 'Mounts') return 'mounts';
  if (['services', 'guild', 'tokens', 'tomes'].includes(x.category)) return 'services';
  if (r === 'armor') return 'armor';
  if (r === 'weapon' || r === 'illusion') return 'weapons';
  if (x.category === 'Pets' || x.category === 'TamedPets') return 'pets';
  if (x.category === 'Spells') return 'spells';
  if (x.category === 'Armor') return 'armor';
  if (x.category === 'Weapons') return 'weapons';
  return 'toys';
}
