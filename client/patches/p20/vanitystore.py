#!/usr/bin/env python3
"""P20.10: Bronzebeard hunks for Ascension's Interface\\AddOns\\Ascension_VanityCollection\\VanityStore.lua.

Input = the client's own member (Data\\patch-B.MPQ, 2026-06-24, pre-shutdown Ascension; extracted into the work tree,
never committed). Output = the same file plus exactly these hunks (docs/systems/P20-shop-spec.md 10.2):
  1. balance fallback: GetAscensionDonationPoints() falls back to BBShop:GetDP() while the native counter reads 0
     (the native counter works since the server sends SMSG 0x0905, refs/re-notes/P20-dp-balance.md);
  2. price fallback: GetDPPrice falls back to the BB_SHOP_CATALOG price while the streamed row reads 0, also when the
     vanity row carries dpCost = 0 (0 is true in Lua, so that 0 used to win and Purchase stayed greyed; seen in game
     2026-11-21);
  3. WEB_SHOP_PURCHASE_SUCCESS / _ERROR are also hooked (C_Hook addon events from the server), DP changes refresh the
     counter, and an error shows its message instead of raw JSON;
  4. our URL: the DP counter opens the website's /shop/points (no Ascension URL left in the shop path);
  5. our DP tooltip text, plus TEST while the payment provider is the mock.
Every hunk must match exactly once or the build aborts (the z03 rule).
"""
import sys

HEADER = '''-- Bronzebeard P20 (docs/systems/P20-shop-spec.md 10.2, Bronzebeard repository): balance and price fallbacks from the
-- Bronzebeard_Shop addon; the rest of this file is Ascension's VanityStore.lua.
local NativeGetAscensionDonationPoints = GetAscensionDonationPoints
local function GetAscensionDonationPoints()
	local points = NativeGetAscensionDonationPoints and NativeGetAscensionDonationPoints() or 0
	if (not points or points == 0) and BBShop and BBShop.HasBalance and BBShop:HasBalance() then
		points = BBShop:GetDP()
	end
	return points or 0
end

local function BBDPPrice(itemId)
	local price = C_VanityCollection.GetDPPrice(itemId) or 0
	if price == 0 and BBShop and BBShop.GetDPPrice then
		price = BBShop:GetDPPrice(itemId) or 0
	end
	return price
end

local function BBIsTest()
	return BBShop and BBShop.IsTest and BBShop:IsTest()
end

'''

HUNKS = [
    ('\tif item.dpCost then\n\t\treturn item.dpCost\n\tend\n',
     '\tif item.dpCost and item.dpCost > 0 then\n\t\treturn item.dpCost\n\tend\n'),
    ('\treturn C_VanityCollection.GetDPPrice(item.itemid or item.itemID)\n',
     '\treturn BBDPPrice(item.itemid or item.itemID)\n'),
    ('\tlocal dpCost = C_VanityCollection.GetDPPrice(Store.ItemInternal)\n',
     '\tlocal dpCost = BBDPPrice(Store.ItemInternal)\n'),
    ('\tStore.DPCounter_Text:SetText(DP_Count)\n',
     '\tStore.DPCounter_Text:SetText(BBIsTest() and (DP_Count .. " |cffff2020TEST|r") or DP_Count)\n'),
    ('\tGameTooltip:AddLine("Donation Points can be used to purchase vanity items from Ascension.\\n\\nYou can purchase more at:\\n|cffFFFFFFhttps://ascension.gg/|r\\nClick to open browser.", 1, 0.82, 0, true)\n',
     '\tGameTooltip:AddLine("Donation Points buy cosmetics and services on Atherion. Get more in the launcher or on the website.\\n\\nClick to see the address.", 1, 0.82, 0, true)\n'
     '\tif BBIsTest() then\n'
     '\t\tGameTooltip:AddLine("TEST MODE: no real money is charged.", 1, 0.13, 0.13, true)\n'
     '\tend\n'),
    ('\tOpenAscensionURL("store/payment/paypal")\n',
     '\tif BBShop and BBShop.OpenWeb then\n\t\tBBShop:OpenWeb("/shop/points")\n\tend\n'),
    ('\tself.PurchaseFailedInputBlocker:SetText("Failed to purchase item.", error)\n',
     '\tself.PurchaseFailedInputBlocker:SetText("Failed to purchase item.", BBShop and BBShop.ErrorText and BBShop:ErrorText(error) or error)\n'),
    ('function Store:PLAYER_ENTERING_WORLD()\n',
     'function Store:ASCENSION_CUSTOM_POINTS_DONATION_POINTS_VALUE_CHANGED()\n'
     '\tUpdateBalance(GetAscensionDonationPoints(), GetItemCount(ItemData.SEASONAL_POINTS))\n'
     'end\n\n'
     'function Store:PLAYER_ENTERING_WORLD()\n'),
    ('Store:RegisterEvent("WEB_SHOP_PURCHASE_ERROR")\n',
     'Store:RegisterEvent("WEB_SHOP_PURCHASE_ERROR")\n'
     '-- Bronzebeard: the server raises these through C_Hook (addon whispers), not as native events.\n'
     'Store:HookEvent("WEB_SHOP_PURCHASE_SUCCESS")\n'
     'Store:HookEvent("WEB_SHOP_PURCHASE_ERROR")\n'
     'Store:HookEvent("ASCENSION_CUSTOM_POINTS_DONATION_POINTS_VALUE_CHANGED")\n'
     'if BBShop and BBShop.On then\n'
     '\tBBShop:On("BALANCE", function()\n'
     '\t\tUpdateBalance(GetAscensionDonationPoints(), GetItemCount(ItemData.SEASONAL_POINTS))\n'
     '\tend)\n'
     'end\n'),
]


def patch(data: bytes) -> bytes:
    text = data.decode('utf-8')
    crlf = '\r\n' in text
    text = text.replace('\r\n', '\n')
    assert 'BBDPPrice' not in text, 'already patched'
    for old, new in HUNKS:
        n = text.count(old)
        if n != 1:
            raise SystemExit(f'VanityStore.lua hunk matched {n} times, expected 1: {old[:70]!r}')
        text = text.replace(old, new)
    assert 'ascension.gg' not in text and 'store/payment' not in text, 'an Ascension shop URL is left'
    text = HEADER + text
    return (text.replace('\n', '\r\n') if crlf else text).encode('utf-8')


if __name__ == '__main__':
    src, dst = sys.argv[1], sys.argv[2]
    open(dst, 'wb').write(patch(open(src, 'rb').read()))
    print('patched', dst)
