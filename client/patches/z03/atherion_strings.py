#!/usr/bin/env python3
"""Atherion wording for the player-visible Ascension strings of GlobalStrings.dbc (no DBC change).

The Ascension client fills Lua globals from DBFilesClient\\GlobalStrings.dbc (key = field 2, enUS text = field 3) before
any GlueXML/FrameXML .toc file runs (Ascension's own TutorialExperience.lua relies on it: `X = X or "..."`). Many of
those strings name Ascension, ascension.gg, its support mail or its Discord (e.g. LOGIN_UNKNOWN_ACCOUNT: "... see
www.ascension.gg/support ..."). This module reads the DBC the client and server share (never written) and generates
Atherion_Strings.lua, a plain list of `KEY = "..."` assignments that build_stage.py appends to GlueXML.toc and
FrameXML.toc, so the same globals carry Atherion wording in both Lua states.

What changes (RULES, in order, on every key that is not in SKIP): links/addresses of ascension.gg and Discord become
"the Atherion website" (no dead URL is shown), "Ascension" becomes "Atherion"; the AIO addon framework name stays (PROTECT).
OVERRIDES holds our own full text where the rule output would read badly. SKIP: URL constants used by code
(LaunchURL), other realms' descriptions and the CoA game-mode texts (not shown on this realm).
No client text is stored in git: the generated file lives only in the stage (work tree).
  atherion_strings.py preview DBC OUT.txt     key, old and new text of every changed string (review)
Python 3, standard library only."""
import re, struct, sys

DBC_DEFAULT = '/home/bronzebeard/bb-runtime/run/data/dbc/GlobalStrings.dbc'
TERM = re.compile(r'ascension|discord', re.I)

SKIP = {
    # code URLs (LaunchURL / HTTP fetches), never printed
    'ACCOUNT_CREATE_URL', 'ACCOUNT_MESSAGE_BODY_NO_READ_URL', 'ACCOUNT_MESSAGE_BODY_URL', 'ACCOUNT_MESSAGE_HEADERS_URL',
    'ACCOUNT_MESSAGE_READ_URL', 'AUTH_BANNED_URL', 'AUTH_DB_BUSY_URL', 'AUTH_NO_TIME_URL', 'AUTH_PARENTAL_CONTROL_URL',
    'AUTH_SUSPENDED_URL', 'COMMUNITY_URL', 'LATEST_AGREEMENTS_URL', 'LATEST_EULA_URL',
    'LATEST_TERMINATION_WITHOUT_NOTICE_URL', 'LATEST_TOS_URL', 'MANAGE_ACCOUNT_URL', 'QUEUE_FCM_URL',
    'SCANDLL_URL_HACK', 'SCANDLL_URL_LAUNCHER_TXT', 'SCANDLL_URL_TROJAN', 'SCANDLL_URL_WIN32_SCAN_DLL',
    'SERVER_ALERT_BETA_URL', 'SERVER_ALERT_URL',
    # format strings coupled to code that opens ascension.gg / db.ascension.gg (feature itself is dead; left as is)
    'CONFIRM_OPEN_ASCENSION_URL', 'ASCENSIONDB_LINK', 'VIEW_ASCENSION_DB', 'OPEN_RECIPE_DB_URL',
    # other Ascension realms / Conquest of Azeroth mode texts: not shown for the Atherion (Warcraft Reborn) realm
    'AREA52_DESC', 'GRIZZLYHILLS_DESC', 'COA_PURCHASE_REQUIRED', 'COA_SHARE_BUILD_TOOLTIP', 'COA_IMPORT_BUILD_TOOLTIP',
    'COA_CA_TITLE', 'TOOLTIP_GAMEMODE11_TEXT', 'TOOLTIP_GAMEMODE11_TITLE', 'TOOLTIP_EXPANSION3_TITLE',
    # internal key names only (text is a placeholder or the key itself)
    'ASCENSION_FRIEND_META_NAME',
}

# names that stay: the AIO addon framework (an internal library name). Book/Path/Marks/Runes of Ascension and Ascension
# Spoils were kept until 0.4.2; the server rows now say Atherion (rev_20261130_01/02), so the client follows (0.4.3).
PROTECT = re.compile(r"Ascension AIO")

