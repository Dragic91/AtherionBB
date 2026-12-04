-- The shipped interface run with no client: check_headless.py writes the manifest, this loads every addon in the client's order on stand-in frames,
-- fires each frame's OnLoad, then OnShow, then every event a frame registered. Frames know exactly the methods our client's type has (methods.lua). Natives answer what
-- their documentation says is empty. What it catches is what a stand-in cannot excuse: a call of a method a frame's type has not got, of a global nothing defines.
-- Output, one line each:  E<TAB>stage<TAB>chunk<TAB>message
local ROOT = arg[1]
local function out(...) io.stdout:write(table.concat({ ... }, "\t"), "\n") end

local stage = "load"
local chunkName = ""
local function handler(message) return tostring(message) .. "\n" .. debug.traceback("", 2) end
local function report(message)
    message = tostring(message)
    local first = message:match("^[^\n]*") or message
    local where = message:match("\n[^\n]*\n[^\n]*\n%s*([^\n]*)") or ""
    out("E", stage, chunkName, (first:gsub("\t", " ")), (where:gsub("\t", " ")))
end
local function try(f, ...)
    local args = { n = select("#", ...), ... }
    local ok, message = xpcall(function() return f(unpack(args, 1, args.n)) end, handler)
    if not ok then report(message) end
    return ok
end

-- ---------------------------------------------------------------- 3.3.5's Lua aliases, and retail's --------------------------------------------------------------
local G = _G
for alias, f in pairs({ strlen = string.len, strsub = string.sub, strfind = string.find, strmatch = string.match, gmatch = string.gmatch, gsub = string.gsub, strrep = string.rep, strbyte = string.byte, strchar = string.char,
    strlower = string.lower, strupper = string.upper, strrev = string.reverse, format = string.format, tinsert = table.insert, tremove = table.remove, sort = table.sort, getn = table.getn,
    abs = math.abs, ceil = math.ceil, floor = math.floor, max = math.max, min = math.min, mod = math.fmod, sqrt = math.sqrt, sin = math.sin, cos = math.cos, tan = math.tan, deg = math.deg, rad = math.rad, exp = math.exp, log = math.log, random = math.random, fastrandom = math.random, pow = math.pow, ldexp = math.ldexp, frexp = math.frexp, modf = math.modf, atan = math.atan, atan2 = math.atan2, acos = math.acos, asin = math.asin }) do
    G[alias] = f
