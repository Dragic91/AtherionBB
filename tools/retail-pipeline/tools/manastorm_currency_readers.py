"""Every reader in our client that would show or check Bedlam Bullion's count, and how it must read the account's balance (0x07AE)
instead of the bags (design section 3, "Spending the account's currency"; round 11).

Bedlam Bullion (item 1297307, Ascension's CurrencyTypes 603) becomes an account balance (`atherion_run_account_currency`), not an item:
the character's bags never hold it, and the server sends the balance in 0x07AE at login and on change. So a reader that counts the
item in the bags (or in the currency token bag, slots 118-149) would answer 0. A reader is any function of our client that counts an item
or a currency, or reads a merchant item's extended cost; and every count call of the add-on's own Lua (and the Ascension FrameXML file
its CurrencyBar comes from). Each gets one verdict:

  yes, here          the seam: it answers an account currency's count from the 0x07AE balance (one helper, Retail-side, the
                     balance by item id)
  yes, here: known bits   a reader of the character's known-currency bits: it takes them with the ones 0x07AE's handler marks
                     known in the client (the server cannot set a bit for a currency no bag holds)
  through <seam>     it reaches the count only through a function that is a seam
  no                 it counts something Bullion can never be (a spell reagent, a quest item, ammo, honor, arena points, a bank or
                     guild-bank slot), or reads no count (a cost's required amount, the currency list's rows)

  python -I pipeline/tools/manastorm_currency_readers.py            writes docs/manastorm/data/client_account_currency_readers.tsv
  python -I pipeline/tools/manastorm_currency_readers.py --check    fails on a reader the committed table lacks, or a row the source no
                                                                    longer has
  python -I pipeline/tools/manastorm_currency_readers.py --check --mutate   the same with one committed row dropped (must fail)
"""
import argparse
import collections
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import paths  # noqa: E402
import manastorm_chain as mc  # noqa: E402
from manastorm_range_readers import enclosing  # noqa: E402

REPO = os.path.dirname(paths.ROOT)
SRC = os.path.join(REPO, "client", "WoW", "Source")
DATA = os.path.join(REPO, "docs", "manastorm", "data")
OUT = os.path.join(DATA, "client_account_currency_readers.tsv")
BULLION = 1297307

PATTERNS = (
    ("counts an item in the bags", re.compile(r"GetItemTypeCount\(")),
    ("finds an item of a type in the bags", re.compile(r"FindItemOfType\(")),
    ("counts an item with the bank or a virtual slot", re.compile(r"GetVirtualItemCount\(|CalculateItemCount\(")),
    ("reads a merchant item's extended cost", re.compile(r"g_itemExtendedCostDB\.GetRecord\(")),
    ("counts a currency (honor, arena points, the token bag)", re.compile(r"m_playerFieldHonorCurrency")),
    ("calls the game's count native", re.compile(r'(Native|NativeNumber|CallGame|Game|CallGameNative)\(L, "(GetItemCount|GetMerchantItemCostItem|'
                                                r'GetMerchantItemCostInfo)"')),
    ("calls C_Item.GetItemCount (Lua in C++)", re.compile(r"C_Item\.GetItemCount\(")),
    ("reads the currency list", re.compile(r"g_currencyTypesDB\.")),
    ("reads the known-currency bits", re.compile(r"m_playerFieldKnownCurrencies|SignalKnownCurrencyTypesUpdate\(")),
)
# The known-currency bits are the server's field (PLAYER_FIELD_KNOWN_CURRENCIES, Player.h:78), and the server cannot set the bit of a
# currency no bag holds: 0x07AE's handler marks an account currency known in the client (main's decision, design section 3), and every
# reader of the bits takes the client's marks with them
KNOWN = ("yes, here: known bits", "reads the character's known-currency bits: it takes them with the bits 0x07AE's handler marks known in "
                                  "the client (CurrencyTypes 603's bit 61), so the currency frame lists Bedlam Bullion")

