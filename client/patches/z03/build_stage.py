#!/usr/bin/env python3
"""Z03: assemble the patch-ZYBB content tree (stage/) from the reconstructed originals, the patch-A
originals, the carved pre-change members, our AccountLogin.xml (Atherion logo in the original logo slot since
0.4.0), the P20 shop and P21 auto-login parts, the Atherion art (step 8) and the Atherion wording of player-visible
Ascension text (step 9, 0.4.2) and the Atherion wording of the client-drawn DBC texts (step 10, 0.4.3: GameTips,
Startup_Strings, Achievement, Achievement_Criteria, ChatChannels; the same tables go to the server DataDir). Writes stage-manifest.tsv (path, sha256, size, source, origin).
The GlobalStrings.dbc read by step 9 (never written) is BB_GLOBALSTRINGS_DBC or atherion_strings.DBC_DEFAULT.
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
# (d) 0.4.5 (owner 2026-11-17, "in game it still shows the Ascension logo"): the Path to Ascension micro button's three
#     textures carry Project Ascension's round logo. Same frame (patch-A original, resized x4), crest in the disc.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from blp2png import load_blp
for _st in ('Up', 'Down', 'Disabled'):
    _rel = f'Interface/BUTTONS/UI-MicroButton-Ascension-{_st}.blp'
    put(_rel.replace('/', '\\'), _art.blp_bytes(image=_art.micro_button_image(load_blp(ci_find(f'{Z}/fromA', _rel)), _st)),
        f'own: owner crest in the Data\\patch-A.MPQ micro button frame ({_st}), build_client_art.micro_button_image', 'client')
put('Interface\\Glues\\RealmList\\Atherion.blp', read(ci_find(f'{Z}/fromA', 'Interface/GLUES/RealmList/Bronzebeard.blp')),
    'original: Data\\patch-A.MPQ Interface\\GLUES\\RealmList\\Bronzebeard.blp, byte copy under the Atherion card image key', 'client')
cs_i = next(i for i, r in enumerate(rows) if r[0] == 'Interface\\GlueXML\\CharacterSelect.xml')
cs_path = os.path.join(STAGE, 'Interface/GlueXML/CharacterSelect.xml')
cs = read(cs_path)
old_cs = rb'<Texture name="CharacterSelectLogo" file="Interface\Glues\MainMenu\AscensionLogo">'
assert cs.count(old_cs) == 1, 'CharacterSelectLogo'
cs = cs.replace(old_cs, old_cs.replace(b'AscensionLogo', b'AtherionLogo'))
# 0.4.2: the emblem fills its texture's full height (Ascension's plaque had ~10 % clear rows above it), so at the
# original TOPLEFT (3,-7) its top spike sat 8 units from the screen edge; (3,-18) gives the same clearance as before
_csm = re.search(rb'(<Texture name="CharacterSelectLogo".*?)<AbsDimension x="3" y="-7"/>(.*?</Texture>)', cs, re.S)
assert _csm and b'<AbsDimension x="256" y="128"/>' in _csm.group(1), 'CharacterSelectLogo anchor'
cs = cs[:_csm.start()] + _csm.group(1) + b'<AbsDimension x="3" y="-18"/>' + _csm.group(2) + cs[_csm.end():]
open(cs_path, 'wb').write(cs)
r = rows[cs_i]
rows[cs_i] = (r[0], hashlib.sha256(cs).hexdigest(), len(cs), r[3] + '; CharacterSelectLogo = AtherionLogo (Atherion), anchor y -7 -> -18 (0.4.2)', r[4])

# 9. Atherion wording (0.4.2, owner 2026-11-16: "all ascension names in game to be changed to our server"). Only
#    player-visible text changes; frame/variable/addon/event names, quest-title match patterns and game-content names
#    that are also server item/quest/currency names (Book/Path/Marks/Runes of Ascension) stay. Every edit is an exact
#    substring replacement with an expected count, so a changed base file stops the build instead of silently missing.
def _staged(rel):
    i = next((i for i, r in enumerate(rows) if r[0].lower() == rel.lower()), None)
    return i, (read(os.path.join(STAGE, rows[i][0].replace('\\', '/'))) if i is not None else None)


def reword(rel, edits, why):
    """apply [(old, new, count)] to the staged file (if staged) or the CoA patch-B member, and stage the result"""
    i, data = _staged(rel)
    src = data if data is not None else read(ci_find(COA, rel))
    out = src
    for old, new, n in edits:
        o, w = old.encode('utf-8'), new.encode('utf-8')
        assert out.count(o) == n, f'{rel}: expected {n}x {old[:60]!r}, found {out.count(o)}'
        out = out.replace(o, w)
    if i is None:
        put(rel, out, f'reconstructed: CoA patch-B member; Atherion wording: {why}', 'client')
    else:
        open(os.path.join(STAGE, rows[i][0].replace('\\', '/')), 'wb').write(out)
        r = rows[i]
        rows[i] = (r[0], hashlib.sha256(out).hexdigest(), len(out), r[3] + f'; Atherion wording: {why}', r[4])


# (a) GlobalStrings.dbc texts (login errors such as LOGIN_UNKNOWN_ACCOUNT "... www.ascension.gg/support ...", help
#     frame, tooltips): own Lua file, generated from the shared DBC by atherion_strings.py, loaded last in both tocs
_spec5 = importlib.util.spec_from_file_location('atherion_strings', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'atherion_strings.py'))
_as = importlib.util.module_from_spec(_spec5)
_spec5.loader.exec_module(_as)
_strings, _changed = _as.lua_bytes(os.environ.get('BB_GLOBALSTRINGS_DBC', _as.DBC_DEFAULT))
print('atherion_strings:', len(_changed), 'GlobalStrings.dbc texts reworded')
for _dir in ('GlueXML', 'FrameXML'):
    put(f'Interface\\{_dir}\\Atherion_Strings.lua', _strings,
        f'own: generated by client/patches/z03/atherion_strings.py from GlobalStrings.dbc ({len(_changed)} texts)', 'bronzebeard')
    _ti, _toc = _staged(f'Interface\\{_dir}\\{_dir}.toc')       # both tocs are staged by step 1
    assert _toc is not None and b'Atherion_Strings.lua' not in _toc
    _nl = b'\r\n' if b'\r\n' in _toc else b'\n'
    _toc = _toc.rstrip(b'\r\n') + _nl + b'Atherion_Strings.lua' + _nl
    open(os.path.join(STAGE, rows[_ti][0].replace('\\', '/')), 'wb').write(_toc)
    r = rows[_ti]
    rows[_ti] = (r[0], hashlib.sha256(_toc).hexdigest(), len(_toc), r[3] + '; plus Atherion_Strings.lua (Atherion wording)', r[4])

# (a2) 0.4.3: chat windows saved before the realm channel was renamed (ChatChannels.dbc, step 10) list it as
#      "Ascension"; our own client/framexml/Atherion_ChannelRename.lua moves them to "Atherion" (last in FrameXML.toc)
put('Interface\\FrameXML\\Atherion_ChannelRename.lua', read(os.path.join(REPO, 'client', 'framexml', 'Atherion_ChannelRename.lua')),
    'own: client/framexml/Atherion_ChannelRename.lua (git)', 'bronzebeard')
_ti, _toc = _staged('Interface\\FrameXML\\FrameXML.toc')
assert _toc is not None and b'Atherion_ChannelRename.lua' not in _toc
_nl = b'\r\n' if b'\r\n' in _toc else b'\n'
_toc = _toc.rstrip(b'\r\n') + _nl + b'Atherion_ChannelRename.lua' + _nl
open(os.path.join(STAGE, rows[_ti][0].replace('\\', '/')), 'wb').write(_toc)
r = rows[_ti]
rows[_ti] = (r[0], hashlib.sha256(_toc).hexdigest(), len(_toc), r[3] + '; plus Atherion_ChannelRename.lua', r[4])

# (b) literal player-visible strings in the Lua/XML/TOC members
reword('Interface\\GlueXML\\GlueExtensionError.lua', [
    ('title = "Allow Ascension files in your anti-virus"', 'title = "Allow Atherion files in your anti-virus"', 1),
    ('        atlas = "launcher-open-settings",\n', '', 1),          # pictures of the Ascension launcher
    ('        atlas = "launcher-repair",\n', '', 1),
    ('        atlas = "discord-support-ticket",\n', '', 1),
    ('title = "Open the Launcher Settings"', 'title = "Open the Atherion Launcher"', 1),
    ('body = "In your Ascension Launcher|nlocate the |cffffd100Settings Gear Icon|r|nin the top right corner"',
     'body = "Open the |cffffd100Atherion launcher|r"', 1),
    ('body = "|cff00d1ffExit the Game|r|n|nClick on Repair Client|n|nThe game will launch itself after the repair is complete."',
     'body = "|cff00d1ffExit the Game|r|n|nIn the launcher choose |cffffd100Repair Atherion|r|n|nThen start the game again."', 1),
    ('adding an exception for the Ascension Game Folder.', 'adding an exception for the Atherion game folder.', 1),
    ('and add the Ascension Game Folder|n|n3a) If you cannot find the Game Folder, on the launcher select the |cffffd100settings gear icon|r and click |cffffd100Open Game Directory|r|n|n4) Repair the client again.',
     'and add the Atherion game folder|n|n3a) The game folder is the folder that holds |cffffd100Ascension.exe|r|n|n4) Repair the client again.', 1),
    ('body = "Please visit our discord server at |cffffd100discord.gg/customwow|r|n|nFollow instructions in the |cffffd100#support-ticket|r channel to get help from our staff."',
     'body = "Please contact the Atherion staff through |cffffd100the Atherion website|r to get help."', 1),
], 'extension-error help panels (Atherion launcher, no Ascension launcher pictures, no Discord)')
reword('Interface\\SharedXML\\EscapeMenu.lua', [
    ('    self:AddButton(JOIN_DISCORD, EscapeMenuSection.Help, function()\n',
     '    --[==[ Atherion: no Discord invite (it pointed at discord.gg/customwow)\n    self:AddButton(JOIN_DISCORD, EscapeMenuSection.Help, function()\n', 1),
    ('            StaticPopup_Show("OPEN_URL_DISCORD", url, nil, url)\n        end\n    end, nil, true)\n',
     '            StaticPopup_Show("OPEN_URL_DISCORD", url, nil, url)\n        end\n    end, nil, true)\n    ]==]\n', 1),
], 'Join Discord button of the game menu removed')
reword('Interface\\AddOns\\Ascension_HelpUI\\HelpMenu\\HelpMenuTicketPanelMixin.lua', [
    ('element:SetText("https://discord.gg/customwow", "PTFontHighlightHuge"', 'element:SetText("the Atherion website", "PTFontHighlightHuge"', 1),
], 'help menu link text')
reword('Interface\\AddOns\\AscensionUI\\CharacterAdvancement\\CASpecListMixin.lua', [
    ('These can be bought for Donation Points at Ascension.gg/shop\\nor purchased from the Auction House',
     'These can be bought for Donation Points in the Atherion Shop\\nor purchased from the Auction House', 1),
], 'specialization hint')
_devtools = ('Ascension UI Development Tools are not enabled.', 'UI Development Tools are not enabled.')
reword('Interface\\FrameXML\\ChatFrame.lua', [_devtools + (3,),
    ('arg9:lower() == "ascension"', 'arg9:lower() == "atherion"', 1)],
    'dev-tools chat message; realm channel renamed Atherion in ChatChannels.dbc (step 10)')
reword('Interface\\SharedXML\\Dump.lua', [_devtools + (2,)], 'dev-tools chat message')
reword('Interface\\AddOns\\AscensionResources\\Core.lua', [
    ('"Configuration for Ascension\'s movable energy / rage bar."', '"Configuration for the movable energy / rage bar."', 1),
    ('"Reset Ascension Resources Profile"', '"Reset Atherion Resources Profile"', 1),
    ('AddToBlizOptions(Addon.Name, "Ascension Resources")', 'AddToBlizOptions(Addon.Name, "Atherion Resources")', 1),
], 'options panel name')
reword('Interface\\AddOns\\Ascension_NamePlates\\Ascension_NamePlates.lua', [
    ('"Ascension NamePlates"', '"Atherion NamePlates"', 2)], 'options panel name')
reword('Interface\\FrameXML\\Settings\\InterfaceOptions.lua', [
    ('InterfaceOptionsFrame_OpenToCategory("Ascension NamePlates")', 'InterfaceOptionsFrame_OpenToCategory("Atherion NamePlates")', 1),
], 'opens the renamed nameplate options panel')
reword('Interface\\AddOns\\Ascension_VanityCollection\\VanityStore.lua', [
    ('"Ascension Exclusives"', '"Atherion Exclusives"', 1)], 'shop category name')
# AddOn list: Ascension's gradient "Ascension" title prefix and "Ascension ..." notes (33 TOC files of patch-B)
_GRAD = '|cfffe8c00A|r|cffff9a35s|r|cffffa954c|r|cffffb771e|r|cffffc58dn|r|cffffd3a9s|r|cffffe2c5i|r|cfffff0e2o|r|cffffffffn|r'
_ntoc = 0
for _dp, _, _fs in os.walk(COA):
    for _f in sorted(_fs):
        if not _f.lower().endswith('.toc'):
            continue
        _rel = os.path.relpath(os.path.join(_dp, _f), COA).replace('/', '\\')
        _t = read(os.path.join(_dp, _f)).decode('utf-8')
        _ed = []
        for _ln in _t.splitlines():
            _new = _ln
            if _ln.startswith('## Title:') and _GRAD in _ln:
                _new = _ln.replace(_GRAD, '|cffff8c00Atherion|r').replace('|cffFFFFFFAscension NamePlates|r', '|cffFFFFFFNamePlates|r')
            elif _ln.startswith('## Notes:') and 'Ascension' in _ln and 'Path to Ascension' not in _ln:
                _new = _ln.replace('Ascension', 'Atherion')
            if _new != _ln:
                _ed.append((_ln, _new, 1))
        if _ed:
            reword(_rel, _ed, 'AddOn list title/notes')
            _ntoc += 1
print('atherion wording: AddOn TOC titles/notes changed in', _ntoc, 'files')
# 0.4.6 (owner 2026-11-17, Trials > Rewards): the store choice button above the list read its label once in OnLoad,
# before the server's store type list (SMSG 0x6BD at login) arrives, so it stayed blank. Refresh both labels on show.
reword('Interface\\AddOns\\Ascension_ChallengesUI\\Tabs\\ChallengesStoreTab.lua', [(
    '''function ChallengesStoreTabMixin:OnShow()
    CustomVendorMixin.OnShow(self)''',
    '''function ChallengesStoreTabMixin:OnShow()
    local trialMasterStoreName = C_CustomStore.GetCustomStoreTypeInfo(Enum.CustomStores.TrialMasters)
    if trialMasterStoreName then self.StoreButtonLayout.TrialMasterButton:SetText(trialMasterStoreName) end
    local buildMasterStoreName = C_CustomStore.GetCustomStoreTypeInfo(Enum.CustomStores.BuildMasters)
    if buildMasterStoreName then self.StoreButtonLayout.BuildMasterButton:SetText(buildMasterStoreName) end
    CustomVendorMixin.OnShow(self)''', 1)], 'Rewards store button label refreshed on show')
# 0.4.7: in game the label was still blank after the OnShow refresh (checked 2026-11-17); UpdatePage runs on every list
# draw (it sets the "1 / 1" page text), so the label is refreshed there as well.
reword('Interface\\AddOns\\Ascension_ChallengesUI\\Tabs\\ChallengesStoreTab.lua', [(
    '''function ChallengesStoreTabMixin:UpdatePage()''',
    '''function ChallengesStoreTabMixin:UpdatePage()
    local trialMasterLabel = C_CustomStore.GetCustomStoreTypeInfo(Enum.CustomStores.TrialMasters)
    if trialMasterLabel then self.StoreButtonLayout.TrialMasterButton:SetText(trialMasterLabel) end''', 1)],
    'Rewards store button label refreshed on page update')
# 0.4.8: still blank in game with the UpdatePage refresh; OnLoad now falls back to the store's name when the server's
# type list has not arrived yet (Enum.CustomStores.TrialMasters = 1, named by the server "Trial Master's Rewards").
reword('Interface\\AddOns\\Ascension_ChallengesUI\\Tabs\\ChallengesStoreTab.lua', [(
    '''    self.StoreButtonLayout.TrialMasterButton:SetText(trialMasterStoreName)''',
    '''    self.StoreButtonLayout.TrialMasterButton:SetText(trialMasterStoreName or "Trial Master's Rewards")''', 1)],
    'Rewards store button label falls back to the store name')
# 0.4.9 (owner 2026-11-17: "remove manastorm buttons"): Manastorm is off on Atherion (Ascension.Manastorm.Enable = 0),
# but the client still drew a greyed-out "The Manastorm" Group Finder tab, a Manastorm section in the character stats
# panel and a Manastorm filter in the vanity store. Saved stat-panel orders drop unknown sections (StatsPanel.lua).
reword('Interface\\FrameXML\\Ascension_LFG\\Ascension_PVE.lua', [(
    '\t\t{ name = "ManastormQueueFrame", loadOnDemand = Manastorm_LoadUI, label = "THE_MANASTORM", icon = '
    '"Interface\\\\LFGFrame\\\\lfgicon-arcanevaults", canUse = function() return C_LFG:CanUseManastorm() end },\n',
    '', 1)], 'Group Finder without the Manastorm tab')
reword('Interface\\FrameXML\\Ascension_CharacterFrame\\SidePanels\\StatsPanel.lua', [(
    '\t{\n\t\tcategory = "THE_MANASTORM",\n\t\tcollapsed = false,\n\t\tstats = {\n\t\t\t"HIGHEST_SOLO_MANASTORM",\n'
    '\t\t\t"HIGHEST_DUO_MANASTORM",\n\t\t\t"HIGHEST_TRIO_MANASTORM",\n\t\t\t"HIGHEST_GROUP_MANASTORM",\n\t\t}\n\t}\n',
    '', 1), ('\t"THE_MANASTORM",\n', '', 1)], 'stats panel without the Manastorm section')
reword('Interface\\AddOns\\Ascension_VanityCollection\\VanityStore.lua', [(
    '\t{ name = MANASTORM, checked = false },\n', '', 1)], 'vanity store without the Manastorm filter')
# 0.4.10 (owner 2026-11-17: "check all buttons everything", docs/systems/CLIENT-UI-AUDIT.md): entry points that lead
# to systems that are off or absent on Atherion. XML blocks are commented out (<!-- -->), Lua blocks wrapped in
# --[==[ ]==] or deleted; nothing that other code indexes is renumbered except the Trials tab row (see A2).
# A1 Character select > Esc menu: Manage Account / Community Site opened ascension.gg (AUTH_NO_TIME_URL, COMMUNITY_URL)
reword('Interface\\SharedXML\\EscapeMenu.lua', [(
    '    self:AddButton(MANAGE_ACCOUNT, EscapeMenuSection.Options, function()\n'
    '        LaunchURL(AUTH_NO_TIME_URL)\n'
    '    end)\n'
    '\n'
    '    self:AddButton(COMMUNITY_SITE, EscapeMenuSection.Options, function()\n'
    '        LaunchURL(COMMUNITY_URL)\n'
    '    end)\n',
    '', 1)], 'character-select menu without the ascension.gg Manage Account / Community Site buttons')
# A2 Trials: Custom Trials + Trial Builder tabs are greyed out (CONFIG_CHALLENGE_CREATOR_ENABLED = 0, D04 N/A-BB).
#    Tabs table and tab buttons go together: Gamemodes becomes tab 4 (PanelTemplates finds ChallengesFrameTab1..4).
#    The only OpenTab(4)/(5) callers live in the Custom Trials / Trial Builder frames, which can no longer be shown.
reword('Interface\\AddOns\\Ascension_ChallengesUI\\ChallengesUI.lua', [(
    '\t{ key = "CustomTrialsTab", check = TrialCreatorEnabled },\n'
    '\t{ key = "TrialEditorTab", check = TrialCreatorEnabled },\n',
    '', 1)], 'Trials window without the Trial Architect tabs')
reword('Interface\\AddOns\\Ascension_ChallengesUI\\ChallengesUI.xml', [
    ('            <Button name="$parentTab4" parentKey="Tab4" text="CUSTOM_TRIALS"',
     '            <!-- Atherion: no Trial Architect (CONFIG_CHALLENGE_CREATOR_ENABLED = 0)\n'
     '            <Button name="$parentTab4" parentKey="Tab4" text="CUSTOM_TRIALS"', 1),
    ('            <Button name="$parentTab6" parentKey="Tab6" text="GAMEMODES" inherits="CharacterFrameTabButtonTemplate" id="6">\n'
     '                <Anchors>\n'
     '                    <Anchor point="LEFT" relativeTo="$parentTab5" relativePoint="RIGHT" x="-16"/>\n',
     '            -->\n'
     '            <Button name="$parentTab4" parentKey="Tab4" text="GAMEMODES" inherits="CharacterFrameTabButtonTemplate" id="4">\n'
     '                <Anchors>\n'
     '                    <Anchor point="LEFT" relativeTo="$parentTab3" relativePoint="RIGHT" x="-16"/>\n', 1),
], 'Trials window without the Trial Architect tab buttons; Gamemodes is tab 4')
# A3 Vanity store: Seasonal Points counter (item 97397, not used on Atherion; spending it is refused by the server) and
#    the Seasonal filter (VanityCollection.dbc: 257 "Seasonal Reward" rows, no source on Atherion). The Azzar Faire
#    filter stays (581 rows, the Faire is restored; the items are earned there, the store price is 0, CA-12).
#    Filters are matched by flag, not by position.
reword('Interface\\AddOns\\Ascension_VanityCollection\\VanityStore.lua', [
    ('\t{ name = SEASONAL, flag = Enum.VanityCategory.Seasonal },\n', '', 1),
    ('\tOpenStoreCollectionToCategory(Enum.VanityCategory.Seasonal)\nend)\n',
     '\tOpenStoreCollectionToCategory(Enum.VanityCategory.Seasonal)\nend)\n'
     '-- Atherion: no Seasonal Points\n'
     'Store.SPCounter_BackgroundTexture:Hide()\nStore.SPCounter_Icon:Hide()\nStore.SPCounter_Text:Hide()\n'
     'Store.SPCounterHintButton:Hide()\n', 1),
], 'vanity store without Seasonal Points and the Seasonal filter')
# A4 Character Advancement: Share Build copied an ascension.gg/v2/builder link (CharacterAdvancementUtil.GetBuildWebURL)
reword('Interface\\AddOns\\Ascension_CharacterAdvancement\\CharacterAdvancement.xml', [
    ('                            <Button name="$parentShareBuildButton"',
     '                            <!-- Atherion: Share Build copied an ascension.gg build planner link\n'
     '                            <Button name="$parentShareBuildButton"', 1),
    ('                            </Button>\n\n                            <Button name="$parentImportBuildButton"',
     '                            </Button>\n                            -->\n\n                            <Button name="$parentImportBuildButton"', 1),
], 'Character Advancement without the ascension.gg Share Build button')
# A5 Slash commands: /db /database /web /wiki opened db.ascension.gg / ascension.gg; /wcroll is Wildcard (COA-ONLY)
reword('Interface\\FrameXML\\ChatFrame.lua', [
    ('SlashCmdList["ASCENSIONDATABASE"] = function(msg)\n',
     '--[==[ Atherion: /db, /database and /web opened db.ascension.gg and ascension.gg\n'
     'SlashCmdList["ASCENSIONDATABASE"] = function(msg)\n', 1),
    ('SlashCmdList["ASCENSIONWEB"] = function(msg)\n\tOpenAscensionURL("")\nend\n',
     'SlashCmdList["ASCENSIONWEB"] = function(msg)\n\tOpenAscensionURL("")\nend\n]==]\n', 1),
    ('SlashCmdList["ASCENSIONWIKI"] = function(msg)\n'
     '\tif string.isNilOrEmpty(msg) then\n'
     '\t\tOpenAscensionWikiURL("wiki")\n'
     '\t\treturn\n'
     '\tend\n'
     '\tOpenAscensionWikiURL("wiki/Special:Search?query="..msg:gsub("%s", "+").."&scope=internal&navigationSearch=true")\n'
     'end\n\n', '', 1),
    ('SlashCmdList["WCROLL"] = function()\n'
     '\tWildCardUtil.ShowRollDiceFromSlashCommand()\n'
     'end\n'
     'SLASH_WCROLL1 = "/wcroll"\n\n', '', 1),
], 'no /db, /database, /web, /wiki (Ascension websites) and no /wcroll (Wildcard)')
# A6 Key Bindings: "CoA Multicast Bindings" (6 rows) drive CoAMultiCastActionBarFrame, the CoA Necromancer summon bar
reword('Interface\\FrameXML\\Bindings.xml', [
    ('    <!-- CoA function key bindings -->\n',
     '    <!-- CoA function key bindings -->\n    <!-- Atherion: no CoA classes, so no CoA multicast bar\n', 1),
    ('        CoAMultiCastActionBarFrame:ActionButtonDown(6)\n        end\n    </Binding>\n',
     '        CoAMultiCastActionBarFrame:ActionButtonDown(6)\n        end\n    </Binding>\n    -->\n', 1),
], 'Key Bindings without the CoA Multicast section')
# B1 (applied 2026-11-17 while CoABugReport.Enable = 0; players report through the launcher Bugs page): Help > Bug Report and /bug, /bugreport, /reportbug lead
#    to a form whose submit the server answers "disabled" (CoABugReport.cpp Submit without ReportService)
reword('Interface\\AddOns\\Ascension_HelpUI\\HelpMenu\\HelpMenuMixin.lua', [(
    '\ttab = tabSystem:AddTab(BUG_REPORT, panelParent.BugReportPanel)\n\ttab:SetIcon("helpicon-bug")\n', '', 1)],
    'Help menu without Bug Report (server bug-report queue is off)')
reword('Interface\\FrameXML\\ChatFrame.lua', [(
    'SlashCmdList["BUGREPORT"] = function()\n'
    '\tAscensionHelpUI_LoadUI()\n'
    '\tBugReportFrame:SetShown(not BugReportFrame:IsShown())\n'
    'end\n\n', '', 1)], 'no /bug, /bugreport, /reportbug (server bug-report queue is off)')
# 0.4.11 (2026-11-18, docs/systems/CLIENT-UI-AUDIT.md C1, C3).
# C1 Help > Submit Feedback: SubmitGameFeedback() (Extensions.dll) sends CMSG 0x735 (rating, text); the core has no
#    handler or name for 0x735 and never sends SUBMIT_GAME_FEEDBACK_RESULT, so the feedback is dropped. Remove the tab
#    (OnTabSelected then compares against a nil id). Poll takes index 4 under the second divider; the divider is
#    shown only with the Poll tab, so it no longer hangs under Lost Item when there is no poll.
reword('Interface\\AddOns\\Ascension_HelpUI\\HelpMenu\\HelpMenuMixin.lua', [
    ('\ttab = tabSystem:AddTab(SUBMIT_FEEDBACK)\n\ttab:SetIcon("helpicon-suggestion")\n\tself.feedbackTabID = tab:GetTabID()\n',
     '', 1),
    ('        tabSystem:ShowTabID(self.pollTabID)\n',
     '        tabSystem:ShowTabID(self.pollTabID)\n        self.LeftInset.Divider2:Show() -- Atherion\n', 1),
    ('        tabSystem:HideTabID(self.pollTabID)\n',
     '        tabSystem:HideTabID(self.pollTabID)\n        self.LeftInset.Divider2:Hide() -- Atherion\n', 1),
], 'Help menu without Submit Feedback (no server handler for CMSG 0x735)')
# C3 Achievements: our own client/framexml/Atherion_AchievementCategories.lua hides the Brawler's Guild (15141) and
#    Felforged (80000) trees from the category list (Azzar Faire 2001 is shown since the Faire was restored;
#    hooksecurefunc; the secure, signed Blizzard_AchievementUI and the shared Achievement_Category.dbc stay
#    unchanged). Last in FrameXML.toc.
put('Interface\\FrameXML\\Atherion_AchievementCategories.lua',
    read(os.path.join(REPO, 'client', 'framexml', 'Atherion_AchievementCategories.lua')),
    'own: client/framexml/Atherion_AchievementCategories.lua (git)', 'bronzebeard')
_ti, _toc = _staged('Interface\\FrameXML\\FrameXML.toc')
assert _toc is not None and b'Atherion_AchievementCategories.lua' not in _toc
_nl = b'\r\n' if b'\r\n' in _toc else b'\n'
_toc = _toc.rstrip(b'\r\n') + _nl + b'Atherion_AchievementCategories.lua' + _nl
open(os.path.join(STAGE, rows[_ti][0].replace('\\', '/')), 'wb').write(_toc)
r = rows[_ti]
rows[_ti] = (r[0], hashlib.sha256(_toc).hexdigest(), len(_toc), r[3] + '; plus Atherion_AchievementCategories.lua', r[4])
# Leaving a vehicle (the Azzar Faire kart): our own client/framexml/Atherion_UnitFrameGuards.lua gives
#    UnitFrameEnergyBar_Update the no-class-mask guard UnitFrameRageBar_Update already has (UnitClassMask is nil for the
#    vehicle unit). UnitFrame.lua (patch-B) stays unchanged. Last in FrameXML.toc, after UnitFrame.lua.
put('Interface\\FrameXML\\Atherion_UnitFrameGuards.lua',
    read(os.path.join(REPO, 'client', 'framexml', 'Atherion_UnitFrameGuards.lua')),
    'own: client/framexml/Atherion_UnitFrameGuards.lua (git)', 'bronzebeard')
_ti, _toc = _staged('Interface\\FrameXML\\FrameXML.toc')
assert _toc is not None and b'Atherion_UnitFrameGuards.lua' not in _toc
_nl = b'\r\n' if b'\r\n' in _toc else b'\n'
_toc = _toc.rstrip(b'\r\n') + _nl + b'Atherion_UnitFrameGuards.lua' + _nl
open(os.path.join(STAGE, rows[_ti][0].replace('\\', '/')), 'wb').write(_toc)
r = rows[_ti]
rows[_ti] = (r[0], hashlib.sha256(_toc).hexdigest(), len(_toc), r[3] + '; plus Atherion_UnitFrameGuards.lua', r[4])
# Mythic+ dungeon list: C_Keystones.lua (patch-B) lists Wailing Caverns as LFG dungeon 2691, which LFGDungeons.dbc
#    (patch-M) lacks (it has the wings 3318 / 3319, as TimedDungeons.dbc), so the Weekly Keystone list stopped with a
#    nil fileName. Our own client/framexml/Atherion_KeystoneDungeons.lua maps 2691 to the wings and drops ids without
#    an LFGDungeons row. C_Keystones.lua stays unchanged. Last in FrameXML.toc, after Util\C_Keystones.lua.
put('Interface\\FrameXML\\Atherion_KeystoneDungeons.lua',
    read(os.path.join(REPO, 'client', 'framexml', 'Atherion_KeystoneDungeons.lua')),
    'own: client/framexml/Atherion_KeystoneDungeons.lua (git)', 'bronzebeard')
_ti, _toc = _staged('Interface\\FrameXML\\FrameXML.toc')
assert _toc is not None and b'Atherion_KeystoneDungeons.lua' not in _toc
_nl = b'\r\n' if b'\r\n' in _toc else b'\n'
_toc = _toc.rstrip(b'\r\n') + _nl + b'Atherion_KeystoneDungeons.lua' + _nl
open(os.path.join(STAGE, rows[_ti][0].replace('\\', '/')), 'wb').write(_toc)
r = rows[_ti]
rows[_ti] = (r[0], hashlib.sha256(_toc).hexdigest(), len(_toc), r[3] + '; plus Atherion_KeystoneDungeons.lua', r[4])

# 0.4.12 (2026-11-18, docs/systems/CLIENT-UI-AUDIT.md D1-D6).
# D1 Path to Atherion > "Mentor System" tab (Find a Mentor / Become a Mentor): the core has no mentor system (no
#    handler for the C_Tutorial mentor requests: QueryActiveMentors, ToggleMentorStatus, ...), so the lists stay empty
#    and the toggle never answers. The tab is not added (the hidden MentorPanel stays loaded, nothing else shows it);
#    the Keyword Appendix tab keeps working (categoryID -2). The objective list no longer marks "Getting Started" pages
#    with the mentor icon / "Completing this is required to become a Mentor." tooltip.
reword('Interface\\AddOns\\Ascension_PathToAscension\\PathToAscension.lua', [(
    '    local tab = self:AddTab(MENTOR_SYSTEM)\n'
    '    tab.categoryID = -1\n'
    '    tab:SetTextPadding(20)\n'
    '    self:SetTabEnabled(tab:GetTabID(), true)\n'
    '\n'
    '\n'
    '    tab = self:AddTab(PTA_KEYWORD_APPENDIX)\n',
    '    -- Atherion: no Mentor System tab (the server has no mentor system)\n'
    '    local tab = self:AddTab(PTA_KEYWORD_APPENDIX)\n', 1)], 'Path to Atherion without the Mentor System tab')
reword('Interface\\AddOns\\Ascension_PathToAscension\\PathObjectiveItemMixin.lua', [(
    '    self.isMentorTutorial = C_Tutorial.IsTutorialRequiredForMentorStatus(self.tutorialID)\n',
    '    self.isMentorTutorial = false -- Atherion: no Mentor System\n', 1)], 'no mentor requirement icon/tooltip')
# D5 Character creation > "Choose your starting experience": the cards are filled in OnLoad (TutorialExperience.xml is
#    loaded before Atherion_Strings.lua, which is last in GlueXML.toc), so the GlobalStrings rewording came too late and
#    the cards read "New to Ascension" / "Ascension Veteran". The two titles are set in this file itself; the third card's
#    Project Ascension "A" emblem (atlas regions ExperienceIconAscension / ...Highlight of TutorialAtlas /
#    TutorialAtlas_Icons, transparent around the emblem) points at our own crest textures (staged below).
reword('Interface\\GlueXML\\TutorialExperience.lua', [
    ('STARTING_EXPERIENCE_VETERAN = STARTING_EXPERIENCE_VETERAN or "New to Ascension"\n',
     'STARTING_EXPERIENCE_VETERAN = "New to Atherion" -- Atherion\n', 1),
    ('STARTING_EXPERIENCE_NO_TUT = STARTING_EXPERIENCE_NO_TUT or "Ascension Veteran"\n',
     'STARTING_EXPERIENCE_NO_TUT = "Atherion Veteran" -- Atherion\n'
     '-- Atherion: the veteran card shows the Atherion crest instead of the Project Ascension emblem\n'
     'AtlasInfo["ExperienceIconAscension"] = { "Interface\\\\Glues\\\\TutorialExperience\\\\AtherionExperienceIcon", 440, 440, 0, 1, 0, 1, false, false }\n'
     'AtlasInfo["ExperienceIconAscensionHighlight"] = { "Interface\\\\Glues\\\\TutorialExperience\\\\AtherionExperienceIconHighlight", 440, 440, 0, 1, 0, 1, false, false }\n', 1),
], 'starting-experience cards: Atherion titles and crest')
for _st, _hl in (('', False), ('Highlight', True)):
    put(f'Interface\\Glues\\TutorialExperience\\AtherionExperienceIcon{_st}.blp', _art.blp_bytes(image=_art.experience_icon_image(_hl)),
        'own: owner crest, brand/atherion/client/build_client_art.experience_icon_image', 'bronzebeard')
# D6 Character creation > Customize Your Appearance: "You can change these choices at any time!" (XML text, read at
#    load) implied free changes; appearance changes are paid character services on Atherion (owner 2026-11-17).
reword('Interface\\GlueXML\\CharacterCreate.lua', [
    ('CHAR_CREATE_HELP_NEXT_BUTTON = CHAR_CREATE_HELP_NEXT_BUTTON or "You can go to the next step\\n\\nYou can change these choices at any time"\n',
     'CHAR_CREATE_HELP_NEXT_BUTTON = "You can go to the next step" -- Atherion\n', 1),
    ('CHAR_CREATE_CHANGE_ANY_TIME = CHAR_CREATE_CHANGE_ANY_TIME or "You can change these choices at any time!"\n',
     'CHAR_CREATE_CHANGE_ANY_TIME = "Later changes are made at the Barber Shop or through character services." -- Atherion\n', 1),
], 'customize step without "change at any time" (character services are paid)')

# 10. Atherion wording of the texts the client draws from DBC tables itself (0.4.3: loading-screen tips, start-up
#     messages, achievement titles/descriptions/rewards, criteria, the realm chat channel). Text fields only (atherion_dbc.py); the same five
#     tables are written to the server DataDir by server/scripts/30-extract-data.sh (CLAUDE.md 3.3: same DBC set).
#     0.4.12 (D4): Tutorial.dbc also drops the Live realm column of the Path to Atherion pages in
#     atherion_dbc.HIDDEN_TUTORIALS (level 70 / Outland, Naxxramas, Manastorm, Wildcard, Hero-only, custom-class-only).
_spec6 = importlib.util.spec_from_file_location('atherion_dbc', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'atherion_dbc.py'))
_ad = importlib.util.module_from_spec(_spec6)
_spec6.loader.exec_module(_ad)
for _name, (_data, _ch, _kept) in _ad.tables(os.environ.get('BB_DBC_ORIGINAL', _ad.SRC_DEFAULT)).items():
    put(f'DBFilesClient\\{_name}.dbc', _data,
        f'own: text fields reworded by client/patches/z03/atherion_dbc.py ({len(_ch)} fields)', 'client')
    print('atherion_dbc:', _name, len(_ch), 'fields reworded')

# 11. CharBaseInfo.dbc without the CoA classes 12-32 (0.4.14): the random race/class pick on the creation screen has
#     30 slots and crashed on Troll's 31 classes (charbaseinfo.py). Same table in the server DataDir (30-extract-data.sh).
_spec7 = importlib.util.spec_from_file_location('charbaseinfo', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'charbaseinfo.py'))
_cb = importlib.util.module_from_spec(_spec7)
_spec7.loader.exec_module(_cb)
_cbdata, _cbbefore, _cbafter = _cb.table(os.environ.get('BB_DBC_ORIGINAL', _cb.SRC_DEFAULT))
put('DBFilesClient\\CharBaseInfo.dbc', _cbdata,
    f'own: classes 12-32 and duplicates dropped by client/patches/z03/charbaseinfo.py ({len(_cbbefore)} -> {len(_cbafter)} rows)', 'client')
print('charbaseinfo:', len(_cbbefore), '->', len(_cbafter), 'rows')

# 12. Atherion login scene (0.4.31, owner 2026-12-03 "use bfa or something screen", decision D-045): the Battle for
#     Azeroth login model behind our login UI. client/glue/Atherion_LoginScene.lua replaces patch-B's LoginScene.lua
#     (Ascension's flipbook scene, which also played a commercial band track); Inter (SIL OFL 1.1, client/fonts) for the
#     UI text; SoftShadow.blp from build_client_art.soft_shadow_image. The converted retail model, its skins, textures
#     and "Before the Storm" theme come from BB_RETAIL_LOGIN (outside git, D-045: extracted from the owner's retail
#     install with tools/retail-login and converted to M2 v264); they ship only in this private-feed patch.
#     Owner 2026-12-04 (D-047): "login screen bring back to old ... how ascension was keep our logo": off by default,
#     so patch-B's own LoginScene.lua (Ascension's scene and music) shows behind step 4's login (Atherion logo), as in
#     0.4.30. BB_LOGIN_SCENE=bfa stages the BfA scene again.
if os.environ.get('BB_LOGIN_SCENE', 'ascension') == 'bfa':
    put('Interface\\GlueXML\\LoginScene.lua', read(os.path.join(REPO, 'client', 'glue', 'Atherion_LoginScene.lua')),
        'own: client/glue/Atherion_LoginScene.lua (BfA scene + Atherion login UI)', 'bronzebeard')
    for _f in sorted(os.listdir(os.path.join(REPO, 'client', 'fonts'))):
        put('Fonts\\' + _f, read(os.path.join(REPO, 'client', 'fonts', _f)), 'third-party: Inter 4.1 (SIL OFL 1.1), renamed AtherionUI-*', 'bronzebeard')
    put('Interface\\Glues\\Atherion\\SoftShadow.blp', _art.blp_bytes(image=_art.soft_shadow_image()),
        'own: build_client_art.soft_shadow_image (login form backing)', 'bronzebeard')
    _RL = os.environ.get('BB_RETAIL_LOGIN', '/mnt/e/Bronzebeard/work/retail-extract/bfa')
    _RLM = os.path.join(_RL, 'interface', 'glues', 'models', 'ui_mainmenu_battleforazeroth')
    _rl_files = sorted(os.listdir(_RLM))
    assert read(os.path.join(_RLM, 'ui_mainmenu_battleforazeroth.m2'))[:8] == b'MD20\x08\x01\x00\x00', 'converted M2 v264 expected'
    for _f in _rl_files:
        put('Interface\\Glues\\Models\\UI_MainMenu_BattleForAzeroth\\' + _f, read(os.path.join(_RLM, _f)),
            'retail (D-045): BfA login scene, converted to M2 v264 by tools/retail-login', 'retail')
    put('Sound\\Music\\BattleForAzeroth\\mus_80_beforethestorm_maintitle.mp3',
        read(os.path.join(_RL, 'sound', 'music', 'battleforazeroth', 'mus_80_beforethestorm_maintitle.mp3')),
        'retail (D-045): BfA login theme', 'retail')
    print('login scene:', len(_rl_files), 'model files')
else:
    print('login scene: Ascension original (patch-B LoginScene.lua), Atherion logo')

with open(f'{Z}/stage-manifest.tsv', 'w', encoding='utf-8', newline='\n') as f:
    for r in rows:
        f.write('\t'.join(map(str, r)) + '\n')
print('staged', len(rows), 'files;', sum(r[2] for r in rows), 'bytes; patch-A originals:', len(want))
