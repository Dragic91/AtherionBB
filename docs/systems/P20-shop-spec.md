# P20 — Bronzebeard Shop: in-game, website and launcher (spec)

2026-11-12. Owner request: "create also in website same ingame shop website launcher and ingame same like Ascension before and
even better, improve it and more QoL, item shop fully perfect"; then (owner, same day) "we add also payment of course, for now
only mock till we add real payment options, everything same what Ascension offered before" and "same assets for shop stuff from
Ascension … add more QoL to UI and everything shop page, improve it to perfection to match our vibe and even better".

This file is the **single contract** for three build agents: **core + client** (in-game shop, delivery worker, GM commands,
client patch), **bb-api + website** (wallet, orders, payments, website shop) and **launcher** (shop page, badge, toasts). Each
section says who owns it. Anything not written here is not part of P20.

Marks: **CERTAIN** = read in a file/log/DB at the cited place · **INFERRED** = derived, reason given · **UNKNOWN** = no source.
Client paths are written `Interface\…` (inside the client MPQs); repo paths are relative to `E:\Bronzebeard\repo`; core paths
relative to `core/azerothcore-wotlk-coa`; `z03\…` = `E:\Bronzebeard\work\z03\…` (local extraction, never in git).

Contents: §0 decisions · §1 live evidence · §2 what we already have · §3 asset inventory · §4 rules · §5 currencies ·
§6 catalog · §7 data model · §8 purchase + delivery · §9 payments · §10 in-game protocol · §11 bb-api · §12 GM/admin ·
§13 UI/UX + QoL · §14 security · §15 tests · §16 build rows · §17 owner questions.

---

## 0. Decisions this spec applies

| Id | Decision | Status |
|---|---|---|
| P20-O1 | **Payments are built, against a provider adapter; the only provider now is a MOCK** (no real money, no SDKs, no keys). Real providers are dropped in later by the owner's choice. | **owner-decided 2026-11-12** (OWNER-DECISIONS.md) |
| P20-O2 | **Catalog = everything Ascension offered, as evidenced**, limited to items that exist on our server and are usable on Bronzebeard. | **owner-decided 2026-11-12** |
| P20-O3 | Mock payments can never be live in a public build by accident (§9.5). | owner-decided (part of O1) |
| P20-D1 | No pay-to-win: only cosmetics, convenience, character/guild services, and the in-game currencies live sold for DP (Bazaar Tokens). Power items are not sold for DP (§6.4). | default (owner may override) |
| P20-D2 | Points are also granted by GM/admin and earned by voting/in game, as on live where evidenced (§5.3). | default |
| P20-D3 | One wallet per **account**, server-authoritative; all three shops share it. | default |
| P20-D4 | Client/Ascension art stays private: referenced by client path; web/launcher use it only via the private art pipelines (§3.4). | binding (D-010/D-011/D-032/D-036) |
| P20-D5 | Owned collection items cannot be bought twice; the in-game DP button on an owned item means *deliver* (§10.2). | default |
| P20-D6 | Refund requests within 14 days for unused lines, GM decides (live: discretion within 30 days, packs non-refundable); DP never expire (live: 30 days). | default |

P20 **supersedes** the "No store, donations, shop or vote rewards" line in `docs/systems/WEBSITE.md` §1 and "no store" in
`docs/systems/LAUNCHER.md` §1 for the shop surfaces defined here (build rows P20.12 / P20.16 update those lines). Public
operation stays reserved to the owner (P17.6): nothing here makes the realm, the shop or a payment page public.

---

## 1. What the live Ascension / Bronzebeard store was (evidence)

### 1.1 Currencies

| Fact | Mark | Source |
|---|---|---|
| Three vanity currencies: `Enum.VanityCurrency = { SeasonalPoints = 1, DonationPoints = 2, BazaarTokens = 3 }`. | CERTAIN | `Interface\SharedXML\Enum.lua:1005-1009` (patch-B, 2026-06-24, pre-shutdown = Ascension original) |
| **Donation Points (DP)**: account balance read by the native `GetAscensionDonationPoints()`; bought on the website ("Donation Points can be used to purchase vanity items from Ascension. You can purchase more at: https://ascension.gg/"; click opens `store/payment/paypal`). | CERTAIN | `Interface\AddOns\Ascension_VanityCollection\VanityStore.lua:771, 977-991` |
| DP purchases in game are gated by the server config boolean `CONFIG_WEB_SHOP_ENABLED`. | CERTAIN | VanityStore.lua:695, 1969, 2373, 2386 |
| **Seasonal Points**: an item (`ItemData.SEASONAL_POINTS`, item 97397 "Seasonal Points", "unlock cosmetic rewards in the vanity collection"), counted with `GetItemCount`; seasonal realms only. | CERTAIN (item) / INFERRED (not on Bronzebeard: Bronzebeard was not a seasonal realm) | VanityStore.lua:771, 958; WCR item cache 97397 |
| **Bazaar Tokens**: item 975001 "Bazaar Token", spent at Tiraxis; "obtained from the Auctionhouse with gold, or the webshop with DP". DP→token bundles existed: items 778025/778024/777800/777801/778023/777802/778022/778021/777805 = 25/50/100/321/500/560/1000/2000/2800 tokens. | CERTAIN | WCR item cache (`refs-data/hertigservices__ascension-data/…/warcraft-reborn/itemcache.tsv.gz`), docs/systems/G07.md |
| DP was sold for real money; promotions: "x4 DP" events (Black Friday until 1 Dec, Winterveil), free limited mounts for "any DP donation of $50 or more" / "$100 or more", "Ascension's daily item shop sales", "ALL Bronzebeard Alpha Bundles 25% off". | CERTAIN | archived news 518, 519, 521(title), 523, 484 (scratchpad `arch/*.html`, ascension.gg/en/news/…) |
| DP traded for gold between players (100 DP rose from ~150-200 g to 800-850 g in four days, Oct 2025). | CERTAIN as a report / INFERRED mechanism (via store items sold on the AH) | refs/bronzebeard-live/F01.md |
| DP pack tiers and dollar prices. | see §1.6 | Wayback research |

### 1.2 Where things were sold

| Fact | Mark | Source |
|---|---|---|
| The **web shop** (`ascension.gg/en/shop/<realm>/<id>/<slug>`, older `ascension.gg/store/<realm>/<id>/<slug>/<category>`) had a per-realm path, **including `bronzebeard`**. | CERTAIN | news 505 (`/en/shop/bronzebeard/1133/the-haunted-harvest-watcher-holiday-limited-time-exclusive`), news 484 |
| Web shop header "Ascension Shop — Cosmetics and Convenience!", realm buttons ("Conquest of Azeroth: Alpha", "Bronzebeard: Alpha"), search box, category pills **DEALS · CO… · MOUNTS · PETS · TOYS · APPEARANCES · ASCENSION BUNDLES**, sub-pills **…, SPECIALIZATIONS, HEIRLOOM - LEVELING GEAR, CHARACTER SERVICES, GUILD SERVICES, SCROLLS AND TOMES, … COSMETIC HELMETS**. | CERTAIN (partly cropped) | `Interface\Tutorials\PtA\Appendix_AscensionStore.blp` (patch-A 2026-02-08; a screenshot of the web shop) |
| **In game** there was no separate shop window: the shop was the **Store tab of the Vanity Collection** (`StoreCollectionFrame`, tab `VANITY` of `Collections`): 9 items per page, random featured banner, parchment preview + 3D model preview, search, category/filter dropdown, DP and SP counters, Buy and **Deliver** buttons, help plates. `/shop` opened the web shop in the browser. | CERTAIN | VanityStore.lua (whole file); `AddOns\Ascension_Collections\Collections.lua:70`; `FrameXML\ChatFrame.lua:1617` |
| In-game purchase flow: Buy → `VANITY_PURCHASE` popup ("Do you want to purchase: %s for: %s", Yes/Cancel, Yes disabled without funds) or `VANITY_PURCHASE_MULTI` (Bazaar Tokens **or** Donation Points) → for DP `C_VanityCollection.PurchaseWebShopItem(item)` + "Purchasing Item..." blocker → native events `WEB_SHOP_PURCHASE_SUCCESS` ("Successfully Purchased Item!") / `WEB_SHOP_PURCHASE_ERROR(error)` ("Failed to purchase item."). Tokens/SP → `C_VanityCollection.Purchase(item, currency)`. | CERTAIN | VanityStore.lua:723-757, 2342-2390, 2502-2513; `FrameXML\StaticPopup.lua:1232-1258` |
| Unlock feedback: event `ASCENSION_STORE_COLLECTION_ITEM_LEARNED(itemId)` → "New Vanity Item unlocked" splash with LEVELUP sound; toast style `VanityItem`. | CERTAIN | VanityStore.lua:778-811, 2492; `FrameXML\Notifications\ToastNotificationSystem.lua:365` |
| **Deliver**: owned collection items are delivered to bags on demand (`C_VanityCollection.RequestDelivery`), unless flag `CannotBeDelivered` (0x4). | CERTAIN | VanityStore.lua:716-721, 1980; Enum.lua:928-932 |
| Character services were **items** too: Race Change Potion 200001, Faction Change Potion 910200 ("Includes Race"), Customization Potion 910201, Guild Rename Scroll 98485 (quality 6 = Vanity). | CERTAIN (items) / INFERRED (sold on the web shop: "CHARACTER SERVICES", "GUILD SERVICES" pills) | WCR item cache; `bb_world.item_template` has all four |
| Bronzebeard's own bundles: "Bronzebeard Alpha Founder Bundle (100dp)", "Bronzebeard Alpha Master's Founder Bundle (200dp)" (access to every Bronzebeard test until release); the client's "Bronzebeard: Original 9 Class Realm Bundle" contained 176142 Rikki's Pith Helmet (pet), 196728 Keys to the Explorer's Jungle Hopper (mount), 210732 Lamplighter's Torch (weapon look), 397318 "Original 9 Classes - Bronzebeard Travel Guide" (collectible that granted alpha access). | CERTAIN | news 484; `VanityCollection.dbc` field 42 (descriptions); WCR item cache |
| Book of Ascension 98457 "can be obtained from the Auction House or with DP"; Craftsman's Codex "25 DP" (one guide). | CERTAIN / MED | WCR cache 98457; refs/bronzebeard-live/F03.md |

### 1.3 The catalog the client itself carries

`VanityCollection.dbc` (patch-M, 10,764 rows, 76 fields; field map in `docs/evidence/P9.2-items-mounts-vanity.txt`):

| Fact | Value | Mark |
|---|---|---|
| Field 4 DonationPoints | **0 on every row**: live DP prices were not in the client; the server could stream them (`SMSG_PATCH_VANITY_COLLECTION` row fields 4-41, `AscensionCompat.cpp:5154-5166`) | CERTAIN (data) / INFERRED (live used the stream) |
| Field 5 SeasonalPoints | 194 rows (prices 1,500-16,000) | CERTAIN |
| Field 6 BazaarTokens | 49 rows (35-3,000) | CERTAIN |
| Realm-type flags (fields 7-11 live/seasonal/league/ptr/dev) | 10,729 rows on all five | CERTAIN |
| **Description says the item came from the Webstore** ("Available from/on the Webstore", "… from the <X> Bundle/Warchest") | **1,060 rows**: Armor 283, Convenience 160, Mounts 148, Spells (visuals/effects/incarnations) 140, Weapons 130, Misc (shirts/tabards/backpacks/illusions) 68, Pets 68, Tamed-pet cosmetics 44, Toys 19. 817 direct, 104 bundle-only, 104 "Webstore or Chromie (Tokens of Prestige)", 35 "Webstore or Tiraxis (Bazaar Tokens)". 39 distinct bundle names. | CERTAIN (scratch analysis `p20-spec/webstore-rows.tsv`, `vweb.py`) |
| Every one of those 1,060 items has an `item_template` row on our server. | 1,060/1,060 | CERTAIN (`SELECT COUNT(*) FROM bb_world.item_template WHERE entry IN (…)`, 2026-11-12) |
| Other sources named in descriptions: Tiraxis' Ethereal Bazaar 4,041, Cogsworth 148, Azzar Faire Lucky Box/vendors ~400, seasonal rewards ~250, Chromie 104 … | — | CERTAIN |

