"""The realm's racials for its 22 new races, from retail's (and Forever's, for Skyborne) tables.

  python tools/realm_racials.py <core worktree> <client out dir>

Inputs (the retail and Forever spell dumps, retail's SpellScaling/CombatRatings/ExpectedStat, the icons' listfile
names, the server's DBCs) are in <ATHERION_WORKSPACE>/racials/gen and racials/server-dbc.

Writes:
  <core>/data/sql/updates/pending_db_world/zzzzz_rev_20261204_04_bb_retail_racials.sql   (spell_dbc, skills, procs, ...)
  <core>/modules/mod-bb-retail-races/src/RacialScaling.h                                   (retail's per-level tables)
  <client out>/DBFilesClient/Atherion/{Spell,SpellIcon,SkillLine,SkillLineAbility}.dbc     (the client's appendix)
  <client out>/racials.json                                                                (the table for the docs)

Id rules (checked against the server's Spell.dbc and every spell_dbc row of the core's SQL):
  a retail (or Forever) spell is realm spell 9,000,000 + its id (Visage's 9351239 rule);
  a helper with no retail spell of its own (a fourth effect, a pet aura) is 14,000,000 + n;
  a racial skill line keeps retail's SkillLine id, except Pandaren's 899 (Ascension's) -> 12,899;
  SpellIcon rows 954,751 upward (the server's SpellIcon.dbc ends at 954,750), one per retail icon file;
  SkillLineAbility rows 760,424 upward, SkillRaceClassInfo rows 527 upward, SpellCategory 8,225.
"""
import glob
import json
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import WORKSPACE  # noqa: E402

HERE = os.path.join(WORKSPACE, "racials", "gen")
SERVER_DBC = os.path.join(WORKSPACE, "racials", "server-dbc")
LOCALE_MASK = 16712190
R = lambda x: 9000000 + x       # noqa: E731
H = lambda n: 14000000 + n      # noqa: E731

# 3.3.5 numbers
E_SCHOOL_DAMAGE, E_DUMMY, E_APPLY_AURA, E_HEAL, E_TRIGGER, E_KNOCK_BACK, E_HEAL_PCT = 2, 3, 6, 10, 64, 98, 136
A_DUMMY, A_PERIODIC_DAMAGE, A_PERIODIC_HEAL, A_STUN, A_OBS_MOD_HEALTH, A_MOD_STAT = 4, 3, 8, 12, 20, 29
A_INC_SPEED, A_DEC_SPEED, A_PROC_TRIGGER, A_CRIT_HEAL, A_SWIM, A_ABSORB = 31, 33, 42, 50, 58, 69
A_DMG_DONE_PCT, A_DMG_TAKEN_PCT, A_HP_REGEN_PCT, A_SKILL, A_THREAT, A_FEATHER = 79, 87, 88, 98, 103, 105
A_POWER_REGEN_PCT, A_SPEED_ALWAYS, A_MOD_HP_PCT, A_HEAL_DONE_PCT, A_BASE_RES_PCT = 110, 129, 133, 136, 142
A_PUSHBACK, A_WATER_BREATHING, A_CRIT_DMG, A_DMG_VERSUS, A_MOUNTED_SPEED, A_HASTE = 149, 155, 163, 168, 172, 193
A_FLIGHT_MOUNTED_SPEED, A_PERIODIC_DUMMY, A_DISPEL_DURATION, A_CRIT_PCT, A_DMG_TAKEN_FLAT = 211, 226, 245, 290, 14
T_CASTER, T_ENEMY, T_ALLY, T_ANY, T_SRC_CASTER, T_SRC_ENEMY, T_SRC_ALLY = 1, 6, 21, 25, 22, 15, 30
T_DEST_ENEMY_AREA, T_DEST_ALLY_AREA, T_DEST_TARGET_ENEMY, T_CONE_ENEMY, T_DEST_DEST, T_DEST_CASTER = 16, 31, 53, 104, 87, 18
ATTR0_ABILITY, ATTR0_PASSIVE, ATTR0_HIDDEN, ATTR0_STOP_ATTACK, ATTR0_OUTDOORS = 0x10, 0x40, 0x80, 0x00100000, 0x00008000
ATTR0_NO_COMBAT_CAST = 0x10000000
ATTR3_DEATH_PERSISTENT = 0x00100000
ATTR1_NO_THREAT = 0x00000400
INT_TAKE_DAMAGE, INT_DIRECT_DAMAGE, INT_NOT_SEATED, INT_LANDING = 0x2, 0x01000000, 0x00040000, 0x02000000
INTERRUPT_CAST = 0x0F                     # movement, pushback, interrupt (3.3.5's casts' usual)
GCD_CATEGORY = 133
ROCKET_CATEGORY = 8225

ALL_SCHOOLS = 127
STRENGTH, AGILITY, INTELLECT = 0, 1, 3

RACES = {  # realm race -> (name, race bit)
    9: ("Goblin", 8), 22: ("Worgen", 21), 25: ("Pandaren (Alliance)", 24), 26: ("Pandaren (Horde)", 25),
    27: ("Nightborne", 26), 28: ("Highmountain Tauren", 27), 29: ("Void Elf", 28), 30: ("Lightforged Draenei", 29),
    31: ("Zandalari Troll", 30), 32: ("Kul Tiran", 31), 47: ("Dark Iron Dwarf", 11), 48: ("Vulpera", 12),
    49: ("Mag'har Orc", 13), 50: ("Mechagnome", 14), 59: ("Dracthyr (Alliance)", 16), 70: ("Dracthyr (Horde)", 15),
    84: ("Earthen (Horde)", 17), 85: ("Earthen (Alliance)", 18), 86: ("Haranir (Alliance)", 20), 91: ("Haranir (Horde)", 19),
    95: ("Skyborne: High Order", 22), 96: ("Skyborne: Windshaper", 23),
}
# racial skill line -> (name, realm races, retail line)
SKILLS = {
    790: ("Racial - Goblin", [9]), 789: ("Racial - Worgen", [22]), 12899: ("Racial - Pandaren", [25, 26]),
    2419: ("Racial - Nightborne", [27]), 2420: ("Racial - Highmountain Tauren", [28]), 2423: ("Racial - Void Elf", [29]),
    2421: ("Racial - Lightforged Draenei", [30]), 2721: ("Racial - Zandalari Troll", [31]), 2723: ("Racial - Kul Tiran", [32]),
    2597: ("Racial - Dark Iron Dwarf", [47]), 2775: ("Racial - Vulpera", [48]), 2598: ("Racial - Mag'har Orc", [49]),
    2774: ("Racial - Mechagnome", [50]), 2808: ("Racial - Dracthyr", [59, 70]), 2895: ("Racial - Earthen", [84, 85]),
    2930: ("Racial - Haranir", [86, 91]), 2980: ("Skyborne Racial", [95, 96]),
}


def eff(effect, aura=0, bp=0, misc=0, miscb=0, a=T_CASTER, b=0, radius=0, period=0, trigger=0, mechanic=0, perlevel=0.0,
        amplitude=0.0):
    return dict(effect=effect, aura=aura, bp=bp, misc=misc, miscb=miscb, a=a, b=b, radius=radius, period=period,
                trigger=trigger, mechanic=mechanic, perlevel=perlevel, amplitude=amplitude)


def aura(a_, bp=0, misc=0, miscb=0, **kw):
    return eff(E_APPLY_AURA, a_, bp, misc, miscb, **kw)


def passive(name_from, effects, desc, script=None, **kw):
    return dict(retail=name_from, passive=True, effects=effects, desc=desc, script=script, **kw)


def active(name_from, effects, desc, script=None, **kw):
    return dict(retail=name_from, passive=False, effects=effects, desc=desc, script=script, **kw)


VERSATILITY = [aura(A_DMG_DONE_PCT, 1, ALL_SCHOOLS), aura(A_HEAL_DONE_PCT, 1, ALL_SCHOOLS), aura(A_ABSORB, 0, ALL_SCHOOLS)]
VERSATILITY_TEXT = ("Increases your Versatility by 1%: damage and healing done increased by 1% and damage taken "
                    "reduced by 0.5%.")

