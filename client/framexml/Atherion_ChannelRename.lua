-- Atherion: the realm-wide chat channel 1 is called "Atherion" since client 0.4.3 (ChatChannels.dbc, client and server;
-- client/patches/z03/atherion_dbc.py). Chat windows keep their channels by name in WTF\...\chat-cache.txt, so a
-- character whose windows were set up before 0.4.3 still lists "Ascension" there and would no longer show /1 in those
-- windows. This moves the old name to the new one in every chat window that has it.
-- The client only accepts a window channel it has already joined (AddChatWindowChannel), and the join of channel 1
-- completes after the saved windows are loaded: the new name is added first, the old one is removed only once the new
-- one is in the window, and the check repeats on the channel events until every window is done.
-- Our own code, shipped in Data\patch-ZYBB.MPQ as Interface\FrameXML\Atherion_ChannelRename.lua (last in FrameXML.toc).

local OLD, NEW = "Ascension", "Atherion"

local function hasChannel(frame, name)
    local upper = strupper(name)
    for _, value in pairs(frame.channelList) do
        if value and strupper(value) == upper then
            return true
        end
    end
    return false
end

local function migrate()
    if GetChannelName(NEW) == 0 then
        return    -- not joined yet: the window would refuse it, keep the old entry for now
    end
    for i = 1, NUM_CHAT_WINDOWS do
        local frame = _G["ChatFrame" .. i]
        if frame and frame.channelList and hasChannel(frame, OLD) then
            if not hasChannel(frame, NEW) then
                ChatFrame_AddChannel(frame, NEW)
            end
            if hasChannel(frame, NEW) then
                ChatFrame_RemoveChannel(frame, OLD)
            end
        end
    end
end

local watcher = CreateFrame("Frame")
watcher:RegisterEvent("UPDATE_CHAT_WINDOWS")
watcher:RegisterEvent("PLAYER_ENTERING_WORLD")
watcher:RegisterEvent("CHANNEL_UI_UPDATE")
watcher:RegisterEvent("CHAT_MSG_CHANNEL_NOTICE")
watcher:SetScript("OnEvent", migrate)
