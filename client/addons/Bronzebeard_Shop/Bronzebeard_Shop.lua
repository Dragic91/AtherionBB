-- Bronzebeard Shop (P20, docs/systems/P20-shop-spec.md 10.2-10.4, 13.2 in the Bronzebeard repository).
-- State and the BBSHOP channel: client -> server SendAddonMessage("BBSHOP", "<op>\t<json>", "WHISPER", self);
-- server -> client addon whispers to self that C_Hook raises as events (BB_SHOP_*, WEB_SHOP_PURCHASE_*).
BBShop = BBShop or {}
local S = BBShop

S.balance = { dp = 0, vp = 0, pending = 0, locked = false, test = false, known = false }
S.config = { enabled = false, test = false, webUrl = "", catalogVersion = 0, gifts = true }
S.catalog = { v = 0, cats = {}, offers = {}, bySku = {}, byItem = {} }
S.wishlist = {}
S.history = {}
S.listeners = {}

local PREFIX = "BBSHOP"
local CHUNK = 200
local parts = {}

S.SERVICE_NAMES = {
	["svc-rename"] = "Character Rename", ["svc-customize"] = "Character Customization",
	["svc-race"] = "Race Change", ["svc-faction"] = "Faction Change",
}
S.ERROR_TEXT = {
	insufficient_funds = "You do not have enough Donation Points.", owned = "You already own this item.",
	not_sold = "That item is not sold in the shop.", not_eligible = "That item is not available to this character.",
	limit_reached = "You cannot buy more of this item.", gift_not_allowed = "That item cannot be sent as a gift.",
	target_offline_required = "That character must be logged out first.", shop_disabled = "The shop is not available.",
	wallet_locked = "Your shop wallet is locked. Please contact a Game Master.", rate_limited = "Please wait a moment.",
	internal = "The purchase could not be completed.",
}

-- listeners: BBShop:On("BALANCE"|"CATALOG"|"NOTICE"|"ORDER"|"WISHLIST"|"HISTORY"|"RESULT", func)
function S:On(what, func)
	self.listeners[what] = self.listeners[what] or {}
	table.insert(self.listeners[what], func)
end

function S:Fire(what, ...)
	for _, func in ipairs(self.listeners[what] or {}) do
		local ok, err = pcall(func, ...)
		if not ok then
			geterrorhandler()(err)
		end
	end
end

