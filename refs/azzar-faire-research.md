# Azzar Faire / Dawnrise Island: research dossier

Compiled 2026-11-24 for restoring Ascension's Azzar Faire on a 3.3.5a server. Read-only web research.

## How to read this file

- **Main source.** Almost all the detail below comes from two community preservation datasets published on GitHub by `hertigservices/ascension-data`:
  - **EX**: the PostgreSQL export behind `db.exil.es` ("coa-db"), dated 2026-09-13. This is the source for the quest, item, spell, creature, area and gameobject tables.
  - **EXM**: the 2026-08-29 crawl of the `db.exil.es` pages. This is the source for the achievement records.
  - **WDB**: captured client WDB caches. These cover `questcache` (union), `npccache` (gossip text) and `pagetextcache` (readable pages), all from the `season-10-freepick` mode, captured 2026-08-30 to 2026-09-04.
- **Status of the data.** These are records the live server sent to clients, so they are close to primary. They are not a server spawn dump: no creature or gameobject spawn coordinates for map 909/960/968 were found. No vendor lists or loot tables were found for the Faire NPCs either.
- **Video sources.** These are titles, channels, dates and descriptions only. Every transcript endpoint was blocked, so no transcripts were obtained.
- **Labels.** "UNVERIFIED" marks my own inference. Item and quest ids are Ascension's own numbering.
- **Unreachable sources.**
  - Reddit is blocked to scripts.
  - `db.ascension.gg` no longer resolves in DNS.
  - `db.exil.es` sits behind Anubis, and I did not bypass it.
  - The live `ascension.gg` changelog and news APIs now return empty results.
  - The Wayback Machine holds no captures of the Faire's database or changelog pages.
  - Wowhead and mmoprovider return 403.

---

## 1. Event schedule, access, rules, currency

