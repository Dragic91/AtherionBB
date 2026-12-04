"""The glyph page's geometry and words, offline: every rect against the page and each other, every text with the game's font.

  python -I glyph_layout_check.py [--preview out.png]

Reads the rects where the page reads them (client/WoW/Source/Retail/Game/Combat/TalentsPanel.cpp, GLYPH LAYOUT), the fonts by retail's
Blizzard_Fonts_Shared (FontStyles.xml -> Fonts.xml -> file and height), the font file and the art from the game's own archives, and all of the class
lists in GlyphCatalog.inc with each glyph's description out of the realm's Spell.dbc. Fails on: a rect off the page; two rects over one another; a socket
over a socket or over the words; art that is not in the archives or coordinates off its file; any glyph's name or description, or any fixed line, that
does not fit its rect in its lines. Tokens in a description ($s1, $d) read as 100, wider than nearly every value the game fills in.
Measured in page units, so independent of UI scale: F996 reads the same rects from the engine at three scales.
With --preview it also draws the page for a designer's eye: never evidence.
"""
import os
import re
import sys
import xml.etree.ElementTree as ET
from io import BytesIO

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from dbc import Dbc  # noqa: E402
import paths  # noqa: E402

try:
    import storm
except OSError:
    # third_party is not in a lane's tree: the one in the workspace's main tree
    sys.modules.pop("storm", None)
    sys.path.insert(0, os.path.join(paths.WORKSPACE, "AtherionWoW", "pipeline", "tools"))
    import storm

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

REPO = os.path.dirname(os.path.dirname(HERE))
PANEL = os.path.join(REPO, "client", "WoW", "Source", "Retail", "Game", "Combat", "TalentsPanel.cpp")
CATALOG = os.path.join(REPO, "client", "WoW", "Source", "Retail", "Game", "Combat", "GlyphCatalog.inc")
FONT_DIR = os.path.join(paths.WORKSPACE, "retail", "wow-ui-source", "Interface", "AddOns", "Blizzard_Fonts_Shared", "Shared")
PAGE_W, PAGE_H = 1612, 856
COL_DESCRIPTION = 170   # Spell.dbc 3.3.5.12340: Description_lang's enUS
COL_ICON = 133          # SpellIconID, unused here but for the record
LINE_FACTOR = 1.2       # a line's height to the font's: FRIZQT__'s ascent and descent, F996 reads the engine's

fails = []


def check(ok, text):
    if not ok:
        fails.append(text)
    return ok


def rects(body, table):
    block = re.search(r"local %s = \{(.*?)\n\}" % table, body, re.S).group(1)
    out = {}
    for name, x, y, w, h, rest in re.findall(r"(\w+) = \{ ([\d.]+), ([\d.]+), ([\d.]+), ([\d.]+)(.*?)\},", block):
        font = re.search(r'"(\w+)", (\d+)', rest)
        out[name] = (float(x), float(y), float(w), float(h), font.group(1) if font else None, int(font.group(2)) if font else 0)
    return out


def overlap(a, b):
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


class Fonts:
    """FontStyles.xml's name -> inherited FontFamily -> the roman member's file and height."""

    def __init__(self, chain):
        self.parent, self.family = {}, {}
        for name in ("FontStyles.xml", "Fonts.xml"):
            text = open(os.path.join(FONT_DIR, name), encoding="utf-8").read()
            text = re.sub(r'xmlns(:\w+)?="[^"]*"', "", text)
            text = re.sub(r'xsi:\w+="[^"]*"', "", text)
            for node in ET.fromstring(text):
                tag = node.tag.split("}")[-1]
                if tag == "Font":
                    self.parent[node.get("name")] = (node.get("inherits"), node.get("font"), node.get("height"))
                elif tag == "FontFamily":
                    for member in node:
                        if member.get("alphabet") == "roman":
                            font = member.find("Font")
                            self.family[node.get("name")] = (font.get("font"), float(font.get("height")))
        self.chain = chain
        self.loaded = {}

    def spec(self, name):
        seen = 0
        while name and seen < 10:
            if name in self.family:
                return self.family[name]
            inherit, font, height = self.parent.get(name, (None, None, None))
            if font and height:
                return font, float(height)
            name = inherit
            seen += 1
        raise KeyError(name)

    def get(self, name):
        path, height = self.spec(name)
        key = (path.lower(), height)
        if key not in self.loaded:
            self.loaded[key] = (ImageFont.truetype(BytesIO(self.chain.read(path)), int(height)), height)
        return self.loaded[key]


