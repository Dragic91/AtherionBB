"""Every key binding, against retail and stock 3.3.5: header, default key, handler reaching code.

  python -I pipeline/tools/retail_bindings_compare.py [stock Bindings.xml] [stock DefaultBindings.wtf]

Retail's actions are Blizzard_FrameXML/Bindings_Standard.xml and each addon's Bindings.xml; its default keys WTF\\DefaultBindings.wtf
(FileDataID 841796), read by the game as they are (UIBindings.cpp, CGUIBindings::LoadBindings). A handler's calls are the identifiers
before a ( in its body, each looked for among the natives our C++ registers and the globals retail's Lua defines. A binding with a
name but no body is native: the C++ must handle it by name. Prints what differs and what is not found; nothing it prints is a verdict.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import ROOT  # noqa: E402
import retail_cdn  # noqa: E402
from retail_settings_compare import RETAIL  # noqa: E402

CLIENT = os.path.join(ROOT, "..", "client")
OLD = re.compile(r"[/\\](Cata|Classic|Vanilla|Mists|TBC|Wrath)[/\\]|_(Cata|Classic|Vanilla|Mists|TBC|Wrath)\.")
BINDING = re.compile(r"<Binding\b([^>]*?)(/>|>(.*?)</Binding>)", re.S)
LUA_WORDS = {"if", "then", "else", "elseif", "end", "and", "or", "not", "for", "while", "do", "function", "local", "return", "nil", "true", "false", "in", "repeat", "until"}


def attrs(text):
    return dict(re.findall(r'(\w+)="([^"]*)"', text))


def read_bindings(path):
    text = open(path, encoding="utf-8", errors="replace").read()
    out = {}
    for m in BINDING.finditer(text):
        a = attrs(m.group(1))
        out[a.get("name", "")] = (a, (m.group(3) or "").strip())
    return out


def default_keys(text):
    keys = {}
    for m in re.finditer(r"^bind\s+(\S+)\s+(.+?)\s*$", text, re.M):
        keys.setdefault(m.group(2), []).append(m.group(1))
    return keys


def known_names():
    names = set()
    for root in (os.path.join(CLIENT, "WoW", "Source"), os.path.join(CLIENT, "Engine", "Source")):
        for base, _, files in os.walk(root):
            for f in files:
                if f.endswith((".cpp", ".inc", ".h")):
                    t = open(os.path.join(base, f), encoding="utf-8", errors="replace").read()
                    names.update(re.findall(r'\{\s*"(\w+)"\s*,', t))
                    names.update(re.findall(r'(?:lua_register|FrameScript_RegisterFunction|lua_setglobal)\(\s*(?:L\s*,\s*)?"(\w+)"', t))
                    names.update(re.findall(r'^\s*(?:function\s+|)([A-Z]\w+)\s*(?:=|\()', t, re.M) if f.endswith(".inc") else [])
                    for chunk in re.findall(r'R"LUA\((.*?)\)LUA"', t, re.S):
                        names.update(re.findall(r'function\s+([\w]+)\s*\(', chunk))
                        names.update(re.findall(r'^\s*([A-Z]\w+)\s*=', chunk, re.M))
    return names


def lua_globals():
    names = set()
    for base, _, files in os.walk(RETAIL):
        for f in files:
            path = os.path.join(base, f)
            if f.endswith(".lua") and not OLD.search(path):
                t = open(path, encoding="utf-8", errors="replace").read()
                names.update(re.findall(r'^function\s+([\w]+)\s*\(', t, re.M))
                names.update(re.findall(r'^([A-Z]\w+)\s*=', t, re.M))
                names.update(re.findall(r'^function\s+([\w]+)[:.]', t, re.M))
                names.update(re.findall(r'^([A-Z]\w+)\s*=\s*', t, re.M))
    return names


def main():
    retail = {}
    for base, _, files in os.walk(RETAIL):
        for f in files:
            path = os.path.join(base, f)
            if f.startswith("Bindings") and f.endswith(".xml") and not OLD.search(path) and "Glue" not in path and "WoWHack" not in f and "WoWLabs" not in f:
                for name, row in read_bindings(path).items():
                    retail.setdefault(name, row + (os.path.relpath(path, RETAIL),))
    keys = default_keys(open(retail_cdn.path(841796), encoding="utf-8", errors="replace").read())
    stock = read_bindings(sys.argv[1]) if len(sys.argv) > 1 else {}
    stock_keys = default_keys(open(sys.argv[2], encoding="utf-8", errors="replace").read()) if len(sys.argv) > 2 else {}
    natives = known_names()
    globals_ = lua_globals()
    print("retail actions", len(retail), "with a default key", sum(1 for n in retail if n in keys), "stock actions", len(stock), "with a key", len(stock_keys))
    print("\n== handlers: calls found nowhere")
    empty = []
    for name, (a, body, path) in sorted(retail.items()):
        if not body:
            empty.append(name)
            continue
        calls = {c for c in re.findall(r"(?<![\w.:])([A-Za-z_]\w*)\s*\(", body) if c not in LUA_WORDS}
        tables = {c.split(".")[0] for c in re.findall(r"(?<![\w.:])([A-Za-z_]\w*)[.:]\w+", body)}
        missing = sorted(c for c in calls | tables if c not in natives and c not in globals_ and c not in ("keystate", "self", "math", "string", "_G"))
        if missing:
            print(" ", name, path.split(os.sep)[0], missing)
    print("\n== no body, native by name:", len(empty))
    print(" ", " ".join(empty))
    print("\n== stock actions retail lacks")
    print(" ", " ".join(sorted(n for n in stock if n not in retail)))
    print("\n== default keys differing (retail | stock), actions both have")
    for name in sorted(set(keys) | set(stock_keys)):
        if name in retail and name in stock and sorted(keys.get(name, [])) != sorted(stock_keys.get(name, [])):
            print(" ", name, keys.get(name, []), "|", stock_keys.get(name, []))
    print("\n== retail default keys of actions no XML defines")
    print(" ", " ".join(sorted(n for n in keys if n not in retail)))
    print("\n== stock default keys of actions retail lacks")
    for name in sorted(n for n in stock_keys if n not in retail):
        print(" ", name, stock_keys[name])
    print("\n== headers: retail categories")
    cats = {}
    for name, (a, body, path) in retail.items():
        cats.setdefault(a.get("category", a.get("header", "?")), []).append(name)
    print(" ", {k: len(v) for k, v in cats.items()})


if __name__ == "__main__":
    main()
