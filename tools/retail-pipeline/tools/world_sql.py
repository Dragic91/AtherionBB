"""The realm's world tables read from SQL files, not from the database: AzerothCore's base world dump
(azerothcore-wotlk/data/sql/base/db_world/<table>.sql) and the realm's own SQL the pipeline writes (out/sql/world_*.sql),
in that order, a later row of an entry replacing an earlier one. The pipeline does not read the database's
credentials; what the realm's world holds is what these files put there. AzerothCore's later updates
(data/sql/updates/db_world) are not applied here (inferred: they change few of the columns the wardrobe reads).

  rows(table) -> list of {column: value} for every row of the table the files insert
"""
import glob
import operator
import os
import re

import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths  # noqa: E402

BASE = os.path.join(paths.CORE, "data", "sql", "base", "db_world")
REALM = os.path.join(paths.ROOT, "out", "sql")


def _values(text, start):
    """The tuples of an INSERT's VALUES list from `start`: lists of Python values (str, int, float, None); the index
    after the statement's ';'."""
    rows, row, i, n = [], None, start, len(text)
    while i < n:
        c = text[i]
        if c == "(":
            row = []
            i += 1
            while True:
                while text[i] in " \t\r\n":
                    i += 1
                c = text[i]
                if c == "'" or c == '"':
                    j, out = i + 1, []
                    while True:
                        ch = text[j]
                        if ch == "\\":
                            nxt = text[j + 1]
                            out.append({"n": "\n", "r": "\r", "t": "\t", "0": "\0"}.get(nxt, nxt))
                            j += 2
                        elif ch == c and text[j + 1] == c:
                            out.append(c)
                            j += 2
                        elif ch == c:
                            break
                        else:
                            out.append(ch)
                            j += 1
                    row.append("".join(out))
                    i = j + 1
                else:
                    # a value that is a sum: -(@GUID * 10), once its variables are numbers
                    depth, j = 0, i
                    while depth or text[j] not in ",)":
                        depth += (text[j] == "(") - (text[j] == ")")
                        j += 1
                    token = text[i:j].strip()
                    i = j
                    if not re.fullmatch(r"[^\s()]+", token):
                        row.append(_Expr(_tokens(token), {}).fn({}))
                        while text[i] in " \t\r\n":
                            i += 1
                        if text[i] == ",":
                            i += 1
                            continue
                        i += 1
                        break
                    if token.upper() == "NULL":
                        row.append(None)
                    else:
                        try:
                            row.append(int(token))
                        except ValueError:
                            row.append(float(token))
                while text[i] in " \t\r\n":
                    i += 1
                if text[i] == ",":
                    i += 1
                    continue
                if text[i] == ")":
                    i += 1
                    break
            rows.append(row)
        elif c == ";":
            return rows, i + 1
        elif c in " \t\r\n,":
            i += 1
        else:
            # the list's end (ON DUPLICATE KEY UPDATE ...): the statement's rest up to its ';'
            end = text.find(";", i)
            return rows, (end + 1) if end >= 0 else n
    return rows, i


def _columns_of_create(text, table):
    m = re.search(r"CREATE TABLE `%s` \((.*?)\n\)" % re.escape(table), text, re.S)
    if not m:
        return None
    return re.findall(r"^\s*`(\w+)`", m.group(1), re.M)


def _inserts(path, table):
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    columns = _columns_of_create(text, table)
    pattern = re.compile(r"(?:INSERT|REPLACE) INTO `%s`\s*(\(([^)]*)\))?\s*VALUES" % re.escape(table), re.I)
    pos = 0
    while True:
        m = pattern.search(text, pos)
        if not m:
            break
        cols = [c.strip().strip("`") for c in m.group(2).split(",")] if m.group(2) else columns
        rows, pos = _values(text, m.end())
        for row in rows:
            yield dict(zip(cols, row))


_cache = {}


def rows(table, key=None):
    """Every row the base dump and the realm's SQL insert into `table`; with `key`, one row per key (the last)."""
    if (table, key) in _cache:
        return _cache[(table, key)]
    files = [os.path.join(BASE, table + ".sql")] + sorted(glob.glob(os.path.join(REALM, "world_*.sql")))
    out = []
    for path in files:
        if os.path.exists(path):
            out.extend(_inserts(path, table))
    if key:
        by = {}
        for row in out:
            # a later insert of the entry updates it (the realm's SQL: ON DUPLICATE KEY UPDATE of its columns)
            by[row[key]] = {**by.get(row[key], {}), **row}
        out = list(by.values())
    _cache[(table, key)] = out
    return out


