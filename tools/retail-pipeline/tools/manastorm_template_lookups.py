"""Manastorm S3 review 4, finding 5: every creature template lookup in our core, classified for patch 27.

Patch 27 makes Creature::InitEntry (Creature.cpp:515, m_creatureInfo = cinfo) take the run's copy of a template (one per run
type and entry: ours plus the overlay's kept fields) when the creature's map is a run instance. A lookup that reads the
template through the creature (Creature::GetCreatureTemplate(), the member) then reads the copy. A lookup by entry through
ObjectMgr (sObjectMgr->GetCreatureTemplate(entry)) reads the global template, which the copy never changes. This tool lists
every call of either form in our core's src/server/game and src/server/scripts and classifies each:

  by        the creature's own entry | spawn data | a variable | another entry | the member (own copy) | declaration
  verdict   must read the creature's own copy | must read the run's copy of that entry | stays global | own copy already
  why       what it reads, and why

A lookup must read a copy when, in a run instance, it reads a field the overlay holds. The kept fields (overlay_diffs.tsv,
classes kept / adjusted): rank, HealthModifier, ManaModifier, flags_extra, ScriptName, AIName, name, subname,
CreatureImmunitiesId, npcflag (and the run's strip of innkeeper, flight master, battlemaster), mingold, maxgold,
MovementType, and the models (creature_template_model). Outside a run instance patch 27 leaves the line as it is: the member
is the difficulty entry's template where the global by entry is the normal one (Creature.h:519), and a run plays
difficulty 0, where the two are one.

  python -I manastorm_template_lookups.py --write    writes docs/manastorm/data/template_lookups.tsv
  python -I manastorm_template_lookups.py --check    rescans the core and compares; fails on a call no rule classifies,
                                                     or on a difference from the committed table
  --mutate                                           adds a call no rule knows (must fail)
  --patched <core>                                   patch 27's walk over a core with the patch applied: fails on any
                                                     call that must read a copy and still reads the global template, on
                                                     a call no rule classifies, and on a missing InitEntry seam
  --patched <core> --mutate-left                     puts one of them back (must fail)
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
REPO = HERE.parents[2]
WORKSPACE = REPO.parent if REPO.parent.name != 'lanes' else REPO.parent.parent
CORE = WORKSPACE / 'azerothcore-wotlk'
OUT = REPO / 'docs' / 'manastorm' / 'data' / 'template_lookups.tsv'

OWN = 'must read the creature\'s own copy'
RUNCOPY = 'must read the run\'s copy of that entry'
GLOBAL = 'stays global'
MEMBER = 'own copy already'
LOAD = 'a load-time read of the stock tables, before any instance exists; the copies are built from them'

# (path under src/server, function, argument) -> (by, verdict, why). The function is the enclosing definition's name
# (empty for a command handler or a script's member defined inside a class).
RULES = {
    ('game/Achievements/AchievementMgr.cpp', 'AchievementCriteriaData::IsValid', 'creature.id'): ('another entry', GLOBAL, LOAD),
    ('game/Achievements/AchievementMgr.cpp', 'AchievementGlobalMgr::LoadRewards', 'reward.sender'): ('another entry', GLOBAL, LOAD),
    ('game/AI/CreatureAI.cpp', 'CreatureAI::EnterEvadeMode', 'me->GetEntry()'):
        ('the creature\'s own entry', OWN, 'flags_extra (CREATURE_FLAG_EXTRA_HARD_RESET: despawn on evade), a kept field'),
    ('game/AI/SmartScripts/SmartScript.cpp', 'SmartScript::ProcessAction', 'target->ToCreature()->GetEntry()'):
        ('the creature\'s own entry', OWN, 'faction, to reset the target\'s faction; not a kept field today, but the reset is '
         'the creature\'s own state: read the copy so a later kept faction holds'),
    ('game/AI/SmartScripts/SmartScript.cpp', 'SmartScript::ProcessAction', 'e.action.morphOrMount.creature'):
        ('another entry', RUNCOPY, 'the models of the entry a run creature morphs into or mounts (SMART_ACTION_MORPH_TO_ENTRY_OR_MODEL, '
         'MOUNT_TO_ENTRY_OR_MODEL); models are kept fields (creature_template_model)'),
    ('game/AI/SmartScripts/SmartScriptMgr.cpp', 'SmartAIMgr::LoadSmartAIFromDB', '(uint32)temp.entryOrGuid'): ('another entry', GLOBAL, LOAD),
    ('game/AI/SmartScripts/SmartScriptMgr.cpp', 'SmartAIMgr::IsTargetValid', 'e.target.unitDistance.creature'): ('another entry', GLOBAL, LOAD),
    ('game/AI/SmartScripts/SmartScriptMgr.cpp', 'SmartAIMgr::IsEventValid', 'e.event.distance.entry'): ('another entry', GLOBAL, LOAD),
    ('game/AI/SmartScripts/SmartScriptMgr.cpp', 'SmartAIMgr::IsEventValid', 'e.action.morphOrMount.creature'): ('another entry', GLOBAL, LOAD),
    ('game/AI/SmartScripts/SmartScriptMgr.h', '', 'entry'): ('a variable', GLOBAL, 'IsCreatureValid: an existence check at load'),
    ('game/Battlefield/Battlefield.cpp', 'Battlefield::SpawnCreature', 'entry'):
        ('a variable', GLOBAL, 'a battlefield\'s map (Wintergrasp) is never a run instance'),
    ('game/Battlegrounds/Battleground.cpp', 'Battleground::AddCreature', 'entry'):
        ('a variable', GLOBAL, 'a battleground\'s map is never a run instance'),
    ('game/Battlegrounds/BattlegroundMgr.cpp', 'BattlegroundMgr::LoadBattleMastersEntry', 'entry'): ('another entry', GLOBAL, LOAD),
    ('game/Conditions/ConditionMgr.cpp', 'ConditionMgr::isSourceTypeValid', 'cond->SourceEntry'): ('another entry', GLOBAL, LOAD),
    ('game/Conditions/ConditionMgr.cpp', 'ConditionMgr::isSourceTypeValid', 'cond->SourceGroup'): ('another entry', GLOBAL, LOAD),
    ('game/Conditions/ConditionMgr.cpp', 'ConditionMgr::isSourceTypeValid', 'uint32(cond->SourceEntry)'): ('another entry', GLOBAL, LOAD),
    ('game/Conditions/ConditionMgr.cpp', 'ConditionMgr::isConditionTypeValid', 'cond->ConditionValue1'): ('another entry', GLOBAL, LOAD),
    ('game/Conditions/ConditionMgr.cpp', 'ConditionMgr::isConditionTypeValid', 'cond->ConditionValue2'): ('another entry', GLOBAL, LOAD),
    ('game/Entities/Creature/Creature.cpp', 'Creature::InitEntry', 'Entry'):
        ('the creature\'s own entry', OWN, 'the seam itself: patch 27 takes the run\'s copy of (run type, Entry) here, for '
         'm_creatureInfo (:515); SetEntry keeps the entry'),
    ('game/Entities/Creature/Creature.cpp', 'Creature::InitEntry', 'normalInfo->DifficultyEntry[diff - 1]'):
        ('another entry', GLOBAL, 'a difficulty entry; a run plays spawn mode 0, so the loop never runs in a run instance'),
    ('game/Entities/Creature/Creature.cpp', 'Creature::Create', 'Entry'):
        ('the creature\'s own entry', OWN, 'the models, through GetCreatureModelRandomGender(&display, cinfo) (:1226), and '
         'type_flags; models are kept fields'),
    ('game/Entities/Creature/Creature.cpp', 'Creature::CreateFromProto', 'Entry'):
        ('the creature\'s own entry', GLOBAL, 'VehicleId only (the GUID\'s high part and the vehicle kit), not a kept field; '
         'InitEntry, called next, takes the copy'),
    ('game/Entities/Creature/Creature.cpp', 'Creature::CreateFromProto', 'normalInfo->DifficultyEntry[diff - 1]'):
        ('another entry', GLOBAL, 'a difficulty entry\'s VehicleId; spawn mode 0 in a run'),
    ('game/Entities/Creature/Creature.cpp', 'Creature::Respawn', 'GetEntry()'):
        ('the creature\'s own entry', OWN, 'flags_extra (HARD_RESET: respawn with its linked group), a kept field'),
    ('game/Entities/Creature/Creature.cpp', 'Creature::GetAIName', 'GetEntry()'):
        ('the creature\'s own entry', OWN, 'AIName, a kept field (3 kept differences: the store\'s SmartAI)'),
    ('game/Entities/Creature/Creature.cpp', 'Creature::GetScriptId', 'entry'):
        ('the creature\'s own entry', OWN, 'ScriptID, a kept field (12 kept ScriptName differences). Not enough alone: the spawn '
         'loader copies the global template\'s ScriptID into every spawn without one (ObjectMgr.cpp:2392-2393), and GetScriptId '
         'prefers the spawn\'s (Creature.cpp:3238-3240), so patch 27 must also prefer the copy\'s ScriptID over a spawn ScriptId '
         'that came from the template, in a run instance. The AI itself goes through GetCreatureAI (design section 5)'),
    ('game/Entities/Creature/Creature.cpp', 'Creature::IsDungeonBoss', 'GetEntry()'):
        ('the creature\'s own entry', OWN, 'flags_extra (DUNGEON_BOSS), a kept field'),
    ('game/Entities/Creature/Creature.cpp', 'Creature::IsImmuneToKnockback', 'GetEntry()'):
        ('the creature\'s own entry', OWN, 'flags_extra (IMMUNITY_KNOCKBACK), a kept field'),
    ('game/Entities/Creature/Creature.h', '', 'GetEntry()'): ('declaration', GLOBAL, 'a comment on m_creatureInfo'),
    ('game/Entities/Pet/Pet.cpp', 'Pet::LoadPetFromDB', 'petInfo->CreatureId'):
        ('a variable', GLOBAL, 'a hunter pet\'s tameable test (type_flags, family): a pet is the player\'s, never a run copy'),
    ('game/Entities/Player/Player.cpp', 'Player::BuildEnumData', 'entry'):
        ('a variable', GLOBAL, 'the character list\'s pet family; no instance'),
    ('game/Entities/Player/Player.cpp', 'Player::CreatePet', 'creatureTarget->GetEntry()'):
        ('the creature\'s own entry', GLOBAL, 'family, to make a pet of the creature: not a kept field, and the pet leaves the run'),
    ('game/Entities/Player/Player.cpp', 'Player::CreatePet', 'creatureEntry'): ('a variable', GLOBAL, 'family; as above'),
    ('game/Entities/Unit/Unit.cpp', 'Unit::CreateTamedPetFrom', 'creatureEntry'):
        ('a variable', GLOBAL, 'a tamed pet is built from the template; a run\'s rank and health modifiers must not travel with '
         'the pet out of the run'),
    ('game/Entities/Unit/Unit.cpp', 'Unit::PatchValuesUpdate', 'transform->Effects[i].MiscValue'):
        ('another entry', RUNCOPY, 'the transform entry\'s flags_extra (TRIGGER) and models, for the display a player sees; both '
         'kept fields'),
    ('game/Globals/ObjectMgr.cpp', 'ObjectMgr::GetCreatureTemplate', 'uint32 entry'): ('declaration', GLOBAL, 'the definition'),
    ('game/Globals/ObjectMgr.cpp', 'ObjectMgr::GetTaxiMountDisplayId', 'mount_entry'):
        ('another entry', GLOBAL, 'a flight path\'s mount for a player; no run creature'),
    ('game/Globals/ObjectMgr.cpp', 'ObjectMgr::GeneratePetName', 'entry'): ('a variable', GLOBAL, 'family and name of a pet'),
    ('game/Globals/ObjectMgr.cpp', 'ObjectMgr::LoadCreatures', 'creatureId'):
        ('spawn data', GLOBAL, LOAD + '. It copies the global ScriptID into a spawn without one (:2392-2393): see GetScriptId'),
    ('game/Globals/ObjectMgr.h', '', 'uint32 entry'): ('declaration', GLOBAL, 'the declaration'),
    ('game/Handlers/AuctionHouseHandler.cpp', 'WorldSession::HandleAuctionSellItem', 'auctioneerData->id'):
        ('spawn data', GLOBAL, 'an auctioneer\'s faction for the house; the run strips no auctioneer, and a run floor\'s '
         'auctioneer keeps ours (faction is not a kept field)'),
    ('game/Handlers/NPCHandler.cpp', 'WorldSession::HandleUnstablePet', '(*stabledPet)->CreatureId'):
        ('a variable', GLOBAL, 'a stabled pet\'s tameable test'),
    ('game/Handlers/NPCHandler.cpp', 'WorldSession::HandleStableSwapPet', '(*stabledPet)->CreatureId'):
        ('a variable', GLOBAL, 'a stabled pet\'s tameable test'),
    ('game/Handlers/QueryHandler.cpp', 'WorldSession::HandleCreatureQueryOpcode', 'entry'):
        ('a variable', GLOBAL, 'the creature query reply is per entry and the client caches it per entry; the run\'s name, '
         'subname, rank and type flags go through message 0x07A6 (design section 5)'),
    ('game/Maps/Map.cpp', 'Map::ProcessCreatureRespawn', 'data->id'):
        ('spawn data', RUNCOPY, 'flags_extra (HARD_RESET) of a spawn about to respawn in this map, a kept field; the map knows '
         'its run type'),
    ('game/Spells/Auras/SpellAuraEffects.cpp', 'AuraEffect::HandleAuraTransform', 'GetMiscValue()'):
        ('another entry', RUNCOPY, 'the transform entry\'s models, a kept field, on a target in a run instance'),
    ('game/Spells/Auras/SpellAuraEffects.cpp', 'AuraEffect::HandleAuraTransform', 'cr_id'):
        ('another entry', RUNCOPY, 'the mount entry\'s models (a kept field) on a target in a run instance'),
    ('game/Spells/Auras/SpellAuraEffects.cpp', 'AuraEffect::HandleAuraMounted', 'creatureEntry'):
        ('another entry', RUNCOPY, 'the mount entry\'s models (a kept field)'),
    ('game/Spells/Auras/SpellAuraEffects.cpp', 'AuraEffect::HandleAuraDummy', 'creatureEntry'):
        ('another entry', RUNCOPY, 'the mount entry\'s models (a kept field)'),
    ('game/Spells/Spell.cpp', 'Spell::AddUnitTarget', 'unitCaster->GetEntry()'):
        ('the creature\'s own entry', GLOBAL, 'a pet caster\'s family (succubus seduction): a player\'s pet, not a kept field'),
    ('game/Spells/Spell.cpp', 'Spell::CheckCast', 'info.first->CreatureId'): ('a variable', GLOBAL, 'a stabled pet\'s tameable test'),
    ('game/Spells/SpellMgr.cpp', 'SpellMgr::LoadPetDefaultSpells', 'creature_id'): ('another entry', GLOBAL, LOAD),
    ('game/Mails/ServerMailMgr.cpp', 'ServerMailMgr::LoadMailServerTemplates', 'servMail.senderEntry'): ('another entry', GLOBAL, LOAD),
    ('game/Scripting/ScriptSystem.cpp', 'SystemMgr::LoadScriptWaypoints', 'temp.uiCreatureEntry'): ('another entry', GLOBAL, LOAD),
    ('scripts/Commands/cs_reload.cpp', '', 'entry'):
        ('a variable', GLOBAL, '.reload creature_template rewrites the global template in place (const_cast); the run copies are '
         'built from it at load and would go stale: patch 27 refuses it while a run instance exists, as .run reload does, or '
         'rebuilds the copies'),
    ('scripts/Commands/cs_misc.cpp', 'GetLocalizeCreatureName', 'creature->GetEntry()'):
        ('the creature\'s own entry', OWN, 'name (2 kept renames), for a GM\'s text about a live creature'),
    ('scripts/Commands/cs_npc.cpp', '', 'creature->GetEntry()'):
        ('the creature\'s own entry', OWN, 'name, for a GM\'s list of live creatures'),
    ('scripts/Commands/cs_pet.cpp', '', 'creatureTarget->GetEntry()'):
        ('the creature\'s own entry', GLOBAL, 'family, to make a pet (.pet create): the pet leaves the run'),
    ('scripts/EasternKingdoms/zone_elwynn_forest.cpp', '', 'me->GetEntry()'):
        ('the creature\'s own entry', OWN, 'speed_walk, on Elwynn (native floor map 1769\'s footprint): not a kept field today; '
         'the creature\'s own state, read the copy'),
    ('scripts/Northrend/zone_storm_peaks.cpp', '', 'caster->GetEntry()'):
        ('the creature\'s own entry', GLOBAL, 'spells, not a kept field; Storm Peaks is no floor'),
    ('scripts/Spells/spell_warlock.cpp', '', 'targetCreature->GetEntry()'):
        ('the creature\'s own entry', GLOBAL, 'a warlock pet\'s family'),
    ('scripts/World/npcs_special.cpp', '', 'SpawnAssoc->spawnedCreatureEntry'):
        ('another entry', GLOBAL, 'the air-force guard\'s spawned entry, an existence check'),
    ('scripts/Northrend/IcecrownCitadel/boss_sindragosa.cpp', '', 'NPC_ICE_TOMB'): ('another entry', GLOBAL, 'a spell script\'s Validate'),
    ('scripts/Outland/zone_shattrath_city.cpp', '', 'templateID'): ('another entry', GLOBAL, 'models, in Shattrath: no floor'),
    ('scripts/Northrend/zone_sholazar_basin.cpp', '', 'cr->GetDisplayId() == NPC_SOWAW_WIND_MODEL ? NPC_SOWAW_WIND_ELEMENTAL : NPC_SOWAW_WATER_ELEMENTAL'):
        ('another entry', GLOBAL, 'a vehicle\'s spells in Sholazar: no floor'),
}
# whole files of load-time code, or of commands reading a template by an entry typed or listed (no live run creature)
LOAD_FUNCS = re.compile(r'^ObjectMgr::(Load|Check|IsVendorItemValid|AddCreData)')
COMMAND_FILES = {'scripts/Commands/cs_debug.cpp', 'scripts/Commands/cs_list.cpp', 'scripts/Commands/cs_misc.cpp', 'scripts/Commands/cs_npc.cpp',
                 'scripts/Commands/cs_pet.cpp', 'scripts/Commands/cs_pool.cpp', 'scripts/Commands/cs_quest.cpp', 'scripts/Commands/cs_tele.cpp'}


def scan(core, extra=None):
    out = []
    for sub in ('src/server/game', 'src/server/scripts'):
        for f in sorted((core / sub).rglob('*')):
            if f.suffix not in ('.cpp', '.h'):
                continue
            lines = f.read_text(encoding='utf-8', errors='replace').splitlines()
            if extra and f.name == extra[0]:
                lines = lines + [extra[1]]
            func = ''
            for i, l in enumerate(lines, 1):
                if l and not l[0].isspace() and '(' in l and not l.startswith(('#', '//', '/*', '*')) and not l.rstrip().endswith(';'):
                    m = re.match(r'^[\w:<>,\*&\s]*?([\w]+::[\w~]+|[\w~]+)\s*\(', l)
                    if m and m.group(1) not in ('if', 'for', 'while', 'switch', 'return'):
                        func = m.group(1)
                for m in re.finditer(r'(?:(\w+)\s*(?:->|\.)\s*)?GetCreatureTemplate\(', l):
                    depth, s = 1, ''
                    for ch in l[m.end():]:
                        if ch == '(':
                            depth += 1
                        elif ch == ')':
                            depth -= 1
                            if depth == 0:
                                break
                        s += ch
                    rel = f.relative_to(core / 'src' / 'server').as_posix()
                    out.append((rel, i, func, m.group(1) or '', s.strip()))
    return out


def classify(rel, func, obj, arg):
    if not arg:
        return ('the member (own copy)', MEMBER, f'{obj + "->" if obj else ""}GetCreatureTemplate(): m_creatureInfo, which InitEntry '
                'sets to the run\'s copy in a run instance')
    r = RULES.get((rel, func, arg))
    if r:
        return r
    # The live checkout carries patch 27 since S4's merge (2026-11-08): its own reads of the global template are on
    # purpose, the same entries the patched walk accepts
    if (rel, func, arg) in PATCHED_OK:
        return ('the global template, on purpose (patch 27)', GLOBAL, PATCHED_OK[(rel, func, arg)])
    if rel == 'game/Globals/ObjectMgr.cpp' and LOAD_FUNCS.match(func):
        return ('spawn data' if func in ('ObjectMgr::LoadCreatures', 'ObjectMgr::LoadCreatureDataFromDB', 'ObjectMgr::AddCreData')
                else 'another entry', GLOBAL, LOAD)
    if rel in COMMAND_FILES:
        return ('a variable', GLOBAL, 'a GM command reading a template by an entry it was given or a spawn row lists: no live run '
                'creature')
    return None


# Patch 27's own reads of the global template, each on purpose, accepted in a patched core
PATCHED_OK = {
    ('game/Entities/Creature/Creature.cpp', 'Creature::InitEntry', 'Entry'):
        'the seam: OnRunCreatureTemplate replaces cinfo with the run copy before m_creatureInfo is set',
    ('game/Entities/Creature/Creature.cpp', 'Creature::GetScriptId', 'entry'):
        "the global ScriptID, to tell the spawn loader's inherited ScriptId from a spawn's own; a run instance reads "
        'GetOwnEntryTemplate()',
    ('game/Globals/ObjectMgr.cpp', 'ObjectMgr::GetCreatureTemplateIn', 'entry'):
        'the helper itself: the global template, then the run copy through OnRunCreatureTemplate',
}
SEAM = 'sScriptMgr->OnRunCreatureTemplate(GetMap(), this, cinfo->Entry, cinfo);'


def patched(core, mutate_left):
    """Patch 27's walk: in a patched core no lookup that must read a copy still reads the global template."""
    extra = (('Creature.cpp', 'std::string const& Creature::GetAIName() const { return '
              'sObjectMgr->GetCreatureTemplate(GetEntry())->AIName; }') if mutate_left else None)
    if mutate_left:
        print('mutation: Creature::GetAIName reads the global template by its entry again')
    fails, kept = [], 0
    for rel, line, func, obj, arg in scan(core, extra):
        if (rel, func, arg) in PATCHED_OK:
            kept += 1
            continue
        c = classify(rel, func, obj, arg)
        if c is None:
            fails.append(f'{rel}:{line} {func} GetCreatureTemplate({arg}): no rule classifies it')
        elif c[1] in (OWN, RUNCOPY):
            fails.append(f'{rel}:{line} {func} GetCreatureTemplate({arg}) left: it {c[1]} ({c[2][:80]})')
    creature = (core / 'src' / 'server' / 'game' / 'Entities' / 'Creature' / 'Creature.cpp').read_text(encoding='utf-8', errors='replace')
    if SEAM not in creature:
        fails.append('Creature::InitEntry has no run template seam: ' + SEAM)
    for f in fails[:20]:
        print('FAIL', f)
    print(f'template lookups (patched {core}): {kept} reads of the global template accepted as patch 27\'s own; ' +
          ('PASS' if not fails else f'FAIL ({len(fails)})'))
    return 1 if fails else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--write', action='store_true')
    g.add_argument('--check', action='store_true')
    g.add_argument('--patched', type=Path, help="patch 27's walk over a core with the patch applied")
    ap.add_argument('--mutate', action='store_true', help='add a call no rule classifies (must fail)')
    ap.add_argument('--mutate-left', action='store_true', help='with --patched: a lookup put back (must fail)')
    a = ap.parse_args()
    if a.patched:
        return patched(a.patched, a.mutate_left)
    if a.write and a.mutate:
        print('refused: a mutation run writes nothing')
        return 2
    extra = ('Creature.cpp', 'void Creature::AtherionMutation() { sObjectMgr->GetCreatureTemplate(m_originalEntry); }') if a.mutate else None
    if a.mutate:
        print('mutation: Creature.cpp gains a lookup by m_originalEntry that no rule classifies')
    rows, fails = [], []
    for rel, line, func, obj, arg in scan(CORE, extra):
        c = classify(rel, func, obj, arg)
        if c is None:
            fails.append(f'{rel}:{line} {func} GetCreatureTemplate({arg}): no rule classifies it')
            c = ('UNCLASSIFIED', 'UNCLASSIFIED', '')
        rows.append([rel, line, func, (obj + '->' if obj else '') + f'GetCreatureTemplate({arg})', *c])
    head = ['file (src/server/)', 'line', 'function', 'call', 'by', 'verdict', 'why']
    text = '\t'.join(head) + '\n' + ''.join('\t'.join(str(x).replace('\t', ' ') for x in r) + '\n' for r in rows)
    import collections
    cnt = collections.Counter(r[5] for r in rows)
    print(f'template lookups: {len(rows)} calls in src/server/game and src/server/scripts; ' +
          '; '.join(f'{k} {n}' for k, n in sorted(cnt.items())))
    if a.check and not a.mutate:
        old = OUT.read_text(encoding='utf-8') if OUT.exists() else ''
        if old != text:
            fails.append(f'{OUT.name} differs from the scan: run --write')
    for f in fails[:20]:
        print('FAIL', f)
    if a.write and not fails:
        OUT.write_text(text, encoding='utf-8', newline='\n')
        print(f'wrote {OUT}')
    print('template lookups: ' + ('PASS' if not fails else 'FAIL'))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
