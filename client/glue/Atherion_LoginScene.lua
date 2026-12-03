-- Atherion login scene: the Battle for Azeroth login model (owner decision D-045) behind the Atherion login UI.
LoginScene = CreateFrame("Frame", nil, AccountLogin)
LoginScene:SetAllPoints(GlueParent)
LoginScene:SetFrameStrata("LOW")

LoginScreenBlend = AccountLogin:CreateTexture(nil, "OVERLAY")
LoginScreenBlend:SetTexture(0, 0, 0, 1)
LoginScreenBlend:SetAllPoints(GlueParent)
LoginScreenBlend:SetAlpha(1)

local SCENE = {
	model = "Interface\\Glues\\Models\\UI_MainMenu_BattleForAzeroth\\ui_mainmenu_battleforazeroth.m2",
	music = "Sound\\Music\\BattleForAzeroth\\mus_80_beforethestorm_maintitle.mp3",
	musicLength = 677.2,
	fadeIn = 1.6,
}

local stage = CreateFrame("ModelFFX", nil, LoginScene)
stage:SetAllPoints(LoginScene)

local clock, loaded, musicAt = 0, false, nil

function LoginScreen_OnUpdate(self, dt)
end

-- Driven from the UI frame: the scene frame's own OnUpdate is not called reliably while models load.
local driver = CreateFrame("Frame", nil, AccountLoginUI)
driver:SetScript("OnUpdate", function(self, dt)
	if not loaded then
		loaded = true
		stage:SetModel(SCENE.model)
		stage:SetCamera(0)
		stage:SetSequence(0)
	end
	clock = clock + dt
	local f = math.min(1, clock / SCENE.fadeIn)
	LoginScreenBlend:SetAlpha(1 - f * f * (3 - 2 * f))
	if AccountLogin:IsShown() then
		if not musicAt then musicAt = clock end
		if clock >= musicAt then
			StopMusic()
			PlayMusic(SCENE.music)
			musicAt = clock + SCENE.musicLength + 2
		end
	end
end)

local FONT = "Fonts\\AtherionUI-Regular.ttf"
local FONT_MED = "Fonts\\AtherionUI-Medium.ttf"
local FONT_BOLD = "Fonts\\AtherionUI-SemiBold.ttf"
local WHITE = "Interface\\Buttons\\WHITE8X8"
local GOLD = { 0.95, 0.77, 0.45 }
local GOLD_HI = { 1.0, 0.88, 0.62 }
local INK = { 0.94, 0.91, 0.85 }
local THIN = "\226\128\137"