def wrap(font, text, width):
    lines = []
    for paragraph in text.replace("\r", "").split("\n"):
        current = ""
        for word in paragraph.split(" "):
            attempt = current + " " + word if current else word
            if font.getlength(attempt) <= width or not current:
                current = attempt
            else:
                lines.append(current)
                current = word
        lines.append(current)
    return lines


def fit(fonts, rect, text, what):
    font, height = fonts.get(rect[4])
    lines = wrap(font, text, rect[2])
    wide = max(font.getlength(line) for line in lines)
    allowed = rect[5]
    ok = len(lines) <= allowed and wide <= rect[2] and len(lines) * height * LINE_FACTOR <= rect[3] + 0.5
    check(ok, "%s: %d lines of %d, %.0f wide of %.0f, %.0f high of %.0f: %s" % (what, len(lines), allowed, wide, rect[2], len(lines) * height * LINE_FACTOR, rect[3], text[:70]))
    return len(lines)


def normalize(text):
    text = re.sub(r"\$[lg]([^:;]*):([^;]*);", lambda m: max(m.group(1), m.group(2), key=len), text)
    text = re.sub(r"\$\{[^}]*\}", "100", text)
    text = re.sub(r"\$\??[0-9]*[a-zA-Z][0-9]*", "100", text)
    return text


def chain_of_game():
    data = paths.GAME_DATA
    names = ["common.MPQ", "common-2.MPQ", "expansion.MPQ", "lichking.MPQ", os.path.join("enUS", "locale-enUS.MPQ"), os.path.join("enUS", "expansion-locale-enUS.MPQ"),
             os.path.join("enUS", "lichking-locale-enUS.MPQ"), "patch.MPQ", "patch-2.MPQ", "patch-3.MPQ", os.path.join("enUS", "patch-enUS.MPQ"), os.path.join("enUS", "patch-enUS-2.MPQ"),
             os.path.join("enUS", "patch-enUS-3.MPQ")]
    atherion = sorted(os.path.join("Atherion", n) for n in os.listdir(os.path.join(data, "Atherion")) if n.lower().endswith(".mpq"))
    # as the client layers them: storm.Chain asks the last first, so Atherion's archives win, as they do in the game
    return storm.Chain([os.path.join(data, n) for n in names + atherion if os.path.exists(os.path.join(data, n))])


