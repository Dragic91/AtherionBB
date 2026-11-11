#!/usr/bin/env python3
"""Z03: assemble the patch-BB content tree (stage/) from the reconstructed originals, the patch-A
originals, the carved pre-change members and our own Bronzebeard login files. Writes stage-manifest.tsv
(path, sha256, size, source, origin). Run with python3 -I from anywhere."""
import os, re, shutil, hashlib, sys
Z = '/mnt/e/Bronzebeard/work/z03'
STAGE = f'{Z}/stage'
COA = f'{Z}/coa/patch-B'
rows = []

def put(rel, data, source, origin):
    dst = os.path.join(STAGE, rel.replace('\\', '/'))
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    open(dst, 'wb').write(data)
    rows.append((rel, hashlib.sha256(data).hexdigest(), len(data), source, origin))

def read(p):
    return open(p, 'rb').read()

def ci_find(root, rel):
    """case-insensitive lookup of rel under root"""
    cur = root
    for part in rel.replace('\\', '/').split('/'):
        hit = [e for e in os.listdir(cur) if e.lower() == part.lower()]
        if not hit:
            raise FileNotFoundError(rel)
        cur = os.path.join(cur, hit[0])
    return cur

def strip_block(data, marker):
    """cut CoA's appended block: everything from the '-- ----' rule that precedes `marker`"""
    i = data.index(marker)
    j = data.rfind(b'-- ----', 0, i)
    return data[:j].rstrip(b'\r\n') + (b'\r\n' if b'\r\n' in data[:j] else b'\n')

if os.path.exists(STAGE):
    shutil.rmtree(STAGE)

# 1. two-word-name hunks reversed + UIParent Manastorm hunk reversed (orig/, built by unnames.py / unuiparent.py)
for rel in ['Interface\\GlueXML\\GlueXML.toc', 'Interface\\FrameXML\\FrameXML.toc',
            'Interface\\GlueXML\\CharacterCreate.xml', 'Interface\\GlueXML\\CharacterCreate.lua',
            'Interface\\GlueXML\\GlueDialog.lua', 'Interface\\GlueXML\\CharacterSelect.xml',
            'Interface\\SharedXML\\Util\\NewCharacterSetupUtil.lua', 'Interface\\FrameXML\\Util\\GlobalOverwrites.lua',
            'Interface\\FrameXML\\ItemRef.lua', 'Interface\\FrameXML\\MailFrame.xml', 'Interface\\FrameXML\\StaticPopup.lua']:
    put(rel, read(ci_find(f'{Z}/orig', rel)), 'reconstructed: CoA member minus CoA two-word-name hunks (inverse of patch_character_names.py 356aad0b2)', 'client')
put('Interface\\FrameXML\\ChatFrame.lua', read(f'{Z}/orig/Interface/FrameXML/ChatFrame.lua'),
    'reconstructed: carved pre-2026-11-05 member (staff badges absent) minus two-word-name hunks; ChatFrame_SendTell from patch-enUS-3', 'client')
put('Interface\\FrameXML\\UIParent.lua', read(f'{Z}/orig/Interface/FrameXML/UIParent.lua'),
    'reconstructed: CoA member minus the Manastorm group-finder keybind hunk (build_keybind_patch.py OLD/NEW)', 'client')

# 2. Descension blocks cut (CoA appended them to the revision-7 member)
put('Interface\\GlueXML\\AccountLogin.lua', strip_block(read(f'{COA}/Interface/GlueXML/AccountLogin.lua'), b'Descension: Login-Schirm'),
    'reconstructed: CoA member minus appended Descension block', 'client')
put('Interface\\FrameXML\\DressUpFrame.lua', strip_block(read(f'{COA}/Interface/FrameXML/DressUpFrame.lua'), b'Descension: Hintergrund'),
    'reconstructed: CoA member minus appended Descension block', 'client')

# 3. Ascension originals carved from patch-B's unreferenced space (byte-exact pre-change members)
put('Interface\\AddOns\\Ascension_HelpUI\\BugReport\\BugReport.xml', read(f'{Z}/carved/carved_1308527.bin'),
    'original: orphaned pre-2026-10-23 member carved from patch-B.MPQ @1308527', 'client')