# --- the realm's world as AzerothCore's updater leaves it ---------------------------------------------------------------
#
# rows() above is the base dump alone. current() is the dump with every file of data/sql/updates/db_world and
# pending_db_world applied in order, as the realm's updater applies them at its start: DELETE, UPDATE, INSERT and REPLACE
# of the tables asked for, @variables and expressions in their WHERE and SET clauses. What a generator reads for the
# realm's loot and creatures is this; a statement it cannot read is counted in `skipped`, never guessed.

UPDATES = os.path.join(paths.CORE, "data", "sql", "updates")

# a table's column renamed by an update (the dump is older than the rename): the realm's name
_RENAMED = {"creature": {"id1": "id"}, "gameobject": {"id1": "id"}}


def _statements(text):
    """A SQL file's statements, comments out."""
    out, i, n = [], 0, len(text)
    buf = []
    while i < n:
        c = text[i]
        if c == "'" or c == '"':
            j = i + 1
            while j < n:
                if text[j] == "\\":
                    j += 2
                elif text[j] == c and j + 1 < n and text[j + 1] == c:
                    j += 2
                elif text[j] == c:
                    break
                else:
                    j += 1
            buf.append(text[i:j + 1])
            i = j + 1
        elif c == "`":
            j = text.find("`", i + 1)
            buf.append(text[i:j + 1])
            i = j + 1
        elif text.startswith("--", i) or c == "#":
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif text.startswith("/*", i):
            j = text.find("*/", i)
            i = n if j < 0 else j + 2
        elif c == ";":
            out.append("".join(buf).strip())
            buf = []
            i += 1
        else:
            buf.append(c)
            i += 1
    tail = "".join(buf).strip()
    if tail:
        out.append(tail)
    return out


_TOKEN = re.compile(r"""\s*(?:
    (?P<num>0x[0-9a-fA-F]+|\d+\.\d*(?:[eE][-+]?\d+)?|\.\d+|\d+(?:[eE][-+]?\d+)?)
  | (?P<str>'(?:[^'\\]|\\.|'')*'|"(?:[^"\\]|\\.|"")*")
  | (?P<col>`[^`]+`(?:\.`[^`]+`)?)
  | (?P<var>@\w+)
  | (?P<word>[A-Za-z_][\w.]*)
  | (?P<op><=>|<=|>=|<>|!=|:=|<<|>>|&&|\|\||[-+*/%&|^~<>=!(),])
)""", re.X)


class _Unread(Exception):
    pass


def _tokens(text):
    out, i, n = [], 0, len(text)
    while i < n:
        m = _TOKEN.match(text, i)
        if not m:
            if text[i:].strip():
                raise _Unread(text[i:i + 40])
            break
        i = m.end()
        kind = m.lastgroup
        value = m.group(kind)
        if kind == "num":
            value = int(value, 16) if value.lower().startswith("0x") else (float(value) if re.search(r"[.eE]", value) else int(value))
        elif kind == "str":
            value = value[1:-1].replace("''", "'").replace('""', '"').replace("\\'", "'").replace('\\"', '"').replace("\\\\", "\\")
        elif kind == "col":
            value = value.split(".")[-1].strip("`")
        out.append((kind, value))
    return out