WEB = 'the Atherion website'
RULES = [
    (re.compile(r'<a href=["\'][^"\']*(?:ascension|discord)[^"\']*["\']>.*?</a>', re.I | re.S), WEB),
    (re.compile(r'support@ascension\.gg', re.I), WEB),
    (re.compile(r'#support-ticket on Discord or via email', re.I), 'the staff through'),
    (re.compile(r'\|c[0-9a-fA-F]{8}(?:https?://)?(?:www\.|db\.)?ascension\.gg[^|]*\|r', re.I), WEB),
    (re.compile(r'(?:https?://)?(?:www\.|db\.|api\.|launcher\.)?ascension\.gg(?:/[\w./?=%#-]*)?', re.I), WEB),
    (re.compile(r'(?:https?://)?discord\.(?:gg|com)/[\w/]+', re.I), WEB),
    (re.compile(r'\bthe Ascension Discord\b'), WEB),
    (re.compile(r'\bAscension Discord\b'), WEB),
    (re.compile(r'\bAscension Launcher\b'), 'Atherion launcher'),
    (re.compile(r'[\w.]+@ascension\.com', re.I), 'name@example.com'),
    (re.compile(r'\bAscension\b'), 'Atherion'),
]
SHOP = 'the Atherion Shop'   # the in-game shop (P20, Bronzebeard_Shop addon title "Atherion Shop", Donation Points)
# clean-up of rule output (exact phrases)
POSTFIX = [
    (':the Atherion website', ': the Atherion website'),
    ('on the Atherion website or by emailing the Atherion website', 'through the Atherion website'),
    ('refer to this the Atherion website', 'refer to the Atherion website'),
    ('check the Atherion website at: the Atherion website', 'check the Atherion website'),
    ('a message from the Atherion website', 'a message from Atherion'),
    ('the store at the Atherion website', SHOP), ('the shop at the Atherion website', SHOP),
    ('from the store on the Atherion website', 'from ' + SHOP), ('for Donation Points at the Atherion website', 'for Donation Points in ' + SHOP),
    ('or from the Atherion website', 'or from ' + SHOP),
    ('the Atherion website Web Builder', 'Atherion build planner'),
]

