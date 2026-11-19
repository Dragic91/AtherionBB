#!/usr/bin/env python3
"""Atherion wording for the Ascension brand text the client draws from its own DBC tables (client 0.4.3).

Loading-screen tips, start-up messages and the window title, achievements and their criteria/categories, the realm
chat channel, spell names and tooltips, item texts (ItemAddon), quest-log categories, currencies, challenges,
tutorials, the realm-list categories and other client tables are read by the client's C++ code (and partly by the
server), so the Lua route of atherion_strings.py cannot reach them. This module rewrites text fields of those tables:
every original string stays in the string block, the reworded strings are appended and only the changed fields are
repointed. Row count, field count, record size, IDs and every non-text field stay byte-identical, with one
exception: HIDDEN_TUTORIALS (0.4.12) clears the Live realm column of Path to Atherion pages that are untrue on Atherion.

What is renamed (same rule as the server rows, docs/systems/ATHERION-ingame-names.md): only "Ascension" where it names
the server (BRAND phrases below: the Book/Mark/Rune/Path to Ascension families, "on Ascension", "Ascension Buff/Aura/
Season/Realms/...", the Ascension shop, ascension.gg links). Every other "Ascension" stays: stock and custom lore
(Seal/Halls of Ascension, Ascension of Ragnaros, Spiritual/Dark/Lich/Holy/Accelerated Ascension, ...), file paths,
texture/model names and internal keys (never text, see is_text).

CLAUDE.md 3.3: client and server use the same DBC set. The rewritten tables go into patch-ZYBB (build_stage.py
step 10) and into the server DataDir (server/scripts/30-extract-data.sh after every extraction). The source is always
the pristine extraction (run/client-dbc, client_dbc.py --original), so applying twice gives identical bytes.
No client text is stored in git.
  atherion_dbc.py preview SRC_DIR OUT.txt    every changed field (old/new) and every Ascension text left as it is
  atherion_dbc.py apply SRC_DIR OUT_DIR      write the reworded tables to OUT_DIR
Python 3, standard library only."""
import os, re, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import atherion_strings as _as  # noqa: E402

SRC_DEFAULT = '/home/bronzebeard/bb-runtime/run/client-dbc'
HEADER = struct.Struct('<4s4I')

# table -> (text slots or None = detect, mode, rows with ID <= this are stock: kept). mode: 'brand' = BRAND phrases
# only; 'word' = also a field that is exactly "Ascension" (category/realm/channel names); 'all' = every Ascension
# (start-up messages, where it can only mean the program)
# Slots are 4-byte positions in the record (= field index where every field is 4 bytes). Known layouts are fixed
# (Achievement* as DBCfmt.h, GameTips Text 1, Startup_Strings Message 2, ChatChannels Name 3 + Shortcut 20); the other
# tables are detected: a slot is text when every row holds 0 or the start of a string and it has >= 3 distinct strings.
TABLES = {
    'Achievement': ((4, 21, 43), 'brand', 4999),
    'Achievement_Criteria': ((9,), 'brand', 0),
    'Achievement_Category': (None, 'word', 0),
    'GameTips': ((1,), 'brand', 0),
    'Startup_Strings': ((2,), 'all', 0),
    'ChatChannels': ((3, 20), 'word', 0),
    'Spell': (None, 'brand', 80864),          # 3.3.5a 12340 stock spells end at 80864
    'ItemAddon': (None, 'brand', 0),
    # ItemSet: owned by the transmog port (0.4.15, work/transmog tools): its ItemSet.dbc already carries the 'Vestments of Atherion' reword
    'Creature': (None, 'brand', 0),
    'QuestSort': (None, 'brand', 0),
    'CurrencyCategory': (None, 'word', 0),
    'SkillLine': (None, 'brand', 0),
    'SkillLineCategory': (None, 'word', 0),
    'TokenTypes': (None, 'brand', 0),
    'Challenge': (None, 'word', 0),
    'Cfg_Categories': (None, 'brand', 0),
    'GMSurveyQuestions': (None, 'brand', 0),
    'Tutorial': (None, 'brand', 0),
    'TutorialKeywords': (None, 'brand', 0),
    'TutorialObjectives': (None, 'brand', 0),
    'VanityCollection': (None, 'brand', 0),
    'CharacterAdvancement': (None, 'brand', 0),
}

