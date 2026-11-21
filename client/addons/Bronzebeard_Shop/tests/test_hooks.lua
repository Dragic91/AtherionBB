-- lua5.1 client/addons/Bronzebeard_Shop/tests/test_hooks.lua  (run from the repository root)
-- The client's C_Hook:Register takes one event name per call (seen in game 2026-11-21: a comma-separated list
-- registered none of them, so the shop window never got its config, balance or catalog).
local failures = 0
local function check(name, cond)
	if not cond then
		failures = failures + 1
		print("FAIL " .. name)
	end
end

local registered = {}
C_Hook = {}
function C_Hook:Register(owner, event)
	if type(event) ~= "string" or event:find("[^%u_]") then
		return
	end
	registered[event] = owner
end

local frame = {}
function frame:RegisterEvent() end
function frame:UnregisterEvent() end
function frame:SetScript() end
function CreateFrame()
	return frame
end
StaticPopupDialogs = {}
SlashCmdList = {}
UIParent = frame

dofile("client/addons/Bronzebeard_Shop/Json.lua")
dofile("client/addons/Bronzebeard_Shop/Bronzebeard_Shop.lua")

local S = BBShop
local events = {
	"BB_SHOP_CONFIG", "BB_SHOP_BALANCE", "BB_SHOP_CATALOG", "BB_SHOP_ORDER", "BB_SHOP_WISHLIST", "BB_SHOP_HISTORY",
	"BB_SHOP_NOTICE", "WEB_SHOP_PURCHASE_SUCCESS", "WEB_SHOP_PURCHASE_ERROR",
}
for _, event in ipairs(events) do
	check("registered " .. event, registered[event] == S)
	check("handler " .. event, type(S[event]) == "function")
end

S:BB_SHOP_BALANCE('{"dp":500,"vp":0,"locked":false,"pending":0,"test":true}')
check("balance applied", S:HasBalance() and S:GetDP() == 500)

GetItemInfo = function() return nil end
S:BB_SHOP_CATALOG([=[{"v":4,"cats":[[17,0,"bundles","Bundles",""]],"offers":[["b-archmage-s-reliquary-bundle","bundle",0,17,44,null,1,null,null,"Archmage's Reliquary Bundle"],["svc-rename","service",0,13,15,null,2,null,null,null],["v-1001851","vanity",1001851,5,10,null,1,null,null,"Ruffle"]]}]=])
check("bundle name from the catalog", S:OfferName(S.catalog.bySku["b-archmage-s-reliquary-bundle"]) == "Archmage's Reliquary Bundle")
check("uncached vanity item named from the catalog", S:OfferName(S.catalog.bySku["v-1001851"]) == "Ruffle")
check("service name fallback", S:OfferName(S.catalog.bySku["svc-rename"]) == "Character Rename")

if failures > 0 then
	print(failures .. " failure(s)")
	os.exit(1)
end
print("test_hooks: all checks passed")
