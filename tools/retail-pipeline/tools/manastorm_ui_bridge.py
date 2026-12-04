"""The Ascension pieces the built-in add-on reaches and the port supplies (docs/manastorm/MANASTORM_SERVER_PORT.md section 9;
docs/manastorm/data/ui_dependencies.tsv, the port_supplies rows), written as files of the built-in add-on from Ascension's own
source, never by hand.

  python -I pipeline/tools/manastorm_ui_bridge.py DIR           writes DIR/AscensionPieces.lua, AscensionPieces.xml, ManastormStrings.lua
  python -I pipeline/tools/manastorm_ui_bridge.py DIR --check   the same into memory: fails when DIR's files differ, or a piece is not found

What each piece becomes:
  - a function, global or mixin: every top-level statement of its defining file that defines the name or a member of its table
    (`function T.x`, `function T:x`, `T.x = ...`, `T = ...`), in the file's order;
  - a template: its XML element whole, from its defining file;
  - the strings: every row of Ascension's GlobalStrings.dbc whose tag names MANASTORM (the 20 the add-on names and every result name
    it looks up by `_G[result]`), with PLAYERS_INELIGIBLE_FOR_MANASTORM_LEVEL.
EXTRA below adds what those pieces themselves reach (found by loading them in a client: each with the error that showed it).
"""
import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import manastorm_chain as mc  # noqa: E402