class _Expr:
    """A SQL expression compiled to a function of a row."""

    def __init__(self, tokens, variables):
        self.t, self.i, self.vars = tokens, 0, variables
        self.fn = self.or_()
        if self.i != len(self.t):
            raise _Unread("expression's tail")

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else (None, None)

    def word(self, *names):
        kind, value = self.peek()
        return kind == "word" and value.upper() in names

    def eat(self, value):
        if self.peek() == ("op", value):
            self.i += 1
            return True
        return False

    def or_(self):
        left = self.and_()
        while self.word("OR") or self.peek() == ("op", "||"):
            self.i += 1
            a, b = left, self.and_()
            left = (lambda a, b: lambda r: a(r) or b(r))(a, b)
        return left

    def and_(self):
        left = self.not_()
        while self.word("AND") or self.peek() == ("op", "&&"):
            self.i += 1
            a, b = left, self.not_()
            left = (lambda a, b: lambda r: a(r) and b(r))(a, b)
        return left

    def not_(self):
        if self.word("NOT"):
            self.i += 1
            a = self.not_()
            return lambda r: not a(r)
        return self.compare()

    def compare(self):
        left = self.bits()
        kind, value = self.peek()
        if kind == "op" and value in ("=", "!=", "<>", "<", ">", "<=", ">="):
            self.i += 1
            right = self.bits()
            op = {"=": _same, "!=": lambda a, b: not _same(a, b), "<>": lambda a, b: not _same(a, b),
                  "<": operator.lt, ">": operator.gt, "<=": operator.le, ">=": operator.ge}[value]
            return lambda r: _cmp(op, left(r), right(r))
        negate = False
        if self.word("NOT"):
            negate = True
            self.i += 1
        if self.word("IN"):
            self.i += 1
            if not self.eat("("):
                raise _Unread("IN")
            items = [self.bits()]
            while self.eat(","):
                items.append(self.bits())
            if not self.eat(")"):
                raise _Unread("IN")
            constant = {f({}) for f in items}
            test = lambda r: left(r) in constant
            return (lambda r: not test(r)) if negate else test
        if self.word("BETWEEN"):
            self.i += 1
            low = self.bits()
            if not self.word("AND"):
                raise _Unread("BETWEEN")
            self.i += 1
            high = self.bits()
            test = lambda r: low(r) <= (left(r) or 0) <= high(r)
            return (lambda r: not test(r)) if negate else test
        if self.word("LIKE"):
            self.i += 1
            pattern = self.bits()({})
            rx = re.compile(re.escape(str(pattern)).replace("%", ".*").replace("_", "."), re.I | re.S)
            test = lambda r: rx.fullmatch(str(left(r) or "")) is not None
            return (lambda r: not test(r)) if negate else test
        if self.word("IS"):
            self.i += 1
            no = self.word("NOT")
            if no:
                self.i += 1
            if not self.word("NULL"):
                raise _Unread("IS")
            self.i += 1
            return (lambda r: left(r) is not None) if no else (lambda r: left(r) is None)
        return left

    def bits(self):
        left = self.shift()
        while self.peek() in (("op", "|"), ("op", "&"), ("op", "^")):
            op = self.peek()[1]
            self.i += 1
            a, b = left, self.shift()
            left = {"|": (lambda a, b: lambda r: int(a(r) or 0) | int(b(r) or 0)),
                    "&": (lambda a, b: lambda r: int(a(r) or 0) & int(b(r) or 0)),
                    "^": (lambda a, b: lambda r: int(a(r) or 0) ^ int(b(r) or 0))}[op](a, b)
        return left

    def shift(self):
        left = self.add()
        while self.peek() in (("op", "<<"), ("op", ">>")):
            op = self.peek()[1]
            self.i += 1
            a, b = left, self.add()
            left = ((lambda a, b: lambda r: int(a(r)) << int(b(r))) if op == "<<"
                    else (lambda a, b: lambda r: int(a(r)) >> int(b(r))))(a, b)
        return left

    def add(self):
        left = self.mul()
        while self.peek() in (("op", "+"), ("op", "-")):
            op = self.peek()[1]
            self.i += 1
            a, b = left, self.mul()
            left = ((lambda a, b: lambda r: (a(r) or 0) + (b(r) or 0)) if op == "+"
                    else (lambda a, b: lambda r: (a(r) or 0) - (b(r) or 0)))(a, b)
        return left

    def mul(self):
        left = self.unary()
        while self.peek() in (("op", "*"), ("op", "/"), ("op", "%")):
            op = self.peek()[1]
            self.i += 1
            a, b = left, self.unary()
            left = {"*": (lambda a, b: lambda r: (a(r) or 0) * (b(r) or 0)),
                    "/": (lambda a, b: lambda r: (a(r) or 0) / (b(r) or 1)),
                    "%": (lambda a, b: lambda r: (a(r) or 0) % (b(r) or 1))}[op](a, b)
        return left

    def unary(self):
        if self.eat("-"):
            a = self.unary()
            return lambda r: -(a(r) or 0)
        if self.eat("+"):
            return self.unary()
        if self.eat("~"):
            a = self.unary()
            return lambda r: (~int(a(r) or 0)) & 0xFFFFFFFFFFFFFFFF
        if self.eat("("):
            a = self.or_()
            if not self.eat(")"):
                raise _Unread("parenthesis")
            return a
        kind, value = self.peek()
        self.i += 1
        if kind in ("num", "str"):
            return lambda r: value
        if kind == "var":
            if value not in self.vars:
                raise _Unread("unset variable " + value)
            constant = self.vars[value]
            return lambda r: constant
        if kind == "col":
            return lambda r: r.get(value)
        if kind == "word":
            upper = value.upper()
            if upper == "NULL":
                return lambda r: None
            if upper in ("TRUE", "FALSE"):
                return lambda r: upper == "TRUE"
            if self.peek() == ("op", "("):
                raise _Unread("function " + value)
            name = value.split(".")[-1]
            return lambda r: r.get(name)
        raise _Unread(str(value))


