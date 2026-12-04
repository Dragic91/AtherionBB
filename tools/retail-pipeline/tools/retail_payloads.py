"""Every event's payload as retail documents it, against what the client fires: a value of another kind than retail's
(the game's sound name where retail gives a number, a missing value retail never leaves out) is a payload the client
owes retail.

  python tools/retail_payloads.py expected            out/retail_ui/payloads.json  {event: [[name, kind, nilable]]}
  python tools/retail_payloads.py check <seen.txt>    the client's record (sweep/payloads.lua: lines
                                                      "event<TAB>index<TAB>kinds seen") against retail's;
                                                      out/retail_ui/payloads.md

Kinds: number (numbers, enums, luaIndex), string (strings, GUIDs, unit tokens, file paths given as names), boolean,
table (structures, tables), any (a value retail types loosely). A value retail marks nilable may be nil.
"""
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import OUT  # noqa: E402

DOCS = os.path.join(__import__("paths").WORKSPACE, "retail", "wow-ui-source", "Interface", "AddOns", "Blizzard_APIDocumentationGenerated")
OUT_JSON = os.path.join(OUT, "retail_ui", "payloads.json")
OUT_MD = os.path.join(OUT, "retail_ui", "payloads.md")
NUMBER = {"number", "luaIndex", "BigInteger", "BigUInteger", "time_t", "fileID", "SingleColorValue", "uiUnit",
          "normalizedValue", "UiMapPoint", "size", "textureAtlas"}
STRING = {"string", "cstring", "WOWGUID", "UnitToken", "UnitTokenVariant", "UnitTokenType", "UnitTokenNamePlate", "UnitTokenPvPRestrictedForAddOns", "UnitTokenRestrictedForAddOns", "kstringClubMessage", "kstringLfgListApplicant",
          "kstringLfgListSearch", "ClubId", "ClubStreamId", "ClubInvitationId", "textureKit", "FramePoint",
          "CScriptObject", "SimpleFrame"}
BOOLEAN = {"bool"}
TABLE = {"table"}


def kinds():
    """the documented types' kinds: structures are tables, enumerations numbers"""
    structures, enums = set(), set()
    for path in glob.glob(os.path.join(DOCS, "*.lua")):
        text = open(path, encoding="utf-8", errors="replace").read()
        for m in re.finditer(r'Name = "(\w+)",\s*Type = "(Structure|Enumeration)"', text):
            (structures if m.group(2) == "Structure" else enums).add(m.group(1))
    return structures, enums


def kind_of(t, structures, enums):
    base = t.split(".")[-1]
    if t in STRING:  # before the enumerations: a unit token type is a string though an enumeration names it too
        return "string"
    if t in NUMBER or base in enums or t.startswith("Enum."):
        return "number"
    if t in BOOLEAN:
        return "boolean"
    if t in TABLE or base in structures:
        return "table"
    return "any"


def expected():
    structures, enums = kinds()
    events = {}
    for path in glob.glob(os.path.join(DOCS, "*.lua")):
        text = open(path, encoding="utf-8", errors="replace").read()
        for m in re.finditer(r'LiteralName = "(\w+)",(.*?)\n\t\t\},', text, re.S):
            name, body = m.group(1), m.group(2)
            payload = []
            p = re.search(r"Payload =\s*\{(.*?)\n\t\t\t\}", body, re.S)
            if p:
                for f in re.finditer(r'\{ Name = "(\w+)", Type = "([\w.]+)"(?:, InnerType = "[\w.]+")?, Nilable = (true|false)', p.group(1)):
                    payload.append([f.group(1), kind_of(f.group(2), structures, enums), f.group(3) == "true"])
            events[name] = payload
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(events, f, indent=0, sort_keys=True)
    print("%d events; %s" % (len(events), OUT_JSON))


def check(seen_path):
    events = json.load(open(OUT_JSON, encoding="utf-8"))
    seen = {}
    with open(seen_path, encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) == 3 and parts[1].isdigit():
                seen.setdefault(parts[0], {})[int(parts[1])] = set(parts[2].split(","))
    problems = []
    for event, values in sorted(seen.items()):
        payload = events.get(event)
        if payload is None:
            continue
        for i, (name, kind, nilable) in enumerate(payload, 1):
            got = values.get(i, {"nil"})
            bad = sorted(k for k in got if not (k == kind or kind == "any" or (k == "nil" and nilable)))
            if bad:
                problems.append((event, i, name, kind + (" or nil" if nilable else ""), ",".join(sorted(got))))
        extra = sorted(i for i in values if i > len(payload) and values[i] != {"nil"})
        if extra:
            problems.append((event, extra[0], "(beyond retail's payload)", "-", ",".join(sorted(values[extra[0]]))))
    lines = ["# Event payloads against retail's", "",
             "%d events fired and recorded; %d values of another kind than retail's." % (len(seen), len(problems)), "",
             "| event | value | name | retail | the client fired |", "|---|---|---|---|---|"]
    lines += ["| %s | %d | %s | %s | %s |" % p for p in problems]
    with open(OUT_MD, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print(lines[2])
    print(OUT_MD)


if __name__ == "__main__":
    if sys.argv[1:2] == ["expected"]:
        expected()
    elif sys.argv[1:2] == ["check"] and len(sys.argv) == 3:
        check(sys.argv[2])
    else:
        print(__doc__)
