"""The world's art by zone: each zone a palette, each kind of doodad in it drawn from one family of Blizzard's later files, so a forest reads as one forest and no zone stands half modern. Stream 42; the first round's `world_art.py choose` fitted file by file, which is what left the mix: one Elwynn tree of four.

  python -I pipeline/tools/world_palette.py choose [palette ...]    every (old file, palette) the walk holds, its fit: mapping.tsv, s42/rows.pkl, s42/stayed.pkl
  python -I pipeline/tools/world_palette.py why <regex>             why an old file stays, per palette

Data: pipeline/retail/world_art/zones.tsv, a zone's palette and culture; palette.tsv, the pools. A row's scale is computed; a row may also hold where the drawn base stands under the old one (offset) and, for what is laid end to end, a quarter turn.
"""
import math
import os
import re
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import world_art as art  # noqa: E402
from world_art import world, load, save, stem, work, MAPPING  # noqa: E402
import world_kinds  # noqa: E402
from world_kinds import kind_of  # noqa: E402

# triangles a copy may draw at, by kind: the frame's limit, read in pairs (WORLD_ART.md). Placed by the hundred thousand, a bush costs more than a tree
BUDGET = {"tree": 1600, "stump": 700, "bush": 520, "grass": 400, "flower": 400, "rock": 1300, "fence": 500, "lamp": 900, "sign": 600, "cart": 1400, "prop": 700}
NATURE_KINDS = ("tree", "stump", "bush", "grass", "flower", "rock")
OFFSET_LIMIT = 6.0              # yards: how far a row moves a drawn file to stand its true base under the old one
WALL_MOST = 5.0                 # yards of air at a wall, at the largest scale a placement stands: the first round's limit for a great tree, for any file. 7.5 was a moved limit (review of 2fa70b62)
STEP_MOST = 3.5                 # yards of air under a step 1 to 6 yd up, at the largest scale, for any file
WALL_WEIGHT = 0.5               # a yard of air past the first, against the choice's score of look: 1.2 is the log of a width off by 3.3 times
OUTER_SHARE = 0.8               # of a file's placements in sets, in a palette: outer groups' for it to take a row
PLACED = {}                     # {listfile path: the largest scale Blizzard's own tiles place it at}, s42/placed_scales.pkl
OPTIONS = {"rock": 60, "tree": 40}
JOIN = (0.30, 0.04)             # yards and share of a fence's length: what laid end to end must still meet
FENCE_HEIGHT = (0.6, 1.5)       # a fence's height against the old one's, once its length is kept
# what a thing is, within its kind: a barrel takes a barrel. A file none of these names stays old, by name
SUB = {
    "lamp": (("torch", r"torch"), ("brazier", r"brazier|firepit|campfire|bonfire"), ("candle", r"candle|sconce"), ("hanging", r"hanging"), ("wall", r"walllamp|wall_lamp"), ("post", r"lamp|lantern|streetlight|lightpost|standinglight")),
    "fence": (("post", r"post|capper|endcap|_cap|_end|fenceend|bollard"), ("gate", r"gate"), ("wall", r"wall|barricade|palisade"), ("fence", r"fence|railing|picket|trellis")),
    "flower": (("mushroom", r"mushroom|fungus|toadstool"), ("lily", r"lily|lilies|lotus"), ("flower", r".")),
    "stump": (("fallen", r"fallen|log|driftwood|lumber|trunk"), ("stump", r"stump|root")),
    "cart": (("barrow", r"barrow"), ("wheel", r"wheel"), ("wagon", r"wagon|carriage|cart")),
    "prop": (("barrel", r"barrel|keg"), ("crate", r"crate|\bbox|box\d"), ("sack", r"sack|grainbag"), ("jar", r"jar|jug|urn|vase"), ("bucket", r"bucket|pail"), ("hay", r"hay"), ("bench", r"bench"), ("table", r"table"), ("chair", r"chair|stool"), ("well", r"well\d|_well"), ("trough", r"trough"), ("basket", r"basket"), ("pot", r"cauldron|pot\d|_pot"), ("ladder", r"ladder"), ("grave", r"grave|tomb"), ("anvil", r"anvil"), ("bones", r"bone|skull|skeleton|spine")),
}
# a prop's or a lamp's culture, by its old path: a human's crate takes a human's. A path that names none takes its zone's
CULTURES = (("bloodelf", r"bloodelf|silvermoon|eversong"), ("draenei", r"draenei|exodar|azuremyst|bloodmyst"), ("nightelf", r"nightelf|kalidar|darnassus|teldrassil"), ("tauren", r"tauren|mulgore|thunderbluff"), ("orc", r"\\orc\\|orgrimmar|durotar|ogre"), ("troll", r"\\troll\\|zulgurub|zulaman|zuldrak|stranglethorn"),
            ("undead", r"forsaken|undead|scourge|tirisfal|plagueland|undercity"), ("dwarf", r"dwarf|ironforge|khazmodan|darkiron"), ("gnome", r"gnome"), ("goblin", r"goblin|ratchet|booty"), ("vrykul", r"vrykul|howlingfjord"), ("human", r"\\human\\|stormwind|elwynn|westfall|duskwood|redridge|lordaeron"))


def culture_of(path):
    p = path.lower()
    for c, rx in CULTURES:
        if re.search(rx, p):
            return c
    return None


def sub_of(path, kind):
    leaf = stem(path).lower()
    for name, rx in SUB.get(kind, ()):
        if re.search(rx, leaf):
            return name
    return None


