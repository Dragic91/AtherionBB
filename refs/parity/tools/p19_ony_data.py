"""P19-ONY: the Alliance Onyxia attunement chain - shared data for the generators (probe, sql, scenarios).

Every value names its source:
- QST: the client's QuestSuperTrack.dbc / SuperTrack.dbc (server DataDir dbc), field 82 = turn-in node, field 2 = first
  objective node; the live Bronzebeard client data.
- CACHE: refs-data hertigservices ascension-data cachedata/by-mode/warcraft-reborn (row numbers in the decompressed TSV).
- CM: the classic emulator reconstruction cmangos/mangos-classic (sql/scriptdev2/scriptdev2.sql script_waypoint and
  src/game/AI/ScriptDevAI/scripts/eastern_kingdoms/{blackrock_depths,stormwind_city}.cpp), commit d3e2171 (2026-11-11).
  Used only where no Bronzebeard source exists (event paths and positions); Z is re-read from our map (ground probe).
"""

# Marshal Windsor 9023, quest 4322 Jail Break! (CM script_waypoint 9023, consecutive points on the same spot merged;
# the escort AI's stop ids are in brd_jail_break.cpp). (id, x, y, z, wait_ms, cm_point, comment)
WINDSOR_WP = [
    (1, 316.336, -225.528, -77.7258, 2000, 1, 'SAY_START'),
    (2, 322.96, -207.13, -77.87, 0, 2, ''),
    (3, 281.05, -172.16, -75.12, 0, 3, ''),
    (4, 272.19, -139.14, -70.61, 0, 4, ''),
    (5, 283.62, -116.09, -70.21, 0, 5, ''),
    (6, 296.18, -94.3, -74.08, 0, 6, ''),
    (7, 294.57, -93.11, -74.08, 0, 7, 'stop: Dughal cell (cm 7-9)'),
    (8, 314.31, -74.31, -76.09, 0, 10, ''),
    (9, 360.22, -62.93, -66.77, 0, 11, ''),
    (10, 383.38, -69.4, -63.25, 0, 12, ''),
    (11, 389.99, -67.86, -62.57, 0, 13, ''),
    (12, 400.98, -72.01, -62.31, 0, 14, 'SAY_EQUIPMENT_1'),
    (13, 404.22, -62.3, -63.5, 0, 15, 'stop: supply room door (cm 15-16)'),
    (14, 407.65, -51.86, -63.96, 0, 17, ''),
    (15, 403.61, -51.71, -63.92, 0, 18, 'stop: supply crate, gear, Marshal Reginald Windsor (cm 18-23)'),
    (16, 406.33, -54.87, -63.95, 0, 24, ''),
    (17, 403.86, -73.88, -62.02, 0, 25, ''),
    (18, 428.8, -81.34, -64.91, 0, 26, ''),
    (19, 557.03, -119.71, -61.83, 0, 27, ''),
    (20, 573.4, -124.39, -65.07, 0, 28, ''),
    (21, 593.91, -130.29, -69.25, 0, 29, ''),
    (22, 593.21, -132.16, -69.25, 0, 30, 'stop: Jaz + Ograbisi cell (cm 30-32)'),
    (23, 622.81, -135.55, -71.92, 0, 33, ''),
    (24, 634.68, -151.29, -70.32, 0, 34, ''),
    (25, 635.06, -153.25, -70.32, 0, 35, 'stop: Shill Dinger cell (cm 35-38)'),
    (26, 655.25, -172.39, -73.72, 0, 39, ''),
    (27, 654.79, -226.3, -83.06, 0, 40, ''),
    (28, 622.85, -268.85, -83.96, 0, 41, ''),
    (29, 579.45, -275.56, -80.44, 0, 42, ''),
    (30, 561.19, -266.85, -75.59, 0, 43, ''),
    (31, 547.91, -253.92, -70.34, 0, 44, ''),
    (32, 549.2, -252.4, -70.34, 0, 45, 'stop: Crest Killer cell (cm 45-47)'),
    (33, 555.33, -269.16, -74.4, 0, 48, ''),
    (34, 554.31, -270.88, -74.4, 0, 49, 'stop: Tobias cell (cm 49-51)'),
    (35, 536.1, -249.6, -67.47, 0, 52, ''),
    (36, 520.94, -216.65, -59.28, 0, 53, ''),
    (37, 505.99, -148.74, -62.17, 0, 54, ''),
    (38, 484.21, -56.24, -62.43, 0, 55, ''),
    (39, 470.39, -6.01, -70.1, 0, 56, ''),
    (40, 452.45, 29.85, -70.37, 16500, 57, 'end: SAY_FREE_1/2, quest event, leaves (cm 57-58)'),
]