# own full text where the rules alone would read badly (the old text is only checked to still be what we expect)
OVERRIDES = {
    'ACCOUNT_NAME': 'Account Name',
    'LEVEL_SCALING_TEXT': 'Choose your leveling experience!|n|cffffffffYou can change this at any time by speaking with a '
                          'Destiny Weaver!|r',
    'CHAR_LOGIN_IN_PROGRESS': 'Entering Atherion',
    'CLIENT_CONVERTED_TITLE': 'Welcome to Atherion.',
    'CREDITS_WOW_CLASSIC': 'Credits',
    'WORLD_OF_WARCRAFT': 'Atherion',
    'ASCENSION_REALMS': 'Atherion',
    'WOW_ACCOUNTS': 'Atherion Accounts',
    'MENU_ABOUT': 'About Atherion...',
    'LOGIN_UNKNOWN_ACCOUNT_CALL': 'Contact Atherion Support',
    'AUTH_REJECT': 'Login unavailable - please contact the Atherion staff through the Atherion website.',
    'AUTH_LOCKED_ENFORCED': 'Your account was locked due to suspicious activity. Please contact the Atherion staff through the Atherion website.',
    'LOGIN_LOCKED_ENFORCED': 'Your account was locked due to suspicious activity. Please contact the Atherion staff through the Atherion website.',
    'GM_TICKET_UNAVAILABLE_ON_REALM': 'Tickets are currently disabled on this realm. Please contact the Atherion staff through the Atherion website.',
    # 0.4.12: Atherion has no Mentor System (no server handler for C_Tutorial mentors); every character joins the
    # Newcomers channel at login (ChatChannels.dbc, seen in game as "[2. Newcomers]")
    'HELPFRAME_GMTALK_ISSUE1_HEADER': 'The Newcomers Channel',
    'HELPFRAME_GMTALK_ISSUE1': 'Every character joins the Newcomers chat channel when logging in. New to Atherion? Ask your questions in the Newcomers channel (type /2 before your message), where other players and staff members are happy to help!',
    # 0.4.12: appearance changes after creation are paid character services (owner 2026-11-17), not free
    'CHAR_CREATE_CHANGE_ANY_TIME': 'Later changes are made at the Barber Shop or through character services.',
    'CHAR_CREATE_HELP_NEXT_BUTTON': 'You can go to the next step',
    'HELPFRAME_GMTALK_ISSUE3_HEADER': 'Atherion Website',
    'HELPFRAME_GMTALK_ISSUE3': 'Check the Atherion website for news and answers to common questions. Many players and staff members are happy to help!',
    'HELPFRAME_GMTALK_ISSUE2_HEADER': 'Browse the Atherion Website',
    'JOIN_DISCORD': 'Atherion Website',
    'OPEN_URL_DISCORD_S': 'Visit the Atherion website!',
    'PVP_POLICY_URL': '|cffffd200the Atherion website|r',
    'REALM_HELP_FRAME_URL': 'the Atherion website',
    'BUILD_CREATOR_WEAKAURAS_HINT': 'Share links to your WeakAuras!',
    'BUILD_CREATOR_LINK_ITEMS_HINT': 'Shift-click an item to share its link!',
    'BUILD_CREATOR_LINK_SPELLS_HINT': 'Shift-click a spell to share its link!',
    'BUG_REPORT_REMINDER_VERIFY_EMAIL': 'Remember to verify your email address on the Atherion website!',
    'GET_ADDONS_ON_LAUNCHER': 'Only use AddOns made for the Atherion client.\n\nIncompatible AddOns can cause framerate issues, crashes, or other problems.',
    'ADDON_ALLOW_UNKNOWN_TOOLTIP': 'Allows AddOns that are not known to be compatible to load.',
    'OPEN_WEB_STORE': 'Open the Atherion Shop',
    'CLICK_TO_OPEN_STORE': 'Click to open the Atherion Shop',
    'TIP_APPEARANCE_AVAILABLE_ON_WEB_STORE': 'This appearance is available in the Atherion Shop!',
    'VANITY_TOOLTIP': 'Deliver items from the Atherion Shop directly to your inventory anywhere, anytime.',
    'SCANDLL_MESSAGE_DOWNLOADING': 'Downloading the security scan',
    'SCANDLL_MESSAGE_ERROR': '|cFFFF0000The security scan failed to complete|r',
    'TUTORIAL_TITLE42': 'Welcome to Atherion!',
    'TUTORIAL61': 'This is a trial version of World of Warcraft. Some features are not available.',
    'CHAR_LOGIN_LOCKED_BY_MOBILE_AH': 'You cannot log in while using the remote auction house.',
    'AUTH_ALREADY_ONLINE': 'This character is still logged on. This should only take a minute. If you continue to have this issue for more than a few minutes, please contact the Atherion staff through the Atherion website.',
    'AUTH_BANNED': 'This account has been banned for violating the Terms of Use. Please contact the Atherion staff through the Atherion website for more information.',
    'AUTH_SUSPENDED': 'This account has been temporarily suspended for violating the Terms of Use.',
    'LOGIN_CONVERSION_REQUIRED': '<html><body><p align="CENTER">You must log in with an Atherion account name and password. To create an account, please visit the Atherion website.</p></body></html>',
    'HELPFRAME_ACCOUNT_ENDTEXT': 'For assistance with any issues like these, please contact the Atherion staff through |cffffd200the Atherion website|r.',
    'HELPFRAME_GMTALK_TEXT1': 'Atherion has a team of Game Masters who will help you with any issues you might have.\n\n|cffffd100For non-urgent or general game related questions|r, please try the following steps before contacting a Game Master.',
    'HELPFRAME_GMTALK_ISSUE2': 'The Atherion website has news and information about the game and is the best place to start with any question about Atherion.',
    'HELPFRAME_GMTALK_TEXT2': 'Additionally, we encourage all players to first look for information about their issue on |cffffd200the Atherion website|r, and to pay specific attention to the game policies posted there.',
    'HELPFRAME_TECHNICAL_BULLET_TITLE2': 'You may find that a solution for your issue has already been posted on the Atherion website.\n\nIf your technical issue is not addressed there, please contact the Atherion staff through the Atherion website.',
    'TOOLTIP_PROGRESSIVE_TEXT': 'On progressive realms, content is released over time.',
    'TUTORIAL42': 'To get started, you should begin a |cffffd200Quest|r.|n|nThere\'s a quest giver right in front of you. Tutorial tips will help you along the way.|n|nIf you still have questions, the Atherion website is the place to learn more about Atherion!',
}
# purchase hints that pointed at the Ascension web shop: own wording without a shop address
for _k in ('ALPHA_PURCHASE_REQUIRED', 'WOTLK_PURCHASE_REQUIRED', 'WCR_PURCHASE_REQUIRED'):
    OVERRIDES[_k] = 'This realm is not available for your account.\nPlease contact the Atherion staff through the Atherion website.'