REPO = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(REPO, "docs", "manastorm", "data")
SUPPLIES = ("absent in our client: the port supplies it", "absent: the port's own string")
ADDON = "interface\\addons\\ascension_manastorm\\"   # the add-on's files in a chain's where() (lower case)
SKIP_FILES = ("interface\\framexml\\util\\manastormutil.lua",)   # a file of the built-in add-on already
# pieces the supplied pieces reach, each found by a client load (kind, name, file, line)
EXTRA = [(k, n, "ascension " + w) for k, n, w in (
    ("template", "GameFontNormalGiant", r"Interface\SharedXML\CustomFontStyles.xml:47"),
    ("template", "BorderIconTemplate", r"Interface\SharedXML\SharedTemplates.xml:6"),
    ("template", "InputBlockTemplate", r"Interface\SharedXML\SharedPanelTemplates.xml:1499"),
    ("template", "ThreeSliceTemplate", r"Interface\SharedXML\SharedPanelTemplates.xml:2916"),
    ("template", "ProportionalScrollListBarTemplate", r"Interface\SharedXML\Scroll\ScrollList.xml:364"),
    ("template", "BaseScrollFrameTemplate", r"Interface\SharedXML\Scroll\ScrollList.xml:422"),
    ("template", "ScrollListScriptTemplate", r"Interface\SharedXML\Scroll\ScrollList.xml:441"),
    ("template", "ObjectiveTrackerBase", r"Interface\FrameXML\Scenario\ScenarioObjectiveTracker.xml:5"),
    ("function", "InputBlockText_OnLoad", r"Interface\SharedXML\SharedPanelTemplates.lua:1236"),
    ("function", "UIDropDownMenu2_OnLoad", r"Interface\SharedXML\UIDropDownMenu.lua:23"),
    ("template", "SystemFont_Shadow_Giant", r"Interface\SharedXML\CustomFonts.xml:356"),
    ("template", "PTFontNormal2", r"Interface\SharedXML\CustomFontStyles.xml:115"),
    ("template", "ProportionalScrollThumbTemplate", r"Interface\SharedXML\Scroll\ScrollList.xml:163"),
    ("template", "MinimalScrollListBarBaseTemplate", r"Interface\SharedXML\Scroll\ScrollList.xml:318"),
    ("template", "PTSans_Med2", r"Interface\SharedXML\CustomFonts.xml:251"),
    ("template", "MinimalScrollThumbTemplate", r"Interface\SharedXML\Scroll\ScrollList.xml:75"),
    ("mixin", "CurrencyBarMixin", r"Interface\FrameXML\CurrencyBar.lua:94"),
    ("mixin", "CurrencyBarItemMixin", r"Interface\FrameXML\CurrencyBar.lua:169"),
    ("mixin", "BorderIconTemplateMixin", r"Interface\SharedXML\SharedTemplates.lua:280"),
    ("mixin", "ObjectiveTrackerMixin", r"Interface\FrameXML\Scenario\ScenarioObjectiveTracker.lua:85"),
    # Ascension's pools: a pool the add-on makes from its own code finds its templates in the 3.3.5 scope (retail's CreateFramePool
    # looks in retail's: "Couldn't find inherited node ManastormLoadoutSlotTemplate")
    ("mixin", "ObjectPoolMixin", r"Interface\SharedXML\Pools.lua:4"),
    ("mixin", "FramePoolMixin", r"Interface\SharedXML\Pools.lua:159"),
    ("function", "CreateObjectPool", r"Interface\SharedXML\Pools.lua:153"),
    ("function", "CreateFramePool", r"Interface\SharedXML\Pools.lua:197"),
    ("function", "table.invert", r"Interface\SharedXML\TypeExtensions\table.lua:68"),
    ("function", "tinvert", r"Interface\SharedXML\TypeExtensions\table.lua:76"),
    # agent 4, round 16: the layer under these (each the error that showed it, in the forced run of 2026-11-08)
    # "attempt to call method 'ClearAndSetPoint'" (SetBorderSize): Ascension's widget extensions, whole, in the scope's own
    # widget methods (AddOnScope.cpp, ScopeMetaTable); Texture.lua's SetPortraitTexture replaces agent 2's stand-in
    ("file", "Region.lua", r"Interface\SharedXML\TypeExtensions\Region.lua:1"),
    ("file", "Texture.lua", r"Interface\SharedXML\TypeExtensions\Texture.lua:1"),
    ("mixin", "ThreeSliceMixin", r"Interface\SharedXML\SharedPanelTemplates.lua:1148"),
    ("mixin", "ObjectiveTrackerBaseMixin", r"Interface\FrameXML\Scenario\ScenarioObjectiveTracker.lua:1"),
    ("template", "ScrollThumbScriptsTemplate", r"Interface\SharedXML\Scroll\ScrollList.xml:42"),
    # "attempt to index global 'AtlasUtil'" (ThreeSliceMixin:OnAttributeChanged): Ascension's atlases, whole; the scope's atlas
    # lookup reads the same table for SetAtlas and XML atlas= (Retail/Core/Atlas.cpp, FindScopeAtlas)
    ("file", "AtlasInfo.lua", r"Interface\SharedXML\AtlasInfo.lua:1"),
    # "attempt to call method 'GetIcon'" (CurrencyBarItemMixin:SetItem): Item:CreateFromID makes Ascension's ItemMixin
    ("mixin", "ItemMixin", r"Interface\FrameXML\Objects\Item.lua:2"),
    # templates the pieces' Lua names (a pool's template): "Couldn't find inherited node" for each
    ("template", "CurrencyBarItemTemplate", r"Interface\FrameXML\CurrencyBar.xml:30"),
    ("template", "ScenarioTextObjectiveTemplate", r"Interface\FrameXML\Scenario\ScenarioTemplates.xml:5"),
    # ObjectiveTrackerMixin's pool collection: retail's makes its frames from retail's code, which never finds the scope's templates
    ("mixin", "FramePoolCollectionMixin", r"Interface\SharedXML\Pools.lua:254"),
    ("function", "CreateFramePoolCollection", r"Interface\SharedXML\Pools.lua:256"),
    # "attempt to call method 'GenerateCallbackEvents'" (ManastormLoadout.lua:30's CreateFromMixins("SpellIconTemplateMixin")): Ascension's
    # Mixin and CreateFromMixins read a global's name, retail's natives a table only
    ("function", "Mixin", r"Interface\SharedXML\Util\Mixin.lua:1"),
    ("function", "CreateFromMixins", r"Interface\SharedXML\Util\Mixin.lua:177"),
    ("function", "CreateAndInitFromMixin", r"Interface\SharedXML\Util\Mixin.lua:185"),
    # "attempt to call method 'startswith'" (CheckGlobalFromAttributeString, Util.lua:88: value:startswith("global:")). A string's
    # methods are the string library's own table, one per Lua state, which no scope reaches: the one piece retail's code can see,
    # a name retail's string table has not got (the "gap" kind adds it only where the table lacks it)
    ("gap", "string.startswith", r"Interface\SharedXML\TypeExtensions\string.lua:109"),
    # "attempt to call global 'toboolean'" (C_CVar.GetBool): string.lua:56 `toboolean = string.toboolean`; string.toboolean is no
    # method any string calls, so it is an ordinary piece: in the scope's shadow of the string library
    ("function", "string.toboolean", r"Interface\SharedXML\TypeExtensions\string.lua:37"),
    ("function", "toboolean", r"Interface\SharedXML\TypeExtensions\string.lua:56"),
    # "attempt to call field 'contains'" (C_GameMode:IsGameModeActive, C_GameMode.lua:15): Ascension's bit extension, in the scope's shadow of bit
    ("function", "bit.contains", r"Interface\SharedXML\TypeExtensions\bit.lua:26"),
    # host 1 (design section 9's table): retail's StaticPopup carries Ascension's three Manastorm dialogs, at its own place with
    # Ascension's text and handlers (StaticPopup_Show / _Hide are retail's in the scope too)
    ("host", 'StaticPopupDialogs["MANASTORM_FAILED"]', r"Interface\FrameXML\StaticPopup.lua:376"),
    ("host", 'StaticPopupDialogs["LEAVE_THE_MANASTORM_CHECKPOINT_CONFIRM"]', r"Interface\FrameXML\StaticPopup.lua:446"),
    ("host", 'StaticPopupDialogs["LEAVE_THE_MANASTORM_CONFIRM"]', r"Interface\FrameXML\StaticPopup.lua:457"),
    # host 6: Manastorm's level toast (design section 9's table: retail's alert system carries it). Ascension's notification system
    # (FrameXML\Notifications) as far as the toast needs: the system's table, its queue and generic notifications, the style
    # "ManastormLevel" and its two events; the container that stacks toasts (ToastContainer.xml), whose place retail's AlertFrame
    # takes (ManastormHosts.lua). The system's other styles and events (loot, tokens, spells, achievements) are Ascension's other
    # systems and are not carried.
    ("statement", "ToastNotificationSystem = {}", r"Interface\FrameXML\Notifications\ToastNotificationSystem.lua:1"),
    ("mixin", "ToastNotificationSystem:AddToastStyle", r"Interface\FrameXML\Notifications\ToastNotificationSystem.lua:25"),
    ("mixin", "ToastNotificationSystem:GetStyle", r"Interface\FrameXML\Notifications\ToastNotificationSystem.lua:35"),
    ("mixin", "ToastNotificationSystem:CanPopNextNotification", r"Interface\FrameXML\Notifications\ToastNotificationSystem.lua:111"),
    ("mixin", "ToastNotificationSystem:EnqueueGenericNotification", r"Interface\FrameXML\Notifications\ToastNotificationSystem.lua:143"),
    ("mixin", "ToastNotificationSystem:MAX_COMPLETED_MANASTORM_LEVEL_UPDATED", r"Interface\FrameXML\Notifications\ToastNotificationSystem.lua:299"),
    ("mixin", "ToastNotificationSystem:MANASTORM_LEVEL_UNLOCKED", r"Interface\FrameXML\Notifications\ToastNotificationSystem.lua:303"),
    ("statement", 'ToastNotificationSystem:AddToastStyle("ManastormLevel"', r"Interface\FrameXML\Notifications\ToastNotificationSystem.lua:371"),
    ("statement", 'EventRegistry:RegisterCallback("ToastNotification.Complete", OnNotificationComplete)',
     r"Interface\FrameXML\Notifications\ToastNotificationSystem.lua:394"),
    ("statement", 'EventRegistry:RegisterCallback("ToastNotification.Added", OnNotificationAdded)',
     r"Interface\FrameXML\Notifications\ToastNotificationSystem.lua:395"),
    ("statement", 'EventRegistry:RegisterFrameEventAndCallback("MAX_COMPLETED_MANASTORM_LEVEL_UPDATED"',
     r"Interface\FrameXML\Notifications\ToastNotificationSystem.lua:400"),
    ("statement", 'EventRegistry:RegisterFrameEventAndCallback("MANASTORM_LEVEL_UNLOCKED"', r"Interface\FrameXML\Notifications\ToastNotificationSystem.lua:401"),
    ("template", "ManastormToastTemplate", r"Interface\FrameXML\Notifications\NotificationsTemplates.xml:344"),
    ("frame", "ToastContainer", r"Interface\FrameXML\Notifications\ToastContainer.xml:4"),
    # ToastContainerMixin:CanAddToast and ToastMixin read C_CVar.GetNumber("lootToastMaximum") and C_CVar.GetBool("showLootToasts"):
    # Ascension's C_CVar helpers (retail's C_CVar has neither; the members land in the scope's shadow of C_CVar). The two CVars are
    # registered by ManastormHosts.lua.
    ("mixin", "C_CVar.GetNumber", r"Interface\SharedXML\Util\C_CVar.lua:111"),
    ("mixin", "C_CVar.GetBool", r"Interface\SharedXML\Util\C_CVar.lua:115"),
    # "Usage: PlaySound("sound")" (ToastMixin:OnShow, ToastMixin.lua:99: PlaySound(SOUNDKIT[style.soundkit])): Ascension's PlaySound
    # wrapper (kit tables, ids) over its native (PRE_STAND_INS), and the toast style's kit from Ascension's SOUNDKIT
    ("function", "PlaySound", r"Interface\SharedXML\Util\SharedOverwrites.lua:17"),
    ("statement", "_PlaySound = _PlaySound or PlaySound", r"Interface\SharedXML\Util\SharedOverwrites.lua:16"),
    ("field", "SOUNDKIT.UI_TRADESKILL_LEVELUP_01_63", r"Interface\SharedXML\Util\SoundKit.lua:714"),
    # "attempt to call global 'tremoveItem'" (ToastContainerMixin:OnNotificationComplete): table.lua:46 `tremoveItem = table.RemoveItem`
    ("function", "table.RemoveItem", r"Interface\SharedXML\TypeExtensions\table.lua:37"),
    # "attempt to call method 'WrapText'" (CurrencyBarItemMixin:UpdateDisplay, CurrencyBar.lua): Ascension's NORMAL_FONT_COLOR, a color
    # object (SharedConstants.lua:98); the scope's was 3.3.5's plain table
    ("statement", "NORMAL_FONT_COLOR = CreateColor(", r"Interface\SharedXML\SharedConstants.lua:98"),
    # CreateColor (ColorUtil.lua:9) makes its colors with Ascension's ColorMT over ColorPrototype ("attempt to call method 'OnLoad'")
    ("mixin", "ColorPrototype", r"Interface\SharedXML\Util\ColorUtil.lua:6"),
    ("statement", "ColorMT = { __index = ColorPrototype }", r"Interface\SharedXML\Util\ColorUtil.lua:7"),
)]
# AscensionUI is Ascension's add-on of Ace libraries: of it only the two texture paths its StaticPopup reads
# (AscensionUI.lua:3, :13-14) are supplied, as a stand-in
STAND_INS = {"AscensionUI": ("-- Interface\\AddOns\\AscensionUI\\AscensionUI.lua:3, 13-14: the two paths Ascension's StaticPopup reads "
                            "(the add-on's Ace libraries are not ported)\n"
                            r'AscensionUI = AscensionUI or { AwTexPath = "Interface\\AddOns\\AwAddons\\Textures\\", '
                            r'TexPath = "Interface\\AddOns\\AscensionUI\\Textures\\" }'),
             # 3.3.5's RegisterForSave is for Blizzard's code only ("RegisterForSave() is only available to Blizzard scripts"), and the
             # built-in add-on's code is an add-on's. Ascension's tracker saves its position by it (ScenarioObjectiveTracker.lua:8):
             # in the scope the call keeps nothing (our objective tracker carries the tracker, design section 9)
             "RegisterForSave": ("-- 3.3.5's RegisterForSave (Blizzard code only): Ascension's tracker position (ScenarioObjectiveTracker.lua:8) "
                                 "is not kept; our objective tracker carries the tracker\n"
                                 "RegisterForSave = function() end"),
             # ItemMixin:GetIcon (Item.lua:110) asks GetItemIcon, then Ascension's native GetItemIconInstant (Extensions.dll) for an item
             # the client has no record of: here nil, the question mark, until S5 brings the realm's items to the client
             "GetItemIconInstant": ("-- Extensions.dll's GetItemIconInstant(itemID): an icon from Ascension's item data for an item the client lacks; "
                                    "here none (ItemMixin:GetIcon then shows the question mark)\n"
                                    "GetItemIconInstant = function() return nil end"),
             # two more of Ascension's natives (Extensions.dll) the pieces call, over the game's own: an item's quality (ItemMixin:GetQuality,
             # Item.lua) from GetItemInfo, the realm's level cap (GetMaxLevel) from GetMaxPlayerLevel
             "GetItemQuality": ("-- Extensions.dll's GetItemQuality(item): the item's quality, here GetItemInfo's third value (nil while uncached)\n"
                                "GetItemQuality = function(item) return (select(3, GetItemInfo(item))) end"),
             "GetItemName": ("-- Extensions.dll's GetItemName(item): the item's name, here GetItemInfo's first value; an empty name while the client has not got the item (the realm's own items reach the client in S5)\n"
                             "GetItemName = function(item) return (GetItemInfo(item)) or \"\" end"),
             # C_GameMode:IsGameModeActive (C_GameMode.lua:12) reads Ascension's native GetCustomGameMode(), the active custom modes as a
             # mask of Enum.GameMode: our realm has none of Ascension's custom game modes, Enum.GameMode.None
             "GetCustomGameMode": ("-- Extensions.dll's GetCustomGameMode(): the realm's custom game modes, here none (Enum.GameMode.None)\n"
                                   "GetCustomGameMode = function() return 0 end"),
             "GetRealmMaxLevel": ("-- Extensions.dll's GetRealmMaxLevel(): the realm's level cap, here the game's GetMaxPlayerLevel()\n"
                                  "GetRealmMaxLevel = function() return GetMaxPlayerLevel() end"),
             # Ascension's native no Lua file defines (Extensions.dll): its logger
             "C_Logger": ("-- Extensions.dll's C_Logger (the Logger natives, story 7): the add-on's log lines, kept by nothing here\n"
                          "C_Logger = C_Logger or { Info = function() end, Warn = function() end, Error = function() end, Debug = function() end }")}