# realm spell -> spec. "retail": the retail (or Forever) spell its name, icon, cooldowns and text come from.
# Every number below is retail's (the spell's own effect, cooldown, duration, range) unless a comment names its rule.
SPELLS = {
    # ---- Goblin -------------------------------------------------------------------------------------------------
    R(69070): active(69070, [eff(E_DUMMY, misc=200, bp=75)],
                     "Activates your rocket belt to jump forward.", "spell_bb_racial_rocket_jump",
                     category=ROCKET_CATEGORY),
    R(69041): active(69041, [eff(E_SCHOOL_DAMAGE, a=T_ENEMY, bp=0, perlevel=2.0)],
                     "Launches your belt rockets at an enemy, dealing $s1 fire damage.", None, category=ROCKET_CATEGORY,
                     bonus=(0.429, 0.5)),
    R(69044): passive(69044, [aura(A_DUMMY)], "Always receive the best possible gold discount, regardless of faction."),
    R(69046): active(69046, [eff(E_DUMMY)], "Calls in your friend, Gobber, allowing you bank access.",
                     "spell_bb_racial_pack_hobgoblin"),
    R(69042): passive(69042, [aura(A_HASTE, 1)], "Cash in on a $s1% increase to haste."),
    R(69045): passive(69045, [aura(A_SKILL, 5, 171)], "Alchemy skill increased by $s1."),
    # ---- Worgen -------------------------------------------------------------------------------------------------
    R(68992): active(68992, [aura(A_SPEED_ALWAYS, 40)],
                     "Activates your true form, increasing current movement speed by an additional $s1% for $d."),
    R(68975): passive(68975, [aura(A_CRIT_PCT, 1)], "Increases critical strike chance by $s1%."),
    R(68976): passive(68976, [aura(A_DMG_TAKEN_PCT, -1, 40)], "Reduces Shadow and Nature damage taken by $s1%."),
    R(68978): passive(68978, [aura(A_SKILL, 5, 393)], "Increases your Skinning Skill by $s1."),
    # Running Wild: 3.3.5's mount state (aura 78, no mount model: the Worgen body runs) at 3.3.5's ground mount speeds by
    # riding skill (60% at 75, 100% at 150, as its mounts' aura 32); retail's visual 189985 drawn by the client
    R(87840): active(87840, [aura(78, 0, 0), aura(32, 60)], "Drop to all fours to run as fast as a wild animal.",
                     "spell_bb_racial_running_wild", attr0=ATTR0_OUTDOORS, visual=200000 + 189985,
                     aura_text="Increases ground speed by $s2%."),
    R(406087): active(406087, [aura(A_DUMMY)],
                      "Activate to control your worgen instincts and automatically assume human form when you leave "
                      "combat.", "spell_atherion_alternate_form", infinite=True,
                      aura_text="Assume human form when you leave combat."),
    # ---- Pandaren -----------------------------------------------------------------------------------------------
    R(107079): active(107079, [aura(A_STUN, a=T_ENEMY)],
                      "Strikes the target with lightning speed, incapacitating them for $d, and turns off your attack.",
                      None, aura_interrupt=INT_TAKE_DAMAGE, attr0=ATTR0_STOP_ATTACK),
    R(107072): passive(107072, [aura(A_DUMMY, 100)],
                       "Your love of food allows you to receive $s1% more of the stats from Well Fed effects."),
    R(107073): passive(107073, [aura(A_SKILL, 5, 185)], "Your Cooking skill is increased by $s1."),
    R(107074): passive(107074, [aura(A_DUMMY, 100)], "You earn twice as much rested experience."),
    R(107076): passive(107076, [aura(A_DUMMY, -50)], "You take half falling damage."),
    # ---- Nightborne ---------------------------------------------------------------------------------------------
    R(260364): active(260364, [eff(E_SCHOOL_DAMAGE, a=T_SRC_CASTER, b=T_SRC_ENEMY, radius=8),
                               aura(A_DEC_SPEED, -80, a=T_SRC_CASTER, b=T_SRC_ENEMY, radius=8)],
                      "Deals Arcane damage equal to 75% of your spell power or 150% of your attack power, whichever is "
                      "higher, to nearby enemies and reduces their movement speed by 80%. Lasts $d.",
                      "spell_bb_racial_power_damage", duration=8000),
    R(255661): active(255661, [eff(E_DUMMY)], "Conjure up an Eldritch Grimoire, allowing you mail access for $d.",
                      "spell_bb_racial_cantrips", duration=90000),
    R(255665): passive(255665, [aura(A_DMG_DONE_PCT, 1, 126)], "Increases magical damage dealt by $s1%."),
    R(255664): passive(255664, [aura(A_DMG_TAKEN_PCT, -1, 64)], "Reduces Arcane damage taken by 1%."),
    R(255663): passive(255663, [aura(A_SKILL, 5, 773)], "Inscription skill increased by $s1."),
    # ---- Highmountain Tauren ------------------------------------------------------------------------------------
    R(255654): active(255654, [aura(A_SPEED_ALWAYS, 200), aura(A_PERIODIC_DUMMY, period=100)],
                      "Charge forward for $d, knocking enemies down for 1.5 sec.", "spell_bb_racial_bull_rush"),
    R(255723): active(255723, [aura(A_STUN, a=T_ENEMY)], "", None, hidden=True, triggered_part=True),
    R(255659): passive(255659, [aura(A_ABSORB, 0, ALL_SCHOOLS)],
                       "Reduces damage taken from each attack by 0.9% of your Stamina.", "spell_bb_racial_rugged_tenacity"),
    R(255658): passive(255658, VERSATILITY, VERSATILITY_TEXT, "spell_bb_racial_versatility"),
    R(255656): passive(255656, [aura(A_DUMMY)], "You have a chance to loot additional meat and fish.", None),
    R(255655): passive(255655, [aura(A_SKILL, 5, 186)], "Increases your Mining Skill by $s1."),
    # ---- Void Elf -----------------------------------------------------------------------------------------------
    R(256948): active(256948, [eff(E_DUMMY)],
                      "Tear a rift in space. Reactivate this ability within 8 sec to teleport through the rift.",
                      "spell_bb_racial_spatial_rift", cooldown_override=0, duration=0),
    H(8): active(256948, [aura(A_DUMMY)], "", None, triggered_part=True, duration=8000,
                 aura_text="Reactivate Spatial Rift to teleport through the rift."),
    R(255669): passive(255669, [aura(A_PROC_TRIGGER, trigger=R(256374))],
                       "Your abilities have a chance to empower you with the essence of the Void, increasing your damage "
                       "and healing by $256374s1% for 12 sec.", None, ppm=1.0, proc_flags=0x00015550),
    R(256374): active(256374, [aura(A_DMG_DONE_PCT, 5, ALL_SCHOOLS), aura(A_HEAL_DONE_PCT, 5, ALL_SCHOOLS)],
                      "", None, triggered_part=True, aura_text="Damage and healing increased by $s1%."),
    R(255670): passive(255670, [aura(A_PUSHBACK, 100)], "Your spell casts are not delayed by taking damage."),
    R(255667): passive(255667, [aura(A_DUMMY, 50)], "Reduces the cost of Transmogrification by $s1%."),
    R(255668): passive(255668, [aura(A_DMG_TAKEN_PCT, -1, 96)], "Reduces Shadow damage taken by 1%."),
    # ---- Lightforged Draenei ------------------------------------------------------------------------------------
    R(255647): active(255647, [eff(E_DUMMY, a=T_ENEMY, bp=3)],
                      "Call down a strike of Holy energy, dealing Holy damage equal to 420% of your spell power or "
                      "attack power, whichever is higher, to enemies within 10 yards after 3 sec.",
                      "spell_bb_racial_lights_judgment"),
    R(256893): active(256893, [eff(E_SCHOOL_DAMAGE, a=T_DEST_DEST, b=T_DEST_ENEMY_AREA, radius=10)], "",
                      "spell_bb_racial_power_damage", triggered_part=True),
    R(255652): passive(255652, [aura(A_DUMMY)],
                       "Erupt with Light upon death, dealing Holy damage to enemies within 5 yards and healing allies "
                       "within 8 yards."),
    R(256896): active(256896, [eff(E_SCHOOL_DAMAGE, a=T_SRC_CASTER, b=T_SRC_ENEMY, radius=5),
                               eff(E_HEAL, a=T_SRC_CASTER, b=T_SRC_ALLY, radius=8)], "",
                      "spell_bb_racial_lights_reckoning", triggered_part=True,
                      attr0=0x00800000),
    R(255651): passive(255651, [aura(A_DMG_TAKEN_PCT, -1, 2), aura(A_HEAL_DONE_PCT, 1, ALL_SCHOOLS)],
                       "Reduces Holy damage taken by 1% and increases healing done by $s2%."),
    R(255650): passive(255650, [aura(A_SKILL, 5, 164)], "Blacksmithing skill increased by $s1."),
    R(259930): active(259930, [eff(E_DUMMY)], "Summon a Forge of Light, enabling Blacksmithing.",
                      "spell_bb_racial_forge_of_light", duration=120000),
    R(255653): passive(255653, [aura(A_DUMMY, 20)], "Experience gains from killing Demons increased by $s1%."),
    # ---- Zandalari Troll ----------------------------------------------------------------------------------------
    R(291944): active(291944, [aura(A_PERIODIC_DUMMY, period=1000)],
                      "Regenerate 49.5% of your maximum health over $d, interrupted by direct damage.",
                      "spell_bb_racial_regeneratin", aura_interrupt=INT_DIRECT_DAMAGE,
                      aura_text="Regenerating 8.25% of maximum health every second."),
    R(292752): active(292752, [eff(E_DUMMY)],
                      "Choose your Loa. Each Loa offers unique powers.", "spell_bb_racial_embrace_of_the_loa"),
    R(292359): active(292359, [aura(A_PROC_TRIGGER, trigger=R(292474))],
                      "Your healing abilities have a chance to heal their target for 198% of your spell power or attack "
                      "power, whichever is higher.", None, loa=True, ppm=5.0, proc_flags=0x00004400),
    R(292474): active(292474, [eff(E_HEAL, a=T_ANY)], "", "spell_bb_racial_power_heal", triggered_part=True),
    R(292360): active(292360, [aura(A_PROC_TRIGGER, trigger=R(292380))],
                      "Your damaging abilities have a chance to deal Shadow damage equal to 22% of your spell power or "
                      "attack power, whichever is higher, and heal you for 100% of the damage done.", None, loa=True,
                      ppm=3.0, proc_flags=0x00011110),
    R(292380): active(292380, [eff(9, a=T_ENEMY, amplitude=1.0)], "", "spell_bb_racial_power_damage", triggered_part=True),
    R(292361): active(292361, [aura(A_PROC_TRIGGER, trigger=R(292463))],
                      "Your abilities have a chance to grant you 4% Critical Strike for 12 sec.", None, loa=True, ppm=1.0,
                      proc_flags=0x00015550),
    R(292463): active(292463, [aura(A_CRIT_PCT, 4)], "", None, triggered_part=True, aura_text="Grants $s1% Critical Strike."),
    R(292362): active(292362, [aura(A_SPEED_ALWAYS, 5)], "Increase movement speed by $s1%.", None, loa=True),
    R(292363): active(292363, [aura(A_PROC_TRIGGER, trigger=R(292473))],
                      "Your damaging abilities have a chance to cause the target to bleed for 22.5% of your spell power "
                      "or attack power, whichever is higher, over 6 sec. This effect stacks up to 3 times.", None,
                      loa=True, ppm=12.0, proc_flags=0x00011150),
    R(292473): active(292473, [aura(A_PERIODIC_DAMAGE, a=T_ENEMY, period=2000, mechanic=15)], "",
                      "spell_bb_racial_kimbul_bleed", triggered_part=True, stacks=3),
    R(292364): active(292364, [aura(A_PROC_TRIGGER, trigger=R(292486))],
                      "Taking damage has a chance to grant you additional Health equal to 130% and Armor equal to 2% of "
                      "your spell power or attack power, whichever is higher.", None, loa=True, ppm=1.0,
                      proc_flags=0x000A22A8),
    R(292486): active(292486, [aura(34), aura(22, 0, 1)], "", "spell_bb_racial_kragwa",
                      triggered_part=True, aura_text="Health and Armor increased."),
    R(291619): passive(291619, [aura(A_DUMMY, 2)], "Increases gold earned from creatures by $s1%."),
    R(281954): active(281954, [aura(A_FEATHER)], "Reduces your falling speed for $d.", None,
                      aura_interrupt=INT_LANDING, aura_text="Falling speed reduced."),
    # ---- Kul Tiran ----------------------------------------------------------------------------------------------
    R(287712): active(287712, [eff(E_SCHOOL_DAMAGE, a=T_ENEMY), aura(A_STUN, a=T_ENEMY),
                               eff(E_KNOCK_BACK, a=T_ENEMY, bp=60, misc=300)],
                      "Wind up, then unleash your might upon your foe, dealing Physical damage equal to 75% of your "
                      "spell power or attack power, whichever is higher, stunning for $d, and knocking them back "
                      "substantially.", "spell_bb_racial_power_damage"),
    R(291442): passive(291442, [aura(A_SKILL, 2, 202), aura(A_SKILL, 2, 197), aura(A_SKILL, 2, 171)],
                       "Skill in all professions increased by $s1.", None, links=[H(2), H(3), H(4)]),
    H(2): passive(291442, [aura(A_SKILL, 2, 164), aura(A_SKILL, 2, 182), aura(A_SKILL, 2, 755)], "", None, hidden=True),
    H(3): passive(291442, [aura(A_SKILL, 2, 165), aura(A_SKILL, 2, 186), aura(A_SKILL, 2, 393)], "", None, hidden=True),
    H(4): passive(291442, [aura(A_SKILL, 2, 333), aura(A_SKILL, 2, 773)], "", None, hidden=True),
    R(291417): passive(291417, [aura(A_DMG_TAKEN_PCT, -1, 8), aura(A_DMG_TAKEN_PCT, -1, 16)],
                       "Reduces Frost and Nature damage taken by 1%."),
    R(291622): passive(291622, [aura(A_WATER_BREATHING, 50), aura(A_SWIM, 10)],
                       "Hold your breath for $s1% longer and swim $s2% faster."),
    R(291628): passive(291628, [aura(A_DUMMY, 2)],
                       "Increases Versatility by 1%. When you take damage, heal for $s1% of that amount over 4 sec.",
                       "spell_bb_racial_brush_it_off", links=[H(1)], proc_flags=0x000A22A8, proc_chance=100),
    H(1): passive(291628, VERSATILITY, "", "spell_bb_racial_versatility", hidden=True),
    R(291843): active(291843, [aura(A_PERIODIC_HEAL, period=2000)], "", None, triggered_part=True, duration=4000,
                      aura_text="Healing."),
    # ---- Dark Iron Dwarf ----------------------------------------------------------------------------------------
    R(265221): active(265221, [eff(E_DUMMY)],
                      "Removes all poison, disease, curse, magic, and bleed effects and increases your primary stat by "
                      "three times Fireblood's amount and an additional amount for each effect removed. Lasts 8 sec.",
                      "spell_bb_racial_fireblood"),
    R(265226): active(265226, [aura(A_MOD_STAT, 0, STRENGTH), aura(A_MOD_STAT, 0, AGILITY), aura(A_MOD_STAT, 0, INTELLECT)],
                      "", None, triggered_part=True, duration=8000,
                      aura_text="Primary stat increased by $w1."),
    R(265223): passive(265223, [aura(A_PERIODIC_DUMMY, period=1000)], "While indoors, move 4% faster.",
                       "spell_bb_racial_dungeon_delver"),
    H(7): active(265223, [aura(A_SPEED_ALWAYS, 4)], "", None, hidden=True, triggered_part=True, infinite=True),
    R(265222): passive(265222, [aura(A_SKILL, 5, 164)], "Increases Blacksmithing skill by $s1."),
    R(265225): active(265225, [eff(E_DUMMY)],
                      "While outdoors, summon a Mole Machine that tunnels through the earth to Blackrock Mountain.",
                      "spell_bb_racial_mole_machine", attr0=ATTR0_OUTDOORS),
    R(265224): passive(265224, [aura(A_DMG_TAKEN_PCT, -1, 1)], "Reduces damage taken from Physical attacks by 1%."),
    # ---- Vulpera ------------------------------------------------------------------------------------------------
    R(312411): active(312411, [eff(E_DUMMY, a=T_ANY)],
                      "Pull a trick from the bag and use it on target enemy or ally. Enemies take damage equal to 252% "
                      "of your spell power or attack power, whichever is higher, and are snared by 80% for 4 sec, while "
                      "allies are healed for 378% and move 20% faster for 4 sec.", "spell_bb_racial_bag_of_tricks"),
    R(315084): active(315084, [eff(E_SCHOOL_DAMAGE, a=T_ENEMY), aura(A_DEC_SPEED, -80, a=T_ENEMY)], "",
                      "spell_bb_racial_power_damage", triggered_part=True, aura_text="Movement speed snared by $s2%."),
    R(317829): active(317829, [eff(E_HEAL, a=T_ALLY), aura(A_SPEED_ALWAYS, 20, a=T_ALLY)], "",
                      "spell_bb_racial_power_heal", triggered_part=True, aura_text="Movement speed increased by $s2%."),
    R(312370): active(312370, [eff(E_DUMMY)], "Make a camp at this location. Can only be used outdoors.",
                      "spell_bb_racial_make_camp", attr0=ATTR0_OUTDOORS),
    R(312372): active(312372, [eff(E_DUMMY)], "Return to your camp.", "spell_bb_racial_return_to_camp"),
    R(312215): passive(312215, [aura(A_ABSORB, 0, ALL_SCHOOLS)],
                       "When you first take damage from an enemy, reduce that damage by 5% of your maximum health.",
                       "spell_bb_racial_nose_for_trouble"),
    R(312198): passive(312198, [aura(A_DMG_TAKEN_PCT, -1, 4)], "Reduces Fire damage taken by 1%."),
    # ---- Mag'har Orc --------------------------------------------------------------------------------------------
    R(274738): active(274738, [eff(E_DUMMY)],
                      "Invoke the spirits of your ancestors, granting you Critical Strike or Haste, whichever of the "
                      "two is higher, for 15 sec.", "spell_bb_racial_ancestral_call"),
    R(274739): active(274739, [aura(A_CRIT_PCT)], "", None, triggered_part=True, aura_text="Critical strike increased by $s1%."),
    R(274740): active(274740, [aura(A_HASTE)], "", None, triggered_part=True, aura_text="Haste increased by $s1%."),
    R(273216): passive(273216, [aura(A_MOUNTED_SPEED, 10), aura(A_FLIGHT_MOUNTED_SPEED, 10)],
                       "Increases mounted speed by $s1%."),
    R(273217): passive(273217, [aura(A_DUMMY, 10)], "Increases pet health by $s1%.", None, pet_aura=H(5)),
    H(5): active(273217, [aura(A_MOD_HP_PCT, 10)], "", None, hidden=True, triggered_part=True, infinite=True),
    R(273220): passive(273220, [aura(A_DISPEL_DURATION, -10, 4), aura(A_DISPEL_DURATION, -10, 2),
                                aura(A_DISPEL_DURATION, -10, 3)],
                       "Reduces the duration of Poisons, Diseases, and Curses by 10%."),
    # ---- Mechagnome ---------------------------------------------------------------------------------------------
    R(312924): active(312924, [aura(A_THREAT, -5000)], "Summon Organic Light duplicates to distract your foes for $d.",
                      None, aura_text="Deploying distractions."),
    R(312923): passive(312923, [aura(A_PERIODIC_DUMMY, period=5000)],
                       "You gather and analyze combat data every 5 sec, increasing your primary stat, stacking up to 10 "
                       "times. The data decays while out of combat.", "spell_bb_racial_combat_analysis"),
    R(313424): active(313424, [aura(A_MOD_STAT, 0, STRENGTH), aura(A_MOD_STAT, 0, AGILITY), aura(A_MOD_STAT, 0, INTELLECT)],
                      "", None, triggered_part=True, duration=60000,
                      aura_text="Primary stat increased by $w1."),
    R(312896): passive(312896, [aura(A_DUMMY)],
                       "You function as a personal Blacksmithing Anvil, Cooking Fire, and Mining Forge. In addition, "
                       "your limbs include every profession tool."),
    R(312890): active(312890, [eff(33, a=26, misc=1, bp=0, perlevel=5.0)],
                      "Allows opening of locked chests and doors that require a Lockpicking skill of up to five times "
                      "your level.", None),
    R(312916): passive(312916, [aura(A_DUMMY, 20)],
                       "When you fall below $s1% health, heal for 15% of your maximum health. This effect cannot occur "
                       "more than once every 150 sec.", "spell_bb_racial_emergency_failsafe",
                       proc_flags=0x000A22A8, proc_chance=100),
    R(313010): active(313010, [eff(E_HEAL_PCT, bp=15)], "", None, triggered_part=True),
    R(313015): active(313015, [aura(A_DUMMY)], "", None, triggered_part=True, duration=150000,
                      aura_text="You've recently triggered Emergency Failsafe and cannot benefit from it again."),
    # ---- Dracthyr -----------------------------------------------------------------------------------------------
    R(357214): active(357214, [eff(E_KNOCK_BACK, a=T_SRC_CASTER, b=T_CONE_ENEMY, radius=15, bp=80, misc=150),
                               aura(A_DEC_SPEED, -70, a=T_SRC_CASTER, b=T_CONE_ENEMY, radius=15)],
                      "With a powerful flap of your wings, knock away enemies in front of you.", None,
                      aura_text="Movement speed reduced by $s2%."),
    R(358733): active(358733, [aura(A_FEATHER)], "Reduces your falling speed.", None, aura_interrupt=INT_LANDING,
                      aura_text="Falling speed reduced."),
    R(365575): passive(365575, [aura(A_DMG_DONE_PCT, 1, ALL_SCHOOLS), aura(A_HEAL_DONE_PCT, 1, ALL_SCHOOLS)],
                       "Increases your mastery by 1 point: damage and healing done increased by 1%."),
    # ---- Earthen ------------------------------------------------------------------------------------------------
    R(436344): active(436344, [eff(E_SCHOOL_DAMAGE, a=T_SRC_CASTER, b=T_CONE_ENEMY, radius=30),
                               eff(E_HEAL, a=T_SRC_CASTER, b=T_SRC_ALLY, radius=30), eff(E_DUMMY)],
                      "Invoke the power of Azerite to harm your foes and aid your allies: deals Fire damage equal to 200% "
                      "of your spell power or attack power, whichever is higher, to enemies in front of you, heals "
                      "allies for 100%, and deals 75% additional Fire damage to the highest health enemy.",
                      "spell_bb_racial_azerite_surge", school=4, duration=0),
    R(451940): active(451940, [eff(E_SCHOOL_DAMAGE, a=T_ENEMY)], "", "spell_bb_racial_power_damage",
                      triggered_part=True, school=4),
    R(436340): passive(436340, [aura(A_BASE_RES_PCT, 10, 1)], "Base armor from equipped items is increased by $s1%."),
    R(448924): passive(448924, [aura(A_DUMMY, 200)],
                       "When you gain experience for exploring a location, gain $s1% additional exploration experience."),
    R(461063): active(461063, [aura(A_OBS_MOD_HEALTH, 5, period=1000), aura(A_PERIODIC_DUMMY, period=1000)],
                      "Draws upon your inner energy, restoring 100% of your maximum health and mana over $d. Must "
                      "remain seated during contemplation.", "spell_bb_racial_quiet_contemplation", aura_interrupt=INT_NOT_SEATED, attr0=ATTR0_NO_COMBAT_CAST,
                      aura_text="Restores $s1% health per second, and mana."),
    # ---- Haranir ------------------------------------------------------------------------------------------------
    R(1237885): active(1237885, [eff(E_DUMMY, a=T_DEST_DEST)],
                       "Command powerful thorns to assault enemies and heal allies within 10 yds of the target area.",
                       "spell_bb_racial_thorn_bloom_cast", ground=True, school=8),
    R(1238474): active(1238474, [eff(E_SCHOOL_DAMAGE, a=T_DEST_DEST, b=T_DEST_ENEMY_AREA, radius=10),
                                 aura(A_PERIODIC_DAMAGE, a=T_DEST_DEST, b=T_DEST_ENEMY_AREA, radius=10, period=1000)],
                       "", "spell_bb_racial_thorn_bloom", triggered_part=True, school=8,
                       extra_scripts=["spell_bb_racial_power_periodic"],
                       aura_text="Enduring Nature damage every $t2 sec."),
    R(1238467): active(1238467, [eff(E_HEAL, a=T_DEST_DEST, b=T_DEST_ALLY_AREA, radius=10),
                                 aura(A_PERIODIC_HEAL, a=T_DEST_DEST, b=T_DEST_ALLY_AREA, radius=10, period=1000)],
                       "", "spell_bb_racial_thorn_bloom", triggered_part=True, school=8,
                       extra_scripts=["spell_bb_racial_power_periodic"], aura_text="Healing every $t2 sec."),
    R(1238623): passive(1238623, [aura(A_CRIT_DMG, 1, ALL_SCHOOLS), aura(A_CRIT_HEAL, 1)],
                        "Increases critical strike damage by $s1%. Increases critical strike healing by $s2%."),
    R(1238648): passive(1238648, [aura(A_SKILL, 5, 182)], "Increases Herbalism skill by $s1."),
    R(1238677): passive(1238677, [aura(A_DUMMY, 10), aura(A_DMG_VERSUS, 1, 9)],
                        "Experience gains from killing Beasts and Elementals increased by $s1%. Damage dealt to Beasts "
                        "and Elementals increased by $s2%."),
    R(1238686): active(1238686, [eff(E_DUMMY)], "Perform a ritualistic dance to teleport to Teldrassil's roots.",
                       "spell_bb_racial_rootwalking"),
    # ---- Skyborne (Forever) -------------------------------------------------------------------------------------
    R(1259416): active(1259416, [aura(A_FEATHER), eff(E_DUMMY, misc=-150)],
                       "Glide downward through the air for $d while controlling your direction of travel.",
                       "spell_bb_racial_walk_on_air", source="forever", aura_text="Walking on air."),
    R(1259705): active(1259705, [eff(E_TRIGGER, trigger=R(1270842))],
                       "Tap into the power of the leylines, increasing your Health and Mana regeneration by 50% for 15 sec.",
                       None, source="forever"),
    R(1270842): active(1270842, [aura(A_POWER_REGEN_PCT, 50, 0), aura(A_HP_REGEN_PCT, 50)], "", None, source="forever",
                       triggered_part=True, aura_text="Mana and health regeneration rate increased by $s1%."),
    R(1259686): active(1259686, [eff(E_TRIGGER, trigger=R(1259688))],
                       "Draw power from a convergence of elements and receive its blessing, increasing your movement "
                       "and mounted movement speeds by 15% for 30 sec.", None, source="forever"),
    R(1259688): active(1259688, [aura(A_INC_SPEED, 15), aura(A_MOUNTED_SPEED, 15)], "", None, source="forever",
                       triggered_part=True, aura_text="Movement speed and mounted movement speed increased by $s1%."),
    R(1259710): passive(1259710, [aura(A_HASTE, 2)], "Increases your spellcasting, melee, and ranged Haste by $s1%.",
                        source="forever"),
    R(1259707): passive(1259707, [aura(A_DMG_VERSUS, 5, 8)], "Damage dealt versus Elementals increased by $s1%.",
                        source="forever"),
}

