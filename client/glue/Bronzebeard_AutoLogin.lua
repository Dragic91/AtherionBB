-- Atherion launcher automatic login (P21, docs/systems/LAUNCHER.md §2.3.2). Our own code, shipped in
-- Data\patch-ZYBB.MPQ as Interface\GlueXML\Bronzebeard_AutoLogin.lua and loaded after AccountLogin.lua
-- (client/patches/z03/build_stage.py appends it to GlueXML.toc).
--
-- On Play the launcher writes WTF\Config.wtf:
--     SET accountName "<ACCOUNT>"           the account the launcher is signed in with
--     SET accountList "BBLT1:<TICKET>[:E]"  a one-time login ticket (single use, account bound, a few minutes)
-- This file reads the ticket once at glue load and clears the CVar with SetCVar, so it is never saved back. When the
-- login screen is up and has settled it logs in exactly as a player does: the account goes into the account box, the
-- ticket into the password box, "Remember Password" is switched off, "Remember Account Name" on, and the Login
-- button's own AccountLogin_Login() runs (the Ascension client logs in through ConnectToServer, which reads those
-- boxes; it has no working DefaultServerLogin and ignores a connect made while the screen is still opening).
-- A refused or expired ticket ends in the client's own error dialog with the account filled in and an empty password
-- box: the player types the password. ":E" = launcher setting "Enter the last character".

local PREFIX = "BBLT1:"
local SETTLE = 1.0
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

local account = GetCVar("accountName")
if not account or account == "" then
    ticket = nil
end

local inFlight = false
local runner = CreateFrame("Frame")
runner:Hide()

local function forgetTicket()
    if inFlight then
        inFlight = false
        AccountLoginPasswordEdit:SetText("")
    end
end

local shownAt
runner:SetScript("OnUpdate", function(self)
    if not ticket or not AccountLogin:IsShown() then
        self:Hide()
        return
    end
    if not AccountLoginUI:IsShown() or GlueDialog:IsShown() then
        shownAt = nil
        return
    end
    shownAt = shownAt or GetTime()
    if GetTime() - shownAt < SETTLE then
        return
    end
    self:Hide()
    local t = ticket
    ticket = nil
    AccountLoginAccountEdit:SetText(account)
    AccountLoginPasswordEdit:SetText(t)
    t = nil
    AccountLoginSavePassword:SetChecked(0)
    AccountLoginSaveAccountName:SetChecked(1)
    inFlight = true
    AccountLogin_Login()
end)

local origOnShow = AccountLogin_OnShow
function AccountLogin_OnShow(self)
    if ticket then
        HAS_AUTO_LOGGED_IN = true
    end
    origOnShow(self)
    if inFlight then
        forgetTicket()
        AccountLoginAccountEdit:SetText(account)
        AccountLogin_FocusPassword()
    end
    if ticket then
        shownAt = nil
        runner:Show()
    end
end

local origOnHide = AccountLogin_OnHide
function AccountLogin_OnHide(self)
    forgetTicket()
    return origOnHide(self)
end

-- A refused login shows an error dialog on the login screen: the dead ticket leaves the password box.
local origShow = GlueDialog_Show
function GlueDialog_Show(which, text, data)
    if inFlight and which ~= "CANCEL" and AccountLogin:IsShown() then
        forgetTicket()
        AccountLogin_FocusPassword()
    end
    return origShow(which, text, data)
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