end
bit = bit or {
    band = function(a, b) local r, p = 0, 1 a, b = a % 4294967296, (b or 0) % 4294967296 while a > 0 and b > 0 do if a % 2 == 1 and b % 2 == 1 then r = r + p end a, b, p = floor(a / 2), floor(b / 2), p * 2 end return r end,
    bor = function(a, b) local r, p = 0, 1 a, b = a % 4294967296, (b or 0) % 4294967296 while a > 0 or b > 0 do if a % 2 == 1 or b % 2 == 1 then r = r + p end a, b, p = floor(a / 2), floor(b / 2), p * 2 end return r end,
    bxor = function(a, b) return (a or 0) end, bnot = function(a) return 4294967295 - (a or 0) end, lshift = function(a, n) return (a or 0) * 2 ^ (n or 0) end, rshift = function(a, n) return floor((a or 0) / 2 ^ (n or 0)) end, arshift = function(a, n) return floor((a or 0) / 2 ^ (n or 0)) end, mod = math.fmod,
}
-- FrameScript_RetailNatives.cpp's extensions of the Lua libraries
math.round = function(x) return floor(x + 0.5) end
math.clamp = function(x, a, b) return max(a, min(b, x)) end
math.saturate = function(x) return max(0, min(1, x)) end
math.lerp = function(a, b, t) return a + (b - a) * t end
math.normalize = function(x, a, b) if a == b then return 0 end return (x - a) / (b - a) end
math.wrap = function(x, a, b) return x end
math.truncate = function(x) return x >= 0 and floor(x) or ceil(x) end
table.create = function() return {} end
string.trim = function(s) return (s:gsub("^%s*(.-)%s*$", "%1")) end
string.split = function(sep, s) local r = {} for part in tostring(s):gmatch("[^" .. sep .. "]+") do r[#r + 1] = part end return unpack(r) end
string.join = function(sep, ...) return table.concat({ ... }, sep) end
string.concat = function(...) return table.concat({ ... }) end
strlenutf8 = string.len
strcmputf8i = function(a, b) return 0 end
-- what a native hands back that is an object of its own (a curve, a duration, a formatter): answers anything
local Any
local anyFunction = function() return Any end
Any = setmetatable({}, { __index = function() return anyFunction end, __call = anyFunction })
function strtrim(s, chars) if type(s) ~= "string" then error("bad argument #1 to 'strtrim' (string expected)", 2) end return (s:gsub("^%s*(.-)%s*$", "%1")) end
function strsplit(sep, s, pieces) local r = {} for part in tostring(s):gmatch("[^" .. sep .. "]+") do r[#r + 1] = part end return unpack(r) end
function strjoin(sep, ...) return table.concat({ ... }, sep) end
function strconcat(...) return table.concat({ ... }) end
function wipe(t) for k in pairs(t) do t[k] = nil end return t end
table.wipe = wipe
function tContains(t, v) for _, x in pairs(t) do if x == v then return true end end return false end
table.removevalue = table.removevalue or function(t, v) for i, x in ipairs(t) do if x == v then return table.remove(t, i) end end end
table.count = table.count or function(t) local n = 0 for _ in pairs(t) do n = n + 1 end return n end
function debugstack() return "" end
function debuglocals() return "" end
function debugprofilestop() return 0 end
function GetTime() return 1000 end
function GetFramerate() return 60 end
function time() return 1000000 end
function date() return "" end
function issecure() return true end
function issecurevariable() return true, nil end
function issecretvalue() return false end
function canaccessvalue() return true end
function canaccesstable() return true end
function securecall(f, ...) if type(f) == "string" then f = G[f] end if f then return f(...) end end
securecallfunction = securecall
function secureexecuterange(t, f, ...) for k, v in pairs(t) do f(k, v, ...) end end
function forceinsecure() end
function hooksecurefunc(a, b, c)
    if type(a) == "table" then if not a[b] and type(a) ~= "table" then error("hooksecurefunc: no such", 2) end else if not G[a] then return end end
end
local errorHandler = function(m) error(m, 0) end
function geterrorhandler() return function(m) report(m) end end
function seterrorhandler() end
function getprinthandler() return print end
function setprinthandler() end
function print() end
function Mixin(object, ...) for i = 1, select("#", ...) do local m = select(i, ...) if m == nil then error("Mixin: a nil mixin", 2) end for k, v in pairs(m) do object[k] = v end end return object end
function CreateFromMixins(...) return Mixin({}, ...) end
function CreateAndInitFromMixin(m, ...) local o = CreateFromMixins(m) o:Init(...) return o end
function GetLocale() return "enUS" end
function GetCurrentEnvironment() return G end
function SwapToGlobalEnvironment() end
function GetGlobalEnvironment() return G end
function StoreSecureReference() end
function AddSourceLocationExclude() end
function CreateSecureDelegate(f) return f end
function GetCallstackHeight() return 1 end
function GetErrorCallstackHeight() return 1 end
function loadstring_untainted(...) return loadstring(...) end
function scrub(...) return ... end
function IsOnGlueScreen() return false end
function nop() end
function InCombatLockdown() return false end
function UnitName() return "Test", nil end
function UnitGUID() return "Player-1-0000" end
function UnitClass() return "Warrior", "WARRIOR", 1 end
function UnitRace() return "Human", "Human", 1 end
function UnitFactionGroup() return "Alliance", "Alliance" end
function UnitExists() return true end
function UnitLevel() return 80 end
function GetBuildInfo() return "12.1.5", "70575", "", 120105, "", 120105 end
function GetScreenWidth() return 1920 end
function GetScreenHeight() return 1080 end
function GetAddOnEnableState() return 2 end

-- ---------------------------------------------------------------- frames ---------------------------------------------------------------------------------------------------
local METHODS = dofile(ROOT .. "/methods.lua")  -- [type] = { names of methods our client gives that type }
local TYPE_OF_TAG = dofile(ROOT .. "/tags.lua")  -- an XML element to the widget type it makes
local META = {}
local allFrames = {}
local templates = {}
local intrinsic = {}

local NUMERIC = { GetWidth = 1, GetHeight = 1, GetLeft = 1, GetRight = 1, GetTop = 1, GetBottom = 1, GetScale = 1, GetEffectiveScale = 1, GetAlpha = 1, GetEffectiveAlpha = 1, GetFrameLevel = 1, GetID = 1, GetValue = 1, GetNumPoints = 1, GetNumRegions = 1, GetNumChildren = 1, GetStringWidth = 1, GetStringHeight = 1,
    GetLineHeight = 1, GetVerticalScroll = 1, GetHorizontalScroll = 1, GetVerticalScrollRange = 1, GetHorizontalScrollRange = 1, GetDuration = 1, GetProgress = 1, GetElapsed = 1, GetSmoothProgress = 1, GetNumLetters = 1, GetUnboundedStringWidth = 1, GetWrappedWidth = 1, GetFontObject = 0, GetCenter = 2, GetSize = 2, GetMinMaxValues = 2 }
local function stub(name)
    local field = name:match("^Set(.+)$")
    if field then return function(self, v) rawset(self, "\0" .. field, v) end end
    local read = name:match("^Get(.+)$")
    if read then
        local count = NUMERIC[name]
        if count == 2 then return function(self) return 0, 0 end end
        if count == 1 then return function(self) local v = rawget(self, "\0" .. read) return v == nil and 1 or v end end
        return function(self) return rawget(self, "\0" .. read) end
    end
    if name:match("^Is") or name:match("^Has") or name:match("^Can") then return function(self) return false end end
    return function() end
end

local IMPL = {}
local function newObject(kind, name, parent)
    local o = { ["\0kind"] = kind, ["\0name"] = name, ["\0parent"] = parent, ["\0scripts"] = {}, ["\0attr"] = {}, ["\0children"] = {}, ["\0regions"] = {}, ["\0events"] = {}, ["\0shown"] = true }
    setmetatable(o, META[kind] or META.unknownKind)
    if name and name ~= "" then G[name] = o end
    if parent then local list = parent["\0children"] if list then list[#list + 1] = o end end
    allFrames[#allFrames + 1] = o
    return o
end
function IMPL:GetName() return self["\0name"] end
function IMPL:GetDebugName() return self["\0name"] or "?" end
function IMPL:GetParent() return self["\0parent"] end
function IMPL:SetParent(p) self["\0parent"] = p end
function IMPL:GetObjectType() return self["\0kind"] end
function IMPL:IsObjectType() return true end
function IMPL:IsForbidden() return false end
function IMPL:Show() self["\0shown"] = true end
function IMPL:Hide() self["\0shown"] = false end
function IMPL:IsShown() return self["\0shown"] end
function IMPL:IsVisible() return self["\0shown"] end
function IMPL:SetShown(v) self["\0shown"] = v and true or false end
function IMPL:SetScript(n, f) self["\0scripts"][n] = f end
function IMPL:GetScript(n) return self["\0scripts"][n] end
function IMPL:HasScript(n) return true end
function IMPL:HookScript(n, f) end
function IMPL:SetAttribute(k, v)
    self["\0attr"][k] = v
    local f = self["\0scripts"]["OnAttributeChanged"]
    if f then f(self, k, v) end
end
function IMPL:GetAttribute(k) return self["\0attr"][k] end
function IMPL:RegisterEvent(e) self["\0events"][e] = true return true end
function IMPL:RegisterUnitEvent(e) self["\0events"][e] = true return true end
function IMPL:UnregisterEvent(e) self["\0events"][e] = nil end
function IMPL:UnregisterAllEvents() self["\0events"] = {} end
function IMPL:IsEventRegistered(e) return self["\0events"][e] ~= nil end
function IMPL:GetChildren() return unpack(self["\0children"]) end
function IMPL:GetRegions() return unpack(self["\0regions"]) end
function IMPL:GetNumChildren() return #self["\0children"] end
function IMPL:GetNumRegions() return #self["\0regions"] end
function IMPL:GetSize() return 100, 100 end
function IMPL:GetPoint() return "CENTER", nil, "CENTER", 0, 0 end
function IMPL:GetRect() return 0, 0, 100, 100 end
function IMPL:GetCenter() return 50, 50 end
function IMPL:GetFont() return "Fonts\\FRIZQT__.TTF", 12, "" end
function IMPL:GetText() return rawget(self, "\0Text") or "" end
function IMPL:GetTextColor() return 1, 1, 1, 1 end
function IMPL:GetVertexColor() return 1, 1, 1, 1 end
function IMPL:GetMinMaxValues() return 0, 1 end
function IMPL:GetTexCoord() return 0, 0, 0, 1, 1, 0, 1, 1 end
local applyNode
local function region(kind, self, name, ...)
    local o = newObject(kind, name, nil)
    o["\0parent"] = self
    local list = self["\0regions"] if list then list[#list + 1] = o end
    return o
end
function IMPL:CreateTexture(name, layer, template) local o = region("Texture", self, name) if template and template ~= "" then for t in tostring(template):gmatch("[^,%s]+") do local n = templates[t:lower()] if n then applyNode(n, o) end end end return o end
function IMPL:CreateMaskTexture(name, layer, template) return region("MaskTexture", self, name) end
function IMPL:CreateLine(name) return region("Line", self, name) end
function IMPL:CreateFontString(name, layer, template) local o = region("FontString", self, name) if template and template ~= "" then for t in tostring(template):gmatch("[^,%s]+") do local n = templates[t:lower()] if n then applyNode(n, o) end end end return o end
function IMPL:CreateAnimationGroup(name, template) return region("AnimationGroup", self, name) end
function IMPL:CreateAnimation(kind, name) return region(kind or "Animation", self, name) end
function IMPL:GetAnimationGroups() return end
function IMPL:GetRegionParent() return self["\0parent"] end

for kind, names in pairs(METHODS) do
    local set = {}
    for _, n in ipairs(names) do set[n] = true end
    META[kind] = {
        __index = function(t, k)
            if set[k] then
                local f = IMPL[k] or stub(k)
                rawset(getmetatable(t), k, f)
                t = nil
                return f
            end
        end,
    }
end
META.Frame = META.Frame or { __index = IMPL }
-- A type the snapshot does not name (an intrinsic made by Lua, a type added since): every type's methods, so that a stand-in's ignorance is not read as a gap
local union = {}
for kind, names in pairs(METHODS) do for _, n in ipairs(names) do union[n] = true end end
META.unknownKind = { __index = function(t, k) if union[k] then local f = IMPL[k] or stub(k) rawset(getmetatable(t), k, f) return f end end }
local function typeOf(tag)
    return TYPE_OF_TAG[tag] or intrinsic[tag] or tag
end

local SKIP_CHILD = { Size = 1, Anchors = 1, KeyValues = 1, Scripts = 1, Layers = 1, Frames = 1, Animations = 1, TexCoords = 1, Color = 1, Gradient = 1, Backdrop = 1, HitRectInsets = 1, Attributes = 1, Shadow = 1, ResizeBounds = 1, FontHeight = 1, PushedTextOffset = 1, Offset = 1, BarColor = 1, TextInsets = 1, HighlightColor = 1, Font = 1 }

local function fullName(name, parent)
    if not name then return nil end
    if name:find("%$") then
        local p = parent and parent["\0name"] or ""
        name = name:gsub("%$[pP]arent", p or "")
    end
    return name
end

local function compile(body, chunk, args)
    local f, err = loadstring("local " .. args .. " = ...; " .. body, chunk)
    if not f then return nil, err end
    return f
end

local HANDLER_ARGS = { OnEvent = "self, event", OnClick = "self, button, down", OnUpdate = "self, elapsed", OnEnter = "self, motion", OnLeave = "self, motion" }
local function keyValue(o, node)
    local v = node.a.value
    local t = node.a.type
    if t == "number" then v = tonumber(v) elseif t == "boolean" then v = v == "true" elseif t == "global" then v = G[v] end
    o[node.a.key] = v
end
local fire

applyNode = function(node, o, isTemplate)
    local a = node.a or {}
    if a.inherits then
        for name in a.inherits:gmatch("[^,%s]+") do
            local t = templates[name:lower()]
            if t then applyNode(t, o, true) end
        end
    end
    if a.mixin then
        for name in a.mixin:gmatch("[^,%s]+") do
            local m = G[name]
            if m == nil then report("mixin " .. name .. " is nil at " .. tostring(node.f)) else Mixin(o, m) end
        end
    end
    if a.secureMixin then
        for name in a.secureMixin:gmatch("[^,%s]+") do
            local m = G[name]
            if m == nil then report("mixin " .. name .. " is nil at " .. tostring(node.f)) else Mixin(o, m) end
        end
    end
    for _, child in ipairs(node.c or {}) do
        local tag = child.t
        if tag == "KeyValues" then
            for _, kv in ipairs(child.c or {}) do keyValue(o, kv) end
        elseif tag == "Layers" then
            for _, layer in ipairs(child.c or {}) do
                for _, r in ipairs(layer.c or {}) do
                    local kind = typeOf(r.t)
                    local made = newObject(kind, fullName(r.a and r.a.name, o), nil)
                    made["\0parent"] = o
                    local list = o["\0regions"] if list then list[#list + 1] = made end
                    if r.a and r.a.parentKey then o[r.a.parentKey] = made end
                    if r.a and r.a.parentArray then o[r.a.parentArray] = o[r.a.parentArray] or {} table.insert(o[r.a.parentArray], made) end
                    applyNode(r, made)
                end
            end
        elseif tag == "Frames" then
            for _, f in ipairs(child.c or {}) do
                if not (f.a and f.a.virtual == "true") then
                    local made = newObject(typeOf(f.t), fullName(f.a and f.a.name, o), o)
                    if f.a and f.a.parentKey then o[f.a.parentKey] = made end
                    if f.a and f.a.parentArray then o[f.a.parentArray] = o[f.a.parentArray] or {} table.insert(o[f.a.parentArray], made) end
                    try(applyNode, f, made)
                    fire(made, "OnLoad")
                end
            end
        elseif tag == "Animations" then
            for _, g in ipairs(child.c or {}) do
                local made = newObject("AnimationGroup", fullName(g.a and g.a.name, o), nil)
                made["\0parent"] = o
                if g.a and g.a.parentKey then o[g.a.parentKey] = made end
                if g.a and g.a.parentArray then o[g.a.parentArray] = o[g.a.parentArray] or {} table.insert(o[g.a.parentArray], made) end
                applyNode(g, made)
                for _, anim in ipairs(g.c or {}) do
                    if anim.t ~= "Scripts" and anim.t ~= "KeyValues" then
                        local am = newObject(typeOf(anim.t), nil, nil)
                        am["\0parent"] = made
                        if anim.a and anim.a.parentKey then made[anim.a.parentKey] = am end
                        if anim.a and anim.a.parentArray then made[anim.a.parentArray] = made[anim.a.parentArray] or {} table.insert(made[anim.a.parentArray], am) end
                        applyNode(anim, am)
                    end
                end
            end
        elseif tag == "Scripts" then
            local scripts = rawget(o, "\0scripts") or {}
            for _, h in ipairs(child.c or {}) do
                local f
                if h.a and h.a["function"] then
                    local name = h.a["function"]
                    f = function(...) local fn = G[name] if not fn then error("handler function=" .. name .. " is nil") end return fn(...) end
                elseif h.a and h.a.method then
                    local name = h.a.method
                    f = function(self, ...) local fn = self[name] if not fn then error("handler method=" .. name .. " is nil on " .. tostring(self["\0kind"])) end return fn(self, ...) end
                elseif h.s then
                    local compiled, err = compile(h.s, tostring(node.f) .. ":" .. h.t, HANDLER_ARGS[h.t] or "self")
                    if compiled then f = compiled end
                end
                if f then
                    local old = scripts[h.t]
                    local how = h.a and h.a.inherit
                    if old and how == "prepend" then
                        local new = f
                        f = function(...) new(...) return old(...) end
                    elseif old and how == "append" then
                        local new = f
                        f = function(...) old(...) return new(...) end
                    end
                    scripts[h.t] = f
                end
            end
        elseif not SKIP_CHILD[tag] and METHODS[TYPE_OF_TAG[tag] or ""] then
            -- a button's NormalTexture, a bar's BarTexture, a button's ButtonText: a region of its own
            local made = newObject(TYPE_OF_TAG[tag], fullName(child.a and child.a.name, o), nil)
            made["\0parent"] = o
            if child.a and child.a.parentKey then o[child.a.parentKey] = made end
            applyNode(child, made)
        end
    end
end

fire = function(o, name, ...)
    local f = o["\0scripts"] and o["\0scripts"][name]
    if f then
        local saved = stage
        try(f, o, ...)
    end
end

function CreateFrame(kind, name, parent, template, id)
    local o = newObject(typeOf(kind or "Frame"), name, parent)
    if template and template ~= "" then
        for t in tostring(template):gmatch("[^,%s]+") do
            local n = templates[t:lower()]
            if n then
                local ok = try(applyNode, n, o, true)
            else
                error("CreateFrame: no template " .. t, 2)
            end
        end
    end
    fire(o, "OnLoad")
    return o
end
CreateFramePool = CreateFramePool

-- ---------------------------------------------------------------- the natives ------------------------------------------------------------------------------------------
local KINDS = dofile(ROOT .. "/natives.lua")  -- { globals = { name = kinds }, namespaces = { C_X = { name = kinds } } }
local function answer(kinds)
    if kinds == "" or kinds == nil then return function() end end
    return function()
        local r = {}
        for i = 1, #kinds do
            local c = kinds:sub(i, i)
            if c == "b" then r[i] = false elseif c == "s" then r[i] = "" elseif c == "t" then r[i] = {} elseif c == "0" then r[i] = 0 elseif c == "a" then r[i] = Any end
        end
        return unpack(r, 1, #kinds)
    end
end
for name, kinds in pairs(KINDS.globals) do
    if rawget(G, name) == nil then G[name] = answer(kinds) end
end
for ns, list in pairs(KINDS.namespaces) do
    local t = rawget(G, ns)
    if type(t) ~= "table" then t = {} end
    G[ns] = t
    for name, kinds in pairs(list) do
        if t[name] == nil then t[name] = answer(kinds) end
    end
end
-- a frame made by a native's own
function CreateFromMixinsAndInit() return Any end
C_Timer = C_Timer or {}
C_Timer.After = function() end
C_Timer.NewTimer = function() return { Cancel = function() end, IsCancelled = function() return true end } end
C_Timer.NewTicker = C_Timer.NewTimer
C_Glue = C_Glue or {}
C_Glue.IsOnGlueScreen = function() return false end
C_GameRules = C_GameRules or {}
C_GameRules.IsGameRuleActive = function() return false end
setmetatable(Enum or {}, nil)
Enum = dofile(ROOT .. "/enums.lua")
local enumIndex = { __index = function(t, k) return 0 end }
for _, e in pairs(Enum) do if type(e) == "table" then setmetatable(e, enumIndex) end end
setmetatable(Enum, { __index = function(t, k) local e = setmetatable({}, enumIndex) rawset(t, k, e) return e end })
Constants = setmetatable({}, { __index = function(t, k) local e = setmetatable({}, enumIndex) rawset(t, k, e) return e end })
dofile(ROOT .. "/strings.lua")

G.UIParent = newObject("Frame", "UIParent", nil)
G.WorldFrame = newObject("Frame", "WorldFrame", nil)

-- ---------------------------------------------------------------- the load ---------------------------------------------------------------------------------------------
local ORDER = dofile(ROOT .. "/order.lua")
local function runXml(file)
    local tree = dofile(file)
    -- <ScopedModifier>: its children are top-level elements (FrameXML.cpp FrameXML_ProcessTopLevelNode)
    local flat = {}
    local function flatten(list)
        for _, n in ipairs(list or {}) do
            if n.t == "ScopedModifier" then flatten(n.c) else flat[#flat + 1] = n end
        end
    end
    flatten(tree.c)
    for _, node in ipairs(flat) do
        local t = node.t
        chunkName = tree.f .. ":" .. tostring(node.l)
        if t == "Script" then
            if node.path then
                local f, err = loadfile(node.path)
                if f then try(f, ORDER.addon, ORDER.addonTable) else report(err) end
            elseif node.s then
                local f, err = loadstring(node.s, chunkName)
                if f then try(f, ORDER.addon, ORDER.addonTable) else report(err) end
            end
        elseif t == "Include" then
            if node.xml then runXml(node.xml) elseif node.path then
                local f, err = loadfile(node.path)
                if f then try(f) else report(err) end
            end
        elseif node.a and (node.a.virtual == "true" or node.a.intrinsic == "true") then
            if node.a.name then templates[node.a.name:lower()] = node end
            if node.a.intrinsic == "true" then intrinsic[node.a.name] = typeOf(t) end
        elseif t == "Font" or t == "FontFamily" then
            if node.a and node.a.name then newObject("Font", node.a.name, nil) end
        else
            local kind = typeOf(t)
            if METHODS[kind] then
                local o = newObject(kind, fullName(node.a and node.a.name, nil), G.UIParent)
                if try(applyNode, node, o) then fire(o, "OnLoad") end
            end
        end
    end
end

for _, step in ipairs(ORDER) do
    stage = step.stage
    chunkName = step.path
    ORDER.addon = step.addon
    if step.xml then
        try(runXml, step.xml)
    else
        local f, err = loadfile(step.path)
        if f then try(f, step.addon, {}) else report(err) end
    end
end

-- Every frame's OnShow, then every event each registered, with no payload: paths a stand-in can reach.
stage = "show"
local count = #allFrames
for i = 1, count do
    local o = allFrames[i]
    chunkName = tostring(o["\0name"] or o["\0kind"])
    fire(o, "OnShow")
end
stage = "event"
for i = 1, count do
    local o = allFrames[i]
    local list = {}
    for e in pairs(o["\0events"] or {}) do list[#list + 1] = e end
    table.sort(list)
    chunkName = tostring(o["\0name"] or o["\0kind"])
    for _, e in ipairs(list) do fire(o, "OnEvent", e) end
end
out("D", "frames", tostring(#allFrames))
