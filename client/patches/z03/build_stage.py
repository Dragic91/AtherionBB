#!/usr/bin/env python3
"""Z03: assemble the patch-ZYBB content tree (stage/) from the reconstructed originals, the patch-A
originals, the carved pre-change members and the Bronzebeard AccountLogin.xml (realm-title lettering in the
logo slot; no own art since 0.2.1). Writes stage-manifest.tsv (path, sha256, size, source, origin).
Run with python3 -I from anywhere; build_mpq.sh runs it, validates and packs the archive."""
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
# The original login showed its logo in AccountLoginLogo (Project Ascension logo, 512x256 at CENTER+(0,220)).
# Bronzebeard version: the same slot shows the client's own Bronzebeard realm-title lettering
# (Data\patch-A.MPQ Interface\GLUES\RealmList\RealmTitles\Bronzebeard.blp, 1024x256; the launcher's
# `realm-title-bronzebeard` is the same BLP). The BLP stays in patch-A and is NOT shipped. No new art.
# TexCoords crop the BLP to its lettering (alpha bbox x 20..1012, y 64..178 px, +4 px margin = 16..1016 x 60..182);
# size keeps the slot's 2 px : 1 unit scale of AscensionLogo (1000x122 px -> 500x61 units), same anchor.
T = '\t'
logo = re.search(r'<Texture name="AccountLoginLogo" file="Interface\\Glues\\MainMenu\\AscensionLogo">.*?</Texture>', x, re.S)
assert logo and x.count('name="AccountLoginLogo"') == 1, 'logo element'
assert '<AbsDimension x="512" y="256"/>' in logo.group(0) and '<AbsDimension x="0" y="220"/>' in logo.group(0)
new_logo = ('<Texture name="AccountLoginLogo" file="Interface\\GLUES\\RealmList\\RealmTitles\\Bronzebeard">\n'
            + T * 7 + '<Size>\n' + T * 8 + '<AbsDimension x="500" y="61"/>\n' + T * 7 + '</Size>\n'
            + T * 7 + '<Anchors>\n' + T * 8 + '<Anchor point="CENTER">\n' + T * 9 + '<Offset>\n'
            + T * 10 + '<AbsDimension x="0" y="220"/>\n' + T * 9 + '</Offset>\n' + T * 8 + '</Anchor>\n'
            + T * 7 + '</Anchors>\n'
            + T * 7 + '<TexCoords left="0.015625" right="0.9921875" top="0.234375" bottom="0.7109375"/>\n'
            + T * 6 + '</Texture>')
x = x[:logo.start()] + new_logo + x[logo.end():]
# hide Ascension's dead community links (ascension.gg / socials were repurposed after the shutdown)
for name in ['AccountLoginFacebook', 'AccountLoginTwitter', 'AccountLoginYoutube', 'AccountLoginDiscord',
             'AccountLoginCommunityButton', 'AccountLoginManageAccountButton', 'AccountLoginJoinDiscordButton']:
    pat = re.compile(r'(<Button name="%s"[^>]*?)(\s*)>' % name)
    m = pat.search(x); assert m, name
    if 'hidden=' not in m.group(1):
        x = x[:m.start()] + m.group(1) + ' hidden="true">' + x[m.end():]
assert 'ConquestAzerothCore' not in x and 'Descension' not in x and 'BronzebeardLoginLogo' not in x
put('Interface\\GlueXML\\AccountLogin.xml', x.encode('utf-8'),
    'Bronzebeard version: Ascension AccountLogin.xml minus CoA ConquestLogo; logo slot = client realm-title lettering RealmTitles\\Bronzebeard (patch-A, not shipped); dead Ascension links hidden', 'client')

# 5. patch-A originals: 272 loading screens + Ascension logo, WotLK logo, loading bar
members = [l.strip() for l in open(f'{Z}/coa-members.txt', encoding='utf-8') if l.strip()]
want = [m for m in members if re.search(r'LOADINGSCREENS\\|Glues-WoW-WotLKLogo_AS|GLUES\\loading\.blp|MainMenu\\AscensionLogo', m, re.I)]
for m in want:
    put(m, read(ci_find(f'{Z}/fromA', m)), 'original: Data\\patch-A.MPQ (Ascension, pre-shutdown)', 'client')

# 6. P20 shop (docs/systems/P20-shop-spec.md 10.2, 13.2): Ascension's VanityStore.lua plus the Bronzebeard hunks of
#    client/patches/p20/vanitystore.py, and our own Bronzebeard_Shop addon (client/addons/Bronzebeard_Shop, in git).
import importlib.util
REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
_spec = importlib.util.spec_from_file_location('p20_vanitystore', os.path.join(REPO, 'client', 'patches', 'p20', 'vanitystore.py'))
_vs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_vs)
put('Interface\\AddOns\\Ascension_VanityCollection\\VanityStore.lua',
    _vs.patch(read(ci_find(COA, 'Interface/AddOns/Ascension_VanityCollection/VanityStore.lua'))),
    'reconstructed: Ascension member (patch-B 2026-06-24) plus the P20 hunks of client/patches/p20/vanitystore.py', 'client')
ADDON = os.path.join(REPO, 'client', 'addons', 'Bronzebeard_Shop')
toc = read(os.path.join(ADDON, 'Bronzebeard_Shop.toc'))
put('Interface\\AddOns\\Bronzebeard_Shop\\Bronzebeard_Shop.toc', toc, 'own: client/addons/Bronzebeard_Shop (git)', 'bronzebeard')
for entry in toc.decode('utf-8').splitlines():
    entry = entry.strip()
    if entry and not entry.startswith('#'):
        put('Interface\\AddOns\\Bronzebeard_Shop\\' + entry, read(os.path.join(ADDON, entry)),
            'own: client/addons/Bronzebeard_Shop (git)', 'bronzebeard')

# 7. P21 launcher auto-login (docs/systems/LAUNCHER.md 2.3.2): our own glue file client/glue/Bronzebeard_AutoLogin.lua
#    (git), loaded last from GlueXML.toc (it wraps AccountLogin_OnShow/OnHide and GlueDialog_Show).
put('Interface\\GlueXML\\Bronzebeard_AutoLogin.lua', read(os.path.join(REPO, 'client', 'glue', 'Bronzebeard_AutoLogin.lua')),
    'own: client/glue/Bronzebeard_AutoLogin.lua (git)', 'bronzebeard')
toc_i = next(i for i, r in enumerate(rows) if r[0] == 'Interface\\GlueXML\\GlueXML.toc')
toc_path = os.path.join(STAGE, 'Interface/GlueXML/GlueXML.toc')
glue_toc = read(toc_path)
nl = b'\r\n' if b'\r\n' in glue_toc else b'\n'
assert b'Bronzebeard_AutoLogin.lua' not in glue_toc
glue_toc = glue_toc.rstrip(b'\r\n') + nl + b'Bronzebeard_AutoLogin.lua' + nl
open(toc_path, 'wb').write(glue_toc)
r = rows[toc_i]
rows[toc_i] = (r[0], hashlib.sha256(glue_toc).hexdigest(), len(glue_toc), r[3] + '; plus Bronzebeard_AutoLogin.lua (P21)', r[4])

with open(f'{Z}/stage-manifest.tsv', 'w', encoding='utf-8', newline='\n') as f:
    for r in rows:
        f.write('\t'.join(map(str, r)) + '\n')
print('staged', len(rows), 'files;', sum(r[2] for r in rows), 'bytes; patch-A originals:', len(want))