def read_zones():
    out = {}
    with open(os.path.join(MAPPING, "zones.tsv"), encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if line and not line.startswith("#"):
                a = line.split("\t")
                out[a[0]] = (a[1], a[2] if len(a) > 2 else "")
    return out


def read_palette():
    """{(palette or culture, kind): [pool, ...]} in the book's order, the first pool that fits a file its family. A row: name, kinds with commas, the pool's stems, its colour limit or nothing, why."""
    out = {}
    climates = {}
    with open(os.path.join(MAPPING, "palette.tsv"), encoding="utf-8") as f:
        for number, line in enumerate(f, 1):
            line = line.rstrip("\n")
            if not line or line.startswith("#"):
                continue
            a = line.split("\t")
            if len(a) != 5:
                raise SystemExit("palette.tsv line %d: %d columns" % (number, len(a)))
            if a[1] == "climate":
                climates[a[0]] = a[2]
                continue
            for kind in a[1].split(","):
                out.setdefault((a[0], kind), []).append({"rx": re.compile(a[2]), "colour": float(a[3]) if a[3] else art.COLOUR_LIMIT, "why": a[4]})
    # a palette's last pools: its climate's, all Blizzard's later files of the kind and the like country, by colour alone
    for palette, climate in climates.items():
        for kind in NATURE_KINDS:
            out.setdefault((palette, kind), []).extend(out.get(("climate:" + climate, kind), []))
    return out


def transform(p, row):
    """A drawn file's points in the old file's space, as M2ArtRow::ToOld."""
    import numpy as np
    c, s = math.cos(math.radians(row["yaw"])), math.sin(math.radians(row["yaw"]))
    x = (p[:, 0] * c - p[:, 1] * s) * row["scale"] + row["ox"]
    y = (p[:, 0] * s + p[:, 1] * c) * row["scale"] + row["oy"]
    return np.stack([x, y, p[:, 2] * row["scale"] + row["lift"]], axis=1)


def drawn_box(new, yaw):
    b = new["box"]
    if yaw in (90, 270):
        return [min(-b[1], -b[4]) if yaw == 90 else min(b[1], b[4]), min(b[0], b[3]) if yaw == 90 else min(-b[0], -b[3]), b[2], max(-b[1], -b[4]) if yaw == 90 else max(b[1], b[4]), max(b[0], b[3]) if yaw == 90 else max(-b[0], -b[3]), b[5]]
    if yaw == 180:
        return [-b[3], -b[4], b[2], -b[0], -b[1], b[5]]
    return list(b)


def scale_top(new):
    """The largest scale a file may stand at: the judged limit, or what Blizzard itself stood it at: a pine of 36 yd stands at 18 times in Azsuna's cliffs of Blizzard's own tiles."""
    return max(art.SCALE_LIMITS[1], new.get("placed_max", 0.0))


def fit_laid(old, new):
    """A fence laid end to end: its length the old one's, its ends where the old one's stand, by a quarter turn and an offset; its height near the old one's."""
    ob = old["box"]
    best, why = None, "no turn lays it along the old one"
    long_axis = 0 if ob[3] - ob[0] >= ob[4] - ob[1] else 1
    old_len = max(ob[3] - ob[0], ob[4] - ob[1])
    old_cross = min(ob[3] - ob[0], ob[4] - ob[1])
    for yaw in (0, 90, 180, 270):
        b = drawn_box(new, yaw)
        new_len = b[3 + long_axis] - b[long_axis]
        if new_len <= 0.05 or old_len <= 0.05:
            continue
        k = old_len / new_len
        if not art.SCALE_LIMITS[0] <= k <= scale_top(new):
            why = "scale %.2f" % k
            continue
        if not FENCE_HEIGHT[0] <= (b[5] * k) / max(ob[5], 0.05) <= FENCE_HEIGHT[1]:
            why = "height %.2f" % ((b[5] * k) / max(ob[5], 0.05))
            continue
        cross = (b[4 - long_axis] - b[1 - long_axis]) * k
        if cross > max(old_cross * 2.5, old_cross + 1.5):
            why = "too thick"
            continue
        ox = (ob[0] + ob[3]) / 2 - (b[0] + b[3]) / 2 * k
        oy = (ob[1] + ob[4]) / 2 - (b[1] + b[4]) / 2 * k
        if math.hypot(ox, oy) > OFFSET_LIMIT:
            why = "offset %.1f" % math.hypot(ox, oy)
            continue
        lift = min(ob[2] - b[2] * k, 0.0) if b[2] * k > ob[2] else 0.0
        if abs(lift) > 0.2 * ob[5] + 0.5:
            why = "lift %.2f" % lift
            continue
        row = {"scale": k, "lift": lift, "ox": ox, "oy": oy, "yaw": yaw}
        score = abs(math.log(k)) + abs(ox) * 0.05 + abs(oy) * 0.05 + (0.1 if yaw % 180 else 0.0)
        if best is None or score < best[0]:
            best = (score, row)
    return (best[1], None) if best else (None, why)


def turned_xy(xy, yaw):
    """A point of a drawn file's plan under a quarter turn, as transform."""
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    return xy[0] * c - xy[1] * s, xy[0] * s + xy[1] * c


def fit_standing(old, new, tree=False, yaw=0):
    """What stands on a base: the height the old one's by a computed scale, its true base under the old base by an offset, its reach within the old one's. A tree's true base is its trunk; a tree may stand a quarter turned, its roots nearer stock's walls."""
    ob, nb = old["box"], new["box"]
    if nb[5] <= 0.05 or ob[5] <= 0.0:
        return None, "no height"
    k = ob[5] / nb[5]
    if not art.SCALE_LIMITS[0] <= k <= scale_top(new):
        return None, "scale %.2f" % k
    old_w = max(ob[3] - ob[0], ob[4] - ob[1])
    new_w = max(nb[3] - nb[0], nb[4] - nb[1]) * k
    if old_w > 0 and not art.WIDTH_LIMITS[0] <= new_w / old_w <= art.WIDTH_LIMITS[1]:
        return None, "width %.2f" % (new_w / old_w)
    if old_w > 0 and new_w > 0:
        aspect = (nb[5] * k / new_w) / (ob[5] / old_w)
        if not art.ASPECT_LIMITS[0] <= aspect <= art.ASPECT_LIMITS[1]:
            return None, "shape %.2f" % aspect
    base_old, base_new = (old["trunk_xy"], new["trunk_xy"]) if tree else (old["base_xy"], new["base_xy"])
    base_new = turned_xy(base_new, yaw)
    ox = base_old[0] - base_new[0] * k
    oy = base_old[1] - base_new[1] * k
    if math.hypot(ox, oy) > max(OFFSET_LIMIT, art.OFFSET_SHARE * old["reach"]):
        return None, "offset %.1f" % math.hypot(ox, oy)
    reach = new["reach"] * k + math.hypot(ox, oy)
    if reach > old["reach"] + max(art.REACH_GAIN[0], art.REACH_GAIN[1] * old["reach"]):
        return None, "reach %.1f against %.1f" % (reach, old["reach"])
    if nb[2] > 0.08 * nb[5]:
        return None, "its base floats"
    lift = 0.0
    if nb[2] * k > ob[2]:
        lift = ob[2] - nb[2] * k
        # sunk to the old base, its top still at the old top: a little larger
        k = (ob[5] - lift) / nb[5]
        lift = ob[2] - nb[2] * k
        if not art.SCALE_LIMITS[0] <= k <= scale_top(new):
            return None, "scale %.2f" % k
        ox, oy = base_old[0] - base_new[0] * k, base_old[1] - base_new[1] * k
        if old_w > 0 and not art.WIDTH_LIMITS[0] <= max(nb[3] - nb[0], nb[4] - nb[1]) * k / old_w <= art.WIDTH_LIMITS[1]:
            return None, "width once sunk"
    if abs(lift) > 0.2 * ob[5] + 0.5:
        return None, "lift %.2f" % lift
    return {"scale": k, "lift": lift, "ox": ox, "oy": oy, "yaw": yaw}, None


def other_ways(o, r, f, height):
    """A tree's other ways to stand: its three other quarter turns; of a giant, its trunk nudged within the walk's limit of the old trunk's place, a fifth of that spare: roots a little off stock's walls meet them."""
    ways = []
    for yaw in (0, 90, 180, 270):
        g = f if yaw == 0 else fit_standing(o, r, True, yaw)[0]
        if not g:
            continue
        if yaw:
            ways.append(g)
        if height >= 100.0:
            step = 0.012 * o["reach"]
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (0.7, 0.7), (-0.7, 0.7), (0.7, -0.7), (-0.7, -0.7)):
                h = dict(g)
                h["ox"], h["oy"] = g["ox"] + dx * step, g["oy"] + dy * step
                if math.hypot(h["ox"], h["oy"]) <= max(OFFSET_LIMIT, art.OFFSET_SHARE * o["reach"]):
                    ways.append(h)
    return ways


