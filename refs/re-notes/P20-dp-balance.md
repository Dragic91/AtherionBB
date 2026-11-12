# P20.2 — DP balance and DP price in our Extensions.dll

2026-11-12. Static reading of the owner's `E:\Bronzebeard\game\client\Extensions.dll` (7,057,920 bytes, image base
0x10000000, `.text` 0x10001000, `.rdata` 0x105C2000, `.data` 0x10688000) with `objdump -d -M intel` and small Python
string/xref scans (scratch only; nothing from the client is committed). Result: **found** — the native path works and
the server now uses it; the Lua fallback of spec §10.2.1 still ships (harmless).

## 1. `GetAscensionDonationPoints` reads a point map that opcode 0x0905 fills

| Step | Address | What it shows | Mark |
|---|---|---|---|
| Lua registration table (name, function, 0) | `.rdata` 0x106129D0 | `GetAscensionSeasonalPoints` → 0x103635E0, `GetAscensionDonationPoints` → 0x10363610, `GetCustomAscensionPointValue` → 0x10363640 | CERTAIN |
| `GetAscensionDonationPoints` | 0x10363610 | `push 2; call 0x10365080; lua_pushnumber` — Seasonal is the same with `push 1` (= `Enum.VanityCurrency`) | CERTAIN |
| point lookup | 0x10365080 | `std::map` at 0x10696B00 (header 0x10696B04) keyed by the currency byte; returns the node's value (+0xC) or 0 | CERTAIN |
| the only writer of that map | 0x10364CE0 | reads `u8 a` (0x10363860 = ReadU8), `u8 currency`, `u32 value` (0x10363880 = ReadU32). `a != 0`: insert if absent, no event. `a == 0`: find; update; then fire the event named by 0x103650E0(currency) with `"%u%u"` (old, new) | CERTAIN |
| event names | 0x10611708 / 0x10611740 / 0x10611780 | `ASCENSION_CUSTOM_POINTS_UNKNOWN_VALUE_CHANGED`, `…_SEASONAL_POINTS_VALUE_CHANGED`, `…_DONATION_POINTS_VALUE_CHANGED` | CERTAIN |
| handler registration | 0x10364CB5 | `push 0; push 0x10364CE0; push 0x905; call 0x100187AA` — the same call and convention that registers our known `SMSG_VANITY_COLLECTION_INFO` 0x06F7 (0x103F5415) and `…_ADDED` 0x06F8 | CERTAIN |
| neighbour | 0x10364C9D | `push 0x10365070; push 0x9BF` — 0x10365070 only sets the byte 0x10696AFC = 1 (purpose not traced; UNKNOWN) | CERTAIN (code) / UNKNOWN (meaning) |

**Wire format (ours): `SMSG_CUSTOM_ASCENSION_POINTS_UPDATE` = 0x0905, payload `{u8 initial, u8 currency, u32 value}`**
(6 bytes; currency 1 Seasonal, 2 Donation). The preservation project's 0x73F is their build's numbering, not ours.

The core sends `{0, 2, dp}` with every `BB_SHOP_BALANCE` push (`src/server/coa/BronzebeardShop.cpp`, `SendBalance`), so
`GetAscensionDonationPoints()` returns the wallet and the client raises `ASCENSION_CUSTOM_POINTS_DONATION_POINTS_VALUE_CHANGED`.
Proof on the server side: scenario `bb-P20-addon-channel` asserts the packet (opcode 2309, byte 1 = 2, u32 at offset 2 =
the 50 DP wallet). **UNVERIFIED in a rendered client** (H5): that the VanityStore's DP counter shows it.

## 2. `C_VanityCollection.GetDPPrice(item)` reads VanityCollection field 4

| Step | Address | What it shows | Mark |
|---|---|---|---|
| `C_VanityCollection` registration (name, function) | 0x1061B004 | `GetDPPrice` → 0x103EECD0; `GetVPPrice` (0x1061B010) next to it | CERTAIN |
| `GetDPPrice` | 0x103EECD0 | argument → item id → 0x103F4890 (linear search of the client's vanity rows comparing `[row+0x8]` = field 1, the item) → returns `[row+0x14]` = field 4 (row layout +4 + 4·field) | CERTAIN |
| `GetVPPrice` | 0x103EED60 | same lookup, returns `[row+0x18]` = field 5 | CERTAIN |

So the DP price the Store tab shows is field 4 of the client's VanityCollection row. The server streams that row with
field 4 = `shop_offer.price_dp` (`SMSG_PATCH_VANITY_COLLECTION`, `LoadVanityCollectionPatchRows`, only with
`Shop.Enable = 1`). **UNVERIFIED**: that the streamed row replaces the row 0x103F54C0 returns (the list the search walks);
H5 check: an offer's DP price appears on its Store-tab button. If it does not, the `Bronzebeard_Shop` addon's
`BBShop:GetDPPrice` (catalog from `BB_SHOP_CATALOG`) is the price source (spec §10.2).

## 3. Not found in the DLL

`WEB_SHOP_PURCHASE_SUCCESS`, `WEB_SHOP_PURCHASE_ERROR` and `CONFIG_WEB_SHOP_ENABLED` are not strings in Extensions.dll:
the two events are raised by name only from Lua (VanityStore.lua registers them), the config key is a name the server
pushes through `SMSG_COA_CONFIG`. The core therefore sends the two events as addon self-whispers (C_Hook) and
VanityStore.lua is patched to `HookEvent` them (spec §10.2.2).
