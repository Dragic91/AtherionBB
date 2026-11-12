"""Minimal Lua table-constructor parser (data only; nothing is executed).

parse_assignment(text, marker) finds `marker` (e.g. "AscensionDB.npcData = AscensionDB.npcData or {")
and parses the table constructor that starts at its last '{'. Tables become dicts keyed by int/str;
positional items get 1-based int keys (nil keeps its slot).
"""
import re

_num = re.compile(r"-?(?:0[xX][0-9a-fA-F]+|\d+\.?\d*(?:[eE][-+]?\d+)?|\.\d+(?:[eE][-+]?\d+)?)")
_ident = re.compile(r"[A-Za-z_][A-Za-z_0-9]*")


class P:
    def __init__(self, s, i):
        self.s, self.i = s, i

    def ws(self):
        s = self.s
        while self.i < len(s):
            c = s[self.i]
            if c in " \t\r\n":
                self.i += 1
            elif s.startswith("--[[", self.i):
                e = s.find("]]", self.i)
                self.i = len(s) if e < 0 else e + 2
            elif s.startswith("--", self.i):
                e = s.find("\n", self.i)
                self.i = len(s) if e < 0 else e + 1
            else:
                break

    def peek(self):
        self.ws()
        return self.s[self.i] if self.i < len(self.s) else ""

    def string(self):
        q = self.s[self.i]
        self.i += 1
        out = []
        while True:
            c = self.s[self.i]
            if c == "\\":
                n = self.s[self.i + 1]
                out.append({"n": "\n", "t": "\t", "\\": "\\", '"': '"', "'": "'"}.get(n, n))
                self.i += 2
            elif c == q:
                self.i += 1
                return "".join(out)
            else:
                out.append(c)
                self.i += 1

    def value(self):
        c = self.peek()
        if c == "{":
            return self.table()
        if c in "\"'":
            return self.string()
        if self.s.startswith("[[", self.i):
            e = self.s.find("]]", self.i)
            v = self.s[self.i + 2:e]
            self.i = e + 2
            return v
        m = _num.match(self.s, self.i)
        if m:
            self.i = m.end()
            t = m.group(0)
            if t.lower().startswith(("0x", "-0x")):
                return int(t, 16)
            f = float(t)
            return int(f) if f.is_integer() and "." not in t and "e" not in t.lower() else f
        m = _ident.match(self.s, self.i)
        if m:
            self.i = m.end()
            w = m.group(0)
            return {"nil": None, "true": True, "false": False}.get(w, w)
        raise ValueError(f"unexpected {self.s[self.i:self.i+40]!r} at {self.i}")

    def table(self):
        assert self.s[self.i] == "{"
        self.i += 1
        d, pos = {}, 1
        while True:
            c = self.peek()
            if c == "}":
                self.i += 1
                return d
            if c in ",;":
                self.i += 1
                continue
            if c == "[" and not self.s.startswith("[[", self.i):
                self.i += 1
                k = self.value()
                assert self.peek() == "]"
                self.i += 1
                assert self.peek() == "="
                self.i += 1
                d[k] = self.value()
                continue
            m = _ident.match(self.s, self.i)
            if m:
                j = m.end()
                save = self.i
                self.i = j
                if self.peek() == "=" and not self.s.startswith("==", self.i):
                    self.i += 1
                    d[m.group(0)] = self.value()
                    continue
                self.i = save
            d[pos] = self.value()
            pos += 1


def parse_assignment(text, marker):
    k = text.index(marker)
    i = text.index("{", k + len(marker) - 1)
    return P(text, i).table()


def lst(v):
    """Lua sequence-ish table -> python list (ordered by int key), None-safe."""
    if v is None:
        return []
    if isinstance(v, dict):
        return [v[k] for k in sorted(x for x in v if isinstance(x, int))]
    return [v]