# racial skill line -> its abilities (learned with the skill), with the race mask when only some of its races learn one
LINE_SPELLS = {
    790: [R(69070), R(69041), R(69044), R(69046), R(69042), R(69045)],
    789: [68996, R(68992), R(68975), R(68976), R(68978), R(87840), R(406087)],
    12899: [R(107079), R(107072), R(107073), R(107074), R(107076)],
    2419: [R(260364), R(255661), R(255665), R(255664), R(255663)],
    2420: [R(255654), R(255659), R(255658), R(255656), R(255655)],
    2423: [R(256948), R(255669), R(255670), R(255667), R(255668)],
    2421: [R(255647), R(255652), R(255651), R(255650), R(259930), R(255653)],
    2721: [R(291944), R(292752), R(291619), R(281954)],
    2723: [R(287712), R(291442), R(291417), R(291622), R(291628)],
    2597: [R(265221), R(265223), R(265222), R(265225), R(265224)],
    2775: [R(312411), R(312370), R(312372), R(312215), R(312198)],
    2598: [R(274738), R(273216), R(273217), R(273220)],
    2774: [R(312924), R(312923), R(312896), R(312890), R(312916)],
    2808: [9351239, R(357214), R(358733), R(365575)],
    2895: [R(436344), R(436340), R(448924), R(461063)],
    2930: [R(1237885), R(1238623), R(1238648), R(1238677), R(1238686)],
    2980: [R(1259416), (R(1259705), 95), (R(1259686), 96), R(1259710), R(1259707)],
}

