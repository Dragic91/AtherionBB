# Azzar Faire — in-game acceptance checklist

Run after the deploy on a throwaway account (never the owner's characters), Alliance and Horde character, level 60.
Close the shop window before typing chat lines; confirm the game window is in front before any key. Record each line
as PASS / FAIL with a screenshot name in `docs/evidence/private/` (git-ignored) and the date.

## Access

- [x] Stormwind Faire tent: Promoter of the Azzar Faire offers **Azzar Faire** (Alliance, 1650200) with the Promotional
      Ticket; Orgrimmar tent offers 1650201 (Horde). Each character sees only its own.
- [x] The Azzar Faire Portal (239835) in the tent takes the character to Dawnrise Island and credits 'Azzar Faire Portal
      Used'; Synix takes the ticket (100 tickets + 800 Runes of Atherion).
- [x] Return portals beside the arrival point: one Portal to Stormwind and one Portal to Orgrimmar (Run 10).
- [x] No Broken Dreams portal ring at the Faire (neither copy, around -1862 -12061).

## NPCs, gossip, vendors

- [x] Synix chain: Goblin Security Screening (scan credit), Faire Points of Interest, The Face of the Faire, Those Who
      Bring the Dough (pins to Greely, Aldara, Pipa, Hobart).
- [x] Vendors open and sell at ticket prices: Mega, Brumm, Mizzle (new 'Let me see what you have for sale.'), Griftah,
      Takk, Belle, Snagg, Rikky, Otto Wonka, Boomie Sparks, Locko Locomotion, Costumed Entertainer, Carl Goodup, Arcane
      Projection of Amadeus, Wixie (new vendor option), Master Engineer Grak, Gobish, Betty, Nix Winncket, Noggenfogger
      Dealer (new vendor option), Beach Bar Manager (Revitalizing Coffee).
- [x] Reward tokens: a token from an achievement mail is accepted by its NPC (e.g. Token: Golden Spectral Duck at Takk).
- [x] Lucky Box (Nix Winncket, 100 tickets): one random reward; What's in the box? earned.
- [x] Mysterious Wonka Egg hatches into the Cracked Wonka Egg (590,400 s; test with `.additem` + time skip not available:
      check the item's remaining duration) and the cracked egg gives one of the six Wonkas.
- [x] Ticket boxes pay their full amount.
- [x] Nix Winncket sells the Azzar Faire Coin for 50 tickets; each mini-game takes one coin per player and refuses
      a starter without one (message names the Raffle Stand).

## Quests

- [x] Every Faire quest giver offers its quests with the live texts (no '???'), levels 10+, rewards tickets + runes;
      every turn-in shows a completion text (38 written, INFERRED) and item quests a progress text.
- [x] Mini-game dailies (Breaking the Bullet Romper, Shadow Eye, Burnt Rubber and Gasoline, Lead Stuffed Ducks,
      Vertical Ascent, Wonka Wonka!) are daily and complete after one match.
- [x] Our Star Attraction (Gizmo) and Facing the A.B.Y.S.S. (Mizzle) complete after an A.B.Y.S.S. battle.
- [x] Balance on the Island takes the Dawnrise Native Seed at turn-in.

## Mini-games

- [x] Bullet Romper: Normal and Hardcore (Wrathful Fel Reaver) start from Rikky; win gives tickets, credits.
- [x] Duck Hunt: Normal and Hardcore from Takk; cannon repair; frog kick on foot (Footfrog Player progress).
- [x] Shadow Eye: Normal and Hardcore from Snagg; crystals, revive.
- [x] Rainbow Race (Brumm), Vertical Ascent (Belle, nine courses), Wonka Wonka! (Otto Wonka).
- [x] A.B.Y.S.S. (Mizzle): a match starts; entity variants appear at random over several matches; Escapist's Jump and
      Wonka Sprint count.
- [x] Every mini-game's exit portal returns to the Faire.

## Island

- [x] Hidden objects: the seven Ancient Tablets, six 'Vasse' vessels, Ancient Troll Chest, Yth'qwa fossil are findable
      and usable (Forgotten Tragedy, Gizmo Hideouts, An Ancient Troll Chest, Fossilized Tentacles? progress). Run 10
      played the chest and a tablet; the rest are gated by azzar-faire-hidden-objects.
- [x] Guardians: Wrathful drops Flickering Essence; the brazier wakes the Demented Guardian, which drops the Ancient
      Sceptre (not covered by the scenario); the bell wakes the Mourning Guardian; Forgotten Guardians of Azzar.
- [x] Infested Ruins memory scene plays when walking up to the trigger; Hidden Stories earned.
- [x] Cursed Vrykul Ruins: standing still stacks Corruption of the Sleeper, moving clears it; 20 stacks = Embraced by
      the Sleeper.
- [x] Troll dancers (Keerih, Ladamba, Draash) dance; /dance at each = The Sinister Dance; /kiss Pipa = Befriending the
      One True Owner.
- [x] Trash piles give Non-Recyclable Waste (played in the client in Run 11). The Sin of
      Gluttony counts 70 Drunken Revelers (criteria 60183, azzar-faire-sin-of-gluttony), not cocoons; the webbed
      Unlucky Faire-goers are scenery.
- [x] Remains of an Ancient Monument (cathedral) awards The Splendor of the Ruined Cathedral; Beach Chair toy at the
      Beach Bar awards Protect That Skin!.
- [x] Exploration: Welcome to the Glorious Azzar Faire!, Azzar Faire Pathfinder.

## Known limits (not failures)

- Achievement category and Vanity Store filter: shown again from client 0.4.28 (stable seq 20, 2026-11-26; CA-12).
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


Run 1 follow-up (2026-11-25): both client crashes were Discord's overlay, not Faire data. Discord started 20:46, hooked
the running client 20:47 (discord_hook.log) and the vendor crash came 3 minutes later inside that hooked process; every
later start hung or crashed when the hook loaded the Ultra-HD DXVK d3d11.dll ~35 s in. Fixed in the launcher (d3d11.dll
kept as .DISABLED; LAUNCHER.md launch step 3).

## Run 2 (2026-11-25, gate57 build e35be133b, same throwaway, Discord running)

Client note: runs 1 and 2 used game\client, the pristine CoA extraction snapshot (patch-Z/ZG only, 'Project Descension'
login), not the player client. Their server-side results hold; the visuals were re-checked on the Atherion client in
run 3.

PASS: client stable (login, character select, world) with Discord's hook in; Nix Winncket's vendor opens, every item's
tooltip shows (Azzar Faire Coin 'The official coin of the Azzar Faire to access the mini-games!', Lucky Box); coin
bought for 50 tickets ('Are you sure you wish to exchange 50 Azzar Faire Ticket', 'You receive item: Azzar Faire
Coin'); Brumm takes the coin ('[Azzar Faire] You paid 1 Azzar Faire Coin to play Rainbow Race') and sends the player to
the grid; ready check, Brumm's 'Gentlemen, start your engines!', countdown, kart, coins on the track, standings, 'Back
on the track!' respawn after a fall; Mojojuju 'A Tipsy Destiny': new progress text ('Da spirits be thirsty, Azzarfaire.
Where be dat beer?'), new completion text, rewards (57 silver, 100 tickets, 800 Runes of Atherion), next quest offered.
FOUND AND FIXED (core b63087d11, gated next):
- Azzar Faire Coin icon was a red question mark: its display 141229 is not in the client's ItemDisplayInfo.dbc. It now
  uses the Faire's Gizmo coin icon (140934). Audit of all 576 items the Faire hands out (vendors, quests, creature and
  chest loot): no other missing display.
- '#leave' on the Rainbow Race track was also answered by the Duck Hunt script (all games share map 960): the racer
  landed at Takk. The Duck Hunt hatch now answers only within 120 yd of its arena; regression azzar-faire-race-leave.
OBSERVED (client UI, no gameplay effect): leaving the race raised one Lua error in the client's FrameXML
(UnitFrame.lua:718 UnitFrameEnergyBar_Update: UnitClassMask returns nil while the player frame still points at the
vehicle). It is caught by the client's error collector; a respawn mid-race (also a kart drop) does not raise it.
NOT DONE: a human-steered Rainbow Race finish (screenshot latency is too high to steer; owner to try).
Screenshots 36-49 in the same Desktop folder.

## Run 3 (2026-11-25, gate58 build 2956f41d3, Atherion client profiles\ultra-hd, Discord running)

Client: the launcher's ultra-hd profile (patch-ZYBB + ZYBT..ZYCA), d3d11.dll set to .DISABLED as the launcher does.
PASS: Atherion login and character select; world entry and play with Discord's hook in (no hang); Nix Winncket's shop
shows the Azzar Faire Coin with the gold Faire coin icon (was a red question mark); Brumm's gossip; with GM off the entry
fee is taken ('[Azzar Faire] You paid 1 Azzar Faire Coin to play Rainbow Race') and the player lands on the grid;
'#leave' in the race lobby answers '[RACE] Back to the Faire you go!' and returns the player to Brumm, with no
'[Duck Hunt]' line.
As designed: 'Every player must be ready before the round can start.' repeats every ~4 s in the lobby until everyone is
ready (azzar-rainbow-race.lua lobby state, live 0:29-0:41).
Cleanup: account AZZTEST and character Azzarfaire deleted (console 'account delete'), 7 account-scoped rows removed
(appearance/vanity collection, friend migration, instance times), WTF account folders and config backups removed from
both client folders, realm restarted gracefully (70-verify PASSED) to drop the test's Realm First! entries.
Screenshots 50-56 in the same Desktop folder ('00 READ ME.txt' marks 01-49 as the snapshot client).

## After run 3 (2026-11-25): every mini-game's entry and '#leave', A.B.Y.S.S. solo entry, kart-exit UI error

- Scenarios azzar-faire-{duck-hunt,shadow-eye,bullet-romper,vertical-ascent,wonka-wonka,abyss}-leave (core 5c8559562):
  each game takes the entry coin from its Faire host's first option, puts the player in the game, and '#leave' sends
  them back to map 909 with no other game's chat prefix. Duck Hunt, Shadow Eye, Bullet Romper, Vertical Ascent and
  Wonka Wonka passed on the first run.
- FOUND AND FIXED: A.B.Y.S.S. alone took the coin and then did nothing. Map 968 is a raid map (Map.dbc) and the core
  refuses a player without a raid group, so the paid teleport was refused and the player stayed at Mizzle. Live starts
  a match 'with the current players'. The core now waives the raid-group rule for map 968 on entry and on login inside
  it (src/server/game/Maps/AscensionAzzarFaireMaps.h; MapMgr::PlayerCannotEnter, Player::CheckInstanceLoginValid);
  the script's 'turn on GM mode' notice is gone. The scenario asserts a solo player is still inside after the core's
  60 s raid-group timer. Focused verify VERIFY ALL: PASSED 20261125-103957 (source, build, unit, 7/7 leave
  scenarios); merged as 151bffded, gate59.
- FIXED (client, repo f8a359c): the kart-exit Lua error. client/framexml/Atherion_UnitFrameGuards.lua gives
  UnitFrameEnergyBar_Update the no-class-mask guard UnitFrameRageBar_Update already has; patch-B unchanged. Ships in
  patch-ZYBB with the next client release.
- As designed: the race lobby repeats 'Every player must be ready before the round can start.' every ~4 s.
- Closed by Run 6 below: the Rainbow Race was driven to the finish in the real client.

## Run 6 (2026-11-26, live build after gate62, client 0.4.28, profile ultra-hd)

Rainbow Race end to end in the real client, on a throwaway GM account (AZZRACE, character Kartrunner, Human Warrior
level 1, GM mode off). The account, its character and its WTF folder were deleted afterwards and Config.wtf was
restored byte for byte. Screenshots: Desktop folder 'Rainbow Race in-client test 2026-11-26' (29 shots).
- Faire: '.go creature 13800598' lands at Brumm; 'Welcome to the Glorious Azzar Faire!' pops on arrival. Brumm's menu
  shows Start a Rainbow Race / Can you tell me more about The Race? / I'd like to browse your goods.
- 'Start a Rainbow Race' takes the coin ('You paid 1 Azzar Faire Coin to play Rainbow Race') and lands the player on
  the grid; the grid Brumm sits on his red rocket. 'I'm ready! Let's race!' starts the 3-2-1 countdown, seats the
  player in the kart and shows the vehicle bar, coin counter and standings.
- The kart was driven by the GM helper '#rr autopilot' (the server drives the player's own kart: keystrokes through
  screenshots are too slow to steer). Laps 1/3 01:20.337, 2/3 01:06.967 (best lap, 'final lap' banner), item box
  pickup ('strapped into [Obsidian Fury]'), coin pickups; finish 1st.
- Rewards on screen and in the database after '.save': 500 Azzar Faire Tickets (558530), 4000 Runes (375250), the
  Runes milestones, 'Karts and... Friends?' (90142, the race's first-match achievement) and 'Safe Road'.
- '#leave' on the podium: '[RACE] Back to the Faire you go!', the player stands beside Brumm on Dawnrise.
- No client Lua error when leaving the kart (the 0.4.28 UnitFrameEnergyBar_Update guard), no crash log.
Cleanup: account 114 deleted on the console, 7 account-scoped rows removed (appearance 4, friend migration, instance
times, vanity), leftover check empty; no Realm First! was earned.
NOT COVERED: a human hand on the A/D keys. The steering input itself is client-native vehicle movement; the lap
counting, finish and rewards above ran the player's path.

## Run 7 (2026-11-26, Horde sweep, live build after gate62, client 0.4.28, profile ultra-hd)

Throwaway AZZSWEEP (id 115) / Faireorc (Orc Warrior, level 20 by console), GM off. Account, character, 7 account-scoped
rows and the WTF folder removed afterwards; Config.wtf restored byte for byte. Screenshots: Desktop folder 'Azzar Faire
Horde sweep 2026-11-26' (33 shots).
PASS in the client:
- Orgrimmar Faire tent: the Promoter offers the Horde 'Azzar Faire' (1650201) with the live text and the Promotional
  Ticket; the Azzar Faire Portal there counts 'Azzar Faire Portal Used' and lands on Dawnrise Island beside both return
  portals; 'Welcome to the Glorious Azzar Faire!'; Synix's turn-in pays 100 tickets and 800 Runes ('Starting from
  Scratch') and offers Goblin Security Screening at once.
- The Sinister Dance (/dance with the troll dancers), Befriending the One True Owner (/kiss Pipa), Protect That Skin!
  (own Beach Chair at the Beach Bar), the Ancient Vrykul Cathedral page text.
FOUND AND FIXED (core, gated as gate64; regressions run through verify_all):
- Goblin Security Screening never completed for a player standing away from Synix: his SmartAI cast the self-range
  Scanner Check (255831) at the player, and SMART_ACTION_CAST drops a cast whose target is beyond the spell's range.
  Run 1 passed only because '.go creature' had put the player inside Synix. He now casts it on himself (rev_..._80);
  regression azzar-faire-security-screening (Horde and Alliance, 4 yd away).
- The troll dancers rendered pure white and Snagg (Shadow Eye host) bald and unclothed: 52 non-goblin Faire NPC
  templates used bare player models without DisplayInfoExtra (live displays 650xxx are not in our client). Each uses a
  dressed stock NPC display of its race now, festival and civilian looks, INFERRED (rev_..._81).
- Reading the Remains of an Ancient Monument awarded nothing: as a type 9 text object the client opens its page itself
  and sends only CMSG_GAMEOBJ_REPORT_USE, which never reaches the island script. It is a goober with the same page now
  (rev_..._82); regressions azzar-faire-cathedral-reading and azzar-faire-beach-chair. Players with the old object in
  their WDB cache need a cache clear: the next client release should carry clearCache = true.
- Balance on the Island (and its repeat) could not be completed: Planting seed needs spell focus 1561, and the templates
  layer had turned Fertile Soil from that focus into a goober, so every planting failed with REQUIRES_SPELL_FOCUS. It is
  the focus again (rev_..._83); the spell's own effects give 'Seeds planted' and plant a Dawnrise Sprout. Regression
  azzar-faire-balance-seeds.
Audits (server data, 2026-11-26): 32 Faire vendors all stocked (Mizzle's vendor option comes from azzar-abyss.lua);
63 Faire quests have quest and completion texts, no '???', level 10+, ticket rewards; every creature-credit objective
and quest item has a source (the glass shards come from Throw Bottle's summoned Glass Shards); every one of the 241
Faire achievements has a source (85 script-awarded, the rest by credit, quest, item, object, emote or cast). New
gates: both dailies of each mini-game complete after one match; Hardcore starts for Bullet Romper (Wrathful Fel Reaver,
Hardcore I), Shadow Eye and Duck Hunt; a climb gate for each of the nine Vertical Ascent courses (checkpoints in order,
goal, 300 tickets, the course achievement).
- FIXED: the Mysterious Wonka Egg only aged while its owner was online (164 hours played to hatch); like the stock
  Mysterious Egg with the same 590,400 s it now runs on real time (rev_..._84).
- Audits: all 21 reward tokens are accepted by a vendor (ItemExtendedCost); Azzar Faire Pathfinder and Welcome to the
  Glorious Azzar Faire point at island areas with their own exploration bits (no duplicates, within the explored-zones
  range). Gate65 (2b92433d0b) carries all of it.

## Run 8 (2026-11-26, Alliance re-check after gate65, client 0.4.28, profile ultra-hd)

Gate65 (2b92433d0b) 1140/1140 PASSED, deployed 18:54 (ERROR lines 18810 against 18823). Throwaway AZZCHECK (id 116) /
Fairecheck (Human Warrior, level 20 by console), GM off for the quests. The stale ultra-hd WDB cache was moved to the
scratchpad first (the client rebuilt it). Account, character, 6 account-scoped rows and the WTF folder removed
afterwards; Config.wtf restored byte for byte. Screenshots: Desktop folder 'Azzar Faire Alliance re-check 2026-11-26'.
PASS in the client:
- Stormwind tent: the Promoter offers the Alliance 'Azzar Faire' (1650200) with the Promotional Ticket; the tent's
  portal counts 'Azzar Faire Portal Used' and lands on Dawnrise Island; 'Welcome to the Glorious Azzar Faire!'.
- Synix's whole chain: the intro turn-in (100 tickets, 800 Runes, Starting from Scratch); Goblin Security Screening
  accepted 4 yd from Synix: 'Synix says: Don't move...', the knockback and the scan credit (the gate64 fix holds live);
  Faire Points of Interest (Mega, Roller Coaster Builder, Assistant, Beach Bar Manager gossip credits); The Face of the
  Faire (Gizmo); Those Who Bring the Dough (four pins, 'Gizmo's Right Hand', 200 tickets and 1600 Runes).
- The Splendor of the Ruined Cathedral on reading the Remains of an Ancient Monument (the goober page fix holds live).
- Balance on the Island from Kilag: the Dawnrise Native Seed plants at a Fertile Soil ('Planting seed', 1/5 Seeds
  planted, the seed stays in the bag).
- Troll dancers dressed and coloured; vendors Mega (5 pages), Beach Bar Manager (Revitalizing Coffee), Takk (4 pages).
FOUND AND FIXED (core 0ad1f35a8d, rev_..._85): Snagg still rendered in underwear with the dressed display 18760.
Faire NPCs with a creature_display_preset carry UNIT_FLAG2_MIRROR_IMAGE, and the client draws the preset (race, hair,
item displays), not the creature display. Six captured presets held shoulders (Snagg), a buckler (Aldara), a rapier
(Brumm, Takk) or a display missing from the client (Marco, Leonel) in the torso slots. They get a shirt or dress, pants
and boots from item displays the other Faire presets use, INFERRED. Applied live with localreloadpresets and checked
in the client: Snagg (shoulders, green shirt, pants, boots), Aldara (black dress), Takk (Faire vest).
As designed, not a bug: standing still in the Cursed Vrykul Ruins killed the level-20 character in about 24 s
(Corruption of the Sleeper, 5 Shadow damage per stack every 2 s, 20 stacks, per the DBC and its tooltip).
Not covered in the client this run: the glass-shard chain (source audited in Run 7), the corrupted-animal kills.
Gate66 (bronzebeard/main f7e9692db7, the preset fix merged): source 25, unit 1, harness 166, gameplay 1140/1140
PASSED, GATE: PASSED, deployed 22:55 with rev_20261126_85 applied, 70-verify PASSED (ERROR lines 18810, unchanged).

## Run 11 (2026-11-27, the last three checklist items after gate68, client 0.4.28, profile ultra-hd)

Throwaway AZZCHECK (id 119) / Sleepcheck (Human Warrior, level 1, scaling off), god mode on.
PASS in the client:
- Cursed Vrykul Ruins: entering puts Cursed Vrykul Ruins (255849) on the player; standing still for 40 s stacks
  Corruption of the Sleeper (255850) to 20 and earns Embraced by the Sleeper; walking 2.5 s clears the stacks (3 again
  a few seconds after stopping).
- Trash pile (2300135, Fairground Dump): right-click opens the loot window with Non-Recyclable Waste; 'You receive loot:
  [Non-Recyclable Waste]', count 1. The pile model (9bo_broker_trashpile01, scale 0.5) is small and easy to miss among
  the dump's own junk, but it renders and is clickable.
- Quest texts (database sweep of all 61 quests offered on map 909): no '???', MinLevel 10+, every quest has a
  description and a completion text, every item quest a progress text; 58 reward tickets (558530) + runes (375250), the
  three tickets-only quests (The Sleeper's Misfit, both Clandestine Contacts) are as captured in the package.
Cleanup: account 119 deleted, its appearance/vanity/friend-migration rows removed, Config.wtf restored, WTF folder gone.
FOUND AND FIXED (server sweep after Run 11):
- The burning Noggenfogger runners never ran: both runner spawners (13800605/13800606) started Ascension's path ids
  121010270/121010300, which the package imported as 138006050/138006060 ("doesn't have waypoint path id" in the live
  log). rev_20261127_89 points them at the imported paths; new regression azzar-faire-burning-runners (a Mycologist
  reaches point 18). A sweep of all 1094 SAI waypoint starts in the world DB found no other missing path.
- The Sommelier icons (above), rev_20261127_91.
- azzar-faire-small-events now also opens a Trash pile with Opening (as the client does on its open lock) and loots
  the Non-Recyclable Waste.
Gate69 (bronzebeard/main 325e2a322a) carries the sweep: 1141 passed, 2 failed then passed on the gate's rerun
(trollbane-paragons-spawned: two Chains of Ice casts did not root in 20 s; blackwood-rift-closes-after-channel: a third
Horned One broke the channel, as in the gates of 11-16 and 11-17). GATE: PASSED, deployed 2026-11-27 ~12:00 with
rev_20261127_89/_90/_91. Both scenarios hardened on bb/server-sweep (cf70f69f14: three casts allowed; every Horned One
within 40 yd killed before the click).
- The Bullet Romper and Shadow Eye dailies ('Complete a ... game') counted only a won match; Run 10 saw a Bullet
  Romper loss leave the daily at 0/1. A lost match now completes them too, as Duck Hunt does, and still pays no tickets
  (azzar-bullet-romper.lua v1.58, azzar-shadow-eye.lua v1.7a). New regressions azzar-faire-bullet-romper-loss (clock
  runs out with '#br time 1') and azzar-faire-shadow-eye-loss (Game Over). Verify source + 8 Bullet Romper/Shadow Eye
  scenarios PASSED; the two hardened flakes passed 3 of 3. Merged b24a7227a3; gate70 PASSED (1145/1145, no reruns) and deployed 2026-11-27 ~15:20; ERROR lines 18809 unchanged.
World DB reference sweep (2026-11-27, live bb_world): vendors, loot, quest givers/enders, quest objectives, start
items, rewards, creature/gameobject spawns and gossip texts have no dangling reference. Observations, not changed:
- 138 npc_vendor lists have no creature of their entry: CoA's virtual lists (tier tokens 91000001-13, Mythic+/PvP
  vendors, scroll shops), opened by code or by type-3 gossip options through SendListInventory(guid, list). By design.
- Type-1 gossip options on spawned NPCs whose ActionMenuID has no gossip_menu (the Zul'Gurub outfit recovery on
  Jin'rokh/Al'tabim/Maywiki/Falthir, the Felwood plant question on Arathandris/Maybess, Mau'ari's cache, the Aquatic
  pendant halves, Tog Rustsprocket, Ambassador Sunsorrow, Raelorasz, Ram Master Ray, the alchemy-mastery unlearners),
  and six creatures whose gossip_menu_id has no menu (Winkey, Lexlort, Vartrus the Ancient, Palena Silvercloud, plus
  two unspawned). Stock AzerothCore's base data has the same gaps; no source for the missing texts, so nothing is
  invented. Quests on these NPCs are unaffected.
CoA GitHub check (coa/main fetched 2026-11-27, head 0954ce1d28): the only Azzar Faire change since 11-20 is #13471
(9fcf419522, take the Azzar Faire items out of the Vanity Store). It writes 0-price rows only on a realm whose
coa_client_vanity_collection already holds priced rows; ours holds one 0-price row and the store falls back to
VanityCollection.dbc, where none of the 581 listed items has a price (read 2026-11-27). So none of them is buyable here
and the change is a no-op for Bronzebeard; nothing to port.
SmartAI sweep (live bb_world): 86 spawned creatures carry AIName SmartAI with no rows (harmless, default AI); no
gameobject gap. 21 creatures have SmartAI rows but another AI: the AQ20 Rajaxx officers, Sunblade Arch Mage and Dark
Fiend run their C++ scripts (rows unused), the rest are unspawned or out of scope (Basalthane's CoA difficulty entries,
Outland), except two FIXED (rev_20261127_92, stock AzerothCore has the same gap):
- Rexxar (10182, Desolace): 'I have lost the Drakefire Amulet. Could another be created?' did nothing, so a Horde
  player could not replace the Onyxia attunement amulet. Regression rokaro-restores-drakefire-amulet.
- Revanchion (14690, Dire Maul, Scourge Invasion event 120) never cast Shadow Bolt Volley or Frost Nova. Regression
  revanchion-casts-frost-nova.
Verify source + build + both PASSED; merged 3f6ef1970d; gate71 PASSED (1146 + skinpeeler-shadra-winded on rerun; it failed on the long-lived server as in gate68 and now runs on GM Island, bb/server-sweep b47712c621) and deployed 2026-11-27 ~18:25.

## Run 10 (2026-11-27, Alliance sweep after gate67, client 0.4.28, profile ultra-hd)

Throwaway AZZCHECK (id 118) / Fairesweep (Human Paladin, level 60 by console, scaling off), GM off for the games.
PASS in the client:
- Return portals: Portal to Stormwind at the arrival point lands in Stormwind's Wizard's Sanctum. (A first try failed with
  'Your target is dead': a GM teleport had dropped the character under the map and killed it; not a portal fault.)
- Bullet Romper (Rikky): daily 'Breaking the Bullet Romper' offered ('Complete a Bullet Romper game'); Normal takes the
  coin, '#ready' starts the round (vehicle bar, Fel Reaver, orbs, red fire, 6:00); a loss ('Every mecha was destroyed.
  The Fel Reaver stands.', stats line, round 2 offered) leaves the daily at 0/1; a win ('The Fel Reaver has been
  broken!', 500 tickets) completes it; '#leave' returns to Rikky; turn-in pays 200 tickets / 1600 Runes. Hardcore: the
  red Wrathful Fel Reaver, 7:30; a win gives 500 tickets, Bullet Romper: Hardcore I, Heavy play, No One Brings Out the
  Big Gun, Let's Keep It Easy.
- Vertical Ascent (Belle): daily offered; the coin is taken; Belle's roulette picks a course (Troll), its portal lights;
  the Zandalari course: the bed suits the player up (Gravitational suit, Return to Checkpoint), checkpoint 1/3 counts;
  a far teleport takes the suit off ('Suit off. Jump into the bed...'), as designed; with '#va test' the rest and the
  goal count: 300 tickets, Troll Ascent, Jumps and Friends, the daily, '#1 Fairesweep 2:48', back to the lobby in 30 s;
  the lobby's exit portal returns to Belle ('went back to the Faire'); turn-in 200 tickets / 1600 Runes.
- Wonka Wonka (Otto Wonka): daily offered; coin taken; '#ready' gives the Orange Wonka mount, banana bar, the five
  Wonka counters and 7:43; storm and hydra phases announce.
  The match runs to 0:00: daily complete, Predator / Environment / Explosion Avoided and The avoidable has been avoided,
  'Round 2 is now available'; the Azzar Faire Portal down the road ('Exit!') returns to Otto Wonka; turn-in 200 / 1600.
- Mysterious Wonka Egg: 'Duration: 7 days', counting down on real time (587,372 s left after 50 minutes); with its time
  cut to 150 s it hatched at login ('Your Mysterious Wonka Egg has hatched!', Cracked Wonka Egg), and the cracked egg
  gave a Cyan Winged Wonka. A Ticket Box (1000) paid exactly 1000 tickets (2200 -> 3200).
- Reward token: Takk's shop takes the Token: Golden Spectral Duck for the Golden Spectral Duck.
- Vendor sweep (all 32 Faire vendors, an in-client check of every item's icon and cost): every shop opens; prices in
  tickets (reward tokens for the token items; the Assistant, Beach Bar Manager and Sommelier sell for gold); Otto
  Wonka hides the Horde-only Armored Horde Wonka from an Alliance character and the already owned Mysterious Wonka Egg.
- Our Star Attraction (Gizmo) and Facing the A.B.Y.S.S. (Mizzle) both complete after a lost A.B.Y.S.S. match (a third
  entity, Air Elemental, 5:52; 'Nobody survived', 50 tickets, The First Descent).
- Island: An Ancient Troll Chest (500-ticket box); the Ancient Tablet of Scars counts (criterion 60116); the Infested
  Ruins memory scene (Yth'qwa, Elahara, the Val'kyr) ends with Hidden Stories; the Awakened Wrathful Guardian drops
  Flickering Essence; after the fix below the brazier burns with void fire, the Demented Guardian wakes and drops the
  Ancient Sceptre, the bell wakes the Mourning Guardian, and the third kill gives Forgotten Guardians of Azzar; Azzar
  Faire Pathfinder after the ten areas (Ala'Taclar and City of Azdalar located from their WorldMapOverlay rectangles).
FOUND AND FIXED:
- Two return portals to each city at the arrival point: the package's captured pair (195139 / 195140) and an INFERRED
  pair (2300730 / 2300731) added beside it on 11-24. The inferred pair is gone (rev_20261127_86); regression
  azzar-faire-return-portals now checks the captured pair. Seen in the client before and after.
- A Bullet Romper Normal win gave no 'Mechas and Friends' (90102): its KILL_CREATURE 99508 credit came only from the
  natural kill, which reaches the tapping group. Normal now gets Hardcore's per-pilot credit (azzar-bullet-romper.lua
  v1.57); the win scenario asserts 90102 with no shot fired.
- The Brazier and the Bell of an Ancient King never woke their guardians for a player: both are key-locked door objects,
  for which the client opens the lock itself and sends only CMSG_GAMEOBJ_REPORT_USE (server log), and their SmartAI
  listened to a plain use only (gossip-hello filter 1). The events take either packet now (rev_20261127_88); the
  gameplay harness's use_nearby_gameobject can send the report packet ("packet": "report") and the guardians scenario
  uses it. Seen working in the client after a restart (a reload alone keeps the object's old event list).
Gate68 (bronzebeard/main a5a8209dda) carries the three fixes: PASSED (1139 + 2 passed on isolated rerun: skinpeeler-shadra-winded, trollbane-paragons-spawned, neither Azzar Faire) and deployed 2026-11-27 07:53; rev_20261127_86 and _88 applied at start.
NOT FIXED (client data): five Sommelier drinks (Coconut Rum, South Island Iced Tea, Potent Pineapple Punch, Sunkissed
Wine, Blackheart Grog) show a red question mark: their Item.dbc displays (61560, 61561, 63604, 63606) have ItemDisplayInfo
rows without an icon, and for items in Item.dbc this client takes the icon from its own Item.dbc (a server displayid
change, tested live with a cleared WDB cache, changed nothing; reverted). Needs an icon on those rows in the next client
DBC release. UPDATE (Run 11): fixed server-side after all. itemdisplayinfo_dbc rows are streamed to every client at
login and override its own rows; rev_20261127_91 fills the four rows (INFERRED drink icons) and the client's GetItemIcon
returns INV_Drink_22/16/22/08/05 for the five drinks (seen 2026-11-27, live test before the migration).
Notes: the GM '.die' gives no kill credit and no loot (nothing tapped the target); '.damage' does. The burning Noggenfogger
Mycologists at the Great Temple shout 'Ahhhhhh' every 8-15 s by their script (several at once fill the chat). The roof
'Sommelier' (372164) is scenery; the vendor (372165) walks the beach. Cleanup: account 118, its character and 10 account
rows deleted, no leftover character rows; Config.wtf restored byte for byte; WTF\Account\AZZCHECK removed; the ultra-hd WDB
cache was rebuilt by the client (the old one is in the scratchpad).

## Run 9 (2026-11-27, Horde run after gate66, client 0.4.28, profile ultra-hd)

Throwaway AZZCHECK (id 117) / Hordecheck (Orc Warrior, level 30 by console, open-world scaling on), GM off for the quests;
'.cheat god on' after the level-scaled Drunken Revelers killed the starter-geared warrior. Account, character, 8
account-scoped rows and the WTF folder removed afterwards; Config.wtf restored byte for byte.
PASS in the client:
- Horde way in: the Orgrimmar Promoter offers 'Azzar Faire' (1650201), the tent's portal lands on Dawnrise Island,
  Welcome to the Glorious Azzar Faire!, Synix pays 100 tickets / 800 Runes and Starting from Scratch.
- Good Use for Glass (Lyswy): a Drunken Reveler gives up ('Alright, I got it! I'm gone') and hands over a Wiltedsong
  Bottle; Throw Bottle summons Glass Shards (2300150) a few yards ahead, looted for 1/12 (the server log shows 255764 ->
  255765 -> summon). The shards are small (template size 0.2, live value): a sparkle marks them. Turn-in 200 tickets /
  1600 Runes; the repeat is offered at once.
- Balance on the Island: Corrupted Azzar Howler and Toad kills count (1/7, 2/7; the toads are small bodies under the red
  corruption aura); turned in at Wixie (300 tickets / 2400 Runes), the Dawnrise Native Seed is taken.
- Nix Winncket: the Azzar Faire Coin for 50 tickets and the Lucky Box for 100; the box gave an Unstable Black
  Rocket-Missile and What's in the box?.
- Duck Hunt: Normal and Hardcore start from Takk (one coin each); the cannon fires and Repair heals it (+7960, repair
  criterion 60226 at 2); on foot, touching frogs kicks them ('You kicked a frog!', Footfrog Player 4/10);
  Lead Stuffed Ducks completes after a lost match; Takk's 60 s lobby sends you back to the Faire.
- Shadow Eye Hardcore (Snagg): crystals collected (First Sparks progress), caught by the Void, 'The Light frees you'
  (solo self-revive), Game Over after round 2, #leave. The daily is credited only for a won round (as built and gated
  by azzar-faire-shadow-eye-win; Bullet Romper does the same, Duck Hunt credits any match).
- A.B.Y.S.S.: a different entity than Run 4 (Celestial Serpent, its phase lines); Wonka Sprint and Escapist's Jump (a
  ground-targeted leap: press, then click the floor) each count (criteria 60258, 60255); a solo win gives 500 tickets,
  Into the Abyss, Untouched by the A.B.Y.S.S., Conqueror of Holographic Dragon, The First Descent; Facing the A.B.Y.S.S.
  turned in at Mizzle. The bar spells are unlearned on leaving.
FOUND AND FIXED (core a5bbca6ca3): a solo Duck Hunt cannon fell within a minute on Normal and inside 25 s on Hardcore.
The frog groups (5-8, Hardcore +2) were sized for five cannons and all spat at the one standing. A group is now its
share for the cannons standing, at least one (solo round 1: one frog). Regression azzar-faire-duck-hunt-solo-frogs;
verify 20261126-224410 duck-hunt 4/4 PASSED; live script reloaded and seen in the client (one frog a group, the cannon
lasted about 2.5 minutes untended). Gate67 (bronzebeard/main 95ccf4efe5): source 25, unit 1, harness 166, gameplay 1141/1141 PASSED, GATE: PASSED,
deployed 03:03, 70-verify PASSED, ERROR lines 18810 unchanged; the installed duck-hunt script matches the branch.
Not a bug: the ducks and bomb are named '[PH] Duck' / '[PH] Bomb', the live names from the client cache.

## Run 4 (2026-11-25, gate59 build 151bffded, Atherion client profiles\ultra-hd, Discord running)

Gate59: 1116/1117 on the first pass (trollbane-paragons-spawned, the non-Faire combat flake of gate57, passed on its
isolated rerun 20261125-134117), GATE: PASSED, deployed 14:44, 70-verify PASSED.
Throwaway AZZTEST (id 112) / Azzarabyss (Dwarf Hunter, level 60 by console), GM off for every entry.
PASS on the Atherion client, each with one Azzar Faire Coin taken and '#leave' answered only by its own game:
- A.B.Y.S.S. alone (Mizzle): 'You paid 1 Azzar Faire Coin to play A.B.Y.S.S.', the queue, 'Game will start in 10
  seconds with the current players', then a full match (HUD '1 Players Remaining', 'End of Game 5:34', vortex
  transform and bar, Flickering Naaru zones). The raid-map fix works live.
- Duck Hunt (Takk), Shadow Eye (Snagg), Bullet Romper (Rikky), Vertical Ascent (Belle), Wonka Wonka (Otto Wonka):
  arena or lobby reached, host text and instructions shown, '[...] Back to the Faire you go!' back at the host.
FOUND AND FIXED: leaving A.B.Y.S.S. mid-match also printed 'You fell into the abyss. Lives left: 2.': sendHome took
the hover auras 500 ms before the teleport and the match tick counted the drop as a fall (and moved the player to a
tile). A leaving member is no longer active (core 77234a1b0). abyss-leave now leaves two seconds into a running match
and asserts no fall; the raid-timer check is its own scenario, abyss-solo-stays. Focused verify VERIFY ALL: PASSED
20261125-140502; merged 8ab5eb254, gate60.
Cleanup: AZZTEST and Azzarabyss deleted, 7 account-scoped rows removed (checked empty across every account column),
ultra-hd WTF config restored and the account folder removed; gate60's deploy restarts the realm (Realm First! entries).
Screenshots 57-76 in the Desktop folder.
Gate60 (8ab5eb254): 1118/1118 on the first pass, no isolated reruns, GATE: PASSED, deployed 18:11, 70-verify PASSED
(only the usual worldserver ERROR-count warning: 18810 lines against 18822 in the previous run), auth and world ports up.

## Upstream check (2026-11-25, after gate60)

CoA main fetched: 290 commits since our merge base 4c4549305 (2026-11-11). The only Faire change is #13471
(9fcf41952, rev_20261124_10_vanity_azzar_faire_unsold.sql): 581 Faire items get price-0 rows in
`coa_client_vanity_collection`, and only on a realm that fills that table. bb_world's table holds 1 row, so the server
uses VanityCollection.dbc, and there all 581 items carry 0 in the Bazaar Token field (field 6, 35 for 818046 as a
control) and in the other two price fields. The items are already unbuyable in the Vanity Store here; nothing to port.
No other upstream commit touches Faire paths (lua_scripts/azzar-faire, dawnrise, faire SQL).

## Run 5 (2026-11-25, gate60 build 8ab5eb254, Atherion client profiles/ultra-hd)

Throwaway AZZTEST (id 113) / Azzarabyss (Troll Hunter, level 60 by console), GM off, one coin.
PASS: Mizzle took the coin, the solo queue started the match (HUD '1 Players Remaining', 'End of Game 5:53', opponent
Arcane Encounter), '#leave' mid-match brought the player back to Mizzle with the Abyss spells unlearned and no
'You fell into the abyss' line: the gate60 fix holds live.
FOUND AND FIXED: the solo leave ended the match within the 1.5 s the leaver stays a member, and finish() still sent
the leaver 'Nobody survived the A.B.Y.S.S.' and 'The match is over. Back to the Faire in a few seconds.' and gave the
battle credit (The First Descent). tell() and finish() now skip a leaving member (core 3e7c8fa45); abyss-leave asserts
both lines stay away. Focused verify 20261125-172418 PASSED (4/4); merged e37b92f67. Gate61 died at 18:42 when WSL idled out (install restored from install.gate-prev, 70-verify PASSED); gate61b 1118/1118 PASSED and deployed 2026-11-25 22:54 (ERROR lines 18810, previous 18823).
Cleanup: account 113 deleted, 4 account-scoped rows removed, leftover check empty, ultra-hd WTF restored. The console
level-up earned 'Realm First! Level 60 Hunter' and '... Troll Hunter'; gate61b's deploy restarted the realm and freed them.
Screenshots 77-79 in the Desktop folder.


## Server-side finish gates (2026-11-26, core bb/dawnrise-azzar-faire b018642da8)

Two new scenarios run a whole mini-game on the server, without a client:

- `azzar-faire-race-finish`: coin, grid, ready check with the grid Brumm, three laps, winner's 500 tickets, 4000 Runes
  and 'Karts and... Friends?' (90142). The harness cannot steer, so the GM helper `#rr autopilot` (race script v2.3.8)
  lets the server drive the racer's own kart like a bot kart. Result: 1st in 03:56.259, 0 falls, 56 coins, 17 boxes, 30 items used.
- `azzar-faire-wonka-wonka-round`: coin, `#ready`, the full 480 s game, 'Round 1 is complete', 300 tickets and
  'Wonkas and Wonkas!' (90211).

Focused verify 20261126-065349 PASSED (source 15/15, build, gameplay 5/5 with race-leave, entry-coin and
wonka-wonka-leave). A human steering the kart in the client is still unchecked; the autopilot proves the server path.

More finish gates (same day, merged c6c8086e0c into bronzebeard/main):

- `azzar-faire-duck-hunt-round`: the full 300 s round with no shots: 'Game Over.', 'Defeat.', round 2 offered, and the
  unready 60 s lobby sends the player back to Takk.
- `azzar-faire-bullet-romper-win`: GM `.die` on the Fel Reaver stands for the pilots' shots: 'The Fel Reaver has been
  broken!', 500 tickets, round 2 offered.
- `azzar-faire-shadow-eye-win`: '#se time 5' cuts the clock: 'Victory!', 500 tickets, 'Shadow Eye and friends' (90284).
- `azzar-faire-vertical-ascent-climb`: '#va emerald' + '#va test', teleports through the four heads and the goal:
  300 tickets and the Emerald Dream achievement (90170). Exclusive in clock_policy (the forced pick is process-global).

FOUND AND FIXED (Bullet Romper v1.56): `seat()` teleported a far pilot to the mecha and seated them in the same tick; the
mecha became the mover before the teleport ack, the core dropped the ack (it only takes a player mover) and the pilot
stayed 'being teleported' for the whole game. The pilot is now seated 0.7 s after the teleport. The fix commit
f0ae849c3c carries a wrong 'revert' message (an amend slip; history is not rewritten).

Focused verify 20261126-071355 PASSED: source 15/15, build, gameplay 27/27 (every azzar-faire scenario). A.B.Y.S.S.
keeps its solo-stays and leave gates; a full match needs a real opponent group.

Gate62 (core c6c8086e0c) 1124/1124 PASSED and deployed 2026-11-26 11:22 (ERROR lines 18810, unchanged). The Bullet Romper
seat fix and the race autopilot helper are live. `azzar-faire-abyss-survive` ('#ab time 5': 'Survivors win:', 500 tickets,
90248) verify 20261126-102350 PASSED and merged (scenario only). Every mini-game now has a start-to-end gate.

## Run 12 (2026-11-29, post-sync game check on gate77 bd3882125b, client 0.4.28, profile ultra-hd)

Throwaway FAIREGAME (id 123) / Fairegame (Human Warrior, level 60 by GM command), GM off for the game.
PASS in the client after both CoA sync rounds:
- Rikky's gossip: 'What a determined look!', the daily 'Breaking the Bullet Romper' offered, Normal/Hardcore mech options,
  'Can you tell me more', vendor.
- 'Get in the mech! Normal' takes the Azzar Faire Coin and ports to the Bullet Romper map: 'You have joined the Bullet
  Romper queue', 'Talk to Rikky in the middle when you are ready (or say #ready)'.
- '#ready': 'Fairegame is ready', 'Round 1 is starting!', the mecha vehicle bar (basic shot, super shot, boost), the Fel
  Reaver with Fel orbs, Fel blasts and red fire, mecha health updates (66 %, 50 %), 'End of Game: 6:00'. '#leave' leaves.
Cleanup: account deleted, 4+1+1 account-scoped rows removed, Config.wtf back to F2440A4CE2D5586E, WTF folder and
password file removed.

## Run 13 (2026-11-29, more games on gate77 bd3882125b, client 0.4.28, profile ultra-hd)

Throwaway FAIREGAME2 (id 124) / Fairegamer (Human Warrior, level 60 by GM command).
PASS in the client after both CoA sync rounds:
- Arriving earns 'Welcome to the Glorious Azzar Faire!'.
- Otto Wonka: gossip with the 'Wonka Wonka!' daily, 'Start Wonka Wonka!', the coin; '#ready': 'Round 1 is starting!', the
  Orange Wonka mount, the banana bar, the five Wonka counters and 7:47; 'Storm incoming! Watch the lightning strikes.';
  '#leave': 'Back to the Faire you go!'.
- Belle: gossip with the 'Vertical Ascent' daily, 'Let's climb!', tips, vendor; the Vertical Ascent lobby with its course
  statues and portals and Belle's 'Welcome to Vertical Ascent! Tell me when you're ready, and I'll pick your challenge!'.
- World message from Crow's Cache (E04) while on the island.
Cleanup: account deleted, 4+1+1 rows removed, no orphaned achievements, Config.wtf back to F2440A4CE2D5586E, WTF folder and
password file removed.

## Run 14 (2026-11-29, Shadow Eye on gate77 bd3882125b, client 0.4.28, profile ultra-hd)

Throwaway FAIREGAME3 (id 125) / Fairethird (Human Warrior, level 60 by GM command).
PASS in the client after both CoA sync rounds: Snagg's gossip (the 'Shadow Eye' daily, Normal and Hardcore entries, info);
'Enter the Shadow Eye on Normal' takes the coin; '#ready': 'Round 1 is starting!', riding Brann Bronzebeard, 'Collected
Crystals' counter, the Void eliminating the idle player with 'Revive them before they are lost', 'The Light frees you.
Combat Resurrection Charges Remaining: 0', then 'Game Over.', 'Void Event Points: 1', 'Final scores: #1 Fairethird - 1 pts',
'Round 1 is complete. Round 2 is now available!' and 'Back to the Faire you go!'. Duck Hunt (Takk), A.B.Y.S.S. (Mizzle) and the
race (Brumm) were not opened this run (camera under the floor at Takk); their gate scenarios passed in gate77.
Cleanup: account deleted, 4+1+1 rows removed, Config.wtf back to F2440A4CE2D5586E, WTF folder and password file removed.

## Run 15 (2026-11-29, the remaining game hosts on gate77 bd3882125b, client 0.4.28, profile ultra-hd)

Throwaway FAIREGAME4 (id 126) / Fairefourth (Human Warrior, level 60 by GM command).
PASS in the client after both CoA sync rounds:
- Takk: gossip with the 'Lead Stuffed Ducks' daily, Duck Hunt Normal/Hardcore, info, vendor; Normal takes the coin into the
  Duck Hunt map with a cannon on the platform, 'Talk to Takk on the platform when you're ready to start' and Takk's
  yell 'Welcome, welcome! Grab a cannon... after you tell me you're ready. No duck is innocent!' (the round starts from
  Takk's lobby gossip, not '#ready'; the round itself was played in Run 9 and passes in gate77); '#leave' returns.
- Mizzle <Vortex INC>: gossip with 'Facing the A.B.Y.S.S.', 'Enter A.B.Y.S.S.'; joins the A.B.Y.S.S. queue, 'Welcome to
  The Abbys (40 Player)', the 20/10 s countdown, then the game: Abyss form with Escapist's Jump and Wonka Sprint, 'Your
  opponent: Arcane Encounter. You have 3 lives', Arcane Missiles and Arcane Orbs, Players Remaining and the 5:35 timer;
  '#leave' unlearns both spells and returns.
- Brumm: gossip with the 'Burnt Rubber and Gasoline' daily, 'Start a Rainbow Race', info, vendor; the Rainbow Race map
  with its track and Brumm at the start, 'Every player must be ready before the round can start.' every ~4 s as live.
With Runs 12-14 every Faire game host has been checked in the client on the post-sync build (Bullet Romper, Wonka
Wonka and Shadow Eye played through; Vertical Ascent, Duck Hunt and the race to their lobbies; A.B.Y.S.S. into its game).
Cleanup: account deleted, 4+1+1 rows removed, Config.wtf back to F2440A4CE2D5586E, WTF folder and password file removed.