def budget_level(row, kind):
    """(level, triangles): the first skin within a kind's budget, else Blizzard's first lighter level that is. None where its lightest is over."""
    limit = BUDGET.get(kind, art.DRAW_BUDGET)
    lods = row.get("lods") or []
    for level, lod in enumerate(lods):
        if lod and lod["tris"] <= limit:
            return level, lod["tris"]
    return None


def what_a_player_meets(cloud, walkable, walls, scale, own, height, tree=False):
    """world_art.what_a_player_meets, its yards growing with what stands: a giant of 230 yd whose root wall stands 7 yd off its drawn root reads as a yard does on a tree of 30. Under 100 yd tall, the first round's limits to the yard."""
    import numpy as np
    giant = height >= 100.0         # a giant's roots are its walls: named on the page, for the owner to judge
    gap_limit = max(art.GAP_LIMIT, (0.045 if giant else 0.01) * height)
    gap_high = max(art.GAP_HIGH, 0.1 * height)
    trunk_gap = max(art.TRUNK_GAP, (0.05 if giant else 0.03) * height)
    if tree and height >= 30.0:
        # the owner's order: a mix reads worse than a yard of air at a great trunk. Under a crown of 30 yd and up, a step within 3.5 yd of what is drawn, a wall within 5: said on the page
        gap_limit = max(gap_limit, 3.5)
        trunk_gap = max(trunk_gap, 5.0)
    trunk_over = max(art.TRUNK_OVER, 0.02 * height)
    gap = None
    if walkable is not None:
        # within a yard of the ground a foot is on the ground: most old trees' "surfaces" there are the underside of their collision's prism, under the ground itself (hfjord_tree_01: z -1). The first round held those too
        low = (walkable[:, 2] * scale < art.GAP_REACH) & (walkable[:, 2] * scale >= 1.0)
        gap = art.surface_gap(walkable, cloud, scale, low)
        if gap > max(gap_limit, art.surface_gap(walkable, own, scale, low) + 0.5):
            return "a walkable surface %.2f yd from what is drawn" % gap, gap, None
        high = walkable[:, 2] * scale >= art.GAP_REACH
        gap2 = art.surface_gap(walkable, cloud, scale, high)
        if gap2 > max(gap_high, art.surface_gap(walkable, own, scale, high) + 1.0):
            return "a surface high up %.2f yd from what is drawn" % gap2, gap2, None
    gap3 = None
    if walls is not None:
        gap3 = art.surface_gap(walls, cloud, scale)
        if gap3 > max(trunk_gap, art.surface_gap(walls, own, scale) + 1.0):
            return "an old wall %.2f yd from what is drawn" % gap3, gap3, gap3
        radius = float(np.percentile(np.hypot(walls[:, 0], walls[:, 1]), 95))
        if cloud is not None:
            band = cloud[(cloud[:, 2] > art.TRUNK_BAND[0]) & (cloud[:, 2] < art.TRUNK_BAND[1])]
            if len(band):
                over = (float(np.percentile(np.hypot(band[:, 0], band[:, 1]), 50)) - radius) * scale
                if over > trunk_over:
                    return "what is drawn %.2f yd past the old wall" % over, over, gap3
    return None, gap, gap3


MEET_CACHE = "s42/meet_drawn.pkl"    # the answers since a row collides with its drawn file (LR42, stream art2): meet.pkl holds stock's, of the tables before


class Meet:
    """What a player meets against what would draw, cached: one pair is asked by many palettes. What he meets is what the row's table holds (world_art.table_blob): the drawn file's own collision
    moved by the row, retail's way, where the drawn file has one and stock's file has any; else stock's."""

    def __init__(self, files):
        self.files = files
        self.old = {}
        self.drawn = {}
        self.own = {}
        self.collides = {}
        self.answers = load(MEET_CACHE) if os.path.exists(work(MEET_CACHE)) else {}
        self.tops = {}

    def own_collision(self, n, r):
        """The drawn file's own collision (world_art.drawn_collision), or None where it has none: its row keeps stock's."""
        if n not in self.own:
            if len(self.own) > 2000:
                self.own.clear()
            try:
                import retail_cdn
                retail_cdn.fetch([r["fid"]])
                self.own[n] = art.drawn_collision(art.drawn_bytes(r["fid"])) if r.get("coll_tris") else None
            except (ValueError, IndexError, struct.error, OSError):
                self.own[n] = None
        return self.own[n]

    def stock(self, name):
        if name not in self.old:
            data = self.files.read_stock(name)
            if not data:
                self.old[name] = None
            else:
                try:
                    self.collides[name] = art.stock_collides(world.Model(data))
                    walkable, walls = art.walkable_points(world.Model(data))
                    self.old[name] = (walkable, walls, art.drawn_cloud(art.Drawn(name), 1.0, 0.0) if (walkable is not None or walls is not None) else None)
                except (ValueError, IndexError, struct.error, OSError) as e:
                    self.old[name] = None
        return self.old[name]

    def cloud(self, n, r, row):
        import numpy as np
        if n not in self.drawn:
            if len(self.drawn) > 400:
                self.drawn.clear()
            self.drawn[n] = art.drawn_cloud(art.Drawn(n, r), 1.0, 0.0)
        c = self.drawn[n]
        return None if c is None else transform(c, row)

    def ask(self, name, n, r, row, typical, exact=False):
        # a fit's lift follows from its scale; a row sunk stands lower at near the same scale, so what reads it after sinking asks exactly
        key = (name, n, round(row["scale"], 3), row["yaw"], round(typical, 2), round(row["ox"], 1), round(row["oy"], 1))
        if exact:
            key += (round(row["lift"], 2),)
        if key in self.answers:
            return self.answers[key]
        s = self.stock(name)
        # a row whose stock file has no collision keeps none (world_art.drawn_collision): never a wall where 3.3.5's map and the realm have none
        own = self.own_collision(n, r) if s is not None and self.collides.get(name) else None
        if s is None:
            answer = ("no stock file", None, None)
        elif own is not None:
            # the drawn file's own walls and steps, moved by the row, against what it draws: Blizzard's own pairing, at the placement's scale; the limits the same
            import numpy as np
            pos, idx, _ = own
            walkable, walls = art.walkable_points_of(np.frombuffer(idx, dtype="<u2"), transform(pos, row).ravel())
            if walkable is None and walls is None:
                answer = (None, None, None)
            else:
                cloud = self.cloud(n, r, row)
                answer = what_a_player_meets(cloud, walkable, walls, typical, cloud, self.height(name) * typical, kind_of(name) == "tree")
        elif s[0] is None and s[1] is None:
            answer = (None, None, None)
        else:
            answer = what_a_player_meets(self.cloud(n, r, row), s[0], s[1], typical, s[2], self.height(name) * typical, kind_of(name) == "tree")
        self.answers[key] = answer
        return answer

    def height(self, name):
        return self.tops.get(name, 0.0)