# The queue's parent window (main's decision of 2026-11-08, design section 9's table): only the queue's own frame from Ascension's
# AscensionLFGFrame (Ascension_LFG.xml:72) -- its art (the raised portrait frame, the blue menu column, its shadows) and its content
# panel, at Ascension's place -- never Ascension's whole group-finder window: its dungeon, PvP, ruleset and keystone tabs (Tab1-4) and
# the other categories (Button1, the dungeon finder: kept hidden, Button2 is anchored to it; Button3) would be a second copy of our
# retail group finder. Button2 is where Ascension showed the queue's entry (PVEFrameMixin.categories[2], Ascension_PVE.lua:7). Its
# OnLoad is reduced to the queue's: LFGFrameMixin:OnLoad (Ascension_LFG.lua:15-20) set the tabs (none here), the portrait, the tabs'
# width and an arena-team query; PVEFrameMixin:OnShow (Ascension_PVE.lua:44-70) dressed the category buttons. Stand-in, recorded.
# Main's second decision of 2026-11-08 (the layout check: drawn as it is, the 860-wide window covers our BuffFrame and DebuffFrame at
# 1920x1080): the window is never shown; our Group Finder carries the queue, its content panel moved into a panel of our Group Finder
# (manastorm_hosts.lua). The window stays as the content panel's source and is no UI panel of its own.
REDUCED_FRAMES = {
    "AscensionLFGFrame": {
        "where": r"ascension Interface\FrameXML\Ascension_LFG\Ascension_LFG.xml:72",
        "drop": ("$parentTab1", "$parentTab2", "$parentTab3", "$parentTab4", "$parentButton3"),
        "hide": ("$parentButton1",),
        "scripts": """		<Scripts>
			<OnLoad>
				-- agent 4's stand-in for LFGFrameMixin:OnLoad / PVEFrameMixin:OnShow, reduced to the queue (manastorm_ui_bridge.py, REDUCED_FRAMES)
				self.BASE_WIDTH, self.BASE_HEIGHT = 563, 428
				self.PortraitFrame.portrait:SetPortraitTexture("Interface\\LFGFrame\\UI-LFG-PORTRAIT")
				self.Button2.Icon:SetPortraitTexture("Interface\\LFGFrame\\lfgicon-arcanevaults")
				self.Button2.Name:SetText(THE_MANASTORM)
				self.ShowFrame = function(frame)
					ShowUIPanel(frame)
					if ManastormQueueFrame then ManastormQueueFrame:Show() end
				end
			</OnLoad>
		</Scripts>""",
    },
}