The Bronzebeard client cached 10,103 of the 10,764 rows' items (WCR item cache): the whole collection was browsable on
Bronzebeard (INFERRED: cross-realm catalog, per-realm ownership; "vanity sync" from Area-52 was a paid import, G01 live note).

### 1.4 Server side that exists today (CoA fork)

| Piece | Where | Mark |
|---|---|---|
| Account-wide collection `account_vanity_collection(account_id,item_id)` (characters DB) | `modules/mod-ascension/data/sql/db-characters/2026_08_26_00_ascension_collections.sql:22` | CERTAIN |
| Catalog from the client DBC at boot (10,764 entries); per-row prices from world table `coa_client_vanity_collection(ItemID, DonationPointCost, SeasonalPointCost, BazaarTokenCost)` (1 row today) | `AscensionCompat.cpp:589-609, 6213-6233` | CERTAIN |
| `SMSG_VANITY_COLLECTION_INFO 0x06F7` (u32 n, u32 item×n), `SMSG_VANITY_COLLECTION_ADDED 0x06F8` (u32 item) + addon whisper `ASCENSION_STORE_COLLECTION_ITEM_LEARNED\t<item>` | `AscensionCompat.cpp:192-193, 7881-7891, 8612-8650` | CERTAIN |
| `CMSG_CUSTOM_ASCENSION_POINT_SPEND_REQUEST 0x0523` = `{u8 Enum.VanityCurrency, u32 item}` (exactly 5 bytes). **`RequestDelivery` and `PurchaseWebShopItem` send the same bytes `{2,item}`**, `RequestDeliverSeasonalCollectionItem` sends 1, `Purchase` takes the currency from Lua. Today: 3 → buy with Bazaar Tokens, 2 → `DeliverVanityItem`, others ignored. | `AscensionCompat.cpp:8192-8215`; commit `1f8544cdc` message (Extensions.dll addresses 0x103317c0 / 0x103312f0 / 0x100cf8d0 / 0x103311d0); `.agents/docs/systems/ascension-talents.md:142` | CERTAIN |
| Bazaar-token purchase with ownership, offer (realm/class/race masks, `VANITY_FLAG_NOT_OFFERED` 0x8), consumables to bags | `AscensionCompat.cpp:8217-8310` | CERTAIN |
| Client config booleans via `SMSG_COA_CONFIG` (`CoA.ClientBooleanConfigs`) → `C_Config.GetBoolConfig` | `AscensionCoAConfig.cpp:100-160`, `AscensionCompat.cpp:11730-11753` | CERTAIN |
| Generic NPC custom store `CMSG_QUERY_CUSTOM_STORE 0x06B9` / `SMSG_QUERY_CUSTOM_STORE_RESULT 0x06BA` / `CMSG_PURCHASE_CUSTOM_STORE_ITEM 0x06BB` / `SMSG_PURCHASE_CUSTOM_STORE_ITEM_RESULT 0x06BC` / `SMSG_OPEN_CUSTOM_STORE` (client `FrameXML\CustomVendor.lua`, `C_CustomStore.*`) | `AscensionHeirloomWeaponStore.cpp`, `AscensionWildcard.cpp:77-81` | CERTAIN |
| Server→client custom events: an addon **whisper to self** with prefix = event name is re-broadcast by `C_Hook` as that event (`SharedXML\C_Hook.lua:117-123`) | client + `AscensionCompat.cpp:7887-7890` | CERTAIN |
| **Not implemented anywhere**: DP balance packet for `GetAscensionDonationPoints`, `WEB_SHOP_PURCHASE_*` replies, `CONFIG_WEB_SHOP_ENABLED`. The preservation project names `SMSG_CUSTOM_ASCENSION_POINTS_UPDATE` (0x73F in its build's table) — its number in **our** Extensions.dll is UNKNOWN (that table's numbering differs from ours: 0x522 vs our 0x0523, 0x6C4 vs 0x06B9). | `refs-data/hertigservices__Ascension_preservation/docs/protocol/ascension-opcodes.txt:1802` | CERTAIN (absence) / UNKNOWN (opcode) |
| Reusable pattern: GrootCoin external award queue (idempotent `(source, source_ref)`, one transaction with an immutable audit row, delivery by mail, `QueuePollInterval`). Groot coins themselves are CoA-only. | `modules/mod-ethereal-bazaar/src/GrootCoin.h`, `GROOT_COINS.md` | CERTAIN |
| CoA's own Bazaar-token price SQL (`rev_20261023_03_vanity_store_prices.sql`, `rev_20261024_*`) is **post-shutdown CoA "Rexxar realm" pricing, not Ascension evidence**; P20 does not use it. | file headers | CERTAIN |

### 1.5 Community complaints to design against

