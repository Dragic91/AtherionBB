"""Expected creature health on this core: Creature::SelectLevel -> CreatureBaseStats::GenerateHealth
(ceil(float(BaseHealth[exp]) * float ModHealth)) then CoACreatureScaling (Scaled(value, multiplier) with the configured
World/Dungeon/Raid/MapHealth formula, CoACreatureScalingPolicy.h:317-367)."""
import math
import struct

MAP_HEALTH = {36: 2.2, 43: 2.0, 229: 4.0, 389: 3.0, 469: 5.0}  # coa.conf CoA.CreatureScaling.MapHealth
DUNGEON, RAID = 2.5, 2.2
RAIDS = {249, 309, 409, 469, 509, 531, 533}


def f32(x):
    return struct.unpack('<f', struct.pack('<f', x))[0]


def create_health(base, hm):
    return int(math.ceil(f32(float(base) * f32(hm))))


def multiplier(mapid, level, dungeon_maps):
    if mapid in MAP_HEALTH:
        return f32(MAP_HEALTH[mapid])
    if mapid in (0, 1):
        return f32(1.17 + 0.013 * level)
    if mapid in RAIDS:
        return f32(RAID)
    if mapid in dungeon_maps:
        return f32(DUNGEON)
    return None


def scaled(value, mult):
    if mult <= 0 or value == 0:
        return value
    s = float(value) * mult + 0.5
    return 1 if s < 1 else int(s)