_ATH = lambda m: m.group(0).replace('Ascension', 'Atherion').replace('ascension', 'atherion').replace('ASCENSION', 'ATHERION')
BRAND = [re.compile(p) for p in (
    r"\b(?:Beginner's |Scribe's |Ruthless |Challenger's |Nightmarish |Verdant |Drafted |Wild |Harlequin's |Warcraft Reborn "
    r"|Bloodforged |Reborn |Destined |Unleashed (?:Elemental )?|Necrotic |Bloody |Barbaric |Classic )?Books? [Oo]f Ascension\b",
    r"\b(?:Marks?|Runes?|Path to|Tokens?) of Ascension\b",
    r"\bPath to Ascension\b",
    r"\bAscension (?:Buff|Aura|Raid|Custom|Int/Agi|Warrior|Patch|Lamborghini|15%|Skill Cards|Season|Seasonal|Dungeons|"
    r"Account|Realms?|Evolved|Manastorm|Vanity|Music Box|Survival Guide|Appearance|Exclusives?|Reborn|Customer Service|"
    r"Character Advancement|Shop|Store|Webstore|Launcher|Team|Staff|Website|Discord|Bosses|Spoils|Tabard|Battleplate|"
    r"Flames|Vestments|Cache|Pouch|Companion|Mount|Pet|Transmog|Exclusive)\b",
    r"\b(?:Learn|Flying|Supported) Ascension\b",
    r"\bCustom Ascension Bonus\b",
    r"\bAscension's\b",
    r"\bAscension: ",
    r"\b(?:[Oo]n|[Tt]o|[Ii]n|[Aa]t|[Ff]or|[Oo]f|[Ff]rom|[Ww]ith) Ascension(?=[\s.,!?:;)'\"]|$)",
    r"\b[Ee]xclusive to Ascension\b",
    r"\bofficial Ascension\b",
    r"\bAscension (?:Battleplate|Flames|Vestments) of\b",
    r"\b(?:Battleplate|Flames|Vestments) of Ascension\b",
    r"\bthe Ascension shop\b",                              # item/spell tooltips, as the server rows: "the Atherion shop"
    r"\bAscension (?:Main Quest|Arena|features|Representative|products)\b",
    r"\bAscension(?= \((?:PvE|PvP|Profession|High-Risk)\))",   # quest-log categories
    r"\brecommend Ascension\b",
    r"\bBook of (?:Talented|Skillful) Ascension\b",          # items 98458/98459 "Book of Talented/Skillful Atherion"
    r"\blive Ascension realms\b",
    r"\bAscension’s\b",
    r"\bAscensions(?= custom)",
)]
# lore and kept names that the "of/on/to Ascension" phrases would otherwise catch (server keeps the same rows)
KEEP = re.compile(r"(?:Unforged |Forged |Bloodforged |Mythic |Heroic )?Seal of Ascension|Garb of Royal Ascension|"
                  r"Vrykul Scroll of Ascension|Leg(?:guards|plates) of Ascension|Halls of Ascension|Stop the Ascension|"
                  r"Holy Ascension|Accelerated Ascension|Mythical Boon: Ascension|Hand of Ascension|"
                  r"(?:Orb|Potion|Aura|Souls?|Heart) of Ascension|Val.kyr Ascension Signet|"
                  r"Mantle of (?:Ceremonial|Twilight) Ascension|Hir.eek.s Ascension|Nascent Ascension|Path of Ascension|"
                  r"Ascension of \w+|Ascension AIO|end of Ascension|"
                  # glossary entries about Ascension's other realms (Area 52, seasonal, CoA): not this realm, left as is
                  r"Area: 52 is Ascension’s main|Ascension’s seasonal realms|is an Ascension realm")
LINKS = [rule for rule in _as.RULES if rule[0].pattern != r'\bAscension\b']