def remove_element(text, name):
    """text without the element whose name attribute is `name` (its whole subtree)"""
    m = re.search(r'<(\w+)\s[^>]*\bname="%s"' % re.escape(name), text)
    if not m:
        return text, False
    line = text.count("\n", 0, m.start()) + 1
    el = xml_element(text, line)
    start = text.rfind("\n", 0, m.start()) + 1
    end = text.index(el, start) + len(el)
    return text[:start] + text[end:].lstrip(" \t").lstrip("\n"), True


def reduce_frame(el, spec):
    """Ascension's frame element with the children of spec["drop"] taken out, spec["hide"] hidden, its own Scripts replaced"""
    faults = []
    for name in spec["drop"]:
        el, found = remove_element(el, name)
        if not found:
            faults.append("%s: no child %s" % (spec["where"], name))
    for name in spec["hide"]:
        el, n = re.subn(r'(<\w+\s[^>]*\bname="%s")' % re.escape(name), r'\1 hidden="true"', el, count=1)
        if not n:
            faults.append("%s: no child %s" % (spec["where"], name))
    # the frame's own <Scripts> is its last direct child: the last <Scripts> ... </Scripts> before the closing tag
    i = el.rfind("<Scripts>")
    j = el.find("</Scripts>", i)
    if i < 0 or j < 0:
        faults.append("%s: no Scripts" % spec["where"])
        return el, faults
    start = el.rfind("\n", 0, i) + 1
    el = el[:start] + spec["scripts"] + el[j + len("</Scripts>"):]
    return el, faults


# Ascension's natives a piece reads as it loads, before the pieces (STAND_INS come after them). PlaySound: Ascension's wrapper
# (SharedOverwrites.lua:16-36) keeps the native as `_PlaySound = _PlaySound or PlaySound` and hands it a sound kit's id (SoundKit.lua's
# SOUNDKIT); Ascension's native took an id as well as 3.3.5's sound name. Here an id plays through retail's kit player
# (C_Sound.PlaySound), a name through the game's PlaySound. That Ascension's ids are retail's kit ids is UNVERIFIED (the headless
# runs are -nosound).
PRE_STAND_INS = {"_PlaySound": ("-- Extensions.dll's PlaySound(kit id or sound name), under Ascension's wrapper (SharedOverwrites.lua:16)\n"
                                "local gamePlaySound = PlaySound   -- the game's, taken before Ascension's wrapper replaces the name in the scope\n"
                                "_PlaySound = function(sound, ...)\n"
                                "    if type(sound) == \"number\" then return C_Sound.PlaySound(sound, ...) end\n"
                                "    return gamePlaySound(sound, ...)\n"
                                "end")}