# retail's racials the realm leaves out, and why (the docs' table)
LEFT_OUT = [
    ("Vulpera", 312425, "Rummage Your Bag", "changes only which of the Bag's tricks is drawn; the realm's Bag has one trick"),
    ("Vulpera", 317795, "Alpaca Saddlebags", "the 3.3.5 client's backpack has 16 slots fixed in its UI (needs a client change)"),
    ("Dracthyr", 369536, "Soar", "Evoker-only skyriding (retail class and flight model)"),
    ("Dracthyr", 360009, "Expedited Takeoff / Familiar Skies", "reduces Soar's cooldown"),
    ("Dracthyr", 366489, "Discerning Eye", "Perception: a retail profession stat the realm has not got"),
    ("Earthen", 436341, "Ingest Minerals", "Khaz Algar gems and retail Well Fed: no realm equivalent chosen (owner decision)"),
    ("Earthen", 436339, "Hyper Productive", "Finesse: a retail profession stat the realm has not got"),
]


# ------------------------------------------------------------------------------------------------------------------
def dbc(name):
    b = open(os.path.join(SERVER_DBC, name), "rb").read()
    _, n, f, rs, _ = struct.unpack_from("<4s4I", b)
    return [struct.unpack_from("<%dI" % f, b, 20 + i * rs) for i in range(n)], b[20 + n * rs:]


