"""P19-ONY: writes the bb-P19-ONY-* gameplay scenarios (Onyxia attunement chain, both factions).

usage (WSL): python3 -I p19_ony_scenarios.py <scenarios dir> [--db <verify world schema>]
Reads (SELECT only) the quest requirements, the event NPC spawns and the Blackrock Depths prison spawns from a verify
world schema (default: the one named in ~/p19ony/dbname), and the live quest cache for the data check.
"""
import csv, gzip, json, math, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from p19_ony_data import WINDSOR_WP, REGINALD_WP, KATRANA_GUID

csv.field_size_limit(1 << 30)
CACHE = '/mnt/e/Bronzebeard/refs-data/hertigservices__ascension-data/cachedata/by-mode/warcraft-reborn/'
OUT = sys.argv[1]
DB = sys.argv[sys.argv.index('--db') + 1] if '--db' in sys.argv else open(os.path.expanduser('~/p19ony/dbname')).read().strip()

SMSG_MESSAGECHAT, CMSG_GOSSIP_HELLO, CMSG_RESET_INSTANCES = 0x096, 0x17B, 0x31D
ROW_SAY, ROW_YELL = 12, 14          # first u32 of SMSG_MESSAGECHAT: chat type, language 0 (universal)
US, RS = '\u001f', '\u001e'

ALLIANCE = [4182, 4183, 4184, 4185, 4186, 4223, 4224, 4241, 4242, 4264, 4282, 4322, 6402, 6403, 6501, 6502]
HORDE = [4903, 4941, 4974, 6566, 6567, 6568, 6569, 6570, 6582, 6583, 6584, 6585, 6601, 6602]


def sql(q):
    out = subprocess.run(['mysql', '--defaults-group-suffix=', DB, '-N', '-B', '-e', q], capture_output=True, text=True)
    if out.returncode:
        # fall back to the repo helper (bb_mysql reads the project credentials)
        out = subprocess.run(['bash', '-c', 'source /mnt/e/Bronzebeard/repo/server/scripts/common.sh; set +e; bb_mysql "$0" -e "$1"', DB, q],
                             capture_output=True, text=True)
    return [l.split('\t') for l in out.stdout.splitlines() if l]


QT = {r[0]: r for r in sql("SELECT ID, StartItem, " + ', '.join(f'RequiredItemId{i}, RequiredItemCount{i}' for i in range(1, 7)) +
                          ", RequiredNpcOrGo1 FROM quest_template WHERE ID IN (" + ','.join(map(str, ALLIANCE + HORDE)) + ")")}
SPAWN = {}
for g, e, m in sql("SELECT guid, id, map FROM creature WHERE id IN (1748, 344, 9560, 9563, 9023, 17804, 10929, 1749, 9022, 9679, 9077, 4949, 10182, 11872, 10321, 466) ORDER BY guid"):
    SPAWN.setdefault(int(e), int(g))
SPAWN[1749] = KATRANA_GUID


def items_of(q):
    r = QT[str(q)]
    out = []
    for i in range(6):
        it, cnt = int(r[2 + 2 * i]), int(r[3 + 2 * i])
        if it and it != int(r[1]):
            out.append((it, cnt))
    return out


class S:
    def __init__(self, actor):
        self.a = actor
        self.steps = [{"action": "wait", "label": "Let login settle", "ms": 1000}]

    def add(self, **kw):
        if kw.get('action') not in ('wait', 'console'):
            kw.setdefault('actor', self.a)
        self.steps.append(kw)

    def check(self, label, metric, within=None, **kw):
        st = {"action": "assert", "label": label, "actor": self.a, "metric": metric}
        st.update(kw)
        if within:
            st["within_ms"] = within
        self.steps.append(st)

    def go(self, entry, label=None):
        g = SPAWN[entry]
        self.add(action="teleport_to_spawn", label=label or f"go to spawn {g} of {entry}", guid=g)
        self.check(f"DISCRIMINATING: {entry} stands here (spawn {g})", "nearby_creature_count", entry=entry, min=1, within=15000)

    def accept(self, q, entry, note=''):
        self.add(action="quest_accept", label=f"take {q} from {entry}{note}", quest=q, entry=entry)
        self.check(f"{q} is in the quest log", "quest_status", quest=q, min=1, max=3, within=5000)

    def turn_in(self, q, entry, reward=0):
        self.add(action="quest_turn_in", label=f"turn {q} in to {entry}", quest=q, entry=entry, reward=reward)
        self.check(f"{q} rewarded by {entry}", "quest_rewarded", quest=q, equals=1, within=5000)

    def fixture_done(self, quests):
        for q in quests:
            self.add(action="prepare_quest", label=f"SETUP: earlier chain quest {q} (fixture)", quest=q)
            self.add(action="reward_quest", label=f"SETUP: reward {q} (fixture)", quest=q)
            self.check(f"SETUP: {q} rewarded", "quest_rewarded", quest=q, equals=1)

    def gossip(self, entry, options, label):
        self.add(action="client_packet", label=f"{label}: talk to {entry}", opcode=CMSG_GOSSIP_HELLO,
                 fields=[{"nearest_creature_guid": entry}], consumed=False)
        for i, opt in enumerate(options):
            idx, text = opt[0], opt[1]
            sel = opt[2] if len(opt) > 2 else idx   # the option id the menu row carries (DB menus: OptionID)
            if text:
                self.check(f"{label}: option {i + 1} reads '{text[:50]}'", "gossip_option_text", index=idx, text=text, equals=1, within=3000)
            else:
                self.check(f"{label}: page {i + 1} offers an option", "gossip_options", min=1, within=3000)
            self.add(action="gossip_select", label=f"{label}: choose option {i + 1}", option=sel)

    def said(self, row, text, within, label):
        self.check(label, "server_packet_contains", opcode=SMSG_MESSAGECHAT, row=row, text=text, equals=1, within=within)

    def setup_player(self, hp=True):
        self.add(action="set_phase", label="Join world phase 1 (the realm's NPCs)", value=1)
        self.add(action="add_item", label="SETUP: four 18-slot bags for rewards", item=14156, count=4)
        for s in (19, 20, 21, 22):
            self.add(action="equip", label=f"SETUP: bag slot {s}", item=14156, slot=s)
        if hp:
            self.add(action="set_health", label="SETUP: a robust test character (5,000,000 health) for the instance trips",
                     value=5000000, maximum=5000000)


