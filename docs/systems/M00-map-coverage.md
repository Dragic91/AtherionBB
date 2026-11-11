# M00 — Map coverage (P5.3, 2026-11-11)

Source: Map.dbc of the pristine client (374 rows, `docs/evidence/P5.3-map-dbc.tsv`) vs. the extracted DataDir
(`docs/evidence/P5.3-map-coverage.tsv`, per map: tiles, vmap files, mmap files). Extraction log summary:
`docs/evidence/P5-data.txt` (dbc 369, maps 11,890, vmaps 29,059, mmaps 8,472 / 4.6 GB, 2,610 s, exit 0).

| | complete (maps+vmaps+mmaps) | maps without vmaps/mmaps | no terrain (Map.dbc row only) |
|---|---|---|---|
| Stock id range (≤ 724) | 67 | 8 | 71 |
| Ascension-only (> 724) | 175 | 3 | 50 |

**No playable terrain map is missing data.** The 11 incomplete rows are expected:
- no vmaps because the map has no WMO buildings (normal): 616 Eye of Eternity, 625/626/627 Mid-level tests, 921 BlackDevMap,
  932 A Wrinkle in Time, 1177 SpellVisualMap;
- dev/test maps without models: 573 ExteriorTest, 605 Development Land, 606 QA_DVD;
- 169 Emerald Dream: mmaps skipped on purpose by the stock generator (`skipJunkMaps: true`,
  `src/tools/mmaps_generator/MapBuilder.cpp:947` "unused, and very large").

Ascension-only maps with terrain include the Bronzebeard world-boss arenas 880–891 (Setis, Azuregos, Kazzak, Soggoth, the
Emerald dragons, Snowgrave, Atal'zull, Kaldros — inventory C05), custom dungeons 936–941, Twin Peaks 726, Temple of
Kotmogu 998, Karazhan-related and many dev/CoA maps. Which of them were reachable on live Bronzebeard is decided per row in
M05 (P11.3). Pathing (M06) is proven in P11.2.