# the XML files in the order Ascension's toc loads them (a template's bases first)
XML_ORDER = ("customfonts.xml", "customfontstyles", "sharedtemplates", "sharedpaneltemplates", "uidropdownmenutemplates", "scrolllist", "framexml")
EXACT = {"Enum", "table", "ToastNotificationSystem", "C_CVar", "string", "bit"}   # tables of which only the members named are supplied
# What these files define stays in the 3.3.5 scope: the scope's own __newindex sends a name 3.3.5 or nobody had to the shared
# globals (AddOnScope.cpp, Script_ScopeWrite: a player add-on's globals are everyone's), and Ascension's FrameXML is no player
# add-on: for the length of the file every write is the scope's own (rawset). The file runs inside xpcall, so a failing piece
# reports its error through the game's handler (the journal keeps its stack) and the scope's own writer is put back whatever
# happens.
KEEP_IN_SCOPE_BEGIN = ["local scopeMeta = getmetatable(_G)",
                       "local scopeWrite = scopeMeta and scopeMeta.__newindex",
                       "if scopeMeta then scopeMeta.__newindex = rawset end",
                       "xpcall(function()"]
KEEP_IN_SCOPE_END = ["end, function(err) geterrorhandler()(err) end)",
                     "if scopeMeta then scopeMeta.__newindex = scopeWrite end"]


def rows():
    with open(os.path.join(DATA, "ui_dependencies.tsv"), encoding="utf-8", newline="") as f:
        return [r for r in csv.DictReader(f, delimiter="\t") if r["stand_in"].startswith(SUPPLIES)]