SEAM_BAG = "CGBag_C::GetItemTypeCount"
SEAM_CURRENCY = "Quantity@CurrencyApi"
# the functions whose verdict is not their pattern's default
DIRECT = {
    SEAM_BAG: ("yes, here", "every bag count of the client: for an account currency's item (1297307) it answers 0x07AE's balance, since the "
                            "bags never hold it; Script_GetItemCount, the merchant's buy cursor, CanAffordMerchantItem and the add-on's "
                            "GetItemCount all reach it"),
    "Script_GetItemCount": ("through CGBag_C::GetItemTypeCount", "GetItemCount(item): the add-on's CurrencyBar, retail's merchant frame "
                                                                 "(its currency amounts) and every Lua count"),
    "Script_ShowMerchantSellCursor": ("through CGBag_C::GetItemTypeCount", "the merchant's buy cursor: BUY_ERROR_CURSOR when a cost item's "
                                                                           "count is short (the affordability check, MerchantFrame_Scripts.cpp:562)"),
    "Script_CanAffordMerchantItem": ("through CGBag_C::GetItemTypeCount", "retail's affordability (NativesApi.cpp): each cost item's count by "
                                                                          "the game's GetItemCount"),
    "Script_GetMerchantCurrencies": ("no", "lists the vendor's cost items (Bullion among them, by its item); the amount is read by GetItemCount "
                                           "in retail's Lua, through the bag seam"),
    "Script_GetMerchantItemCostItem": ("no", "the cost's item, texture and required count, not what the player has: Bullion's icon and price "
                                             "show unchanged (its Item row is appended: assets_dbc_collisions.tsv)"),
    "Script_GetMerchantItemCostInfo": ("no", "the cost's honor, arena points and number of items: no count of the player's"),
    "Script_GetMerchantItemInfo": ("no", "reads whether the cost is extended: no count"),
    "AddItemRequirementLines": ("no", "a merchant item's tooltip: arena rating and purchase group lines (the group by FindItemOfType of its "
                                      "items, never Bullion); no currency count"),
    "Script_SetMerchantCostItem": ("no", "the tooltip of a cost's item (the item itself, no count of the player's)"),
    SEAM_CURRENCY: ("yes, here", "the retail currency frame's count (C_CurrencyInfo: GetCurrencyInfo, GetCurrencyListInfo, "
                                 "GetBackpackCurrencyInfo): a currency whose token item is an account currency answers 0x07AE's balance, "
                                 "not the token bag (needs Ascension's CurrencyTypes 603 and CurrencyCategory 5 in our client: absent today)"),
    "Script_GetCurrencyListInfo": ("yes, here", "3.3.5's GetCurrencyListInfo (the 3.3.5 scope): the same rule as Quantity, its own token-bag "
                                                "scan (CurrencyTypes_Scripts.cpp:59-85)"),
    "Script_GetBackpackCurrencyInfo": ("yes, here", "3.3.5's GetBackpackCurrencyInfo (the 3.3.5 scope): the same rule, its own scan "
                                                    "(CurrencyTypes_Scripts.cpp:135-161)"),
    "OnHonorCurrencyChanged": ("no", "honor only"),
    "SignalKnownCurrencyTypesUpdate": ("no: known bits", "the server's known-currency field changed: it fires the event; 0x07AE's handler "
                                                         "fires the same for its marks (CURRENCY_DISPLAY_UPDATE)"),
    "CGPlayer_C::OnItemRefundResult": ("no", "a refund's honor and arena points"),
    "Script_GetHonorCurrency": ("no", "honor only"),
    "CGCurrencyTypes::BuildDisplayList": KNOWN,
    "ItemCount@CollectionsApi": ("no", "a toy or heirloom's count by GetItemCount (through the bag seam; never Bullion)"),
    "HeirloomOwned@CollectionsApi": ("no", "an heirloom's count (never Bullion)"),
}
FALLBACK = {
    "counts an item in the bags": ("no", "a spell reagent, quest objective, ammo or abandon list: never Bullion (it is no bag item), "
                                         "through the bag seam all the same"),
    "counts an item with the bank or a virtual slot": ("no", "an action-bar, bank or guild-bank item count: Bullion is never in a slot"),
    "reads the currency list": ("no", "the currency list's rows, no count"),
    "calls C_Item.GetItemCount (Lua in C++)": ("no", "a profession reagent's count (never Bullion)"),
    "counts a currency (honor, arena points, the token bag)": ("no", "honor or arena points"),
    "finds an item of a type in the bags": ("no", "looks the item object up in a slot (use, equip, a macro's item, a key, a purchase "
                                                  "group): Bullion is never in a slot, and nothing shows it from there"),
}

ADDON_FILES = ("Interface\\FrameXML\\CurrencyBar.lua",)   # the add-on's CurrencyBarTemplate (ManastormQueue.xml:232) and its counts
LUA_COUNT = re.compile(r"\b(GetItemCount|GetCurrencyInfo|GetCurrencyListInfo|C_CurrencyInfo\.\w+|GetTokenCount)\s*\(")


def scan_cpp():
    rows = collections.OrderedDict()
    for root, _, names in os.walk(SRC):
        for n in sorted(names):
            if not n.endswith(".cpp") or os.sep + "Rec" in root or n == "DBClient.cpp":
                continue
            path = os.path.join(root, n)
            rel = os.path.relpath(path, REPO).replace(os.sep, "/")
            lines = open(path, encoding="utf-8", errors="replace").read().split("\n")
            for i, l in enumerate(lines):
                if l.lstrip().startswith("//"):
                    continue
                for what, pat in PATTERNS:
                    if pat.search(l):
                        name, at, off = enclosing(lines, i)
                        if name == "Quantity" and "CurrencyApi" in n:
                            name = SEAM_CURRENCY
                        if name in ("ItemCount", "HeirloomOwned") and "CollectionsApi" in n:
                            name += "@CollectionsApi"
                        key = (name, rel)
                        r = rows.setdefault(key, {"function": name, "offset": off, "defined_at": "%s:%d" % (rel, at), "reads": set(),
                                                  "sites": []})
                        r["reads"].add(what)
                        if str(i + 1) not in r["sites"]:
                            r["sites"].append(str(i + 1))
    return rows


