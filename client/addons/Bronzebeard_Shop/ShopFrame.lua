-- Bronzebeard Shop window (P20, docs/systems/P20-shop-spec.md 13.2): left category list, 4x2 card grid, detail pane with
-- try-on, gold-bordered buy button, receipt, gift and history views. Art = the client's own unused retail store atlases
-- (Interface\Store\Store-Main, shop, ServicesAtlas) referenced by client path through AtlasInfo; no new art is shipped.
local S = BBShop
local SetAtlas = S.SetAtlas
local COLUMNS, ROWS = 4, 2
local PER_PAGE = COLUMNS * ROWS
local DP_ICON = "Interface\\Store\\dp_icon"
local FLAG_GIFT_OK, FLAG_NEW, FLAG_FEATURED, FLAG_LIMITED = 0x01, 0x10, 0x20, 0x40
local FILTERS = { "All items", "Not owned", "I can afford", "On sale", "New", "Wishlist" }

local F = CreateFrame("Frame", "BBShopFrame", UIParent)
F:SetSize(860, 580)
F:SetPoint("CENTER")
F:SetFrameStrata("HIGH")
F:SetToplevel(true)
F:EnableMouse(true)
F:SetMovable(true)
F:RegisterForDrag("LeftButton")
F:SetScript("OnDragStart", F.StartMoving)
F:SetScript("OnDragStop", F.StopMovingOrSizing)
F:SetClampedToScreen(true)
F:Hide()
tinsert(UISpecialFrames, "BBShopFrame")
F:SetBackdrop({ bgFile = "Interface\\DialogFrame\\UI-DialogBox-Background-Dark", edgeFile = "Interface\\DialogFrame\\UI-DialogBox-Border",
	tile = true, tileSize = 32, edgeSize = 32, insets = { left = 11, right = 12, top = 12, bottom = 11 } })

F.state = { category = 0, page = 1, filter = 1, search = "", selected = nil, focus = 1, view = "shop" }

local function Text(parent, template, size)
	local fs = parent:CreateFontString(nil, "OVERLAY", template or "GameFontNormal")
	if size then
		local font, _, flags = fs:GetFont()
		fs:SetFont(font, size, flags)
	end
	return fs
end

local function Atlas(parent, layer, name, w, h)
	local t = parent:CreateTexture(nil, layer or "ARTWORK")
	SetAtlas(t, name)
	if w then t:SetSize(w, h) end
	return t
end

-- three-slice store button (store-button-up/down/disabled-left|middle|right, gold border on the primary action)
local function StoreButton(parent, label, width, gold)
	local b = CreateFrame("Button", nil, parent)
	b:SetSize(width, 32)
	b.l = Atlas(b, "BACKGROUND", "store-button-up-left", 12, 32); b.l:SetPoint("LEFT")
	b.r = Atlas(b, "BACKGROUND", "store-button-up-right", 12, 32); b.r:SetPoint("RIGHT")
	b.m = Atlas(b, "BACKGROUND", "store-button-up-middle"); b.m:SetPoint("TOPLEFT", b.l, "TOPRIGHT"); b.m:SetPoint("BOTTOMRIGHT", b.r, "BOTTOMLEFT")
	if gold then
		b.gl = Atlas(b, "BORDER", "store-button-goldborder-left", 14, 34); b.gl:SetPoint("LEFT", -1, 0)
		b.gr = Atlas(b, "BORDER", "store-button-goldborder-right", 14, 34); b.gr:SetPoint("RIGHT", 1, 0)
		b.gm = Atlas(b, "BORDER", "store-button-goldborder-middle"); b.gm:SetPoint("TOPLEFT", b.gl, "TOPRIGHT"); b.gm:SetPoint("BOTTOMRIGHT", b.gr, "BOTTOMLEFT")
	end
	b.text = Text(b, "GameFontHighlight")
	b.text:SetPoint("CENTER")
	b.text:SetText(label)
	local function skin(state)
		SetAtlas(b.l, "store-button-" .. state .. "-left")
		SetAtlas(b.m, "store-button-" .. state .. "-middle")
		SetAtlas(b.r, "store-button-" .. state .. "-right")
	end
	b:SetScript("OnMouseDown", function(self) if self:IsEnabled() == 1 or self:IsEnabled() == true then skin("down") end end)
	b:SetScript("OnMouseUp", function(self) skin("up") end)
	b:SetScript("OnDisable", function(self) skin("disabled"); self.text:SetTextColor(0.5, 0.5, 0.5) end)
	b:SetScript("OnEnable", function(self) skin("up"); self.text:SetTextColor(1, 1, 1) end)
	return b