- "The cash shop sold Blizzard-style transmogs and mounts for real money" (MMO-Champion, refs/bronzebeard-live/G01.md).
- DP inflation against gold (F01 note). Sale-pressure tactics (limited-time mounts behind $50/$100 spends, x4 events).
- Answer in P20: private realm, mock money only (O1); clear origin tag per offer (§6.3, "Ascension custom" vs "Blizzard-origin
  model") so the owner can filter; no power; no FOMO dark patterns (§13.6).

### 1.6 Web shop as archived (Wayback, 2026-11-12)

From mid-2025 `/en/shop` answered logged-out visitors with 307 → `/login`, so every Bronzebeard-era shop capture
(2025-06…2026-08, Next.js) is a redirect: **no item grid, no per-item prices and no pack price list survived**. The older Vue
store (2021…2025-04) loaded items and `price_list` from an API that was never archived. What survived: the site script
`https://api.ascension.gg/assets/build.b94a3cee.js` (loaded by `ascension.gg/store/bronzebeard/convenience`, capture
**20250410010446**; called "Bundle" below), news posts, Fandom pages and archived URL slugs. Local copies (never in git):
`E:\Bronzebeard\assets-private\ascension-store\` (114 rows in `INDEX.tsv`); working files in the session scratchpad
`p20-spec/wayback/`. CDX: `ascension.gg/store*` 116 URLs, `/en/shop/*` 237 (all 307), `/vote*`, `/en/vote*`, `/account*`,
`launcher.ascension.gg/*`, `api…/store*` 0 or timeout.

| Fact | Mark | Source (URL @ capture) |
|---|---|---|
| **1 DP = 1 USD** base ("we have 15 DP for 15$, using 200% will be 15 DP * (200%/100) = 30 DP"); default currency USD; "This currency is acquired by donating to the project." | CERTAIN | Bundle @20250410010446 |
| **Bonus DP by donation size** (`get_bonus_donation_price`): ≥$15 +3, ≥$25 +5, ≥$35 +7, ≥$50 +10, ≥$100 +25, ≥$200 +55, ≥$500 +145; dropdown "X DP (price USD) + N DP Bonus"; Coinbase/Cryptomus "receives a 20% bonus!" (`ceil(bonus×1.2)`). | CERTAIN | Bundle |
| Pack sizes ≈ $15/25/35/50/100/200/500 (the thresholds); the real `price_list` came from the API. | INFERRED | Bundle |
| Multiplier events (discount type 1): banner "LIMITED EVENT: DOUBLED/TRIPLED/QUADRUPLED/INCREASED DP", "Current multiplier: N%". Per-item sales (type 0) on selected realms with start/end and a countdown; admin "Sales Manager"/"Discount Manager". | CERTAIN | Bundle |
| Events: x4 DP (N391 2022-11, N446 2023-12 "once a year", N476 2024-11 + daily discounts on 50 items up to 65 % off + Bazaar tokens 50 % off, N481 2025-01, N518 2025-11, N521 2025-12); Hallow's End 30 % off all appearances + 50 % off Bazaar Token bundles (N514); spend-threshold gift mounts ($50: White Magical Rooster N476, Gingerboard N519; $100: Prized Turkey N518, Candy Copter N521, Aquamarine Dreamer N523); "Exclusive Limited-Time item included for orders of at least $50 — Added directly to your vanity collection". | CERTAIN | ascension.gg/en/news/… @ captures 20250917052951, 20260409143208, 20250824065938, 20251103194932, 20251210144956, 20260107004146, 20260125060743, 20260419104802, 20260312074939; Bundle |
| **Second currency LP/VP** ("Special Currency", account field `vp`, icon `CurrencyVP`, items priced `vp_price`, category `lp-items`): **+10 per account-security task** (verify email, enable 2FA, link Discord, add security question, join newsletter). RP strings ("acquired… through enabling various security features") = same thing (INFERRED). **No vote system found** (`/vote` never archived). | CERTAIN / CERTAIN (absence in archive) | Bundle |
| RDP (Rexxar DP) 1:1 bonus for the CoA store only — N/A on Bronzebeard. | CERTAIN | Bundle |
| Payment methods: PayPal (+ Guest Checkout for cards), `credit-card` page via PayPal (Visa/Mastercard), Paymentwall, Coinbase, Cryptomus, crypto, T-Bank (2026-06); "generally deliver DP… within 3 hours" (PayPal), "up to 24 hours" (crypto); order history with DP BEFORE/AFTER + transaction id. | CERTAIN | Bundle; CDX `/store/payment/paypal|coinbase` 2022-12, `/shop/payment/coinbase|tbank` 2026-06 |
| **Refund policy**: "COINS CANNOT BE EXCHANGED BACK INTO A CURRENCY. PURCHASES OF COINS SETS ARE NOT REFUNDABLE."; coins "VALID FOR 30 CALENDAR DAYS"; refunds within 30 days at management's discretion; bonus/gift/promo items not refundable; processor faults go to the processor; any refund may lead to suspension. Terms: voluntary, over 18. | CERTAIN | Bundle `refund_policy` |
| **Delivery**: by in-game **mail to the character chosen at checkout** ("Your items will be delivered by mail to <char> on <realm>"); pre-order realms → first character created ("SENT TO FIRST CHARACTER CREATED"); then the item sits in the realm's account-wide Vanity Collection; shop items are realm-specific. | CERTAIN | Bundle; Fandom Vanity_Items_Collection @20231226235024, Donation_Items @20230307042014 |
| **Layout (Vue, 2025-01/04)**: login required → realm cards (tilted, art) → realm page: featured banner, "Ascension Shop / Cosmetics and Convenience!", CTA buttons to the CoA/Bronzebeard bundles, breadcrumb, "Search in Store...", left category list (NEW, DEALS first, sub-category separators), centre infinite-scroll card grid (image, "private"/discount stickers, sale countdown, title, type, price with DP/RDP/LP icon, discounted price, **wishlist heart**), right sticky **mini-cart**; item page (gallery/video, description, "This bundle includes:", "Available on Realms", ADD TO CART / CHECKOUT); cart (Products/Realm/Qty/Cost, "Select a character" per realm, Order Summary, "Purchase DP", "Complete Order"); donate page (DP dropdown with bonus, event banner, a tab per payment method). | CERTAIN | Bundle; `store.html` @20250128193641, `store_cart.html` @20250410031420 |
| Categories (Vue URLs): `new`, `sales` (DEALS), `convenience` (default), `mounts`, `pets`, `toys`, `appearances`, `ascension-bundles`, `lp-items`; Next.js `?category=appearances|convenience|lp-items`; sidebar icons featured/hearthstone/item/mount/pet/toy/vanity/special/progressionbag. Fandom 2023: Mounts, Pets, Book of Ascension, Book of Artisans, Appearances (sets, heads, Bazaar Tokens 100-2660, Incarnations), Orbs/Backpacks/Wings, Runes of Retreat, Toys, Conveniences, Consumables, Bundles. | CERTAIN | CDX index; Fandom Donation_Items |
| Bronzebeard shop items (slugs, no prices): 1342 `vanity-collection-sync`, 575 `scroll-of-legacy-bronzebeard-name-reservation`, 1103 `warcraft-reborn-elite-warchest`, 1333 `warcraft-reborn-master-warchest`, 3 `burning-crusade-warchest-fel-enchanted-warchest`, 189 `battle-horn`, 93 `lootbot-3000`, 445 `wondrous-wisdomball-dungeon-quest-giver`, 1198 `golden-gryphon-riders-bundle`, 1251 `fuzzy-friends-bundle`, 1249 `flarendo-the-furious`, 992 `reins-of-the-saprophyte-amalgam`, 1360 `requires-a-level-60-heirloom-venerable-mass-of-mcgowan`, incarnations 158/1087/1128, holiday 1133/1134/1315; Bronzebeard Alpha Founder 1127 **100 DP**, Master's Founder 1174 **200 DP** (sales 25 %/35 %/50 %, N484/N491/N497/N504: "Any bundle now includes a link to invite a friend"). | CERTAIN | CDX `ascension.gg/en/shop/bronzebeard/*` (2025-09…10); news 480-504 |
| Services seen: Character Transfer (user panel; "original character will be deleted"), Character Restore ("It will cost you 10", currency not stated), Customization/Race Change/Faction Change Potions, Vanity Collection Sync, Scroll of Legacy (name reservation), Potion of Experience/Reputation, Tomes of Specialization II-VIII, Riding Tomes, Tradesman's Scroll (max-level profession), Guild Vault Voucher, Ornate Bank Voucher, Recruit-a-Friend, Talent/Ability Purge, Scroll of Unlearning. **No level boost** found. **No gifting** found (wishlist yes). | CERTAIN | Bundle; Fandom 2023 |
| Launcher store: Bazaar tokens from "the Supporter Shop via the website or Launcher under Ascension Bundles". | CERTAIN (one line) | Fandom Ethereal_Bazaar @20231223161843 |

### 1.7 Unknown

- DP pack prices (`price_list`) and every per-item DP price except the Bronzebeard bundles (100/200 DP) and one Codex guide
  (25 DP); service prices (transfer, rename, race/faction, sync).
- The 2025-2026 Next.js shop layout (login-gated, not archived) and any launcher-store capture.
- Whether Bronzebeard sold Seasonal-Point items (not a seasonal realm: default no).
- The opcode of the DP balance packet in our Extensions.dll (needs RE, P20.2).

---

## 2. What we already have (reuse, don't rebuild)

| Area | Reuse | Gap P20 fills |
|---|---|---|
| Core | collection ownership, `DeliverVanityItem`, Bazaar purchase, config push, custom store, `CollectItem`, addon-event channel | wallet, DP purchase path, order delivery worker, refunds, GM commands, balance push |
| Client (patch-ZYBB, Z03) | Ascension's own VanityStore UI + art, toasts, popups | balance source, purchase replies, new **Shop** window (§13.2) |
| bb-api (`server/api`, D-031) | sessions (bearer + cookie/CSRF), rate limiter, audit_log, character services (`POST /v1/account/characters/{guid}/services` sets `at_login`), world DB reads | `/v1/shop/*`, payments, webhooks, admin |
| Website (Astro, P18) | account area, islands (`website/src/islands/*`), toasts, private art (`website/ASSETS.md`) | `/shop/*` pages |
| Launcher (Tauri + ui-v3) | `bb-api-client` crate, DPAPI tokens, Toasts, Drawers, pages | Shop page, badge, notifications |

---

## 3. Asset inventory (shop art)

### 3.1 In the client (owner's own client; patch-A unless noted; dates = MPQ member dates)

| Client path | What | Size | Used by (live) | P20 use |
|---|---|---|---|---|
| `Interface\Store\dp_icon.blp` | DP coin icon | 64×64 | VanityStore cost icons | everywhere DP is shown (in game); web/launcher via private art |
| `Interface\Store\store-main.blp` | Blizzard retail shop sheet: cards, category list, gold borders, corner ribbons (new/hot/discount), receipt parchment, strikethrough, toast; atlas names `store-*` (53) | 1024² | **unused by any Ascension Lua** (atlas only, `SharedXML\AtlasInfo.lua`) | new in-game Shop window (§13.2) |
| `Interface\Store\shop.blp` | shop buttons, purchased check, card dark cover, VAS receipt (`shop-*`, `vas-receipt-*`, 16) | 512×256 | unused | Shop window, services receipt |
| `Interface\Store\ServicesAtlas.blp` | character-services rings, numbers, bonus icons, checkmark (`services-*`, 27) | 1024² | some `services-*` atlases used by gossip UIs | services flow (rename/race/faction) |
| `Interface\Store\boostpopup.blp` | services popup frame (`services-popup-*`, 9) | 512² | unused | service confirm popup |
| `Interface\Store\perksactivities.blp` | Trading-Post style activity bar (`activities-*`, 38) | 2048×1024 | Challenges/Poll UIs | optional: vote/earn progress (§5.3) |
| `Interface\Buttons\128GoldRedButton.blp` (`128-store-main`, `16-store-main`) | red/gold store button | — | unused for a shop | micro-menu "Shop" button |
| `Interface\AddOns\AwAddons\Textures\Collections\StoreCollection.blp` | Store tab background | 1024² | VanityStore | kept |
| `…\Collections\StoreButtonBG{,_Highlight,_Seasonal,_AzzarFaire}.blp`, `StoreCollectionRound{,BG}.blp`, `StorePaperArtwork.blp`, `Store_PreviewMain.blp`, `PreviewItems\*` (39) | item buttons, paper preview, model backgrounds | — | VanityStore | kept |
| `…\Collections\DP_Counter.blp`, `SP_Counter.blp` (2026-06-24) | balance counters | 128×64 | VanityStore | kept (DP), SP hidden |
| `…\Collections\category-icon-*.blp` (24: armor, bag, book, clothes, druid, enchantscroll, featured, food, free, hot, illusions, key, misc, mounts, pets, placeholder, sale, scroll, services, ticket, toys, weapon, wow) | category icons | 64² | VanityStore groups | category icons in all three shops |
| `…\Collections\*-IngameCollection.blp`, `*-AzzarFaire.blp`, `COLLECTIONS_*.blp` (≈430) | per-item artwork | — | VanityStore paper/preview | product art in all three shops |
| `Interface\Tutorials\PtA\Appendix_AscensionStore.blp` | screenshot of the web shop header | 1024×512 | Path to Ascension book | layout reference only |
| `Interface\Icons\*` (item icons, `inv_archaeology_70_demon_orbofinnerchaos` SP, `Spell_Shadow_Teleport` BT, `spell_frostfire_orb`) | icons | — | everywhere | product icons |

Unused retail atlases (`store-card*`, `store-corner-*`, `store-receipt-*`, `shop-*`, `vas-receipt-*`, `services-popup-*`) mean
Ascension shipped Blizzard's shop art but never built an in-game shop window with it: P20 does (§13.2).

### 3.2 Downloaded web assets

`E:\Bronzebeard\assets-private\ascension-store\` (outside git; `INDEX.tsv` = local path, source URL, Wayback timestamp,
sha256, what it shows; 114 rows, ≈ 33 MB):

| Folder / file | What | P20 use |
|---|---|---|
| `web-20250410010446-spa-bundle\currency\CurrencyDP.png`, `CurrencyVP.png` (`CurrencyRDP.png` N/A) | live DP gold coin, LP icon | balance widget, prices (web/launcher, private builds) |
| `…\icon\donate\visa.png`, `mastercard.png`, `icon\donation.svg` | payment marks | **not used** while the provider is mock (no card brands without a real provider) |
| `…\image\shop\card\*-shop.webp` (≈28 realm/event cards: bronzebeard, winterveil, hallows-end, pilgrims-bounty …) | realm/event cards | **reference only**: they contain Blizzard/Hearthstone art (e.g. Magni) — do not reuse |
| `…\image\shop\sidebar\*` | category icons (featured, hearthstone, item, mount, pet, toy, vanity, special, progressionbag) | web/launcher category icons (private builds); public builds use Lucide |
| `…\image\shop\mounts\*` (21), `Big_Center`, `Small_*`, `promotion\promo_base.webp` | mount promo and featured-tile art | featured banner tiles (private builds) |
| `web-20250410010446\css\fb1067ba.css` | full live stylesheet incl. store classes | layout reference only (we restyle in our tokens) |
| `web-20250128193641\store.html`, `web-20250410010446\store_bronzebeard_convenience.html`, `web-20250410031420\store_cart.html`, `web-20221202201306\store_payment_paypal.html` | store page shells | layout reference |
| `web-<cap>-news{446,476,481,491,497,504,505,514,518,519,521,523}\` | news pages, heroes, `winterveil-shop-item-N.webp`, `x4-dp-event.webp`, Hallow's End cosmetics | event/sale banner reference |
| `web-2023…-fandom\Donation_Items.html`, `Ethereal_Bazaar.html`, `Vanity_Items_Collection.html` | Fandom pages | evidence only |

No screenshot of the live store grid exists (login-gated); the in-client `Appendix_AscensionStore.blp` (§3.1) is the only
picture of the shop header.

### 3.3 Our own

Fonts (D-034), Lucide icons (website/launcher), palette tokens `launcher/ui-v3/src/app.css` (D-033b). No invented art.

### 3.4 How each surface may use client/web art (binding)

| Surface | Allowed path | Never |
|---|---|---|
| In game | client paths inside the player's own MPQs; new Lua/XML in `patch-ZYBB.MPQ` (Z03, origin `client`, private feed) | new BLPs copied from the web into an MPQ we publish publicly |
| Launcher | runtime extraction from the player's client (`launcher/tools/client-art.list` / `client-art-pack.list`, D-032) for BLP art; **web-captured** store art only through the signed **launcher-art sub-feed** (D-036, origin `client`, `--public` refuses) | art in the exe/installer or a public feed |
| Website | `E:\Bronzebeard\assets-private\` pack via `npm run art` → gitignored `public/client-art/`, only in `astro dev` and `PRIVATE_ART=1` builds (`website/ASSETS.md`); public builds render neutral surfaces | client/web art in `dist/`, `dist-public/` or git |

Add the shop files to the pack selection lists (`tools/assets/asset-pack.list`, `launcher/tools/client-art.list`) and to
`website/ASSETS.md` § Client art in the same change that first uses them (P20.12/P20.16).

---

## 4. Rules (all agents)

1. **Server-authoritative.** Prices, balances, ownership and eligibility are decided by the server; every UI shows server data.
2. **One purchase path** (§8): every surface creates an order through the same SQL contract; only the worldserver delivers.
3. **Idempotent**: every client request carries an idempotency key; retries never charge twice.
4. **Append-only money**: balances change only through `shop_ledger` rows; the wallet row is a cached sum that a check job
   re-derives (§8.7).
5. **No DBC edits** (CLAUDE.md §3.3): DP prices reach the client by the existing `SMSG_PATCH_VANITY_COLLECTION` stream.
6. **No client files in git** (D-010/D-011/D-032): generators read the DBC at build time; committed SQL holds ids, prices and
   our own text only — never Ascension's description strings.
7. **Bronzebeard only**: offers reference systems that exist on Bronzebeard (no Manastorm, Wildcard, Draft, hero classes,
   seasonal realms; D-020/D-037).
8. SQL only in `data/sql/updates/pending_db_*` (core) and `server/api/migrations` (bb_web).

---

## 5. Currency model

### 5.1 Currencies

| Code | Name (UI) | Kind | Storage | Earned by | Spent on |
|---|---|---|---|---|---|
| `DP` | Donation Points | account wallet | `shop_wallet.dp` (auth DB) | mock/real payment (§9), GM grant, vote conversion (§5.3), refunds | catalog offers priced in DP; Bazaar-token bundles |
| `VP` | Loyalty Points (live "LP", account field `vp`, §1.6) | account wallet | `shop_wallet.vp` | account-security tasks as live (+10 each: verify email, enable 2FA, …; §5.3), voting if enabled, GM grant | `lp-items` offers (cosmetic only), as live |
| `BT` | Bazaar Tokens | **item** 975001 (unchanged) | bags | live sources (Hero's Call, caches, AH) + DP bundles | Tiraxis + VanityStore BT prices (live) |
| `SP` | Seasonal Points | item 97397 | — | **not on Bronzebeard** (hidden in UI) | — |

`DP` is an integer (no fractions). Bonus DP from packs is a separate ledger row (`reason='pack_bonus'`) so refunds can claw
back exactly. Promotional DP (events, GM gifts) is flagged `promo=1` and is spent **after** paid DP (FIFO by class: promo
first is a common anti-refund-abuse rule; we choose *paid first* so refunds can return paid DP as DP — owner can flip it,
§17 Q4).

### 5.2 Point packs (owner-decided: "same as Ascension")

Pack table `shop_pack` (§7), seeded from §1.6: **1 DP per 1 USD**, packs $15/25/35/50/100/200/500 (`evidence` =
`inferred:bonus-thresholds`) with the **certain** live bonus column +3/+5/+7/+10/+25/+55/+145 DP (`evidence` =
`live:build.b94a3cee.js@20250410010446`). Free amount (any whole dollar ≥ $5) is allowed as live's dropdown suggests nothing
else (bonus = highest tier reached). Multiplier events ("x4 DP" = 400 %), per-item/category sales with countdown, and
spend-threshold gifts ("limited mount with any order ≥ $50/$100, added to your vanity collection") are `shop_promo` /
`shop_price_rule` rows — all supported like live, **off by default** (owner switch; §13.6). The crypto +20 % bonus is
provider-specific and not seeded (no crypto provider).

### 5.3 Loyalty / vote / earned points (default P20-D2)

- **Live (certain)**: +10 LP per account-security task. Ours: `shop_vp_task(account_id, task ENUM('verify_email','totp',
  'security_question','discord_link','newsletter'), credited_at, PRIMARY KEY(account_id, task))`, credited once by bb-api when
  the task's own flow completes (only tasks our account system has: verify email today; 2FA when it exists; the others stay
  disabled until those features exist — no credit for a box the player merely ticks).
- **Voting was not found on Ascension** (no archived `/vote`); it stays an optional extra, all sites disabled:
  `shop_vote_site(id, name, url_template, cooldown_h, vp_reward, enabled)`; `POST /v1/shop/vote/{site}/start` returns the
  site URL with a one-time nonce; credit happens only on the site's postback (`/v1/shop/vote/callback/{site}`, IP allow-list +
  shared secret) or, for sites without postback, not at all (no honour-system credit). All seeded **disabled**: public
  top-list voting implies public operation (P17.6).
- In-game earning: none by default (live evidence of in-game DP earning: none found). Hook available: GM/event grants.

**CHANGED (api):** (2026-11-12, P20.17) the vote tables live in **bb_web** (bb-api `migrations/0003_vote.sql`), not auth:
`shop_vote_site` adds `verify ENUM(hmac,ip,hmac_ip)`, `secret`, `ip_allow`, `sort`; no site is seeded (staff add them,
always created disabled; enabling needs the credential the verify mode names). The "one-time nonce" is a signed token
`v1.{account}.{site}.{expires}.{nonce}.{mac}` (stored hashed in `shop_vote`, 1 h). Postback = `GET|POST
/v1/shop/vote/callback/{site}?token&ts&sig`, `sig` = hex HMAC-SHA256(secret, "{site}\n{token}\n{ts}"), ±5 min; replay =
200 `{credited:false,duplicate:true}`. Status for the UI: `GET /v1/shop/vote`. Staff: `GET|POST /v1/shop/admin/vote/sites`,
`PATCH /v1/shop/admin/vote/sites/{id}`. Evidence `docs/evidence/P20-vote-report.txt`.

### 5.4 Balance display

Everywhere the same widget: DP (and VP if >0) with the DP coin, a "+" to buy more, and the pending-delivery count.

---

## 6. Catalog

### 6.1 Offer kinds

| `kind` | Delivers | Refs |
|---|---|---|
| `vanity` | collection unlock (`account_vanity_collection`) + optional immediate delivery to bags | VanityCollection item id |
| `item` | item(s) to bags or mail (consumables, service potions, BT bundles) | item id, count |
| `service` | character/guild service applied directly | `rename`, `customize`, `race`, `faction`, `guild_rename`, `vanity_sync`? (§17 Q3) |
| `bundle` | several lines; owned lines are skipped and the price is reduced (§6.5) | child offers |
| `points` | DP/VP pack (payment only) | `shop_pack` |

Services today: bb-api's `POST /v1/account/characters/{guid}/services` sets `at_login` for free (P16.5). With `Shop.Enable = 1`
that endpoint becomes a thin wrapper that creates a `service` order (price from `shop_offer`; price 0 = free, so the owner can
keep them free) — one path, no second free door (OWNER-DECISIONS P20-Q7).

### 6.2 Generator (core agent, P20.4)

`tools/shop/build_catalog.py` (repo; runs in WSL; reads the server DataDir DBC and `bb_world`, writes
`data/sql/updates/pending_db_world/rev_<date>_bb_p20_catalog.sql` in the core):

1. Candidates = VanityCollection rows whose description field 42 matches `/[Ww]eb ?[Ss](tore|hop)/` (1,060 today), plus the
   evidenced non-vanity store items (service potions 200001/910200/910201/98485, BT bundles 777800-777805/778021-778025, Book
   of Ascension 98457, Book of Artisans 134987/750750, Craftsman's Codex, and the §1.6 store items that exist on Bronzebeard:
   Battle Horn, Lootbot 3000, Wondrous Wisdomball, Warcraft Reborn Elite/Master Warchest, Burning Crusade Fel-Enchanted
   Warchest, Golden Gryphon Rider's / Fuzzy Friends bundles, Flarendo the Furious, Reins of the Saprophyte Amalgam, the holiday
   exclusives 1133/1134/1315, Riding Tomes, Tradesman's Scroll, Guild Vault Voucher, Ornate Bank Voucher, Scroll of Unlearning,
   Potion of Experience/Reputation, Tomes of Specialization — ids resolved from `item_template` by exact name, unresolved names
   listed in the review TSV, power class per §6.4), plus the evidenced Bronzebeard bundles (§1.2, §1.6) and every bundle named
   in the descriptions (39) as `bundle` offers whose lines are the rows naming it. Not offered: Vanity Collection Sync, Scroll
   of Legacy, Character Transfer (single realm, OWNER-DECISIONS P20-Q3).
2. Drop: no `item_template`; live realm flag 0; `VANITY_FLAG_NOT_OFFERED`; class mask without any of classes 1-9 (hero
   classes); description or name tied to an N/A-BB system (Manastorm, Wildcard, Draft, Felforged, seasonal realm); items
   withheld by `IsWithheldVanityItem`; `power_class` not allowed (§6.4).
3. Write `shop_offer` rows with **our own** display name (from `item_template.name`) and **no Ascension description text**
   (the UI shows the client's own tooltip/description at runtime).
4. Output a review TSV (`build/shop/catalog-review.tsv`, gitignored) with every dropped row and reason; the owner can move rows
   with `server/conf/shop-overrides.tsv` (id, action include/exclude/price).
5. Idempotent (`REPLACE` by `sku`), deterministic order, `--dry-run` prints counts per category.

**CHANGED (core):** the review TSV is `server/build/shop/catalog-review.tsv` (`server/build/` is the gitignored build tree; a
root `build/` is not ignored). Idempotency is `DELETE` of the generated SKU prefixes (`v-`, `i-`, `svc-`, `b-`) + `INSERT` (the
core's SQL lint wants a DELETE before every INSERT). SKUs: `v-<item>` vanity, `i-<item>` item, `svc-<service>`, `b-<bundle slug>`.
Realm-bound live services (Vanity Collection Sync, Scroll of Legacy, Character Transfer: P20-Q3) and names matching
Warchest / War Cache / Tome of Specialization / Potion of Experience / Riding Tome / Codex are classed `progression` (not for
DP). `origin` = `blizzard-model` when the item's display id exists in the stock 3.3.5 ItemDisplayInfo.dbc (the enUS locale
archives), else `ascension-custom` (INFERRED rule). Prices = `server/conf/shop-prices.tsv` placeholders (no live per-item DP
price survived, §1.7); counts in `docs/evidence/P20-core-report.txt`.

### 6.3 Offer fields that matter to the UI

`origin` (`ascension-custom` | `blizzard-model` | `bronzebeard`): the item's model comes from a Blizzard expansion (display id
present in stock 3.3.5 / a retail-port id range) or is Ascension's own — computed by the generator from `ItemDisplayInfo`
presence in the stock client index (`tools/assets/client_index.py`). Shown as a small tag; filterable; lets the owner act on
the §1.5 complaint (§17 Q2).

### 6.4 Power classes (P20-D1)

| `power_class` | Examples | Sellable for DP |
|---|---|---|
| `cosmetic` | transmog, mounts, pets, toys, illusions, incarnations, tabards | yes |
| `convenience` | Flight Master's Whistle, portable altars/mailbox, Stones of Retreat, Book of Ascension/Artisans, bags-free utility | yes |
| `service` | rename, customize, race/faction change, guild rename | yes |
| `currency` | Bazaar Token bundles | yes (live did it) |
| `progression` | Potion/Aura of Experience, Tomes of Specialization, Craftsman's Codex | **only as live sold them**: BT at Tiraxis (gated as today); not for DP by default (§17 Q1) |
| `power` | stat items, gear with stats, consumables with combat effects | never |

The generator assigns the class from item class/subclass, spell effects (any stat/aura on use → `power` unless whitelisted) and
an explicit table in the generator; unknown → `power` (fail closed).

### 6.5 Bundles: "you already own X"

Bundle price = list price − Σ(owned lines' standalone price × `bundle_owned_discount`, default 1.0), floored at
`bundle_min_price_pct` (default 30 %) of list; the UI lists owned lines struck through. A bundle whose lines are all owned is not
purchasable (gift only).

### 6.6 Prices

`shop_offer.price_dp` = evidenced live price if known (§1.6), else the category default table
(`server/conf/shop-prices.tsv`, owner-editable, committed). `price_vp` optional. Sales: `shop_price_rule` (percent or absolute,
window, scope = offer/category/all), never stacked (best rule wins), shown with strikethrough and an end time.

---

## 7. Data model

Account money lives in the **auth DB** (realm-independent, the worldserver already has a connection); realm content in
**world**/**characters**. Core migrations: `pending_db_auth/rev_<date>_bb_p20_shop.sql`, `pending_db_world/…`,
`pending_db_characters/…`. bb-api gets column-level grants (`server/api/sql/grants.sql.in`), still **no DELETE**.

### 7.1 World DB

```sql
shop_category(id PK, parent_id NULL, slug UNIQUE, name, icon_path, sort, visible)
shop_offer(sku VARCHAR(48) PK, kind ENUM('vanity','item','service','bundle','points'), category_id,
  item_id INT NULL, item_count INT DEFAULT 1, service ENUM(...) NULL, power_class ENUM(...), origin ENUM(...),
  price_dp INT NULL, price_vp INT NULL, price_bt INT NULL,          -- NULL = not sold for that currency
  flags SET('gift_ok','refund_ok','account_unlock','deliver_to_bags','new','featured','limited','hidden'),
  available_from DATETIME NULL, available_to DATETIME NULL, max_per_account INT NULL,
  evidence VARCHAR(255) NOT NULL,                                   -- 'live:news-484' | 'dbc:webstore' | 'default-price' …
  sort INT, updated_at)
shop_bundle_line(bundle_sku, line_sku, PRIMARY KEY(bundle_sku,line_sku))
shop_price_rule(id PK, scope ENUM('offer','category','all'), ref, pct INT NULL, price_dp INT NULL, starts_at, ends_at, label)
shop_pack(id PK, sku UNIQUE, dp INT, bonus_dp INT, price_minor INT, currency CHAR(3), evidence, enabled)
shop_promo(id PK, kind ENUM('multiplier','threshold_gift','bonus'), value, gift_sku NULL, threshold_minor NULL, starts_at, ends_at, enabled)
shop_vote_site(...)                                                  -- §5.3
```
**CHANGED (api):** (2026-11-12, bb-api agent; shape in `server/api/sql/test-shop-schema.sql`) `shop_offer` + `name VARCHAR(96)
NULL` (display name for offers without an item — bundles, services; NULL = `item_template.name`); `shop_promo` + `label
VARCHAR(96) NULL`, `evidence VARCHAR(255) NULL` (banner text and the §1.6 source; `threshold_minor` NULL except for
`threshold_gift`); promo `value`: `multiplier` = percent of the pack's base DP (400 = x4, bonus not multiplied, biggest wins),
`bonus` = flat DP per pack. Time columns are DATETIME/TIMESTAMP in **UTC** (bb-api sessions run with `time_zone = '+00:00'`).
Pricing details are fixed by `tests/shop/vectors.json` (rounding: `pct` floors the discounted price; a bundle's owned-line
reduction starts from its sale price when on sale).

`coa_client_vanity_collection` stays the **Bazaar-token** price source (live Tiraxis prices, G01); `LoadVanityPrices`
(`AscensionCompat.cpp:595`) additionally reads `shop_offer.price_dp` for the DP field of the stream (one value, one place).

### 7.2 Auth DB

```sql
shop_wallet(account_id PK, dp INT UNSIGNED, vp INT UNSIGNED, promo_dp INT UNSIGNED, version BIGINT, updated_at)
shop_ledger(id BIGINT PK AUTO, account_id, currency ENUM('DP','VP'), delta INT, balance_after INT,
  reason ENUM('payment','pack_bonus','promo','vote','gm_grant','purchase','refund','chargeback','gift_sent','gift_received','correction'),
  order_id NULL, payment_id NULL, actor VARCHAR(64), note VARCHAR(255), created_at, INDEX(account_id,id))
shop_order(id CHAR(26) PK /*ULID*/, account_id, idem_key VARCHAR(64), surface ENUM('ingame','web','launcher','gm'),
  realm_id, target_guid NULL, gift_to_account NULL, gift_message VARCHAR(140) NULL,
  state ENUM('created','paid','delivering','delivered','partially_delivered','failed','refund_requested','refunded','cancelled'),
  total_dp, total_vp, created_at, paid_at, delivered_at, UNIQUE(account_id, idem_key))
shop_order_line(order_id, line_no, sku, kind, item_id, count, price_dp, price_vp,
  state ENUM('pending','delivered','skipped_owned','mailed','failed','refunded'), delivered_at, detail, PRIMARY KEY(order_id,line_no))
shop_payment(id CHAR(26) PK, account_id, provider VARCHAR(16), provider_payment_id VARCHAR(128), pack_sku,
  amount_minor, currency, state ENUM('created','pending','succeeded','failed','cancelled','refunded','charged_back'),
  test BOOL, created_at, updated_at, UNIQUE(provider, provider_payment_id))
shop_payment_event(provider, event_id VARCHAR(128), payment_id, type, received_at, payload_sha256, PRIMARY KEY(provider,event_id))
shop_wishlist(account_id, sku, added_at, notify_sale BOOL, PRIMARY KEY(account_id, sku))
shop_notice(id PK, account_id, kind ENUM('delivered','gift','refund','sale','balance'), order_id NULL, sku NULL, created_at, seen_at NULL)
shop_vote(account_id, site_id, nonce, started_at, credited_at NULL, PRIMARY KEY(account_id, site_id, started_at))
shop_audit(id PK, at, actor_account NULL, actor_kind ENUM('player','gm','api','worker','provider'), action, order_id NULL, detail JSON)
```
**CHANGED (api):** `shop_wallet.dp` is a **signed** INT (§8.6 lets only a chargeback take it below zero) and gets `locked TINYINT
NOT NULL DEFAULT 0` (the §8.6 "wallet locked" flag; purchases refused while set). `shop_notice.kind` + `'preview'` ("Preview in
game", §13.3: the worldserver opens the try-on). Bundle orders store **one `shop_order_line` per bundle line** (owned lines
`skipped_owned` at price 0; the bundle price split over the others in proportion to their list prices, remainder on the first)
so per-line refunds return exactly what was paid. Gift orders: `target_guid` = the sender's character shown as "from".
bb-api grants (`server/api/sql/grants-shop.sql.in`, applied by `85-api.sh grant` once these tables exist): INSERT/UPDATE on
the money tables, INSERT-only ledger/audit, read-only catalog except `shop_offer (price_dp, flags)` UPDATE, `shop_price_rule`
INSERT, `shop_promo (enabled, starts_at, ends_at)` UPDATE, and the **one DELETE**: `shop_wishlist` (a player removing their own
wishlist row; not money). bb-api's own helpers live in bb_web (`migrations/0002_shop.sql`: `shop_mock_session`,
`shop_checkout_key` for checkout idempotency, `shop_pref` for the §13.5 #20 monthly limit).

**CHANGED (core):** (2026-11-12, core agent; the real tables: core `data/sql/updates/pending_db_auth/rev_20261120_01_bb_p20_shop.sql`,
`pending_db_world/rev_20261120_01_bb_p20_shop_schema.sql`, `pending_db_characters/rev_20261120_01_bb_p20_shop_delivery.sql`)
the core migrations follow the (api) notes above: signed `shop_wallet.dp`, `locked`, `shop_notice.kind` `'preview'`,
`shop_offer.name VARCHAR(96) NULL`, `shop_promo.label`/`evidence`, nullable `shop_ledger.note` / `shop_order_line.detail`,
`shop_wishlist.notify_sale` default 1. Order/line/notice times are `TIMESTAMP` (stored UTC whatever the session time zone);
catalog windows are `DATETIME` read as UTC. Wallet semantics: `dp` is the whole spendable balance, `promo_dp` the part of it
that is promotional; a purchase spends paid DP first (`promo_dp = LEAST(promo_dp, dp − total)`, P20-Q4). Also added
`shop_vp_task` (§5.3, it had no table). The schema migration seeds the 18 categories; `tools/shop/build_catalog.py` writes
the catalog **and** the 7 packs / 4 promos (all promos disabled) from `server/conf/shop-packs.tsv` / `shop-promos.tsv` into
`rev_20261120_02_bb_p20_catalog.sql`. `ON UPDATE CURRENT_TIMESTAMP` is dropped from `updated_at` (the core SQL lint refuses
it): writers set `updated_at` themselves if they need it. Pricing = `src/server/coa/BronzebeardShopPricing.h`, unit-tested
against a copy of `tests/shop/vectors.json` (sale + bundle cases; core `src/test/server/coa/data/bronzebeard-shop-vectors.json`,
sha256 355c37f8…; refresh the copy when the vectors change). The core does not credit payments, so the `tierBonus`/`credit`
cases are bb-api's only.

**The core's §8.1 transaction** (one auth-DB transaction, statements that guard themselves, so no round trip between them —
bb-api may implement it its own way but must lock the wallet row **first** too, so the two writers serialize and cannot
deadlock): (1) `INSERT IGNORE shop_wallet`; `UPDATE shop_wallet SET version = version + 1` (row lock); (2) `INSERT IGNORE
shop_order … state 'created'` under `UNIQUE(account_id, idem_key)`; (3) lines `INSERT … SELECT … FROM shop_order WHERE id = <this
attempt>`; (4) `UPDATE shop_order JOIN shop_wallet SET state='paid' WHERE id = <this attempt> AND state='created' AND locked = 0
AND dp >= total_dp AND vp >= total_vp`, then the promo/dp/vp debit and the `purchase` ledger rows only for that paid order;
(5) an unpaid attempt deletes its own order and lines (= rollback). The outcome is read back by `(account_id, idem_key)`.