def main():
    source = open(PANEL, encoding="utf-8").read().replace("\r\n", "\n")
    layout = source[source.index("-- GLYPH LAYOUT BEGIN"):source.index("-- GLYPH LAYOUT END")]
    page, card, row = rects(layout, "GLYPH_PAGE"), rects(layout, "GLYPH_CARD"), rects(layout, "GLYPH_ROW")
    scale, wheel_x, wheel_y = (float(v) for v in re.search(r"WHEEL_SCALE, WHEEL_X, WHEEL_Y = ([\d.]+), ([\d.]+), ([\d.]+)", layout).groups())
    sockets = eval("[" + re.search(r"local SOCKET_AT = \{(.*?)\}\s*--", source).group(1).replace("{", "(").replace("}", ")") + "}]".replace("}", ""))
    kinds = [int(v) for v in re.search(r"local GLYPH_TYPES = \{ ([\d, ]+) \}", source).group(1).split(",")]
    counts = {"rects": 0, "pairs": 0, "words": 0}

    # the page's rects: on the page, none over another. What may lie over another by design is named
    together = {("List", "Empty"), ("GroupLabel", "GroupPrimary"), ("GroupLabel", "GroupSecondary")}
    names = sorted(page)
    for name in names:
        r = page[name]
        counts["rects"] += 1
        check(r[0] >= 0 and r[1] >= 0 and r[0] + r[2] <= PAGE_W and r[1] + r[3] <= PAGE_H, "%s off the page: %s" % (name, r[:4]))
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            counts["pairs"] += 1
            if (a, b) not in together and (b, a) not in together:
                check(not overlap(page[a], page[b]), "%s over %s" % (a, b))
    # the inside of a card and of a row
    for label, inner, parent in (("card", card, page["Card1"]), ("row", row, row["Height"])):
        for name, r in inner.items():
            counts["rects"] += 1
            check(r[0] >= 0 and r[1] >= 0 and r[0] + r[2] <= parent[2] and r[1] + r[3] <= parent[3], "%s %s off its %s: %s" % (label, name, label, r[:4]))
        keys = [k for k in inner if k not in ("Height", "Ring")]
        for i, a in enumerate(keys):
            for b in keys[i + 1:]:
                counts["pairs"] += 1
                check(not overlap(inner[a], inner[b]), "%s: %s over %s" % (label, a, b))
    check(page["List"][2] >= row["Height"][2], "the list narrower than a row")
    check(page["Card1"][2] == page["Card2"][2] and page["Card1"][3] == page["Card2"][3], "cards of two sizes")

    # the wheel: sockets clear of each other, of the left side's words and of the divider
    left_words = [page[n] for n in ("GroupLabel", "GroupPrimary", "GroupSecondary", "Hint1", "Hint2")]
    placed = []
    for index, (x, y) in enumerate(sockets):
        cx, cy = wheel_x + (x - 178) * scale, wheel_y + (y - 236) * scale
        radius = (108 if kinds[index] == 1 else 86) * scale / 2
        click = 90 * scale
        placed.append((cx, cy, radius, click))
        box = (cx - radius, cy - radius, radius * 2, radius * 2)
        counts["rects"] += 1
        check(box[0] >= 0 and box[1] >= 0 and box[0] + box[2] <= page["Divider"][0] and box[1] + box[3] <= PAGE_H, "socket %d off the left side: %s" % (index + 1, box))
        for words, name in zip(left_words, ("GroupLabel", "GroupPrimary", "GroupSecondary", "Hint1", "Hint2")):
            counts["pairs"] += 1
            check(not overlap(box, words), "socket %d over %s" % (index + 1, name))
    for i, a in enumerate(placed):
        for j, b in enumerate(placed[i + 1:], i + 1):
            counts["pairs"] += 1
            distance = ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5
            check(distance >= a[2] + b[2], "socket %d's art over socket %d's: %.0f < %.0f" % (i + 1, j + 1, distance, a[2] + b[2]))
            check(abs(a[0] - b[0]) >= (a[3] + b[3]) / 2 or abs(a[1] - b[1]) >= (a[3] + b[3]) / 2, "socket %d's click over socket %d's" % (i + 1, j + 1))
    wheel_radius = 155 * scale
    check(wheel_x - wheel_radius >= 0 and wheel_x + wheel_radius <= page["Divider"][0] and wheel_y - wheel_radius >= 0 and wheel_y + wheel_radius <= PAGE_H, "the wheel off the left side")
    check(wheel_y - wheel_radius >= page["GroupPrimary"][1] + page["GroupPrimary"][3], "the wheel under the group buttons")
    check(wheel_y + wheel_radius <= page["Hint1"][1], "the wheel over the hints")

    # art: in the archives, and the coordinates on the file. The wheel's circle stays off the file's portrait and title bar
    chain = chain_of_game()
    art = {}
    wheel_file = re.search(r'local ART = "(.*?)"', source).group(1).replace("\\\\", "\\") + ".blp"
    for path in (wheel_file, "Interface\\Spellbook\\UI-GlyphFrame-Glow.blp", "Interface\\Spellbook\\UI-GlyphFrame-Locked.blp",
                 "Interface\\ItemSocketingFrame\\UI-ItemSockets.blp", "Interface\\CharacterFrame\\TempPortraitAlphaMask.blp"):
        try:
            art[path] = Image.open(BytesIO(chain.read(path))).convert("RGBA")
            counts["art"] = counts.get("art", 0) + 1
        except Exception as error:  # noqa: BLE001
            check(False, "no art %s: %s" % (path, error))
    # the coordinates are Blizzard_GlyphUI's, for 3.3.5's file of 512 by 512: a later file at the path read drew the wrong pictures and every other check passed
    check(wheel_file in art and art[wheel_file].size == (512, 512), "the wheel's file is not 3.3.5's 512 by 512: %s %s" % (wheel_file, art[wheel_file].size if wheel_file in art else None))
    for coord in re.findall(r"\{ ([\d.]+), ([\d.]+), ([\d.]+), ([\d.]+) \}", source[source.index("local SLOT_ORB"):source.index("local function SetSocketArt")]):
        values = [float(v) for v in coord]
        counts["coords"] = counts.get("coords", 0) + 1
        check(all(0 <= v <= 1 for v in values) and values[0] < values[1] and values[2] < values[3], "art coordinates off the file: %s" % (coord,))
    check((178 - 155) ** 2 + (236 - 155) ** 2 >= 0 and 236 - 155 >= 36, "the wheel's circle reads the file's title bar")
    check(((178 - 70) ** 2 + (236 - 66) ** 2) ** 0.5 >= 155, "the wheel's circle reads the file's portrait")
    classes = {"Warrior", "Paladin", "Hunter", "Rogue", "Priest", "DeathKnight", "Shaman", "Mage", "Warlock", "Druid"}
    for name in classes:
        for kind in ("Major", "Minor"):
            path = "Interface\\Icons\\INV_Glyph_%s%s.blp" % (kind, name)
            counts["icons"] = counts.get("icons", 0) + 1
            try:
                check(len(chain.read(path)) > 0, "empty icon " + path)
            except Exception as error:  # noqa: BLE001
                check(False, "no icon %s: %s" % (path, error))

    # every glyph's words
    fonts = Fonts(chain)
    spells = Dbc.load(os.path.join(paths.SERVER, "dbc", "Spell.dbc"))
    spell_row = {spells.u32(i, 0): i for i in range(spells.count)}
    glyphs = []
    for line in open(CATALOG, encoding="utf-8"):
        match = re.match(r'\s*\{ (\d+), (\d+), (\d+), (\d+), (\d+), (\d+), "(.*)" \}', line)
        if match:
            glyphs.append(match.groups())
    most = {"card": 0, "row": 0}
    for class_id, kind, level, item, spell, glyph_spell, name in glyphs:
        check(int(glyph_spell) in spell_row, "%s: no spell %s" % (name, glyph_spell))
        text = normalize(spells.str(spell_row[int(glyph_spell)], COL_DESCRIPTION))
        for what, inner in (("card", card), ("row", row)):
            fit(fonts, inner["Name"], name, what + " name")
            most[what] = max(most[what], fit(fonts, inner["Text"], text, what + " text"))
            counts["words"] += 2
        kind_text = ("Major Glyph" if kind == "1" else "Minor Glyph") + " - Level " + level
        fit(fonts, row["Kind"], kind_text, "row kind")
        counts["words"] += 1
    fixed = [
        (page["GroupLabel"], "Secondary Glyphs", "group"), (page["MajorTitle"], "Major Glyphs", "title"), (page["MinorTitle"], "Minor Glyphs", "title"),
        (page["Hint1"], "Click a glyph in your bags or below, then a glowing socket. It uses that glyph.", "hint"),
        (page["Hint2"], "Shift + Right Click a socket to remove its glyph. Removing is free.", "hint"),
        (page["Count"], "64 / 64", "count"), (page["Empty"], "No glyphs match.", "empty"),
        (row["Status"], "In bags: 200 (uses 1)", "status"), (row["Status"], "Death Knight", "status"), (row["Status"], "Not in bags", "status"), (row["Status"], "Inscribed", "status"),
        (card["Name"], "Empty", "card"), (card["Name"], "Locked", "card"),
        (card["Text"], "Select a glyph spell then click here to inscribe the selected glyph.", "card"), (card["Text"], "This feature becomes available at level 80.", "card"),
    ]
    for rect, text, what in fixed:
        fit(fonts, rect, text, what)
        counts["words"] += 1

    print("rects %d, pairs %d, art files %d, coordinates %d, icons %d, words %d over %d glyphs; most lines: card %d, row %d" % (
        counts["rects"], counts["pairs"], counts.get("art", 0), counts.get("coords", 0), counts.get("icons", 0), counts["words"], len(glyphs), most["card"], most["row"]))
    for fail in fails[:40]:
        print("FAIL", fail)
    print("%d failures" % len(fails))

    if "--preview" in sys.argv:
        preview(sys.argv[sys.argv.index("--preview") + 1], page, card, row, placed, kinds, (scale, wheel_x, wheel_y), art, fonts, glyphs, spells, spell_row, wheel_file)

    return 1 if fails else 0


