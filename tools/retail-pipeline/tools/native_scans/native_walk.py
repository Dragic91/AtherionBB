"""Generates a Lua walk that calls each read-only documented native among the ranks and checks what it returns against the
documentation: count, types, nilable, fields of returned structures. usage: walkgen.py LO HI out.lua"""
import os, re, sys
ROOT = os.path.abspath(__file__)
while not os.path.isdir(os.path.join(ROOT, "retail", "wow-ui-source")):
    ROOT = os.path.dirname(ROOT)
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
DOC = ROOT + "/retail/wow-ui-source/Interface/AddOns/Blizzard_APIDocumentationGenerated"
LO, HI, OUT = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]


def block(t, start):
    i = t.index("{", start)
    d = 0
    s = False
    for j in range(i, len(t)):
        c = t[j]
        if c == '"' and t[j - 1] != chr(92):
            s = not s
        if s:
            continue
        if c == "{":
            d += 1
        elif c == "}":
            d -= 1
            if d == 0:
                return t[i + 1:j]
    return ""


FIELD = re.compile(r'\{ Name = "(\w+)", Type = "(\w+)"(?:, Mixin = "\w+")?(?:, InnerType = "(\w+)")?, Nilable = (true|false)')
docs = {}
structs = {}
enums = set()
aliases = {}
for name in os.listdir(DOC):
    if not name.endswith(".lua"):
        continue
    t = open(os.path.join(DOC, name), encoding="utf-8", errors="replace").read()
    ns = re.search(r'Namespace = "(\w+)"', t)
    ns = ns.group(1) if ns else ""
    m = re.search(r"\bTables =", t)
    if m:
        body = block(t, m.end())
        for s in re.finditer(r'Name = "(\w+)",\s*Type = "(Structure|Enumeration|CallbackType)"', body):
            if s.group(2) == "Enumeration":
                enums.add(s.group(1))
            elif s.group(2) == "Structure":
                fb = re.search(r"\bFields =", body[s.end():])
                if fb:
                    structs[s.group(1)] = [(a, b, c, d == "true") for a, b, c, d in FIELD.findall(block(body[s.end():], fb.end()))]
    m = re.search(r"\bFunctions =", t)
    if not m:
        continue
    body = block(t, m.end())
    for f in re.finditer(r'Name = "(\w+)",\s*Type = "Function"', body):
        head = f.end()
        nxt = re.search(r'Name = "\w+",\s*Type = "Function"', body[head:])
        seg = body[head:head + nxt.start()] if nxt else body[head:]

        def fields(key):
            m2 = re.search(r"\b%s =" % key, seg)
            return [(a, b, c, d == "true") for a, b, c, d in FIELD.findall(block(seg, m2.end()))] if m2 else []

        docs.setdefault(f.group(1), []).append((ns, fields("Arguments"), fields("Returns")))

NUM = {"number", "luaIndex", "time_t", "uiUnit", "fileID", "size", "BigInteger", "uiFontHeight", "BigUInteger", "SingleColorValue", "WeeklyRewardItemDBID", "TransmogOutfitEntryID"}
STR = {"string", "cstring", "textureAtlas", "ClubId", "ClubStreamId", "kstringClubMessage", "FileAsset", "ModelAsset", "TextureAsset", "textureKit", "NamePlateFilter"}
UNIT = {"UnitToken", "UnitTokenRestrictedForAddOns", "UnitTokenPvPRestrictedForAddOns", "UnitTokenNamePlate", "UnitTokenVariant"}
GOOD = re.compile(r"^(Get|Is|Has|Can|Does|Are|Should|Find|Num|Unit[A-Z])")
BAD = re.compile(r"Set|Select|Clear|Delete|Remove|Reset|Toggle|Send|Request|Load|Logout|Quit|Accept|Decline|Purchase|Refund|Learn|Create|Register|Cast|Use|Equip|Cancel")


def value(arg):
    n, ty, inner, nil = arg
    low = n.lower()
    if nil:
        return None
    if ty in UNIT or low in ("unit", "unittoken"):
        return '"player"'
    if ty == "WOWGUID":
        return 'UnitGUID("player")'
    if ty == "bool":
        return "false"
    if ty == "PlayerLocation":
        return 'PlayerLocation:CreateFromUnit("player")'
    if ty == "ItemLocation":
        return "ItemLocation:CreateFromEquipmentSlot(16)"
    if ty == "SpellIdentifier" or "spell" in low and ty in NUM:
        return "S_SPELL"
    if "item" in low and ty in NUM or ty == "ItemInfo":
        return "S_ITEM"
    if "quest" in low and ty in NUM:
        return "S_QUEST"
    if "map" in low and ty in NUM:
        return "S_MAP"
    if "faction" in low and ty in NUM:
        return "72"
    if "currency" in low and ty in NUM:
        return "S_CURRENCY"
    if "achievement" in low and ty in NUM:
        return "6"
    if ty in NUM:
        return "1"
    if ty in enums:
        return "0"
    if ty in STR:
        return '"player"' if "unit" in low else '"Elwynn"'
    return None