### 7.3 Characters DB

**CHANGED (core):** `account_vanity_collection` (unlocks) and the normal mail tables, **plus** `shop_delivery_receipt(order_id,
line_no, account_id, outcome ENUM('unlocked','bags','mailed','service','skipped_owned'), item_id, target_guid, mail_id, item_guid,
delivered_at, PRIMARY KEY(order_id, line_no))`. Reason: orders live in the auth DB and deliveries in the characters DB, which
cannot share a transaction; the receipt is written in the same characters-DB transaction as the unlock / item / mail /
`at_login` change, and a retried line that already has a receipt is only marked done (§8.2 "idempotent per line").

---

## 8. Purchase and delivery (one path)

### 8.1 Create + pay (any surface)

One SQL transaction (`REPEATABLE READ`), identical in core (C++) and bb-api (Rust); both live behind one documented contract
(`docs/systems/P20-shop-spec.md` §8 is that contract, a shared test vector file `tests/shop/vectors.json` proves both):

1. `INSERT shop_order (…, state='created', idem_key)` — duplicate `(account_id, idem_key)` → return the existing order (no
   second charge).
2. Price every line **from the DB** (`shop_offer` + best `shop_price_rule` + bundle owned-reduction); refuse unknown, hidden,
   out-of-window, `power`, gift-not-allowed, over `max_per_account`, owned-collection lines (P20-D5).