def floats(row, i):
    return struct.unpack("<f", struct.pack("<I", row[i]))[0]


class Index:
    def __init__(self):
        self.duration = {(r[1] if r[1] < 0x80000000 else r[1] - (1 << 32)): r[0] for r in reversed(dbc("SpellDuration.dbc")[0])
                         if r[2] == 0}
        self.cast = {r[1]: r[0] for r in reversed(dbc("SpellCastTimes.dbc")[0]) if r[2] == 0}
        self.range = {}
        for r in reversed(dbc("SpellRange.dbc")[0]):
            if floats(r, 1) == 0 and floats(r, 2) == 0 and floats(r, 3) == floats(r, 4):
                self.range.setdefault(floats(r, 3), r[0])
        self.radius = {}
        for r in reversed(dbc("SpellRadius.dbc")[0]):
            if floats(r, 2) == 0:
                self.radius.setdefault(floats(r, 1), r[0])

    def of(self, table, value):
        if value in table:
            return table[value]
        raise SystemExit("no 3.3.5 index row for %r" % (value,))


def retail_data():
    d = {}
    for f in ("retail.json", "retail2.json", "retail3.json", "retail4.json", "retail5.json"):
        d.update({int(k): v for k, v in json.load(open(os.path.join(HERE, f))).items()})
    forever = {int(k): v for k, v in json.load(open(os.path.join(HERE, "forever.json"))).items()}
    return d, forever


def first(rows):
    return (rows or [{}])[0]


def taken_ids(core):
    ids = {r[0] for r in dbc("Spell.dbc")[0]}
    pattern = re.compile(r"^\((\d+),", re.M)
    for path in glob.glob(os.path.join(core, "data", "sql", "**", "*.sql"), recursive=True) + \
            glob.glob(os.path.join(core, "modules", "*", "data", "**", "*.sql"), recursive=True):
        if os.path.basename(path).startswith("zzzzz_rev_20261204_04_bb_retail_racials"):
            continue
        text = open(path, encoding="utf-8", errors="replace").read()
        if re.search(r"INTO `?spell_dbc", text):
            ids.update(int(m.group(1)) for m in pattern.finditer(text))
    return ids