def scenario(name, title, contract, s, players, timeout=600000, schema=1):
    sc = {"schema": schema, "name": title, "contract": contract, "timeout_ms": timeout, "players": players, "steps": s.steps}
    with open(os.path.join(OUT, name + '.json'), 'w') as f:
        json.dump(sc, f, indent=1, ensure_ascii=False)
        f.write('\n')
    print(name, len(s.steps), 'steps')


ALLY = [{"id": "ally", "race": 1, "class": 1, "level": 60}]


# ---------------------------------------------------------------------------------------------------------------------
# A. The Alliance chain without the two escorts: every quest taken and handed in through the native packets.
def chain():
    s = S('ally')
    s.setup_player()
    s.fixture_done([4182, 4183, 4184])
    # 4185: Bolvar -> Lady Prestor's advice (gossip) -> Bolvar
    s.go(1748)
    s.accept(4185, 1748)
    s.go(1749, "go to Lady Katrana Prestor (new spawn 12320001, QST node 5424)")
    s.check("Lady Katrana Prestor stands on the throne room floor", "spawn_ground_gap", guid=KATRANA_GUID, spawn_type="creature", min=-0.5, max=0.5)
    s.check("Lady Katrana Prestor has a client display", "spawn_display_state", guid=KATRANA_GUID, spawn_type="creature", equals=2)
    s.gossip(1749, [(0, "Pardon the intrusion, Lady Prestor, but Highlord Bolvar suggested that I seek your advice."),
                    (0, "My apologies, Lady Prestor."), (0, "Begging your pardon, Lady Prestor. That was not my intent."),
                    (0, "Thank you for your time, Lady Prestor.")], "4185 advice")
    s.check("4185 complete after Lady Prestor's advice", "quest_status", quest=4185, equals=1, within=5000)
    s.go(1748)
    s.turn_in(4185, 1748)
    # 4186 Bolvar -> Solomon, 4223 Solomon -> Maxwell
    s.accept(4186, 1748)
    s.check("4186 hands out Bolvar's Decree 11368", "item_count", item=11368, equals=1, within=5000)
    s.go(344)
    s.turn_in(4186, 344)
    s.accept(4223, 344)
    s.go(9560)
    s.turn_in(4223, 9560)
    # 4224 Maxwell -> Ragged John's story (gossip) -> Maxwell
    s.accept(4224, 9560)
    s.go(9563)
    s.gossip(9563, [(0, "Official business, John. I need some information about Marshal Windsor. Tell me about the last time you saw him.", 1)]
             + [(0, None)] * 11, "4224 Ragged John's story")
    s.check("4224 complete after Ragged John's story", "quest_status", quest=4224, equals=1, within=5000)
    s.go(9560)
    s.turn_in(4224, 9560)
    # 4241 Maxwell -> Windsor (BRD), 4242 Windsor -> Maxwell
    s.accept(4241, 9560)
    s.go(9023, "go to Marshal Windsor in his Blackrock Depths cell (spawn 47622)")
    s.check("SETUP: in Blackrock Depths", "map_id", equals=230, within=15000)
    s.turn_in(4241, 9023)
    s.accept(4242, 9023)
    s.go(9560)
    s.turn_in(4242, 9560)
    # 4264 (A Crumpled Up Note, item-started) and 4282 -> Windsor
    s.add(action="prepare_quest", label="SETUP: 4264 started from A Crumpled Up Note 11446 (fixture: the item drop)", quest=4264)
    s.go(9023)
    s.turn_in(4264, 9023)
    s.accept(4282, 9023)
    for it, cnt in items_of(4282):
        s.add(action="add_item", label=f"SETUP: 4282 objective item {it} (Golem Lord Argelmach / General Angerforge drop)", item=it, count=cnt)
    s.check("4282 complete with Marshal Windsor's lost information", "quest_status", quest=4282, equals=1, within=5000)
    s.turn_in(4282, 9023)
    s.check("Jail Break! 4322 is offered by Windsor next", "quest_takeable", quest=4322, equals=1)
    s.fixture_done([4322])
    # 6402 Maxwell -> Squire Rowe
    s.go(9560)
    s.accept(6402, 9560)
    s.go(17804)
    s.turn_in(6402, 17804)
    s.fixture_done([6403])
    # 6501 Bolvar -> Haleh, 6502 Haleh -> Drakefire Amulet
    s.go(1748)
    s.accept(6501, 1748)
    s.check("6501 hands out the Fragment of the Dragon's Eye 16662", "item_count", item=16662, equals=1, within=5000)
    s.go(10929)
    s.turn_in(6501, 10929)
    s.accept(6502, 10929)
    for it, cnt in items_of(6502):
        s.add(action="add_item", label=f"SETUP: 6502 objective {it} (General Drakkisath's blood)", item=it, count=cnt)
    s.check("6502 complete", "quest_status", quest=6502, equals=1, within=5000)
    s.turn_in(6502, 10929)
    s.check("Drakefire Amulet 16309 awarded", "item_count", item=16309, equals=1, within=5000)
    scenario('bb-P19-ONY-alliance-chain-quests',
             "Bronzebeard P19-ONY: the Alliance Onyxia attunement chain is takeable and completable end to end",
             ["Live Bronzebeard offered the whole Alliance attunement (quests 4182-6502 in the warcraft-reborn quest cache);",
              "patch 3.2 had removed it from the 3.3.5 data. Each quest is taken from and handed to the NPC on its",
              "QuestSuperTrack turn-in node: Bolvar 4185 (after Lady Katrana Prestor's advice gossip, npc_text 2693-2696),",
              "Solomon 4186, Maxwell 4223/4224 (after Ragged John's story, npc_text 2713-2725), Windsor in Blackrock Depths",
              "4241/4264/4282, Maxwell 4242, Squire Rowe 6402, Haleh 6501/6502, which awards the Drakefire Amulet 16309. The two",
              "escorts (4322, 6403) have their own scenarios and are fixtures here."], s, ALLY)


