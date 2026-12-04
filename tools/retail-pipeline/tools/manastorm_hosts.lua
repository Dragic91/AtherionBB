-- ManastormHosts.lua: the retail frames that carry Ascension's Manastorm pieces (docs/manastorm/MANASTORM_SERVER_PORT.md section 9,
-- the table of frames decided one by one). Written for the port, not Ascension's: each block is the bridge between one of
-- Ascension's pieces (the add-on's own frames, or the pieces manastorm_ui_bridge.py carries from Ascension's FrameXML) and the retail
-- frame that carries it, and names the Ascension code whose part it takes. It is the last file of the built-in add-on and runs in the
-- 3.3.5 scope with it, after the add-on's frames exist. Packed by manastorm_pack.py.
--
-- The two CVars Ascension's notification system reads (ToastContainer.lua:11, ToastMixin.lua): Ascension registers them saved
-- (GameCVars.lua:18-19, defaults "1" and "3"); here for the session, when the client has not got them.
for cvar, value in pairs({ showLootToasts = "1", lootToastMaximum = "3" }) do
    if not C_CVar.GetCVar(cvar) then
        C_CVar.RegisterCVar(cvar, value)
    end
end

-- Host 1, StaticPopup: the three dialogs are entries of retail's StaticPopupDialogs (manastorm_ui_bridge.py, kind "host"), shown by
-- retail's StaticPopup_Show. Main's decisions of 2026-11-08 (the layout check):
--   - MANASTORM_FAILED's second button (DEATH_RECAP) opened Ascension's death recap (StaticPopup.lua:379-383, AscensionUI.DeathRecap),
--     which is not ported: the button is not shown.
--   - Ascension's leave box (ManastormLeaveFrame, LeaveActivityTemplate at UIParent TOP (0, -180)) would cover our DebuffFrame: it is a
--     dialog of retail's StaticPopup like the other three, with its text (MANASTORM_COMPLETE) and its button (LEAVE_THE_MANASTORM,
--     whose click is the box's own: ManastormLeaveMixin:OnClick, ManastormUtil.ShowLeaveManastormDialog). It shows when the box would
--     (ManastormLeaveMixin:ShouldShow: in a solo run, dead); the box itself is never shown.
if StaticPopupDialogs.MANASTORM_FAILED then
    StaticPopupDialogs.MANASTORM_FAILED.button2 = nil
    StaticPopupDialogs.MANASTORM_FAILED.OnButton2 = nil
end

StaticPopupDialogs.MANASTORM_LEAVE_RUN = {
    text = MANASTORM_COMPLETE,
    button1 = LEAVE_THE_MANASTORM,
    OnAccept = function()
        ManastormUtil.ShowLeaveManastormDialog()
        return true   -- the box stays while its condition holds, as Ascension's did
    end,
    timeout = 0,
    whileDead = 1,
    hideOnEscape = false,
}

if ManastormLeaveFrame then
    local box = ManastormLeaveFrame
    box:Hide()
    box.Update = function(self)
        if self:ShouldShow() then
            StaticPopup_Show("MANASTORM_LEAVE_RUN")
        else
            StaticPopup_Hide("MANASTORM_LEAVE_RUN")
        end
    end
end