def build(core, client):
    retail, forever = retail_data()
    index = Index()
    icons = json.load(open(os.path.join(HERE, "icons.json")))
    taken = taken_ids(core)
    clash = sorted(s for s in SPELLS if s in taken)
    if clash:
        raise SystemExit("spell ids already used: %s" % clash)

    icon_floor = max(r[0] for r in dbc("SpellIcon.dbc")[0])
    icon_ids = {}
    rows = {}
    for sid, spec in sorted(SPELLS.items()):
        src = (forever if spec.get("source") == "forever" else retail)[spec["retail"]]
        misc = first(src.get("SpellMisc"))
        cd = first(src.get("SpellCooldowns"))
        cats = first(src.get("SpellCategories"))
        part = spec.get("triggered_part") or spec.get("hidden")
        v = {"ID": sid, "EquippedItemClass": -1, "SpellLevel": 1, "BaseLevel": 0, "MaxLevel": 0, "Speed": 0.0,
             "SchoolMask": spec.get("school", misc.get("SchoolMask", 1) or 1), "DefenseType": cats.get("DefenseType", 0),
             "PreventionType": cats.get("PreventionType", 0), "DispelType": cats.get("DispelType", 0),
             "Mechanic": cats.get("Mechanic", 0), "PowerType": 0}
        attr0 = ATTR0_ABILITY | spec.get("attr0", 0)
        attr3 = 0
        if spec["passive"]:
            attr0 |= ATTR0_PASSIVE
            attr3 |= ATTR3_DEATH_PERSISTENT
        if spec.get("hidden"):
            attr0 |= ATTR0_HIDDEN
        if spec.get("loa") or spec.get("infinite"):
            attr3 |= ATTR3_DEATH_PERSISTENT
        v["Attributes"], v["AttributesEx3"] = attr0, attr3
        v["AttributesEx"] = ATTR1_NO_THREAT if spec["passive"] else 0
        cast = (src.get("castTime") or {}).get("Base", 0) or 0
        v["CastingTimeIndex"] = 1 if part else index.of(index.cast, cast)
        if cast and not part:
            v["InterruptFlags"] = INTERRUPT_CAST
        if spec["passive"] or spec.get("loa") or spec.get("infinite"):
            duration = -1
        else:
            duration = spec.get("duration", (src.get("duration") or {}).get("Duration", 0) or 0)
        v["DurationIndex"] = index.of(index.duration, duration) if duration else 0
        rng = (src.get("range") or {}).get("RangeMax") or [0.0, 0.0]
        reach = max(rng) if not spec["passive"] else 0.0
        if any(e["a"] in (T_ENEMY, T_ALLY, T_ANY, 26) for e in spec["effects"]) or spec.get("ground"):
            v["RangeIndex"] = index.of(index.range, float(reach or 5.0))
        else:
            v["RangeIndex"] = 1
        if not part and not spec["passive"] and not spec.get("loa"):
            v["RecoveryTime"] = cd.get("RecoveryTime", 0) or 0
            v["CategoryRecoveryTime"] = cd.get("CategoryRecoveryTime", 0) or 0
            v["StartRecoveryTime"] = cd.get("StartRecoveryTime", 0) or 0
            v["StartRecoveryCategory"] = GCD_CATEGORY if v["StartRecoveryTime"] else 0
            if spec.get("category"):
                v["Category"] = spec["category"]
            elif v["CategoryRecoveryTime"]:
                v["Category"] = 0
                v["RecoveryTime"] = max(v["RecoveryTime"], v["CategoryRecoveryTime"])
                v["CategoryRecoveryTime"] = 0
            if "cooldown_override" in spec:
                v["RecoveryTime"] = spec["cooldown_override"]
        v["AuraInterruptFlags"] = spec.get("aura_interrupt", 0)
        if spec.get("proc_flags"):
            v["ProcTypeMask"] = spec["proc_flags"]
            v["ProcChance"] = spec.get("proc_chance", 100 if spec.get("ppm") is None else 0)
        if spec.get("stacks"):
            v["CumulativeAura"] = spec["stacks"]
        if spec.get("ground"):
            v["Targets"] = 0x40   # TARGET_FLAG_DEST_LOCATION
        for n, e in enumerate(spec["effects"], 1):
            v["Effect_%d" % n] = e["effect"]
            v["EffectAura_%d" % n] = e["aura"]
            v["EffectBasePoints_%d" % n] = e["bp"] - 1
            v["EffectDieSides_%d" % n] = 1
            v["EffectRealPointsPerLevel_%d" % n] = e["perlevel"]
            v["EffectMiscValue_%d" % n] = e["misc"]
            v["EffectMiscValueB_%d" % n] = e["miscb"]
            v["ImplicitTargetA_%d" % n] = e["a"]
            v["ImplicitTargetB_%d" % n] = e["b"]
            v["EffectRadiusIndex_%d" % n] = index.of(index.radius, float(e["radius"])) if e["radius"] else 0
            v["EffectAuraPeriod_%d" % n] = e["period"]
            v["EffectTriggerSpell_%d" % n] = e["trigger"]
            v["EffectMechanic_%d" % n] = e["mechanic"]
            v["EffectMultipleValue_%d" % n] = e["amplitude"]
            v["EffectChainAmplitude_%d" % n] = 1.0
            v["EffectBonusMultiplier_%d" % n] = 1.0
        fdid = misc.get("SpellIconFileDataID", 0)
        if fdid and icons.get(str(fdid)) and not part:
            if fdid not in icon_ids:
                icon_ids[fdid] = None
            v["_icon"] = fdid
        else:
            v["SpellIconID"] = 1
        v["Name_Lang_enUS"] = src.get("name") or ""
        if not part:
            v["NameSubtext_Lang_enUS"] = "Racial Passive" if spec["passive"] else "Racial"
        v["Description_Lang_enUS"] = spec["desc"]
        v["AuraDescription_Lang_enUS"] = spec.get("aura_text", "")
        v["SpellVisualID_1"] = spec.get("visual", 0)
        rows[sid] = v
    for fdid in FORM_ICONS.values():
        icon_ids.setdefault(fdid, None)
    for n, fdid in enumerate(sorted(icon_ids), 1):
        icon_ids[fdid] = icon_floor + n
    for v in rows.values():
        if "_icon" in v:
            v["SpellIconID"] = icon_ids[v.pop("_icon")]
    forms = form_rows(core, icon_ids)
    write_sql(core, rows, icon_ids)
    write_client(client, {**rows, **forms}, icon_ids, icons)
    write_doc(client, rows, retail, forever)
    write_scaling(core)


SPELL_COLUMNS = None
# the form spells (zzzzz_rev_20261204_03_bb_retail_forms.sql) and the retail icon each is drawn with: Two Forms' 5356 is
# Ascension's ability_monk_forcesphere_arcane, Visage's 5357 no SpellIcon row of the game's. Neither is hidden
# (Attributes 0x80): a hidden spell never enters 3.3.5's spellbook; the form's state aura shows as a buff instead
FORM_ICONS = {68996: 463876, 9351239: 4622487}
FORMS_SQL = os.path.join("data", "sql", "updates", "pending_db_world", "zzzzz_rev_20261204_03_bb_retail_forms.sql")


def sql_tuples(text):
    """the value tuples of an INSERT/REPLACE statement's VALUES, each a list of python values"""
    body = text[text.index("VALUES") + 6:]
    rows, row, token, quoted, i, depth = [], [], "", False, 0, 0
    while i < len(body):
        c = body[i]
        if quoted:
            if c == "\\":
                token += {"n": chr(10), "r": chr(13), "t": chr(9), "0": chr(0)}.get(body[i + 1], body[i + 1])
                i += 1
            elif c == "'" and body[i + 1:i + 2] == "'":
                token += "'"
                i += 1
            elif c == "'":
                quoted = False
                row.append(token)
                token = None
            else:
                token += c
        elif c == "'":
            quoted, token = True, ""
        elif c == "(":
            depth, row, token = 1, [], ""
        elif c in ",)" and depth:
            if token is not None and token.strip() != "":
                t = token.strip()
                row.append(float(t) if "." in t or "e" in t.lower() else int(t))
            token = ""
            if c == ")":
                rows.append(row)
                depth = 0
                if body[i + 1:].lstrip().startswith(";"):
                    break
        elif depth:
            token = (token or "") + c
        i += 1
    return rows


