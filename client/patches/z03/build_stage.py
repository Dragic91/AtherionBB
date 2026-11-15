#!/usr/bin/env python3
"""Z03: assemble the patch-ZYBB content tree (stage/) from the reconstructed originals, the patch-A
originals, the carved pre-change members, our AccountLogin.xml (Atherion logo in the original logo slot since
0.4.0), the P20 shop and P21 auto-login parts and the Atherion art (step 8). Writes stage-manifest.tsv (path, sha256, size, source, origin).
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
# Atherion version (0.4.0; the owner renamed the realm 2026-11-15): the same slot with its original geometry (no
# TexCoords) shows our own Interface\Glues\MainMenu\AtherionLogo.blp, built from the owner's logo by
# brand/atherion/client/build_client_art.py as a 1024x512 BLP2 like AscensionLogo.blp (step 8 stages it).
# 0.2.1-0.3.0 showed the client's realm-title lettering RealmTitles\Bronzebeard (500x61 with TexCoords) here.
logo = re.search(r'<Texture name="AccountLoginLogo" file="Interface\\Glues\\MainMenu\\AscensionLogo">.*?</Texture>', x, re.S)
assert logo and x.count('name="AccountLoginLogo"') == 1, 'logo element'
assert '<AbsDimension x="512" y="256"/>' in logo.group(0) and '<AbsDimension x="0" y="220"/>' in logo.group(0)
assert 'TexCoords' not in logo.group(0)
new_logo = logo.group(0).replace(r'MainMenu\AscensionLogo"', r'MainMenu\AtherionLogo"')
x = x[:logo.start()] + new_logo + x[logo.end():]
# hide Ascension's dead community links (ascension.gg / socials were repurposed after the shutdown)
for name in ['AccountLoginFacebook', 'AccountLoginTwitter', 'AccountLoginYoutube', 'AccountLoginDiscord',
             'AccountLoginCommunityButton', 'AccountLoginManageAccountButton', 'AccountLoginJoinDiscordButton']:
    pat = re.compile(r'(<Button name="%s"[^>]*?)(\s*)>' % name)
    m = pat.search(x); assert m, name
    if 'hidden=' not in m.group(1):
        x = x[:m.start()] + m.group(1) + ' hidden="true">' + x[m.end():]
assert 'ConquestAzerothCore' not in x and 'Descension' not in x and 'BronzebeardLoginLogo' not in x
assert 'RealmTitles' not in x and r'MainMenu\AtherionLogo"' in x
# Atherion: the account box label. ACCOUNT_NAME is set at runtime to "Ascension Account Email or Username" (no
# plaintext member assigns it, Z03 section 7); the label shows our own literal text instead.
_lbl = '<FontString name="$parentLabel" inherits="GlueFontNormal" justifyH="CENTER" text="ACCOUNT_NAME">'
assert x.count(_lbl) == 1, 'account label'
x = x.replace(_lbl, _lbl.replace('text="ACCOUNT_NAME"', 'text="Account Name"'))
put('Interface\\GlueXML\\AccountLogin.xml', x.encode('utf-8'),
    'Atherion version: Ascension AccountLogin.xml minus CoA ConquestLogo; logo slot = own AtherionLogo.blp (original geometry); dead Ascension links hidden', 'client')

# 5. patch-A originals: 272 loading screens + Ascension logo, WotLK logo, loading bar
members = [l.strip() for l in open(f'{Z}/coa-members.txt', encoding='utf-8') if l.strip()]
want = [m for m in members if re.search(r'LOADINGSCREENS\\|Glues-WoW-WotLKLogo_AS|GLUES\\loading\.blp|MainMenu\\AscensionLogo', m, re.I)]
#    Atherion (0.4.0, owner: "logos ... placeholder" out): every loading screen of patch-A (also the 21 that CoA never
#    replaced, which the client otherwise shows from patch-A) gets the Atherion emblem in place of its banner logo
#    (loadscreens.py; only the changed DXT blocks are re-encoded); loading.blp (start-up picture) likewise
#    (loadscreens.splash); AscensionLogo.blp (still used by the extension-error screen) = our AtherionLogo.blp;
#    Glues-WoW-WotLKLogo_AS.blp = our emblem on a transparent canvas (build_client_art.wotlk_logo_image).
import importlib.util
_spec3 = importlib.util.spec_from_file_location('loadscreens', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'loadscreens.py'))
_ls = importlib.util.module_from_spec(_spec3)
_spec3.loader.exec_module(_ls)
_REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
_spec4 = importlib.util.spec_from_file_location('atherion_art0', os.path.join(_REPO, 'brand', 'atherion', 'client', 'build_client_art.py'))
_art0 = importlib.util.module_from_spec(_spec4)
_spec4.loader.exec_module(_art0)
_screens = _ls.process_all(log=lambda m: print('loadscreens:', m))
_ls_changed = sum(1 for d, _ in _screens.values() if d)
print('loadscreens: logo replaced in', _ls_changed, 'of', len(_screens), '; unchanged:',
      ', '.join(n for n, (d, _) in _screens.items() if not d))
staged_ls = set()
for m in want:
    low = m.lower()
    if 'loadingscreens\\' in low:
        name = m.split('\\')[-1]
        hit = [k for k in _screens if k.lower() == name.lower()]
        data, info = _screens[hit[0]] if hit else (None, {})
        staged_ls.add(name.lower())
        if data:
            put(m, data, 'Atherion: Data\\patch-A.MPQ loading screen, banner logo -> Atherion emblem (loadscreens.py)', 'client')
            continue
    elif low.endswith('glues\\loading.blp'):
        put(m, _ls.splash(_ls.emblem_rgba()), 'Atherion: Data\\patch-A.MPQ loading.blp, logo -> Atherion emblem (loadscreens.splash)', 'client')
        continue
    elif low.endswith('mainmenu\\ascensionlogo.blp'):
        put(m, _art0.blp_bytes(), 'own: AtherionLogo.blp under the AscensionLogo path (extension-error screen)', 'bronzebeard')
        continue
    elif low.endswith('glues-wow-wotlklogo_as.blp'):
        put(m, _art0.blp_bytes(image=_art0.wotlk_logo_image()), 'own: Atherion emblem, build_client_art.wotlk_logo_image', 'bronzebeard')
        continue
    put(m, read(ci_find(f'{Z}/fromA', m)), 'original: Data\\patch-A.MPQ (Ascension, pre-shutdown)', 'client')
for name, (data, info) in sorted(_screens.items()):
    if name.lower() not in staged_ls and data:
        put('Interface\\GLUES\\LOADINGSCREENS\\' + name, data,
            'Atherion: Data\\patch-A.MPQ loading screen (not in CoA patch-B), banner logo -> Atherion emblem (loadscreens.py)', 'client')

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

# 8. Atherion branding (owner 2026-11-15, docs/evidence/ATHERION-realm-client.txt).
#    (a) our own login / character-select logo, built from the committed PNG of the owner's logo (no client data);
#    (b) the realm card image key "Atherion" (authserver RealmCards.Image) needs Interface\Glues\RealmList\Atherion.blp:
#        a byte copy of the client's own RealmList\Bronzebeard.blp card art (patch-A), so the card keeps its art. There is
#        no RealmTitles\Atherion member on purpose: the card then prints the realm name "Atherion" in the client's
#        RealmTitleFont (GlueXML RealmList\Realm.lua SetTitle fallback), tinted like the old title.
#    (c) character select shows AtherionLogo instead of the Project Ascension logo (same 256x128 slot).
_spec2 = importlib.util.spec_from_file_location('atherion_art', os.path.join(REPO, 'brand', 'atherion', 'client', 'build_client_art.py'))
_art = importlib.util.module_from_spec(_spec2)
_spec2.loader.exec_module(_art)
put('Interface\\Glues\\MainMenu\\AtherionLogo.blp', _art.blp_bytes(),
    'own: brand/atherion/client/AtherionLogo.png (owner logo) via build_client_art.py', 'bronzebeard')
put('Interface\\Glues\\RealmList\\Atherion.blp', read(ci_find(f'{Z}/fromA', 'Interface/GLUES/RealmList/Bronzebeard.blp')),
    'original: Data\\patch-A.MPQ Interface\\GLUES\\RealmList\\Bronzebeard.blp, byte copy under the Atherion card image key', 'client')
cs_i = next(i for i, r in enumerate(rows) if r[0] == 'Interface\\GlueXML\\CharacterSelect.xml')
cs_path = os.path.join(STAGE, 'Interface/GlueXML/CharacterSelect.xml')
cs = read(cs_path)
old_cs = rb'<Texture name="CharacterSelectLogo" file="Interface\Glues\MainMenu\AscensionLogo">'
assert cs.count(old_cs) == 1, 'CharacterSelectLogo'
cs = cs.replace(old_cs, old_cs.replace(b'AscensionLogo', b'AtherionLogo'))
open(cs_path, 'wb').write(cs)
r = rows[cs_i]
rows[cs_i] = (r[0], hashlib.sha256(cs).hexdigest(), len(cs), r[3] + '; CharacterSelectLogo = AtherionLogo (Atherion)', r[4])

with open(f'{Z}/stage-manifest.tsv', 'w', encoding='utf-8', newline='\n') as f:
    for r in rows:
        f.write('\t'.join(map(str, r)) + '\n')
print('staged', len(rows), 'files;', sum(r[2] for r in rows), 'bytes; patch-A originals:', len(want))