def placed_pairs():
    """{(palette, old file, in a set): {"placed", "typical", "largest"}} by the walk, and the zones' map."""
    import numpy as np
    import world_mix
    w = world_mix.load_walk()
    zones = read_zones()
    known = {z: zones[z][0] for z in zones}
    missing = [z for z in w["zones"] if z not in known]
    if missing:
        print("zones with no palette: %s" % missing)
    label = np.array([known.get(z, "") for z in w["zones"]], dtype=object)
    out = {}
    order = np.lexsort((w["set"], w["name"], w["zone"]))
    zone, name, inset, scale, outer = w["zone"][order], w["name"][order], w["set"][order], w["scale"][order], w["outer"][order]
    edges = np.nonzero((zone[1:] != zone[:-1]) | (name[1:] != name[:-1]) | (inset[1:] != inset[:-1]))[0] + 1
    for a, b in zip(np.concatenate([[0], edges]), np.concatenate([edges, [len(order)]])):
        palette = label[int(zone[a])]
        if not palette:
            continue
        key = (palette, w["names"][int(name[a])], int(inset[a]))
        row = out.setdefault(key, {"placed": 0, "scales": [], "zones": {}, "outer": 0})
        row["placed"] += int(b - a)
        row["outer"] += int(outer[a:b].sum())
        row["scales"].append(scale[a:b])
        z = w["zones"][int(zone[a])]
        row["zones"][z] = row["zones"].get(z, 0) + int(b - a)
    for row in out.values():
        s = np.concatenate(row["scales"])
        row["typical"] = max(float(np.median(s)), 0.25)
        row["largest"] = float(s.max())
        del row["scales"]
    return out


# a file whose lightest level falls apart: level_skins.py's guard, edges past 10 times its first skin's
FALLS_APART = {1034335}


def pool_of(cat, new_colours):
    rows = []
    for n, r in cat.items():
        if "error" in r or n not in new_colours or r["fid"] in FALLS_APART:
            continue
        rows.append((stem(n), n, r, kind_of(n)))
    rows.sort(key=lambda x: x[0])
    return rows


def past_the_most(answer):
    """What a player meets, said of a row: None if it holds."""
    why, gap, wall = answer
    if why:
        return why
    if (wall or 0.0) > WALL_MOST or (gap or 0.0) > STEP_MOST:
        return "a wall of %.1f or a step of %.1f yd, past the most any row may hold" % (wall or 0.0, gap or 0.0)
    return None


def stands_in_reach(rows, stayed, refused, old, cat, pairs, meet):
    """Sinking moved a row after choose read it: ask again what a player meets. A great tree may yet hold by a quarter turn, a giant by its trunk a little off, within the walk's limit of its place; else it stays old and the next choose takes the next file. Returns the rows that hold."""
    keep = []
    held = moved = 0
    for r in rows:
        info = pairs.get((r["zone"], r["old"], r.get("inset", 0)))
        c = cat.get(r["new"])
        if not info or not c:
            keep.append(r)
            continue
        # judged at the largest placement: air grows with the scale, and a giant stood at 4.68 met 17 yd where its median 2.2 read 1.7
        typical = info["largest"]
        answer = meet.ask(r["old"], r["new"], c, {"scale": r["scale"], "lift": r["lift"], "ox": r["ox"], "oy": r["oy"], "yaw": r["yaw"]}, typical, True)
        why = past_the_most(answer)
        if not why:
            r["gap"], r["wall"] = answer[1], answer[2]
            keep.append(r)
            held += 1
            continue
        o = old[r["old"]]
        found = None
        if r["kind"] == "tree" and not r.get("crown") and o["box"][5] * typical >= 30.0:
            base = o["trunk_xy"]
            limit = 0.017 * o["reach"] if o["box"][5] * typical >= 100.0 else 0.0
            for yaw in (0, 90, 180, 270):
                bx, by = turned_xy(c["trunk_xy"], yaw)
                steps = [(0.0, 0.0)]
                if limit:
                    n = 7
                    steps += [(limit * i / n, limit * j / n) for i in range(-n, n + 1) for j in range(-n, n + 1) if (i or j) and i * i + j * j <= n * n]
                for dx, dy in steps:
                    f = {"scale": r["scale"], "lift": r["lift"], "yaw": yaw, "ox": base[0] - bx * r["scale"] + dx, "oy": base[1] - by * r["scale"] + dy}
                    a = meet.ask(r["old"], r["new"], c, f, typical, True)
                    if past_the_most(a):
                        continue
                    total = max((a[2] or 0.0) - 1.0, 0.0) + max((a[1] or 0.0) - 1.0, 0.0)
                    if not found or total < found[0]:
                        found = (total, f, a)
        if found:
            r["ox"], r["oy"], r["yaw"] = round(found[1]["ox"], 4), round(found[1]["oy"], 4), found[1]["yaw"]
            r["gap"], r["wall"] = found[2][1], found[2][2]
            keep.append(r)
            moved += 1
        else:
            stayed[(r["zone"], r["old"], r.get("inset", 0))] = "once sunk to its ground: %s" % why
            refused.add((r["zone"], r["old"], r.get("inset", 0), r["new"]))
    print("what a player meets, asked again of %d rows: %d hold, %d hold by another turn or a nudge, %d stay" % (len(rows), held, moved, len(rows) - len(keep)))
    return keep


def walls_of_the_table(old):
    """Each row of the tree's mapping.tsv, as it now stands, what a player meets: sinking moved some after choose read them. [{old, zone, inset, kind, placed, wall, gap, why}]. A row's trunk: a crown stands in the air."""
    import world_mix
    cat = load("catalogue.pkl")
    pairs = placed_pairs()
    meet = Meet(world._worker_files())
    meet.tops = {n: r["box"][5] for n, r in old.items() if "error" not in r}
    out = []
    for (name, zone, inset), r in sorted(world_mix.read_mapping().items()):
        info = pairs.get((zone, name, inset))
        c = cat.get(r["new"])
        if not info or not c:
            # the walk places none of it, or a file no catalogue reads: the walk's own check says so
            out.append({"old": name, "zone": zone, "inset": inset, "kind": kind_of(name), "placed": 0, "wall": None, "gap": None, "why": "" if not info else "no file reads"})
            continue
        f = {"scale": r["scale"], "lift": r["lift"], "ox": r["ox"], "oy": r["oy"], "yaw": int(r["yaw"])}
        why, gap, wall = meet.ask(name, r["new"], c, f, info["largest"], True)
        out.append({"old": name, "zone": zone, "inset": inset, "kind": kind_of(name), "placed": info["placed"], "wall": wall, "gap": gap, "why": why or ""})
    save(MEET_CACHE, meet.answers)
    return out