def form_rows(core, icon_ids):
    """the form spells' records as their SQL has them, drawn with retail's icons"""
    cols = spell_columns(core)
    text = open(os.path.join(core, FORMS_SQL), encoding="utf-8").read()
    out = {}
    for values in sql_tuples(text[text.index("INTO `spell_dbc`"):]):
        assert len(values) == len(cols), len(values)
        row = {c: v for (c, _, _), v in zip(cols, values)}
        if row["ID"] in FORM_ICONS:
            row["SpellIconID"] = icon_ids[FORM_ICONS[row["ID"]]]
            row["Attributes"] = (row["Attributes"] & 0xFFFFFFFF) & ~ATTR0_HIDDEN
            out[row["ID"]] = row
    return out


def spell_columns(core):
    text = open(os.path.join(core, "data", "sql", "base", "db_world", "spell_dbc.sql"), encoding="utf-8").read()
    body = text[text.index("CREATE TABLE `spell_dbc`"):text.index(") ENGINE")]
    cols = []
    for m in re.finditer(r"^\s+`(\w+)` (\w+(?: unsigned)?)", body, re.M):
        t = m.group(2)
        cols.append((m.group(1), "s" if t.startswith(("varchar", "text")) else "f" if t.startswith("float") else "i",
                     "unsigned" not in t))
    assert len(cols) == 234, len(cols)
    return cols


def sql_value(value, kind, signed):
    if kind == "f":
        return repr(float(value))
    if kind == "s":
        return "'%s'" % str(value).replace("\\", "\\\\").replace("'", "\\'")
    raw = int(value) & 0xFFFFFFFF
    return str(raw - (1 << 32) if signed and raw >= 0x80000000 else raw)


def full_row(v):
    out = dict(v)
    for prefix in ("Name", "NameSubtext", "Description", "AuraDescription"):
        out["%s_Lang_Mask" % prefix] = LOCALE_MASK
    return out


def skill_rows():
    sla_id, srci_id = 760423, 526
    sla, srci, create = [], [], []
    for skill, (name, races) in sorted(SKILLS.items()):
        mask = 0
        for race in races:
            mask |= 1 << RACES[race][1]
        srci_id += 1
        srci.append((srci_id, skill, mask, -1, 1170, 0, 0, 0))
        create.append((mask, 0, skill, 0, "%s - Racial" % " / ".join(RACES[r][0] for r in races)))
        for entry in LINE_SPELLS[skill]:
            spell, only = (entry if isinstance(entry, tuple) else (entry, None))
            sla_id += 1
            sla.append((sla_id, skill, spell, (1 << RACES[only][1]) if only else mask, 0, 0, 0, 1, 0, 2, 0, 0, 0, 0))
    return sla, srci, create


def write_sql(core, rows, icon_ids):
    cols = spell_columns(core)
    path = os.path.join(core, "data", "sql", "updates", "pending_db_world", "zzzzz_rev_20261204_04_bb_retail_racials.sql")
    sla, srci, create = skill_rows()
    ids = sorted(rows)
    out = ["-- Generated by tools/retail-pipeline/tools/realm_racials.py from retail 12.1.5.70961's and Forever's "
           "spell tables (D-046 racials); do not edit.", "START TRANSACTION;"]
    out.append("DELETE FROM `spell_dbc` WHERE `ID` IN (%s);" % ",".join(map(str, ids)))
    names = ",".join("`%s`" % c for c, _, _ in cols)
    values = []
    for sid in ids:
        v = full_row(rows[sid])
        values.append("(%s)" % ",".join(sql_value(v.get(c, 0 if k != "s" else ""), k, s) for c, k, s in cols))
    out.append("INSERT INTO `spell_dbc` (%s) VALUES\n%s;" % (names, ",\n".join(values)))
    skills = sorted(SKILLS)
    out.append("DELETE FROM `skillline_dbc` WHERE `ID` IN (%s);" % ",".join(map(str, skills)))
    out.append("INSERT INTO `skillline_dbc` (`ID`,`CategoryID`,`SkillCostsID`,`DisplayName_Lang_enUS`,`DisplayName_Lang_Mask`,"
               "`Description_Lang_Mask`,`SpellIconID`,`AlternateVerb_Lang_Mask`,`CanLink`) VALUES\n%s;" % ",\n".join(
                   "(%d,9,0,'%s',%d,%d,0,%d,0)" % (s, SKILLS[s][0].replace("'", "\\'"), LOCALE_MASK, LOCALE_MASK, LOCALE_MASK)
                   for s in skills))
    out.append("DELETE FROM `skilllineability_dbc` WHERE `SkillLine` IN (%s);" % ",".join(map(str, skills)))
    out.append("INSERT INTO `skilllineability_dbc` (`ID`,`SkillLine`,`Spell`,`RaceMask`,`ClassMask`,`ExcludeRace`,"
               "`ExcludeClass`,`MinSkillLineRank`,`SupercededBySpell`,`AcquireMethod`,`TrivialSkillLineRankHigh`,"
               "`TrivialSkillLineRankLow`,`CharacterPoints_1`,`CharacterPoints_2`) VALUES\n%s;" % ",\n".join(
                   "(%s)" % ",".join(str(sql_value(x, "i", True)) for x in r) for r in sla))
    out.append("DELETE FROM `skillraceclassinfo_dbc` WHERE `SkillID` IN (%s);" % ",".join(map(str, skills)))
    out.append("INSERT INTO `skillraceclassinfo_dbc` (`ID`,`SkillID`,`RaceMask`,`ClassMask`,`Flags`,`MinLevel`,"
               "`SkillTierID`,`SkillCostIndex`) VALUES\n%s;" % ",\n".join(
                   "(%s)" % ",".join(str(sql_value(x, "i", True)) for x in r) for r in srci))
    out.append("DELETE FROM `playercreateinfo_skills` WHERE `skill` IN (%s);" % ",".join(map(str, skills)))
    out.append("INSERT INTO `playercreateinfo_skills` (`raceMask`,`classMask`,`skill`,`rank`,`comment`) VALUES\n%s;" % ",\n".join(
        "(%d,%d,%d,%d,'%s')" % (m, c, s, rk, cm.replace("'", "\\'")) for m, c, s, rk, cm in create))
    links = [(sid, link) for sid, spec in SPELLS.items() for link in spec.get("links", [])]
    out.append("DELETE FROM `spell_linked_spell` WHERE `spell_trigger` IN (%s) AND `type` = 2;" % ",".join(
        str(s) for s in sorted({a for a, _ in links})))
    out.append("INSERT INTO `spell_linked_spell` (`spell_trigger`,`spell_effect`,`type`,`comment`) VALUES\n%s;" % ",\n".join(
        "(%d,%d,2,'Bronzebeard racial: %s, its other effects')" % (a, b, rows[a]["Name_Lang_enUS"].replace("'", "\\'"))
        for a, b in sorted(links)))
    pets = [(sid, spec["pet_aura"]) for sid, spec in SPELLS.items() if spec.get("pet_aura")]
    out.append("DELETE FROM `spell_pet_auras` WHERE `spell` IN (%s);" % ",".join(str(a) for a, _ in pets))
    out.append("INSERT INTO `spell_pet_auras` (`spell`,`effectId`,`pet`,`aura`) VALUES\n%s;" % ",\n".join(
        "(%d,0,0,%d)" % p for p in pets))
    procs = [(sid, spec) for sid, spec in sorted(SPELLS.items()) if spec.get("ppm") is not None]
    out.append("DELETE FROM `spell_proc` WHERE `SpellId` IN (%s);" % ",".join(str(s) for s, _ in procs))
    out.append("INSERT INTO `spell_proc` (`SpellId`,`ProcFlags`,`SpellPhaseMask`,`ProcsPerMinute`) VALUES\n%s;" % ",\n".join(
        "(%d,%d,2,%s)" % (s, spec["proc_flags"], repr(spec["ppm"])) for s, spec in procs))
    bonus = [(sid, spec["bonus"]) for sid, spec in sorted(SPELLS.items()) if spec.get("bonus")]
    out.append("DELETE FROM `spell_bonus_data` WHERE `entry` IN (%s);" % ",".join(str(s) for s, _ in bonus))
    out.append("INSERT INTO `spell_bonus_data` (`entry`,`direct_bonus`,`dot_bonus`,`ap_bonus`,`ap_dot_bonus`,`comments`) "
               "VALUES\n%s;" % ",\n".join("(%d,%s,0,%s,0,'Bronzebeard racial: %s')" % (
                   s, b[0], b[1], rows[s]["Name_Lang_enUS"]) for s, b in bonus))
    scripts = sorted([(sid, spec["script"]) for sid, spec in SPELLS.items() if spec.get("script")] +
                     [(sid, extra) for sid, spec in SPELLS.items() for extra in spec.get("extra_scripts", [])])
    out.append("DELETE FROM `spell_script_names` WHERE `spell_id` IN (%s);" % ",".join(str(s) for s, _ in scripts))
    out.append("INSERT INTO `spell_script_names` (`spell_id`,`ScriptName`) VALUES\n%s;" % ",\n".join(
        "(%d,'%s')" % s for s in scripts))
    for spell, fdid in sorted(FORM_ICONS.items()):
        out.append("UPDATE `spell_dbc` SET `SpellIconID` = %d, `Attributes` = `Attributes` & ~%d WHERE `ID` = %d;" % (
            icon_ids[fdid], ATTR0_HIDDEN, spell))
    out.append("DELETE FROM `spellcategory_dbc` WHERE `ID` = %d;" % ROCKET_CATEGORY)
    out.append("INSERT INTO `spellcategory_dbc` (`ID`,`Flags`) VALUES (%d,0);" % ROCKET_CATEGORY)
    out.append("COMMIT;")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")
    print(path, len(ids), "spells,", len(icon_ids), "icons,", len(sla), "abilities")