end

-- header: title, balance widget (spec 5.4: DP coin, "+", pending count), TEST label, close --------------------------
F.title = Text(F, "GameFontNormalLarge")
F.title:SetPoint("TOPLEFT", 24, -22)
F.title:SetText("Atherion Shop")
F.test = Text(F, "GameFontRedLarge")
F.test:SetPoint("LEFT", F.title, "RIGHT", 12, 0)
F.test:SetText("TEST - no real money")
F.test:Hide()

F.close = CreateFrame("Button", nil, F, "UIPanelCloseButton")
F.close:SetPoint("TOPRIGHT", -6, -6)

F.balance = CreateFrame("Button", nil, F)
F.balance:SetSize(190, 28)
F.balance:SetPoint("TOPRIGHT", -44, -16)
F.balance.coin = F.balance:CreateTexture(nil, "ARTWORK")
F.balance.coin:SetTexture(DP_ICON)
F.balance.coin:SetSize(22, 22)
F.balance.coin:SetPoint("LEFT")
F.balance.text = Text(F.balance, "GameFontHighlightLarge")
F.balance.text:SetPoint("LEFT", F.balance.coin, "RIGHT", 6, 0)
F.balance.plus = CreateFrame("Button", nil, F.balance, "UIPanelButtonTemplate")
F.balance.plus:SetSize(24, 22)
F.balance.plus:SetPoint("RIGHT")
F.balance.plus:SetText("+")
F.balance.plus:SetScript("OnClick", function() S:OpenWeb("/shop/points") end)
F.balance:SetScript("OnEnter", function(self)
	GameTooltip:SetOwner(self, "ANCHOR_BOTTOM")
	GameTooltip:SetText("Donation Points", 1, 1, 1)
	GameTooltip:AddLine("Donation Points buy cosmetics and services on Atherion. Get more in the launcher or on the website.", 1, 0.82, 0, true)
	if S.balance.pending and S.balance.pending > 0 then
		GameTooltip:AddLine(S.balance.pending .. " order(s) on the way.", 0.6, 0.9, 1, true)
	end
	if S:IsTest() then GameTooltip:AddLine("TEST MODE: no real money is charged.", 1, 0.2, 0.2, true) end
	GameTooltip:Show()
end)
F.balance:SetScript("OnLeave", GameTooltip_Hide)

-- search + filter -------------------------------------------------------------------------------------------------
F.search = CreateFrame("EditBox", "BBShopSearchBox", F, "InputBoxTemplate")
F.search:SetSize(170, 20)
F.search:SetPoint("TOPLEFT", 214, -54)
F.search:SetAutoFocus(false)
F.search.icon = Atlas(F.search, "OVERLAY", "store-icon-magnifyingglass", 14, 16)
F.search.icon:SetPoint("RIGHT", -4, 0)
F.search:SetScript("OnTextChanged", function(self)
	F.state.search = (self:GetText() or ""):lower()
	F.state.page = 1
	F:Refresh()
end)
F.search:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)