# own full text where the rule output would claim something untrue on Atherion (matched on the original text)
OVERRIDES = [
    (re.compile(r"login screen has synced news from our Twitter", re.I),
     "|cffffd100Tip:|r The Atherion launcher shows the latest news before you log in, so you always know what's new."),
    (re.compile(r"verify that you are accessing the official Ascension website", re.I),
     "|cffffd100Tip:|r Always verify that you are on the official Atherion website before entering your account "
     "information."),
    (re.compile(r"trouble creating a ticket in-game try reaching out to us on discord", re.I),
     "|cffffd100Tip:|r If you are having trouble creating a ticket in-game, contact the Atherion staff through the "
     "Atherion website."),
]
# Path to Atherion pages that are untrue or unreachable on Atherion (0.4.12, docs/systems/CLIENT-UI-AUDIT.md D4). The
# only non-text change of this module: Tutorial.dbc field 88 (realm column "Live") 1 -> 0. The client lists a tutorial
# only when the column of its own realm type (CoA.RealmType "live") is set; mod-path-to-ascension (RealmProfile 5)
# offers a row with Live = 0 only when another column lists it AND its class mask is exactly the nine original classes
# (0x5FF), which none of these rows has, so client and server drop the same rows (same DBC set, CLAUDE.md 3.3). The
# list itself comes from C_Tutorial (Extensions.dll), so the addon's Lua cannot filter it.
TUTORIAL_LIVE_FIELD = 88
HIDDEN_TUTORIALS = {
    104: 'Reach Level 70! (Outlands, level 70): level cap 60, Outland closed',
    207: 'Gear Up for Naxxramas: Naxxramas is not released (its raid pages 127/134/141/148 are already hidden)',
    **{i: 'Manastorm: off on Atherion (Manastorm.Enable = 0); custom-class mask' for i in range(219, 233)},
    **{i: 'Wildcard: requires game mode 0x40 (Wildcard), not available on Atherion'
       for i in (94, 95, 96, 97, 98, 99, 100, 238, 239, 240, 241, 242, 243)},
    **{i: 'Hero class only (class mask 0x200): no Hero class on Atherion' for i in (6, 50, 59, 66, 75)},
    63: 'Worldforged Mystic Enchants: custom classes only (class mask 0xfffffa00)',
    244: 'Deliver LP Items: custom classes only (class mask 0xfffffa00)',
    7: 'End Game Builds: Hero Architect builds (Hero-only window), unlock level 99',
}


_PATH = re.compile(r"[\\/]|\.(?:m2|mdx|blp|wav|mp3|ogg|wmo|tga)\b|^[\w\-]+$", re.I)


_MARKUP = re.compile(r"\{T:[^}]*\}|\|T[^|]*\|t|<[^>]*>")


def is_text(s):
    """player-visible text, not a file path, texture/model name or internal key (single words count only if exact);
    inline textures ({T:...}, |T...|t) and HTML tags of tutorial pages are not paths"""
    bare = _MARKUP.sub(' ', s).strip()
    if s == 'Ascension':
        return True
    if bare != s.strip() and ' ' in bare:
        return True
    return not _PATH.search(s.strip()) or ' ' in s.strip() and not re.search(r'[\\]', s)


def reword(text, mode):
    for rx, new in OVERRIDES:
        if rx.search(text):
            return new
    if mode in ('word', 'all') and text == 'Ascension':
        return 'Atherion'
    if mode == 'all':
        return _as.reword(text)
    keep = {}

    def hold(m):
        tok = '\x00%d\x00' % len(keep)
        keep[tok] = m.group(0)
        return tok
    t = KEEP.sub(hold, text)
    for rx, new in LINKS:
        t = rx.sub(new, t)
    for rx in BRAND:
        t = rx.sub(_ATH, t)
    for tok, old in keep.items():
        t = t.replace(tok, old)
    t = t.replace('the the Atherion website', 'the Atherion website')
    for old, new in _as.POSTFIX:
        t = t.replace(old, new)
    return t.replace('or on our Online Store', 'or in ' + _as.SHOP).replace('Atherions custom', "Atherion's custom")


def read(path):
    b = open(path, 'rb').read()
    magic, rows, fields, rsize, ssize = HEADER.unpack_from(b)
    assert magic == b'WDBC' and HEADER.size + rows * rsize + ssize == len(b) and rsize % 4 == 0, path
    return b, rows, fields, rsize, ssize