function S:Send(op, body)
	local text = BBShopJSON.encode(body or {})
	local player = UnitName("player")
	if #text + #op + 1 <= CHUNK then
		SendAddonMessage(PREFIX, op .. "\t" .. text, "WHISPER", player)
		return
	end
	local total = math.ceil(#text / CHUNK)
	for i = 1, total do
		SendAddonMessage(PREFIX, op .. "\t" .. i .. "/" .. total .. "\t" .. text:sub((i - 1) * CHUNK + 1, i * CHUNK), "WHISPER", player)
	end
end

-- "<seq>/<total>\t<part>" chunks are joined; a plain payload is returned as is.
local function Payload(event, message)
	if type(message) ~= "string" then
		return nil
	end
	local seq, total, part = message:match("^(%d+)/(%d+)\t(.*)$")
	if not seq then
		return BBShopJSON.decode(message)
	end
	seq, total = tonumber(seq), tonumber(total)
	if seq == 1 then
		parts[event] = {}
	end
	local list = parts[event]
	if not list or #list + 1 ~= seq then
		parts[event] = nil
		return nil
	end
	list[seq] = part
	if seq < total then
		return nil
	end
	parts[event] = nil
	return BBShopJSON.decode(table.concat(list))
end

function S:GetDP()
	return self.balance.dp or 0
end

function S:HasBalance()
	return self.balance.known
end

function S:GetOfferByItem(itemId)
	return itemId and self.catalog.byItem[tonumber(itemId)]
end

function S:GetDPPrice(itemId)
	local offer = self:GetOfferByItem(itemId)
	if not offer then
		return 0
	end
	return offer.saleDp or offer.dp or 0
end

-- WEB_SHOP_PURCHASE_ERROR carries {"code","message"}; the Vanity Store shows the message.
function S:ErrorText(message)
	local data = type(message) == "string" and BBShopJSON.decode(message)
	if type(data) ~= "table" then
		return message
	end
	return data.message or self.ERROR_TEXT[data.code or "internal"] or self.ERROR_TEXT.internal
end

function S:IsTest()
	return self.config.test or self.balance.test
end

function S:NewIdem()
	return string.format("%d%04d", time(), math.random(0, 9999))
end

function S:OfferName(offer)
	if not offer then
		return ""
	end
	if offer.item and offer.item > 0 then
		local name = GetItemInfo(offer.item)
		if name then
			return name
		end
	end
	return offer.name or self.SERVICE_NAMES[offer.sku] or offer.sku
end

function S:Buy(sku)
	self:Send("buy", { sku = sku, idem = self:NewIdem() })
end

function S:Gift(sku, toName, message)
	self:Send("gift", { sku = sku, toName = toName, message = message or "", idem = self:NewIdem() })
end

function S:SetWish(sku, on)
	self:Send("wishlist", { sku = sku, on = on and true or false })
end

function S:RequestHistory(page)
	self:Send("history", { page = page or 0 })
end

-- The website's points page (spec 10.2.4): our URL, never an Ascension one; shown in a copyable box.
StaticPopupDialogs["BBSHOP_OPEN_URL"] = {
	text = "Open this address in your browser:",
	button1 = OKAY,
	hasEditBox = 1,
	editBoxWidth = 320,
	OnShow = function(self, data)
		self.editBox:SetText(data or "")
		self.editBox:HighlightText()
		self.editBox:SetFocus()
	end,
	EditBoxOnEnterPressed = function(self) self:GetParent():Hide() end,
	EditBoxOnEscapePressed = function(self) self:GetParent():Hide() end,
	timeout = 0,
	whileDead = 1,
	hideOnEscape = 1,
}

function S:OpenWeb(path)
	local base = self.config.webUrl or ""
	if base == "" then
		DEFAULT_CHAT_FRAME:AddMessage("|cffff8c00Shop:|r the website address is not configured on this realm.")
		return
	end
	StaticPopup_Show("BBSHOP_OPEN_URL", nil, nil, base:gsub("/+$", "") .. (path or ""))
end

-- server events ----------------------------------------------------------------------------------------------------
function S:BB_SHOP_CONFIG(message)
	local data = Payload("BB_SHOP_CONFIG", message)
	if not data then return end
	self.config = data
	if (data.catalogVersion or 0) ~= self.catalog.v then
		self:Send("catalog", { since = self.catalog.v })
	end
	self:Fire("BALANCE")
end

function S:BB_SHOP_BALANCE(message)
	local data = Payload("BB_SHOP_BALANCE", message)
	if not data then return end
	data.known = true
	self.balance = data
	self:Fire("BALANCE")
end

function S:BB_SHOP_CATALOG(message)
	local data = Payload("BB_SHOP_CATALOG", message)
	if not data or data.unchanged then return end
	local catalog = { v = data.v or 0, cats = {}, offers = {}, bySku = {}, byItem = {} }
	for _, c in ipairs(data.cats or {}) do
		local cat = { id = c[1], parent = c[2], slug = c[3], name = c[4], icon = c[5] }
		table.insert(catalog.cats, cat)
	end
	for _, o in ipairs(data.offers or {}) do
		local offer = { sku = o[1], kind = o[2], item = o[3], cat = o[4], dp = o[5], vp = o[6], flags = o[7] or 0,
			saleDp = o[8], saleEnds = o[9], name = o[10] }
		table.insert(catalog.offers, offer)
		catalog.bySku[offer.sku] = offer
		if offer.item and offer.item > 0 and offer.kind == "vanity" then
			catalog.byItem[offer.item] = offer
		end
	end
	self.catalog = catalog
	BronzebeardShopDB = BronzebeardShopDB or {}
	self:Fire("CATALOG")
end

function S:BB_SHOP_ORDER(message)
	local data = Payload("BB_SHOP_ORDER", message)
	if data then self:Fire("ORDER", data) end
end

function S:BB_SHOP_WISHLIST(message)
	local data = Payload("BB_SHOP_WISHLIST", message)
	if not data then return end
	wipe(self.wishlist)
	for _, sku in ipairs(data.skus or {}) do
		self.wishlist[sku] = true
	end
	self:Fire("WISHLIST")
end

function S:BB_SHOP_HISTORY(message)
	local data = Payload("BB_SHOP_HISTORY", message)
	if not data then return end
	self.history = data.orders or {}
	self:Fire("HISTORY", data.page or 0)
end

function S:BB_SHOP_NOTICE(message)
	local data = Payload("BB_SHOP_NOTICE", message)
	if not data then return end
	if data.kind == "preview" and data.item and data.item > 0 then
		DressUpItemLink("item:" .. data.item)
	end
	self:ShowToast(data)
	self:Fire("NOTICE", data)
end

function S:WEB_SHOP_PURCHASE_SUCCESS(message)
	self:Fire("RESULT", true, Payload("WEB_SHOP_PURCHASE_SUCCESS", message) or {})
end

function S:WEB_SHOP_PURCHASE_ERROR(message)
	local data = Payload("WEB_SHOP_PURCHASE_ERROR", message) or {}
	data.message = data.message or self.ERROR_TEXT[data.code or "internal"] or self.ERROR_TEXT.internal
	self:Fire("RESULT", false, data)
end

-- toast (spec 10.4: store-toast for shop notices; the collection's own splash still shows unlocks) ---------------
function S.SetAtlas(texture, name)
	local info = AtlasInfo and AtlasInfo[name]
	if not info then
		return false
	end
	texture:SetTexture(info[1])
	texture:SetTexCoord(info[4], info[5], info[6], info[7])
	return true
end

local toast
function S:ShowToast(notice)
	if not toast then
		toast = CreateFrame("Button", "BBShopToast", UIParent)
		toast:SetSize(296, 72)
		toast:SetPoint("TOP", UIParent, "TOP", 0, -140)
		toast:SetFrameStrata("DIALOG")
		toast.bg = toast:CreateTexture(nil, "BACKGROUND")
		toast.bg:SetAllPoints()
		if not S.SetAtlas(toast.bg, "store-toast") then
			toast.bg:SetTexture(0, 0, 0, 0.8)
		end
		toast.icon = toast:CreateTexture(nil, "ARTWORK")
		toast.icon:SetSize(40, 40)
		toast.icon:SetPoint("LEFT", 16, 0)
		toast.title = toast:CreateFontString(nil, "ARTWORK", "GameFontNormal")
		toast.title:SetPoint("TOPLEFT", toast.icon, "TOPRIGHT", 10, -2)
		toast.text = toast:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
		toast.text:SetPoint("TOPLEFT", toast.title, "BOTTOMLEFT", 0, -4)
		toast.text:SetPoint("RIGHT", -14, 0)
		toast.text:SetJustifyH("LEFT")
		toast:SetScript("OnClick", function(self) self:Hide(); if BBShopFrame then BBShopFrame:Show() end end)
		toast:SetScript("OnUpdate", function(self, elapsed)
			self.left = (self.left or 0) - elapsed
			if self.left <= 0 then self:Hide() end
		end)
	end
	local offer = self.catalog.bySku[notice.sku or ""]
	local item = notice.item or (offer and offer.item)
	toast.icon:SetTexture(item and item > 0 and GetItemIcon(item) or "Interface\\Icons\\INV_Misc_Coin_02")
	local kind = notice.kind
	toast.title:SetText(kind == "gift" and "A gift has arrived!" or kind == "refund" and "Refunded" or kind == "preview" and "Preview" or "Your purchase has arrived")
	local name = offer and self:OfferName(offer) or (notice.sku or "")
	toast.text:SetText(notice.from and (name .. " from " .. notice.from) or name)
	toast.left = 6
	toast:Show()
	PlaySound("LEVELUPSOUND")
end

-- wiring -----------------------------------------------------------------------------------------------------------
S.HOOK_EVENTS = {
	"BB_SHOP_CONFIG", "BB_SHOP_BALANCE", "BB_SHOP_CATALOG", "BB_SHOP_ORDER", "BB_SHOP_WISHLIST", "BB_SHOP_HISTORY",
	"BB_SHOP_NOTICE", "WEB_SHOP_PURCHASE_SUCCESS", "WEB_SHOP_PURCHASE_ERROR",
}
-- C_Hook:Register takes one event name per call; a comma-separated list registers none of them.
if C_Hook and C_Hook.Register then
	for _, event in ipairs(S.HOOK_EVENTS) do
		C_Hook:Register(S, event)
	end
end

local loader = CreateFrame("Frame")
loader:RegisterEvent("PLAYER_ENTERING_WORLD")
loader:SetScript("OnEvent", function(self)
	self:UnregisterEvent("PLAYER_ENTERING_WORLD")
	S:Send("hello", { v = 1 })
	S:Send("wishlist", {})
end)

SLASH_BBSHOP1 = "/bbshop"
SlashCmdList["BBSHOP"] = function()
	if BBShopFrame then BBShopFrame:Toggle() end
end
-- /shop opened Ascension's web shop (ChatFrame.lua SlashCmdList.ASCENSIONSHOP); on Bronzebeard it opens our window.
SlashCmdList["ASCENSIONSHOP"] = SlashCmdList["BBSHOP"]
