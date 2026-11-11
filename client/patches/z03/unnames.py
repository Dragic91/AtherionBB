#!/usr/bin/env python3
"""Inverse of CoA's apps/client-compat/patch_character_names.py (azerothcore-wotlk-coa 356aad0b2).
Reads CoA's patch-B members, undoes every documented replacement (each one must match exactly the
expected number of times), and writes the reconstructed Ascension members. The ChatFrame_SendTell body
that CoA replaced is taken from the next copy in the load order (Blizzard's patch-enUS-3 ChatFrame.lua),
because CoA's tool overwrote it wholesale; the caller checks that function against the stock copy."""
import sys, re, os

def rep(text, after, before, count=1):
    n = text.count(after)
    if n != count:
        raise ValueError(f'expected {count} x {after!r}, found {n}')
    return text.replace(after, before)

def untransform(path, text, stock_chat=None):
    if path.endswith(('GlueXML.toc', 'FrameXML.toc')):
        # CoA inserted the line; keep the original line ending style of the next line
        m = re.search(r'\.\.\\SharedXML\\Util\\CharacterNames\.lua(\r?\n)', text)
        if not m: raise ValueError('toc line missing')
        return text[:m.start()] + text[m.end():]
    if path.endswith('CharacterCreate.xml'):
        text = rep(text, 'name="CharacterCreateFirstNameLabel" inherits="GlueFontNormalSmall" text="COA_FIRST_NAME"',
                   'inherits="GlueFontHighlight" text="NAME"')
        return rep(text, 'CoACharacterNames.CreateCharacter(', 'CreateCharacter(CharacterCreateNameEdit:GetText(),', 2)
    if path.endswith('CharacterCreate.lua'):
        border = 'CharacterCreateNameEdit:SetBackdropBorderColor(backdropColor[1], backdropColor[2], backdropColor[3]);'
        text = rep(text, border + '\n\tCoACharacterNames.InitCreation()', border)
        color = 'CharacterCreateNameEdit:SetBackdropColor(backdropColor[4], backdropColor[5], backdropColor[6]);'
        text = rep(text, color + '\n\tCharacterCreateSecondNameEdit:SetBackdropColor('
                   'backdropColor[4], backdropColor[5], backdropColor[6]);', color, 2)
        text = rep(text, 'CoACharacterNames.CreateCharacter();', 'CreateCharacter(CharacterCreateNameEdit:GetText());')
        text = rep(text, 'CoACharacterNames.SetCreationName(PaidChange_GetName());',
                   'CharacterCreateNameEdit:SetText( PaidChange_GetName() );')
        return rep(text, 'CoACharacterNames.SetCreationName("");', 'CharacterCreateNameEdit:SetText("");')
    if path.endswith('GlueDialog.lua'):
        return rep(text, 'CoACharacterNames.CreateCharacter();', 'CreateCharacter(CharacterCreateNameEdit:GetText());')
    if path.endswith('CharacterSelect.xml'):
        text = rep(text, 'name="CharacterRenameEditBox" letters="25"', 'name="CharacterRenameEditBox" letters="12"')
        start = text.index('<EditBox name="CharacterRenameEditBox"')
        end = text.index('</EditBox>', start)
        block = rep(text[start:end], 'x="220" y="32"', 'x="130" y="32"')
        block = re.sub(r'<Scripts>\r?\n\s*<OnLoad>self:SetMaxBytes\(CoACharacterNames\.maxBytes\);</OnLoad>',
                       '<Scripts>', block, count=1)
        if 'CoACharacterNames' in block: raise ValueError('rename box')
        return text[:start] + block + text[end:]
    if path.endswith('NewCharacterSetupUtil.lua'):
        return rep(text, 'CoACharacterNames.Normalize(pendingCharacterName)', 'pendingCharacterName:firstUpper()')
    if path.endswith('GlobalOverwrites.lua'):
        return rep(text, 'player = CoACharacterNames.Normalize(player)', 'player = player:firstUpper()', 2)
    if path.endswith('ItemRef.lua'):
        return rep(text, 'SendWho(WHO_TAG_NAME..CoACharacterNames.Quote(name));', 'SendWho(WHO_TAG_NAME..name);')
    if path.endswith('ChatFrame.lua'):
        start = text.index('function ChatFrame_SendTell(name, chatFrame)')
        end = text.index('\nfunction ChatFrame_ReplyTell(', start)
        s0 = stock_chat.index('function ChatFrame_SendTell(name, chatFrame)')
        s1 = stock_chat.index('\nfunction ChatFrame_ReplyTell(', s0)
        text = text[:start] + stock_chat[s0:s1] + text[end:]
        text = rep(text, 'text = text.." "..CoACharacterNames.Quote(editBox:GetAttribute("tellTarget"));',
                   'text = text.." "..editBox:GetAttribute("tellTarget");')
        text = re.sub(r'local player, note = CoACharacterNames\.ExtractRecipient\(msg\);\r?\n\tif not player then return end',
                      'local player, note = strmatch(msg, "%s*([^%s]+)%s*(.*)");', text, count=1)
        hook = '''function ChatEdit_ExtractTellTarget(editBox, msg)
  if msg:match('^%s*"') then
    local name, message = CoACharacterNames.ExtractRecipient(msg:gsub("^%s+", ""))
    if not name or not msg:match('"%s') then return false end
    editBox:SetAttribute("tellTarget", name)
    editBox:SetAttribute("chatType", "WHISPER")
    editBox:SetText(message)
    ChatEdit_UpdateHeader(editBox)
    return true
  end'''
        text = rep(text, hook, 'function ChatEdit_ExtractTellTarget(editBox, msg)')
        return rep(text, 'MAX_CHARACTER_NAME_BYTES = CoACharacterNames.maxBytes;', 'MAX_CHARACTER_NAME_BYTES = 48;')
    if path.endswith('MailFrame.xml'):
        text = rep(text, 'name="SendMailNameEditBox" letters="25"', 'name="SendMailNameEditBox" letters="12"')
        start = text.index('<EditBox name="SendMailNameEditBox"')
        end = text.index('</EditBox>', start)
        block = rep(text[start:end], 'x="180" y="20"', 'x="109" y="20"')
        block = rep(block, 'x="60" y="-46"', 'x="105" y="-46"')
        block = re.sub(r'self:SetMaxBytes\(CoACharacterNames\.maxBytes\);\r?\n\s*self\.autoCompleteParams = AUTOCOMPLETE_LIST\.MAIL;',
                       'self.autoCompleteParams = AUTOCOMPLETE_LIST.MAIL;', block, count=1)
        return text[:start] + block + text[end:]
    if path.endswith('StaticPopup.lua'):
        for dialog in ('ADD_MUTE', 'ADD_TEAMMEMBER', 'ADD_GUILDMEMBER', 'ADD_RAIDMEMBER'):
            start = text.index(f'StaticPopupDialogs["{dialog}"] = {{')
            end = text.index('\n};', start)
            block = re.sub(r'maxLetters = CoACharacterNames\.maxLetters,\r?\n\tmaxBytes = CoACharacterNames\.maxBytes,',
                           'maxLetters = 12,', text[start:end], count=1)
            if block == text[start:end]: raise ValueError(dialog)
            text = text[:start] + block + text[end:]
        return text
    raise ValueError(path)

if __name__ == '__main__':
    src, out, stock_chat_path = sys.argv[1], sys.argv[2], sys.argv[3]
    stock_chat = open(stock_chat_path, encoding='utf-8-sig').read()
    for m in sys.argv[4:]:
        raw = open(os.path.join(src, m), 'rb').read()
        bom = raw.startswith(b'\xef\xbb\xbf')
        text = raw.decode('utf-8-sig')
        new = untransform(m, text, stock_chat)
        dst = os.path.join(out, m); os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, 'wb').write((b'\xef\xbb\xbf' if bom else b'') + new.encode('utf-8'))
        left = [l for l in new.splitlines() if 'CoACharacterNames' in l or 'SecondName' in l or 'COA_FIRST_NAME' in l]
        print(m, 'OK', len(raw), '->', len(new), 'leftover:', left[:5])