put('Interface\\AddOns\\Ascension_HelpUI\\BugReport\\BugReportFrameMixin.lua', read(f'{Z}/carved/carved_1311010.bin'),
    'original: orphaned pre-2026-10-23 member carved from patch-B.MPQ @1311010', 'client')

# 4. Bronzebeard login screen (our version of Ascension's AccountLogin.xml)
x = read(f'{COA}/Interface/GlueXML/AccountLogin.xml').decode('utf-8')
conq = re.search(r'\s*<Texture name="AccountLoginConquestLogo".*?</Texture>', x, re.S)
x = x[:conq.start()] + x[conq.end():]
old_logo = '<Texture name="AccountLoginLogo" file="Interface\\Glues\\MainMenu\\AscensionLogo">'
assert x.count(old_logo) == 1
x = x.replace(old_logo, '<Texture name="AccountLoginLogo" file="Interface\\Glues\\MainMenu\\BronzebeardLoginLogo.tga">')
# the realm-card art sits behind the frame (own ARTWORK layer, below the logo's OVERLAY layer),
# inside the frame window: frame 512x256 at CENTER+(0,220), window inset 24/20 units -> 464x216
T = '\t'
layer = '<Layer level="OVERLAY">\n' + T * 6 + '<Texture name="AccountLoginLogo"'
assert x.count(layer) == 1, 'logo layer'
art = ('<Layer level="ARTWORK">\n'
       + T * 6 + '<Texture name="AccountLoginBronzebeardArt" file="Interface\GLUES\RealmList\Bronzebeard">\n'
       + T * 7 + '<Size x="464" y="216"/>\n'
       + T * 7 + '<Anchors>\n'
       + T * 8 + '<Anchor point="CENTER" x="0" y="220"/>\n'
       + T * 7 + '</Anchors>\n'
       + T * 7 + '<TexCoords left="0.19" right="0.81" top="0.08" bottom="0.368"/>\n'
       + T * 6 + '</Texture>\n'
       + T * 5 + '</Layer>\n' + T * 5)
x = x.replace(layer, art + layer)
# hide Ascension's dead community links (ascension.gg / socials were repurposed after the shutdown)
for name in ['AccountLoginFacebook', 'AccountLoginTwitter', 'AccountLoginYoutube', 'AccountLoginDiscord',
             'AccountLoginCommunityButton', 'AccountLoginManageAccountButton', 'AccountLoginJoinDiscordButton']:
    pat = re.compile(r'(<Button name="%s"[^>]*?)(\s*)>' % name)
    m = pat.search(x); assert m, name
    if 'hidden=' not in m.group(1):
        x = x[:m.start()] + m.group(1) + ' hidden="true">' + x[m.end():]
assert 'ConquestAzerothCore' not in x and 'Descension' not in x
put('Interface\\GlueXML\\AccountLogin.xml', x.encode('utf-8'),
    'Bronzebeard version: Ascension AccountLogin.xml minus CoA ConquestLogo; logo = our frame+wordmark over the client Bronzebeard realm art; dead Ascension links hidden', 'own+client')
put('Interface\\Glues\\MainMenu\\BronzebeardLoginLogo.tga', read(f'{Z}/own/BronzebeardLoginLogo.tga'),
    'own art: tools/make_logo.py (Plus Jakarta Sans OFL, launcher mark)', 'own')

# 5. patch-A originals: 272 loading screens + Ascension logo, WotLK logo, loading bar
members = [l.strip() for l in open(f'{Z}/coa-members.txt', encoding='utf-8') if l.strip()]
want = [m for m in members if re.search(r'LOADINGSCREENS\\|Glues-WoW-WotLKLogo_AS|GLUES\\loading\.blp|MainMenu\\AscensionLogo', m, re.I)]
for m in want:
    put(m, read(ci_find(f'{Z}/fromA', m)), 'original: Data\\patch-A.MPQ (Ascension, pre-shutdown)', 'client')

with open(f'{Z}/stage-manifest.tsv', 'w', encoding='utf-8', newline='\n') as f:
    for r in rows:
        f.write('\t'.join(map(str, r)) + '\n')
print('staged', len(rows), 'files;', sum(r[2] for r in rows), 'bytes; patch-A originals:', len(want))