def wdbc(fields, records, strings):
    return struct.pack("<4s4I", b"WDBC", len(records), fields, fields * 4, len(strings)) + b"".join(records) + strings


class Strings:
    def __init__(self):
        self.data = bytearray(b"\0")
        self.at = {"": 0}

    def add(self, s):
        if s not in self.at:
            self.at[s] = len(self.data)
            self.data += s.encode("utf-8") + b"\0"
        return self.at[s]


def write_client(client, rows, icon_ids, icons):
    cols = spell_columns(CORE)
    base = os.path.join(client, "DBFilesClient", "Atherion")
    os.makedirs(base, exist_ok=True)
    st = Strings()
    recs = []
    for sid in sorted(rows):
        v = full_row(rows[sid])
        packed = b""
        for c, k, _ in cols:
            x = v.get(c, 0 if k != "s" else "")
            if k == "f":
                packed += struct.pack("<f", float(x))
            elif k == "s":
                packed += struct.pack("<I", st.add(x) if x else 0)
            else:
                packed += struct.pack("<I", int(x) & 0xFFFFFFFF)
        recs.append(packed)
    open(os.path.join(base, "Spell.dbc"), "wb").write(wdbc(234, recs, bytes(st.data)))
    st = Strings()
    recs = [struct.pack("<2I", our, st.add("Interface\\Icons\\" + os.path.splitext(os.path.basename(icons[str(f)]))[0]))
            for f, our in sorted(icon_ids.items(), key=lambda kv: kv[1])]
    open(os.path.join(base, "SpellIcon.dbc"), "wb").write(wdbc(2, recs, bytes(st.data)))
    st = Strings()
    recs = []
    for s in sorted(SKILLS):
        f = [s, 9, 0] + [st.add(SKILLS[s][0])] + [0] * 15 + [LOCALE_MASK] + [0] * 16 + [LOCALE_MASK, 0] + [0] * 16 + \
            [LOCALE_MASK, 0]
        assert len(f) == 56, len(f)
        recs.append(struct.pack("<56I", *f))
    open(os.path.join(base, "SkillLine.dbc"), "wb").write(wdbc(56, recs, bytes(st.data)))
    open(os.path.join(base, "SpellCategory.dbc"), "wb").write(wdbc(2, [struct.pack("<2I", ROCKET_CATEGORY, 0)], bytes(1)))
    sla, _, _ = skill_rows()
    recs = [struct.pack("<14I", *[x & 0xFFFFFFFF for x in r]) for r in sla]
    open(os.path.join(base, "SkillLineAbility.dbc"), "wb").write(wdbc(14, recs, b"\0"))
    json.dump({str(our): {"fileDataID": f, "file": icons[str(f)]} for f, our in icon_ids.items()},
              open(os.path.join(client, "icons.json"), "w"), indent=1)


def write_doc(client, rows, retail, forever):
    table = []
    for skill, (name, races) in sorted(SKILLS.items(), key=lambda kv: min(kv[1][1])):
        for entry in LINE_SPELLS[skill]:
            spell = entry[0] if isinstance(entry, tuple) else entry
            spec = SPELLS.get(spell)
            table.append({"races": [RACES[r][0] for r in races], "skill": skill, "spell": spell,
                          "retail": spec["retail"] if spec else None,
                          "name": rows[spell]["Name_Lang_enUS"] if spell in rows else None,
                          "passive": spec["passive"] if spec else None,
                          "script": spec.get("script") if spec else None,
                          "only": entry[1] if isinstance(entry, tuple) else None})
    json.dump({"spells": table, "leftOut": LEFT_OUT}, open(os.path.join(client, "racials.json"), "w"), indent=1)


def write_scaling(core):
    """retail's per-level tables (levels 1-60) a racial's scaled amount is converted with: SpellScaling's Item column
    and ExpectedStat's player primary stat (amount / expected primary stat = share of the player's own primary stat),
    CombatRatings' rating per percent (a rating as a percent)"""
    scaling = [l.split("\t") for l in open(os.path.join(HERE, "spellscaling.txt")).read().splitlines()]
    head = scaling[0]
    item = {int(r[0]): float(r[head.index("Item")]) for r in scaling[1:] if r[0].isdigit()}
    secondary = {int(r[0]): float(r[head.index("DamageSecondary")]) for r in scaling[1:] if r[0].isdigit()}
    consumable = {int(r[0]): float(r[head.index("Consumable")]) for r in scaling[1:] if r[0].isdigit()}
    ratings = [l.split("\t") for l in open(os.path.join(HERE, "combatratings.txt")).read().splitlines()]
    rhead = ratings[0]
    crit = {int(r[0]): float(r[rhead.index("Crit - Melee")]) for r in ratings[1:] if r[0].isdigit()}
    haste = {int(r[0]): float(r[rhead.index("Haste - Melee")]) for r in ratings[1:] if r[0].isdigit()}
    expected = {r["Lvl"]: r for r in json.load(open(os.path.join(HERE, "expectedstat.json")))}

    def arr(name, f):
        return "    inline constexpr std::array<float, 60> %s =\n    {{\n%s\n    }};" % (name, "\n".join(
            "        " + ", ".join("%.6ff" % f(l) for l in range(k, min(k + 6, 61))) + ","
            for k in range(1, 61, 6)))
    body = [arr("ItemScaling", lambda l: item[l]),
            arr("DamageSecondaryScaling", lambda l: secondary[l]),
            arr("PlayerPrimaryStat", lambda l: expected[l]["PlayerPrimaryStat"]),
            arr("PlayerHealth", lambda l: expected[l]["PlayerHealth"]),
            arr("ConsumableScaling", lambda l: consumable[l]),
            arr("PlayerMana", lambda l: expected[l]["PlayerMana"]),
            arr("CritRatingPerPercent", lambda l: crit[l]),
            arr("HasteRatingPerPercent", lambda l: haste[l])]
    text = ("/* Copyright (C) 2016+ AzerothCore, GNU AGPL v3. */\n"
            "/* Generated by tools/retail-pipeline/tools/realm_racials.py from retail 12.1.5.70961's SpellScaling, ExpectedStat and CombatRatings "
            "(levels 1-60); do not edit. */\n#ifndef BB_RACIAL_SCALING_H\n#define BB_RACIAL_SCALING_H\n\n#include <array>\n\n"
            "namespace RacialScaling\n{\n%s\n}\n\n#endif\n" % "\n\n".join(body))
    path = os.path.join(core, "modules", "mod-bb-retail-races", "src", "RacialScaling.h")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


if __name__ == "__main__":
    CORE = sys.argv[1]
    build(sys.argv[1], sys.argv[2])