def text_slots(b, rows, rsize, ssize):
    s0 = HEADER.size + rows * rsize
    block = b[s0:]
    starts = bytearray(ssize + 1)
    starts[0] = 1
    for i in range(ssize - 1):
        if block[i] == 0:
            starts[i + 1] = 1
    out = []
    for slot in range(rsize // 4):
        seen = set()
        ok = True
        for r in range(rows):
            v = struct.unpack_from('<I', b, HEADER.size + r * rsize + slot * 4)[0]
            if v >= ssize or not starts[v]:
                ok = False
                break
            if v:
                seen.add(v)
        if ok and len(seen) >= min(3, rows):
            out.append(slot)
    return out


def rewrite(path, name):
    """-> (new bytes, [(id, slot, old, new)], [(id, slot, text left as is)])"""
    b, rows, fields, rsize, ssize = read(path)
    slots, mode, stock_max = TABLES[name]
    if slots is None:
        slots = text_slots(b, rows, rsize, ssize)
    s0 = HEADER.size + rows * rsize
    block = bytearray(b[s0:])
    out = bytearray(b[:s0])
    added, changed, kept = {}, [], []

    def text(off):
        assert 0 <= off < ssize and (off == 0 or block[off - 1] == 0), (name, off)
        return bytes(block[off:block.index(0, off)]).decode('utf-8', 'surrogateescape')

    hidden = set()
    for r in range(rows):
        base = HEADER.size + r * rsize
        rid = struct.unpack_from('<I', b, base)[0]
        if name == 'Tutorial' and rid in HIDDEN_TUTORIALS:
            live = struct.unpack_from('<I', b, base + TUTORIAL_LIVE_FIELD * 4)[0]
            classes = struct.unpack_from('<Q', b, base + 16 * 4)[0]
            assert live == 1 and classes != 0x5FF, (rid, live, hex(classes))
            struct.pack_into('<I', out, base + TUTORIAL_LIVE_FIELD * 4, 0)
            changed.append((rid, TUTORIAL_LIVE_FIELD, 'Live 1', 'Live 0 (hidden: %s)' % HIDDEN_TUTORIALS[rid]))
            hidden.add(rid)
        for f in slots:
            off = struct.unpack_from('<I', b, base + f * 4)[0]
            old = text(off)     # offset 0 is text too: ChatChannels.dbc's block starts with "Ascension", not ""
            if not _as.TERM.search(old):
                continue
            if rid <= stock_max or not is_text(old):
                kept.append((rid, f, old))
                continue
            new = reword(old, mode)
            if new == old:
                kept.append((rid, f, old))
                continue
            assert not re.search(r'ascension\.gg|discord\.gg', new, re.I), (name, new)
            enc = new.encode('utf-8', 'surrogateescape')
            if enc not in added:
                added[enc] = len(block)
                block += enc + b'\0'
            struct.pack_into('<I', out, base + f * 4, added[enc])
            changed.append((rid, f, old, new))
    assert name != 'Tutorial' or hidden == set(HIDDEN_TUTORIALS), set(HIDDEN_TUTORIALS) - hidden
    struct.pack_into('<I', out, 16, len(block))
    return bytes(out + block), changed, kept


def tables(src=SRC_DEFAULT):
    """-> {name: (bytes, changes, kept)} for the tables with at least one change (build_stage.py, apply)"""
    out = {}
    for name in TABLES:
        data, changed, kept = rewrite(os.path.join(src, name + '.dbc'), name)
        if changed:
            out[name] = (data, changed, kept)
    return out


def apply(src, dst):
    os.makedirs(dst, exist_ok=True)
    result = tables(src)
    for name, (data, _, _) in result.items():
        tmp = os.path.join(dst, name + '.dbc.tmp')
        open(tmp, 'wb').write(data)
        os.replace(tmp, os.path.join(dst, name + '.dbc'))
    return result


if __name__ == '__main__':
    if len(sys.argv) == 4 and sys.argv[1] == 'preview':
        with open(sys.argv[3], 'w', encoding='utf-8', errors='replace') as fh:
            for name in TABLES:
                _, changed, kept = rewrite(os.path.join(sys.argv[2], name + '.dbc'), name)
                fh.write(f'# {name}: {len(changed)} changed, {len(kept)} kept\n')
                for rid, f, old, new in changed:
                    fh.write(f'## {name} {rid} slot {f}\n- {old}\n+ {new}\n')
                for rid, f, old in kept:
                    fh.write(f'== {name} {rid} slot {f} KEPT: {old}\n')
        print(sys.argv[3])
    elif len(sys.argv) == 4 and sys.argv[1] == 'apply':
        for name, (_, changed, _) in apply(sys.argv[2], sys.argv[3]).items():
            print(f'atherion_dbc: {name}.dbc {len(changed)} fields reworded')
    else:
        sys.exit(__doc__)
