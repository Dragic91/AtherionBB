-- Bronzebeard launcher automatic login (P21, docs/systems/LAUNCHER.md §2.3.2). Our own code, shipped in
-- Data\patch-ZYBB.MPQ as Interface\GlueXML\Bronzebeard_AutoLogin.lua and loaded after AccountLogin.lua
-- (client/patches/z03/build_stage.py appends it to GlueXML.toc).
--
-- Channel: on Play the launcher writes WTF\Config.wtf
--     SET accountName "<ACCOUNT>"
--     SET accountList "BBLT1:<TICKET>[:E]"
-- accountList is the stock CVar behind GetSavedAccountList()/SetSavedAccountList() (the remembered list of
-- Battle.net game accounts; a 3.3.5a realm without Battle.net never fills it). This file reads it once at glue
-- load, clears it at once with SetCVar so the ticket is never saved back, hides the account/password frame and
-- calls the stock DefaultServerLogin(account, ticket). The launcher also scrubs the line from Config.wtf once
-- the game has started (at the latest after 60 s). The ticket is single use and valid for 60 s; it is never
-- shown, printed or kept in a global.
-- Failure (expired ticket, server down, cancelled) brings back the normal login screen with a message.
-- ":E" = the launcher setting "Enter the last character": press Enter World once at character select.

local PREFIX = "BBLT1:"
local ticket, enterWorld

do
    local value = GetCVar("accountList")
    if type(value) == "string" and string.sub(value, 1, #PREFIX) == PREFIX then
        SetCVar("accountList", "")
        local t, flags = string.match(string.sub(value, #PREFIX + 1), "^([A-Z2-7]+):?([A-Z]*)$")
        if t and #t == 26 then
            ticket = t
            enterWorld = flags == "E"
        end
    end
    value = nil
end

BB_AUTOLOGIN_FAILED = "Automatic login failed%s\n\nThe launcher's one-time login was not accepted or the server could not be reached. Log in with your password."

local function failed(reason)
    if reason and reason ~= "" then
        return string.format(BB_AUTOLOGIN_FAILED, ":\n" .. reason)
    end
    return string.format(BB_AUTOLOGIN_FAILED, ".")
end

local active = false        -- a launcher login is in progress
local started = 0
local quietSince = nil
local watch = CreateFrame("Frame")
watch:Hide()

local function restore(message)
    if not active then
        return
    end
    active = false
    watch:Hide()
    AccountLoginUI:Show()
    if message then
        GlueDialog_Show("OKAY", message)
    end
end

-- The login screen comes back on any failure dialog while the launcher login runs.
local origShow = GlueDialog_Show
function GlueDialog_Show(which, text, data)
    if active and which ~= "CANCEL" and AccountLogin:IsShown() then
        active = false
        watch:Hide()
        AccountLoginUI:Show()
        return origShow("OKAY", failed(text), data)
    end
    return origShow(which, text, data)
end

-- A failure can also arrive as an update of the open status dialog (new text, OKAY button).
GlueDialog:HookScript("OnEvent", function(_, event, text, button)
    if active and event == "UPDATE_STATUS_DIALOG" and button == OKAY and text and text ~= "" and AccountLogin:IsShown() then
        active = false
        watch:Hide()
        AccountLoginUI:Show()
        GlueDialogText:SetText(failed(text))
    end
end)

-- Watchdog: no status dialog for 2 s while still on the login screen (cancelled, dropped) or 45 s without
-- reaching the realm list → normal login screen.
watch:SetScript("OnUpdate", function()
    if not active then
        watch:Hide()
        return
    end
    local now = GetTime()
    if not AccountLogin:IsShown() then
        active = false
        watch:Hide()
        return
    end
    if GlueDialog:IsShown() then
        quietSince = nil
    else
        quietSince = quietSince or now
        if now - quietSince > 2 and now - started > 3 then
            restore(failed())
            return
        end
    end
    if now - started > 45 then
        CancelLogin()
        restore(failed())
    end
end)

local origOnShow = AccountLogin_OnShow
function AccountLogin_OnShow(self)
    origOnShow(self)
    if not ticket then
        return
    end
    local account = GetCVar("accountName")
    local t = ticket
    ticket = nil
    if not account or account == "" or not AccountLoginUI:IsShown() then
        return -- EULA/TOS or the extension check owns the screen; the ticket simply expires
    end
    AccountLoginUI:Hide()
    AccountLoginPasswordEdit:SetText("")
    active = true
    started = GetTime()
    quietSince = nil
    watch:Show()
    DefaultServerLogin(account, t)
    t = nil
end

local origOnHide = AccountLogin_OnHide
function AccountLogin_OnHide(self)
    active = false
    watch:Hide()
    return origOnHide(self)
end

-- "Enter the last character": once, when the character list has arrived and Enter World is enabled.
if enterWorld then
    local enter = CreateFrame("Frame")
    local listedAt
    enter:RegisterEvent("CHARACTER_LIST_UPDATE")
    enter:SetScript("OnEvent", function()
        listedAt = GetTime()
    end)
    enter:SetScript("OnUpdate", function(self)
        if not listedAt or GetTime() - listedAt < 0.5 then
            return
        end
        self:SetScript("OnUpdate", nil)
        self:UnregisterAllEvents()
        enterWorld = false
        if CharacterSelect:IsShown() and GetNumCharacters() > 0 and CharSelectEnterWorldButton:IsEnabled() then
            CharSelectEnterWorldButton:Click()
        end
    end)
end
