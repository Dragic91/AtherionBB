"""Far sight on the realm, by the checkout's source (docs/ledger/LR40.md): what a player sees goes by Map::GetVisibilityRange, what 3.3.5's rules go by stays Map::GetGameRange, and no reader of either is unclassified.

  python -I tools/far_sight_check.py [<azerothcore-wotlk>] [--mutate]

Every use of GetVisibilityRange in src/server must be a line named here, and every line named must be there: a new reader fails until someone says which it is, a sight's line taken away fails too. Each rule's line
must read the game's range. --mutate changes one line at a time in memory, each named line taken out and each of the semantic cases below, prints what it changed, and each must fail. Nothing here runs a realm: whether the
running binary holds the patch is a client's read, and what the value costs is the ledger's.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
SOURCE = "src/server"

# (file, text): who reads how far a player sees. A line of the checkout using GetVisibilityRange that holds none of these is unclassified
SIGHT = [
    ("game/Entities/Object/Object.cpp", "FarSightWintergrasp(GetMap())"),
    ("game/Entities/Object/Object.cpp", "std::max(VISIBILITY_DIST_WINTERGRASP, map->GetVisibilityRange())"),
    ("game/Entities/Object/Object.cpp", "object->FindMap()->GetVisibilityRange()"),
    ("game/Entities/Object/Object.cpp", "float WorldObject::GetVisibilityRange() const"),
    ("game/Entities/Object/Object.cpp", "return GetMap()->GetVisibilityRange();"),
    ("game/Entities/Object/Object.cpp", "Cell::VisitObjects(this, notifier, GetVisibilityRange());"),      # UpdateObjectVisibility
    ("game/Entities/Object/Object.h", "float GetVisibilityRange() const;"),
    ("game/Entities/Object/Object.cpp", "if (GetMap()->GetVisibilityRange() > GetMap()->GetGameRange() && seer->HaveAtClient(obj))"),
    ("game/Entities/Player/Player.cpp", "GetSightRange(target) + (GetMap()->GetVisibilityRange() > GetMap()->GetGameRange() ? 30.0f : 0.0f)"),
    ("game/Entities/Player/Player.cpp", "SendMessageToSetInRange(data, GetVisibilityRange(), self);"),
    ("game/Entities/Unit/Unit.cpp", "Cell::VisitObjects(unit, relocate, unit->GetVisibilityRange());"),    # who sees this creature move
    ("game/Entities/Unit/Unit.cpp", "std::max(MAX_VISIBILITY_DISTANCE, GetMap()->GetVisibilityRange())"),
    ("game/Maps/Map.cpp", "std::max(MAX_VISIBILITY_DISTANCE, GetVisibilityRange())"),
    ("game/Maps/Map.h", "float GetVisibilityRange() const { return m_VisibleDistance; }"),
    ("game/Spells/SpellEffects.cpp", "float dist = unitCaster->GetVisibilityRange() + VISIBILITY_COMPENSATION;"),  # SMSG_CLEAR_TARGET: told to all who see the caster
    ("scripts/Commands/cs_debug.cpp", "Visibility Range: {}"),
]

# a line of the sight that stands more than once: how many times
COUNTS = {
    ("game/Entities/Object/Object.cpp", "FarSightWintergrasp(GetMap())"): 5,
    ("game/Entities/Object/Object.cpp", "return GetMap()->GetVisibilityRange();"): 3,
}

# (file, text): 3.3.5's rules: each must read the game's range
RULES = [
    ("game/AI/CoreAI/PetAI.cpp", "me->GetExactDist(me->GetVictim()) > me->GetGameRange() - 5.0f"),
    ("game/AI/CoreAI/PetAI.cpp", "owner->GetExactDist(me) >= (owner->GetGameRange() - 10.0f)"),
    ("game/AI/SmartScripts/SmartScript.cpp", "e.target.sharedOwnerEntities.maxDist : ref->GetGameRange()"),
    ("game/Entities/Creature/Creature.cpp", "IsCharmed() && !IsWithinDistInMap(owner, GetMap()->GetGameRange(), true, false, false)"),
    ("game/Entities/Creature/Creature.cpp", "std::max<float>(GetGameRange(), victim->GetGameRange())"),
    ("game/Entities/Creature/Creature.cpp", "std::min<float>(GetMap()->GetGameRange() + GetObjectSize() * 2, DEFAULT_VISIBILITY_DISTANCE)"),
    ("game/Entities/Pet/Pet.cpp", "!IsWithinDistInMap(owner, GetMap()->GetGameRange()) && !isPossessed()"),
    ("game/Entities/Player/Player.cpp", "!pet->IsWithinDist3d(x, y, z, GetMap()->GetGameRange())"),
    ("game/Entities/Player/PlayerUpdates.cpp", "!pet->IsWithinDistInMap(this, GetMap()->GetGameRange())"),
    ("game/Entities/Player/PlayerUpdates.cpp", "EndCombatBeyondRange(GetGameRange(), true)"),
    ("game/Handlers/MovementHandler.cpp", "!pet->IsWithinDist3d(plMover, plMover->GetMap()->GetGameRange() - 5.0f)"),
    ("game/Spells/Auras/SpellAuraEffects.cpp", "u_check(target, target, target->GetGameRange())"),
    ("game/Spells/Auras/SpellAuraEffects.cpp", "Cell::VisitObjects(target, searcher, target->GetMap()->GetGameRange())"),
    ("game/Spells/Auras/SpellAuraEffects.cpp", "!pet->IsWithinDistInMap(caster, pet->GetMap()->GetGameRange())"),
    ("game/Spells/Spell.cpp", "unitCaster->GetDistance(victim) < unitCaster->GetGameRange()"),
    ("game/Spells/Spell.cpp", "cell.Visit(p, object_checker, map, *m_caster, m_caster->GetGameRange())"),
    ("game/Spells/SpellEffects.cpp", "u_check(unitTarget, unitTarget, unitTarget->GetGameRange())"),
    ("game/Spells/SpellEffects.cpp", "Cell::VisitObjects(unitTarget, searcher, unitTarget->GetGameRange())"),
    ("game/Spells/SpellEffects.cpp", "u_check(unitCaster, unitCaster, unitCaster->GetGameRange())"),
    ("game/Spells/SpellEffects.cpp", "Cell::VisitObjects(unitCaster, searcher, unitCaster->GetGameRange())"),
    ("scripts/World/go_scripts.cpp", "check(me, me->GetGameRange(), false)"),
    ("scripts/World/go_scripts.cpp", "Cell::VisitObjects(me, searcher, me->GetGameRange())"),
    ("game/Entities/Object/Object.cpp", "Cell::VisitObjects(summon, notifier, GetGameRange())"),
    # the cells a player wakes: the game's range. A creature seen past them stays awake by its visible players
    ("game/Entities/Object/Object.cpp", "VISIBILITY_DIST_WINTERGRASP : GetMap()->GetGameRange();\n    }\n    else if (ToCreature())"),
    # the game's range itself holds the configuration's value, not the sight
    ("game/Maps/Map.h", "float GetGameRange() const { return m_GameRange; }"),
    ("game/Maps/Map.h", "void InitFarSight(float sight) { m_GameRange = m_VisibleDistance; m_SightFloor = sight; if (sight > m_VisibleDistance) m_VisibleDistance = sight; }"),
    ("game/Entities/Object/Object.cpp", "return IsInWintergrasp() ? VISIBILITY_DIST_WINTERGRASP : GetMap()->GetGameRange();\n}"),
    # what wakes: seen at the game's range, the walk's cells at the game's range. Past them it's sent and not woken
    ("game/Entities/Creature/Creature.cpp", "if (IsSeenInGameRange())"),
    ("game/Entities/GameObject/GameObject.cpp", "if (IsSeenInGameRange())"),
    ("game/Entities/Object/Object.cpp", "if (IsWithinSightRange(kvPair.second->GetSightPosition(), range))"),
    ("game/Entities/Player/PlayerUpdates.cpp", "CellArea const wakes = Cell::CalculateCellArea(GetSightPosition().GetPositionX(), GetSightPosition().GetPositionY(), GetGameRange());"),
    ("game/Entities/Player/PlayerUpdates.cpp", "targetCell.x_coord >= wakes.low_bound.x_coord"),
    # what has a clock running goes on to its end while seen, past the game's range: no AI runs for it
    ("game/Entities/Creature/Creature.cpp", "if (!IsAlive() && !GetObjectVisibilityContainer().GetVisiblePlayersMap().empty())"),
    ("game/Entities/GameObject/GameObject.cpp", "if (getLootState() != GO_READY && !GetObjectVisibilityContainer().GetVisiblePlayersMap().empty())"),
    ("game/Entities/Player/PlayerUpdates.cpp", "(targetCreature && !targetCreature->IsAlive()) || (targetObject && (targetObject->getLootState() != GO_READY || targetObject->GetRespawnTime() > 0))"),
    # what a player has stays 30 yards past where it came in: no flicker at the edge. Both tests, or one takes back what the other keeps
    ("game/Entities/Object/Object.cpp", "if (GetMap()->GetVisibilityRange() > GetMap()->GetGameRange() && seer->HaveAtClient(obj))"),
    ("game/Entities/Object/Object.cpp", "if (!corpseCheck && !obj->IsWithinSightRange(*sightPosition, sightRange))"),
    ("game/Entities/Player/Player.cpp", "GetSightRange(target) + (GetMap()->GetVisibilityRange() > GetMap()->GetGameRange() ? 30.0f : 0.0f)"),
    # what a ghost sees of the living round its corpse
    ("game/Entities/Object/Object.cpp", "float const corpseRange = std::min(GetSightRange(obj), obj->GetGameRange());"),
    ("game/Entities/Object/Object.cpp", "if (corpse->IsWithinDist(obj, corpseRange, false))"),
    # what's heard: speech and sound the client plays with no place stop at the game's range
    ("game/Grids/Notifiers/GridNotifiers.h", "IsWithinDist(i_searcher, std::min(i_dist, i_searcher->GetGameRange()))"),
    ("game/Entities/Player/Player.cpp", "float const yellRange = std::min(sWorld->getFloatConfig(CONFIG_LISTEN_RANGE_YELL), GetGameRange());"),
    ("game/Texts/CreatureTextMgr.cpp", "source->SendMessageToSetInRange(data, std::min(dist, source->GetGameRange()), true);"),
    ("game/Entities/Object/Object.cpp", "SendMessageToSetInRange(WorldPackets::Misc::Playsound(sound_id).Write(), GetGameRange(), true);"),
    ("game/Entities/Object/Object.cpp", "SendMessageToSetInRange(WorldPackets::Misc::PlayMusic(music_id).Write(), GetGameRange(), true);"),
    ("game/Entities/Object/Object.cpp", "SendMessageToSetInRange(WorldPackets::Misc::PlayObjectSound(GetGUID(), sound_id).Write(), GetGameRange(), true);"),
    ("game/Entities/Object/Object.cpp", "SendMessageToSetInRange(&data, GetGameRange(), true); // ToSelf ignored in this case"),
    # the values, and each map type's floor; an arena keeps its own
    ("game/Entities/Object/ObjectDefines.h", "#define ATHERION_FAR_SIGHT_CONTINENTS    400.0f"),
    ("game/Entities/Object/ObjectDefines.h", "#define ATHERION_FAR_SIGHT_INSTANCES     300.0f"),
    ("game/Entities/Object/ObjectDefines.h", "#define ATHERION_FAR_SIGHT_BATTLEGROUNDS 400.0f"),
    ("game/Maps/Map.cpp", "InitFarSight(World::GetFarSightOnContinents());"),
    ("game/Maps/Map.cpp", "InitFarSight(World::GetFarSightInInstances());"),
    ("game/Maps/Map.cpp", "InitFarSight(IsBattleArena() ? 0.0f : World::GetFarSightInBattlegrounds());"),
    ("game/Maps/Map.h", "m_VisibleDistance = range > m_SightFloor ? range : m_SightFloor;"),
    # the stock cap still rules the configuration's value: what a far value bypasses is named
    ("game/Entities/Object/ObjectDefines.h", "#define MAX_VISIBILITY_DISTANCE      250.0f"),
]


def norm(text):
    return text.replace("\r\n", "\n")


def faults_of(files):
    faults = []
    for path, want in RULES:
        if want not in files.get(path, ""):
            faults.append("%s holds no line: %s" % (path, want.replace("\n", " ")[:120]))
    allowed = {}
    for path, text in SIGHT:
        allowed.setdefault(path, []).append(text)
        if files.get(path, "").count(text) < COUNTS.get((path, text), 1):
            faults.append("%s holds too few lines of the sight: %s" % (path, text[:120]))
    for path, content in files.items():
        for number, line in enumerate(content.split("\n"), 1):
            if "GetVisibilityRange" not in line or line.strip().startswith("//"):
                continue
            if not any(text in line for text in allowed.get(path, [])):
                faults.append("%s:%d reads GetVisibilityRange and is on neither list: %s" % (path, number, line.strip()[:120]))
    return faults


def load(root):
    files = {}
    for base, _, names in os.walk(os.path.join(root, SOURCE)):
        for name in names:
            if name.endswith((".cpp", ".h")):
                full = os.path.join(base, name)
                with open(full, encoding="utf-8", errors="replace") as f:
                    text = norm(f.read())
                if "GetVisibilityRange" in text or "GetGameRange" in text or "ATHERION_FAR_SIGHT" in text or "MAX_VISIBILITY_DISTANCE " in text or "IsSeenInGameRange" in text:
                    files[os.path.relpath(full, os.path.join(root, SOURCE)).replace("\\", "/")] = text
    return files


def main():
    args = [a for a in sys.argv[1:] if a not in ("--mutate", "--list")]
    mutate = "--mutate" in sys.argv
    root = args[0] if args else os.path.join(REPO, "..", "azerothcore-wotlk")
    if not os.path.isdir(os.path.join(root, "src")):
        root = os.path.join(REPO, "..", "..", "azerothcore-wotlk")
    files = load(root)
    faults = faults_of(files)
    print("the walk: %d files, %d rules' lines, %d reads of the sight, %d of the game's range" % (len(files), len(RULES), sum(t.count("GetVisibilityRange") for t in files.values()), sum(t.count("GetGameRange") for t in files.values())))
    for fault in faults:
        print(" FAULT " + fault)
    if not mutate:
        sys.exit(1 if faults else 0)
    # each named line taken out; each rule's line back to the sight; then what a reader of the code would get wrong
    missed = 0
    cases = 0
    verbose = "--list" in sys.argv

    def case(name, path, old, new):
        nonlocal missed, cases
        cases += 1
        changed = dict(files)
        if old not in changed.get(path, ""):
            print(" MISSED %s: the text to change isn't there" % name)
            missed += 1
            return
        changed[path] = changed[path].replace(old, new, 1)
        found = faults_of(changed)
        if not found:
            print(" MISSED %s: no fault" % name)
            missed += 1
        elif verbose:
            print(" caught %s: %s" % (name, found[0][:90]))

    for path, want in RULES + SIGHT:
        case("taken out: " + want.replace("\n", " ")[:60], path, want, "/*gone*/")
    for path, want in RULES:
        if "GetGameRange" in want:
            case("back to the sight: " + want.replace("\n", " ")[:60], path, want, want.replace("GetGameRange", "GetVisibilityRange"))
    case("the game's range is the sight", "game/Maps/Map.h", "float GetGameRange() const { return m_GameRange; }", "float GetGameRange() const { return m_VisibleDistance; }")
    case("WorldObject's game range reads the sight", "game/Entities/Object/Object.cpp", "return IsInWintergrasp() ? VISIBILITY_DIST_WINTERGRASP : GetMap()->GetGameRange();\n}", "return IsInWintergrasp() ? VISIBILITY_DIST_WINTERGRASP : GetMap()->GetVisibilityRange();\n}")
    case("the first grid load back to 250", "game/Maps/Map.cpp", "LoadGridsInRange(*player, std::max(MAX_VISIBILITY_DISTANCE, GetVisibilityRange()));", "LoadGridsInRange(*player, MAX_VISIBILITY_DISTANCE);")
    case("the walking grid load back to 250", "game/Entities/Unit/Unit.cpp", "LoadGridsInRange(*player, std::max(MAX_VISIBILITY_DISTANCE, GetMap()->GetVisibilityRange()));", "LoadGridsInRange(*player, MAX_VISIBILITY_DISTANCE);")
    case("a creature woken by any who sees it", "game/Entities/Creature/Creature.cpp", "if (IsSeenInGameRange())", "if (!GetObjectVisibilityContainer().GetVisiblePlayersMap().empty())")
    case("a live creature woken by any who sees it", "game/Entities/Creature/Creature.cpp", "if (!IsAlive() && !GetObjectVisibilityContainer()", "if (!GetObjectVisibilityContainer()")
    case("a ready object woken by any who sees it", "game/Entities/GameObject/GameObject.cpp", "if (getLootState() != GO_READY && !GetObjectVisibilityContainer()", "if (!GetObjectVisibilityContainer()")
    case("a game object woken by any who sees it", "game/Entities/GameObject/GameObject.cpp", "if (IsSeenInGameRange())", "if (!GetObjectVisibilityContainer().GetVisiblePlayersMap().empty())")
    case("the walk wakes all it walks", "game/Entities/Player/PlayerUpdates.cpp", "GetSightPosition().GetPositionY(), GetGameRange());", "GetSightPosition().GetPositionY(), GetSightRange());")
    case("a ghost sees to the sight", "game/Entities/Object/Object.cpp", "float const corpseRange = std::min(GetSightRange(obj), obj->GetGameRange());", "float const corpseRange = GetSightRange(obj);")
    case("a yell to the listen range", "game/Entities/Player/Player.cpp", "float const yellRange = std::min(sWorld->getFloatConfig(CONFIG_LISTEN_RANGE_YELL), GetGameRange());", "float const yellRange = sWorld->getFloatConfig(CONFIG_LISTEN_RANGE_YELL);")
    case("a sound to all who see", "game/Entities/Object/Object.cpp", "SendMessageToSetInRange(WorldPackets::Misc::Playsound(sound_id).Write(), GetGameRange(), true);", "SendMessageToSet(WorldPackets::Misc::Playsound(sound_id).Write(), true);")
    case("music to all who see", "game/Entities/Object/Object.cpp", "SendMessageToSetInRange(WorldPackets::Misc::PlayMusic(music_id).Write(), GetGameRange(), true);", "SendMessageToSet(WorldPackets::Misc::PlayMusic(music_id).Write(), true);")
    case("a new reader", "game/Spells/Spell.cpp", "unitCaster->GetDistance(victim) < unitCaster->GetGameRange()", "unitCaster->GetDistance(victim) < unitCaster->GetVisibilityRange()")
    case("the value lowered", "game/Entities/Object/ObjectDefines.h", "#define ATHERION_FAR_SIGHT_CONTINENTS    400.0f", "#define ATHERION_FAR_SIGHT_CONTINENTS    100.0f")
    case("the floor gone", "game/Maps/Map.h", "m_VisibleDistance = range > m_SightFloor ? range : m_SightFloor;", "m_VisibleDistance = range;")
    print(" mutated: %d cases, %d not caught" % (cases, missed))
    sys.exit(1 if missed or faults else 0)


if __name__ == "__main__":
    main()