3. `UPDATE shop_wallet SET dp = dp - :total, version = version + 1 WHERE account_id = :a AND dp >= :total` — 0 rows →
   `insufficient_funds`, rollback.
4. `INSERT shop_ledger` (purchase, negative delta, `balance_after`), `UPDATE shop_order SET state='paid'`, lines `pending`,
   `INSERT shop_audit`. Commit.

### 8.2 Deliver (worldserver only)

Live delivered every web order **by in-game mail to the character chosen at checkout**, after which the item lived in the
realm's account-wide Vanity Collection (§1.6), with "within 3 hours" for PayPal DP. Ours: collection unlock at once (account
wide, no mail needed), items to bags when the target is online, mail otherwise; seconds, not hours.

- **In-game order**: delivered in the same world tick after commit (8.1 runs on the async DB thread; delivery runs in the
  callback on the world thread, like GrootCoin's `Update()`).
- **Web/launcher/GM order**: the worldserver's `ShopDeliveryWorker` polls `shop_order WHERE state IN ('paid','delivering')
  AND realm_id = :realm` every `Shop.Delivery.PollSeconds` (default 5) and claims rows with `state='delivering'` +
  `UPDATE … WHERE state='paid'` (no double claim).
- Per line:
  - `vanity`: `INSERT IGNORE account_vanity_collection` + in-memory `OwnedVanityItems` + `SMSG_VANITY_COLLECTION_ADDED` + the
    `ASCENSION_STORE_COLLECTION_ITEM_LEARNED` event if the account has a character online; works offline (account-wide).
    If `deliver_to_bags` and a target character is online with space → also `DeliverVanityItem`.
  - `item`: online target with bag space → `StoreNewItem` (bound like `BuyConsumableVanityItem`); else **mail** to the target
    (or, without a target, to the account's most recently played character) — subject "Bronzebeard Shop", body = order id,
    items attached, COD 0, never expires (`MAIL_CHECK_MASK_RETURNED` off).
  - `service`: offline target → set `at_login` flag (`CHAR_UPD_ADD_AT_LOGIN_FLAG`, same as bb-api today); online target →
    the order stays `delivering` with detail `log out to apply` until the character is offline (worker retries), or the GM
    forces it. `guild_rename`: guild master only, applied by the worldserver (`Guild::SetName`).
  - `bundle`: each line as above; owned lines `skipped_owned`.
- Order state: all lines done → `delivered`; some failed → `partially_delivered` (GM alert); a failing line retries
  `Shop.Delivery.MaxRetries` (default 10) with backoff, then `failed` → automatic refund of that line (§8.6) + notice.
- Every step writes `shop_audit`. Delivery is idempotent per line (state check inside the same transaction as the item/mail
  insert, the GrootCoin way: "nothing visible before the transaction is known to have committed").

### 8.3 Gifts

`gift_to_account` resolved from a **character name** on the realm (never the account name: privacy); refused for own account,
banned/locked accounts, `gift_ok=0`, owned-collection items of the recipient (checked at creation and again at delivery →
then auto-refund to the sender). Recipient notice + in-game mail "A gift from <character>" with the 140-char message (chat
filter applied). Gift lines are not refundable once delivered.

**CHANGED (core):** as delivered by the worldserver: `shop_order.target_guid` of a gift = the sender's character (api note);
the worker delivers to the recipient account's most recently played character: collection lines unlock account-wide plus a
letter "A gift from <sender>" carrying the message; item lines always travel by mail with that subject (never straight into
bags). A collection line the recipient already owns is refunded to the sender. Not yet in the core: the chat filter on the
message and the banned/locked-recipient refusal (bb-api checks these at creation for web/launcher gifts).

### 8.4 Notifications

`shop_notice` rows are created at delivery/refund/gift; the worldserver pushes them in game (§10.4) and marks `seen_at`; web
and launcher read `GET /v1/shop/notices` and the launcher shows a badge (§13.4).

### 8.5 Cancellation

`created`/`paid` orders not yet claimed can be cancelled by the player within 60 s (web/launcher "Undo") → full refund.

### 8.6 Refunds (player request, GM decision)

Live (§1.6): DP purchases "not refundable", refunds within 30 days "at management's discretion", bonus/gift/promo not
refundable, DP "valid for 30 calendar days". Ours keeps the discretion model but is friendlier: DP never expire; DP packs are
refunded only by a GM (money side, §9.4); item lines can be *requested* back as DP:

- Player: `POST /v1/shop/orders/{id}/refund-request` within **14 days** (P20-D6) for lines that are: collection unlock not
  used (no character has equipped/summoned/applied it — tracked by `CoAProgressEvent::VanityDelivered`/use hooks), item still
  in bags/mail unused, service not yet applied. Creates `refund_requested`; GM approves/denies (`.shop refund`, admin page).
- GM refund any time: ledger `refund` (+DP) and removal of what was delivered **if still present** (unlock row removed from
  `account_vanity_collection` + `SMSG_VANITY_COLLECTION_INFO` resent; items destroyed from bags/mail; `at_login` flag cleared).
  If it cannot be removed, the GM chooses refund anyway or deny; recorded in `shop_audit`.
- Payment refund/chargeback (§9.4) reverses the DP credit; if the wallet would go negative, the wallet is **locked**
  (`shop_wallet` row flag → purchases refused) and a GM ticket is opened; the balance is allowed to go negative only through
  `chargeback`.

### 8.7 Integrity job

`bb-api` hourly (and `.shop audit`): Σ ledger = wallet per account; orders stuck in `delivering` > 10 min; payments
`succeeded` without a ledger row; any mismatch → alert line in the API log and the admin page, never an automatic fix.

---

## 9. Payments (P20-O1)

### 9.1 Flow (same as live, provider-independent)

1. Player picks a pack (website or launcher; in game the "+" opens the website's `/shop/points` via `OpenAscensionURL`
   rewritten in our patch to our site — §10.5).
2. `POST /v1/shop/checkout {packSku, idemKey}` → creates `shop_payment(created)` and asks the active provider for a checkout
   session → `{checkoutUrl, paymentId}`.
3. Player completes the provider page; provider calls our **webhook**. The redirect back (`/shop/checkout/return?payment=…`)
   only *shows* status (polls `GET /v1/shop/payments/{id}`); it never credits.
4. Webhook (signature verified, event id de-duplicated in `shop_payment_event`) → `succeeded` → one transaction: ledger
   `payment` (+dp) and `pack_bonus` (+bonus) and promo rows, payment `succeeded`, receipt notice. Idempotent on
   `(provider, provider_payment_id)` and `(provider, event_id)`.
5. Receipt page + `GET /v1/shop/payments` (history: date, pack, amount, DP, state, test flag); email receipt when SMTP exists.

### 9.2 Provider adapter (Rust trait in bb-api, `crates/bb-api/src/shop/provider.rs`)

```rust
trait PaymentProvider: Send + Sync {
    fn id(&self) -> &'static str;                     // "mock", later "stripe", "paypal", …
    fn is_test(&self) -> bool;                        // mock = true; real = false (live keys) / true (sandbox keys)
    async fn create_checkout(&self, p: &CheckoutRequest) -> Result<CheckoutSession>;   // {url, provider_payment_id, expires_at}
    fn verify_webhook(&self, headers: &HeaderMap, body: &[u8]) -> Result<WebhookEvent>; // signature + timestamp tolerance
    async fn refund(&self, provider_payment_id: &str, amount_minor: i64, reason: &str) -> Result<RefundAck>;
    async fn fetch_status(&self, provider_payment_id: &str) -> Result<PaymentStatus>;  // reconciliation
}
enum WebhookEvent { Succeeded{..}, Pending{..}, Failed{..}, Cancelled{..}, Refunded{amount_minor,..}, ChargedBack{..} }
```
Config `[shop.payments] provider = "none" | "mock" | "<id>"`; secrets in `server/api/api.env` only. A new provider = one file
implementing the trait + its webhook route `/v1/shop/payments/webhook/{provider}`; nothing else changes. Prices are in
`shop_pack.price_minor` + ISO currency; the provider never decides the DP amount.

### 9.3 Mock provider (the only one built now)

- `create_checkout` returns `https://<api-origin>/v1/shop/mock/checkout/{session}` — a **bb-api-served** HTML page (no
  website build involvement), red banner "TEST PAYMENT — no real money is charged", pack, price, and buttons **Pay
  (success)**, **Fail**, **Cancel**, **Leave pending**; plus on the receipt: **Refund**, **Chargeback** (admin/dev only).
