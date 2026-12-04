"""MySQL dump and migration text read offline: INSERT / REPLACE rows with their file and line, CREATE TABLE column lists, SET @variables.

Read-only, no database. A statement this reader cannot place (INSERT ... SELECT, an UPDATE) is returned as such, never guessed into rows.
"""
import re


def statements(text):
    """(line, statement text) for each ';'-terminated statement, comments and quoted text respected."""
    out = []
    i, n, line, start, start_line = 0, len(text), 1, 0, 1
    buf_started = False
    while i < n:
        c = text[i]
        if c == "\n":
            line += 1
        if not buf_started and not c.isspace():
            if text.startswith("--", i) or c == "#":
                j = text.find("\n", i)
                j = n if j < 0 else j
                i = j
                continue
            if text.startswith("/*", i):
                j = text.find("*/", i + 2)
                j = n if j < 0 else j + 2
                line += text.count("\n", i, j)
                i = j
                continue
            buf_started, start, start_line = True, i, line
        if buf_started:
            if c in "'\"`":
                q = c
                i += 1
                while i < n:
                    ch = text[i]
                    if ch == "\\":
                        i += 2
                        continue
                    if ch == "\n":
                        line += 1
                    if ch == q:
                        if i + 1 < n and text[i + 1] == q:  # a doubled quote
                            i += 2
                            continue
                        break
                    i += 1
                i += 1
                continue
            if text.startswith("--", i) and (i + 2 >= n or text[i + 2] in " \t\r\n"):
                j = text.find("\n", i)
                i = n if j < 0 else j
                continue
            if text.startswith("/*", i):
                j = text.find("*/", i + 2)
                j = n if j < 0 else j + 2
                line += text.count("\n", i, j)
                i = j
                continue
            if c == ";":
                out.append((start_line, text[start:i]))
                buf_started = False
        i += 1
    if buf_started and text[start:].strip():
        out.append((start_line, text[start:]))
    return out


def skip(text, i, also=" \t\r\n"):
    """Whitespace (and `also`), and SQL comments between values: '-- ...' to the line's end, '# ...', '/* ... */'."""
    n = len(text)
    while i < n:
        if text[i] in also:
            i += 1
        elif text.startswith("--", i) or text[i] == "#":
            j = text.find("\n", i)
            i = n if j < 0 else j + 1
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
        else:
            break
    return i


def values(text, i):
    """Parse '(v, v, ...)' groups from text[i:]: list of tuples of Python values (str, int, float, None, or ('@', name))."""
    rows = []
    n = len(text)
    while True:
        i = skip(text, i, " \t\r\n,")
        if i >= n or text[i] != "(":
            return rows, i
        i += 1
        row = []
        while True:
            i = skip(text, i)
            if text[i] == ")":
                i += 1
                break
            if text[i] in "'\"":
                q = text[i]
                i += 1
                s = []
                while i < n:
                    ch = text[i]
                    if ch == "\\":
                        nxt = text[i + 1]
                        s.append({"n": "\n", "t": "\t", "r": "\r", "0": "\0"}.get(nxt, nxt))
                        i += 2
                        continue
                    if ch == q:
                        if i + 1 < n and text[i + 1] == q:  # a doubled quote
                            s.append(q)
                            i += 2
                            continue
                        break
                    s.append(ch)
                    i += 1
                i += 1
                row.append("".join(s))
            else:
                j = i
                depth = 0
                while j < n and (depth or text[j] not in ",)"):
                    if text[j] == "(":
                        depth += 1
                    elif text[j] == ")":
                        depth -= 1
                    j += 1
                tok = text[i:j].strip()
                i = j
                if tok.upper() == "NULL":
                    row.append(None)
                elif tok.startswith("@"):
                    row.append(("@", tok[1:]))
                else:
                    try:
                        row.append(int(tok))
                    except ValueError:
                        try:
                            row.append(float(tok))
                        except ValueError:
                            row.append(("expr", tok))
            i = skip(text, i)
            if text[i] == ",":
                i += 1
        rows.append(tuple(row))