def preview(path, page, card, row, placed, kinds, wheel, art, fonts, glyphs, spells, spell_row, wheel_file):
    """For a designer's eye only: never evidence. The screen a 1920 by 1080 player sees: 1.18 pixels a unit."""
    k = 1.18
    scale, wheel_x, wheel_y = wheel
    canvas = Image.new("RGBA", (int(PAGE_W * k), int(PAGE_H * k)), (20, 17, 14, 255))
    frame = art[wheel_file]

    def sprite(box, size, center, tint=None, alpha=1.0):
        piece = frame.crop(box).resize((int(size * k), int(size * k)), Image.LANCZOS)
        if tint:
            piece = Image.merge("RGBA", [c.point(lambda v, t=t: int(v * t)) for c, t in zip(piece.split()[:3], tint)] + [piece.split()[3]])
        if alpha < 1:
            r, g, b, a = piece.split()
            piece = Image.merge("RGBA", (r, g, b, a.point(lambda v: int(v * alpha))))
        canvas.alpha_composite(piece, (int(center[0] * k - piece.width / 2), int(center[1] * k - piece.height / 2)))

    def tex(u0, u1, v0, v1):
        return (int(u0 * 512), int(v0 * 512), int(u1 * 512), int(v1 * 512))

    size = int(310 * scale * k)
    disc = frame.crop((178 - 155, 236 - 155, 178 + 155, 236 + 155)).resize((size, size), Image.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size, size), fill=255)
    disc.putalpha(mask)
    canvas.alpha_composite(disc, (int(wheel_x * k - size / 2), int(wheel_y * k - size / 2)))
    orbs = {1: (0, 0.12890625), 2: (0.130859375, 0.259765625), 3: (0.392578125, 0.521484375), 4: (0.5234375, 0.65234375), 5: (0.26171875, 0.390625), 6: (0.654296875, 0.783203125)}

    def socket(center, index, s, state):
        major = kinds[index] == 1
        setting = tex(0.740234375, 0.953125, 0.484375, 0.697265625) if major else tex(0.765625, 0.927734375, 0.15625, 0.31640625)
        if state == "locked":
            locked = art["Interface\\Spellbook\\UI-GlyphFrame-Locked.blp"].crop((13, 13, 115, 115)).resize((int((108 if major else 86) * s * k),) * 2, Image.LANCZOS)
            canvas.alpha_composite(locked, (int(center[0] * k - locked.width / 2), int(center[1] * k - locked.height / 2)))
            return
        sprite(setting, (108 if major else 86) * s, center, alpha=0.8)
        orb = tex(orbs[index + 1][0], orbs[index + 1][1], 0.87109375, 1) if state == "full" else tex(0.78125, 0.91015625, 0.69921875, 0.828125)
        sprite(orb, (70 if major else 64) * s, center)
        sprite(tex(0.767578125, 0.92578125, 0.32421875, 0.482421875) if major else tex(0.787109375, 0.908203125, 0.033203125, 0.154296875), (82 if major else 62) * s, center)

    for index, placement in enumerate(placed):
        socket(placement[:2], index, scale, "full" if index in (0, 1) else "empty" if index in (2, 3) else "locked")

    draw = ImageDraw.Draw(canvas)

    def text(rect, words, base=(0, 0), color=(255, 255, 255), right=False, center=False):
        font, height = fonts.get(rect[4])
        big = ImageFont.truetype(font.path, int(height * k)) if isinstance(font.path, str) else font.font_variant(size=int(height * k))
        y = (base[1] + rect[1]) * k
        for line in wrap(font, words, rect[2]):
            width = big.getlength(line)
            x = (base[0] + rect[0]) * k
            if right:
                x += rect[2] * k - width
            elif center:
                x += (rect[2] * k - width) / 2
            draw.text((x, y), line, font=big, fill=color)
            y += height * k * LINE_FACTOR

    gold = (255, 209, 0)
    text(page["GroupLabel"], "Primary Glyphs", color=gold, center=True)
    text(page["Hint1"], "Click a glyph in your bags or below, then a glowing socket. It uses that glyph.", color=(184, 184, 184), center=True)
    text(page["Hint2"], "Shift + Right Click a socket to remove its glyph. Removing is free.", color=(184, 184, 184), center=True)
    text(page["MajorTitle"], "Major Glyphs", color=gold)
    text(page["MinorTitle"], "Minor Glyphs", color=gold)
    warrior = [g for g in glyphs if g[0] == "1"]
    samples = {1: warrior[0], 2: [g for g in warrior if g[1] == "2"][0]}
    for i in range(1, 7):
        r = page["Card%d" % i]
        draw.rectangle((r[0] * k, r[1] * k, (r[0] + r[2]) * k, (r[1] + r[3]) * k), fill=(30, 27, 24))
        state = "full" if i in (1, 2) else "empty" if i in (3, 4) else "locked"
        socket(((r[0] + 34) * 1.0, (r[1] + 33) * 1.0), i - 1, 0.55, state)
        if state == "full":
            g = samples[i]
            text(card["Name"], g[6], (r[0], r[1]), gold)
            text(card["Text"], normalize(spells.str(spell_row[int(g[5])], COL_DESCRIPTION)), (r[0], r[1]))
        elif state == "empty":
            text(card["Name"], "Empty", (r[0], r[1]))
            text(card["Text"], "Select a glyph spell then click here to inscribe the selected glyph.", (r[0], r[1]))
        else:
            text(card["Name"], "Locked", (r[0], r[1]), (128, 128, 128))
            text(card["Text"], "This feature becomes available at level 70.", (r[0], r[1]))
    for name, words in (("Search", "Search"), ("Class", "Warrior"), ("Filter", "Filter")):
        r = page[name]
        draw.rectangle((r[0] * k, r[1] * k, (r[0] + r[2]) * k, (r[1] + r[3]) * k), outline=(90, 90, 90))
        draw.text(((r[0] + 8) * k, (r[1] + 7) * k), words, fill=(200, 200, 200))
    text(page["Count"], "%d / %d" % (len(warrior), len(warrior)), color=gold, right=True)
    list_rect = page["List"]
    for n, g in enumerate(warrior[:10]):
        y = list_rect[1] + n * row["Height"][3]
        base = (list_rect[0], y)
        if n % 2 == 1:
            draw.rectangle((base[0] * k, y * k, (base[0] + row["Height"][2]) * k, (y + row["Height"][3]) * k), fill=(26, 23, 20))
        icon = row["Icon"]
        draw.ellipse(((base[0] + icon[0]) * k, (y + icon[1]) * k, (base[0] + icon[0] + icon[2]) * k, (y + icon[1] + icon[3]) * k), fill=(150, 90, 40), outline=(180, 160, 120))
        text(row["Name"], g[6], base, gold)
        text(row["Text"], normalize(spells.str(spell_row[int(g[5])], COL_DESCRIPTION)), base, (204, 204, 204))
        text(row["Kind"], ("Major Glyph" if g[1] == "1" else "Minor Glyph") + " - Level " + g[2], base, right=True)
        text(row["Status"], "Not in bags" if n % 3 else "In bags: 2 (uses 1)", base, (128, 128, 128) if n % 3 else (255, 255, 255), right=True)
    canvas.convert("RGB").save(path)
    print("preview", path)


if __name__ == "__main__":
    sys.exit(main())
