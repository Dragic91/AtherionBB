"""Writes docs/verification/SETTINGS_RETAIL.md and KEYBINDINGS_RETAIL.md from the evidence of retail_settings_compare.py and
retail_bindings_compare.py, and the reading recorded in OVERRIDES and BINDING_NOTES below.

  python -I pipeline/tools/retail_settings_docs.py <work folder> <stock Bindings.xml> <stock DefaultBindings.wtf>
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import ROOT  # noqa: E402
import retail_cdn  # noqa: E402
import retail_bindings_compare as b  # noqa: E402

DOCS = os.path.join(ROOT, "..", "docs", "verification")
FIXED = "**fixed, G15** "
OVERRIDES = {
    "enableMouseoverCast": FIXED + "Retail's `0x1015A4140` tries the mouseover key last when it looks a key up. Ours had no such step, so with a key set nothing bound to the plain key ran. Ported to `GetReducedKeyBinding`. Adapted: retail asks flags 0x440 of the unit's targeting entry, ours that a unit is under the cursor. `0x100716190` also reads it: a soft-target pass, stream K's and not compared.",
    "MOUSEOVERCAST": FIXED + "the modified click `0x1015A4140` asks for, as above",
    "SoftTargetLowPriorityIcons": FIXED + "`0x102568EE0`, `0x100715B70`: a low-priority cursor has no icon unless this is on. Read by no one here before. Ported for Trainer in `SetUnitCursorTexture`; Taxi and Repair stay shown, their flag 0x20 is unread (UNVERIFIED)",
    "spellDiminishPVPOnlyTriggerableByMe": FIXED + "`0x1022BE530` ported. **Adapted:** retail's lists at `0x1022B3810` were not traced to their source; ours asks the mechanics of known spells, by the realm's own groups",
    "chatBubblesParty": "**same** `0x101B994A0` against `CGUnit_C::ChatBubbleShow`: types 2 and 49 there, 2 and 51 here, 3.3.5's party leader id. Retail's 0x3E, 0x3F (instance chat) have no 3.3.5 type",
    "chatBubblesRaid": "**same** as party: types 3 and 39 both",
    "chatBubbles": "**same** as party. Retail's type 0x43 has no 3.3.5 type",
    "showInGameNavigation": "**same reader by different route** retail `0x102025EE0`, ours the Lua in `NavigationApi.cpp`. The review's \"no reader\" was wrong and is corrected",
    "textToSpeech": "**same Lua** `TextToSpeech.lua`, native `C_VoiceChat.SpeakText` is `TextToSpeechApi.cpp`. Whether Windows speech is heard cannot be shown by reading",
    "accessibilityScreenNarrationEnabled": "**same Lua, not reachable in play** `NarrationUtil.ShouldBeEnabled` asks `C_Glue.IsOnGlueScreen`, as in retail",
    "gxapi": "**adapted** one choice, D3D11, by the owner's order",
    "autoSelfCast": "**differs, by the rule** retail `0x101EF7550` is this variable XOR the SELFCAST key. Stock's `Spell_C.cpp:632` and `:8391` read the variable alone. The game's behaviour stays 3.3.5's, and a held key already picks the player through `SecureTemplates.lua`",
    "CameraReduceUnexpectedMovement": "**same where it can be** `Camera.cpp`, `Skyriding.cpp` port `0x1024A30A0`, `0x1024A1EC0`. `0x10178FAA0` swaps a spell's visual for its reduced one: 10 retail visuals have one, on 13 spells, none under 3.3.5's highest ID. `0x101C03A30`, `0x102000290` gate retail-only effects",
    "CameraKeepCharacterCentered": "**same where it can be** `UpdateZSmooth` ports `0x1024A30A0`. `0x1024A9700` and the rest gate ActionCam's offsets; this camera has no ActionCam",
    "ActionButtonUseKeyHeldSpell": "**fixed, G15** `0x101872EC0`: first press only, not effect 78. Was any press",
    "interactOnLeftClick": "**adapted** retail `0x101EF23D0` asks its target table and `0x10185EA10`; ours a unit with NPC flags the player cannot attack, with no such table in 3.3.5",
    "restrictCalendarInvites": "**same** `CalendarSenderHidden` against `0x101D63800`: ignored, then self, friend, guild, as retail's order",
    "pingTarget": "**same reader** `PingApi.cpp` against `0x10215A110`, stream F's",
    "SoftTargetTooltipEnemy": "**same effect by Lua** the chunk in `RealmLayout.cpp` on `PLAYER_SOFT_ENEMY_CHANGED`, retail native in `0x100716190`",
    "SoftTargetTooltipInteract": "**same effect by Lua** as above",
    "gxAdapter": "**stock's** `ConsoleDevice_CVar.cpp`. Retail `0x102F3A580`. Which adapter is picked: read, not compared call by call",
    "UNIT_NAMEPLATES_ENABLE_STACKING": "**stream B's** retail's Lua setting, read in `NamePlateApi.cpp`",
}
HIDDEN = {
    "PROXY_ACCOUNT_COMPLETED_QUEST_FILTERING": "no warband on this realm",
    "housing": "no housing on this realm: section `HOUSING_SETTINGS_LABEL` in `kAbsentSettingSections`",
    "occludedSilhouettePlayer": "**not hidden any more**: the review's census is older than the pass in `Outline.cpp` (retail `0x101A05AC0`), and it is in no list of `kAbsentSettingVariables`; shown as retail",
    "empowerTapControls": "no empowered spells in 3.3.5",
    "PROXY_CENSOR_MESSAGES": "needs retail's realm",
    "PROXY_BLOCK_NEIGHBORHOOD_INVITES": "no housing",
    "toast": "Battle.net toasts: no Battle.net friends",
    "autoAcceptQuickJoinRequests": "no Quick Join",
    "discordDisplayName": "no Discord link",
    "assisted": "no assisted combat in 3.3.5: section `ASSISTED_COMBAT_LABEL`",
    "encounter": "no boss timeline data in 3.3.5: section `COMBAT_WARNINGS_LABEL`",
    "combatWarningsEnabled": "no boss warnings data in 3.3.5: section `COMBAT_WARNINGS_LABEL`",
    "externalDefensivesEnabled": "no such system in 3.3.5: section `EXTERNAL_DEFENSIVES_LABEL`",
    "PROXY_MOVIE_SUBTITLE_BACKGROUND_ALPHA": "hidden by retail unless a background is chosen; `S_accessibility` row",
    "gfx": "no such device feature in this D3D11 build (notch, low latency, ray tracing, VRS, physics, GPU features, threaded submit)",
    "Sound_EnablePetBattleMusic": "no pet battles in 3.3.5",
    "Sound_": "no boss warning system in 3.3.5: section `COMBAT_WARNINGS_LABEL`, which `AudioOverrides.lua:40` opens",
}


def rel(a):
    return ", ".join("`%s`" % x for x in a)


def verdict(cvar, retail, lua, ours):
    if cvar in OVERRIDES:
        return OVERRIDES[cvar]
    natives = (retail or {}).get("readers", []) + (retail or {}).get("hashReaders", [])
    if lua and not natives:
        return "**same Lua** retail's own bytes run here (`retail_game.py pack`)"
    if lua and natives and ours:
        return "**both** Lua the same; native reader on each side"
    if natives and ours:
        return "**reader on both sides**"
    if ours and not natives and not (retail or {}).get("found"):
        return "**stock's or ours** the name is in no retail string: Lua or data"
    if ours:
        return "**stock's** retail registers it from a table this tool does not resolve; 3.3.5's reader stays, the game's behaviour is 3.3.5's"
    if lua:
        return "**same Lua**"
    return "**read through a table** `Blizzard_CompactUnitFrameProfiles.lua` or a Lua setting names it without a quote at its reader"


def settings_doc(work):
    rows = json.load(open(os.path.join(work, "settings_table.json")))
    out = ["# Settings against retail, control to reader", "",
           "Generated by `pipeline/tools/retail_settings_docs.py`. **Nothing here was run in a client.**", "",
           "**What this shows and what it does not.** Each row names the option's control (retail's definition), the CVars its getter and setter name, retail's native readers (by the variable's object and hash in IDA) or Lua readers, and ours. A reader named on both sides says the option reaches code on both sides. Each native reader's test and what it gates was read on both sides (`docs/ledger/G.md`, G14), not every line of a function that merely passes through it. Retail's interface Lua is packed byte for byte, so a Lua reader is the same code.", "",
           "| Category | Option | CVar | Retail native | Retail Lua | Ours | Finding |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        cvar = r["cvar"]
        if not cvar:
            out.append("| %s | %s | none: `%s` | | | | **see `docs/ledger/G.md`, G16** |" % (r["category"], r["option"], r["variable"]))
            continue
        retail = r.get("retail") or {}
        natives = retail.get("readers", []) + retail.get("hashReaders", [])
        lua = [os.path.basename(x) for x in r.get("luaReaders", [])][:2]
        ours = [os.path.basename(x) for x in (r.get("oursUses") or r.get("oursQuoted") or [])][:2]
        out.append("| %s | %s | `%s` | %s | %s | %s | %s |" % (r["category"], r["option"], cvar, rel(natives[:3]), ", ".join(lua), ", ".join(ours), verdict(cvar, retail, lua, ours)))
    out += ["", "## Hidden options", "", "The 41 of `SETTINGS_REVIEW.md`, hidden because 3.3.5 has no system behind them. Each hidden in `Retail/Game/Hud/RealmLayout.cpp` or by retail's own shown predicate.", ""]
    out += ["- %s: %s" % (k, v) for k, v in HIDDEN.items()]
    with open(os.path.join(DOCS, "SETTINGS_RETAIL.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")
    print("settings rows", len(rows))


def bindings_doc(stock_xml, stock_wtf):
    retail = {}
    for base, _, files in os.walk(b.RETAIL):
        for f in files:
            path = os.path.join(base, f)
            if f.startswith("Bindings") and f.endswith(".xml") and not b.OLD.search(path) and "Glue" not in path and "WoWHack" not in f and "WoWLabs" not in f:
                for name, row in b.read_bindings(path).items():
                    retail.setdefault(name, row + (os.path.relpath(path, b.RETAIL),))
    keys = b.default_keys(open(retail_cdn.path(841796), encoding="utf-8", errors="replace").read())
    stock = b.read_bindings(stock_xml)
    stock_keys = b.default_keys(open(stock_wtf, encoding="utf-8", errors="replace").read())
    natives = b.known_names()
    globals_ = b.lua_globals()
    out = ["# Key bindings against retail and 3.3.5", "",
           "Generated by `pipeline/tools/retail_settings_docs.py`. **Nothing here was run in a client.** Findings are in `docs/ledger/G.md`, G17.", "",
           "Handler: `found` every identifier the body calls is one our C++ registers or retail's Lua defines; otherwise those not found, which are frames made in XML or locals, read by hand in G17. Saving is stock's for every row: `CGUIBindings::SaveBindings`, account data 2 and 3.", "",
           "| Action | Category | Retail key | 3.3.5 key | Handler |", "|---|---|---|---|---|"]
    for name, (a, body, path) in sorted(retail.items(), key=lambda kv: (kv[1][0].get("category", ""), kv[0])):
        calls = {c for c in re.findall(r"(?<![\w.:])([A-Za-z_]\w*)\s*\(", body) if c not in b.LUA_WORDS}
        tables = {c.split(".")[0] for c in re.findall(r"(?<![\w.:])([A-Za-z_]\w*)[.:]\w+", body)}
        missing = sorted(c for c in calls | tables if c not in natives and c not in globals_ and c not in ("keystate", "self", "math", "string", "_G"))
        debug = " (hidden, debug)" if a.get("debug") else ""
        out.append("| %s | %s | %s | %s | %s%s |" % (name, a.get("category", "").replace("BINDING_HEADER_", ""), " ".join("`%s`" % k for k in keys.get(name, [])), " ".join("`%s`" % k for k in stock_keys.get(name, [])), ("not found: " + ", ".join(missing)) if missing else "found", debug))
    out += ["", "## 3.3.5's actions retail has dropped", "", "| Action | 3.3.5 key |", "|---|---|"]
    for name in sorted(n for n in stock if n not in retail):
        out.append("| %s | %s |" % (name, " ".join("`%s`" % k for k in stock_keys.get(name, []))))
    with open(os.path.join(DOCS, "KEYBINDINGS_RETAIL.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")
    print("binding rows", len(retail), "dropped", sum(1 for n in stock if n not in retail))


if __name__ == "__main__":
    settings_doc(sys.argv[1])
    bindings_doc(sys.argv[2], sys.argv[3])