INSERT = re.compile(r"^\s*(INSERT|REPLACE)\s+(?:IGNORE\s+)?(?:INTO\s+)?`?(\w+)`?\.?`?(\w*)`?\s*(\(([^)]*)\))?\s*VALUES\s*", re.I | re.S)
CREATE = re.compile(r"^\s*CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?`?(\w+)`?\s*\((.*)\)", re.I | re.S)
INSERT_SELECT = re.compile(r"^\s*(INSERT|REPLACE)\s+(?:IGNORE\s+)?(?:INTO\s+)?`?(\w+)`?\.?`?(\w*)`?\s*\(([^)]*)\)\s*SELECT\s+(.*?)(?:\s+(?:FROM|WHERE)\b.*)?$", re.I | re.S)
LITERAL = re.compile(r"^\s*(?:-?\d+(?:\.\d+)?|'(?:[^'\\]|\\.|'')*'|\"(?:[^\"\\]|\\.)*\"|NULL|@\w+)\s*$", re.I)
SETVAR = re.compile(r"^\s*SET\s+@(\w+)\s*:?=\s*(.+?)\s*$", re.I | re.S)


def split_top(text):
    """A comma list split at depth 0, quotes respected."""
    out, depth, cur, q = [], 0, [], None
    for ch in text:
        if q:
            cur.append(ch)
            if ch == q:
                q = None
            continue
        if ch in "'\"":
            q = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "," and depth == 0:
            out.append("".join(cur).strip())
            cur = []
            continue
        cur.append(ch)
    if "".join(cur).strip():
        out.append("".join(cur).strip())
    return out


class Rows:
    """Every row inserted, per table: dicts with '_file', '_line', '_verb'. Unplaced statements kept in `skipped`."""

    def __init__(self):
        self.schema = {}
        self.tables = {}
        self.skipped = []
        self.vars = {}

    def feed(self, text, source):
        for line, st in statements(text):
            m = SETVAR.match(st)
            if m:
                v = m.group(2).strip()
                try:
                    self.vars[m.group(1)] = int(v)
                except ValueError:
                    self.vars[m.group(1)] = v.strip("'\"")
                continue
            m = CREATE.match(st)
            if m:
                cols = re.findall(r"^\s*`(\w+)`", m.group(2), re.M)
                if cols:
                    self.schema[m.group(1).lower()] = cols
                continue
            m = INSERT.match(st)
            if m:
                table = (m.group(3) or m.group(2)).lower()
                cols = [c.strip(" `\r\n\t") for c in m.group(5).split(",")] if m.group(4) else self.schema.get(table)
                rows, _ = values(st, m.end())
                for r in rows:
                    r = tuple(self.vars.get(v[1], v) if isinstance(v, tuple) and v[0] == "@" else v for v in r)
                    if cols and len(cols) == len(r):
                        d = dict(zip(cols, r))
                    else:
                        d = {"_col%d" % k: v for k, v in enumerate(r)}
                        d["_unschema"] = True
                    d["_file"], d["_line"], d["_verb"] = source, line, m.group(1).upper()
                    self.tables.setdefault(table, []).append(d)
                continue
            m = INSERT_SELECT.match(st)
            if m:
                # INSERT ... SELECT <literals> [WHERE NOT EXISTS (...)]: one row, the guarded insert the module's files use
                items = split_top(m.group(5))
                if items and all(LITERAL.match(x) for x in items):
                    table = (m.group(3) or m.group(2)).lower()
                    cols = [c.strip(" `\r\n\t") for c in m.group(4).split(",")]
                    rows, _ = values("(" + ",".join(items) + ")", 0)
                    for r in rows:
                        r = tuple(self.vars.get(v[1], v) if isinstance(v, tuple) and v[0] == "@" else v for v in r)
                        if len(cols) == len(r):
                            d = dict(zip(cols, r))
                            d["_file"], d["_line"], d["_verb"] = source, line, "INSERT SELECT"
                            self.tables.setdefault(table, []).append(d)
                    continue
            head = st.strip().split(None, 3)
            if head and head[0].upper() in ("INSERT", "REPLACE", "UPDATE", "DELETE"):
                self.skipped.append((source, line, " ".join(st.split())[:200]))
        return self

    def get(self, table):
        return self.tables.get(table.lower(), [])