def banned_pairs():
    """{(palette, old file, in a set, drawn file)}: what settle or the walk turned down: choose takes the next file, not the old one, for that."""
    return load("s42/banned.pkl") if os.path.exists(work("s42/banned.pkl")) else set()


def ban(pairs):
    save("s42/banned.pkl", banned_pairs() | set(pairs))


def cmd_choose(*only):
    t0 = time.time()
    banned = banned_pairs()
    book = read_palette()
    zones = read_zones()
    palette_culture = {}
    for z, (p, c) in zones.items():
        if c:
            palette_culture[p] = c
    old = load("old.pkl")
    cat = load("catalogue.pkl")
    old_colours = load("colours_old.pkl")
    new_colours = load("colours_new.pkl")
    pairs = placed_pairs()
    files = world._worker_files()
    meet = Meet(files)
    meet.tops = {n: r["box"][5] for n, r in old.items() if "error" not in r}
    import pickle
    with open(work("s42/placed_scales.pkl"), "rb") as f:
        for n, v in pickle.load(f).items():
            if n in cat and "error" not in cat[n] and v[0] >= 10:
                cat[n]["placed_max"] = v[1]
    crowns = read_crowns()
    catalogue = pool_of(cat, new_colours)
    by_pool = {}
    used = {}
    rows, stayed = [], {}
    keys = sorted(pairs, key=lambda k: -pairs[k]["placed"])
    print("%d pairs of a palette and an old file" % len(keys), flush=True)
    for done, (palette, name, inset) in enumerate(keys):
        if only and palette not in only:
            continue
        info = pairs[(palette, name, inset)]
        if done % 2000 == 0:
            print(done, len(rows), "%.0f s" % (time.time() - t0), flush=True)
        o = old.get(name)
        kind = kind_of(name)

        def stay(why):
            stayed[(palette, name, inset)] = why

        if kind not in world_kinds.LOOK_KINDS:
            stay("a kind no palette holds: %s" % kind)
            continue
        # of a set, what stands in its outer groups: a street lamp of Stormwind, not an inn's. A row is by the file: mostly outdoors, or it stays
        if inset and info["outer"] < OUTER_SHARE * info["placed"]:
            stay("in a set inside a building: stays")
            continue
        if not o or "error" in o:
            stay("unreadable")
            continue
        # what grows may lose a glow or falling leaves, named by the row; what hands make keeps what it does
        has_light = (o.get("particles") or o.get("lights") or o.get("ribbons")) and kind not in NATURE_KINDS
        if has_light and kind != "lamp":
            stay("it has a light, an emitter or a ribbon no drawn file would bring")
            continue
        sub = None
        if kind in SUB:
            sub = sub_of(name, kind)
            if not sub:
                stay("no thing of its kind names it: %s" % stem(name))
                continue
        if not files.read_stock(name):
            stay("no stock file: the realm's world has no such model to keep")
            continue
        # a thing made by hands takes its culture's; what grows takes the zone's
        owner = palette
        if kind not in NATURE_KINDS:
            owner = culture_of(name) or palette_culture.get(palette) or "human"
            if sub == "bones":
                owner = "bones"
        pools = book.get((owner, kind), [])
        if not pools:
            stay("the book holds no %s for %s" % (kind, owner))
            continue
        chosen = None
        why_not = {}
        crown_row = crowned(old, cat, new_colours, name, palette, crowns, meet, info)
        if crown_row and (palette, name, inset, crown_row["new"]) in banned:
            crown_row = None
        if crown_row:
            crown_row.update({"inset": inset, "placed": info["placed"], "where": ", ".join("%s %d" % z for z in sorted(info["zones"].items(), key=lambda kv: -kv[1])[:3]), "old_tris": (o["lods"][0] or {}).get("tris", 0) if o["lods"] else 0, "old_moving": o.get("moving_bones", 0)})
            rows.append(crown_row)
            continue
        for pool in pools:
            key = id(pool["rx"]), kind
            if key not in by_pool:
                by_pool[key] = [(s, n, r) for s, n, r, k in catalogue if (k == kind or (kind == "tree" and "mushroom" in s)) and pool["rx"].search(s)]
            options = []
            for s, n, r in by_pool[key]:
                if (palette, name, inset, n) in banned:
                    why_not[n] = "turned down by the buildings, the ground or the walk"
                    continue
                if kind == "tree" and "mushroom" in s and "mushroom" not in stem(name):
                    why_not[n] = "another thing"
                    continue
                if kind in NATURE_KINDS and kind not in ("stump", "flower"):
                    if any(w in s and w not in stem(name) for w in art.PIECES):
                        why_not[n] = "a piece"
                        continue
                elif sub_of(n, kind) != sub:
                    why_not[n] = "another thing"
                    continue
                lods = r.get("lods") or [None]
                if not lods[0] or not lods[0]["tris"]:
                    why_not[n] = "no skin"
                    continue
                level = budget_level(r, kind)
                if level is None:
                    why_not[n] = "over its kind's budget at its lightest"
                    continue
                if r.get("particles", 0) > (4 if kind == "lamp" else art.MAX_EMITTERS) or r.get("ribbons"):
                    why_not[n] = "brings %d emitters" % r.get("particles", 0)
                    continue
                if has_light and not (r.get("particles") or r.get("lights")):
                    why_not[n] = "the old one gives light, this one none"
                    continue
                if any(t[0] for t in r.get("textures", ())):
                    why_not[n] = "a texture slot a placed doodad never fills"
                    continue
                if new_colours[n].get("largest", 0) > art.MAX_TEXTURE_SIDE:
                    why_not[n] = "texture of %d" % new_colours[n]["largest"]
                    continue
                f, why = fit_laid(o, r) if kind == "fence" and sub in ("fence", "wall") else fit_standing(o, r, kind == "tree")
                if not f:
                    why_not[n] = why
                    continue
                if f["scale"] * info["largest"] > max(art.DRAW_LIMIT, r.get("placed_max", 0.0)):
                    why_not[n] = "over %d times its file where it is placed largest" % art.DRAW_LIMIT
                    continue
                if o.get("moving_bones", 0) and kind in ("tree", "bush", "grass") and not (r["flags"] & 0x40000) and not r.get("moving_bones", 0):
                    why_not[n] = "the old file sways, this one stands still"
                    continue
                distance = art.colour_distance(old_colours.get(name, {}).get("colour"), new_colours[n]["colour"])
                if distance > pool["colour"]:
                    why_not[n] = "another colour"
                    continue
                old_w = max(o["box"][3] - o["box"][0], o["box"][4] - o["box"][1]) or 1.0
                new_w = max(r["box"][3] - r["box"][0], r["box"][4] - r["box"][1]) * f["scale"]
                score = abs(math.log(max(new_w / old_w, 0.01))) * 1.2 + distance / 40.0 + abs(math.log(f["scale"])) * 0.35
                score += 0.45 * used.get((palette, kind, n), 0)
                options.append((score, n, r, f))
            options.sort(key=lambda x: x[0])
            # "never break": of what passes, the fit whose walls and steps stay nearest the art, a yard of air at the wall weighing as a look
            best = None
            for score, n, r, f in options[:OPTIONS.get(kind, 12)]:
                why, gap, wall = meet.ask(name, n, r, f, info["largest"])
                if why:
                    why_not[n] = why
                    continue
                # never past these, a giant or no: the review's read of the rule's top end
                if (wall or 0.0) > WALL_MOST or (gap or 0.0) > STEP_MOST:
                    why_not[n] = "a wall or a step past the most any row may hold"
                    continue
                total = score + WALL_WEIGHT * max((wall or 0.0) - 1.0, 0.0) + WALL_WEIGHT * max((gap or 0.0) - 1.0, 0.0)
                if best is None or total < best[0]:
                    best = (total, n, r, f, gap, wall)
            # a great tree whose straight fit keeps air at its wall, or none that passes: a quarter turn, a giant's trunk a little off. Air is what the owner must never walk into
            height = o["box"][5] * info["typical"]
            if kind == "tree" and height >= 30.0 and (best is None or (best[5] or 0.0) > 2.0 or (best[4] or 0.0) > 2.0):
                for score, n, r, f in options[:12]:
                    for g in other_ways(o, r, f, height):
                        why, gap, wall = meet.ask(name, n, r, g, info["largest"])
                        if why or (wall or 0.0) > WALL_MOST or (gap or 0.0) > STEP_MOST:
                            continue
                        total = score + WALL_WEIGHT * max((wall or 0.0) - 1.0, 0.0) + WALL_WEIGHT * max((gap or 0.0) - 1.0, 0.0)
                        if best is None or total < best[0]:
                            best = (total, n, r, g, gap, wall)
            if best:
                chosen = (best[1], best[2], best[3], best[4], pool, best[5])
                break
        if not chosen:
            top = {}
            for w in why_not.values():
                short = re.sub(r"[\d.]+", "#", w)
                top[short] = top.get(short, 0) + 1
            stay("no file of %d pools fits: %s" % (len(pools), sorted(top.items(), key=lambda kv: -kv[1])[:4] or "an empty pool"))
            continue
        n, r, f, gap, pool, wall = chosen
        used[(palette, kind, n)] = used.get((palette, kind, n), 0) + 1
        level, tris = budget_level(r, kind)
        rows.append({"old": name, "zone": palette, "inset": inset, "new": n, "fid": r["fid"], "scale": round(f["scale"], 4), "lift": round(f["lift"], 4), "ox": round(f["ox"], 4), "oy": round(f["oy"], 4), "yaw": f["yaw"],
                     "look": palette, "kind": kind, "why": pool["why"], "old_tris": (o["lods"][0] or {}).get("tris", 0) if o["lods"] else 0, "new_tris": tris, "level": level, "first_tris": r["lods"][0]["tris"],
                     "last_tris": ([x for x in r["lods"] if x] or [{"tris": 0}])[-1]["tris"], "memory": new_colours[n]["memory"], "placed": info["placed"], "where": ", ".join("%s %d" % z for z in sorted(info["zones"].items(), key=lambda kv: -kv[1])[:3]), "gap": gap, "wall": wall,
                     "wind": bool(r["flags"] & 0x40000), "old_moving": o.get("moving_bones", 0)})
    save(MEET_CACHE, meet.answers)
    save("s42/rows.pkl", rows)
    save("s42/stayed.pkl", stayed)
    write_stayed(stayed)
    write_mapping(rows)
    write_evidence(rows, cat)
    from collections import Counter
    print("%d rows of %d old files drawing %d modern files, %d placements; %d stay, %.0f s" % (len(rows), len({r["old"] for r in rows}), len({r["new"] for r in rows}), sum(r["placed"] for r in rows), len(stayed), time.time() - t0))
    print(Counter(r["kind"] for r in rows).most_common())
    reasons = Counter()
    for k, why in stayed.items():
        reasons[re.sub(r"[\d.]+", "#", why)[:70]] += pairs[k]["placed"]
    for w, c in reasons.most_common(25):
        print(" %7d %s" % (c, w))