def lua_statements(text):
    """(start line, end line, text) of each top-level statement of a Lua file"""
    out, depth, start, i, n, line = [], 0, None, 0, len(text), 1
    openers = {"function", "do", "then", "repeat"}
    closers = {"end", "until"}
    # `then` and `do` open with if / for / while: count `if`, `for`, `while` as nothing and their `then` / `do` as the opener;
    # `elseif ... then` re-opens nothing (its `then` is not counted)
    last_word = None
    stmt_line = 1
    while i < n:
        c = text[i]
        if c == "\n":
            line += 1
            if depth == 0 and start is not None and not text[start:i].rstrip().endswith((",", "=", "(", "{", "and", "or", "..")):
                out.append((stmt_line, line - 1, text[start:i]))
                start = None
            i += 1
            continue
        if text.startswith("--[[", i) or text.startswith("--[==[", i):
            close = "]]" if text.startswith("--[[", i) else "]==]"
            j = text.find(close, i)
            j = n if j < 0 else j + len(close)
            line += text.count("\n", i, j)
            i = j
            continue
        if text.startswith("--", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
            continue
        if start is None and not c.isspace():
            start, stmt_line = i, line
        if c in "\"'":
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == "\\" else 1
            i = j + 1
            continue
        if text.startswith("[[", i):
            j = text.find("]]", i)
            j = n if j < 0 else j + 2
            line += text.count("\n", i, j)
            i = j
            continue
        if c in "{(":
            depth += 1
        elif c in "})":
            depth -= 1
        elif c.isalpha() or c == "_":
            j = i
            while j < n and (text[j].isalnum() or text[j] == "_"):
                j += 1
            word = text[i:j]
            prev = text[i - 1] if i else " "
            if prev not in ".:":
                if word in openers and not (word == "then" and last_word == "elseif") and not (word == "do" and last_word in ("for_open", "while_open")):
                    depth += 1
                elif word in closers:
                    depth -= 1
                if word in ("for", "while"):
                    last_word = word + "_open"
                elif word == "do" and last_word in ("for_open", "while_open"):
                    depth += 1
                    last_word = None
                elif word == "elseif":
                    last_word = "elseif"
                elif word == "then":
                    last_word = None
            i = j
            continue
        i += 1
    if start is not None:
        out.append((stmt_line, line, text[start:]))
    return out


LOCAL_DEF = re.compile(r"^local\s+(?:function\s+([A-Za-z_]\w*)|([A-Za-z_][\w\s,]*?)\s*(?:=|\Z))")   # a declaration without a value too
IDENT = re.compile(r"(?<![.:\w])([A-Za-z_]\w*)")


def local_names(stmt):
    """the names a top-level `local function N` / `local N, M = ...` statement declares"""
    m = LOCAL_DEF.match(stmt.lstrip())
    if not m:
        return []
    return [m.group(1)] if m.group(1) else [n.strip() for n in m.group(2).split(",")]


def with_locals(all_stmts, chosen):
    """chosen (start lines) and the file's top-level local definitions they reach, to the fixpoint"""
    defs = {}
    for a, b, s in all_stmts:
        for n in local_names(s):
            defs.setdefault(n, []).append(a)
    by_line = {a: (a, b, s) for a, b, s in all_stmts}
    keep, todo = set(chosen), list(chosen)
    while todo:
        a = todo.pop()
        if a not in by_line:
            continue   # a field of a table constructor (kind "field"): no statement of its own
        body = re.sub(r"--[^\n]*", "", by_line[a][2])
        for n in set(IDENT.findall(body)):
            for d in defs.get(n, ()):
                if d < a and d not in keep:
                    keep.add(d)
                    todo.append(d)
        # a local kept brings the top-level statements that set it up (CallbackRegistryMixin.lua:16's
        # AttributeDelegate:SetScript("OnAttributeChanged", ...): without it SecureInsertEvent inserted nothing)
        for n in local_names(by_line[a][2]):
            for x, _, st in all_stmts:
                if x > a and x not in keep and re.match(r"%s\s*(?:[.:\[]|=(?!=))" % re.escape(n), st.lstrip()):
                    keep.add(x)
                    todo.append(x)
    return sorted(keep)


def defines(stmt, name):
    s = stmt.lstrip()
    s = re.sub(r"^local\s+", "", s)
    base = re.escape(name)
    return bool(re.match(r"function\s+%s\s*[\(\.:]" % base, s) or re.match(r"%s\s*(=|\.|\[)" % base, s) or re.match(r"function\s+%s\b" % base, s))


def xml_element(text, line):
    lines = text.split("\n")
    start = sum(len(l) + 1 for l in lines[:line - 1])
    m = re.match(r"\s*<(\w+)", text[start:])
    if not m:
        return None
    tag = m.group(1)
    head_end = text.find(">", start)
    if text[head_end - 1] == "/":
        return text[start:head_end + 1].strip()
    depth, i = 0, start
    pat = re.compile(r"<(/?)%s\b[^>]*?(/?)>" % tag)
    for mm in pat.finditer(text, start):
        if mm.group(1):
            depth -= 1
        elif not mm.group(2):
            depth += 1
        if depth == 0:
            return text[start:mm.end()].strip()
    return None


VIRTUAL = re.compile(r'<\w+\s[^>]*?\bname="([^"$]+)"[^>]*?\bvirtual="true"')
INHERITS = re.compile(r'\binherits="([^"]+)"')
# the mixins code names: MixinAndLoad(self, X, ...), MixinAndLoadScripts(self, "X", ...), Mixin(self, "X"), CreateFromMixins(X, Y),
# mixin="X, Y"
MIXIN_REFS = re.compile(r'\b(?:MixinAndLoad(?:Scripts|Safe)?|Mixin)\s*\(\s*[\w.:]+(?:\(\))?\s*,([^)]*)\)|\bCreateFromMixins\s*\(([^)]*)\)|\bmixin="([^"]+)"')
# a global function a piece calls (not a method, not a member): Ascension's own comes with it (AttributesToKeyValues, SeparateBigNumber)
GLOBAL_CALL = re.compile(r"(?<![.:\w])([A-Za-z_]\w*)\s*\(")
# names our client answers natively with the same contract: never shadowed by Ascension's Lua of the name. Mixin and CreateFromMixins
# are not among them: Ascension's take a global's name as well as a table (Mixin.lua:1-15, CreateFromMixins("SpellIconTemplateMixin")
# in ManastormLoadout.lua:30), retail's natives only tables
NATIVE_KEPT = set()
LUA_WORDS = {"function", "if", "elseif", "while", "until", "return", "and", "or", "not", "local", "for", "in"}
TOP_DEF = re.compile(r"^(?:function\s+([A-Za-z_]\w*)\s*\(|([A-Za-z_]\w*)\s*=)", re.M)
STRING_REF = re.compile(r'\b([A-Z][A-Z0-9_]{2,})\b')
# a global function a piece hands on as a value: `self.SetText = InputBlockText_SetText` (SharedPanelTemplates.lua:1240), function="X"
FONT_REF = re.compile(r'(?:FontObject|Font)\s*\(\s*"([A-Za-z_]\w*)"|\bfontObject="([A-Za-z_]\w*)"')
FUNC_VALUE = re.compile(r'=\s*([A-Za-z_]\w*)\s*(?:\n|$)|\bfunction="([A-Za-z_]\w*)"')


def ascension_index(coa):
    """Ascension's templates (virtual elements) and top-level globals: name -> "ascension <file>:<line>", over its SharedXML and FrameXML"""
    templates, globals_ = {}, {}
    for key, (i, name, _) in sorted(coa.where().items()):
        if i < 0 or not key.startswith(("interface\\sharedxml\\", "interface\\framexml\\")) or not key.endswith((".xml", ".lua")):
            continue
        data = coa.read(name)
        if not data:
            continue
        text = data.decode("utf-8-sig", "replace").replace("\r\n", "\n")
        target, pat = (templates, VIRTUAL) if key.endswith(".xml") else (globals_, TOP_DEF)
        for m in pat.finditer(text):
            target.setdefault(next(g for g in m.groups() if g), "ascension %s:%d" % (name, text.count("\n", 0, m.start()) + 1))
    return templates, globals_


def stock_templates():
    """the template names and top-level Lua globals 3.3.5's FrameXML defines: the 3.3.5 scope holds those (AddOnScope.cpp, MakeScope),
    so they are not supplied"""
    ours = mc.chain("ours")
    names, globals_ = set(), set()
    for key, (i, name, _) in ours.where().items():
        if i >= 0 and key.startswith("interface\\framexml\\") and key.endswith((".xml", ".lua")):
            data = ours.read(name)
            if data:
                text = data.decode("utf-8-sig", "replace")
                if key.endswith(".xml"):
                    names.update(VIRTUAL.findall(text))
                else:
                    globals_.update(next(g for g in m.groups() if g) for m in TOP_DEF.finditer(text))
    return names, globals_


def build():
    coa = mc.chain("coa")
    lua_parts, xml_parts, faults, done, roots = {}, [], [], set(), set()
    pieces = [(r["kind"], r["name"], r["defined_in"]) for r in rows()] + EXTRA
    # a supplied template's bases and the mixins its scripts name come with it, when Ascension defines them and 3.3.5's FrameXML
    # does not (a base of retail's name would be retail's template in the scope: retail's ThreeSliceButtonTemplate under
    # Ascension's SharedButtonTemplate read Ascension's atlases from retail's tables)
    asc_templates, asc_globals = ascension_index(coa)
    stock, stock_globals = stock_templates()
    pieces += [("frame", n, spec["where"]) for n, spec in REDUCED_FRAMES.items()]
    named = {n for _, n, _ in pieces}
    supplied = []

    texts = {}

    def asc_text(where):
        path = re.match(r"ascension (.+):\d+$", where).group(1)
        if path not in texts:
            texts[path] = (coa.read(path) or b"").decode("utf-8-sig", "replace")
        return texts[path]

    def reach(text, by, local=()):
        """what `text` (a supplied template or Lua statement) names that Ascension defines, queued as pieces of their own"""
        for m in MIXIN_REFS.finditer(text):
            for mixin in (m.group(1) or m.group(2) or m.group(3) or "").split(","):
                mixin = mixin.strip().strip('"')
                if mixin and mixin not in named and mixin not in NATIVE_KEPT and mixin not in stock_globals and mixin in asc_globals:
                    named.add(mixin)
                    pieces.append(("mixin", mixin, asc_globals[mixin]))
                    supplied.append("mixin %s (named by %s)" % (mixin, by))
        code = re.sub(r"--[^\n]*", "", text)
        # a font object named by its name ("Couldn't find font named PTFontDisable", ScenarioObjectiveMixin): Ascension's, unless
        # 3.3.5's FrameXML has it
        for font in {a or b for a, b in FONT_REF.findall(code)}:
            if font not in named and font not in stock and font in asc_templates:
                named.add(font)
                pieces.append(("template", font, asc_templates[font]))
                supplied.append("template %s (font named by %s)" % (font, by))
        values = {a or b for a, b in FUNC_VALUE.findall(code)}
        for call in set(GLOBAL_CALL.findall(code)) | values:
            if call in named or call in local or call in NATIVE_KEPT or call in LUA_WORDS or call in stock_globals or call not in asc_globals:
                continue
            # only Ascension's SharedXML functions (its framework); never one of its FrameXML's (its own frames' logic), never one that
            # wraps a native of the name (`GetItemCount = ... _GetItemCount`): the scope keeps the game's native, which our seams read
            where = asc_globals[call]
            if "\\sharedxml\\" not in where.lower() or re.search(r"\b(?:_|Original_)%s\b" % call, asc_text(where)):
                continue
            named.add(call)
            pieces.append(("function", call, where))
            supplied.append("function %s (called by %s)" % (call, by))
    # the add-on's own XML is the first such reader: SharedGoldRedButtonLargeTemplate (ManastormQueue.xml) is Ascension's, not retail's
    addon_xml = [coa.read(v[1]) for k, v in coa.where().items() if v[0] >= 0 and k.startswith(ADDON) and k.endswith(".xml")]
    addon_text = "\n".join(d.decode("utf-8-sig", "replace") for d in addon_xml if d)
    addon_local = set(VIRTUAL.findall(addon_text))
    for base in sorted({b.strip() for m in INHERITS.finditer(addon_text) for b in m.group(1).split(",")}):
        if base and base not in named and base not in addon_local and base not in stock and base in asc_templates:
            named.add(base)
            pieces.append(("template", base, asc_templates[base]))
            supplied.append("template %s (inherited by the add-on's XML)" % base)
    for kind, name, where in pieces:
        if kind == "string":
            continue
        if name in STAND_INS:
            continue
        m = re.match(r"ascension (.+):(\d+)$", where)
        if not m:
            faults.append("%s %s: defined in %r, not a file:line" % (kind, name, where))
            continue
        path, line = m.group(1), int(m.group(2))
        if path.lower() in SKIP_FILES:
            continue
        data = coa.read(path)
        if data is None:
            faults.append("%s %s: %s not in CoA's client" % (kind, name, path))
            continue
        text = data.decode("utf-8-sig", "replace").replace("\r\n", "\n")
        if kind in ("template", "frame"):
            el = xml_element(text, line)
            if el and kind == "frame" and name in REDUCED_FRAMES:
                el, reduce_faults = reduce_frame(el, REDUCED_FRAMES[name])
                faults += reduce_faults
            if not el:
                faults.append("template %s: no element at %s:%d" % (name, path, line))
            elif (path, line) not in done:
                done.add((path, line))
                rank = next((i for i, k in enumerate(XML_ORDER) if k in path.lower()), len(XML_ORDER))
                xml_parts.append((rank, path, line, "<!-- %s:%d -->\n%s" % (path, line, el)))
                local = set(VIRTUAL.findall(el))
                for base in (b.strip() for m in INHERITS.finditer(el) for b in m.group(1).split(",")):
                    if base and base not in named and base not in local and base not in stock and base in asc_templates:
                        named.add(base)
                        pieces.append(("template", base, asc_templates[base]))
                        supplied.append("template %s (base of %s)" % (base, name))
                reach(el, name)
            continue
        all_stmts = lua_statements(text)
        if kind == "file":
            stmts = all_stmts
        elif kind == "field":
            # one field of a table constructor, by its line (SoundKit.lua:714 inside SOUNDKIT = { ... }): TABLE.NAME = its value
            table, field = name.split(".", 1)
            roots.add(table)
            src = text.split("\n")[line - 1] if line <= text.count("\n") + 1 else ""
            fm = re.match(r"\s*%s\s*=\s*(.*?),?\s*$" % re.escape(field), src)
            if not fm:
                faults.append("field %s: not at %s:%d" % (name, path, line))
                continue
            stmts = [(line, line, "%s.%s = %s" % (table, field, fm.group(1)))]
        elif kind == "statement":
            # one top-level statement of the file, by how it begins (a call: ToastNotificationSystem:AddToastStyle("ManastormLevel", ...))
            stmts = [s for s in all_stmts if s[2].lstrip().startswith(name)]
            if len(stmts) != 1:
                faults.append("statement %r: %d statements begin so in %s" % (name, len(stmts), path))
                continue
        elif kind == "host":
            # an entry of a retail host's own table (design section 9's table: retail's StaticPopup carries Ascension's dialogs): written
            # into the shared table the host reads, never shadowed in the scope
            stmts = [s for s in all_stmts if defines(s[2], name)]
            if not stmts:
                faults.append("host %s: no statement defines it in %s" % (name, path))
                continue
        elif kind == "gap":
            # a member of a table every scope shares (the string library: a string's methods are read from it whatever scope runs),
            # added only where the table lacks it, so nothing of retail's is replaced
            stmts = [(a, b, "do local %s = (getmetatable(%s) or {}).__index or %s -- the real library table (a shadow's __index), its methods every string reads\nif %s == nil then\n%s\nend end" % (name.split(".")[0], name.split(".")[0], name.split(".")[0], name, s)) for a, b, s in all_stmts if defines(s, name)]
            if not stmts:
                faults.append("gap %s: no statement defines it in %s" % (name, path))
                continue
        else:
            table = re.split(r"[.:]", name)[0]
            roots.add(table)
            # Enum's file defines every Ascension enumeration: only the member named, never the rest
            target = name if table in EXACT else table
            stmts = [s for s in all_stmts if defines(s[2], target)]
            if not stmts:
                faults.append("%s %s: no statement defines %s in %s" % (kind, name, table, path))
                continue
        bucket = lua_parts.setdefault(path, {})
        locals_ = {n for _, _, st in all_stmts for n in local_names(st)}
        for a, b, s in stmts:
            bucket[a] = (b, s)
            if kind != "file":
                reach(s, name, locals_)
        # the file's own local helpers those statements reach (CurrencyBar.lua's ResetCurrencyItem, Pools.lua's FramePoolFactory)
        for a in with_locals(all_stmts, sorted(bucket)):
            if a not in bucket:
                b, s = next((y, z) for x, y, z in all_stmts if x == a)
                bucket[a] = (b, s)
    build.supplied = supplied
    lua = ["-- Generated by pipeline/tools/manastorm_ui_bridge.py from Ascension's interface source (CoA's client): the pieces the",
           "-- built-in add-on reaches and the port supplies (ui_dependencies.tsv). Each block names its file and lines; a file's",
           "-- blocks are one `do ... end`, with the file's own local helpers they reach.",
           "-- It runs in the 3.3.5 scope (_G is the scope). A table retail's interface also has (Enum, EnumUtil, Item, LinkUtil, ...) is",
           "-- shadowed in the scope first, reading through to retail's, so Ascension's members land in the shadow, never in retail's table.",
           "for _, name in ipairs({ %s }) do" % ", ".join('"%s"' % r for r in sorted(roots)),
           "    local shared = _G[name]",
           "    if type(shared) == \"table\" and rawget(_G, name) == nil then",
           "        rawset(_G, name, setmetatable({}, { __index = shared }))",
           "    end",
           "end"] + KEEP_IN_SCOPE_BEGIN + [chr(10) + v for v in PRE_STAND_INS.values()]
    # Ascension's load order: its type extensions and mixin helpers before what calls them at load
    order = ("typeextensions", "util"+chr(92)+"mixin", "sharedxml"+chr(92)+"util", "sharedxml", "framexml")
    for path in sorted(lua_parts, key=lambda p: (next((i for i, k in enumerate(order) if k in p.lower()), len(order)), p)):
        # each file a function of its own under xpcall: its locals stay its own, and a piece that fails as it loads costs only the
        # rest of its file (reported through the game's handler, the journal keeps its stack), never the files after it
        lua.append("\nxpcall(function() -- %s" % path)
        for a in sorted(lua_parts[path]):
            b, s = lua_parts[path][a]
            lua.append("\n-- %s:%d-%d\n%s" % (path, a, b, s.rstrip()))
        lua.append("end, function(err) geterrorhandler()(err) end)")
    xml = ['<Ui xmlns="http://www.blizzard.com/wow/ui/">',
           "<!-- Generated by pipeline/tools/manastorm_ui_bridge.py from Ascension's interface source: the templates the add-on reaches -->"]
    xml += [p[3] for p in sorted(xml_parts)] + ["</Ui>"]
    lua += [chr(10) + v for v in STAND_INS.values()] + KEEP_IN_SCOPE_END
    gs = mc.dbc("coa", "GlobalStrings")
    addon_lua = [coa.read(v[1]) for k, v in coa.where().items() if v[0] >= 0 and k.startswith(ADDON) and k.endswith(".lua")]
    referenced = set(STRING_REF.findall("\n".join(lua) + "\n".join(xml) + addon_text +
                                        "\n".join(d.decode("utf-8-sig", "replace") for d in addon_lua if d)))
    strings = ["-- Generated by pipeline/tools/manastorm_ui_bridge.py: Ascension's GlobalStrings.dbc rows (enUS) of Manastorm, and every",
               "-- row the add-on and these pieces name (Ascension's text for Ascension's frames, in the 3.3.5 scope only)"] + KEEP_IN_SCOPE_BEGIN
    for i in range(gs.count):
        tag = gs.str(i, 2)
        if "MANASTORM" in tag or tag in referenced:
            strings.append("%s = %s" % (tag, lua_quote(gs.str(i, 3))))
    strings += KEEP_IN_SCOPE_END
    return "\n".join(lua) + "\n", "\n".join(xml) + "\n", "\n".join(strings) + "\n", faults, sum(len(v) for v in lua_parts.values()), len(xml_parts), sum(1 for l in strings if re.match(r"\w+ = ", l))


def lua_quote(s):
    return '"%s"' % s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    folder = sys.argv[1]
    lua, xml, strings, faults, nl, nx, ns = build()
    files = {"AscensionPieces.lua": lua, "AscensionPieces.xml": xml, "ManastormStrings.lua": strings}
    for f in faults:
        print("FAULT " + f)
    if "--check" in sys.argv:
        for name, text in files.items():
            try:
                with open(os.path.join(folder, name), encoding="utf-8") as fh:
                    if fh.read() != text:
                        faults.append("%s differs from what the source gives" % name)
            except OSError:
                faults.append("%s missing" % name)
        for f in faults[-3:]:
            if "differs" in f or "missing" in f:
                print("FAULT " + f)
    else:
        os.makedirs(folder, exist_ok=True)
        for name, text in files.items():
            with open(os.path.join(folder, name), "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
    for line in getattr(build, "supplied", []):
        print("closure: " + line)
    print("pieces: %d Lua statements, %d templates, %d strings; faults %d" % (nl, nx, ns, len(faults)))
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
