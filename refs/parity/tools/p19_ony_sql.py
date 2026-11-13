"""P19-ONY: writes the generated SQL of the Onyxia attunement batch (02 npcs/objects/scripts, 03 escort paths).

usage: python3 -I p19_ony_sql.py <core pending_db_world dir>
01 (quest relations) and 04 (Ragged John) are hand-written next to these in the same directory.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from p19_ony_data import WINDSOR_WP, REGINALD_WP, KATRANA_GUID, KATRANA_POS

PREFIX = 'rev_20261119_20_bb_p19_ony_'


def npcs():
    x, y, z, o = KATRANA_POS
    return f"""-- P19-ONY 02: Lady Katrana Prestor in the throne room, the event scripts, and the BRD prison cell locks.
-- Parity rows: P19-quests.tsv 4185 (giver/ender, its objective needs Lady Prestor) and P19-gameobjects.tsv differs Data1
-- 170562-170569 (cache 699, ours 0).
-- Sources:
--  * Lady Katrana Prestor 1749 is in the live creature cache (creaturecache row 1103) and is the objective of 4185 (QST.dbc
--    objective node 5424); the 3.3.5 world has no spawn. Spawn at node 5424 X/Y, Z = the floor under it (node Z 122.58,
--    P19-ONY ground probe gap 7.33 -> 115.25; the 3.3.5 throne room floor), facing the throne room door (2.339). GUID from
--    the P19-ONY block of refs/parity/GUID-RANGES.md. Gossip flag: her advice gossip (npc_text 2693-2696, npccache rows
--    153-156) completes 4185 (gossip flag added; she keeps the questgiver flag, ender of 396 in our DB).
--  * ScriptNames: the event scripts of this batch (src/server/scripts/EasternKingdoms/BlackrockMountain/BlackrockDepths/
--    brd_jail_break.cpp, src/server/scripts/EasternKingdoms/zone_stormwind_great_masquerade.cpp). Squire Rowe's SmartAI
--    held only an emote reply with an empty text (smart_scripts 17804 id 0) and is replaced by the script.
--  * BRD prison Cell Door 170562-170569: Data1 (lock) 699 from the live gameobject cache (rows 5657-5664): Prison Cell Key
--    11140 or Lockpicking 250 (Lock.dbc 699).
DELETE FROM `creature` WHERE `guid` BETWEEN 12320001 AND 12320999;
INSERT INTO `creature` (`guid`, `id`, `map`, `zoneId`, `areaId`, `spawnMask`, `phaseMask`, `equipment_id`, `position_x`, `position_y`, `position_z`, `orientation`, `spawntimesecs`, `wander_distance`, `currentwaypoint`, `curhealth`, `curmana`, `MovementType`, `npcflag`, `unit_flags`, `dynamicflags`, `ScriptName`, `VerifiedBuild`, `CreateObject`, `Comment`) VALUES
({KATRANA_GUID}, 1749, 0, 0, 0, 1, 1, 0, {x}, {y}, {z}, {o}, 300, 0, 0, 0, 0, 0, 0, 0, 0, '', 0, 0, 'P19-ONY Lady Katrana Prestor; QST node 5424 (quest 4185), floor Z from the ground probe');

UPDATE `creature_template` SET `npcflag` = 3, `ScriptName` = 'npc_lady_katrana_prestor' WHERE `entry` = 1749;
UPDATE `creature_template` SET `AIName` = '', `ScriptName` = 'npc_marshal_windsor' WHERE `entry` = 9023;
UPDATE `creature_template` SET `AIName` = '', `ScriptName` = 'npc_dughal_stormwing' WHERE `entry` = 9022;
UPDATE `creature_template` SET `AIName` = '', `ScriptName` = 'npc_tobias_seecher' WHERE `entry` = 9679;
UPDATE `creature_template` SET `AIName` = '', `ScriptName` = 'npc_squire_rowe' WHERE `entry` = 17804;
UPDATE `creature_template` SET `AIName` = '', `ScriptName` = 'npc_reginald_windsor' WHERE `entry` = 12580;
DELETE FROM `smart_scripts` WHERE `entryorguid` = 17804 AND `source_type` = 0;

UPDATE `gameobject_template` SET `Data1` = 699 WHERE `entry` BETWEEN 170562 AND 170569;
"""


def waypoints():
    def rows(entry, wps):
        out = []
        for wp in wps:
            i, x, y, z, wait, cm, comment = wp
            src = f'cm {entry}/{cm}' if cm else 'P19-ONY probe'
            note = (comment + '; ' if comment else '') + src
            out.append(f"({entry}, {i}, {x}, {y}, {z}, {wait}, '{note}')")
        return ',\n'.join(out)
    return f"""-- P19-ONY 03: escort paths of Marshal Windsor 9023 (Jail Break! 4322) and Reginald Windsor 12580 (The Great Masquerade 6403).
-- No Bronzebeard source holds event paths (the caches carry no movement); the points are the classic emulator reconstruction
-- (cmangos mangos-classic script_waypoint 9023/12580, commit d3e2171), points on one spot merged into one stop (the
-- scripts run the waits of those stops). Every point was probed on our maps (P19-ONY ground probe, refs/parity/tools/
-- p19_ony_probe.py): BRD and the Stormwind streets are within 0.5 yd of the ground; the 3.3.5 keep stairs and throne room
-- lie ~6 yd off the classic Z, so those points take the probed floor and the stairs get two points of their own.
DELETE FROM `script_waypoint` WHERE `entry` IN (9023, 12580);
INSERT INTO `script_waypoint` (`entry`, `pointid`, `location_x`, `location_y`, `location_z`, `waittime`, `point_comment`) VALUES
{rows(9023, WINDSOR_WP)},
{rows(12580, REGINALD_WP)};
"""


if __name__ == '__main__':
    d = sys.argv[1]
    for name, body in (('02_npcs_scripts_cells', npcs()), ('03_escort_paths', waypoints())):
        with open(os.path.join(d, PREFIX + name + '.sql'), 'w', newline='\n') as f:
            f.write(body)
        print(name)