- Each button makes bb-api send itself a webhook signed with `HMAC-SHA256(BB_SHOP_MOCK_SECRET, ts + "." + body)` through the
  normal verify path (so the real path is what gets tested), event ids random, replay window 5 min.
- `fetch_status`/`refund` work against the mock's own table (`shop_mock_session` in bb_web).
- **CHANGED (api):** signature header `Bb-Mock-Signature: t=<unix>,v1=<hex HMAC>`; body `{"id","type":"payment.succeeded|pending|
  failed|cancelled|refunded|charged_back","providerPaymentId","amountMinor","created"}`. The self-webhook is handed to the same
  handler as `/v1/shop/payments/webhook/mock` in-process (no HTTP loopback); the signature check, replay window and
  event de-dup run unchanged. Key = `BB_SHOP_MOCK_SECRET` (api.env) or, if unset, HMAC(master key, "bb-api/shop-mock/v1").
  The TEST page is reached through the website's `/api` proxy (`{shop.web_url}/api/v1/shop/mock/checkout/{token}`); the URL
  token is single-use for pay/fail/cancel and rotates on an idempotent checkout replay. Receipt actions Refund/Chargeback show
  with `dev.endpoints` or `shop.payments.mock_receipt_actions`. §9.5 config: `[server] environment` (default `production`),
  `[shop.payments] provider = "none"|"mock"`, `mock_ack`; LAN = loopback, RFC 1918, link-local, `*.local|.lan|.test|.internal|
  .home.arpa|localhost`.

### 9.4 Refunds and chargebacks (money side)

Provider `Refunded` (full/partial) → ledger `refund` −(dp × refunded fraction, bonus first) ; `ChargedBack` → ledger
`chargeback` −(dp+bonus), wallet locked (§8.6), audit + admin alert. A player-initiated money refund is a GM action
(`POST /v1/shop/admin/payments/{id}/refund`) that calls `provider.refund` and waits for the webhook.

### 9.5 Mock can never be live by accident (O3)

bb-api refuses to start when `provider = "mock"` and any of: `environment = "production"`, `web.origins` contains a non-LAN
public host, or `shop.payments.mock_ack != "NO-REAL-MONEY"`. Website `PUBLIC_MODE` builds and launcher release builds compile
the shop's payment UI **without** the mock route (build-time flag) and show "Payments are not available" when the API reports
`provider = mock`. Every surface shows the TEST banner on the points page, checkout, receipts and order history while
`provider.is_test()`; every `shop_payment` row stores `test=1`, and test DP is tagged in the ledger (`note='test'`) so the owner
can wipe it before going live (`.shop wipe-test` / admin action, audited).

**CHANGED (launcher):** "launcher release builds" above is read as **public** launcher builds (O3 says "public build"; every
launcher release today is a private-feed build the owner tests with). The launcher has a build-time switch: Cargo feature
`public-build` (shell) + Vite env `VITE_PUBLIC_BUILD=1` (ui-v3). With it, the shell refuses to open a mock checkout URL and the
UI shows "Payments are not available" when `provider = mock`; without it (all private builds) the mock checkout opens in the
system browser, always labelled TEST PAYMENT. The shell opens a checkout URL only when it is https, or the API's own origin.

---

## 10. In-game protocol (core + client agent)

### 10.1 Keep the native path working (VanityStore tab)

| Client call | Bytes | Server behaviour (new) |
|---|---|---|
| `C_VanityCollection.Purchase(item, 3)` | `0x0523 {3,item}` | unchanged: Bazaar tokens |
| `C_VanityCollection.Purchase(item, 1)` / `RequestDeliverSeasonalCollectionItem` | `{1,item}` | refuse with a system message "Seasonal Points are not used on Bronzebeard" |
| `RequestDelivery(item)` / `PurchaseWebShopItem(item)` | `{2,item}` (identical) | **owned → deliver** (existing `DeliverVanityItem`); **not owned → DP purchase** via §8.1 with `idem_key = "ig:<guid>:<item>:<minute>"`, surface `ingame`; reply §10.3 |

DP price shown by `C_VanityCollection.GetDPPrice` = field 4 of the streamed row, which the server fills from `shop_offer`
(UNVERIFIED that the native getter reads the patched field: P20.3 must prove it in game, else the Lua override below supplies
it).

### 10.2 Native gaps closed in our client patch (`patch-ZYBB.MPQ`, Z03 pipeline)

1. **Balance**: preferred = the native packet (`GetAscensionDonationPoints`) once its opcode is found by RE of our
   `Extensions.dll` (P20.2, `refs/re-notes/P20-dp-balance.md`). Fallback (ship either way, harmless if native works): our
   `Interface\AddOns\Bronzebeard_Shop` defines `BBShop.balance` from the `BB_SHOP_BALANCE` event and VanityStore.lua is
   patched to read `BBShop:GetDP()` when the native returns 0 and a server balance is known.
2. **Purchase replies**: VanityStore.lua is patched to `HookEvent("WEB_SHOP_PURCHASE_SUCCESS")` / `"WEB_SHOP_PURCHASE_ERROR"`
   in addition to `RegisterEvent` (C_Hook events from §10.3 reach it; native ones keep working).
3. `CONFIG_WEB_SHOP_ENABLED` is sent `true` by the server through `CoA.ClientBooleanConfigs` when `Shop.Enable = 1`.
4. `OpenAscensionURL("store/payment/paypal")` and `/shop` are rewritten to open **our** website `/shop/points` (configurable
   base URL from the realm config boolean/string push); no Ascension URL remains in shop code paths.
5. The DP tooltip text becomes ours ("Donation Points buy cosmetics and services on Bronzebeard. Get more in the launcher or on
   the website.") + "TEST" while the provider is mock.
6. Every Lua change follows Z03: original from patch-B, our hunk documented, `luac5.1 -p`, staged into the next patch release.

**CHANGED (core):** (1) P20.2 found the native packet: **`SMSG_CUSTOM_ASCENSION_POINTS_UPDATE` = 0x0905 `{u8 initial, u8
currency, u32 value}`** (Extensions.dll handler 0x10364CE0; `refs/re-notes/P20-dp-balance.md`). The core sends `{0, 2, dp}` with
every `BB_SHOP_BALANCE`, which also raises `ASCENSION_CUSTOM_POINTS_DONATION_POINTS_VALUE_CHANGED`; the Lua fallback ships as
planned. `GetDPPrice` reads field 4 of the client's VanityCollection row (proven); that the streamed row replaces it is H5.
(2) `CONFIG_WEB_SHOP_ENABLED` is pushed by the shop's own `RegisterAscensionClientConfig` source (no `CoA.ClientBooleanConfigs`
line needed). (3) Point 4: 3.3.5 cannot open a browser from Lua for a URL that is not Ascension's, so `/shop` opens the new
Shop window and the DP counter / "+" show the website address (`Shop.WebUrl` + `/shop/points`) in a copyable box.
(4) Hunks: `client/patches/p20/vanitystore.py`; the new addon is our own code in git: `client/addons/Bronzebeard_Shop`.

### 10.3 Bronzebeard shop channel (new, for the new Shop window and replies)

Transport both ways = addon messages, which the client already routes (C_Hook) and the server already sends:

- **Server → client**: `CHAT_MSG_WHISPER, LANG_ADDON` to self, text `"<EVENT>\t<payload>"` (exactly like
  `SendVanityCollectionAdded`, `AscensionCompat.cpp:7887-7890`). Payload = compact JSON (≤ 240 bytes per message; longer
  payloads chunked `"<EVENT>\t<seq>/<total>\t<json part>"`).
- **Client → server**: `SendAddonMessage("BBSHOP", "<op>\t<json>", "WHISPER", UnitName("player"))` (the server sees
  `"BBSHOP\t<op>\t<json>"`, ≤ 255 bytes per message, `ChatHandler.cpp:292`; longer requests chunked like the replies); the core
  intercepts it in `PlayerScript::OnPlayerCanUseChat` for `LANG_ADDON` whispers to self and returns `false` so it is never
  delivered — the pattern already used by `AscensionBazaarTokenCapQuestRewards.cpp:199-206`. Rate-limited (10 msgs/s, 100/min
  per session) and size-limited.

