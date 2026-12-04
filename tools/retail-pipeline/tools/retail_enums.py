"""Retail's Enum table beyond what its API documentation describes, for the glue (and later the game) interface.

  python tools/retail_enums.py <out.lua>

Retail's client exports more enumerations than Blizzard_APIDocumentationGenerated documents (Enum.GameMode,
Enum.StoreError, ...). The client builds Enum from the documentation it loads (client/WoW/Source/Retail/
GlueAddOns.cpp); this file adds, without touching a documented one:
  1. every enumeration of an in-game dump of retail's Enum (Ketho's vscode-wow-api, Annotations/Core/Data/Enum.lua,
     MIT; pinned below, kept at <workspace>/retail/ketho/Enum.lua);
  2. every enumeration the interface code names that neither has (glue-only ones), its values numbered in the order
     the code first names them -- their numbers only need to be distinct, nothing outside the interface reads them.
Each enumeration also gets its Meta table (NumValues, MinValue, MaxValue), as retail's do.
"""
import os
import re
import sys

WORKSPACE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
DUMP = os.path.join(WORKSPACE, "retail", "ketho", "Enum.lua")
DUMP_COMMIT = "f78c49546be9f941d3dd82c562879f03ae147859"  # vscode-wow-api, 2026-05-13
# BlizzardInterfaceResources (Ketho, branch "live", f3b334b33bd1 of 2026-10-22): in-game dumps of retail's native
# LE_* constants and its console variables with their defaults, at <workspace>/retail/ketho/bir.
LUA_ENUM = os.path.join(WORKSPACE, "retail", "ketho", "bir", "LuaEnum.lua")
CVARS = os.path.join(WORKSPACE, "retail", "ketho", "bir", "CVars.lua")
SOURCE = os.path.join(WORKSPACE, "retail", "wow-ui-source", "Interface", "AddOns")
DOCS = os.path.join(SOURCE, "Blizzard_APIDocumentationGenerated")


def documented():
    names = set()
    for f in os.listdir(DOCS):
        if f.endswith(".lua"):
            text = open(os.path.join(DOCS, f), encoding="utf-8", errors="replace").read()
            names |= set(re.findall(r'Name = "(\w+)",\s*Type = "Enumeration"', text))
    return names


def dumped():
    text = open(DUMP, encoding="utf-8").read()
    out = {}
    for name, body in re.findall(r"^Enum\.(\w+) = \{\n(.*?)^\}", text, re.M | re.S):
        values = []
        for key, value in re.findall(r"^\t(\w+) = (-?0x[0-9A-Fa-f]+|-?\d+),", body, re.M):
            values.append((key, int(value, 16) if "0x" in value.lower() else int(value)))
        out[name] = values
    return out


def referenced():
    """Enum.<Name>.<Value> as the interface code names them, in first-use order (files sorted)."""
    out = {}
    for base, _, files in sorted(os.walk(SOURCE)):
        for f in sorted(files):
            if not f.endswith((".lua", ".xml")):
                continue
            text = open(os.path.join(base, f), encoding="utf-8", errors="replace").read()
            for name, value in re.findall(r"\bEnum\.(\w+)\.(\w+)", text):
                if name.endswith("Meta"):
                    continue
                values = out.setdefault(name, [])
                if value not in values:
                    values.append(value)
    return out


def constants():
    """Retail's native LE_* / NUM_LE_* globals, from the live dump (BlizzardInterfaceResources LuaEnum.lua)."""
    text = open(LUA_ENUM, encoding="utf-8").read()
    return re.findall(r"^((?:NUM_)?LE_\w+) = (-?\d+)$", text, re.M)


def cvars():
    """Every retail console variable with its default and category (BlizzardInterfaceResources CVars.lua, its `var`
    table), as "name<TAB>default<TAB>category" lines for the client to register (Retail::RegisterInterfaceApi)."""
    text = open(CVARS, encoding="utf-8").read()
    var = text[text.index("\tvar = {"):text.index("\tcommand = {")]
    lines = []
    for name, default, category in re.findall(r'^\t\t\["(\w+)"\] = \{"((?:[^"\\]|\\.)*)", (\d+),', var, re.M):
        lines.append("%s\t%s\t%s" % (name, default.replace("\\\"", "\"").replace("\\\\", "\\"), category))
    return "\n".join(lines) + "\n", len(lines)


def lua(name, values):
    lines = ["Enum.%s = Enum.%s or {" % (name, name)]
    lines += ["\t%s = %d," % (k, v) for k, v in values]
    lines.append("}")
    if values:
        numbers = [v for _, v in values]
        lines.append("Enum.%sMeta = Enum.%sMeta or { NumValues = %d, MinValue = %d, MaxValue = %d }"
                     % (name, name, len(values), min(numbers), max(numbers)))
    return "\n".join(lines)


def build():
    """The file's text and a one-line summary."""
    docs = documented()
    dump = dumped()
    refs = referenced()
    blocks = []
    from_dump = [n for n in sorted(dump) if n not in docs]
    for name in from_dump:
        values = list(dump[name])
        known = {k for k, _ in values}
        # a value the interface names that the dump lacks (newer than the dump) gets the next number
        extra = [v for v in refs.get(name, []) if v not in known]
        top = max([v for _, v in values], default=-1)
        values += [(v, top + 1 + i) for i, v in enumerate(extra)]
        blocks.append(lua(name, values))
    derived = [n for n in sorted(refs) if n not in docs and n not in dump]
    for name in derived:
        blocks.append(lua(name, [(v, i) for i, v in enumerate(refs[name])]))
    # Constants tables retail exports without documenting them (Constants.AccountStoreConsts, ...): their values are
    # record ids of services this client does not have, numbered from 1 so none reads as unset
    documented_constants = set()
    for f in os.listdir(DOCS):
        if f.endswith(".lua"):
            text = open(os.path.join(DOCS, f), encoding="utf-8", errors="replace").read()
            documented_constants |= set(re.findall(r'Name = "(\w+)",\s*Type = "Constants"', text))
    named = {}
    for base, _, files in sorted(os.walk(SOURCE)):
        for f in sorted(files):
            if f.endswith((".lua", ".xml")):
                text = open(os.path.join(base, f), encoding="utf-8", errors="replace").read()
                for table, key in re.findall(r"\bConstants\.(\w+)\.(\w+)", text):
                    if table not in documented_constants:
                        keys = named.setdefault(table, [])
                        if key not in keys:
                            keys.append(key)
    for table in sorted(named):
        lines = ["Constants.%s = Constants.%s or {" % (table, table)]
        lines += ["\t%s = %d," % (key, i + 1) for i, key in enumerate(named[table])]
        blocks.append("\n".join(lines + ["}"]))
    # the native LE_* globals, where nothing defined them
    pairs = constants()
    blocks.append("\n".join("%s = %s or %s" % (name, name, value) for name, value in pairs))
    header = ("-- Generated by pipeline/tools/retail_enums.py: retail's enumerations its documentation lacks "
              "(vscode-wow-api %s, then derived). Do not edit.\n" % DUMP_COMMIT[:12])
    summary = "documented %d; from the dump %d; derived %d (%s); %d LE_ constants; derived Constants: %s" % (
        len(docs), len(from_dump), len(derived), " ".join(derived), len(pairs), " ".join(sorted(named)))
    return header + "\n\n".join(blocks) + "\n", summary


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 1
    text, summary = build()
    with open(sys.argv[1], "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print(summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
