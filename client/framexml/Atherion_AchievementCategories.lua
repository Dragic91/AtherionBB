-- Atherion: the Achievements window (Blizzard_AchievementUI) lists every top-level category of the shared
-- Achievement_Category.dbc, including categories for content Atherion does not have. The DBC is shared by client and
-- server (CLAUDE.md 3.3), so it is not changed; this hides those categories, and their subcategories, from the
-- category list the window builds. Their achievements stay in the DBC, so a link to one still shows its tooltip.
-- Hidden only when no achievement in the category can be earned on Atherion (docs/systems/CLIENT-UI-AUDIT.md C3):
--   2001  Azzar Faire      (2002-2008)    the Faire quests, items, objects, creatures and zones are not on Atherion
--   15141 Brawler's Guild  (15142-15151)  no Brawler's Guild opponents, Bloody Coins or criteria data
--   80000 Felforged        (79999, 80001-80025)  Felforged mode is hidden and no trial turns it on
-- Kept on purpose: Nightmare Mode (trial 61 turns Nightmare on), Atherion Seasonal (stock criteria, already earned),
-- Horizontal Tier Token / PvP Progression (own-item criteria for tier and PvP items that drop on Atherion).
-- Blizzard_AchievementUI is a secure, signed addon, so it is not edited: the list builder is post-hooked with
-- hooksecurefunc once the addon has loaded.
-- Our own code, shipped in Data\patch-ZYBB.MPQ as Interface\FrameXML\Atherion_AchievementCategories.lua (FrameXML.toc).

local HIDDEN = {
    [2001] = true,     -- Azzar Faire
    [15141] = true,    -- Brawler's Guild
    [80000] = true,    -- Felforged
}

local function filter(categories)
    if type(categories) ~= "table" then
        return
    end
    for i = #categories, 1, -1 do
        local entry = categories[i]
        local parent = entry and entry.parent
        if entry and (HIDDEN[entry.id] or (type(parent) == "number" and HIDDEN[parent])) then
            tremove(categories, i)
        end
    end
end

local hooked = false
local function hook()
    if hooked or type(AchievementFrameCategories_GetCategoryList) ~= "function" then
        return
    end
    hooked = true
    hooksecurefunc("AchievementFrameCategories_GetCategoryList", filter)
    filter(ACHIEVEMENTUI_CATEGORIES)    -- in case the window already built its list
end

local watcher = CreateFrame("Frame")
watcher:RegisterEvent("ADDON_LOADED")
watcher:SetScript("OnEvent", function(self, event, name)
    if name == "Blizzard_AchievementUI" then
        hook()
        self:UnregisterEvent("ADDON_LOADED")
    end
end)
if IsAddOnLoaded and IsAddOnLoaded("Blizzard_AchievementUI") then
    hook()
end