# ---------------------------------------------------------------------------------------------------------------------
# B/C. Jail Break!
BRD_DOORS = {  # cell door entry: (door x, y, z), the escort stop it belongs to
    170563: (319.5, -216.3, -77.8, 2), 170562: (284.6, -85.8, -77.0, 7), 170568: (589.7, -141.6, -68.4, 22),
    170569: (630.4, -160.3, -71.0, 25), 170567: (556.9, -243.2, -70.2, 32), 170566: (550.3, -277.7, -75.3, 34)}
WP = {w[0]: w for w in WINDSOR_WP}
RWP = {w[0]: w for w in REGINALD_WP}


def outside(door):
    x, y, z, wp = BRD_DOORS[door]
    w = WP[wp]
    dx, dy = w[1] - x, w[2] - y
    d = math.hypot(dx, dy)
    return round(x + 2.5 * dx / d, 2), round(y + 2.5 * dy / d, 2), round(w[3] + 1.0, 2)


def brd_trash():
    rows = sql("SELECT c.guid, c.id, c.position_x, c.position_y, c.position_z, c.MovementType, t.faction FROM creature c "
               "JOIN creature_template t ON t.entry = c.id WHERE c.map = 230 AND t.faction NOT IN (35, 534, 231) AND t.entry NOT IN (9677, 9678, 9680, 9681)")
    def seg(p, a, b):
        ax, ay, az = a; bx, by, bz = b
        vx, vy, vz = bx - ax, by - ay, bz - az
        L = vx * vx + vy * vy + vz * vz
        t = 0.0 if not L else max(0.0, min(1.0, ((p[0] - ax) * vx + (p[1] - ay) * vy + (p[2] - az) * vz) / L))
        return math.dist(p, (ax + t * vx, ay + t * vy, az + t * vz))
    out = {}
    for g, e, x, y, z, mt, fac in rows:
        p = (float(x), float(y), float(z))
        best = min(((seg(p, a[1:4], b[1:4]), b[0]) for a, b in zip(WINDSOR_WP, WINDSOR_WP[1:])))
        if best[0] < 30 or (mt == '2' and best[0] < 80):
            out[int(g)] = (best[1], int(e), best[0])
    return sorted(out.items(), key=lambda kv: (kv[1][0], kv[1][2]))


def leap(points, entry_at, s, within, start_index=0):
    """Follow an escort: stand on points ahead of it (each < 60 yd from the last) and wait until it passes each one."""
    for (x, y, z, label) in points:
        s.add(action="teleport", label=f"follow: stand at {label}", map=s.map, x=x, y=y, z=z)
        s.check(f"escort reaches {label}", "nearest_creature_distance", entry=entry_at(label), min=0, max=4, within=within)


