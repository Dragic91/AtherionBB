-- lua5.1 client/framexml/tests/test_keystone_dungeons.lua  (run from the repository root)
-- Atherion_KeystoneDungeons.lua: C_Keystones' Wailing Caverns id 2691 has no LFGDungeons row in the client (the wings
-- 3318 / 3319 do); the Weekly Keystone list must get the wings in its place and never an id without a row.
local failures = 0
local function check(name, cond)
	if not cond then
		failures = failures + 1
		print("FAIL " .. name)
	end
end

-- The client's LFGDungeons rows the list uses (patch-M): 2691 is absent.
local rows = { [2694] = "Ragefire Chasm", [2696] = "Deadmines", [3318] = "Wailing Caverns - Pit of the Fangs",
	[3319] = "Wailing Caverns - Crag of the Everliving", [2008] = "Shadowfang Keep", [270] = "The Shattered Halls" }
function GetLFGDungeonInfo(id)
	return rows[id]
end

local vanilla = { 2694, 2696, 2691, 2008 }
local tbc = { 270, 99999 }   -- 99999: an id the client has no row for
local calls = 0
C_Keystones = {}
function C_Keystones.GetTimedDungeonsForExpansion(expansion)
	calls = calls + 1
	if expansion == 0 then return vanilla end
	if expansion == 1 then return tbc end
	return nil
end

dofile("client/framexml/Atherion_KeystoneDungeons.lua")

local list = C_Keystones.GetTimedDungeonsForExpansion(0)
check("wings replace 2691 in place", table.concat(list, ",") == "2694,2696,3318,3319,2008")
for _, id in ipairs(list) do
	check("every id has an LFGDungeons row: " .. id, GetLFGDungeonInfo(id) ~= nil)
end
check("unknown id dropped", table.concat(C_Keystones.GetTimedDungeonsForExpansion(1), ",") == "270")
check("same table on repeat calls (the scroll list indexes it)", C_Keystones.GetTimedDungeonsForExpansion(0) == list)
check("no list stays no list", C_Keystones.GetTimedDungeonsForExpansion(2) == nil)
check("original consulted each call", calls == 4)

-- The original WeeklyKeystone row update: fileName must be a string for every index.
for index = 1, #list do
	local dungeonID = C_Keystones.GetTimedDungeonsForExpansion(0)[index]
	local name = GetLFGDungeonInfo(dungeonID)
	check("row " .. index .. " resolves", type(name) == "string")
end

if failures > 0 then
	print(failures .. " failure(s)")
	os.exit(1)
end
print("test_keystone_dungeons: OK")