| Op (client→server) | Payload | Reply event(s) |
|---|---|---|
| `hello` | `{v:1}` | `BB_SHOP_CONFIG {v,enabled,test,webUrl,currencies,catalogVersion}` + `BB_SHOP_BALANCE {dp,vp,pending}` |
| `catalog` | `{since:<catalogVersion>}` | `BB_SHOP_CATALOG` chunks `{cats:[…], offers:[[sku,kind,item,cat,dp,vp,flags,saleDp,saleEnds]…]}` (cached client-side per `catalogVersion`) |
| `buy` | `{sku, target?, idem}` | `WEB_SHOP_PURCHASE_SUCCESS` / `WEB_SHOP_PURCHASE_ERROR {code,message}` + `BB_SHOP_ORDER {id,state}` + `BB_SHOP_BALANCE` |
| `gift` | `{sku, toName, message, idem}` | same |
| `wishlist` | `{sku, on}` | `BB_SHOP_WISHLIST {skus}` |
| `history` | `{page}` | `BB_SHOP_HISTORY {orders:[…]}` |
| `notices.seen` | `{ids}` | — |

Error codes (all surfaces): `insufficient_funds, owned, not_sold, not_eligible, limit_reached, gift_not_allowed, target_offline_required,
shop_disabled, wallet_locked, rate_limited, internal`.

**CHANGED (core):** payload details as implemented (`src/server/coa/BronzebeardShop.cpp`): `BB_SHOP_CONFIG` adds `gifts`;
`BB_SHOP_BALANCE` = `{dp,vp,locked,pending,test}`; `WEB_SHOP_PURCHASE_SUCCESS` = `{orderId,sku,duplicate}`; `BB_SHOP_HISTORY` =
`{page, orders:[[id,surface,state,totalDp,totalVp,createdUnix,"sku,sku"]…]}` (10 per page); `buy`/`gift` accept `currency:"VP"`.
Idempotency keys stored: `ig:<guid>:<item>:<minute>` for the native DP button, `bb:<idem>` for BBSHOP requests. A `buy`/`gift`
without a valid `sku`/`idem` (`[A-Za-z0-9:_.-]`, ≤ 48) is dropped like malformed JSON. `max_per_account` is not enforced by
the core yet (no offer sets it).

### 10.4 Pushes

On login (after `CMSG_EXTENSION_INITIALIZED`), on every wallet change and on delivery: `BB_SHOP_BALANCE`; unseen
`shop_notice` rows → `BB_SHOP_NOTICE {kind, sku, item, from?, orderId}` → a toast (style `VanityItem` for unlocks, `Item` for
items, a new `ShopNotice` style using `store-toast` for gifts/refunds) and a chat line.

**CHANGED (core, gate 4 fix, bb/fix-gate4):** at login the core sends only the native DP counter (SMSG 0x0905); the
`BB_SHOP_BALANCE` addon whisper is sent when the Bronzebeard_Shop addon says `hello` (it does on PLAYER_ENTERING_WORLD),
after a purchase/wallet change, and with unseen notices. A player with nothing waiting gets no chat packet at login
(the unsolicited whisper reached every character, addon or not, and broke the mulgore-nauchol "hears nothing" checks).

### 10.5 Core config (`server/conf/modules/…` overrides, CLAUDE.md rule 3)

`Shop.Enable` (0) · `Shop.RealmId` · `Shop.Delivery.PollSeconds` (5) · `Shop.Delivery.MaxRetries` (10) ·
`Shop.WebUrl` · `Shop.AllowGifts` (1) · `Shop.SeasonalPoints` (0) · `Shop.TestMode` (mirrors the API provider; shows TEST).

---

## 11. bb-api endpoints (bb-api agent)

Auth: **B** launcher bearer, **W** web cookie + Origin + `X-CSRF-Token` + JSON body (existing rules, README § Security);
**–** public; **A** = staff (account_access gmlevel ≥ 3, plus `shop.admin_accounts` allow-list).

| Method + path | Auth | Purpose |
|---|---|---|
| `GET /v1/shop/config` | – | enabled, test mode, provider id, currencies, catalogVersion, web URLs |
| `GET /v1/shop/catalog?cat=&q=&owned=&sort=&page=&new=&sale=&origin=` | – (B/W add owned/wishlist flags) | offers + categories, `ETag = catalogVersion`, `public, max-age=60` when anonymous |
| `GET /v1/shop/offers/{sku}` | – | detail: lines, price, sale, item tooltip data (from world DB), preview refs |
| `GET /v1/shop/search/suggest?q=` | – | 8 suggestions (name prefix + category), 30/min/IP |
| `GET /v1/shop/wallet` | B/W | `{dp,vp,promoDp,locked,pending}` |
| `GET /v1/shop/ledger?page=` | B/W | wallet history |
| `POST /v1/shop/orders` | B/W | `{lines:[{sku}], target?:{guid}, gift?:{toCharacter,message}, idemKey}` → order |
| `GET /v1/shop/orders?page=` · `GET /v1/shop/orders/{id}` | B/W | history + live delivery state |
| `POST /v1/shop/orders/{id}/cancel` | B/W | §8.5 |
| `POST /v1/shop/orders/{id}/refund-request` | B/W | §8.6 |
| `GET|PUT|DELETE /v1/shop/wishlist[/{sku}]` | B/W | wishlist + `notifySale` |
| `GET /v1/shop/notices` · `POST /v1/shop/notices/seen` | B/W | badge + toasts |
| `GET /v1/shop/packs` | – | point packs (+ test flag) |
| `POST /v1/shop/checkout` · `GET /v1/shop/payments[/{id}]` | B/W | §9.1 |
| `POST /v1/shop/payments/webhook/{provider}` | provider signature | §9.1 step 4 (no session, no CSRF, raw body, 64 KiB) |
| `GET /v1/shop/mock/checkout/{session}` · `POST …/{session}/{action}` | session token in URL (single use) | §9.3, only when provider = mock |
| `POST /v1/shop/vote/{site}/start` · `POST /v1/shop/vote/callback/{site}` | B/W · site secret | §5.3 |
| `GET /v1/shop/admin/*` (orders, payments, wallets, audit, integrity), `POST …/grant`, `…/refund`, `…/orders/{id}/redeliver`, `…/offers/{sku}` (price/visibility), `…/rules`, `…/wipe-test` | A | §12 |