F.filter = StoreButton(F, FILTERS[1], 150)
F.filter:SetPoint("LEFT", F.search, "RIGHT", 14, 0)
F.filter:SetScript("OnClick", function(self, button)
	F.state.filter = (F.state.filter % #FILTERS) + 1
	F.state.page = 1
	self.text:SetText(FILTERS[F.state.filter])
	F:Refresh()
end)
F.history = StoreButton(F, "History", 96)
F.history:SetPoint("LEFT", F.filter, "RIGHT", 10, 0)
F.history:SetScript("OnClick", function()
	F.state.view = F.state.view == "history" and "shop" or "history"
	if F.state.view == "history" then S:RequestHistory(0) end
	F:Refresh()
end)

-- category list (store-category*) ---------------------------------------------------------------------------------
F.cats = CreateFrame("Frame", nil, F)
F.cats:SetPoint("TOPLEFT", 18, -84)
F.cats:SetSize(184, 470)
F.cats.bg = Atlas(F.cats, "BACKGROUND", "store-category-bg")
F.cats.bg:SetAllPoints()
F.catButtons = {}

local function CategoryButton(i)
	local b = CreateFrame("Button", nil, F.cats)
	b:SetSize(176, 30)
	b:SetPoint("TOPLEFT", 4, -4 - (i - 1) * 30)
	b.bg = Atlas(b, "BACKGROUND", "store-category")
	b.bg:SetAllPoints()
	b.hl = Atlas(b, "HIGHLIGHT", "store-category-hover")
	b.hl:SetAllPoints()
	b.hl:SetBlendMode("ADD")
	b.icon = b:CreateTexture(nil, "ARTWORK")
	b.icon:SetSize(22, 22)
	b.icon:SetPoint("LEFT", 6, 0)
	b.text = Text(b, "GameFontNormalSmall")
	b.text:SetPoint("LEFT", b.icon, "RIGHT", 6, 0)
	b:SetScript("OnClick", function(self)
		F.state.category = self.catId
		F.state.page = 1
		F.state.view = "shop"
		F:Refresh()
	end)
	F.catButtons[i] = b
	return b
end

-- card grid (store-card*, corner ribbons) ---------------------------------------------------------------------------
F.grid = CreateFrame("Frame", nil, F)
F.grid:SetPoint("TOPLEFT", 210, -84)
F.grid:SetSize(410, 440)
F.cards = {}

local function Card(i)
	local c = CreateFrame("Button", nil, F.grid)
	c:SetSize(98, 206)
	local col, row = (i - 1) % COLUMNS, math.floor((i - 1) / COLUMNS)
	c:SetPoint("TOPLEFT", col * 102, -row * 214)
	c.bg = Atlas(c, "BACKGROUND", "store-card")
	c.bg:SetAllPoints()
	c.hl = Atlas(c, "HIGHLIGHT", "store-card-hover")
	c.hl:SetAllPoints()
	c.hl:SetBlendMode("ADD")
	c.sel = Atlas(c, "BORDER", "store-card-selected")
	c.sel:SetAllPoints()
	c.sel:Hide()
	c.cover = Atlas(c, "OVERLAY", "shop-card-darkcover")
	c.cover:SetAllPoints()
	c.cover:SetAlpha(0.55)
	c.cover:Hide()
	c.icon = c:CreateTexture(nil, "ARTWORK")
	c.icon:SetSize(46, 46)
	c.icon:SetPoint("TOP", 0, -40)
	c.border = Atlas(c, "OVERLAY", "store-itemicon-border", 58, 58)
	c.border:SetPoint("CENTER", c.icon)
	c.name = Text(c, "GameFontNormalSmall")
	c.name:SetPoint("TOP", c.icon, "BOTTOM", 0, -12)
	c.name:SetWidth(90)
	c.name:SetHeight(36)
	c.price = Text(c, "GameFontHighlight")
	c.price:SetPoint("BOTTOM", 8, 30)
	c.coin = c:CreateTexture(nil, "ARTWORK")
	c.coin:SetTexture(DP_ICON)
	c.coin:SetSize(16, 16)
	c.coin:SetPoint("RIGHT", c.price, "LEFT", -3, 0)
	c.old = Text(c, "GameFontDisableSmall")
	c.old:SetPoint("BOTTOM", 0, 16)
	c.strike = Atlas(c, "OVERLAY", "store-strikethrough")
	c.strike:SetPoint("LEFT", c.old, "LEFT", -2, 0)
	c.strike:SetPoint("RIGHT", c.old, "RIGHT", 2, 0)
	c.strike:SetHeight(8)
	c.owned = Atlas(c, "OVERLAY", "shop-icon-purchasedcheckmark", 32, 32)
	c.owned:SetPoint("TOPRIGHT", -4, -4)
	c.ribbon = Atlas(c, "OVERLAY", "store-corner-new", 39, 44)
	c.ribbon:SetPoint("TOPLEFT", -2, 2)
	c.wish = Text(c, "GameFontRedSmall")
	c.wish:SetPoint("TOPRIGHT", -8, -8)
	c:SetScript("OnClick", function(self, button)
		if not self.offer then return end
		if IsModifiedClick("DRESSUP") and self.offer.item and self.offer.item > 0 then
			DressUpItemLink("item:" .. self.offer.item)
			return
		end
		F.state.selected = self.offer.sku
		F.state.focus = i
		F:Refresh()
	end)
	c:SetScript("OnEnter", function(self)
		if not self.offer or not self.offer.item or self.offer.item == 0 then return end
		GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
		GameTooltip:SetHyperlink("item:" .. self.offer.item)
		GameTooltip:Show()
	end)
	c:SetScript("OnLeave", GameTooltip_Hide)
	F.cards[i] = c
	return c
end

F.prev = CreateFrame("Button", nil, F, "UIPanelButtonTemplate")
F.prev:SetSize(28, 22)
F.prev:SetPoint("BOTTOMLEFT", F.grid, "BOTTOMLEFT", 0, -26)
F.prev:SetText("<")
F.prev:SetScript("OnClick", function() F:Page(-1) end)
F.next = CreateFrame("Button", nil, F, "UIPanelButtonTemplate")
F.next:SetSize(28, 22)
F.next:SetPoint("BOTTOMRIGHT", F.grid, "BOTTOMRIGHT", 0, -26)
F.next:SetText(">")
F.next:SetScript("OnClick", function() F:Page(1) end)
F.pageText = Text(F, "GameFontNormalSmall")
F.pageText:SetPoint("BOTTOM", F.grid, "BOTTOM", 0, -20)

-- detail pane: try-on model, name, price, buy / gift / wishlist ---------------------------------------------------
F.detail = CreateFrame("Frame", nil, F)
F.detail:SetPoint("TOPLEFT", 630, -84)
F.detail:SetSize(210, 470)
F.detail.bg = Atlas(F.detail, "BACKGROUND", "store-category-bg")
F.detail.bg:SetAllPoints()
F.model = CreateFrame("DressUpModel", "BBShopModel", F.detail)
F.model:SetPoint("TOP", 0, -8)
F.model:SetSize(196, 250)
F.model:SetScript("OnMouseWheel", function(self, delta) self:SetFacing((self.facing or 0) + delta * 0.3); self.facing = (self.facing or 0) + delta * 0.3 end)
F.model:EnableMouseWheel(true)
F.dname = Text(F.detail, "GameFontNormalLarge")
F.dname:SetPoint("TOP", F.model, "BOTTOM", 0, -8)
F.dname:SetWidth(196)
F.dinfo = Text(F.detail, "GameFontHighlightSmall")
F.dinfo:SetPoint("TOP", F.dname, "BOTTOM", 0, -6)
F.dinfo:SetWidth(196)
F.dprice = Text(F.detail, "GameFontHighlightLarge")
F.dprice:SetPoint("TOP", F.dinfo, "BOTTOM", 10, -10)
F.dcoin = F.detail:CreateTexture(nil, "ARTWORK")
F.dcoin:SetTexture(DP_ICON)
F.dcoin:SetSize(20, 20)
F.dcoin:SetPoint("RIGHT", F.dprice, "LEFT", -4, 0)

F.buy = StoreButton(F.detail, "Buy", 180, true)
F.buy:SetPoint("BOTTOM", 0, 92)
F.gift = StoreButton(F.detail, "Send as gift", 180)
F.gift:SetPoint("TOP", F.buy, "BOTTOM", 0, -6)
F.wishButton = StoreButton(F.detail, "Add to wishlist", 180)
F.wishButton:SetPoint("TOP", F.gift, "BOTTOM", 0, -6)

-- receipt (store-receipt parchment) -------------------------------------------------------------------------------
F.receipt = CreateFrame("Frame", nil, F)
F.receipt:SetSize(300, 190)
F.receipt:SetPoint("CENTER", F.grid)
F.receipt:SetFrameLevel(F:GetFrameLevel() + 20)
F.receipt:EnableMouse(true)
F.receipt.top = Atlas(F.receipt, "BACKGROUND", "store-receipt-parchment-top")
F.receipt.top:SetPoint("TOPLEFT"); F.receipt.top:SetPoint("TOPRIGHT"); F.receipt.top:SetHeight(110)
F.receipt.bot = Atlas(F.receipt, "BACKGROUND", "store-receipt-parchment-bottom")
F.receipt.bot:SetPoint("BOTTOMLEFT"); F.receipt.bot:SetPoint("BOTTOMRIGHT"); F.receipt.bot:SetPoint("TOP", F.receipt.top, "BOTTOM")
F.receipt.title = Text(F.receipt, "GameFontNormalLarge")
F.receipt.title:SetPoint("TOP", 0, -24)
F.receipt.title:SetTextColor(0.25, 0.15, 0.05)
F.receipt.text = Text(F.receipt, "GameFontBlack")
F.receipt.text:SetPoint("TOP", F.receipt.title, "BOTTOM", 0, -12)
F.receipt.text:SetWidth(250)
F.receipt.ok = StoreButton(F.receipt, OKAY, 120, true)
F.receipt.ok:SetPoint("BOTTOM", 0, 20)
F.receipt.ok:SetScript("OnClick", function() F.receipt:Hide() end)
F.receipt:Hide()

-- history view ----------------------------------------------------------------------------------------------------
F.hist = CreateFrame("Frame", nil, F)
F.hist:SetPoint("TOPLEFT", F.grid)
F.hist:SetSize(410, 440)
F.hist.lines = {}
for i = 1, 10 do
	local line = Text(F.hist, "GameFontHighlightSmall")
	line:SetPoint("TOPLEFT", 6, -6 - (i - 1) * 22)
	line:SetWidth(400)
	line:SetJustifyH("LEFT")
	F.hist.lines[i] = line
end
F.hist:Hide()

-- data ------------------------------------------------------------------------------------------------------------
local function IsOwned(offer)
	if offer.kind ~= "vanity" or not C_VanityCollection then return false end
	local ok, owned = pcall(C_VanityCollection.IsCollectionItemOwned, offer.item)
	return ok and owned and true or false
end

local function Price(offer)
	return offer.saleDp or offer.dp or 0
end

local function InCategory(offer, cat)
	if cat == 0 then return true end
	if offer.cat == cat then return true end
	for _, c in ipairs(S.catalog.cats) do
		if c.id == offer.cat and c.parent == cat then return true end
	end
	if cat == 1 then return bit.band(offer.flags, FLAG_NEW) ~= 0 end
	if cat == 2 then return offer.saleDp ~= nil end
	return false
end

function F:Offers()
	local list, st = {}, self.state
	for _, offer in ipairs(S.catalog.offers) do
		local keep = InCategory(offer, st.category)
		if keep and st.search ~= "" then
			keep = S:OfferName(offer):lower():find(st.search, 1, true) ~= nil
		end
		if keep and st.filter == 2 then keep = not IsOwned(offer) end
		if keep and st.filter == 3 then keep = Price(offer) <= S:GetDP() end
		if keep and st.filter == 4 then keep = offer.saleDp ~= nil end
		if keep and st.filter == 5 then keep = bit.band(offer.flags, FLAG_NEW) ~= 0 end
		if keep and st.filter == 6 then keep = S.wishlist[offer.sku] end
		if keep then table.insert(list, offer) end
	end
	return list
end

function F:Page(delta)
	local pages = math.max(1, math.ceil(#self:Offers() / PER_PAGE))
	self.state.page = math.max(1, math.min(pages, self.state.page + delta))
	self:Refresh()
end

function F:RefreshCategories()
	local cats = { { id = 0, name = "All", icon = "Interface\\AddOns\\AwAddons\\Textures\\Collections\\category-icon-featured" } }
	for _, c in ipairs(S.catalog.cats) do
		if not c.parent or c.parent == 0 then table.insert(cats, c) end
	end
	for i, c in ipairs(cats) do
		local b = self.catButtons[i] or CategoryButton(i)
		b.catId = c.id
		b.text:SetText(c.name)
		b.icon:SetTexture(c.icon)
		SetAtlas(b.bg, self.state.category == c.id and "store-category-selected" or "store-category")
		b:Show()
	end
	for i = #cats + 1, #self.catButtons do self.catButtons[i]:Hide() end
end

function F:RefreshDetail()
	local offer = self.state.selected and S.catalog.bySku[self.state.selected]
	if not offer then
		self.detail:Hide()
		return
	end
	self.detail:Show()
	local name, _, quality = GetItemInfo(offer.item or 0)
	local r, g, b = 1, 0.82, 0
	if quality then r, g, b = GetItemQualityColor(quality) end
	self.dname:SetText(name or S:OfferName(offer))
	self.dname:SetTextColor(r, g, b)
	local owned = IsOwned(offer)
	local info = {}
	if offer.kind == "vanity" then table.insert(info, "Unlocks for all characters on your account") end
	if offer.kind == "service" then table.insert(info, "Applied the next time the character logs in") end
	if offer.saleEnds then table.insert(info, "Sale ends " .. date("%Y-%m-%d %H:%M", offer.saleEnds)) end
	if owned then table.insert(info, "|cff20ff20Owned|r - the button delivers a copy to your bags") end
	self.dinfo:SetText(table.concat(info, "\n"))
	self.dprice:SetText(Price(offer))
	self.model:SetUnit("player")
	self.model:Undress()
	self.model:Dress()
	if offer.item and offer.item > 0 and IsEquippableItem(offer.item) then self.model:TryOn("item:" .. offer.item) end
	local enabled = S.config.enabled and (owned or Price(offer) <= S:GetDP()) and not S.balance.locked
	self.buy.text:SetText(owned and "Deliver" or "Buy")
	if enabled then self.buy:Enable() else self.buy:Disable() end
	if S.config.gifts ~= false and bit.band(offer.flags, FLAG_GIFT_OK) ~= 0 then self.gift:Enable() else self.gift:Disable() end
	self.wishButton.text:SetText(S.wishlist[offer.sku] and "Remove from wishlist" or "Add to wishlist")
	self.buy.offer, self.gift.offer, self.wishButton.offer = offer, offer, offer
end

local function OrderNames(skus)
	local names = {}
	for sku in (skus or ""):gmatch("[^,]+") do
		local offer = S.catalog.bySku[sku]
		names[#names + 1] = offer and S:OfferName(offer) or sku
	end
	return table.concat(names, ", ")
end

function F:RefreshHistory()
	for i, line in ipairs(self.hist.lines) do
		local o = S.history[i]
		if o then
			line:SetText(string.format("%s  |cffffd100%s|r  %s  %d DP  %s", date("%Y-%m-%d", o[6] or 0), o[3] or "", o[2] or "",
				o[4] or 0, OrderNames(o[7])))
		else
			line:SetText(i == 1 and "No orders yet." or "")
		end
	end
end

function F:Refresh()
	if not self:IsShown() then return end
	self.balance.text:SetText(S:HasBalance() and S:GetDP() or "...")
	if S:IsTest() then self.test:Show() else self.test:Hide() end
	self:RefreshCategories()
	local history = self.state.view == "history"
	self.grid:SetShown(not history)
	self.hist:SetShown(history)
	self.prev:SetShown(not history)
	self.next:SetShown(not history)
	self.pageText:SetShown(not history)
	if history then
		self:RefreshHistory()
		self:RefreshDetail()
		return
	end
	local offers = self:Offers()
	local pages = math.max(1, math.ceil(#offers / PER_PAGE))
	self.state.page = math.min(self.state.page, pages)
	self.pageText:SetText(string.format("Page %d / %d  (%d items)", self.state.page, pages, #offers))
	for i = 1, PER_PAGE do
		local card = self.cards[i] or Card(i)
		local offer = offers[(self.state.page - 1) * PER_PAGE + i]
		card.offer = offer
		if offer then
			local name, _, quality = GetItemInfo(offer.item or 0)
			card.name:SetText(name or S:OfferName(offer))
			if quality then card.name:SetTextColor(GetItemQualityColor(quality)) else card.name:SetTextColor(1, 0.82, 0) end
			card.icon:SetTexture(offer.item and offer.item > 0 and GetItemIcon(offer.item) or "Interface\\Icons\\INV_Misc_Note_02")
			card.price:SetText(Price(offer))
			card.old:SetText(offer.saleDp and offer.dp or "")
			card.strike:SetShown(offer.saleDp ~= nil)
			local owned = IsOwned(offer)
			card.owned:SetShown(owned)
			card.cover:SetShown(owned)
			card.wish:SetText(S.wishlist[offer.sku] and "<3" or "")
			if offer.saleDp then
				SetAtlas(card.ribbon, "store-corner-discount-middle"); card.ribbon:Show()
			elseif bit.band(offer.flags, FLAG_NEW) ~= 0 then
				SetAtlas(card.ribbon, "store-corner-new"); card.ribbon:Show()
			elseif bit.band(offer.flags, FLAG_FEATURED + FLAG_LIMITED) ~= 0 then
				SetAtlas(card.ribbon, "store-corner-hot"); card.ribbon:Show()
			else
				card.ribbon:Hide()
			end
			card.sel:SetShown(self.state.selected == offer.sku)
			card:Show()
		else
			card:Hide()
		end
	end
	self:RefreshDetail()
end

function F:Toggle()
	if self:IsShown() then self:Hide() else self:Show() end
end

F:SetScript("OnShow", function(self)
	PlaySound("igCharacterInfoOpen")
	if #S.catalog.offers == 0 then S:Send("hello", { v = 1 }) end
	self:Refresh()
end)
F:SetScript("OnHide", function() PlaySound("igCharacterInfoClose") end)

-- keyboard: while the window is open the arrow keys move the card focus and Enter buys/delivers the focused card
-- (override bindings on hidden buttons; 3.3.5 has no keyboard propagation). Esc closes (UISpecialFrames).
local KEYS = { LEFT = -1, RIGHT = 1, UP = -COLUMNS, DOWN = COLUMNS }
for key, move in pairs(KEYS) do
	local b = CreateFrame("Button", "BBShopKey" .. key, F)
	b:SetScript("OnClick", function()
		local focus = F.state.focus + move
		if focus < 1 then F:Page(-1); focus = focus + PER_PAGE
		elseif focus > PER_PAGE then F:Page(1); focus = focus - PER_PAGE end
		F.state.focus = focus
		local card = F.cards[focus]
		if card and card.offer then F.state.selected = card.offer.sku end
		F:Refresh()
	end)
end
local enterKey = CreateFrame("Button", "BBShopKeyENTER", F)
enterKey:SetScript("OnClick", function() if F.state.selected then F.buy:Click() end end)

local function BindKeys(on)
	if InCombatLockdown() then return end
	ClearOverrideBindings(F)
	if not on then return end
	for key in pairs(KEYS) do SetOverrideBindingClick(F, true, key, "BBShopKey" .. key) end
	SetOverrideBindingClick(F, true, "ENTER", "BBShopKeyENTER")
end
F:HookScript("OnShow", function() BindKeys(true) end)
F:HookScript("OnHide", function() BindKeys(false) end)
F.search:HookScript("OnEditFocusGained", function() BindKeys(false) end)
F.search:HookScript("OnEditFocusLost", function() if F:IsShown() then BindKeys(true) end end)

-- actions ---------------------------------------------------------------------------------------------------------
StaticPopupDialogs["BBSHOP_CONFIRM_BUY"] = {
	text = "Buy %s for %s Donation Points?",
	button1 = YES, button2 = CANCEL,
	OnAccept = function(self, sku) S:Buy(sku) end,
	timeout = 0, whileDead = 1, hideOnEscape = 1,
}
StaticPopupDialogs["BBSHOP_GIFT"] = {
	text = "Send %s as a gift. Character name:",
	button1 = ACCEPT, button2 = CANCEL,
	hasEditBox = 1,
	OnAccept = function(self, sku)
		local name = self.editBox:GetText()
		if name and name ~= "" then S:Gift(sku, name, "") end
	end,
	EditBoxOnEnterPressed = function(self)
		local parent = self:GetParent()
		local name = self:GetText()
		if name and name ~= "" then S:Gift(parent.data, name, "") end
		parent:Hide()
	end,
	timeout = 0, whileDead = 1, hideOnEscape = 1,
}

F.buy:SetScript("OnClick", function(self)
	local offer = self.offer
	if not offer then return end
	if IsOwned(offer) then
		C_VanityCollection.RequestDelivery(offer.item)
		return
	end
	local dialog = StaticPopup_Show("BBSHOP_CONFIRM_BUY", S:OfferName(offer), Price(offer))
	if dialog then dialog.data = offer.sku end
end)
F.gift:SetScript("OnClick", function(self)
	if not self.offer then return end
	local dialog = StaticPopup_Show("BBSHOP_GIFT", S:OfferName(self.offer))
	if dialog then dialog.data = self.offer.sku end
end)
F.wishButton:SetScript("OnClick", function(self)
	if self.offer then S:SetWish(self.offer.sku, not S.wishlist[self.offer.sku]) end
end)

S:On("BALANCE", function() F:Refresh() end)
S:On("CATALOG", function() F:Refresh() end)
S:On("WISHLIST", function() F:Refresh() end)
S:On("HISTORY", function() F:Refresh() end)
S:On("RESULT", function(ok, data)
	if not F:IsShown() then
		if not ok then UIErrorsFrame:AddMessage(data.message or "", 1, 0.1, 0.1) end
		return
	end
	F.receipt.title:SetText(ok and "Thank you!" or "Purchase failed")
	local offer = data.sku and S.catalog.bySku[data.sku]
	F.receipt.text:SetText(ok and ((offer and S:OfferName(offer) or "Your item") .. " is on its way.\nOrder " .. (data.orderId or ""))
		or (data.message or ""))
	F.receipt:Show()
	F:Refresh()
end)

-- micro-menu style button (128-store-main) next to the help button ------------------------------------------------
local micro = CreateFrame("Button", "BBShopMicroButton", UIParent)
micro:SetSize(28, 28)
if HelpMicroButton then
	micro:SetPoint("LEFT", HelpMicroButton, "RIGHT", 2, -10)
else
	micro:SetPoint("BOTTOMRIGHT", -260, 4)
end
micro:SetFrameStrata("MEDIUM")
micro.tex = Atlas(micro, "ARTWORK", "128-store-main")
micro.tex:SetAllPoints()
micro:SetHighlightTexture("Interface\\Buttons\\ButtonHilight-Square", "ADD")
micro:SetScript("OnClick", function() F:Toggle() end)
micro:SetScript("OnEnter", function(self)
	GameTooltip:SetOwner(self, "ANCHOR_TOP")
	GameTooltip:SetText("Shop", 1, 1, 1)
	GameTooltip:AddLine(S:HasBalance() and (S:GetDP() .. " Donation Points") or "Open the Atherion Shop", 1, 0.82, 0)
	GameTooltip:Show()
end)
micro:SetScript("OnLeave", GameTooltip_Hide)
