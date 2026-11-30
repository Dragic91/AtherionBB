-- Atherion: the Mythic+ tab ("Dungeons" list of the Weekly Keystone frame) stopped after Ragefire Chasm and Deadmines
-- with "Ascension_WeeklyKeystone.lua:107: attempt to concatenate local 'fileName' (a nil value)" on both the 32-bit and
-- the 64-bit client (coordinator, 2026-11-30). C_Keystones.lua (patch-B) lists Wailing Caverns as LFG dungeon 2691,
-- which the client's LFGDungeons.dbc (patch-M) does not have: that table and TimedDungeons.dbc carry Wailing Caverns as
-- the two wings 3318 "Pit of the Fangs" and 3319 "Crag of the Everliving" (the server's timed list,
-- mod-coa-mythic-plus, comes from TimedDungeons.dbc). GetLFGDungeonInfo(2691) returns nothing, so the row's texture is
-- nil. This maps 2691 to the two wings in place and drops any id the client has no LFGDungeons row for, so a later
-- data change cannot break the list again. C_Keystones.lua stays unchanged.
-- Our own code, shipped in Data\patch-ZYBB.MPQ as Interface\FrameXML\Atherion_KeystoneDungeons.lua (last in
-- FrameXML.toc, after Util\C_Keystones.lua).

local REPLACED = {
    [2691] = { 3318, 3319 }, -- Wailing Caverns -> its two Mythic+ wings
}

local getTimed = C_Keystones and C_Keystones.GetTimedDungeonsForExpansion
local fixed = {}

if type(getTimed) == "function" then
    function C_Keystones.GetTimedDungeonsForExpansion(expansion)
        local list = getTimed(expansion)
        if type(list) ~= "table" then
            return list
        end

        local out = fixed[list]
        if not out then
            out = {}
            for _, dungeonID in ipairs(list) do
                for _, id in ipairs(REPLACED[dungeonID] or { dungeonID }) do
                    if GetLFGDungeonInfo(id) then
                        out[#out + 1] = id
                    end
                end
            end
            fixed[list] = out
        end

        return out
    end
end