def _same(a, b):
    if isinstance(a, str) and isinstance(b, str):
        return a.lower() == b.lower()   # the realm's collation: utf8mb4_unicode_ci
    return a == b


def _cmp(op, a, b):
    if a is None or b is None:
        return False
    return op(a, b)


def _keyed(tokens, column):
    """The values of a top-level `column` = v or `column` IN (...) of a WHERE with no OR at its top: a statement's rows
    are among those. None when the WHERE does not say."""
    stripped = list(tokens)
    while stripped and stripped[0] == ("op", "(") and stripped[-1] == ("op", ")"):
        depth, whole = 0, True
        for n, tok in enumerate(stripped):
            depth += tok == ("op", "(")
            depth -= tok == ("op", ")")
            if depth == 0 and n < len(stripped) - 1:
                whole = False
                break
        if not whole:
            break
        stripped = stripped[1:-1]
    depth = 0
    for kind, value in stripped:
        if (kind, value) == ("op", "("):
            depth += 1
        elif (kind, value) == ("op", ")"):
            depth -= 1
        elif kind == "word" and value.upper() == "OR" and depth == 0:
            return None
    for n, (kind, value) in enumerate(stripped):
        if kind != "col" or value != column:
            continue
        before = stripped[n - 1] if n else None
        if before and not (before == ("op", "(") or (before[0] == "word" and before[1].upper() == "AND")):
            continue
        after = stripped[n + 1:n + 2]
        if after == [("op", "=")] and n + 2 < len(stripped) and stripped[n + 2][0] in ("num", "var"):
            tail = stripped[n + 3:n + 4]
            if tail and tail[0] != ("op", ")") and not (tail[0][0] == "word" and tail[0][1].upper() == "AND"):
                continue
            return [stripped[n + 2]]
        if after and after[0][0] == "word" and after[0][1].upper() == "IN" and stripped[n + 2] == ("op", "("):
            values, m = [], n + 3
            while m < len(stripped) and stripped[m] != ("op", ")"):
                if stripped[m][0] in ("num", "var"):
                    values.append(stripped[m])
                elif stripped[m] != ("op", ","):
                    return None
                m += 1
            return values
    return None


class _Table:
    def __init__(self, name, key):
        self.name, self.key = name, key
        self.rows = {}          # key's value -> list of rows
        self.columns = []

    def add(self, row):
        self.rows.setdefault(row.get(self.key), []).append(row)

    def pick(self, where, where_tokens, variables):
        values = _keyed(where_tokens, self.key) if where_tokens else None
        if values is not None:
            keys = [variables[v] if k == "var" else v for k, v in values]
            buckets = [(k, self.rows.get(k, ())) for k in set(keys)]
        else:
            buckets = list(self.rows.items())
        return [(k, row) for k, rows_ in buckets for row in rows_ if where is None or where(row)]


# the column a table is indexed by: the key of the statements that touch it
_KEYS = {"creature_equip_template": "CreatureID", "creature_loot_template": "Entry", "reference_loot_template": "Entry", "gameobject_loot_template": "Entry",
         "item_loot_template": "Entry", "creature_template": "entry", "creature_template_model": "CreatureID",
         "creature_template_spell": "CreatureID", "smart_scripts": "entryorguid", "instance_encounters": "entry",
         "item_template": "entry", "gameobject_template": "entry", "creature": "guid", "gameobject": "guid",
         "instance_template": "map", "dungeon_access_template": "map_id", "creature_text": "CreatureID",
         "conditions": "SourceEntry", "spell_dbc": "ID", "creature_summon_groups": "summonerId", "spelldifficulty_dbc": "ID"}

skipped = []
_current = {}