-- Host 2: retail's queue status button carries Ascension's minimap eye and its Leave entry. Ascension shows its eye while in a run
-- (Minimap.lua:233-246, MiniMapLFG_UpdateIsShown) and its eye's menu ends with a "The Manastorm" title and "Leave the Manastorm",
-- disabled unless C_Manastorm.CanLeave() (Minimap.lua:346-358). Here the retail eye is shown while in a run, and its menu
-- (MENU_QUEUE_STATUS_FRAME, retail's QueueStatusButtonMixin:ShowContextMenu) gets the same two lines.
if QueueStatusFrame and QueueStatusButton then
    hooksecurefunc(QueueStatusFrame, "Update", function()
        if C_Manastorm.IsInManastorm() then
            QueueStatusButton:Show()
        end
    end)

    if Menu and Menu.ModifyMenu then
        Menu.ModifyMenu("MENU_QUEUE_STATUS_FRAME", function(owner, rootDescription)
            if not C_Manastorm.IsInManastorm() then
                return
            end

            rootDescription:CreateTitle(THE_MANASTORM)
            local leave = rootDescription:CreateButton(LEAVE_THE_MANASTORM, function()
                ManastormUtil.ShowLeaveManastormDialog()
            end)
            leave:SetEnabled(C_Manastorm.CanLeave())
        end)
    end

    local eye = CreateFrame("Frame")
    eye:RegisterEvent("ACTIVE_MANASTORM_UPDATED")
    eye:SetScript("OnEvent", function()
        QueueStatusFrame:Update()
    end)
end

-- Host 5: retail's objective tracker carries ManastormObjectiveTracker as a module at its top (as retail's scenario and boss blocks
-- are), in place of Ascension's own place at UIParent TOPRIGHT (-230, -150), which would cover our debuffs. The module is a frame
-- of retail's module interface (ObjectiveTrackerContainerMixin:Update: Update, GetContentsHeight, IsTruncated, uiOrder, leftMargin)
-- holding Ascension's tracker as it is: its own layout (title, sub text, chest, link icons) stays Ascension's.
if ObjectiveTrackerFrame and ObjectiveTrackerFrame.AddModule and ManastormObjectiveTracker then
    local tracker = ManastormObjectiveTracker
    local module = CreateFrame("Frame", "ManastormObjectiveTrackerModule", ObjectiveTrackerFrame)
    module.uiOrder = 0
    module.leftMargin = 0
    module.contentsHeight = 0

    function module:SetContainer(container)
        self.parentContainer = container
    end

    function module:Update()
        -- Ascension's tracker is 261 wide (ObjectiveTrackerBase), retail's 260: it takes its host's width, so it stands inside it
        local width = self.parentContainer and self.parentContainer:GetWidth() or 0
        if width > 0 then tracker:SetWidth(width) end
        local shown = tracker:IsShown()
        self.contentsHeight = shown and tracker:GetHeight() or 0
        self:SetSize(tracker:GetWidth(), math.max(self.contentsHeight, 1))
        self:SetShown(shown)
        return self.contentsHeight, false
    end

    function module:GetContentsHeight()
        return self.contentsHeight
    end

    function module:IsTruncated()
        return false
    end

    function module:MarkDirty()
        local container = self.parentContainer
        if container and container.MarkDirty then
            container:MarkDirty()
            -- a container with nothing to show has hidden itself (ObjectiveTrackerContainerMixin:Update) and updates no more: the
            -- tracker coming back (a run entered again) updates it now, so it shows again
            if not container:IsShown() and container.Update then
                container:Update()
            end
        end
    end

    function module:MatchesTag()
        return false
    end

    function module:EnumerateActiveBlocks()
        return nop
    end

    tracker:SetParent(module)
    tracker:ClearAllPoints()
    tracker:SetPoint("TOPLEFT", module, "TOPLEFT")

    -- shown or hidden by Ascension's code (its own flag: with the module hidden, OnShow would never fire)
    hooksecurefunc(tracker, "Show", function() module:MarkDirty() end)
    hooksecurefunc(tracker, "Hide", function() module:MarkDirty() end)
    hooksecurefunc(tracker, "SetShown", function() module:MarkDirty() end)
    tracker:HookScript("OnSizeChanged", function() module:MarkDirty() end)
    ObjectiveTrackerFrame:AddModule(module)
end

-- Host 6: retail's alert system carries Manastorm's level toast. Ascension stacks its toasts in ToastContainer at UIParent BOTTOM
-- (0, 100) (ToastContainer.xml), over our action bars; here the container stands in retail's alert stack (AlertFrame, an
-- auto-anchored member as retail's own contained frames are: AlertFrameAutoAnchoredMixin), shown while a toast is up, as high as
-- its toasts, so retail's alerts rise above it. The toasts, their art and animations stay Ascension's (ManastormToastTemplate).
if AlertFrame and AlertFrame.AddAutoAnchoredSubSystem and ToastContainer then
    local container = ToastContainer

    function container:SetAlertContainer(alertContainer)
        self.alertContainer = alertContainer
    end

    function container:GetAlertContainer()
        return self.alertContainer
    end

    local function fit()
        local count = #container.activeToasts
        container:SetHeight(count > 0 and count * 106 or 1)
        container:SetShown(count > 0)
        AlertFrame:UpdateAnchors()
    end

    -- after a toast is added; after one completes (ToastContainerMixin:OnNotificationComplete is registered by reference at OnLoad,
    -- ToastContainer.lua:5: it is not hooked but followed, a frame later, once the container has let the toast go)
    hooksecurefunc(container, "AddToast", fit)
    EventRegistry:RegisterCallback("ToastNotification.Complete", function() C_Timer.After(0, fit) end, {})
    AlertFrame:AddAutoAnchoredSubSystem(container)
    fit()