| Fact | Detail | Source |
|---|---|---|
| Realms | Season 10 launched **2026-07-24** on two realms: **Dawnrise** (Free Pick) and **Darkmoon** (Wildcard). | indiekings 2026-07-18; search snippet of ascension.gg |
| Faire release | A VOD titled "NEW ZONE AZZAR FAIR, Ascension Season 10, July 28th, 2026" was uploaded 2026-07-29. A French "Dawnrise Island minigames" guide was uploaded 2026-07-28. **The Faire went live on about 2026-07-28.** | YT W7OUfnABIbM, u1bU9JTAbZs |
| Realm availability | Seasonal realms only: Wildcard/Darkmoon and Free Pick/Dawnrise. "you DON'T [enter] - Unless you start playing on the Wildcard or Free Pick server and gets a character up to level 10". It was **not** available on CoA (Vol'jin). | YT p_c-tL7vSOE desc (2026-08-28) |
| Level requirement | All Faire quests have **min level 10**, and the quest level scales with the player (EX/WDB). An earlier video is titled "[Can't enter Azzar Faire before lvl 60... for now!] 2026-08-01". **The gate was probably 60 at launch and lowered to 10 later (UNVERIFIED).** | EX quest table; YT noB7nkIPE7I |
| Late access | "[Azzar Faire - no portals till update] 2026-09-02": the portals were disabled near the end. On 2026-09-04, the shutdown day, a video shows "Log in to dying server and tp to Azzar Faire". Archive explorers (Eldritch 4K, Vol'jin) visited it in the "Broken Dreams" final patch, which unlocked unreleased content. | YT AflX5KDhiGs, JvgNL3DR2OM, Z-BnwOETnok |
| How players got there | A "modest delegation" of the Faire stood in **Stormwind and Orgrimmar**, with a portal to Dawnrise Island. Gossip 1200465: "The Glorious Azzar Faire has just opened its gates, and the modest delegation it has sent to this city is merely a friendly little outpost. Go on, hurry! The portal will take you straight to Dawnrise Island." | WDB npccache 1200465 |
| Portal objects | GO **239830, 239835, 239859 "Azzar Faire Portal"** (type 22, spellcaster). GO **2300730 "Portal to Stormwind"** and **2300731 "Portal to Orgrimmar"** (type 22) are the return portals on the island. | EX gameobject |
| Breadcrumb quest | The Faire Promoter (creatures 165607 "Azzar Faire Promotioner", 165610/165611 "Promoter of the Azzar Faire") hands out item **558501 Promotional Ticket**, which starts quest **1650200/1650201 "Azzar Faire"**. The objective is the credit "Azzar Faire Portal Used" (credit -2147243813, which is GO 239835), then deliver the ticket to **Synix** at the main entrance. Reward: 100 Azzar Faire Tickets and 800 Rune of Ascension. | EX/WDB quest 1650200/1650201 |
| Ticket currency | Item **558530 "Azzar Faire Ticket"** (epic, stacks to 500,000), currency id 392 (category 41): "Redeem the tickets for exclusive rewards from the Azzar Faire!" | EX items/currency |
| Mini-game entry coin | Item **558531 "Azzar Faire Coin"** (stacks to 1,000), currency 393: "The official coin of the Azzar Faire to access the mini-games!" The mini-game portal gossip reads "If you leave, you will have to pay again to access the mini-game." (1200245). **Coin cost per game and how coins were bought: not found.** | EX; WDB 1200245 |
| Mini-game rules | Aura spell 257209 "Azzar Faire Minigame: You cannot cast spells while participating in an Azzar Faire minigame." Spell 257210 "Ready: You are ready to play the minigame." Spell 257212 "Azzar Faire Minigame: Ready". So there was a ready-check queue (see 4.0). | EX spell |
| Earning tickets | Gossip 1200120: "You can earn Azzar Faire Tickets by participating in the various events and attractions ... If you excel at the games and luck is on your side, you can earn even more tickets! ... If you lend a hand to visitors or faire staff in need, you'll get tickets ... To claim your rewards, go find **Mega in the central tent**." Gossip 1200125 (Nixy): "The better you are, the more tickets the faire rewards you with." | WDB |
| Redeeming tickets | Gossip 1200103 says the **Official Reward Stand** (Mega, the Reward Manager) sells "the most valuable and unique items bearing the Azzar Faire seal". "All the minigames offer unique rewards. Make sure to speak with the organizers of each game". There are also "various stalls with their own exclusive rewards: balloons, fireworks, toys, antiques". | WDB |
| Cross-realm vanity | "daily quests that reward you with tokens that you can spend on a large array of different mounts, auras, transmogs that are vanity items used across the servers". | YT p_c-tL7vSOE desc |
| Quest rewards | Every Faire quest pays Azzar Faire Tickets plus **Rune of Ascension (item 375250) at 8 runes per ticket**. Typical amounts are 100/800, 200/1600, 300/2400 and 500/4000. The mini-game quests carry flag 4096 (**daily**). | EX/WDB |
| Shutdown | Ascension shut down its emulated realms on 2026-09-04. | kami-labs 2026-09-01; Wowhead (title only) |

**Sub-areas (EX `area`).**

- Map **909 "Azzarfaire"**: zone 10078 Dawnrise Island (plus 10110, a duplicate) and 10081 Glorious Azzar Faire. The subzones are Azure Bloom, Tower of the Anointed, Forest Cabins, Fairground Dump, Sunken Ruins, Cursed Vrykul Ruins, Infested Ruins, Ancient Vrykul Cathedral, Ala'Taclar, Great Temple of the Sleeper, City of Azdalar, Last Burial Ground, Crypt of the Skeptic, Beach Bar, Slime Speedway and Azzar'fon Mountain. Showmen's Alley (10094) is a child of 10081.
- Map **960 "MiniGames"** (dungeon type): area 10016 "Azzar Faire MiniGames" and 10069 Bullet Romper, 10070 Shadow Eye, 10071 Duck Hunt, 10072 Rainbow Race and 10073 Vertical Ascend. The Vertical Ascend scenarios are 10074 Kul Tiran, 10075 Mechagnomic, 10076 Titanic, 10077 Volcanic, 10098 Emerald, 10099 Naga, 10101 Dark Iron, 10102 Zandalari and 10103 Legion Ascent. Wonka Wonka! is area 10112.
- Map **968 "AzzarEvent"** is named "The Abbys" (raid type, instance type 2); its area 10068 is AzzarEvent. This is A.B.Y.S.S.
- Map 907 "AzzarArchipelago" is Fading Island, the unreleased Sargeras' Embrace zone. It is related but is not the Faire.

**Lore context.** Dawnrise is one of three islands in the Azzar Archipelago, along with Fading Island and the goblin "Jewel City of Azzar". The archipelago belonged to the cancelled expansion *Sargeras' Embrace* (YT 855dVfvANa0, X95ox907nLI; WDB pagetext 10505; gossip 1200170).

---

## 2. NPCs

No NPC spawn coordinates, vendor rows or npc_flags were found for these entries (EX has `npc_flags 0` and level 1 for all of them). **Locations below come from quest and gossip text.** Creature ids are from EX `creature`.

| id | Name <subname> | Role / location (evidence) |
|---|---|---|
| 165607 / 165610 / 165611 | Azzar Faire Promotioner / Promoter of the Azzar Faire | In the capitals. Gives the Promotional Ticket (quest 1650200/1650201). |
| 165612 / 165613 | Zell the Flyer / Nathrim the Flyer | Probably flight NPCs at the capital delegations (UNVERIFIED). |
| 165614, 372163 | Azzar Faire Guard | Guards. |
| 165615, 371931 | Azzar Faire Assistant | "next to Showmen's Alley" (quest 1650203 objective). |
| 371902 | Synix | Main entrance. Takes the Promotional Ticket and gives "Goblin Security Screening" and "Faire Points of Interest". |
| 372000 | (scanner credit) | "Scanned" credit for quest 1650202. |
| 371903 | **Gizmo** <Owner of the Azzar Faire> | Big central tent. Gives "Those Who Bring the Dough" (pins), "Our Star Attraction" (A.B.Y.S.S.) and the title quest. Gossip 1200100: "That fence is a meter too far to the left... The faire has to be PERFECT." Gossip 1200122 covers his plan to pave the island. |
| 371962 | **Mega** <Reward Manager> | Official Reward Stand, Big Central Tent. Redeems tickets and the Gizmo's Wonka and Great Magic Ticket tokens. |
| 371926 | Greely Noggenfogger <Azzar Faire Investor> | Central tent. Nephew of Noggenfogger; candies come from the island mushrooms (gossip 1200111, 1200163). |
| 371927 | Aldara Wiltedsong <Azzar Faire Investor> | Wiltedsong liquor maker (gossip 1200113, 1200165). |
| 371928 | **Pipa, Queen of Diamonds** <Azzar Faire Investor> | Presides over the largest goblin bank (gossip 1200115, 1200168). Achievement "Throw Pipa a kiss". |
| 371983 / 371984 | Marco / Leonel <Pipa's Bodyguard> | With Pipa. |
| 371929 | Hobart <Azzar Faire Investor> | Gossip 1200117. |
| 372055-372057 | Retail Investor | Ambient. |
| 371932 | Beach Bar Manager | Beach Bar, "at the far west end of the north beach" (gossip 1200200). |
| 371911 | Xoxis | Beach bar. Gives "Restocking the Alcohol". |
| 371910 | Zanket | Faire tavern. Receives the barrel. |
| 371975 | Barkeep Nazrim | Tavern (UNVERIFIED). Gossip 1200203 mentions "special coffee" as a hangover cure. |
| 372164 / 372165 | Sommelier | Tavern or bar (UNVERIFIED). |
| 371933 / 371948 | Roller Coaster Builder / Roller Coaster Designer | Roller coaster; still "under construction" (gossip 1200109). |
| 372061-372065, 372105 | Roller Coaster Nut-Tightener | On the coaster track. Targets of "A Toast to the Thirsty!". |
| 372175 | Selma | Gives "A Toast to the Thirsty!" (Selma's Refreshing Water). Afraid of heights. |
| 371934 | Nixy | Sarcastic guide (gossip 1200124/1200125, quoted in section 4). |
| 371985 / 371987-371989 / 371992 | Azzar Faire Guide | Directions gossip (1200187, 1200200). |
| 371996-371999 | Azzar Faire Server | Bar staff. |
| 371935 | Faälda Wiltedsong <Stable Master> | Stables (gossip 1200128). |
| 371904 | Kamamaw Mojamba | "next to the troll temple". Gives "The Troll Mushrooms". |
| 371905 | Nohana Erol | Wonka hunter. Gives "Hunting Wonkas" with Nohana's Shotgun (gossip 1200131/1200132). |
| 371906 | Finner Wonka | Wonka breeder. Gives "Saving Wonkas" (gossip 1200134). |
| 99730 | Otto Wonka | Wonka Wonka! organiser and Finner's cousin (gossip 1200246). Redeems the Armored Alliance Wonka and Red Wonka tokens. |
| 371907 | Swipz Undarug | "chief environmental sustainability officer" (trash troll). Gives the Recycling and Pests quests. |
| 371908 | Lyswy | Gives "Good Use for Glass". |
| 371909 | Wixie | Druid in the eastern forest. Gives "Balance on the Island". |
| 372177 | Kilag <Wixie's Pupil> | With Wixie. |
| 371912 | Nats <The Security Chief> | Gives "Clean Up the Moss" and "Eliminate Carnivaruz". "You steal? Whack!" (1200137). |
| 371913 / 371914 | Miki Xipoff / Murfe Xipoff | Kid and drunk father. Give "Without Adult Supervision" and "I Don't Know How I Ended Up Here" (tavern). |
| 372038 | Erky | Child stuck in a web at the Infested Ruins. |
| 371915 | Gobish | Crab skewer stall. Gives "Crab Skewers" (gossip 1200301). |
| 371916 | Labley | Fire juggler. Gives "Magic and Fire Juggling" (Labley's Magic Torch). |
| 372067, 165619/165620 / 372070 | Fire Eater / Fire Juggler | Showmen's Alley ambience. |
| 371917 | Mojojuju <The Fortune Teller> | Troll seer hut. Gives the beer, tarot and bones fortune chain. |
| 372114 | Sayge | Rival fortune teller from the Darkmoon Faire (gossip 1200217; quoted in 1200215). |
| 371946 | "Someone from the Dark Moon Faire" | Spy (gossip 1200175 "I came to spy on the competition"). |
| 371918 / 372176 | Arcane Projection of Amadeus / Amadeus | Rhyming lore-keeper. Gives the island story chain (section 3). |
| 372032 | Skeptic Spirit | Crypt of the Skeptic (UNVERIFIED). |
| 372033, 372123 | Archaeologist | Last Burial Ground mummies (gossip 1200179). |
| 371919 | **Zik** <Vortex INC> | A.B.Y.S.S. co-creator ("Zikk and Mizzle simulation"). Gives "Facing the A.B.Y.S.S.". |
| 371920 | **Mizzle** <Vortex INC> | A.B.Y.S.S. rules (gossip 1200144). Redeems the Goblin Super Sonic Reactor, Unstable A.B.Y.S.S Platform and Animatronic Gizmo tokens. |
| 379164 / 372022 | (credit) | "Complete the game" credits for the A.B.Y.S.S. quests. |
| 371921 | Rikky | Bullet Romper organiser (gossip 1200145). |
| 371922 | Snagg | Shadow Eye organiser (gossip 1200148). |
| 371923 | Brumm | Rainbow Race organiser. Also sells "the real metal" (gossip 1200149, 1200306). Redeems the Flame Toy Train and Black Nitro Junk tokens. |
| 371936 | Takk | Duck Hunt organiser (gossip 1200153, 1200154). Redeems the Mech Faire Nestling and Golden Spectral Duck tokens. |
| 371937 | Belle | Vertical Ascent organiser (gossip 1200155). |
| 371924 | Betty | Snail race. Gives "Bet on Speed" (cancelled attraction: gossip 1200151 "due to issues with time and budget cuts, it was canceled"). |
| 371966 / 371967 | Snail Gambler | Snail race. |
| 371925 | **Nix Winncket** | Raffle Stand. Sells the Azzar Faire Lucky Box and redeems the Crestchroma Chameleon token (gossip 1200160/1200161). |
| 371980 / 371981 / 371982 | Noggenfogger Alchemist / Noggenfogger Dealer | Candy and brew stall. The dealer sells "the real ones. Untreated." (1200303). |
| 371964 / 371965 / 99710 / 99711 / 99715 / 372121 / 372122 | Noggenfogger Mycologist | Hostile "toxicologists" in the Great Temple of the Sleeper (quest 1650206). |
| 371945 / 371974 | Faire Nurse / Faire Priest | With 371972/371973 Injured Visitor. |
| 371947 / 371942 / 371943 / 371944 | Trial of Style Judge / The Most Fashionable <First place> / Fangman <Second place> / Molania <Third place> | A transmog contest stand (UNVERIFIED). |
| 371950-371954, 371959, 371960, 371963, 371968, 371898, 371899 | Blingfizz Stindy, Glinkora, Carl Goodup, Boomie Sparks, **Griftah**, Costumed Entertainer, Locko Locomotion, Zorkle, Danny McBeef, Master Engineer Grak <Chief Supervisor of Earthworks>, Trixy <Destiny Weaver> | Stall-keepers or showmen. Roles are UNVERIFIED; they are probably the "balloons, fireworks, toys, antiques" stalls. |
| 372180 | Bridda | Smuggler. Gives "Clandestine Contacts" (one Alliance and one Horde version). |
| 372128 | Bearmo the Curious | Unknown. |
| 371969-371971 / 372102 | Faire Worker / Tormented Faire Worker | Ambient. Gossip 1200215 is a worker having void nightmares ("don't look down"). |
| 371976-371979, 372047, 372072/372073, 372088/372089, 372048-372051, 372124/372125 | Faire Visitor, Intoxicated or Buzzed Faire Visitor, Enthusiastic Visitor, Beach Lover | Ambient. |
| 372074-372083 | Drunken Reveler | Drop Wiltedsong bottles (quest 1650211). Some are cocooned by spiders (achievement 90092). |
| 372084 / 372085 / 372119 | Skittering Shadowfang (rank 1) / Shadowfang Hatchling / Shadowfang Victim | Infested Ruins spiders. |
| 372010 / 372011 / 372106 | Wild Wonka / Clingy Wonka / Flying Wild Wonka | Wonka critters. |
| 372015 | Moss Elemental | Swamp near the ruined tower. |
| 372037 | Yth'qwa's Misfit Abomination (rank 1) | Withered Tree Crypt boss. |
| 372115 / 99607 / 99612 | Awakened Wrathful Guardian (rank 1, elemental) / Awakened Demented Guardian trigger | The 3 Awakened Guardians (the Mourning one is not in EX). |
| 371784 | Sleeper Mushroom | |
| 99687 / 99688 / 372044-372046 | Corrupted Azzar Swoop / Howler / Toad | Cursed Vrykul Ruins. |
| 161508/372016, 161513/372039, 372040, 372041/372162, 372042, 161575, 161576, 161610 | Azzar Crawler, Craghopper, Howler, Swoop, Toad, Stag, Bee, Doe | Fauna. The crab kill counts toward 90088. |
| 372095-372101, 372104 | Azzar Rat, Roach, Moccasin, Squirrel, Parrot, Spiderling, Raccoon, Snake | Critters (type 8). |
| 372012 / 372013 / 372169 | Cockroach / Rat / Vicious Rat | Fairground Dump. |
| 371785 / 371787 / 371786 / 371788 | Faire Conjuror / Faire Magister | Probably A.B.Y.S.S. or the "Arcane Conjurer" (UNVERIFIED). |
| 99672 / 99673, 99728, 371888 | [PH] Duck, Frog, Golden Spectral Duck | Duck Hunt units. |
| 99677 / 99691 / 99603 / 99605 | Wonka Food / Azzar Faire: Resurrect / Bug Nest / Fireworks | Helper units. |

**More gossip worth reusing** (WDB npccache, ids 1200100-1200465): 1200102/1200205 (central tent built on a troll sacrificial plaza), 1200105/1200212 (outskirts and craft shops), 1200118 ("Welcome to the glorious Azzar Faire!"), 1200123 (monotone greeter), 1200183 (closed attraction pending "legal issues with the island's historical and natural heritage"), 1200309 (an animal-rehoming NPC), 1200121 and 1200170 (the City of Azzar).

**Vendor lists and prices: not found.** Item buy prices in the item template (copper) for likely stall goods:

| Item (id) | Buy price (copper) |
|---|---|
| Mug of the Best Beer in Azzar (558517) | 25000 |
| Revitalizing Coffee (558543) | 20000 |
| Wiltedsong Blue Label (558562) | 22000 |
| Noggenfogger Candy (558789) | 3500 |
| Tender and Sweet Banana (558533) | 400 |
| Azzar Faire Soda (559385) | 50 |
| Azzar Faire Water Bottle (559386) | 125 |
| Azzar Faire Red/Blue/White/Green Fireworks (559387-559390) | 739 each |
| Azzar Faire Fish and Chips (559393) | 925 |
| Mysterious Wonka Egg (559544) | 30000 |
| Throwables (559608-559619) and Wonka Wonka! Grenade (559543) | 35 |

Ticket prices (ExtendedCost) were not captured anywhere I could reach.

---

## 3. Quests

Sources: WDB questcache (union, captured up to 2026-09-04) and EX. There are two copies of most quests: **16502xx (02-39) are one-time** and **1650250-1650276 are the daily (flag 4096) repeats**. The mini-game quests 1650227-1650232 are themselves flagged daily. The table gives rewards as T = Azzar Faire Tickets and R = Rune of Ascension. The daily copies pay the same rewards, except where the table notes otherwise.

| Id (one-time / daily) | Title | Giver → ender | Objective | Reward |
|---|---|---|---|---|
| 1650200, 1650201 | Azzar Faire | Promoter (Promotional Ticket) → Synix | Use the Faire portal and hand the coupon to Synix. Next quest 1650202. | 100T / 800R |
| 1650202 | Goblin Security Screening | Synix | "Open the map and wait for the scanning to be complete." Credit "Scanned" (372000). | 100T / 800R |
| 1650203 | Faire Points of Interest | Synix | Speak with Mega (Big Central Tent), the Roller coaster builder, the Azzar Faire Assistant next to Showmen's Alley and the Manager of the beach bar. | 100T / 800R |
| 1650204 | The Face of the Faire | Synix → Gizmo | Speak with Gizmo in the big central tent. | 100T / 800R |
| 1650205 | Those Who Bring the Dough | Gizmo (4× Azzar Faire Pin 558502) | Pin Greely Noggenfogger, Aldara Wiltedsong, Pipa and Hobart. | 200T / 1600R |
| 1650206 / 1650250 | The Troll Mushrooms | Kamamaw Mojamba (next to the troll temple) | 12 Sleeper's Mushrooms (item 558503) from the Great Temple, which the Noggenfogger toxicologists hold. | 200T / 1600R |
| 1650207 / 1650251 | Hunting Wonkas | Nohana Erol (gives Nohana's Shotgun 558525, spell "Wonka Shot") → Finner Wonka | Shoot 7 Wild Wonkas and take the remains (Shot-Up Wonka Bits 558535) to Finner. | 200T / 1600R |
| 1650208 / 1650252 | Saving Wonkas | Finner Wonka → Nohana Erol | Feed 7 Wild Wonkas with fallen bananas (Tender and Sweet Banana 558533, "Wonka Food: Banana"; GO 2300250 Banana Bunch) and bring 5 bananas to Nohana. | 300T / 2400R |
| 1650209 / 1650253 | Recyclin' at da Fair | Swipz Undarug | 12 Recyclable Scraps (558504) around the faire (GO 2300135 "Trash"). | 100T / 800R (daily 200T / 1600R) |
| 1650210 / 1650254 | Containin' da Pests | Swipz Undarug | Crush 12 Cockroaches (372012) and fumigate 5 dung flies (372054) with poison from the Fumigation Barrels at the **Fairground Dump** (trash thrown off the cliff). | 200T / 1600R |
| 1650211 / 1650255 | Good Use for Glass | Lyswy | Take bottles from Drunken Revelers, smash them and collect 12 Glass Shards (558508). | 200T / 1600R |
| 1650212 / 1650256 | Balance on the Island | Wixie's pupil (Kilag; gives seeds 558523) → Wixie | Kill 7 corrupted animals (372035) and plant 5 healthy seeds (372034) in the **Cursed Vrykul Ruins** ("the east side of the island is dying"). | 300T / 2400R |
| 1650213 / 1650257 | Restocking the Alcohol | Xoxis (beach bar) → Zanket (tavern) | Carry the barrel from the beach bar to the tavern (barrel units 99679-99683). | 200T / 1600R |
| 1650214 / 1650258 | Eliminate Carnivaruz | Nats | Kill the giant carnivorous plant Carnivaruz at the **east exit of the faire** and bring its head (558509). Spells include Carnivaruz's Poison, Paralytic Spray and Toxic Pool. | 500T / 4000R |
| 1650215 / 1650259 | Clean Up the Moss | Nats | Kill 10 Moss Elementals "in swampy area near ruined tower". | 300T / 2400R |
| 1650216 / 1650260 | Without Adult Supervision | Miki Xipoff | Find Erky, stuck in a spider web at the **Infested Ruins**. | 300T / 2400R |
| 1650217 / 1650261 | I Don't Know How I Ended Up Here | Murfe Xipoff (tavern) | Search the beer mugs (GO 2300136/2300146 Beer Mug) for his wedding ring (558514). | 200T / 1600R + 1 Revitalizing Coffee (558543) |
| 1650218 / 1650262 | Crab Skewers | Gobish | 48 crab meat (558515) from coastal crabs. | 200T / 1600R + 1 (daily 5) Crab Skewer (558536) |
| 1650219 / 1650263 | Magic and Fire Juggling | Labley (gives Labley's Magic Torch 558516) | Throw the torch 5 times to different players (credit 372017). | 200T / 1600R |
| 1650220 | A Tipsy Destiny | Mojojuju | Buy a Mug of the Best Beer in Azzar (558517) at the tavern. | 100T / 800R |
| 1650221 | Da Cards Won't Keep Quiet | Mojojuju | Listen to the tarot reading. | 100T / 800R |
| 1650222 | Da Secrets da Bones Hide | Mojojuju | 3 bones (558518-558520): a troll bone at the **Last Burial Ground**, a cursed vrykul bone at the **Withered Tree Crypt** and a contemporary bone in the **carnivorous plant forest**. GO 2300137 Troll Bone, 2300138 Cursed Vrykul Bone. | 200T / 1600R |
| 1650223 | Cryptoarcheology | Amadeus | Explore the Tower of the Anointed, the Crypt of the Skeptic and the Last Burial Ground. | 200T / 1600R |
| 1650224 | The Tablet's Whispers | Amadeus | Find the worn tablet (credit 372030; GO 2300140 Worn Tablet; page 51126) in the **Great Temple of the Sleeper**. | 200T / 1600R |
| 1650225 | Yth'qwa Samples | Amadeus | Collect 6 Yth'qwa samples (558537-558542; GO 2300141, 2300176-2300181) "at the base of the pillars that surround the central tent". | 200T / 1600R |
| 1650237 / 1650264 | The Sleeper's Misfit | Amadeus | Defeat Yth'qwa's Misfit Abomination in the **Withered Tree Crypt** (north, a withered forest with a crypt among an ancient tree's roots). | 500T (daily 500T / 4000R) |
| 1650226 | Our Star Attraction | Gizmo | Complete a battle in A.B.Y.S.S. (credit 379164). | 200T / 1600R |
| 1650265 (daily) | Facing the A.B.Y.S.S. | Zik → Mizzle | Complete a battle in A.B.Y.S.S. (credit 372022). | 200T / 1600R |
| 1650227 / 1650266 | Breaking the Bullet Romper | Rikky | Complete a Bullet Romper game. | 200T / 1600R |
| 1650228 / 1650267 | Shadow Eye | Snagg | Complete a Shadow Eye game. | 200T / 1600R |
| 1650229 / 1650268 | Burnt Rubber and Gasoline | Brumm | Complete a Rainbow Race game. | 200T / 1600R |
| 1650230 / 1650269 | Lead Stuffed Ducks | Takk | Complete a Duck Hunt game. | 200T / 1600R |
| 1650231 / 1650270 | Vertical Ascent | Belle | Complete a Vertical Ascent game. | 200T / 1600R |
| 1650232 / 1650273 | Wonka Wonka! | Otto Wonka | Complete a Wonka Wonka! game. | 200T / 1600R |
| 1650233 / 1650271 | Bet on Speed | Betty | Bet on a snail race (credit 372028; "Place a bet", "Snail race finished"). | none listed ("generous pile of tickets" if the snail wins) |
| 1650234 | The Raffle Stand | Gizmo (UNVERIFIED) → Nix Winncket | Buy an Azzar Faire Lucky Box. "The first one is on us! ... we'll refund the cost". | 100T / 800R |
| 1650236 / 1650274 | A Toast to the Thirsty! | Selma (gives Selma's Refreshing Water 558534) | Give 10 water bottles to the nut-tighteners on the roller coaster (372179). | 200T / 1600R |
| 1650238 / 1650275 | Clandestine Contacts (Alliance) | Bridda | Buy listed goods in Stormwind's Trade District: items 14341, 5565, 17032 and 5× 27857. | 200T (daily 200T / 1600R) |
| 1650239 / 1650276 | Clandestine Contacts (Horde) | Bridda | The same in Orgrimmar's Valley of Strength, with 5× 27854. | 200T (daily 200T / 1600R) |
| 1650235, 1650272 | [PH] Juego no principal 3 / [PH] Montaña rusa diaria | none | Roller coaster placeholders, never finished. | none |
| 1650277 | Friend of the Azzar Faire UNUSE | Gizmo | Accept the title "Friend of the Azzar Faire". Unused. | title |

**Story chain**:

- **Arrival (5 quests).** Promoter, then Synix (screening and points of interest), then Gizmo (the investors' pins).
- **Island mystery (Amadeus, the rhyming lore-keeper).** Cryptoarcheology (three troll sites) leads to The Tablet's Whispers (the Great Temple of the Sleeper tablet shows a sacrificial circle under the Faire), then Yth'qwa Samples (soil from the 8 pillar bases, to convince Gizmo), then The Sleeper's Misfit (the crypt abomination).
- **The lore behind it.** Trolls summoned the Old-God-like **Yth'qwa** ("the Sleeper") 15,000+ years ago and were destroyed. A vrykul army threw the creature down onto Azzar'fon mountain; its fossil and corruption remain. The tie-in is achievement 90081 "The Island's Secret", and 90090 "Fossilized Tentacles? - Discover the hidden treasure in Yth'qwa's fossilized corpse".
- **Mojojuju fortune chain.** Beer, then tarot, then bones (achievement 90082).
- The rest are standalone dailies.

---

## 4. Mini-games

### 4.0 General flow

- The tents form an outer ring around the big central tent. From gossip 1200124 (Nixy): "The tents on the outer circle host the games: Bullet Romper, Raibow Race, Vertical Ascent, Duck Hunt, Shadow Eye and Wonka Wonka. Oh, and in the rectangular tent, you'll find Mizzle and Zikk's project, the platform simulation called A.B.Y.S.S."
- Players enter through a portal to map 960 (968 for A.B.Y.S.S.). Entry costs Azzar Faire Coins; leaving means paying again (1200245).
- During play an aura blocks normal spellcasting (257209). A "Ready" aura (257210/257212) works as a ready check.
- Queue speed from the rook video (2026-09-02): Rainbow Race "common", Duck Hunt "common", Shadow Eye "rare", Vertical Ascent "uncommon", Bullet Romper "uncommon-rare", Wonka Wonka! "uncommon", and A.B.Y.S.S. (Vortex) "Extremely rare". This implies matchmaking queues with a minimum player count. **Exact player counts: not found.**
- **Difficulty modes.** From the achievement text, **Duck Hunt, Bullet Romper and Shadow Eye have Normal and Hardcore** difficulties. Rainbow Race, Vertical Ascent, Wonka Wonka! and A.B.Y.S.S. have no difficulty split.
- "Faire Friend" (90308, 500T) asks for "your first match in all minigames". "Faire Winner!" (90316) asks for first wins in Rainbow Race, Vertical Ascent, A.B.Y.S.S. and Wonka Wonka!.

### 4.1 Duck Hunt (area 10071; organiser Takk)

- **Rules** (gossip 1200154): "For every duck you kill, you get +1 point. If you manage to take down the golden duck, you get +50 points. If you accidentally hit a bomb, it will explode, and you lose -20 points. Occasionally, frogs will appear and spit at the cannons until they destroy them. You'll need to be careful with them and kill them quickly. And even more careful with the bears! Your goal is to try to get the highest score before all the cannons are destroyed. You can play solo or with friends, but keep in mind that the more players, the harder I'll make things. There's no shortage of frogs…"
- **Quest flavour** (1650230): avoid shooting bombs, protect yourself from frogs and bears, "if the golden duck appears, stuff it with lead". The ducks are animatronics.
- **Spells:**
  - 255646 **Cannon Blast**: "Fires a cannon shot specifically designed to take down ducks with precision. Generates 5 Heat." Variants 255655/255656/256189/256190 add siege damage and Heat, so there is a vehicle cannon with a heat (overheat) mechanic.
  - 255638 Quacktastic Shot.
  - 255642 **Repair**: repair cannons (achievement 90123 "Repair the cannons 100 times").
  - 255641/255949 Frog poison.
  - 255647 Score +1, 255648 Score +50, 255653 Score -20.
  - 255643 Golden Duck Spark visual.
- **Kicking frogs: yes.** Achievement **90132 "Footfrog Player - Kick 10 frogs in Duck Hunt"**. A generic "Kick" spell exists (255888 "Strikes the target with a forceful kick, pushing them back"; also 256168/256175). Item 558788 "Pepe": "summon Pepe the Frog ... Kick it!" (spell 255946).
- **Difficulty:** Normal and Hardcore. Hardcore II needs a score above 4,000; Hardcore III needs a score above 4,500.
- **Achievements:**

| Id | Name | Requirement | Reward |
|---|---|---|---|
| 90114 | Ducks and Friends | First Normal win | |
| 90115 | Duck Hunt Adept | 25 Normal wins | |
| 90116 | Duck Hunt Veteran | 50 Normal wins | |
| 90117 | Duck Hunt Expert | 100 Normal wins | Mount Mech Faire Nestling |
| 90118 | That sounded real… | Kill a duck | |
| 90119 | Animatronics? Sure… | 5,000 ducks | |
| 90120 | It feels good, though | 10,000 ducks | |
| 90121 | Didn't know robots could bleed | 25,000 ducks | |
| 90122 | Well, I've had my fun | 50,000 ducks | Aura of the Feathered Mantle |
| 90123 | Maintenance Technician | Repair the cannons 100 times | |
| 90124 | Ticket Plague | 12,000 frogs | |
| 90125 | Hold… Fire! | 500 golden ducks | |
| 90126 | Insane Accuracy | Normal win without hitting any bombs | |
| 90127 | Duck Hunt: Hardcore I | 1 Hardcore win | |
| 90128 | Duck Hunt: Hardcore II | Hardcore win with score above 4,000 | |
| 90129 | Duck Hunt: Hardcore III | Hardcore win with score above 4,500 | Mount Golden Spectral Duck |
| 90130 | Cannon Keeper | Hardcore win without losing a cannon | |
| 90131 | Bear Nightmare | 3,000 bears | |
| 90132 | Footfrog Player | Kick 10 frogs | |
| 90139 | Gold Hunter | 5 Golden Ducks in one game | |
| 90141 | One with the Cannon | Meta | Duckmageddon 5000 |

- **Duck-themed cosmetics:** Hateful, Chestnut, Verdant River, Sea Foam and Sunray Duck flying mounts (558624-558628); Wings of the Hateful, Chestnut, Verdant River, Sea Foam, Sunray, Bronze, Silver, Golden, Bronze Spectral, Silver Spectral and Golden Spectral Duck (559568-559578). **Where these were sold is UNVERIFIED.** Takk redeems the Mech Faire Nestling and Golden Spectral Duck tokens.

### 4.2 Shadow Eye (area 10070; organiser Snagg)

- **Rules** (gossip 1200148): "a cooperative experience ... the objective is to collect the maximum number of Light Crystals before the Void reaches you. You must hold out until the Void's insatiable gaze finally fades away. Under the constant and oppressive watch of the Void, you can never stop running. If the Void's grasp reaches you, only the intervention of your companions can set you free ... it is enough for just one of your number to emerge alive to complete the mission." The lore is dwarven archaeologists gazing into the Void.
- **Quest** (1650228): "Run until time itself fades or your legs give out. The void will lay its traps".
- **Spells:** 256028 **"Jump for your life - The shadows are lurking! Jump forward to escape them."**; 256029 Ride Void Vehicle; Void Hitted Aura; Void Zone/Wave/Cone/Eye visuals; Holy Crystal visual (257213).
- **Difficulty:** Normal and Hardcore. Hardcore is scored by crystal totals of 400, 600 and 800 or more.
- **Achievements:**

| Id | Name | Requirement | Reward |
|---|---|---|---|
| 90284 | Shadow Eye and friends | First win | |
| 90285 | Shadow Eye Adept | 10 Normal wins | |
| 90286 | Shadow Eye Veteran | 25 Normal wins | |
| 90287 | Shadow Eye Expert | 50 Normal wins | Void Back Growth |
| 90288 | Shadow Eye: Hardcore I | Hardcore win with 400+ crystals | |
| 90289 | Shadow Eye: Hardcore II | Hardcore win with 600+ crystals | |
| 90290 | Shadow Eye: Hardcore III | Hardcore win with 800+ crystals | Mount Encapsulated Void Orb |
| 90291 | I Stand My Ground | Win while staying alive | |
| 90292 | Look, Don't Touch | Win without dying | |
| 90293 | Leave No One Behind | Win with all team members alive | |
| 90294 | Don't Get in My Way! | Win without any player dying | Void Corrupting Fragment |
| 90295 | Thank Me Later | Win with 888+ crystals as the only survivor | |
| 90296 | Dodging Void and Light | Win without elimination and without collecting crystals | Mount Darkwell Phoenix |
| 90297 | Helping Hand | Revive a player | |
| 90298 | Savior | Revive 10 players | |
| 90299 | Guardian Angel of the Shadow Eye | Revive 100 players | |
| 90300 | First Sparks | 50 Light Crystals | |
| 90301 | Steady Glow | 500 Light Crystals | |
| 90302 | Hoarding the Light | 5,000 Light Crystals | |
| 90303 | The Deadly Crew and I | Revive 8 players in one match | |
| 90305 | I was just passing by | Revive 3 in under 10 s | |
| 90306 | Crystal Addict | 75 crystals in under 30 s | |
| 90307 | Did you do it on purpose? | Die in the first 10 s | |

### 4.3 Bullet Romper (area 10069; organiser Rikky)

- **What it is:** a shoot-'em-up where the players drive a mech and face an enemy boss. Quest 1650227: "Get in the mech and face the enemy boss while challenging yourself in a war full of stimuli and obstacles." Gossip 1200145: "What a determined look! You're ready to tackle Bullet Romper, aren't you?"
- **Mech abilities:** 255606 **Piercing Flash** ("Fires a beam of pure energy to your target"); 255613 **Light Cannon** ("Unleashes a devastating beam of concentrated light"); 255618 **Golden Flight** ("Activates the Mecha's ability to fly"); mech **energy** (achievement "Deplete all your mech's energy").
- **Pickups:** healing **Light Orbs** and harmful **vile Orbs**.
- **Boss:** a Fel Reaver (spell 255607 "Fel Reaver: Emote", Fel Cannon 255612; the reward mounts are "Fel Reaver Head"). The boss identity is UNVERIFIED.
- **Party play:** Hardcore achievements reference "party members", so it is a group game.
- **Difficulty:** Normal and Hardcore.
- **Achievements:**

| Id | Name | Requirement | Reward |
|---|---|---|---|
| 90102 | Mechas and Friends | First Normal win | |
| 90103 | Bullet Romper Adept | 25 Normal wins | |
| 90104 | Bullet Romper Veteran | 50 Normal wins | |
| 90105 | Bullet Romper Expert | 100 Normal wins | Mount Fel Reaver Head |
| 90106 | Bullet Romper: Hardcore I | 1 Hardcore win | |
| 90107 | Bullet Romper: Hardcore II | 25 Hardcore wins | |
| 90108 | Bullet Romper: Hardcore III | 50 Hardcore wins | Mount Wrathful Fel Reaver Head |
| 90109 | Heavy play | Hardcore win without the Light Cannon | |
| 90110 | Is that a bird? | Golden Flight 200 times | |
| 90111 | Anti-thrifty | Deplete all mech energy in one match | |
| 90112 | Repair the key | Piercing Flash 2,500 times | |
| 90113 | A ton of light | Light Cannon 300 times | |
| 90133 | Let's Keep It Easy | Hardcore win without any player dying | |
| 90134 | No One Brings Out the Big Gun | Hardcore win without the party using the Light Cannon | |
| 90135 | The Good Orb | 150 healing Light Orbs | |
| 90136 | I'm stuffed | Normal win after the party took 30 hits from vile Orbs | |
| 90138 | In Sync with the Mech | Meta | Mount Miniature Legion Ship |

- **Cosmetic:** the Bullet Romper Warframe mount (spells 364104-364108).

### 4.4 Rainbow Race (area 10072; organiser Brumm; "Slime Speedway" subzone on the island)

- **What it is:** a kart race ("Mario Kart"). Quest 1650229: "drift through the rainbow curves". Gossip 1200149: "the projection you'll experience in there is the most realistic in the entire faire ... still goblin technology, and its reliability is, at times... a bit erratic."
- **Items and abilities (spells):**
  - 255702/255703 **Green Rocket**: "Launches a rocket at the target location, knocking down any karts hit".
  - 255705 **Rear Grenade**: "Drops a bomb behind you that explodes after 1 second, creating a shockwave that knocks down nearby karts".
  - 255695/255697 **Oil Trap**: "slick oil puddle ... slows anyone passing over it".
  - 255711/255719 **Sonic Horn**: "shockwave within 12 meters, pushing nearby racers away".
  - 255713 **Lightning Storm**: "on all opponents ahead, shrinking them and reducing their speed".
  - 255698-255700 **Nitro Booster I/II/III** (light, moderate and powerful); 255673 Nitro.
  - Also 255716 Crimson Rocket, 255718 Sapphire Seeker Rocket (homing, with target aura 255721), 255735 "First Player Missile", 255714 Paralyzing Spark, 255715 Obsidian Fury, 255694 Sticky Trap, 255732 Static Bomb.
  - 255722 Acceleration Zone; 255724 **Slipstream** (drafting).
  - Coins: 255708/255709 Summon Coin, with a coin counter (icons 0-10 and "Coin Speed").
  - **Mystery boxes** (255654 "Box race" visual).
- **Achievements:**

| Id | Name | Requirement | Reward |
|---|---|---|---|
| 90142 | Karts and... Friends? | First finish | |
| 90143 | Rainbow Race Adept | 25 finishes | |
| 90144 | Rainbow Race Veteran | 75 finishes | |
| 90145 | Rainbow Race Expert | 150 finishes | Mount Flame Toy Train |
| 90146 | Rainbow Race Electrician | Lightning Storm 3× | |
| 90147 | Rainbow Race Blower | Sonic Horn 10× | |
| 90148 | Eat this! | Rear Grenade 50× | |
| 90149 | Safe Road | Finish without falling | |
| 90150 | Rainbow Race Winner! | 1 first place | |
| 90151 | Rainbow Race: Champion | 5 first places | |
| 90152 | Rainbow Race: True Champion | 25 first places | |
| 90153 | Rainbow Race: Ultimate Champion | 50 first places | Mount Black Nitro Junk |
| 90154 | Greed on the Road | 10,000 coins | |
| 90155 | Curiosity on the Road | 500 mystery boxes | |
| 90156 | Rainbow Race Gatherer | Meta | |
| 90157 | Marksmanship on the Run | Green Rocket 150× | |
| 90158 | Losing Oil | 100 Oil Traps | |
| 90159 | Balance's Consequences | Meta | |
| 90160 | May my aim be true | Hit two players with one Green Rocket | |
| 90161 | It Had to Be You | Draft 3 times in one race | |
| 90163 | And Not a Single Fine | Meta | Fuel Container |

- **Related cosmetics:** Yellow, Blue, Purple, Red, Green and Black Nitro Junk (558601-558606); Classic, Intergalactic, Flame, Sunshine, Bubblegum and Coal Toy Train (558641-558646); Golden, Blue, Violet, Red, Green and Black Tire back items; Race Specialist Mechanic set (558791-558796); Racer Controllers (Marauder, Battle Trak, Air Blade, Havac, Dirt Devil; Flying Toy Ship). Brumm redeems the Flame Toy Train and Black Nitro Junk tokens.

### 4.5 Vertical Ascent (area 10073 "Vertical Ascend"; organiser Belle)

- **What it is:** a jumping and parkour race inside a magic tent where "everything float[s] inside". Players wear "gravity gear". Quest 1650231: "several complex scenarios to traverse; only the most skilled in the art of jumping will be able to overcome them."
- **Checkpoints:** spell 255753 "Return to Checkpoint - instantly teleport to the last reached checkpoint". There is a first-place ranking, so it is a race between players.
- **Scenarios:** EX areas list 9: Kul Tiran, Mechagnomic, Titanic, Volcanic, Emerald, Naga, Dark Iron, Zandalari and Legion Ascent. The achievements use the names Kul'Tiras, Blackrock (= Dark Iron), Mechagnome, Troll (= Zandalari), Volcanic, Burning Legion, Emerald Dream, Naga and Titan.
- **Time-trial targets:**
  - Under 3 minutes: Kul'Tiras and Volcanic.
  - Under 4 minutes: Blackrock, Mechagnome, Troll, Burning Legion, Emerald Dream, Naga and Titan.
- **Achievements:**

| Id | Name | Requirement | Reward |
|---|---|---|---|
| 90164-90172 | Per-scenario "… Ascent" | Complete each scenario | |
| 90173 | Jumps and Friends | First scenario completed | |
| 90174 | Vertical Ascent Adept | 3 scenarios | |
| 90175 | Vertical Ascent Veteran | 6 scenarios | |
| 90176 | Vertical Ascent Expert | 9 scenarios | |
| 90177 | Vertical Ascent Master | Meta | Jumper's Pedestal |
| 90178-90186 | Time Trial | Per scenario, under the time limit | |
| 90187 | Vertical Ascent Speedrunner | All 9 time trials | Chronometric Pressure |
| 90188-90196 | Challenger | Per scenario, without returning to a checkpoint | |
| 90197 | Vertical Ascent Masochist | All 9 without a checkpoint | Checkpoint Aura |
| 90198 | Vertical Ascent Winner! | Any scenario in first place | |
| 90199-90207 | Conqueror | First place per scenario | |
| 90208 | Vertical Ascent Conqueror | First place in all 9 | |
| 90210 | Are you ok? | Meta (50 points) | |

- **Belle's gossip** (1200155): "none offer such a complete workout as my Vertical Ascent ... the quickest way to get a booty like mine."

### 4.6 Wonka Wonka! (area 10112; organiser Otto Wonka)

- **Rules** (quest 1650232): "hop on a wonka mount, explore the tent, and rescue the lost wonkas before time runs out. But watch out for traps! ... Whoever rescues the most, wins!"
- **Spells:**
  - 256057 "Wonkas following - Head to the center of the tent to rescue the wonkas and earn points!": collect wonkas, then bring them to the centre to score.
  - 256027/257449 **Wonka Sprint**.
  - 256056 **Air Blast** ("Push your rivals").
  - 256058 **Hand grenade**: "push them back. It has the chance to make your opponent's wonkas follow you."
  - Yellow, Blue, Purple, Green and Orange Wonka colour auras (256047-256051).
  - Score +1/+5.
- **Hazards:** hydra (the "predator"), lightning bolts (the "environment") and bombs or Bomb-Bots, including "Walking Land Bomb".
- **Wonka eggs:** players open them (achievements 90229-90231).
- **Achievements:**

| Id | Name | Requirement | Reward |
|---|---|---|---|
| 90211 | Wonkas and Wonkas! | First match | |
| 90212 | Wonka Wonka! Adept | 25 matches | |
| 90213 | Wonka Wonka! Veteran | 75 matches | |
| 90214 | Wonka Wonka! Expert | 150 matches | |
| 90215 | Wonka Wonka! Winner! | First win | |
| 90216 | Wonka Wonka!: Champion | 10 wins | |
| 90217 | Wonka Wonka!: True Champion | 25 wins | |
| 90218 | Wonka Wonka!: Ultimate Champion | 50 wins | Mount Armored Horde Wonka |
| 90219 | Predator Avoided | No hydra hit | |
| 90220 | Environment Avoided | No lightning hit | |
| 90221 | Explosion Avoided | No bomb hit | |
| 90222 | The avoidable has been avoided | Meta | Voltage Aura |
| 90223 | Take that! | Hit a player with a Walking Land Bomb using Air Blast | |
| 90224 | Simple and Easy | Score with a single wonka | |
| 90225 | Mama Wonka | Score 10+ wonkas at once | |
| 90226 | Wonka Snack | 300 wonkas scored | |
| 90227 | Wonka Feast | 1,000 wonkas scored | |
| 90228 | Wonka Overload | 10,000 wonkas scored | |
| 90229 | I Told You Half a Dozen! | Open 50 eggs | |
| 90230 | Breaking Eggs | Open 100 eggs | |
| 90231 | Where's My Omelette? | Open 500 eggs | |
| 90232 | Hot Hands | 100 Hand Grenades | |
| 90233-90237 | Yellow, Blue, Purple, Green and Orange Plumage | Win on each colour | |
| 90238 | Multicolor Plumage | Win on every colour | Mount Red Wonka |
| 90239 | Wonka Dominator | Score 50+ in a win | |
| 90240 | Some Got Mad | Steal 500 | |
| 90241 | Lost Several Friends | Steal 2,000 | |
| 90242 | Nobody Talks to Me… | Steal 9,999 | |

  - EX also holds a duplicate record 90323 named "Wonka Wonka!: Ultimate Champion".

### 4.7 A.B.Y.S.S. (map 968 "The Abbys"; Zik and Mizzle, Vortex INC)

- **Rules** (gossip 1200144, Mizzle): "survive at all costs! You start each match with **three lives**. Every time you fall into the abyss, you'll lose one ... At the start of every game, a **random enemy entity** will appear. Each one has its own unique abilities, behaviors, and attack patterns, which evolve as the match progresses ... The floating platforms are also different every game ... they can collapse beneath your feet ... After a while, they'll reappear ... The minigame's environment also changes from match to match ... You'll be playing alongside other players. Lots of them!" Zik's quest text: "Survive against a random entity, on a random map, in a random environment."
- **Player kit (spells):**
  - 255587 **Arcane Push**: "Fires an arcane projectile that pushes the enemy target."
  - 255588 **Arcane Cannonball**: "a powerful arcane projectile with a strong push".
  - 255591 **Mantle of Rejection**: "reflecting arcane projectiles back to their source".
  - 255592 **Escapist's Jump**: "Jumps into the air to the desired position, avoiding the push".
  - **Kick** (achievements 90272-90276 "Kick other players").
  - 255589 **Life**: "Displays your remaining lives ... If it reaches 0, you are eliminated."
  - 255876 "Vortex: PreGame"; platform animation spells; 255593 Energy Bomb Missile.
- **Boss ("entity") variants.** The data does not name them. Spell families in the same id block look like the six known variants. **The mapping below is UNVERIFIED inference:**
  - **Bwonsamdi**: 257481 Bwonsandi Missile, 257514 Bwonsandi Beam, 257486-257489 Ritual of Souls platform auras 1-4, 257492/257493 Death Comes.
  - **Arcane Conjurer**: 257501 Arcane Missile, 257502 Arcane Beam, 257505 Orb beam, 257507 Obliteration, 257508 Falling Star.
  - **Animatronic Gizmo**: 257438 Rocket, 257459/257460 Gatling Missile Barrage, 257470 Incineration Beam, 257471 Energy Ball, 257472 Electrified Zone, 257473 Electric Shock, 257474 Electric Bomb, 257453/257454 Fire and Eye Beam. Also item 559848 Animatronic Gizmo mount.
  - **Sentient Tempest**: 257451 Storm, 257240 Hurricane, Chain, Cone and Nova Lightning, 257423 Lightning Shield.
  - **Celestial Serpent**: 257436/257458 "Algalon" spells, 257440 Black Hole, 257437 Void Beam.
  - **Flickering Naaru**: possibly 257446 Holy transformation (UNVERIFIED).
  - **Unassigned:** 257312 **Orb of Fate** ("Launches an Orb of Fate across the arena. The orb detonates when a player approaches or it reaches the arena edge; its damage decreases the farther it travels. A devouring vortex forms at its impact point."); 257539 **Void Reckoning** ("Sustains a devouring vortex for 12 sec ... pulling players toward its center. The first contact hurls a player high above the arena; a second contact is lethal."); 257399 Umbral Shockwave.
- **Achievements:**

| Id | Name | Requirement | Reward |
|---|---|---|---|
| 90244 | A.B.Y.S.S. and Frieeeee… | First match | |
| 90245 | A.B.Y.S.S. Adept | 25 matches | |
| 90246 | A.B.Y.S.S. Veteran | 50 matches | |
| 90247 | A.B.Y.S.S. Expert | 100 matches | |
| 90248 | A.B.Y.S.S. Winner! | First win | |
| 90249 | A.B.Y.S.S.: Champion | 10 wins | |
| 90250 | A.B.Y.S.S.: True Champion | 25 wins | |
| 90251 | A.B.Y.S.S.: Ultimate Champion | 50 wins | Mount Goblin Super Sonic Reactor |
| 90252-90256 | Arcane Push: Mastery I-V | 1k / 2.5k / 5k / 10k / 20k uses | |
| 90257-90261 | Arcane Cannonball: Mastery I-V | 200 / 500 / 1k / 2.5k / 5k uses | |
| 90262-90266 | Mantle of Rejection: Mastery I-V | 150 / 350 / 750 / 1.5k / 3k uses | |
| 90267-90271 | Escapist's Jump: Mastery I-V | 100 / 500 / 1k / 2k / 3k uses | |
| 90272-90276 | Kick: Mastery I-V | 50 / 100 / 300 / 500 / 1k kicks | |
| 90277-90281 | A.B.Y.S.S. Master I-V | Each mastery tier | V: Mount Unstable A.B.Y.S.S Platform |
| 90282 | I Fear No A.B.Y.S.S. | Win without losing a life | Leyline Aura |

- **Cosmetics:** Simulated Subject Emulator: Amber, Rose, Azure and Viridian (559523-559526, "become a simulated subject of A.B.Y.S.S."); Mantle of Rejection Aura (559535). Mizzle redeems the Goblin Super Sonic Reactor, Unstable Platform and Animatronic Gizmo tokens.

### 4.8 Other attractions

- **Snail race:** Betty, "Bet on Speed". It was cancelled in the lore (1200151) but exists as a quest.
- **Roller coaster:** "still under construction" (1200109). GO 9000008 is "Azzar_Faire_Elevator01". Videos "[Azzar Faire 9 - Rollercoaster]" and "[10 - Rollercoaster view]" (2026-08-31) suggest it was rideable at some point (UNVERIFIED).
- **Fire juggling:** Labley.
- **Fortune telling:** Mojojuju, and Sayge.
- **Gambling:** "[Azzar Faire 11 - Gamble and win mount]" video, which is the Lucky Box raffle (UNVERIFIED).
- **Trial of Style** judge and podium NPCs (UNVERIFIED).

---

## 5. Hidden objects and secrets (no coordinates found)

| Secret | Data | Where (from text) |
|---|---|---|
| **7 Ancient troll tablets** (90069 "Forgotten Tragedy - Find a fragment from each of the seven ancient troll tablets", reward mount **Beloved Raptor of an Ancient King**) | GO 2300305 Ancient Tablet of **Hollowness**, 2300306 of **Ignorance**, 2300308 of **Scars**, 2300309 of **Regret**, 2300310 of **Atonement**. Ids 2300307 and 2300311 are missing, which would make 7 (the other two names are not found). Also "Worn Azzar Tablet" back cosmetic (spells 364056/364057), "Throwable Troll Tablet" toy 559615 and GO 2300140 Worn Tablet (quest 1650224; page 51126). | Troll sites: Tower of the Anointed, Crypt of the Skeptic, Last Burial Ground, Great Temple of the Sleeper, Ala'Taclar, City of Azdalar (UNVERIFIED distribution) |
| **6 Secret Vessels of Gizmo** (90062 "Gizmo Hideouts - Find the 6 Secret Vessels of Gizmo scattered across the island", reward **Magic Faire Stone**, spell 255950) | Probably GO 2300312, 2300313, 2300314 and 2300317 "Vasse" (type 1 button; Spanish *vasija* = vessel), with 2300315/2300316 likely the missing two (UNVERIFIED). | "scattered across the island" |
| **Ancient Troll Chest** (90063) | GO **2300594 Ancient Troll Chest** (type 3 chest); also 2300590 Troll Treasure. | Dawnrise Island |
| **3 Awakened Guardians** (90091 "Forgotten Guardians of Azzar", reward mount **Ancient Spiritwalker**) | Creature 372115 Awakened Wrathful Guardian (rank 1); trigger 99612 Awakened Demented Guardian; the Mourning one is not in EX. Item 558824 **Flickering Essence**: "Burning remnant of a wrathful guardian. Can be used to light ritual braziers and awaken its brethren." GO 2300167 **Brazier of an Ancient King**, 239836 **Bell of an Ancient King**, 2300717/2300718 Incense Brazier. Loot items 558556 Inherited Shield of the Ancient Kings, 558549 Huge Awl, 558550 Shattered Wiltedsong Bottle (UNVERIFIED drops). | Kill Wrathful, take its essence, light braziers to awaken the next guardian (UNVERIFIED order) |
| **Drunken Revelers in cocoons** (90092 "Release 70 Drunken Revelers from the spider cocoons") | Creatures 372074-372083; spell 255794/257428 Spider Web; 99717 "Spider: Trap". | Infested Ruins (Shadowfang spiders) |
| **Yth'qwa fossil** (90090 "Fossilized Tentacles? - Discover the hidden treasure in Yth'qwa's fossilized corpse") | Lore: a vrykul army "smote his ruin upon the mountainside". | Azzar'fon Mountain (UNVERIFIED) |
| **Cursed Vrykul Ruins** (90071 "Reach 20 stacks of the Corruption of the Sleeper") | Spell 255850 Corruption of the Sleeper, "Deals Shadow damage every sec. Moving dissipates the effect." | Cursed Vrykul Ruins |
| **Great Temple mushrooms** (90072 "Get intoxicated 100 times by Fungal Toxic released by the Sleeper's Mushrooms") | GO 2300134/2300280 Sleeper's Mushroom; spells 255941 Mushroomorphosis, 255947 Hypnagogic effect. | Great Temple of the Sleeper |
| **Ruined cathedral** (90329 "The Splendor of the Ruined Cathedral") | Page 60000: "Remains of an ancient Vrykul cathedral, built in honor of the Titans. The folly of the trolls ... ignited the ascent of the brightest angel in Odyn's service ... Even the magic of Helya ... could not eclipse the splendor of the ruined cathedral." | Ancient Vrykul Cathedral |
| **Hidden Stories** (90093 "Discover and witness part of the story") | Page 51127: Tower of the Anointed remains, "at least fifteen thousand years". Video "[Final event 17 - Azzar Faire Heart of Ascension]" (2026-09-05). | UNVERIFIED |
| **Trash** (90079 "Cleanin' da Faire - Collect 500 pieces of trash") | GO 2300135 Trash; item 558504 Recyclable Scraps and 558524 Non-Recyclable Waste. | Around the faire |
| **Small events** | 90064 Beach Chair at the Beach Bar (GO 2300290; toy 558754); 90065 throw Pipa a kiss; 90066 dance with the 3 troll dancers; 90067 get drunk on beer mugs at the bar; 90070 drink Revitalizing Coffee at the Beach Bar (spell 255840 "Counteracts even the most extreme effects of the worst hangover"; GO 3321721 Coffee Machine); 90083/90101 launch all the Faire rockets in your capital (Horde and Alliance versions); 90084 distribute Gizmo's pins; 90085 "Experience all the side effects of the Noggenfogger Candy" (255944 "Eat Me."); 90086 throw Labley's torches 100×; 90087 break 222 Wiltedsong bottles; 90088 kill 400 Azzar Crawlers; 90089 kill 500 Moss Elementals; 90068/90094-90096 honorable kills outside the Faire (the island outside the Faire is a **PvP zone**: "Outside the Faire, Everyone is an Enemy"). | |

---

## 6. Lucky Box, cosmetics and achievement rewards

**Azzar Faire Lucky Box** (item **559842**, artifact quality, "Open the Lucky Box and get a random reward from the Azzar Faire!"). Nix Winncket sells it at the Raffle Stand; the cost was not found. Contents, from gossip 1200160 (no loot table found):

> "upon opening it you will always receive a handful of tickets and some basic Faire items; a small consolation prize ... fortune might just smile upon you with... an extra box inside the box! ... upon opening one of our Lucky Boxes, there is a chance to obtain ANY reward that is available for purchase with tickets at the Azzar Faire ... Gizmo has asked me to exclude from the Lucky Box prize list the exclusive rewards that are only obtained by completing achievements ... the Azzar Faire Lucky Boxes will contain EXCLUSIVE rewards! Mounts, toys, and weapons that you won't be able to buy from any vendor at the faire."

The Lucky Box achievements are 90325-90328: open 1, 100, 500 and 1000 boxes. The last, **Luck Addict**, rewards the **Crestchroma Chameleon** mount (559846; token 559847 is redeemed at Nix Winncket). The Lucky Box exclusives were probably the "… of Azzar Faire" artifact weapon line (558976-558992) and the Azzar Faire Ravager set (559458-559466), but this is UNVERIFIED.

**Ticket and achievement milestones.**

| Achievement | Requirement | Reward |
|---|---|---|
| 90308 Faire Friend | First match in all mini-games | 500 T |
| 90309 Faire Adept | Meta | 1000 T |
| 90310 Faire Veteran | Meta | 1500 T |
| 90311 Faire Expert | Meta | 2000 T |
| 90312 Champion of The Azzar Faire | Meta | 5000 T |
| 90313 True Champion | Meta | 10000 T |
| 90314 Ultimate Champion | Meta | 15000 T |
| 90319 Starting from Scratch | Earn 100 Faire Tickets | |
| 90320 Living the Azzar Dream | Earn 1,000 | |
| 90321 Azzar Upper Class | Earn 10,000 | |
| 90322 Fairionaire | Earn 100,000 | Mount **Great Magic Azzar Faire Ticket** (558653) |
| 90073 Now, Let's Have Fun! | Complete all the quests on the island | Azzar Faire Shield |
| 90078 Wonka Ornithologist | Meta | Mount Gizmo's Wonka |
| 90315/90318 The Apple of Gizmo's Eyes | Meta (two faction versions) | none listed |

**Reward tokens** (legendary, class 10, "Turn in this reward token to X at the Azzar Faire"):

| Token item | NPC |
|---|---|
| 559639 Gizmo's Wonka, 559640 Great Magic Azzar Faire Ticket | Mega |
| 559642 Armored Alliance Wonka, 559643 Red Wonka | Otto Wonka |
| 559644 Flame Toy Train, 559645 Black Nitro Junk | Brumm |
| 559650 Goblin Super Sonic Reactor, 559651 Unstable A.B.Y.S.S Platform, 559849 Animatronic Gizmo | Mizzle |
| 559654 Mech Faire Nestling, 559655 Golden Spectral Duck | Takk |
| 559847 Crestchroma Chameleon | Nix Winncket |

**Faire cosmetics in the 5585xx-5598xx item block** (EX `items`). **Which ones were ticket-vendor stock or Lucky Box loot is UNVERIFIED.**

- **Mounts:**
  - Faire and Wonka lines: Azzar Faire Rocket (558634), Azzar Faire Bear (558651), Gizmo Insignia Hat (558652), Faire Firecracker (559445), Azzar Faire Buzzsaw Ripper (559520), Black/Brown/Green/Pink/Yellow/Mech/White Faire Nestling (559400-559406), Red/Cyan/Purple/Ochre/Green/Yellow Wonka (559546-559551), Armored Alliance/Horde Wonka.
  - Rockets: R.D. 01 / G.L.D. 02 / B.L. 03 / P.R.P. 04 / G.R. 05 X-treme Rocket; Lucky Lunar, Sapphire, Emerald, Cute Pink and Golden Lunar Rocket; Unstable Black/Blue/Green/Purple/Red/Yellow Rocket-Missile.
  - Clouds and frogs: Lightning Charged, Whispering Snow, Golden Rain, Melancholic Rain and Sparkling Cloud; Ebony/Cerulean/Lemon/Verdant/Amber/Crimson Spiteful Frog.
  - Goblin vehicles: Goblin Tricycle, Turbo-Charged Goblin Tricycle, Goblin Racing Pod, Goblin Aerial Propulsors (5 colours), Turbo Goblin Surfboards (4), Candy Copter.
  - Spell-only: Crystal Snails (10 colours, spells 364287-364296) and Jumping Robot Talkin mounts (spells 364223-364225, 364307, 364308).
- **Pets:** Red/Cyan/Purple/Ochre/Green/Yellow Wonka Hatchling; Green/Crimson Pocket Rocket; Mechanical Parrot Chick; Faire Bomby; Devourawonkas Whelp; White/Dark Blue Azzar Crawler; Blue Azzar Parrot Chick.
- **Back items:** Gizmo Gold Coin, Lit Fuse Bomb, Wonka Red/Blue/Purple/Orange/Green/Yellow Banner, Goblin Portable Batteries, Goblin Explosive Artifacts, Back-Mounted Thrusters, Ornamental Bows, Goblin Stowaway Explosive Charge, Mechanical Wings of the Azzar Faire, Holo-Wings (5).
- **Auras:** Elune Tears, Greedy, Aether Flame, Electric Discharge, Thunder Essence, Purified Light, Rainbow, Flickering Blue Flame, Flickering Fire.
- **Toys:** Beach Chair, Picnic, Wonka Rainbow Flag ("Party members can use the flag to transform their mounts into a Winged Wonka for 15 min"), Faire Spotlight, Comfy Wonka Egg, Volatile Reactive Throne, Personal Atmospheric Reconfigurators (6 skyboxes), Horse/Murloc Magic Balloon, Buzzing Red/White Radish, Pepe, Male/Female Goblin Wonkaphile Costume, Wonka Glasses.
- **Throwables:** Reinforced Wonka Egg, Gizmo's Flying Hats, Throwable Faire Ticket, Harmless Triple Bomb, Evil Eye of the Void, Triple Green Rocket, Throwing Rusted Key, Bouncing Iron Starlet, Throwable Troll Tablet, Dancing Sparky, Courtesy Trash Can, Throwable Barrel.
- **Transmog:** Azzar Faire Tabard, Belt, Magnificent/Fantastic Cloak; "… of Azzar Faire" weapons (Pyrofest Axe, Thunderparty Great Axe, Firecracker Bow, Rocket Crossbow, Rifle, Surprise Dagger, Ride Breaker, Party Ender Hammer, Mecha-Scythe, Insignia Buckler, Magnetic Staff, Thermal Blade, Finale Greatsword, Whistling Spike, Festive Wand, Detonator/Blast Gauntlet); Azzar Faire Ravager set (9 pieces); Abyssal … of Yth'qwa set (8 pieces); Incandescent Leadmaw guns, Electro-Fed Swords, Magical Firecracker Launchers, Electrosaws (likely Faire goblin-tech weapons, UNVERIFIED).
- **Achievement-only rewards named in the achievements but not found as items in EX** (under these exact names): Aura of the Feathered Mantle, Duckmageddon 5000, Void Back Growth, Void Corrupting Fragment, Encapsulated Void Orb, Darkwell Phoenix, Fel Reaver Head, Wrathful Fel Reaver Head, Miniature Legion Ship, Fuel Container, Jumper's Pedestal, Chronometric Pressure, Checkpoint Aura, Voltage Aura, Leyline Aura, Beloved Raptor of an Ancient King, Ancient Spiritwalker, Magic Faire Stone (exists as spell 255950).

---

## 7. Coordinates, maps, screenshots

- **Coordinates: none recovered.** EX `creature_spawn` holds no rows for maps 909, 960 or 968. Its custom spawns at guid 10,000,000 and above carry only zone percentages, and none are Faire. The EXM spawn tables do not include these NPCs, and npc-zone-claims has nothing for them either.
- **Relative layout from text:**
  - The big central tent sits on an ancient troll sacrificial plaza, ringed by 8 ruined pillars (Yth'qwa samples at their bases).
  - The mini-game tents are on the outer circle; A.B.Y.S.S. is in a rectangular tent.
  - Showmen's Alley and the outskirts (workers' homes, craft shops, food stalls) are nearby.
  - The Beach Bar is at the far west end of the north beach. The tavern is separate.
  - The Fairground Dump is down a cliff, reached past the fumigation barrels.
  - The carnivorous plant forest and Carnivaruz are at the east exit. The Cursed Vrykul Ruins are on the east side of the island.
  - There is a swamp near a ruined tower (Moss Elementals) and a withered forest with the Withered Tree Crypt to the north.
  - The Great Temple of the Sleeper (troll temple) has Kamamaw Mojamba nearby.
  - The City of Azzar is visible from the coast on a nearby island.
- **Map images:** the EX image set (`https://ascension-public-data.ascension-archive.workers.dev/images/maps/<map>_floor<n>.webp`) holds 63 dungeon floor maps. I did not check whether 909, 960 or 968 are among them.
- **Footage worth watching for layout** (no transcripts):
  - Roman Murashov's numbered tour, 2026-08-30 to 2026-08-31: 1 entry, 2 barrel quest, 3 Wonkas, 4 Azure Bloom, 5 Great Temple, 6 Dump, 7 Cursed Vrykul Ruins, 8 Ancient Vrykul Cathedral, 9-10 Rollercoaster, 11 Gamble and win mount, 12 Carnivaruz, plus "Stormwind, Azzar Faire".
  - rook's "All 7 Azzar Faire games" (73 minutes).
  - The Eldritch 4K per-game videos.

---

## Sources

| URL | Date | What it gave |
|---|---|---|
| https://github.com/hertigservices/ascension-data (README, DOWNLOADS) | repo pushed 2026-11-21 | Preservation datasets index |
| https://github.com/hertigservices/ascension-data/tree/main/supplemental/exiles-db-export (release `exiles-db-export-2026-09-13`, `coa-public-2026-09-13-tables.tar`) | export 2026-09-13 | EX: areas, maps, quests 16502xx, items 5585xx-5598xx, spells, creatures 3719xx-3721xx, gameobjects, currency 392/393 |
| https://github.com/hertigservices/ascension-data/tree/main/supplemental/exiles-db (achievements.jsonl.gz, names.tsv.gz, quests.jsonl.gz) | crawl 2026-08-29 | EXM: every Azzar Faire and mini-game achievement with description and reward; quest 1650201 change history |
| https://github.com/hertigservices/ascension-data/blob/main/datasets/cache.json → release packs `data-cache-9955877296a6883dad8d` (questcache union, season-10-freepick npccache and pagetextcache) | captured 2026-08-30 to 2026-09-04 | WDB: all 69 Faire quests with full text, NPC gossip 1200100-1200465, page texts 51126/51127/60000 |
| https://ascension-db.ascension-archive.workers.dev/ | 2026-11 | Front end of the archive (pointer to the data) |
| https://www.youtube.com/watch?v=KB-QNAhMm7I (rook, "All 7 Azzar Faire games") | 2026-09-02 | List of 7 games with queue-time rarity |
| https://www.youtube.com/watch?v=p_c-tL7vSOE (Noobheal HQ, "HOW TO Enter the Azzar Faire!") | 2026-08-28 | Seasonal realms only, level 10, daily quests give vanity tokens usable across servers |
| https://www.youtube.com/watch?v=W7OUfnABIbM (Redthedeer VODs, "NEW ZONE AZZAR FAIR … July 28th, 2026") | 2026-07-29 | Release date (about 2026-07-28) |
| https://www.youtube.com/watch?v=u1bU9JTAbZs (Kahnell, "Dawnrise Island - Présentation des Minijeux & Astuces") | 2026-07-28 | French guide; "MarioKart, Parkour, Shoot'em Up"; Faire is Ascension's take on the Darkmoon Faire for Season 10 |
| https://www.youtube.com/watch?v=noB7nkIPE7I (Roman Murashov, "Can't enter Azzar Faire before lvl 60... for now!") | recorded 2026-08-01, uploaded 2026-09-16 | Early level-60 gate (UNVERIFIED change to 10) |
| https://www.youtube.com/watch?v=AflX5KDhiGs (Roman Murashov, "Azzar Faire - no portals till update") | recorded 2026-09-02 | Portals disabled at the end |
| Roman Murashov series: Nj2g6VFuKkA, hR2WVL_RehY, gJNXyYvTQlw, jDq0I-zjCFc, N7Cb2274Znw, 0XR9SXU2O-o, 8Y5abruBPIY, wcOGcKlW-ak, ilSaQq5G5fY, QZnX4yU0kPQ, IHS5vMkyOgo, EXeWppQCXDQ, rYcvZRup1Sc, JvgNL3DR2OM, IlAqX1K5Gkw | recorded 2026-08-30 to 2026-09-05, uploaded 2026-09-30 to 2026-10-08 | Titles only (descriptions say "Conquest of Azeroth archives"); sub-area tour list |
| Eldritch 4K Retro Games: Z-BnwOETnok, 5sdSgUZTRaw, z64raWUTHX4, 4WHyIr2jdhU, DDwGB_xzm-s, egckddqCj8k, s7KMP0VOpAA | 2026-09-06 to 2026-09-07 | Footage of Shadow Eye, Duck Hunt, Vertical Ascent, A.B.Y.S.S., Rainbow Race and the Azure Bloom OST, recorded in the Broken Dreams patch on Vol'jin; descriptions are generic |
| https://www.youtube.com/watch?v=9bWgoBAoz3o (rook, "4 Minutes at the Dawnrise Island Beach Bar") | 2026-10-21 | Beach bar played FF7 "Costa del Sol" music in game |
| https://www.youtube.com/watch?v=855dVfvANa0 (rook, "Fading Isle") and https://www.youtube.com/watch?v=X95ox907nLI (Noobheal HQ, "Ascension's Lost Zones: Fading Island") | 2026-09-17 and 2026-09-09 | Azzar Archipelago lore (Dawnrise, Fading Island, City of Azzar) |
| https://www.youtube.com/watch?v=nc6DzxN-T2s (Rotirium), https://www.youtube.com/watch?v=b6_d9bHF128 (Rick Red Rat Games), https://www.youtube.com/watch?v=4eqUSJCANFs (whenlifehandsyoulemons) | 2026-08-28, 2026-09-06, 2026-07-30 | Footage only; the last says the Faire was advertised outside Orgrimmar |
| https://www.youtube.com/watch?v=mDQ9t4hPA9I ("THEY MADE MARIO KART IN WORLD OF WARCRAFT!") | unknown | Now a private video; the search snippet calls it Season 10's Azzar Faire, "JUST released" |
| https://www.indiekings.com/2026/07/project-ascension-season-10-full.html | 2026-07-18 | Season 10 release 2026-07-24, Dawnrise Free Pick and Darkmoon Wildcard |
| https://kami-labs.fr/wp-json/wp/v2/posts?search=dawnrise (posts 2026-08-16, 2026-08-31, 2026-09-01) | 2026-08/09 | Shutdown timing (realms closed 2026-09-04/05) |
| https://www.wowhead.com/classic/news/the-project-ascension-private-server-has-announced-its-shut-down-382675 | about 2026-08 | Returned 403. The search snippet gives a shutdown on September 4 and a commenter praising the "top tier" Faire games |
| https://db.exil.es/achievements?category=2001 | n/a | Azzar Faire achievement category id 2001 (page behind Anubis; data taken from the EXM mirror instead) |
| db.ascension.gg/?zone=10016, ?zone=10081, ?quest=1650004, ?quest=1650129 | search snippets only | Zone ids and names. DNS is dead and there are no Wayback captures |