# Reginald Windsor 12580, quest 6403 The Great Masquerade (CM script_waypoint 12580; 26/27 merged).
REGINALD_WP = [
    (1, -8997.63, 486.402, 96.622, 0, 1, 'gate: summon royal guards, Jonathan rides in'),
    (2, -8971.08, 507.541, 96.349, 1000, 2, 'stop: General Marcus Jonathan dialogue'),
    (3, -8953.17, 518.537, 96.355, 0, 3, ''),
    (4, -8936.33, 501.777, 94.066, 0, 4, 'guards start saluting'),
    (5, -8922.52, 498.45, 93.869, 0, 5, ''),
    (6, -8907.64, 509.941, 93.84, 0, 6, ''),
    (7, -8925.26, 542.51, 94.274, 0, 7, ''),
    (8, -8832.28, 622.285, 93.686, 0, 8, ''),
    (9, -8824.8, 621.713, 94.084, 0, 9, ''),
    (10, -8796.46, 590.922, 97.466, 0, 10, ''),
    (11, -8769.85, 607.883, 97.118, 0, 11, ''),
    (12, -8737.14, 574.741, 97.398, 0, 12, 'reset Jonathan'),
    (13, -8746.27, 563.446, 97.399, 0, 13, ''),
    (14, -8745.5, 557.877, 97.704, 0, 14, ''),
    (15, -8730.95, 541.477, 101.12, 0, 15, ''),
    (16, -8713.16, 520.692, 97.227, 0, 16, ''),
    (17, -8677.09, 549.614, 97.438, 0, 17, ''),
    (18, -8655.72, 552.732, 96.941, 0, 18, ''),
    (19, -8641.68, 540.516, 98.972, 0, 19, ''),
    (20, -8620.08, 520.12, 102.812, 0, 20, ''),
    (21, -8591.09, 492.553, 104.032, 0, 21, ''),
    (22, -8562.45, 463.583, 104.517, 0, 22, ''),
    (23, -8548.63, 467.38, 104.517, 1000, 23, 'stop: before the keep, gossip "I am ready"'),
    # The 3.3.5 keep stairs and throne room lie ~6 yd off the classic Z: two points on the stairs (halfway and three
    # quarters from cm 23 to cm 24) and the floor Z from the P19-ONY ground probe (probe-1/probe-2).
    (24, -8518.2, 429.41, 105.57, 0, 0, 'stairs foot (probe ground 105.57)'),
    (25, -8502.99, 410.42, 115.69, 0, 0, 'stairs top (probe ground 115.69)'),
    (26, -8487.77, 391.44, 115.84, 0, 24, 'cm z 108.386, probe ground 115.84'),
    (27, -8455.95, 351.225, 115.25, 0, 25, 'cm z 120.88, probe ground 115.25'),
    (28, -8446.87, 339.904, 115.25, 1000, 26, 'stop: throne room (cm 26-27; cm z 121.33, probe ground 115.25)'),
]

# Other event points (map 0) used by zone_stormwind_great_masquerade.cpp.
SW_POINTS = {
    'windsor_spawn': (-9145.68, 373.79, 90.64),       # CM aWindsorSpawnLoc
    'windsor_ride_in': (-9050.39, 443.55, 93.05),     # CM aWindsorMoveLoc
    'gate_guard_0': (-8968.510, 512.556, 96.352),     # CM aGuardLocations
    'gate_guard_1': (-8969.780, 515.012, 96.593),
    'gate_guard_2': (-8972.410, 518.228, 96.594),
    'gate_guard_3': (-8965.170, 508.565, 96.352),
    'gate_guard_4': (-8962.960, 506.583, 96.593),
    'gate_guard_5': (-8961.080, 503.828, 96.593),
    'jonathan_gate': (-8967.960, 510.008, 96.351),     # CM aMoveLocations[0]
    'guard_kneel_0': (-8959.440, 505.424, 96.595),     # CM aMoveLocations[1..4]
    'guard_kneel_1': (-8957.670, 507.056, 96.595),
    'guard_kneel_2': (-8970.680, 519.252, 96.595),
    'guard_kneel_3': (-8969.100, 520.395, 96.595),
    'jonathan_kneel': (-8974.590, 516.213, 96.590),    # CM aMoveLocations[5]
    'bolvar_help': (-8448.690, 337.074, 121.330),      # CM aMoveLocations[7]
    'bolvar_kneel': (-8448.279, 338.398, 121.329),     # CM aMoveLocations[8]
    'prestor_node': (-8439.81, 334.52, 122.58),        # QST 4185 objective node 5424
}

# Lady Katrana Prestor 1749 spawn: QST node 5424 (objective of 4185) on the floor (probe), facing the throne room door.
KATRANA_GUID = 12320001
KATRANA_POS = (-8439.81, 334.52, 115.25, 2.339)   # x/y QST node 5424; z = node 122.58 - probe gap 7.33; facing the door
THRONE_GUARD_OFFSETS = [(-7.0, 0.0), (-6.0, 4.0), (0.0, 6.0), (6.0, 0.0)]   # probe-2: all on the 115.25 floor