end

-- The queue's window: our Group Finder carries it (main's decision of 2026-11-08: Ascension's 860-wide window, drawn as it is in the
-- left slot, would cover our BuffFrame and DebuffFrame at 1920x1080). "The Manastorm" is an entry of retail's Group Finder (a button
-- of retail's own GroupFinderGroupButtonTemplate, below the category buttons our realm shows), and its panel, where retail's category
-- panels stand (LFDParentFrame's place: TOPLEFT 224, 0, 338x428), holds Ascension's content panel (AscensionLFGFrame.Content, with
-- the queue in it) at the Group Finder's size. Ascension's standalone window is never shown. What the queue asks of its window
-- (ManastormQueue.lua:19-23: its icon and title, and a width of 860) is answered by the Group Finder: the icon and title are
-- PVEFrame's while the panel shows, the width stays the Group Finder's.
if GroupFinderFrame and PVEFrame and AscensionLFGFrame and AscensionLFGFrame.Content and ManastormQueueFrame then
    local panel = CreateFrame("Frame", "ManastormGroupFinderPanel", GroupFinderFrame)
    panel:SetSize(338, 428)
    panel:SetPoint("TOPLEFT", GroupFinderFrame, "TOPLEFT", 224, 0)
    panel:Hide()
    panel.BASE_HEIGHT = 428
    panel.SetSize = function() end                 -- the queue's SetSize(860, ...) of its window: the Group Finder's size stays
    panel.portrait = { SetPortraitTexture = function(_, icon) PVEFrame:SetPortraitToAsset(icon) end }
    panel.TitleText = { SetText = function(_, text) PVEFrame:SetTitle(text) end }

    -- Ascension laid the queue out for its content panel in the 860-wide window (860 - 216 - 4 = 640 wide, 428 - 23 - 4 = 401 tall);
    -- squeezed into the 338-wide panel its right column ran over its left (main's screenshot check, 2026-11-08). The content keeps
    -- Ascension's size and layout and is scaled to the panel's width, centred in its height (main: scale or reflow inside the panel,
    -- never a wider Group Finder).
    local content = AscensionLFGFrame.Content
    content:SetParent(panel)
    content:ClearAllPoints()
    content:SetSize(640, 401)
    content:SetScale(338 / 640)
    content:SetPoint("LEFT", panel, "LEFT", 0, 0)

    local entry = CreateFrame("Button", "ManastormGroupFinderButton", GroupFinderFrame, "GroupFinderGroupButtonTemplate")
    entry.name:SetText(THE_MANASTORM)
    entry.icon:SetTexture("Interface\\LFGFrame\\lfgicon-arcanevaults")

    local function setSelected(selected)
        entry.bg:SetTexCoord(0.00390625, 0.87890625, selected and 0.59179688 or 0.75195313, selected and 0.66992188 or 0.83007813)
    end

    local function place()
        local last
        for i = 1, 4 do
            local button = GroupFinderFrame["groupButton" .. i]
            if button and button:IsShown() and button:GetNumPoints() > 0 then last = button end
        end
        entry:ClearAllPoints()
        entry:SetPoint("TOP", last or GroupFinderFrame, last and "BOTTOM" or "TOP", 0, -30)
        -- at the category buttons' own level: made later than they were, it otherwise stood under PVEFrame's left inset
        local first = GroupFinderFrame.groupButton1
        if first then entry:SetFrameLevel(first:GetFrameLevel()) end
        local canUse = C_Config.GetBoolConfig("CONFIG_MANASTORM_ENABLED") and UnitLevel("player") >= 10
        entry:SetEnabled(canUse and true or false)
        entry.icon:SetDesaturated(not canUse)
    end

    entry:SetScript("OnClick", function()
        if GroupFinderFrame.selection and GroupFinderFrame.selection ~= panel then
            GroupFinderFrame.selection:Hide()
        end
        for i = 1, 4 do
            local button = GroupFinderFrame["groupButton" .. i]
            if button then button.bg:SetTexCoord(0.00390625, 0.87890625, 0.75195313, 0.83007813) end
        end
        setSelected(true)
        panel:Show()
    end)

    -- retail's code calls these from retail's globals: the hooks go there (a retail function's environment is that table; a hook
    -- written from the 3.3.5 scope by name alone would land in the scope, which retail's code never reads)
    local retailGlobals = getfenv(PVEFrame_ShowFrame)
    hooksecurefunc(retailGlobals, "GroupFinderFrame_ShowGroupFrame", function()
        panel:Hide()
        setSelected(false)
    end)
    hooksecurefunc(retailGlobals, "GroupFinderFrame_EvaluateButtonVisibility", place)
    panel:SetScript("OnHide", function()
        PVEFrame:SetPortraitAtlasRaw("groupfinder-eye-frame")
        PVEFrame:SetTitle(GROUP_FINDER)
    end)
    PVEFrame:HookScript("OnHide", function() panel:Hide() setSelected(false) end)
    place()

    -- the queue closes its window on a successful enter or leave (ManastormQueue.lua:78, 86: HideUIPanel(AscensionLFGFrame)): in the
    -- scope only, that closes the Group Finder when it shows the queue
    local hideUIPanel = HideUIPanel
    rawset(_G, "HideUIPanel", function(frame, ...)
        if frame == AscensionLFGFrame then
            if panel:IsVisible() then hideUIPanel(PVEFrame) end
            return
        end
        return hideUIPanel(frame, ...)
    end)
end

-- Host 3: retail's character stats pane carries Ascension's four Manastorm lines (Ascension_CharacterFrame's stats panel, category
-- THE_MANASTORM, StatsPanel.lua:231-237): a category of retail's PAPERDOLL_STATCATEGORIES with its own category frame of retail's
-- template. Main's decision of 2026-11-08: four lines ran past the bottom of our pane (round 17), so the four values are ONE line in
-- retail's stat line style, "The Manastorm: 7 · 3 · 4 · 5" (Solo, Duo, Trio, Group), zeros shown as Ascension shows them; its
-- tooltip names each value with Ascension's label text (HIGHEST_SOLO_MANASTORM_LEVEL ...). The values are Ascension's:
-- PaperDollFrame_Set{Solo,Duo,Trio,Group}Manastorm (PaperDollFrame.lua:3269-3310) read C_Manastorm.GetMaxCompletedLevels(unit)'s
-- second to fifth values, 0 for none.
if CharacterStatsPane and PAPERDOLL_STATCATEGORIES and PAPERDOLL_STATINFO then
    local category = CreateFrame("Frame", nil, CharacterStatsPane, "CharacterStatFrameCategoryTemplate")
    category.titleText = THE_MANASTORM
    category.Title:SetText(THE_MANASTORM)
    CharacterStatsPane.ManastormCategory = category

    local labels = { HIGHEST_SOLO_MANASTORM_LEVEL, HIGHEST_DUO_MANASTORM_LEVEL, HIGHEST_TRIO_MANASTORM_LEVEL, HIGHEST_GROUP_MANASTORM_LEVEL }

    PAPERDOLL_STATINFO.MANASTORM_BEST_LEVELS = {
        updateFunc = function(statFrame, unit)
            local values, lines = {}, {}
            for i = 1, 4 do
                values[i] = select(i + 1, C_Manastorm.GetMaxCompletedLevels(unit)) or 0
                lines[i] = format(STAT_FORMAT, labels[i]) .. " " .. values[i]
            end
            PaperDollFrame_SetLabelAndText(statFrame, THE_MANASTORM, table.concat(values, " · "), false, values[1])
            statFrame.tooltip = HIGHLIGHT_FONT_COLOR_CODE .. THE_MANASTORM .. FONT_COLOR_CODE_CLOSE
            statFrame.tooltip2 = table.concat(lines, "\n")
            statFrame:Show()
        end,
    }

    table.insert(PAPERDOLL_STATCATEGORIES, { categoryFrame = "ManastormCategory", stats = { { stat = "MANASTORM_BEST_LEVELS" } } })
end

-- Host 4: retail's world map carries Ascension's two vendor pins (Millhouse Manastorm in Orgrimmar and Stormwind, GameObjectPOIs.lua:
-- 2052-2081: DB_MapPOI "manastorm-orgrimmar" and "manastorm-stormwind", world positions on continents 1 and 0, atlas adventures-32x32,
-- hidden on continent maps). A data provider of retail's map canvas whose pins are retail's own BaseMapPoiPinTemplate (the base of
-- retail's POI pins, SharedMapPoiTemplates.xml), so retail's code makes them (MapCanvasMixin:AcquirePin); AreaPOIPinTemplate's pool
-- is retail's area-POI provider's, which releases every pin of its template on each refresh. Ascension's POIs carry HasTooltip: each
-- pin shows its name and description in a tooltip (BaseMapPoiPinMixin:CheckShowTooltip), as well as retail's area label.
-- Ascension shows these two only while game event 411 is active (EventRequired, MapPoiPin.lua:49-60, GameEventUtil.IsEventActive);
-- what event 411 is remains UNVERIFIED. Main's decision of 2026-11-08: a pin shows while its vendor's spawn exists on the realm,
-- which on our realm is permanent. The client has no source for a realm spawn: our map's own points of interest are AreaPOI.dbc's
-- landmarks and their world states (MapApi.cpp, Landmarks), neither names these vendors, and a creature reaches the client only
-- within sight. So the pins show always: a deviation, recorded.
if WorldMapFrame and WorldMapFrame.AddDataProvider and MapCanvasDataProviderMixin then
    local vendors = {
        { continent = 1, x = 1583.474243, y = -4395.760254 },
        { continent = 0, x = -8889.685547, y = 587.402649 },
    }
    local provider = CreateFromMixins(MapCanvasDataProviderMixin)

    function provider:RefreshAllData()
        local map = self:GetMap()
        if self.pins then
            for _, pin in ipairs(self.pins) do
                if pin.pinTemplate then map:RemovePin(pin) end
            end
        end
        self.pins = {}
        local mapID = map:GetMapID()
        local info = mapID and C_Map.GetMapInfo(mapID)
        if not info or info.mapType == Enum.UIMapType.Continent or info.mapType == Enum.UIMapType.World or info.mapType == Enum.UIMapType.Cosmic then
            return
        end
        for _, vendor in ipairs(vendors) do
            local onMap, position = C_Map.GetMapPosFromWorldPos(vendor.continent, CreateVector2D(vendor.x, vendor.y), mapID)
            if onMap == mapID and position then
                local x, y = position:GetXY()
                if x >= 0 and x <= 1 and y >= 0 and y <= 1 then
                    local pin = map:AcquirePin("BaseMapPoiPinTemplate", {
                        name = MINIMAP_TRACKING_MANASTORM,
                        description = MINIMAP_TRACKING_MANASTORM_DESC,
                        atlasName = "adventures-32x32",
                        position = position,
                        dataProvider = self,
                    })
                    pin.UseTooltip = function() return true end
                    self.pins[#self.pins + 1] = pin
                end
            end
        end
    end

    -- AreaPOIPinMixin:GetHighlightType asks its provider for the bounty board's (AreaPOIDataProvider.lua:149): none here
    function provider:GetBountyInfo()
        return nil
    end

    provider.RemoveAllData = function(self)
        local map = self:GetMap()
        if self.pins then
            for _, pin in ipairs(self.pins) do
                if pin.pinTemplate then map:RemovePin(pin) end
            end
        end
        self.pins = {}
    end

    WorldMapFrame:AddDataProvider(provider)
    rawset(_G, "ManastormVendorPinProvider", provider)   -- in the scope, for the tests
end