structs_used = set()


def lua_type(ty):
    if ty in NUM or ty in enums or ty == "SpellIdentifier":
        return "number"
    if ty == "bool":
        return "boolean"
    if ty in STR or ty == "WOWGUID" or ty in UNIT:
        return "string"
    if ty == "table" or ty in structs:
        return "table"
    return ""


rows = []
names = []
if LO == 0:
    names = sorted(n for n, ds in docs.items() if any(d[0] == "" for d in ds))
else:
    for line in open(REPO + "/docs/verification/NATIVE_RANKS.tsv", encoding="utf-8"):
        c = line.rstrip("\n").split("\t")
        if c[0].isdigit() and LO <= int(c[0]) <= HI:
            names.append(c[2])
for name in names:
    if not GOOD.match(name) or BAD.search(name):
        continue
    for ns, args, rets in docs.get(name, []):
        if LO == 0 and ns:
            continue
        vals = []
        ok = True
        for a in args:
            v = value(a)
            if v is None and not a[3]:
                ok = False
                break
            if v is not None:
                vals.append(v)
            elif a[3]:
                break
        if not ok:
            rows.append(f'SKIP[#SKIP+1]="{ns}.{name}"')
            continue
        fn = f"{ns}.{name}" if ns else name
        rs = "{" + ",".join('{"%s","%s",%s,"%s"}' % (r[0], lua_type(r[1]), "true" if r[3] else "false", r[1] if r[1] in structs else "") for r in rets) + "}"
        for r in rets:
            if r[1] in structs:
                structs_used.add(r[1])
        rows.append(f'T("{fn}", {rs}, function() return {fn}({", ".join(vals)}) end)')

with open(OUT, "w", encoding="utf-8", newline="\n") as o:
    o.write("""local OUT, SKIP = {}, {}
local S_SPELL, S_ITEM, S_QUEST, S_MAP, S_CURRENCY = 133, 6948, 1, 1429, 390
local STRUCT = {}
""")
    for s in sorted(structs_used):
        o.write('STRUCT["%s"]={%s}\n' % (s, ",".join('{"%s","%s",%s}' % (f[0], lua_type(f[1]), "true" if f[3] else "false") for f in structs[s])))
    o.write("""
local function T(name, rets, fn)
  local parts = {}
  local fnc = loadstring and nil
  local r = { pcall(fn) }
  if not r[1] then
    if tostring(r[2]):find("attempt to call", 1, true) then return end
    OUT[#OUT+1] = "ERR "..name..": "..tostring(r[2]):sub(1,90); return
  end
  for i, d in ipairs(rets) do
    local v = r[i+1]
    if v == nil then
      if not d[3] then parts[#parts+1] = d[1].."=nil" end
    elseif d[2] ~= "" and type(v) ~= d[2] then
      parts[#parts+1] = d[1].."="..type(v).."~"..d[2]
    elseif d[4] ~= "" and type(v) == "table" and STRUCT[d[4]] then
      for _, f in ipairs(STRUCT[d[4]]) do
        local fv = v[f[1]]
        if fv == nil then
          if not f[3] then parts[#parts+1] = d[1].."."..f[1].."=nil" end
        elseif f[2] ~= "" and type(fv) ~= f[2] then
          parts[#parts+1] = d[1].."."..f[1].."="..type(fv).."~"..f[2]
        end
      end
    end
  end
  if #r - 1 > #rets then parts[#parts+1] = "extra="..(#r - 1 - #rets) end
  if #parts > 0 then OUT[#OUT+1] = name..": "..table.concat(parts, " ") end
end
""")
    # one chunk per file limits: wrap so nothing exceeds Lua's local/const limit
    for i in range(0, len(rows), 60):
        o.write("do\n" + "\n".join(rows[i:i + 60]) + "\nend\n")
    o.write('return table.concat(OUT, "\\n").."\\nSKIP "..#SKIP.." "..table.concat(SKIP," ")\n')
print(sum(1 for r in rows if r.startswith("T(")), "called", sum(1 for r in rows if r.startswith("SKIP")), "skipped")
