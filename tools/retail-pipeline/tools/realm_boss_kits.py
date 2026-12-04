"""What a creature of the realm really casts, read offline: the realm's own code and data, never a running server.

  * smart_scripts: its SmartAI rows' cast actions (action 11, 85, 86), its timed lists' too, each with the difficulties the
    row's event flags name.
  * azerothcore-wotlk/src/server/scripts: the AI of its ScriptName, the class's body read for the spells it casts, the
    spell constants resolved from the file and the headers of its folder (enums, constexpr, #define), RAID_MODE and
    DUNGEON_MODE giving each argument's difficulty.
  * creature_template_spell: its action bar, when neither of the above says anything.

  kits = Kits(creature_template, smart_scripts, creature_template_spell)
  kits.spells(entry) -> {spell: set of the realm's difficulty indices it is cast at, empty for all}
"""
import collections
import glob
import os
import re

import paths

SCRIPTS = os.path.join(paths.CORE, "src", "server", "scripts")

CAST_ACTIONS = (11, 85, 86)    # SMART_ACTION_CAST, SELF_CAST, CROSS_CAST

_CONSTANT = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(\d+)\s*(?:,|\n|;|//|/\*|})")
_DEFINE = re.compile(r"^[ \t]*#define\s+([A-Za-z_][A-Za-z0-9_]*)[ \t]+(.+?)[ \t]*(?://.*)?$", re.M)
_MODE = re.compile(r"\b(RAID_MODE|DUNGEON_MODE)\s*(?:<[^>]*>)?\s*\(")
_CLASS = re.compile(r"\b(?:struct|class)\s+([A-Za-z_][A-Za-z0-9_]*)\b[^;{()]*\{")
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_CASTING = re.compile(r"Cast|AddAura|SPELL_|spell", re.I)


def _strip_comments(text):
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


def _body(text, start):
    """The text of the balanced braces opening at or after `start`."""
    open_at = text.find("{", start)
    depth, i, n = 0, open_at, len(text)
    while i < n:
        c = text[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if not depth:
                return text[open_at:i + 1]
        elif c == '"':
            i += 1
            while i < n and text[i] != '"':
                i += 2 if text[i] == "\\" else 1
        i += 1
    return text[open_at:]


class _Folder:
    """The spell constants a script folder knows."""

    def __init__(self, folder):
        self.values = {}
        self.defines = {}
        for path in glob.glob(os.path.join(folder, "*.h")) + glob.glob(os.path.join(folder, "*.cpp")):
            with open(path, encoding="utf-8", errors="replace") as f:
                text = _strip_comments(f.read())
            for m in _CONSTANT.finditer(text):
                name = m.group(1)
                if "SPELL" in name.upper() and int(m.group(2)) >= 100 and not re.match(r"(EVENT|ACTION|DATA|SAY|POINT|TIMER|PHASE|GROUP|MISC|NPC|GO)_", name):
                    self.values.setdefault(name, int(m.group(2)))
            for m in _DEFINE.finditer(text):
                self.defines.setdefault(m.group(1), m.group(2))


def _mode_args(text, open_at):
    """The comma-separated arguments of the call whose parenthesis opens at `open_at`; where it closes."""
    depth, args, start, i = 0, [], open_at + 1, open_at
    while i < len(text):
        c = text[i]
        if c in "(<" and (c == "(" or depth):
            depth += c == "("
        elif c == ")":
            depth -= 1
            if not depth:
                args.append(text[start:i])
                return args, i
        elif c == "," and depth == 1:
            args.append(text[start:i])
            start = i + 1
        i += 1
    return args, i


class Kits:
    def __init__(self, creature_template, smart_scripts, template_spells):
        self.templates = {r["entry"]: r for r in creature_template}
        self.smart = collections.defaultdict(list)
        for r in smart_scripts:
            self.smart[(r["source_type"], r["entryorguid"])].append(r)
        self.bar = collections.defaultdict(list)
        for r in template_spells:
            if r.get("Spell"):
                self.bar[r["CreatureID"]].append(r["Spell"])
        self.files = {}
        self.folders = {}
        self.index = {}          # a script's name -> (path, offset of its class)
        for path in glob.glob(os.path.join(SCRIPTS, "**", "*.cpp"), recursive=True):
            with open(path, encoding="utf-8", errors="replace") as f:
                text = _strip_comments(f.read())
            self.files[path] = text
            for m in _CLASS.finditer(text):
                self.index.setdefault(m.group(1), []).append((path, m.start()))
        self.cache = {}

    def folder(self, path):
        folder = os.path.dirname(path)
        if folder not in self.folders:
            self.folders[folder] = _Folder(folder)
        return self.folders[folder]

    def _resolve(self, name, folder, depth=0):
        """A constant's values: [(spell, mode)], mode the realm's difficulty index or None."""
        if name in folder.values:
            return [(folder.values[name], None)]
        if name in folder.defines and depth < 4:
            return self._expression(folder.defines[name], folder, depth + 1)
        return []

    def _expression(self, text, folder, depth=0):
        out = []
        consumed = []
        for m in _MODE.finditer(text):
            args, end = _mode_args(text, text.index("(", m.end() - 1))
            consumed.append((m.start(), end))
            if m.group(1) == "RAID_MODE" and len(args) == 4:
                # RAID_MODE(10, 25, 10 heroic, 25 heroic)
                modes = [0, 1, 2, 3]
            elif m.group(1) == "RAID_MODE":
                modes = [0, 1]
            else:
                modes = [0, 1]
            for mode, arg in zip(modes, args):
                for name in _NAME.findall(arg):
                    for spell, _ in self._resolve(name, folder, depth):
                        out.append((spell, mode))
                for digits in re.findall(r"\b\d{3,}\b", arg):
                    out.append((int(digits), mode))
        rest = text
        for start, end in reversed(consumed):
            rest = rest[:start] + " " + rest[end + 1:]
        for name in _NAME.findall(rest):
            out += self._resolve(name, folder, depth)
        return out

    def _script(self, script):
        """The spells of a script's AI: {spell: modes}."""
        found = collections.defaultdict(set)
        places = list(self.index.get(script + "AI") or self.index.get(script) or [])
        seen = set()
        while places:
            path, offset = places.pop()
            if (path, offset) in seen:
                continue
            seen.add((path, offset))
            text = self.files[path]
            folder = self.folder(path)
            body = _body(text, offset)
            # the AI it derives from, where that is the script's own (boss_fjolaAI : public boss_twin_valkyrAI)
            head = text[offset:text.find("{", offset)]
            for base in re.findall(r"public\s+([A-Za-z_][A-Za-z0-9_]*)", head):
                if base not in ("BossAI", "ScriptedAI", "CreatureAI", "CreatureScript", "NullCreatureAI", "SmartAI"):
                    places += self.index.get(base, [])
            # the nested AI of a CreatureScript class
            if not (script + "AI") in self.index and "CreatureScript" in head:
                pass
            for line in body.split("\n"):
                if not _CASTING.search(line):
                    continue
                for spell, mode in self._expression(line, folder):
                    found[spell].add(mode)
        return found

    def spells(self, entry):
        if entry in self.cache:
            return self.cache[entry]
        kit = collections.defaultdict(set)
        template = self.templates.get(entry)
        if template:
            rows = list(self.smart.get((0, entry), ()))
            # its timed action lists (entry * 100 + n)
            for n in range(0, 32):
                rows += self.smart.get((9, entry * 100 + n), ())
            for row in rows:
                if row["action_type"] in CAST_ACTIONS and row["action_param1"]:
                    flags = row["event_flags"] or 0
                    modes = {i for i in range(4) if flags & (2 << i)}
                    kit[row["action_param1"]] |= modes or {None}
            script = template.get("ScriptName") or ""
            if script:
                for spell, modes in self._script(script).items():
                    kit[spell] |= modes
        if not kit:
            for spell in self.bar.get(entry, ()):
                kit[spell].add(None)
        out = {spell: ({m for m in modes if m is not None} if None not in modes else set()) for spell, modes in kit.items()}
        self.cache[entry] = out
        return out