def read_crowns():
    """{(palette, old file's stem): (trunk's stem, crown's stem, why)}: crowns.tsv."""
    out = {}
    q = os.path.join(MAPPING, "crowns.tsv")
    if os.path.exists(q):
        with open(q, encoding="utf-8") as f:
            for line in f:
                line = line.rstrip("\n")
                if line and not line.startswith("#"):
                    a = line.split("\t")
                    out[(a[0], a[1])] = (a[2], a[3], a[4])
    return out


def crowned(old, cat, colours, name, palette, crowns, meet, info):
    """A row of a trunk and Blizzard's own crown over it: the trunk's scale where stock's collision stands on it; the crown's height at the old top. None where crowns.tsv names none or no scale passes."""
    row = crowns.get((palette, stem(name)))
    if not row:
        return None
    by_stem = getattr(crowned, "by_stem", None)
    if by_stem is None:
        by_stem = crowned.by_stem = {stem(n): n for n, r in cat.items() if "error" not in r}
    trunk_n, crown_n = by_stem.get(row[0]), by_stem.get(row[1])
    if not trunk_n or not crown_n:
        raise SystemExit("crowns.tsv: %s or %s is not in the catalogue" % row[:2])
    o, t, c = old[name], cat[trunk_n], cat[crown_n]
    best = None
    for k in (1.0, 0.95, 1.05, 0.9, 1.1, 0.85, 1.15, 0.8, 1.2, 0.75, 1.25, 0.7, 1.3, 0.65, 1.35, 1.4, 0.6, 1.5):
        f = {"scale": k, "lift": 0.0, "ox": o["trunk_xy"][0] - t["trunk_xy"][0] * k, "oy": o["trunk_xy"][1] - t["trunk_xy"][1] * k, "yaw": 0}
        if t["box"][2] * k > o["box"][2]:
            f["lift"] = o["box"][2] - t["box"][2] * k
        answer = meet.ask(name, trunk_n, t, f, info["largest"])
        if past_the_most(answer):
            continue
        why, gap, wall = answer
        # "never break": of the scales that pass, where the wall and the step stand nearest the trunk that's drawn: a walk read 2.8 yd of air at the first that passed
        air = (wall or 0.0) + (gap or 0.0) + abs(math.log(k)) * 0.5
        if best is None or air < best[3]:
            best = (f, gap, wall, air)
    if best is None:
        return None
    f, gap, wall = best[:3]
    ck = o["box"][5] / c["box"][5]
    level = budget_level(c, "tree")
    tl = budget_level(t, "tree")
    if level is None or tl is None:
        return None
    box = [c["box"][0] * ck, c["box"][1] * ck, c["box"][2] * ck, c["box"][3] * ck, c["box"][4] * ck, c["box"][5] * ck]
    return {"old": name, "zone": palette, "new": trunk_n, "fid": t["fid"], "scale": round(f["scale"], 4), "lift": round(f["lift"], 4), "ox": round(f["ox"], 4), "oy": round(f["oy"], 4), "yaw": 0, "look": palette, "kind": "tree", "why": row[2],
            "new_tris": tl[1] + level[1], "level": tl[0], "first_tris": t["lods"][0]["tris"], "last_tris": ([x for x in t["lods"] if x] or [{"tris": 0}])[-1]["tris"], "memory": colours[trunk_n]["memory"] + colours[crown_n]["memory"], "gap": gap, "wall": wall, "wind": bool(c["flags"] & 0x40000),
            "crown": crown_n, "crown_fid": c["fid"], "crown_level": level[0], "crown_scale": round(ck, 4), "crown_lift": 0.0, "crown_x": 0.0, "crown_y": 0.0, "crown_box": [round(x, 3) for x in box]}