def path_points(wps, upto_from, upto_to, max_leg=55.0):
    pts = []
    prev = wps[upto_from]
    for i in range(upto_from + 1, upto_to + 1):
        w = wps[i]
        d = math.dist(prev[1:3], w[1:3])
        n = int(d // max_leg)
        for k in range(1, n + 1):
            f = k / (n + 1)
            pts.append((round(prev[1] + (w[1] - prev[1]) * f, 2), round(prev[2] + (w[2] - prev[2]) * f, 2),
                        round(max(prev[3], w[3]) + 2.0, 2), f'between points {prev[0]} and {w[0]}'))
        pts.append((w[1], w[2], round(w[3] + 1.0, 2), f'point {w[0]}'))
        prev = w
    return pts


def jail_break_setup(s):
    s.setup_player()
    s.fixture_done([4182, 4183, 4184, 4185, 4186, 4223, 4224, 4241, 4242, 4264, 4282])
    s.add(action="learn", label="SETUP: Opening (the key/lockpick open-lock cast)", spell=3365)
    s.add(action="add_item", label="SETUP: Prison Cell Key 11140 (High Interrogator Gerstahn's key; lock 699)", item=11140)
    s.add(action="teleport", label="enter Blackrock Depths, the Detention Block", map=230, x=WP[2][1], y=WP[2][2], z=WP[2][3] + 1.0)
    s.check("SETUP: in Blackrock Depths", "map_id", equals=230, within=20000)
    s.map = 230


def open_cell(s, door, label):
    x, y, z = outside(door)
    s.add(action="teleport", label=f"stand at the {label} cell door", map=230, x=x, y=y, z=z)
    s.check(f"the {label} cell door {door} is locked shut", "nearby_gameobject_state", entry=door, equals=1, within=5000)
    s.add(action="use_nearby_gameobject", label=f"open the {label} cell (the client's use request; the player carries the Prison Cell Key)", entry=door)
    s.check(f"the {label} cell door {door} is open", "nearby_gameobject_state", entry=door, equals=0, within=8000)


def clear_prison(s, upto=None):
    trash = [t for t in brd_trash() if upto is None or t[1][0] <= upto]
    for g, (wp, e, d) in trash:
        s.add(action="teleport_to_spawn", label=f"SETUP: clear the prison - spawn {g} ({e}) near escort point {wp}", guid=g)
        s.add(action="select_nearby", label=f"SETUP: select {e} (spawn {g})", entry=e, radius=10)
        s.add(action="command", label=f"SETUP: kill {e} (spawn {g}; GM kill, the prison is cleared before the escort)", command=".die")
    return len(trash)


def jail_break():
    s = S('ally')
    jail_break_setup(s)
    n = clear_prison(s)
    open_cell(s, 170563, "Marshal Windsor's")
    s.go(9023, "go to Marshal Windsor in his opened cell")
    s.accept(4322, 9023, " (escort start)")
    s.said(ROW_SAY, "Let's get a move on. My gear should be in the storage area up this way...", 20000, "Windsor sets off (broadcast 5205)")
    ent = lambda label: 9023
    leap(path_points(WP, 1, 7), ent, s, 300000)
    s.said(ROW_SAY, "Check that cell", 20000, "Windsor stops at Dughal's cell (5207)")
    open_cell(s, 170562, "Dughal Stormwing's")
    s.go(9022, "go to Dughal Stormwing")
    s.gossip(9022, [(0, "You're free, Dughal! Get out of here!")], "free Dughal")
    s.said(ROW_SAY, "I'm free!!!", 10000, "Dughal is free (5210)")
    s.add(action="teleport", label="back to Windsor at Dughal's cell", map=230, x=WP[7][1], y=WP[7][2], z=WP[7][3] + 1.0)
    leap(path_points(WP, 7, 15), ent, s, 300000)
    s.check("Windsor has his gear back: Marshal Reginald Windsor 9682", "nearby_creature_count", entry=9682, min=1, within=30000)
    s.said(ROW_SAY, "It's time to ROCK!", 20000, "Windsor's gear speech (5216)")
    ent = lambda label: 9682
    leap(path_points(WP, 15, 22), ent, s, 300000)
    for door, prisoners, label, done_text in ((170568, (9681, 9677), "Jaz and Ograbisi's", "I never did like those two"),
                                              (170569, (9678,), "Shill Dinger's", "That intolerant dirtbag"),
                                              (170567, (9680,), "Crest Killer's", "He has to be in the last cell")):
        stop = BRD_DOORS[door][3]
        if stop != 22:
            leap(path_points(WP, prev_stop, stop), ent, s, 300000)
        open_cell(s, door, label)
        for e in prisoners:
            s.check(f"prisoner {e} turns hostile once the cell is open", "nearby_creature_can_attack", entry=e, equals=1, within=8000)
            s.add(action="attack_nearby", label=f"kill the prisoner {e}", entry=e, kill=True)
        s.add(action="teleport", label=f"back to Windsor at the {label} cell", map=230, x=WP[stop][1], y=WP[stop][2], z=WP[stop][3] + 1.0)
        s.said(ROW_SAY, done_text, 20000, f"Windsor moves on after the {label} cell")
        prev_stop = stop
    leap(path_points(WP, 32, 34), ent, s, 300000)
    s.said(ROW_SAY, "Get him out of there!", 20000, "Windsor stops at Tobias' cell (5230)")
    open_cell(s, 170566, "Tobias Seecher's")
    s.go(9679, "go to Tobias Seecher")
    s.gossip(9679, [(0, "Get out of here, Tobias, you're free!")], "free Tobias")
    s.add(action="teleport", label="back to Windsor at Tobias' cell", map=230, x=WP[34][1], y=WP[34][2], z=WP[34][3] + 1.0)
    s.said(ROW_SAY, "Let's find the exit", 30000, "Windsor heads for the exit (5221)")
    leap(path_points(WP, 34, 40), ent, s, 300000)
    s.said(ROW_SAY, "We made it!", 20000, "Windsor at the exit (5231)")
    s.check("Jail Break! 4322 objectives complete (quest event at the exit)", "quest_status", quest=4322, equals=1, within=10000)
    s.said(ROW_SAY, "Meet me at Maxwell's encampment.", 10000, "Windsor's farewell (5232)")
    s.check("Windsor leaves after his farewell", "nearby_creature_count", entry=9682, equals=0, within=30000)
    s.add(action="teleport", label="leave the instance", map=0, x=-8378.54, y=-2748.94, z=187.7)
    s.go(9560)
    s.turn_in(4322, 9560, reward=0)
    s.check("Jail Break! reward 12065 (Ward of the Elements) received", "item_count", item=12065, equals=1, within=5000)
    s.check("Stormwind Rendezvous 6402 is offered next", "quest_takeable", quest=6402, equals=1)
    scenario('bb-P19-ONY-jail-break-escort',
             "Bronzebeard P19-ONY: Jail Break! - Marshal Windsor's escort through the Blackrock Depths prison completes",
             ["Quest 4322 (live quest cache row 1227) is Marshal Windsor's escort: with the prison cleared (" + str(n) + " prison",
              "spawns) the player opens Windsor's cell with the Prison Cell Key (live lock 699) and takes the quest; Windsor",
              "walks script_waypoint 9023, waits at Dughal's cell until the player frees Dughal by gossip, takes his gear back",
              "(becomes Marshal Reginald Windsor 9682), waits at the cells of Jaz + Ograbisi, Shill Dinger and Crest Killer until",
              "the prisoners the player releases are dead, waits at Tobias' cell for the gossip, and grants the quest event at",
              "the exit. Every line is checked as the client's broadcast text. Marshal Maxwell then pays the cached reward.",
              "The prison is cleared with GM kills (security 3) as setup only; the escort and quest steps are the native ones."],
             s, [{"id": "ally", "race": 1, "class": 1, "level": 60, "security": 3}], timeout=1200000, schema=2)


def jail_break_fail():
    s = S('ally')
    jail_break_setup(s)
    clear_prison(s, upto=3)
    open_cell(s, 170563, "Marshal Windsor's")
    s.go(9023, "go to Marshal Windsor")
    s.accept(4322, 9023, " (escort start)")
    s.said(ROW_SAY, "Let's get a move on.", 20000, "the escort started")
    s.add(action="select_nearby", label="select Marshal Windsor", entry=9023)
    s.add(action="command", label="Windsor dies on the way (GM kill, as the prison guards would)", command=".die")
    s.check("Marshal Windsor is dead", "nearby_creature_count", entry=9023, equals=0, within=5000)
    s.check("Jail Break! 4322 failed with the escort's death", "quest_status", quest=4322, equals=5, within=5000)
    s.add(action="quest_abandon", label="abandon the failed quest", quest=4322)
    s.check("4322 is out of the quest log", "quest_status", quest=4322, equals=0, within=5000)
    s.add(action="teleport", label="leave the instance", map=0, x=-7524.0, y=-1225.0, z=287.0)
    s.check("SETUP: outside", "map_id", equals=0, within=20000)
    s.add(action="client_packet", label="reset the Blackrock Depths instance (the event resets)", opcode=CMSG_RESET_INSTANCES, consumed=False)
    s.add(action="wait", label="instance reset", ms=2000)
    s.add(action="teleport", label="enter a fresh Blackrock Depths", map=230, x=WP[2][1], y=WP[2][2], z=WP[2][3] + 1.0)
    s.check("SETUP: in Blackrock Depths again", "map_id", equals=230, within=20000)
    s.check("Marshal Windsor is back in his cell", "nearby_creature_count", entry=9023, min=1, within=15000)
    s.check("Windsor's cell is locked again", "nearby_gameobject_state", entry=170563, equals=1, within=5000)
    clear_prison(s, upto=3)
    open_cell(s, 170563, "Marshal Windsor's")
    s.go(9023, "go to Marshal Windsor")
    s.check("Jail Break! can be taken again", "quest_takeable", quest=4322, equals=1)
    s.accept(4322, 9023, " (second attempt)")
    s.said(ROW_SAY, "Let's get a move on.", 20000, "the escort starts again")
    scenario('bb-P19-ONY-jail-break-windsor-dies-restart',
             "Bronzebeard P19-ONY: Jail Break! fails when Marshal Windsor dies and can be restarted after the instance reset",
             ["If Marshal Windsor dies during the escort, the escort AI fails quest 4322; the player abandons it, resets the",
              "instance, opens the cell again and takes the quest anew, and the escort starts again."], s,
             [{"id": "ally", "race": 1, "class": 1, "level": 60, "security": 3}], timeout=600000)


# ---------------------------------------------------------------------------------------------------------------------
# D/E. The Great Masquerade
def masquerade_setup(s):
    s.setup_player()
    s.fixture_done([4182, 4183, 4184, 4185, 4186, 4223, 4224, 4241, 4242, 4264, 4282, 4322, 6402])
    s.map = 0
    s.go(17804, "go to Squire Rowe at the Stormwind gate")
    s.gossip(17804, [(0, "Let Marshal Windsor know that I am ready.")], "Squire Rowe")
    s.check("Reginald Windsor rides in", "nearby_creature_count", entry=12580, min=1, within=60000)
    s.said(ROW_SAY, "I knew you would come", 60000, "Reginald Windsor greets the player (8090)")
    s.add(action="teleport", label="walk up to Reginald Windsor where he dismounted", map=0, x=-9049.0, y=442.5, z=94.05)
    s.check("next to Reginald Windsor", "nearest_creature_distance", entry=12580, min=0, max=4, within=5000)
    s.accept(6403, 12580, " (escort start)")
    s.said(ROW_SAY, "On guard, friend.", 10000, "Windsor accepts (8107)")


def masquerade():
    s = S('ally')
    masquerade_setup(s)
    ent = lambda label: 12580
    w0 = (-9050.39, 443.55, 93.05, 0, 0, 0, '')
    wps = dict(RWP)
    wps[0] = (0,) + w0[:3] + (0, 0, '')
    leap(path_points(wps, 0, 2), ent, s, 300000)
    s.said(ROW_SAY, "Reginald, you know that I cannot let you pass.", 30000, "General Marcus Jonathan stops Windsor (8121)")
    s.said(14, "Reginald Windsor is not to be harmed! He shall pass through untouched!", 150000, "Jonathan lets him pass (8129, yell)")
    s.said(ROW_SAY, "Follow me, friends. To Stormwind Keep!", 60000, "Windsor leads on (8206)")
    leap(path_points(RWP, 2, 23), ent, s, 300000)
    s.said(ROW_SAY, "Be brave, friends. The reptile will thrash wildly.", 20000, "Windsor before the keep (8207)")
    s.gossip(12580, [(0, "I am ready, as are my forces. Let us end this masquerade!")], "the word to go")
    s.said(ROW_SAY, "Onward!", 10000, "Onward (8208)")
    leap(path_points(RWP, 23, 28), ent, s, 300000)
    s.said(ROW_SAY, "The masquerade is over, Lady Prestor. Or should I call you by your true name... Onyxia...", 30000, "Windsor unmasks her (8211)")
    s.check("Lady Prestor takes Onyxia's form (spell 20409, display of Lady Onyxia 12756)", "nearby_creature_count", entry=1749, spell=20409, min=1, within=90000)
    s.said(ROW_SAY, "Curious... Windsor, in this vision, did you survive?", 20000, "Onyxia speaks (8235)")
    s.said(14, "Dragon filth! Guards! Guards! Seize this monster!", 20000, "Bolvar calls the guards (8237, yell)")
    s.check("her guards become Onyxia's Elite Guards 12739", "nearby_creature_count", entry=12739, equals=4, within=20000)
    s.said(14, "You have failed him, mortalsss... Farewell!", 20000, "Onyxia flees (8248, yell)")
    for i in range(4):
        s.add(action="attack_nearby", label=f"kill Onyxia's Elite Guard {i + 1}", entry=12739, kill=True)
    s.check("Lady Prestor is gone", "nearby_creature_count", entry=1749, equals=0, within=10000)
    s.check("Lady Prestor returns in about 30 minutes (respawn timer of spawn 12320001)", "spawn_respawn_remaining",
            spawn=KATRANA_GUID, min=1700, max=1800, within=5000)
    s.said(ROW_SAY, "Bol... Bolvar... the medallion... use...", 30000, "Windsor's last words (8250)")
    s.check("The Great Masquerade 6403 objectives complete", "quest_status", quest=6403, equals=1, within=10000)
    s.check("Reginald Windsor's part ends", "nearby_creature_count", entry=12580, equals=0, within=20000)
    s.check("Highlord Bolvar is a quest giver again", "nearby_creature_count", entry=1748, min=1, within=10000)
    s.add(action="wait", label="Bolvar walks back to his place", ms=8000)
    s.go(1748, "go to Highlord Bolvar Fordragon")
    s.turn_in(6403, 1748)
    s.check("The Dragon's Eye 6501 is offered next", "quest_takeable", quest=6501, equals=1)
    s.add(action="teleport_to_spawn", label="CLEANUP: back to Lady Prestor's place", guid=KATRANA_GUID)
    s.add(action="command", label="CLEANUP: respawn Lady Prestor at once (GM) so the shared world is ready for the next case", command=f".respawn creature guid {KATRANA_GUID}")
    s.check("CLEANUP: Lady Prestor is back", "nearby_creature_count", entry=1749, min=1, within=10000)
    scenario('bb-P19-ONY-great-masquerade',
             "Bronzebeard P19-ONY: The Great Masquerade - Reginald Windsor unmasks Lady Prestor as Onyxia in Stormwind Keep",
             ["After Stormwind Rendezvous 6402, Squire Rowe's gossip signals Reginald Windsor 12580, who rides in and offers",
              "6403 (live quest cache row 1443). His escort follows script_waypoint 12580: General Marcus Jonathan stops him at",
              "the gate and lets him pass, the player gives the word before the keep, and in the throne room Lady Katrana",
              "Prestor (new spawn on her QST node) is revealed as Onyxia (spell 20409), her guards become Onyxia's Elite Guards",
              "12739 and she flees. With the guards dead the quest event is granted, Bolvar takes the quest in and offers 6501.",
              "Every line is checked as the client's broadcast text. (GM only for the final cleanup respawn.)"], s,
             [{"id": "ally", "race": 1, "class": 1, "level": 60, "security": 3}], timeout=1200000, schema=2)


def masquerade_fail():
    s = S('ally')
    masquerade_setup(s)
    s.add(action="wait", label="the escort sets off", ms=15000)
    s.add(action="select_nearby", label="select Reginald Windsor", entry=12580)
    s.add(action="command", label="Reginald Windsor dies on the way (GM kill)", command=".die")
    s.check("The Great Masquerade 6403 failed with Windsor's death", "quest_status", quest=6403, equals=5, within=5000)
    s.add(action="quest_abandon", label="abandon the failed quest", quest=6403)
    s.check("6403 is out of the quest log", "quest_status", quest=6403, equals=0, within=5000)
    s.check("Windsor's body is gone (corpse despawn, the event resets)", "nearby_creature_count", entry=12580, equals=0, within=5000)
    s.add(action="wait", label="the corpse despawns (60 s)", ms=65000)
    s.go(17804, "back to Squire Rowe")
    s.gossip(17804, [(0, "Let Marshal Windsor know that I am ready.")], "Squire Rowe again")
    s.check("a new Reginald Windsor rides in", "nearby_creature_count", entry=12580, min=1, within=60000)
    s.said(ROW_SAY, "I knew you would come", 60000, "Reginald Windsor greets the player again")
    s.add(action="teleport", label="walk up to Reginald Windsor", map=0, x=-9049.0, y=442.5, z=94.05)
    s.accept(6403, 12580, " (second attempt)")
    s.said(ROW_SAY, "On guard, friend.", 10000, "the escort starts again")
    s.add(action="select_nearby", label="CLEANUP: select Reginald Windsor", entry=12580)
    s.add(action="command", label="CLEANUP: end this attempt (GM kill) so the shared world is free for the next case", command=".die")
    s.add(action="quest_abandon", label="CLEANUP: abandon the failed quest", quest=6403)
    s.add(action="wait", label="CLEANUP: the corpse despawns (60 s)", ms=65000)
    scenario('bb-P19-ONY-masquerade-windsor-dies-restart',
             "Bronzebeard P19-ONY: The Great Masquerade fails when Reginald Windsor dies and Squire Rowe can signal him again",
             ["If Reginald Windsor dies during his escort, the escort AI fails 6403; after his body despawns the event is free:",
              "the player abandons the quest, asks Squire Rowe again, a new Windsor rides in and the quest can be taken again."],
             s, [{"id": "ally", "race": 1, "class": 1, "level": 60, "security": 3}], timeout=600000)


# ---------------------------------------------------------------------------------------------------------------------
# F. Horde chain check (no changes in this batch; proves it still works).
def horde():
    s = S('horde')
    s.setup_player()
    s.map = 0

    def objective(q):
        st = {"action": "quest_complete", "label": f"SETUP: kill/speak objectives of {q} credited", "quest": q}
        s.add(**st)
        for it, cnt in items_of(q):
            s.add(action="add_item", label=f"SETUP: {q} objective item {it}", item=it, count=cnt)
        s.check(f"{q} objectives complete", "quest_status", quest=q, equals=1, within=5000)

    s.go(9077)
    s.accept(4903, 9077)
    objective(4903)
    s.turn_in(4903, 9077)
    s.accept(4941, 9077)
    s.go(4949)
    objective(4941)
    s.turn_in(4941, 4949)
    s.accept(4974, 4949)
    objective(4974)
    s.turn_in(4974, 4949)
    s.accept(6566, 4949)
    objective(6566)
    s.turn_in(6566, 4949)
    s.accept(6567, 4949)
    s.go(10182)
    objective(6567)
    s.turn_in(6567, 10182)
    s.accept(6568, 10182)
    s.go(11872)
    objective(6568)
    s.turn_in(6568, 11872)
    s.accept(6569, 11872)
    objective(6569)
    s.turn_in(6569, 11872)
    s.accept(6570, 11872)
    s.go(10321)
    s.add(action="use_item", label="use the Amulet of Draconic Subversion 16787 (Illusion: Black Dragonkin 19937) to approach Emberstrife", item=16787, spell=19937)
    s.check("disguised as black dragonkin", "aura", spell=19937, equals=1, within=5000)
    objective(6570)
    s.turn_in(6570, 10321)
    for q in (6582, 6583, 6584):
        s.accept(q, 10321)
        objective(q)
        s.turn_in(q, 10321)
    s.check("The Test of Skulls, Axtroz 6585 is offered after the three skulls", "quest_takeable", quest=6585, equals=1)
    s.accept(6585, 10321)
    objective(6585)
    s.turn_in(6585, 10321)
    s.accept(6601, 10321)
    s.go(10182)
    objective(6601)
    s.turn_in(6601, 10182)
    s.accept(6602, 10182)
    objective(6602)
    s.turn_in(6602, 10182)
    s.check("Drakefire Amulet 16309 awarded (Horde)", "item_count", item=16309, equals=1, within=5000)
    scenario('bb-P19-ONY-horde-chain-quests',
             "Bronzebeard P19-ONY: the Horde Onyxia attunement chain still works end to end",
             ["Warlord's Command 4903 -> Eitrigg's Wisdom 4941 -> For The Horde! 4974 -> What the Wind Carries 6566 -> The",
              "Champion of the Horde 6567 -> Mistress of Deception 6568 -> Oculus Illusions 6569 -> Emberstrife 6570 -> The Test",
              "of Skulls 6582-6585 -> Ascension... 6601 -> Blood of the Black Dragon Champion 6602 (Drakefire Amulet 16309):",
              "every quest is taken from and handed to its NPC through the native packets; kill/item objectives are fixtures."],
             s, [{"id": "horde", "race": 2, "class": 1, "level": 60}])


# ---------------------------------------------------------------------------------------------------------------------
# G. Data check: the chain's quests carry the live quest cache values and their relations.
QF = [("Method", "QuestType"), ("MinLevel", "MinLevel"), ("ZoneOrSort", "QuestSortID"), ("Type", "QuestInfoID"),
      ("SuggestedPlayers", "SuggestedGroupNum"), ("NextQuestInChain", "RewardNextQuest"), ("RewXPId", "RewardXPDifficulty"),
      ("RewSpell", "RewardDisplaySpell"), ("RewSpellCast", "RewardSpell"), ("SrcItemId", "StartItem")] \
    + [(f"RewardItem{i}", f"RewardItem{i}") for i in range(1, 5)] + [(f"RewardAmount{i}", f"RewardAmount{i}") for i in range(1, 5)] \
    + [(f"RewardChoiceItemId{i}", f"RewardChoiceItemID{i}") for i in range(1, 7)] \
    + [(f"RewardChoiceItemCount{i}", f"RewardChoiceItemQuantity{i}") for i in range(1, 7)] \
    + [(f"RewardFactionId{i}", f"RewardFactionID{i}") for i in range(1, 6)] + [(f"RewardFactionValueId{i}", f"RewardFactionValue{i}") for i in range(1, 6)] \
    + [(f"RequiredNpcOrGoCount{i}", f"RequiredNpcOrGoCount{i}") for i in range(1, 5)] \
    + [(f"RequiredItemId{i}", f"RequiredItemId{i}") for i in range(1, 7)] + [(f"RequiredItemCount{i}", f"RequiredItemCount{i}") for i in range(1, 7)]
QT_TEXT = [("Title", "LogTitle"), ("Objectives", "LogDescription"), ("Details", "QuestDescription"), ("EndText", "AreaDescription"),
           ("CompletedText", "QuestCompletionLog")]
RELATIONS = {  # quest: [(kind, entry)] - the relations of this batch plus the ones the chain relies on
    4185: [('StarterNpc', 1748), ('EnderNpc', 1748)], 4186: [('StarterNpc', 1748), ('EnderNpc', 344)],
    4223: [('StarterNpc', 344), ('EnderNpc', 9560)], 4224: [('StarterNpc', 9560), ('EnderNpc', 9560)],
    4241: [('StarterNpc', 9560), ('EnderNpc', 9023)], 4242: [('StarterNpc', 9023), ('EnderNpc', 9560)],
    4264: [('EnderNpc', 9023)], 4282: [('StarterNpc', 9023), ('EnderNpc', 9023)],
    4322: [('StarterNpc', 9023), ('EnderNpc', 9560)], 6402: [('StarterNpc', 9560), ('EnderNpc', 17804)],
    6403: [('StarterNpc', 12580), ('EnderNpc', 1748)], 6501: [('StarterNpc', 1748), ('EnderNpc', 10929)],
    6502: [('StarterNpc', 10929), ('EnderNpc', 10929)]}
KEEP = {(6502, 'RewardNextQuest'): 'cache 79738 is in neither our DB nor the cache (P19.Q23 kept 0)'}


def n(v):
    v = (v or '').strip()
    if v in ('', '(NULL)'):
        return '0'
    f = float(v)
    i = int(f)
    return str(i - 2 ** 32 if i >= 2 ** 31 else i)


def data_check():
    qc = {}
    rdr = csv.DictReader(gzip.open(CACHE + 'questcache.tsv.gz', 'rt', encoding='utf-8', errors='replace', newline=''),
                         delimiter='\t', quoting=csv.QUOTE_NONE)
    for row, r in enumerate(rdr, start=2):
        if int(r['entry']) in ALLIANCE + HORDE:
            r['_row'] = row
            qc[int(r['entry'])] = r
    s = S('auditor')
    nf = 0
    absent = [q for q in ALLIANCE + HORDE if q not in qc]
    for q in ALLIANCE + HORDE:
        if q not in qc:
            continue  # not in the live cache (Horde 4903 4941 6566-6570 6585 6601 6602): stock data kept
        c = qc[q]
        kv = [(df, n(c[cf])) for cf, df in QF if (q, df) not in KEEP]
        for cf, df in QT_TEXT:
            v = c.get(cf) or ''
            if v.strip() and v.strip() != '(NULL)':
                kv.append((df, v))
        fl = int(n(c['Flags'])) & 0xFFFFFFFF
        if not fl & 0x01000000:
            kv.append(('QuestLevel', n(c['QuestLevel'])))
        kv.append(('Flags16', str(fl & 0xFFFF)))
        for i in range(1, 5):
            v = int(n(c[f'RequiredNpcOrGo{i}'])) & 0xFFFFFFFF
            kv.append((f'RequiredNpcOrGo{i}', str(-(v & 0x7FFFFFFF) if v & 0x80000000 else v)))
        kv += [(k, str(e)) for k, e in RELATIONS.get(q, [])]
        nf += len(kv)
        s.check(f"{q} {c['Title']} matches the live quest cache (questcache.tsv.gz row {c['_row']}, {len(kv)} fields)",
                "quest_template_mismatches", quest=q, text=RS.join(f"{a}{US}{b}" for a, b in kv), equals=0)
    for door in range(170562, 170570):
        s.add(action="client_packet", label=f"query Cell Door {door}", opcode=94, fields=[{"u32": door}, {"u64": 0}], consumed=False)
        s.check(f"Cell Door {door} carries the live lock 699 (gameobject cache)", "gameobject_query_mismatches", entry=door,
                expect={"data": {"1": 699}}, equals=0, within=3000)
    scenario('bb-P19-ONY-quest-data-matches-cache',
             "Bronzebeard P19-ONY: the Onyxia attunement quests (both factions) match the live Bronzebeard quest cache",
             ["Data check against drift: every quest of the Alliance (4182-6502) and Horde (4903-6602) attunement chains loads",
              "with the warcraft-reborn quest cache values (level, min level, type, chain, items, rewards, reputation tiers,",
              "objectives, text in the parity text form) and the Alliance quests with the givers/enders this batch restored.",
              "Excluded: reputation override amounts (P19.Q7) and 6502 NextQuestInChain 79738 (no such quest); quests the cache",
              "never saw keep our data (" + ' '.join(map(str, absent)) + "). "
              + f"{len(ALLIANCE + HORDE) - len(absent)} quests, {nf} field checks."],
             s, [{"id": "auditor", "race": 1, "class": 1, "level": 60}], timeout=120000)


if __name__ == '__main__':
    chain()
    jail_break()
    jail_break_fail()
    masquerade()
    masquerade_fail()
    horde()
    data_check()