def read_globalstrings(path):
    """GlobalStrings.dbc -> [(id, key, enUS text)] in record order"""
    b = open(path, 'rb').read()
    assert b[:4] == b'WDBC', path
    n, nf, rs, ss = struct.unpack_from('<4I', b, 4)
    S = b[20 + n * rs:]

    def s(off):
        return S[off:S.index(b'\0', off)].decode('utf-8')
    out = []
    for r in range(n):
        f = struct.unpack_from('<%dI' % nf, b, 20 + r * rs)
        out.append((f[0], s(f[2]), s(f[3])))
    return out


def reword(text):
    keep = {}

    def hold(m):
        tok = '\x00%d\x00' % len(keep)
        keep[tok] = m.group(0)
        return tok
    t = PROTECT.sub(hold, text)
    for rx, new in RULES:
        t = rx.sub(new, t)
    for tok, old in keep.items():
        t = t.replace(tok, old)
    t = t.replace('the the Atherion website', 'the Atherion website')
    for old, new in POSTFIX:
        t = t.replace(old, new)
    return t


def changes(dbc=DBC_DEFAULT):
    """-> [(key, old, new)] for every string whose Atherion wording differs"""
    rows = read_globalstrings(dbc)
    keys = {k for _, k, _ in rows}
    missing = [k for k in OVERRIDES if k not in keys]
    assert not missing, f'override keys not in GlobalStrings.dbc: {missing}'
    out = []
    for _, key, text in rows:
        if key in SKIP or not (TERM.search(text) or key in OVERRIDES):
            continue
        new = OVERRIDES.get(key) or reword(text)
        if new != text:
            assert not re.search(r'ascension\.gg|discord\.gg', new, re.I), (key, new)
            out.append((key, text, new))
    return out


def lua_quote(s):
    s = s.replace('\\', '\\\\').replace('"', '\\"').replace('\r', '\\r').replace('\n', '\\n')
    return '"' + s + '"'


def lua_bytes(dbc=DBC_DEFAULT):
    ch = changes(dbc)
    lines = ['-- Atherion: player-visible GlobalStrings.dbc texts reworded (client/patches/z03/atherion_strings.py).',
             '-- Loaded last from GlueXML.toc and FrameXML.toc; the DBC itself is unchanged.']
    for key, _, new in ch:
        assert re.match(r'^[A-Z][A-Z0-9_]*$', key), key
        lines.append(f'{key} = {lua_quote(new)}')
    return ('\r\n'.join(lines) + '\r\n').encode('utf-8'), ch


if __name__ == '__main__':
    if len(sys.argv) >= 4 and sys.argv[1] == 'preview':
        with open(sys.argv[3], 'w', encoding='utf-8') as f:
            for key, old, new in changes(sys.argv[2]):
                f.write(f'## {key}\n- {old}\n+ {new}\n\n')
        print(sys.argv[3], len(changes(sys.argv[2])), 'strings')
    else:
        sys.exit(__doc__)