def write_evidence(rows, cat):
    with open(os.path.join(MAPPING, "scale_evidence.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("# Written by world_palette.py choose: FileDataID, the largest scale Blizzard's own later tiles place it at, of the files the rows draw and that scale past the judged limit\n")
        seen = set()
        for r in rows:
            for n in (r["new"], r.get("crown")):
                c = cat.get(n) if n else None
                if c and c.get("placed_max", 0.0) > art.SCALE_LIMITS[1] and c["fid"] not in seen:
                    seen.add(c["fid"])
                    f.write("%d\t%.3f\t%s\n" % (c["fid"], c["placed_max"], n))


def write_stayed(stayed):
    """stayed.tsv beside mapping.tsv: why each old file of a kind a palette holds stands old: the table's other half, so `world_mix.py check` reads the tree's own reasons and not the work folder's, which may be of another table."""
    with open(os.path.join(MAPPING, "stayed.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("# Written by world_palette.py with mapping.tsv: palette, old file, in a set, why it stays old\n")
        for (palette, name, inset), why in sorted(stayed.items()):
            if kind_of(name) in world_kinds.LOOK_KINDS:
                f.write("%s\t%s\t%d\t%s\n" % (palette, name, inset, why.replace("\t", " ").replace("\n", " ")))


def write_mapping(rows):
    with open(os.path.join(MAPPING, "mapping.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("# Written by world_palette.py choose from zones.tsv and palette.tsv: old file, palette, what draws, its FileDataID, scale, lift, palette again, triangles old and new and at its last LOD, texture MB, wind, placed, where, the walkable gap, why, offset x, offset y, a quarter turn, in a set\n")
        for r in sorted(rows, key=lambda x: (x["look"], -x["placed"])):
            f.write("\t".join(str(x) for x in (r["old"], r["zone"], r["new"], r["fid"], r["scale"], r["lift"], r["look"], r["old_tris"], r["new_tris"], r["last_tris"], "%.1f" % (r["memory"] / 1048576.0), int(r["wind"]), r["placed"], r["where"], "" if r["gap"] is None else "%.2f" % r["gap"], r["why"], r["ox"], r["oy"], r["yaw"], r["inset"], r.get("crown_fid", 0), r.get("crown_scale", 0.0), r.get("crown_lift", 0.0), r.get("crown_x", 0.0), r.get("crown_y", 0.0))) + "\n")


def cmd_settle():
    """Each row against what stands beside it. A kind that reaches into a building's box at over 2% of its palette's placements stays. A row whose drawn base stands off its ground (world_mix.py ground) sinks by what its worst 2% of placements need, within the lift's limit; past that it stays. Run after choose; run the ground again after."""
    import world_mix
    rows = load("s42/rows.pkl")
    stayed = load("s42/stayed.pkl")
    cat = placed_catalogue(load("catalogue.pkl"))
    old = load("old.pkl")
    numbers = art.palette_numbers()
    reaches = {}
    for r in rows:
        c = cat[r["new"]]
        reach = c["reach"] * r["scale"] + math.hypot(r["ox"], r["oy"])
        if r.get("crown"):
            reach = max(reach, cat[r["crown"]]["reach"] * r["crown_scale"])
        reaches[art.row_key(r, numbers)] = (reach, old[r["old"]]["reach"], old[r["old"]]["box"][5])
    entered = art.neighbours(reaches)
    gone = {k for k, (n, total) in entered.items() if n > art.BUILDING_SHARE * total and n > 3}
    keep = []
    refused = set()
    for r in rows:
        if art.row_key(r, numbers) in gone:
            n, total = entered[art.row_key(r, numbers)]
            stayed[(r["zone"], r["old"], r.get("inset", 0))] = "%d of %d placements would reach a building's box the old file stood clear of" % (n, total)
            refused.add((r["zone"], r["old"], r.get("inset", 0), r["new"]))
        else:
            keep.append(r)
    print("%d rows stay for the buildings beside them" % (len(rows) - len(keep)))
    rows = keep
    save("s42/rows.pkl", rows)
    code = world_mix.cmd_ground("--working")
    for attempt in range(3):
        if not code:
            break
        bad = load("s42/floats.pkl")
        keep = []
        sunk = dropped = 0
        for r in rows:
            v = bad.get((r["old"], r["zone"])) if not r.get("inset") else None
            if not v:
                keep.append(r)
                continue
            lift = r["lift"] - max(v[3], 0.0)
            why = None if not r.get("crown") and (r.get("yaw", 0) == 0 or r["kind"] == "tree") else "a crown or a run stands as it is"
            if not why and abs(lift) > 0.2 * old[r["old"]]["box"][5] + 0.5:
                why = "past what it may sink"
            if not why:
                # sunk, and its top where the old top stood: the walk holds the top, so the file grows by what it sank
                o, c = old[r["old"]], cat[r["new"]]
                k = (o["box"][5] - lift) / c["box"][5]
                old_w = max(o["box"][3] - o["box"][0], o["box"][4] - o["box"][1]) or 1.0
                new_w = max(c["box"][3] - c["box"][0], c["box"][4] - c["box"][1]) * k
                tree = r["kind"] == "tree"
                base_old, base_new = (o["trunk_xy"], c["trunk_xy"]) if tree else (o["base_xy"], c["base_xy"])
                base_new = turned_xy(base_new, r.get("yaw", 0))
                # a nudge stays a nudge
                nudge = r["ox"] - (base_old[0] - base_new[0] * r["scale"]), r["oy"] - (base_old[1] - base_new[1] * r["scale"])
                ox, oy = base_old[0] - base_new[0] * k + nudge[0], base_old[1] - base_new[1] * k + nudge[1]
                if not art.WIDTH_LIMITS[0] <= new_w / old_w <= art.WIDTH_LIMITS[1] or k > scale_top(c) or c["reach"] * k + math.hypot(ox, oy) > o["reach"] + max(art.REACH_GAIN[0], art.REACH_GAIN[1] * o["reach"]):
                    why = "past what its fit allows once sunk"
            if why:
                stayed[(r["zone"], r["old"], 0)] = "its base stands off the ground at %d of %d placements: %s" % (v[1], v[0], why)
                refused.add((r["zone"], r["old"], 0, r["new"]))
                dropped += 1
                continue
            r["lift"], r["scale"], r["ox"], r["oy"] = round(lift, 4), round(k, 4), round(ox, 4), round(oy, 4)
            keep.append(r)
            sunk += 1
        print("%d rows sunk, %d stay for their ground" % (sunk, dropped))
        rows = keep
        save("s42/rows.pkl", rows)
        code = world_mix.cmd_ground("--working")
    if code:
        # what sinking did not settle stays
        bad = load("s42/floats.pkl")
        keep = [r for r in rows if r.get("inset") or (r["old"], r["zone"]) not in bad]
        for r in rows:
            v = bad.get((r["old"], r["zone"])) if not r.get("inset") else None
            if v:
                stayed[(r["zone"], r["old"], 0)] = "its base stands off the ground at %d of %d placements, sunk as far as it settled" % (v[1], v[0])
                refused.add((r["zone"], r["old"], 0, r["new"]))
        print("%d rows stay for the ground they still stand off" % (len(rows) - len(keep)))
        rows = keep
        save("s42/rows.pkl", rows)
        code = world_mix.cmd_ground("--working")
    save("s42/stayed.pkl", stayed)
    # what a player meets of a row as it now stands: a sunk row was read before it sank
    meet = Meet(world._worker_files())
    meet.tops = {n: x["box"][5] for n, x in old.items() if "error" not in x}
    rows = stands_in_reach(rows, stayed, refused, old, cat, placed_pairs(), meet)
    save(MEET_CACHE, meet.answers)
    save("s42/rows.pkl", rows)
    save("s42/stayed.pkl", stayed)
    ban(refused)
    print("%d pairs turned down in this settle, %d in all: the next choose takes the next file" % (len(refused), len(banned_pairs())))
    write_stayed(stayed)
    write_mapping(rows)
    write_evidence(rows, placed_catalogue(cat))
    return code


HOLD_TOGETHER = 0.25        # of a palette's kind, by size: under this it reads as an old zone with strays, and stays whole
HOLD_KINDS = ("tree", "stump", "bush", "grass", "flower", "rock", "fence", "lamp")


def cmd_hold():
    """A zone's look must hold together: a palette whose kind stands under a quarter modern by size stays all old in that kind. A few modern trees among old ones read worse than none. Run after settle."""
    import numpy as np
    import world_mix
    w = world_mix.load_walk()
    old = load("old.pkl")
    rows = load("s42/rows.pkl")
    stayed = load("s42/stayed.pkl")
    palettes = world_mix.zone_palettes()
    under = {(r["old"], r["zone"], r.get("inset", 0)) for r in rows}
    sizes = np.array([world_mix.size_of(old, n) for n in w["names"]])
    kinds = [kind_of(n) for n in w["names"]]
    total = {}
    keys, inverse = np.unique(np.stack([w["name"], w["zone"], w["set"]], axis=1), axis=0, return_inverse=True)
    weight = np.bincount(inverse.ravel(), weights=sizes[w["name"]] * w["scale"].astype(np.float64) ** 2)
    counts = np.bincount(inverse.ravel())
    keys_at = {(int(a_), int(b_), int(c_)): i for i, (a_, b_, c_) in enumerate(keys)}
    for (ni, zi, inset), size in zip(keys, weight):
        palette = palettes.get(w["zones"][int(zi)])
        kind = kinds[int(ni)]
        if not palette or kind not in HOLD_KINDS:
            continue
        t = total.setdefault((palette, kind), [0.0, 0.0, 0, 0])
        t[1] += float(size)
        t[3] += int(counts[keys_at[(int(ni), int(zi), int(inset))]])
        if (w["names"][int(ni)], palette, int(inset)) in under:
            t[0] += float(size)
            t[2] += int(counts[keys_at[(int(ni), int(zi), int(inset))]])
    # by size and by count: a few strays of another zone's giant don't send a whole zone's palms back
    weak = {k: v[0] / v[1] for k, v in total.items() if v[1] and v[0] / v[1] < HOLD_TOGETHER and v[2] < 0.33 * v[3] and v[0]}
    keep = []
    for r in rows:
        share = weak.get((r["zone"], r["kind"]))
        if share is None:
            keep.append(r)
        else:
            stayed[(r["zone"], r["old"], r.get("inset", 0))] = "the zone's %s stands %.0f%% modern by size: under a quarter it stays all old, so it holds together" % (r["kind"], 100 * share)
    print("%d rows of %d kinds of palettes go back whole: %s" % (len(rows) - len(keep), len(weak), sorted("%s %s %.0f%%" % (k[0], k[1], 100 * v) for k, v in weak.items())[:60]))
    save("s42/rows.pkl", keep)
    save("s42/stayed.pkl", stayed)
    write_stayed(stayed)
    write_mapping(keep)
    write_evidence(keep, placed_catalogue(load("catalogue.pkl")))


def cmd_prune(log):
    """A row the walk faults stays old, with the walk's words: the walk's limits don't move. Read a log of `world_art.py check`; pack and walk again after."""
    rows = load("s42/rows.pkl")
    stayed = load("s42/stayed.pkl")
    numbers = art.palette_numbers()
    named = {}
    for r in rows:
        named.setdefault(stem(r["old"]) + " in palette %d%s" % (numbers[r["zone"]], "|s" if r.get("inset") else ""), r)
    gone = {}
    with open(log, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith(" FAULT "):
                where, _, why = line[7:].strip().partition(": ")
                if where in named:
                    gone[where] = why
    keep = []
    refused = set()
    for r in rows:
        key = stem(r["old"]) + " in palette %d%s" % (numbers[r["zone"]], "|s" if r.get("inset") else "")
        if key in gone:
            stayed[(r["zone"], r["old"], r.get("inset", 0))] = "the walk: " + gone[key]
            refused.add((r["zone"], r["old"], r.get("inset", 0), r["new"]))
        else:
            keep.append(r)
    ban(refused)
    print("%d rows pruned of %d" % (len(rows) - len(keep), len(rows)))
    save("s42/rows.pkl", keep)
    save("s42/stayed.pkl", stayed)
    write_stayed(stayed)
    write_mapping(keep)
    write_evidence(keep, placed_catalogue(load("catalogue.pkl")))


def placed_catalogue(cat):
    import pickle
    with open(work("s42/placed_scales.pkl"), "rb") as f:
        for n, v in pickle.load(f).items():
            if n in cat and "error" not in cat[n] and v[0] >= 10:
                cat[n]["placed_max"] = v[1]
    return cat


def cmd_why(rx):
    stayed = load("s42/stayed.pkl")
    rx = re.compile(rx)
    for (palette, name, inset), why in sorted(stayed.items()):
        if rx.search(name):
            print(palette, stem(name), inset, why[:170])


COMMANDS = {"choose": cmd_choose, "why": cmd_why, "settle": cmd_settle, "prune": cmd_prune, "hold": cmd_hold}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        sys.exit(1)
    sys.exit(COMMANDS[sys.argv[1]](*sys.argv[2:]) or 0)
