# Azzar Faire — in-game acceptance checklist

Run after the deploy on a throwaway account (never the owner's characters), Alliance and Horde character, level 60.
Close the shop window before typing chat lines; confirm the game window is in front before any key. Record each line
as PASS / FAIL with a screenshot name in `docs/evidence/private/` (git-ignored) and the date.

## Access

- [ ] Stormwind Faire tent: Promoter of the Azzar Faire offers **Azzar Faire** (Alliance, 1650200) with the Promotional
      Ticket; Orgrimmar tent offers 1650201 (Horde). Each character sees only its own.
- [ ] The Azzar Faire Portal (239835) in the tent takes the character to Dawnrise Island and credits 'Azzar Faire Portal
      Used'; Synix takes the ticket (100 tickets + 800 Runes of Atherion).
- [ ] Return portals beside the arrival point: Portal to Stormwind / Portal to Orgrimmar work.
- [ ] No Broken Dreams portal ring at the Faire (neither copy, around -1862 -12061).

## NPCs, gossip, vendors

- [ ] Synix chain: Goblin Security Screening (scan credit), Faire Points of Interest, The Face of the Faire, Those Who
      Bring the Dough (pins to Greely, Aldara, Pipa, Hobart).
- [ ] Vendors open and sell at ticket prices: Mega, Brumm, Mizzle (new 'Let me see what you have for sale.'), Griftah,
      Takk, Belle, Snagg, Rikky, Otto Wonka, Boomie Sparks, Locko Locomotion, Costumed Entertainer, Carl Goodup, Arcane
      Projection of Amadeus, Wixie (new vendor option), Master Engineer Grak, Gobish, Betty, Nix Winncket, Noggenfogger
      Dealer (new vendor option), Beach Bar Manager (Revitalizing Coffee).
- [ ] Reward tokens: a token from an achievement mail is accepted by its NPC (e.g. Token: Golden Spectral Duck at Takk).
- [ ] Lucky Box (Nix Winncket, 100 tickets): one random reward; What's in the box? earned.
- [ ] Mysterious Wonka Egg hatches into the Cracked Wonka Egg (590,400 s; test with `.additem` + time skip not available:
      check the item's remaining duration) and the cracked egg gives one of the six Wonkas.
- [ ] Ticket boxes pay their full amount.
- [ ] Nix Winncket sells the Azzar Faire Coin for 50 tickets; each mini-game takes one coin per player and refuses
      a starter without one (message names the Raffle Stand).

## Quests

- [ ] Every Faire quest giver offers its quests with the live texts (no '???'), levels 10+, rewards tickets + runes;
      every turn-in shows a completion text (38 written, INFERRED) and item quests a progress text.
- [ ] Mini-game dailies (Breaking the Bullet Romper, Shadow Eye, Burnt Rubber and Gasoline, Lead Stuffed Ducks,
      Vertical Ascent, Wonka Wonka!) are daily and complete after one match.
- [ ] Our Star Attraction (Gizmo) and Facing the A.B.Y.S.S. (Mizzle) complete after an A.B.Y.S.S. battle.
- [ ] Balance on the Island takes the Dawnrise Native Seed at turn-in.

## Mini-games

- [ ] Bullet Romper: Normal and Hardcore (Wrathful Fel Reaver) start from Rikky; win gives tickets, credits.
- [ ] Duck Hunt: Normal and Hardcore from Takk; cannon repair; frog kick on foot (Footfrog Player progress).
- [ ] Shadow Eye: Normal and Hardcore from Snagg; crystals, revive.
- [ ] Rainbow Race (Brumm), Vertical Ascent (Belle, nine courses), Wonka Wonka! (Otto Wonka).
- [ ] A.B.Y.S.S. (Mizzle): a match starts; entity variants appear at random over several matches; Escapist's Jump and
      Wonka Sprint count.
- [ ] Every mini-game's exit portal returns to the Faire.

## Island

- [ ] Hidden objects: the seven Ancient Tablets, six 'Vasse' vessels, Ancient Troll Chest, Yth'qwa fossil are findable
      and usable (Forgotten Tragedy, Gizmo Hideouts, An Ancient Troll Chest, Fossilized Tentacles? progress).
- [ ] Guardians: Wrathful drops Flickering Essence; the brazier wakes the Demented Guardian, which drops the Ancient
      Sceptre (not covered by the scenario); the bell wakes the Mourning Guardian; Forgotten Guardians of Azzar.
- [ ] Infested Ruins memory scene plays when walking up to the trigger; Hidden Stories earned.
- [ ] Cursed Vrykul Ruins: standing still stacks Corruption of the Sleeper, moving clears it; 20 stacks = Embraced by
      the Sleeper.
- [ ] Troll dancers (Keerih, Ladamba, Draash) dance; /dance at each = The Sinister Dance; /kiss Pipa = Befriending the
      One True Owner.
- [ ] Spider cocoons (Webbed Faire-goers) count toward The Sin of Gluttony; Trash piles give Non-Recyclable Waste.
- [ ] Remains of an Ancient Monument (cathedral) awards The Splendor of the Ruined Cathedral; Beach Chair toy at the
      Beach Bar awards Protect That Skin!.
- [ ] Exploration: Welcome to the Glorious Azzar Faire!, Azzar Faire Pathfinder.

## Known limits (not failures)

- Achievement category and vanity filter stay hidden in client 0.4.25 until the next client release (CA-12).
- 38 completion texts, the coin price and the coin vendor are ours (no source); see AZZAR-FAIRE.md.
- The six package Ladders are not spawned (none in any source).

## Run 1 (2026-11-24, gate56 build, throwaway AZZTEST / Azzarfaire, real client)

PASS: Stormwind Promoter + quest 1650200 text and Promotional Ticket; Faire portal 239835 credit + arrival on Dawnrise
Island (return portals beside it); Welcome to the Glorious Azzar Faire!; Synix turn-in (100 tickets, 800 runes) and
Goblin Security Screening (map scan, 'Scan's clean!'); Faire world map; Broken Dreams ring gone; Brumm menu, daily
Burnt Rubber and Gasoline; Rainbow Race lobby, grid Brumm on his rocket, ready check, countdown, kart, coin counter,
boxes, item bar, acceleration pads.
NOT PASSED:
- Rainbow Race finish: the kart auto-moves, the player steers (A/D); the driver could not steer, so after 9 falls the
  script's safety stop ended the race (works as designed; a human finish is still to be seen).
- **Client crash at Nix Winncket's vendor**: opening the list crashed the client in the tooltip hook
  (GameTooltip.lua:606 -> C_MysticEnchant.GetEnchantInfoByItem, C++ exception) while the merchant frame read the
  rating line of each item (559842 Azzar Faire Lucky Box, 559846 Crestchroma Chameleon). Cause not isolated; after it
  every client start crashed ~45 s in (ACCESS_VIOLATION in ntdll from the d3d9 thread), so other vendors are untested.
  Crash reports: client Errors-archive-20261124.
Screenshots: owner Desktop 'Azzar Faire in-game test 2026-11-24' (35, numbered).