local function Track(text, gap)
	text = string.upper(text or "")
	local out = {}
	for ch in string.gmatch(text, ".") do
		out[#out + 1] = (ch == " ") and (THIN .. THIN .. THIN) or ch
	end
	return table.concat(out, gap or THIN)
end

local function Tex(parent, layer, r, g, b, a)
	local t = parent:CreateTexture(nil, layer)
	t:SetTexture(WHITE)
	t:SetVertexColor(r, g, b, a or 1)
	return t
end

local function Strip(frame)
	for _, r in ipairs({ frame:GetRegions() }) do
		if r:GetObjectType() == "Texture" then
			r:SetTexture(nil)
			r:Hide()
		end
	end
end

local tweens = {}
local function Tween(obj, delay, dur, fn)
	tweens[#tweens + 1] = { obj = obj, t = -delay, d = dur, fn = fn }
	fn(obj, 0)
end

local function EaseOut(k)
	return 1 - (1 - k) ^ 3
end

local function Reveal(frame, delay, dy)
	local p, rel, rp, x, y = frame:GetPoint(1)
	Tween(frame, delay, 0.7, function(f, k)
		local e = EaseOut(k)
		f:SetAlpha(e)
		if p then
			f:ClearAllPoints()
			f:SetPoint(p, rel, rp, x, y - (dy or 10) * (1 - e))
		end
	end)
end

local function SkinField(eb, labelText)
	eb:SetBackdrop(nil)
	if not AtherionEditFont then
		CreateFont("AtherionEditFont")
		AtherionEditFont:SetFont(FONT, 15)
		AtherionEditFont:SetTextColor(INK[1], INK[2], INK[3])
	end
	eb:SetFontObject(AtherionEditFont)
	eb:SetTextColor(INK[1], INK[2], INK[3])
	eb:SetTextInsets(2, 2, 0, 0)
	eb:SetSize(300, 34)
	for _, r in ipairs({ eb:GetRegions() }) do
		if r:GetObjectType() == "FontString" and r ~= _G[eb:GetName() .. "Fill"] and r:GetDrawLayer() == "BACKGROUND" then
			r:Hide()
		end
	end
	local fill = _G[eb:GetName() .. "Fill"]
	if fill then fill:SetAlpha(0) end
	local label = eb:CreateFontString(nil, "OVERLAY")
	label:SetFont(FONT_MED, 10)
	label:SetPoint("BOTTOMLEFT", eb, "TOPLEFT", 2, 2)
	label:SetText(Track(labelText))
	label:SetTextColor(INK[1], INK[2], INK[3], 0.78)
	local base = Tex(eb, "BORDER", 1, 1, 1, 0.22)
	base:SetHeight(1)
	base:SetPoint("BOTTOMLEFT", eb, "BOTTOMLEFT", 0, 0)
	base:SetPoint("BOTTOMRIGHT", eb, "BOTTOMRIGHT", 0, 0)
	local glow = Tex(eb, "ARTWORK", GOLD[1], GOLD[2], GOLD[3], 1)
	glow:SetHeight(2)
	glow:SetPoint("BOTTOM", eb, "BOTTOM", 0, 0)
	glow:SetWidth(0.01)
	glow:Hide()
	eb.atherionGlow, eb.atherionLabel = glow, label
	eb:SetScript("OnEditFocusGained", function(self)
		glow:Show()
		Tween(glow, 0, 0.28, function(g, k) g:SetWidth(math.max(0.01, 300 * EaseOut(k))) end)
		label:SetTextColor(GOLD[1], GOLD[2], GOLD[3], 1)
	end)
	eb:SetScript("OnEditFocusLost", function(self)
		glow:Hide()
		label:SetTextColor(INK[1], INK[2], INK[3], 0.78)
	end)
end

local function Frame4(parent, layer, r, g, b, a)
	local lines = {}
	for i, spec in ipairs({ { "TOPLEFT", "TOPRIGHT", nil, 1 }, { "BOTTOMLEFT", "BOTTOMRIGHT", nil, 1 }, { "TOPLEFT", "BOTTOMLEFT", 1, nil }, { "TOPRIGHT", "BOTTOMRIGHT", 1, nil } }) do
		local t = Tex(parent, layer, r, g, b, a)
		t:SetPoint(spec[1], parent, spec[1], 0, 0)
		t:SetPoint(spec[2], parent, spec[2], 0, 0)
		if spec[3] then t:SetWidth(spec[3]) end
		if spec[4] then t:SetHeight(spec[4]) end
		lines[i] = t
	end
	return lines
end

local function SkinPrimary(b)
	Strip(b)
	b:SetSize(300, 46)
	local bg = b:CreateTexture(nil, "BACKGROUND")
	bg:SetAllPoints(b)
	bg:SetTexture(WHITE)
	bg:SetGradientAlpha("VERTICAL", 0.10, 0.07, 0.03, 0.80, 0.05, 0.04, 0.03, 0.65)
	local edges = Frame4(b, "BORDER", GOLD[1], GOLD[2], GOLD[3], 0.75)
	local sheen = b:CreateTexture(nil, "ARTWORK")
	sheen:SetTexture(WHITE)
	sheen:SetPoint("TOPLEFT", b, "TOPLEFT", 1, -1)
	sheen:SetPoint("TOPRIGHT", b, "TOPRIGHT", -1, -1)
	sheen:SetHeight(22)
	sheen:SetGradientAlpha("VERTICAL", 1, 0.85, 0.55, 0, 1, 0.85, 0.55, 0.10)
	local hl = b:CreateTexture(nil, "HIGHLIGHT")
	hl:SetAllPoints(b)
	hl:SetTexture(WHITE)
	hl:SetGradientAlpha("VERTICAL", 1, 0.75, 0.35, 0.28, 1, 0.75, 0.35, 0.04)
	hl:SetBlendMode("ADD")
	local fs = b:GetFontString()
	fs:SetFont(FONT_BOLD, 13)
	fs:SetShadowOffset(0, 0)
	fs:SetTextColor(GOLD_HI[1], GOLD_HI[2], GOLD_HI[3])
	b:SetText(Track("Log In", THIN .. THIN))
	b:SetPushedTextOffset(0, -1)
	b:SetScript("OnEnter", function()
		for _, e in ipairs(edges) do e:SetVertexColor(GOLD_HI[1], GOLD_HI[2], GOLD_HI[3], 1) end
	end)
	b:SetScript("OnLeave", function()
		for _, e in ipairs(edges) do e:SetVertexColor(GOLD[1], GOLD[2], GOLD[3], 0.75) end
	end)
end

local function SkinLink(b, label)
	Strip(b)
	local fs = b:GetFontString()
	fs:SetFont(FONT_MED, 11)
	fs:SetShadowOffset(0, 0)
	fs:SetTextColor(INK[1], INK[2], INK[3], 0.62)
	b:SetText(Track(label))
	b:SetSize(fs:GetStringWidth() + 4, 20)
	b:SetScript("OnEnter", function(self) self:GetFontString():SetTextColor(GOLD_HI[1], GOLD_HI[2], GOLD_HI[3], 1) end)
	b:SetScript("OnLeave", function(self) self:GetFontString():SetTextColor(INK[1], INK[2], INK[3], 0.62) end)
end

local function SkinCheck(cb, fs, text)
	cb:SetSize(16, 16)
	if fs then
		fs:SetFont(FONT, 11)
		fs:SetTextColor(INK[1], INK[2], INK[3], 0.6)
		fs:SetText(text)
	end
end

local styled
function AtherionLogin_ApplyStyle()
	local ui = AccountLoginUI
	if not styled then
		styled = true
		local veil = ui:CreateTexture(nil, "BACKGROUND")
		veil:SetTexture(WHITE)
		veil:SetPoint("BOTTOMLEFT")
		veil:SetPoint("BOTTOMRIGHT")
		veil:SetHeight(430)
		veil:SetGradientAlpha("VERTICAL", 0.015, 0.012, 0.02, 0.88, 0.015, 0.012, 0.02, 0)
		local rule = Tex(ui, "ARTWORK", 1, 1, 1, 0.10)
		rule:SetHeight(1)
		rule:SetPoint("BOTTOMLEFT", ui, "BOTTOMLEFT", 36, 58)
		rule:SetPoint("BOTTOMRIGHT", ui, "BOTTOMRIGHT", -36, 58)
		local status = ui:CreateFontString("AtherionLoginStatus", "OVERLAY")
		status:SetFont(FONT_MED, 11)
		status:SetPoint("BOTTOMLEFT", ui, "BOTTOMLEFT", 54, 30)
		status:SetText(Track("Atherion") .. THIN .. THIN .. THIN .. "\194\183" .. THIN .. THIN .. THIN .. Track("Warcraft Reborn"))
		status:SetTextColor(INK[1], INK[2], INK[3], 0.62)
		local dot = Tex(ui, "OVERLAY", 0.45, 0.88, 0.55, 1)
		dot:SetSize(6, 6)
		dot:SetPoint("RIGHT", status, "LEFT", -10, 0)
		local halo = ui:CreateTexture(nil, "BACKGROUND")
		halo:SetTexture(WHITE)
		halo:SetPoint("TOPLEFT", ui, "TOPLEFT", 0, 0)
		halo:SetPoint("TOPRIGHT", ui, "TOPRIGHT", 0, 0)
		halo:SetHeight(320)
		halo:SetGradientAlpha("VERTICAL", 0.02, 0.015, 0.03, 0, 0.02, 0.015, 0.03, 0.42)
		local glass = CreateFrame("Frame", nil, ui)
		glass:SetSize(900, 520)
		glass:SetPoint("CENTER", ui, "BOTTOM", 0, 240)
		glass:SetFrameLevel(math.max(1, AccountLoginAccountEdit:GetFrameLevel() - 1))
		local shade = glass:CreateTexture(nil, "BACKGROUND")
		shade:SetAllPoints(glass)
		shade:SetTexture("Interface\\Glues\\Atherion\\SoftShadow")
		shade:SetAlpha(0.88)
		SkinField(AccountLoginAccountEdit, "Account")
		SkinField(AccountLoginPasswordEdit, "Password")
		SkinPrimary(AccountLoginLoginButton)
		SkinLink(OptionsButton, "Options")
		SkinLink(AccountLoginExitButton, "Quit")
		if AccountLoginCreditsButton then SkinLink(AccountLoginCreditsButton, "Credits") end
		if AccountLoginCinematicsButton then SkinLink(AccountLoginCinematicsButton, "Cinematics") end
		SkinCheck(AccountLoginSaveAccountName, AccountLoginSaveAccountNameText, "Remember account")
		SkinCheck(AccountLoginSavePassword, AccountLoginSavePasswordText, "Remember password")
		if AccountLoginRealmName then AccountLoginRealmName:Hide() end
		if AccountLoginVersion then
			AccountLoginVersion:SetFont(FONT, 10)
			AccountLoginVersion:SetTextColor(INK[1], INK[2], INK[3], 0.35)
		end
	end
	AccountLoginLogo:ClearAllPoints()
	AccountLoginLogo:SetSize(400, 200)
	AccountLoginLogo:SetPoint("TOP", ui, "TOP", 0, -26)
	AccountLoginAccountEdit:ClearAllPoints()
	AccountLoginAccountEdit:SetPoint("BOTTOM", ui, "BOTTOM", 0, 262)
	AccountLoginPasswordEdit:ClearAllPoints()
	AccountLoginPasswordEdit:SetPoint("BOTTOM", ui, "BOTTOM", 0, 200)
	AccountLoginSaveAccountName:ClearAllPoints()
	AccountLoginSaveAccountName:SetPoint("BOTTOMLEFT", AccountLoginPasswordEdit, "BOTTOMLEFT", -4, -32)
	AccountLoginSavePassword:ClearAllPoints()
	AccountLoginSavePassword:SetPoint("BOTTOMRIGHT", AccountLoginPasswordEdit, "BOTTOMRIGHT", -118, -32)
	AccountLoginLoginButton:ClearAllPoints()
	AccountLoginLoginButton:SetPoint("BOTTOM", ui, "BOTTOM", 0, 92)
	local prev
	for _, b in ipairs({ AccountLoginExitButton, AccountLoginCinematicsButton, AccountLoginCreditsButton, OptionsButton }) do
		if b and b:IsShown() then
			b:ClearAllPoints()
			if prev then
				b:SetPoint("RIGHT", prev, "LEFT", -26, 0)
			else
				b:SetPoint("BOTTOMRIGHT", ui, "BOTTOMRIGHT", -54, 25)
			end
			prev = b
		end
	end
	if AccountLoginVersion then
		AccountLoginVersion:ClearAllPoints()
		AccountLoginVersion:SetPoint("BOTTOM", ui, "BOTTOM", 0, 30)
	end
	Reveal(AccountLoginLogo, 0.5, -14)
	Reveal(AccountLoginAccountEdit, 1.3, 12)
	Reveal(AccountLoginPasswordEdit, 1.42, 12)
	Reveal(AccountLoginSaveAccountName, 1.54, 8)
	Reveal(AccountLoginSavePassword, 1.54, 8)
	Reveal(AccountLoginLoginButton, 1.66, 12)
end

local tweenFrame = CreateFrame("Frame", nil, AccountLogin)
tweenFrame:SetScript("OnUpdate", function(self, dt)
	for i = #tweens, 1, -1 do
		local w = tweens[i]
		w.t = w.t + dt
		if w.t >= 0 then
			local k = math.min(1, w.t / w.d)
			w.fn(w.obj, k)
			if k >= 1 then table.remove(tweens, i) end
		end
	end
end)

local AtherionOrigOnShow = AccountLogin_OnShow
function AccountLogin_OnShow(self)
	AtherionOrigOnShow(self)
	AtherionLogin_ApplyStyle()
end

local AtherionOrigOnHide = AccountLogin_OnHide
function AccountLogin_OnHide(self)
	StopMusic()
	musicAt = nil
	AtherionOrigOnHide(self)
end