**CHANGED (api):** endpoints added for §13.5 features the table above had no route for: `POST /v1/shop/orders/{id}/resend`
(B/W, re-send = failed lines back to `pending`, 5/day), `GET /v1/shop/gifts` (B/W, gifts received), `PATCH /v1/shop/wallet
{monthlyLimit}` (B/W, self-set limit, refused orders answer `limit_reached`), `POST /v1/shop/offers/{sku}/preview` (B/W, queues the
`preview` notice); admin: `POST …/admin/give`, `POST …/admin/wallets/{account}/lock|unlock`, `POST …/admin/payments/{id}/chargeback`
(mock only), `GET|POST …/admin/rules`, `PATCH …/admin/promos/{id}`. Catalog query also takes `kind`, `giftable`, `wishlist`, `skus`
(cart pricing), `pageSize`, `minDp`/`maxDp`, `cls`. Staff = gmlevel ≥ `shop.admin_min_gmlevel` (3) **or** a name in
`shop.admin_accounts`. `mode = revoke` refunds are refused by bb-api (revoking needs the worldserver's in-memory state: `.shop
refund … revoke`). Error HTTP codes: 409 (insufficient_funds, owned, limit_reached, gift_not_allowed, not_cancellable), 403
(not_eligible, wallet_locked), 404 (not_sold), 503 (shop_disabled, payments_unavailable).

Rate limits (README style): orders 20/h per account, checkout 10/h, refund requests 5/day, wishlist 60/h, catalog/suggest
reads 120/min. All writes audited (`audit_log` event `shop.*` + `shop_audit`). Characters for `target` are validated as the
caller's own and on `REALM_ID`.


**CHANGED (launcher): response shapes.** The table names the routes but not the JSON. The launcher first proposed shapes here
(commit `c89daba`); bb-api was built at the same time (`f9e6aac`) with partly different ones and then added the launcher's
names next to its own (note below). The launcher reads **either** form and maps it in one place,
`launcher/engine-ts/src/facade/shop-normalize.ts` (tested with bb-api's f9e6aac shapes in `engine-ts/test/shop-normalize.test.ts`)
plus `launcher/crates/bb-api-client/src/shop.rs` (query names, notices). What the launcher relies on:

- Offer: `priceDp` = what is paid (or, f9e6aac, `finalPriceDp`), `listPriceDp` = struck list price (or the higher `priceDp`),
  `sale:{label,pct,endsAt}` (or `saleLabel`/`discountPct`/`saleEndsAt`), `flags` array (or the boolean object), `categorySlug`
  / `category` (slug), `icon` = the `Interface\Icons` file name (any case; the launcher extracts it from the player's own client
  at run time, D-032; no image bytes from the API), `owned` / `wishlisted` (null signed out), `purchasable`, `lockedReason`.
  No creation date is needed: the "new items" badge counts `new` offers not seen at the last Shop visit.
- Catalog query sent: `cat` (slug), `q`, `owned=owned|unowned`, `sort=featured|newest|price_asc|price_desc|name|discount`,
  `page`, `new=1`, `sale=1`, `origin`, `minDp`/`maxDp`. Category icon `category-icon-<x>` → the client's
  `Interface\AddOns\AwAddons\Textures\Collections\category-icon-<x>.blp`.
- Detail: `lines` (owned null → not owned), `item` (`bonding`, `requiredLevel`, `description` → tooltip lines), `preview`
  (`kind:"model"` or `inGame:true` → a "Preview in game" button → `POST /v1/shop/offers/{sku}/preview`).
- Notices: `createdAt` or `at`, `seenAt` or `seen`, `name` (the toast text); `notices/seen` is sent as `{ids}` or `{all:true}`
  and a 204 is accepted. Orders: `cancellableUntil` or `canCancel`+`cancelUntil`, `canRequestRefund`, `canResend`
  (→ `POST /orders/{id}/resend`), `gift.from` for received gifts.
- Checkout: bb-api puts the mock page on the **website** origin (`<shop web url>/api/v1/shop/mock/checkout/<token>`), so the
  shell opens a checkout URL that is https, the API's own origin, or plain http on loopback / LAN / tailnet only (the
  `base_url_ok` rule), and never a mock URL in a `public-build` binary.
- Error codes shown as sentences: the §10.3 set (`owned`, `not_sold`, `not_eligible`, `limit_reached`, `gift_not_allowed`,
  `insufficient_funds`, `wallet_locked`, `shop_disabled`, `payments_unavailable`, `rate_limited`), `not_cancellable`,
  `invalid_input` with field `toCharacter` (unknown recipient), plus `login_required`, `api_unreachable`.

**CHANGED (api): what bb-api actually serves** (2026-11-12, after reading the launcher note above; bb-api adds fields freely, so
both clients work). Offer: `priceDp` = what this buyer pays now (sale + bundle reduction applied), `listPriceDp` = struck-through
list price, `sale:{label,pct,endsAt}|null`, `flags` = the raw `shop_offer.flags` array, `traits` = booleans for UIs
(`giftable, refundable, accountUnlock, deliverToBags, new, featured, limited`), `categoryId`, `categorySlug`, `category` (slug),
`categoryName`, `lockedReason` (`owned | bundle_owned | power`, more later), plus `salePriceDp, saleEndsAt, saleLabel, discountPct,
bundlePriceDp, ownedLines, finalPriceDp (= priceDp), lineCount`. Category: `{id, slug, name, icon, parent (slug), parentId, sort,
count}`. Catalog query accepts both `minDp/maxDp` and `min/max`, `owned=owned|unowned|1|0`. Suggest: `{type, kind ("offer" |
"category"), sku?, slug?, name, categoryName?, offerKind?, icon?, quality?}`. Detail: `preview:{kind: "model"|"none", inGame,
displayId}` and the endpoint **exists**: `POST /v1/shop/offers/{sku}/preview` (queues a `preview` notice for the worldserver).
Config: `test` and `testMode`, `currencies:["DP","VP"]`, `currencyNames`, `urls:{shop, points, orders}`. Ledger/notices rows carry
`createdAt` (and `at`); notices `seenAt`; `POST notices/seen` with `{ids}` or empty body (= all) answers `{unseen}`. Order adds
`cancellableUntil` (= `cancelUntil`). **Error codes stay those of §10.3** (`owned`, `not_sold`, `not_eligible`, `limit_reached`,
`gift_not_allowed`, `insufficient_funds`, `wallet_locked`, `shop_disabled`, `payments_unavailable`, `rate_limited`) plus
`not_cancellable` and `invalid_input` (field `toCharacter` for an unknown recipient); the launcher's `already_owned`,
`not_purchasable`, `unknown_character`, `own_account` (→ `gift_not_allowed`), `cancel_window_closed` (→ `not_cancellable`),
`refund_window_closed` (→ `not_eligible`) are not sent — the launcher should map the §10.3 codes.

---

## 12. GM commands and admin (core agent; SEC_ADMINISTRATOR unless noted)

| Command | Effect |
|---|---|
| `.shop status` | config, worker state, queue depth, provider/test flag, last integrity result |
| `.shop balance <account|character>` (GM ≥ 2) | wallet + last 10 ledger rows |
| `.shop grant <account|character> <dp> [vp] <reason…>` | ledger `gm_grant` (+ audit); cap `Shop.GM.MaxGrant` (default 10,000) per command |
| `.shop take <account|character> <dp> <reason…>` | ledger `correction` (negative) |
| `.shop order <id>` / `.shop orders <account> [n]` | order + lines |
| `.shop redeliver <orderId> [line]` | requeue failed lines |
| `.shop refund <orderId> [line] [keep|revoke] <reason…>` | §8.6 |
| `.shop give <character> <sku> <reason…>` | free order (surface `gm`, price 0, audited) |
| `.shop lock|unlock <account>` | wallet lock |
| `.shop reload` | reload catalog/prices/rules without restart, bump `catalogVersion` |
| `.shop audit [account]` | §8.7 check |
| `.shop wipe-test` | remove test-mode DP/payments (asks for `.shop wipe-test confirm`) |

The website/launcher admin pages call the same operations through `/v1/shop/admin/*`.

**CHANGED (core):** as built: `.shop grant` takes DP only (no VP argument yet); `<orderId>` may be `last@<character>` (that
account's newest order) for `order`, `redeliver` and `refund`; `.shop status`, `balance`, `order`, `orders` need GM ≥ 2, the
rest SEC_ADMINISTRATOR; all work from the console. Grant/give/take refuse the GM's own account; take refuses more than the
wallet holds. `.shop wipe-test` re-derives the touched wallets from the remaining ledger. The `.shop` writes go to
`shop_audit` (`wallet.*`, `order.*`, `catalog.reload`, `integrity.audit`); the delivery worker writes `line.*` / `order.*`.

---

## 13. UI/UX for all three shops

### 13.1 Shared design language

Battle.net layout, orange primary actions on charcoal (`launcher/ui-v3/src/app.css` tokens; website follows D-033b/c), fonts
Montserrat/Roboto/Open Sans (D-034), Lucide icons for UI chrome, **real** item art only (client icons, Ascension collection
artwork, 3D previews in game), no stock art, no invented copy, no ornate frames on web/launcher. In game, the Blizzard/Ascension
look of the client is kept. Product card = art, name in item-quality colour, category icon, price (DP coin) with sale
strikethrough + end time, badges (NEW, SALE −x %, OWNED ✓, LIMITED, GIFTABLE, TEST), wishlist heart. Every surface shows the
same balance widget (§5.4) and the same state labels.

### 13.2 In game (core + client agent)

1. **Keep** Ascension's Vanity Store tab exactly (restored, D-011/D-012) — it is the live experience; fix only what §10.2 lists.
2. **Add a Shop window** `Bronzebeard_Shop` (new addon in patch-ZYBB, opened by a micro-menu button using `128-store-main`, the
   `/shop` command, Shift-click on a DP price, and a minimap balance tooltip) built from the unused retail atlases (`store-main`,
   `shop`, `ServicesAtlas`, `boostpopup`): left category list (`store-category*`), card grid 4×2 (`store-card*`, corner
   ribbons `store-corner-new|hot|discount-*`), detail pane with `DressUpModel` try-on on the player's own character and
   `PlayerModel` for mounts/pets, gold-bordered buy button, `vas-receipt-*` receipt after purchase, `services-popup-*` for
   service confirmation (character picker), `store-toast` for notices.
3. Gift dialog (character name autocomplete from friends/guild, message), wishlist view, history view (last 50, live states).
4. Works with keyboard (arrow keys move the card focus, Enter = details, Esc = back) and with the `CustomVendor`-style filter
   dropdown (owned/unowned/can afford/sale/new/origin/category).
5. Scale with UI scale; no taint (secure-free code paths; no protected functions).

### 13.3 Website (bb-api + website agent)

Pages under `/shop`: Home (featured banner rotation from `featured` offers + current sales with countdowns), Category, Search
results, Offer detail, Bundle detail, Points (packs), Checkout return, Orders/History (account area), Wishlist, Gifts
received, Admin (staff). Islands in Svelte like the account forms; SSR pages are static shells that fetch the catalog (no
prices baked into HTML, so a price change needs no rebuild). Mobile layout (≥ 360 px) with a bottom balance bar and a filter
drawer; desktop 3-4 column grid. Preview: item art + client icon (private builds) and, where the item has a 3D model, a
"Preview in game" button that queues an in-game try-on notice (no web 3D viewer in P20 — no model files on the web).

**CHANGED (website, P20 redesign 2026-11-13):** the web shop is art-directed after the Battle.net shop: full-bleed featured
carousel with a product rail, category tiles (captured Store sidebar cutouts), large product pictures on cards and a
product stage with a sticky buy box, a mini-cart drawer. Picture order per offer (private builds only, `visual()` in
`website/src/islands/shop/shop.svelte.ts`): the offer's own render from the client models
(`assets-private/shop-renders/<sku>/{card,hero}.webp`, P20 renders pipeline; `cutout.webp` over the category painting
only when no hero exists) → a captured mount render matched by name →
the bundle promo art → the item icon in a quality frame over the category's loading-screen painting. When a render
folder also holds `model.glb`, the offer page shows "View in 3D", which loads `website/src/islands/shop/ModelViewer.svelte`
(props `src`, `poster`, `label`) on demand; until that component exists the button is not shown. The site CSP allows
`blob:` in `img-src`/`connect-src` for the textures GLTFLoader unpacks from the same-origin .glb. Armor offers with a female
variant (`variants.female` in `shop-renders/index.json`) get a Male/Female mannequin toggle on the offer page (picture and
3D viewer), remembered per viewer and applied to all armor pictures. Public builds show
neutral category colour fields with line glyphs.

### 13.4 Launcher (launcher agent)

New page **Shop** (nav between Armory and Database), same components as the website (shared tokens), using
`crates/bb-api-client` + DPAPI session. Badge on the nav item and the tray icon for unseen notices (`/v1/shop/notices`, polled
every 60 s while open, 15 min in tray) and for wishlist items on sale. Toast when a web/launcher purchase is delivered.
"Buy points" opens the checkout in the system browser (never an embedded webview for payment pages). Offline: catalog cached,
buying disabled with a clear reason.

**CHANGED (launcher):** (1) Windows tray icons have no badge API: the tray "badge" is the launcher icon with an orange dot drawn
over it plus the tooltip "Bronzebeard: N new in the Shop"; the toast is a Windows notification (`tauri-plugin-notification`)
for new `delivered`/`gift`/`refund`/`sale` notices, shown once per notice id. (2) The notices poll runs in the shell (Rust),
so it keeps running while the window is hidden in the tray; 60 s while the window is visible, 15 min otherwise. (3) §11 has no
"preview in game" endpoint, so the launcher's preview is the product art (client collection art, else the item icon) with the
tooltip lines; the "Preview in game" button appears only when the offer detail carries `preview.kind = "model"` **and** bb-api
adds such an endpoint (not part of this contract yet). (4) Product art comes from the player's client at run time (offer `icon`
/ `art`, see §11 note), web-captured store art (DP coin, category art, mount promos) only through the D-036 launcher-art
sub-feed.

### 13.5 QoL beyond Ascension (all surfaces unless marked)

| # | Feature | Notes |
|---|---|---|
| 1 | Featured / rotating banner, sale countdowns | from `featured`, `shop_price_rule` |
| 2 | Bundles with "you already own X" reduction | §6.5 |
| 3 | Try-on: in-game `DressUpModel` on your character; mounts/pets model; web/launcher "preview in game" | §13.2/13.3 |
| 4 | Compare (2-3 offers side by side) | web/launcher |
| 5 | Wishlist (live had a heart) **plus** sale alerts (toast + badge, opt-in email later) | `shop_wishlist.notify_sale` |
| 6 | Gift with message, recipient by character name (**not on live**) | §8.3 |
| 7 | Cart like live (mini-cart, per-order character picker) without the realm step; in game single item + bundles | web/launcher |
| 8 | Quick buy with one confirmation (no double popups), Undo for 60 s | §8.5 |
| 9 | Owned / locked / not-for-your-class badges; owned items never buyable twice | P20-D5 |
| 10 | Filters: category, price range, owned/unowned, new, on sale, origin, class-usable; sorting: featured, newest, price ↑↓, name | catalog API |
| 11 | Search with suggestions (name, category, collection type) | `/search/suggest` |
| 12 | Purchase history with live delivery state, re-send (redeliver request), refund request | §8.6 |
| 13 | Balance widget everywhere, ledger view | §5.4 |
| 14 | In-game toast + chat line when a web/launcher purchase arrives; launcher badge | §10.4/13.4 |
| 15 | Account-wide unlocks shown as such ("for all characters") | `account_unlock` flag |
| 16 | Keyboard and controller-friendly navigation (focus rings, arrow-key grid, Enter/Esc) | all |
| 17 | Accessibility: axe 0 violations (web, launcher), contrast AA, reduced motion, screen-reader labels for prices/badges | P18/P16 bar |
| 18 | Clear service flows: pick character → preview what changes → confirm → "log out to apply" state | §8.2 |
| 19 | Price transparency: price always in DP, real-money equivalent only on the Points page; no hidden fees | §13.6 |
| 20 | Spending summary (this month) and optional spending limit per month (self-set) | wallet page |

### 13.6 Honest-shop rules (answer to §1.5)

No countdown that resets, no fake scarcity, no "only N left" unless `max_per_account`, no pre-ticked bonus add-ons, sale
prices are real reductions from the list price in force the previous 30 days, every promo has an end date shown, mock/test mode
always labelled. Promos (x4 DP, spend-threshold gifts) exist as live had them but default **off** (owner switch).

---

## 14. Security and abuse

- Wallet operations only through the §8.1 transaction; no API takes a client-supplied price.
- CSRF/Origin/JSON-only for W, bearer for B, idempotency keys (UUIDv4, 24 h uniqueness) on every POST.
- Webhooks: raw-body HMAC/provider signature, timestamp tolerance 5 min, event-id de-dup, provider IP allow-list where
  documented, no session cookies accepted.
- In-game channel: prefix `BBSHOP` only from self-whispers, rate limit, JSON size ≤ 2 KiB per op after re-assembly, unknown op
  → logged + dropped (`RejectClientPacket` style).
- Banned/locked accounts: read-only shop (history visible), no buy/gift/checkout. Hardcore (D02) characters: services that are
  disabled for hardcore are refused for them; mail delivery to a hardcore character follows D02 (mail disabled) → deliver to
  bags only or refuse the target.
- Privacy: gifts by character name; no account names in any response; IPs only as prefixes (bb-api rule).
- GM grants capped and audited; staff cannot grant to their own account (GrootCoin rule).

---

## 15. Tests (exit evidence per row is in §16)

- Core: scenarios `bb-p20-buy-vanity-dp`, `-deliver-owned`, `-insufficient`, `-idempotent-retry`, `-bundle-owned-reduction`,
  `-gift`, `-mail-offline`, `-service-at-login`, `-refund-revoke`, `-worker-web-order`, `-concurrency` (two sessions, one
  wallet), harness for the addon channel parser; `verify_all.py` focused stages PASSED.
- bb-api: unit + integration (`tests/shop_*.rs`) incl. the shared vectors (`tests/shop/vectors.json`), mock-provider E2E for
  success/fail/cancel/pending/refund/chargeback, webhook replay/forgery, double-submit, rate limits, mock refused in production
  config.
- Website/launcher: Playwright/Vitest against the mock API and against the real bb-api (`85-api.sh contract`), axe 0
  violations, mobile viewport screenshots, keyboard-only purchase.
- In game (H5, owner): buy, deliver, gift, toast, Vanity Store tab DP price + balance visible, web order arriving in game.

---

## 16. Build rows (also in PLAN.md § P20)

See PLAN.md P20.1 … P20.20 (each with its exit criterion).

## 17. Questions only the owner can answer

See OWNER-DECISIONS.md § P20 (defaults are applied until answered).