def _apply(tables, path, variables):
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    for statement in _statements(text):
        m = re.match(r"SET\s+(@\w+)\s*:?=\s*(.*)$", statement, re.S | re.I)
        if m:
            try:
                variables[m.group(1)] = _Expr(_tokens(m.group(2)), variables).fn({})
            except _Unread:
                variables.pop(m.group(1), None)
            continue
        m = re.match(r"(DELETE\s+FROM|UPDATE|INSERT\s+(?:IGNORE\s+)?INTO|REPLACE\s+INTO)\s+`?(\w+)`?", statement, re.I)
        if not m or m.group(2) not in tables:
            continue
        table = tables[m.group(2)]
        renamed = _RENAMED.get(m.group(2), {})
        verb = m.group(1).split()[0].upper()
        try:
            if verb == "DELETE":
                body = statement[m.end():].strip()
                if not body:
                    table.rows.clear()
                    continue
                if not re.match(r"WHERE\b", body, re.I):
                    raise _Unread("DELETE form")
                tokens = [(k, renamed.get(v, v) if k == "col" else v) for k, v in _tokens(body[5:])]
                where = _Expr(tokens, variables).fn
                for key, row in table.pick(where, tokens, variables):
                    table.rows[key].remove(row)
            elif verb == "UPDATE":
                body = statement[m.end():]
                sm = re.match(r"\s*SET\b", body, re.I)
                if not sm:
                    raise _Unread("UPDATE form")
                rest = body[sm.end():]
                wm = re.search(r"\bWHERE\b", rest, re.I)
                assign = rest[:wm.start()] if wm else rest
                tokens = [(k, renamed.get(v, v) if k == "col" else v) for k, v in _tokens(rest[wm.end():] if wm else "")]
                where = _Expr(tokens, variables).fn if tokens else None
                parts, depth, cur = [], 0, []
                for tok in _tokens(assign):
                    if tok == ("op", "("):
                        depth += 1
                    elif tok == ("op", ")"):
                        depth -= 1
                    if tok == ("op", ",") and depth == 0:
                        parts.append(cur)
                        cur = []
                    else:
                        cur.append(tok)
                parts.append(cur)
                sets = [(renamed.get(p[0][1], p[0][1]), _Expr(p[2:], variables).fn) for p in parts]
                for key, row in table.pick(where, tokens, variables):
                    for column, fn in sets:
                        row[column] = fn(row)
                    if row.get(table.key) != key:
                        table.rows[key].remove(row)
                        table.add(row)
            else:
                im = re.compile(r"\s*(\(([^)]*)\))?\s*VALUES", re.I).match(statement, m.end())
                if not im:
                    raise _Unread("INSERT form")
                cols = ([renamed.get(c.strip().strip("`"), c.strip().strip("`")) for c in im.group(2).split(",")]
                        if im.group(2) else list(table.columns))
                body = _substitute(statement[im.end():], variables) + ";"
                rows, _ = _values(body, 0)
                for row in rows:
                    table.add(dict(zip(cols, row)))
        except (_Unread, ValueError, IndexError, TypeError, KeyError) as error:
            skipped.append((os.path.basename(path), m.group(2), verb, str(error)[:60]))


def _substitute(text, variables):
    """An INSERT's VALUES with its @variables and sums as plain values (a guid block's @CGUID+3)."""
    if "@" not in text:
        return text
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c == "'":
            j = i + 1
            while True:
                if text[j] == "\\":
                    j += 2
                elif text[j] == "'" and j + 1 < n and text[j + 1] == "'":
                    j += 2
                elif text[j] == "'":
                    break
                else:
                    j += 1
            out.append(text[i:j + 1])
            i = j + 1
        elif c == "@":
            m = re.compile(r"@\w+(?:\s*[-+*/]\s*@?\w+)*").match(text, i)
            value = _Expr(_tokens(m.group(0)), variables).fn({})
            out.append(repr(value) if not isinstance(value, str) else "'" + value.replace("'", "''") + "'")
            i = m.end()
        else:
            out.append(c)
            i += 1
    return "".join(out)


def current(*names):
    """{table: rows}: each named table of the realm's world, its base dump with AzerothCore's updates applied in order.
    Tables read together share one pass over the updates."""
    wanted = [name for name in names if name not in _current]
    if wanted:
        tables = {}
        for name in wanted:
            table = _Table(name, _KEYS[name])
            path = os.path.join(BASE, name + ".sql")
            renamed = _RENAMED.get(name, {})
            with open(path, encoding="utf-8", errors="replace") as f:
                table.columns = [renamed.get(c, c) for c in _columns_of_create(f.read(), name) or []]
            for row in _inserts(path, name):
                table.add({renamed.get(k, k): v for k, v in row.items()})
            tables[name] = table
        variables = {}
        files = sorted(glob.glob(os.path.join(UPDATES, "db_world", "*.sql"))) + \
            sorted(glob.glob(os.path.join(UPDATES, "pending_db_world", "*.sql")))
        for path in files:
            _apply(tables, path, variables)
        for name, table in tables.items():
            _current[name] = [row for rows_ in table.rows.values() for row in rows_]
    return {name: _current[name] for name in names}
