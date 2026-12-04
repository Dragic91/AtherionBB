"""The realm's customization rules: every choice retail lets a character of a race and sex have, with retail's terms.

  python tools/realm_customizations.py [--apply]     writes out/sql/world_atherion_customizations.sql (and runs it)

Retail's server checks a character's look against the client data it ships: a choice belongs to an option of the race
and sex's ChrModels (ChrRaceXChrModel, with its other form's: ChrRaces.UnalteredVisualRaceID), and its requirement (ChrCustomizationReq) names the contexts it is offered in
(ReqType: 1 the creator, 2 the barber, 4 the interface's transmog body), the classes and races it is for and what unlocks it (an
achievement, a quest, an appearance collected). This realm offers every choice at creation, its class, race and
unlock set aside (AGENTS.md, "Every customization unlocked at creation"); what no player may have is a creature's own
choice (ReqType without the creator or barber bit, as every "Transmog" choice, the wardrobe's grey body) or a choice of another body.
The table holds every option/choice pair of every race and sex's body with retail's requirement as it stands (the
client shows the class tag from it); mod-atherion-characters refuses the rest when a character is created and when
the realm loads.

  atherion_customization_choice (race, sex, optionID, choiceID, reqType, classMask, reqAchievementID, reqQuestID,
                                 reqItemModifiedAppearanceID)
      reqType 7 and classMask 0 for a choice with no requirement (every context, every class)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import forever_db2  # noqa: E402
import retail_db2  # noqa: E402

OUT = os.environ.get("BB_CUSTOMIZATIONS_SQL", "E:/Bronzebeard/wt/core-retail/data/sql/updates/pending_db_world/"
                     "zzzzz_rev_20261204_02_bb_retail_customization_rules.sql")
FOREVER_RACES = (95, 96)  # Bronzebeard (D-046): Skyborne, from Forever's own tables


class ForeverTables:
    """Forever's tables as retail_db2.Tables offers them: iterable rows, .get(id)."""

    class _Table:
        def __init__(self, rows):
            self._rows = rows

        def __iter__(self):
            return iter(self._rows.values())

        def get(self, key):
            return self._rows.get(key)

    def __getitem__(self, name):
        return self._Table(forever_db2.table(name))
ALL_CONTEXTS = 7

SCHEMA = """DROP TABLE IF EXISTS `atherion_customization_choice`;
CREATE TABLE `atherion_customization_choice` (
  `race` TINYINT UNSIGNED NOT NULL,
  `sex` TINYINT UNSIGNED NOT NULL,
  `optionID` INT UNSIGNED NOT NULL,
  `choiceID` INT UNSIGNED NOT NULL,
  `reqType` TINYINT UNSIGNED NOT NULL COMMENT 'ChrCustomizationReq.ReqType: 1 creator, 2 barber, 4 the transmog body',
  `classMask` INT UNSIGNED NOT NULL COMMENT '0: every class',
  `reqAchievementID` INT UNSIGNED NOT NULL COMMENT 'retail achievement that unlocks it (0 none)',
  `reqQuestID` INT UNSIGNED NOT NULL COMMENT 'retail quest that unlocks it (0 none)',
  `reqItemModifiedAppearanceID` INT UNSIGNED NOT NULL COMMENT 'appearance whose collection unlocks it (0 none)',
  PRIMARY KEY (`race`, `sex`, `choiceID`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Atherion: retail customization choices each race and sex may have';
"""


def rows(tables):
    options = {}
    for o in tables["ChrCustomizationOption"]:
        options.setdefault(o["ChrModelID"], []).append(o["ID"])
    choices = {}
    for c in tables["ChrCustomizationChoice"]:
        choices.setdefault(c["ChrCustomizationOptionID"], []).append(c)
    reqs = {r["ID"]: r for r in tables["ChrCustomizationReq"]}

    # a race's bodies: its own, and its other form's (ChrRaces.UnalteredVisualRaceID: the Worgen's human, the
    # Dracthyr's visage) -- the creator makes both, and the character keeps both looks
    models = {}
    for link in tables["ChrRaceXChrModel"]:
        models.setdefault((link["ChrRacesID"], link["Sex"]), []).append(link["ChrModelID"])
    bodies = []
    for (race, sex), own in sorted(models.items()):
        rec = tables["ChrRaces"].get(race)
        other = rec["UnalteredVisualRaceID"] if rec else 0
        for model in own + (models.get((other, sex), []) if other and other != race else []):
            bodies.append((race, sex, model))

    out = []
    seen = set()
    for race, sex, model in bodies:
        if not 0 < race < 256 or (race, sex, model) in seen:
            continue
        seen.add((race, sex, model))
        for option in sorted(options.get(model, [])):
            for c in sorted(choices.get(option, []), key=lambda c: c["ID"]):
                req = reqs.get(c["ChrCustomizationReqID"])
                if req is None:
                    out.append((race, sex, option, c["ID"], ALL_CONTEXTS, 0, 0, 0, 0))
                    continue
                out.append((race, sex, option, c["ID"], req["ReqType"] & ALL_CONTEXTS, req["ClassMask"] & 0xFFFFFFFF,
                            req["ReqAchievementID"], req["ReqQuestID"], req["ReqItemModifiedAppearanceID"]))
    return out


def main():
    tables = retail_db2.Tables()
    data = rows(tables)
    data += [r for r in rows(ForeverTables()) if r[0] in FOREVER_RACES]
    lines = [SCHEMA]
    for i in range(0, len(data), 2000):
        lines.append("INSERT INTO `atherion_customization_choice` (`race`, `sex`, `optionID`, `choiceID`, `reqType`, `classMask`, "
                     "`reqAchievementID`, `reqQuestID`, `reqItemModifiedAppearanceID`) VALUES\n" +
                     ",\n".join("(%d, %d, %d, %d, %d, %d, %d, %d, %d)" % r for r in data[i:i + 2000]) + ";\n")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))
    print("%s: %d choices of %d race/sex bodies" % (OUT, len(data), len({(r[0], r[1]) for r in data})))

    if "--apply" in sys.argv:
        import pymysql
        conn = pymysql.connect(host="127.0.0.1", port=3308, user="root", password=__import__("os").environ["ATHERION_DB_PASSWORD"], database="ale_world",
                               client_flag=pymysql.constants.CLIENT.MULTI_STATEMENTS)
        with conn.cursor() as cur:
            cur.execute("\n".join(lines))
            while cur.nextset():
                pass
        conn.commit()
        print("applied to ale_world")


if __name__ == "__main__":
    main()