def scan_addon():
    """The add-on's own count calls, and those of the Ascension FrameXML file its currency bar is, read from Ascension's client."""
    coa = mc.chain("coa")
    files = sorted({v[1] for k, v in coa.where().items() if k.startswith("interface\\addons\\ascension_manastorm\\") and k.endswith(".lua")}
                   | set(ADDON_FILES))
    rows = collections.OrderedDict()
    for path in files:
        data = coa.read(path)
        if not data:
            continue
        lines = data.decode("utf-8", "replace").split("\n")
        fn = "(file)"
        for i, l in enumerate(lines):
            m = re.match(r"\s*(?:local\s+)?function\s+([\w.:]+)", l)
            if m:
                fn = m.group(1)
            if l.lstrip().startswith("--"):
                continue
            if LUA_COUNT.search(l) or (str(BULLION) in l and "AddCurrency" in l):
                key = (fn, path)
                r = rows.setdefault(key, {"function": fn, "offset": "Lua", "defined_at": "%s (Ascension's client)" % path.replace("\\", "/"),
                                          "reads": set(), "sites": []})
                r["reads"].add("names Bullion for its currency bar" if "AddCurrency" in l else "calls %s" % LUA_COUNT.search(l).group(1))
                r["sites"].append(str(i + 1))
    return rows


def scan():
    out = []
    for (name, rel), r in scan_cpp().items():
        if "reads the known-currency bits" in r["reads"] and name != "SignalKnownCurrencyTypesUpdate":
            # every reader of the bits takes the client's marks: whatever else it does, it is a seam of the mark-known step
            verdict, why = KNOWN
            if name in DIRECT and DIRECT[name] is not KNOWN:
                why = DIRECT[name][1] + "; and " + KNOWN[1]
        elif name in DIRECT:
            verdict, why = DIRECT[name]
        else:
            verdict, why = FALLBACK[sorted(r["reads"])[0]]
            if verdict == "no" and "counts an item in the bags" in r["reads"] and name != SEAM_BAG and len(r["reads"]) == 1:
                verdict = "no (through CGBag_C::GetItemTypeCount)"
        out.append({"function": r["function"], "offset": r["offset"], "defined_at": r["defined_at"], "lines": ",".join(r["sites"]),
                    "reads": "; ".join(sorted(r["reads"])), "verdict": verdict, "why": why})
    for (name, path), r in scan_addon().items():
        if "names Bullion" in "; ".join(r["reads"]):
            verdict, why = "through CGBag_C::GetItemTypeCount", ("puts Bullion (1297307) in its currency bar, whose count is the bar's "
                                                                 "GetItemCount (CurrencyBar.lua): 0x07AE's handler fires "
                                                                 "CURRENCY_DISPLAY_UPDATE, the bar's refresh event (CurrencyBar.lua:21, :71)")
        else:
            verdict, why = "through CGBag_C::GetItemTypeCount", "GetItemCount(itemID) of a bar's item: Bullion's through the bag seam"
        out.append({"function": r["function"], "offset": r["offset"], "defined_at": r["defined_at"], "lines": ",".join(r["sites"]),
                    "reads": "; ".join(sorted(r["reads"])), "verdict": verdict, "why": why})
    order = {"yes": 0, "through": 1, "no": 2}
    out.sort(key=lambda r: (order.get(r["verdict"].split(",")[0].split(" ")[0], 3), r["defined_at"]))
    return out


COLS = ["function", "offset", "defined_at", "lines", "reads", "verdict", "why"]


def render(rows):
    return "\t".join(COLS) + "\n" + "".join("\t".join(r[c] for c in COLS) + "\n" for r in rows)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--mutate", action="store_true")
    a = ap.parse_args()
    rows = scan()
    c = collections.Counter(r["verdict"].split(" (")[0].split(":")[0] for r in rows)
    print("readers %d: %s" % (len(rows), dict(c)))
    if not a.check:
        open(OUT, "w", encoding="utf-8", newline="\n").write(render(rows))
        return 0
    have = open(OUT, encoding="utf-8", newline="").read().replace("\r\n", "\n").split("\n")
    if a.mutate:
        victim = next(l for l in have[1:] if l)
        have = [l for l in have if l != victim]
        print("MUTATION: the row of %s dropped from the committed table" % victim.split("\t")[0])
    now = render(rows).split("\n")
    key = lambda l: tuple(l.split("\t")[:3])
    hk, nk = {key(l) for l in have if l}, {key(l) for l in now if l}
    faults = ["a reader the committed table lacks: %s" % " ".join(k) for k in sorted(nk - hk)] + \
             ["a committed row the source no longer has: %s" % " ".join(k) for k in sorted(hk - nk)]
    if not faults and have != now:
        faults.append("rows differ in their lines or verdicts: regenerate and review")
    for f in faults:
        print("FAULT " + f)
    print("the committed client_account_currency_readers.tsv equals the source" if not faults else "faults %d" % len(faults))
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
