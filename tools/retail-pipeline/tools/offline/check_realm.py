"""The realm with no realm running: core patches rebuild the checkout, every SQL file against the database's columns, opcodes unique and both sides agreeing, the realm's displays, spells and items in the client's tables."""
import collections
import glob
import os
import re
import struct
import subprocess
import sys

import common
import check_data

SQL_ROOTS = [os.path.join(common.REPO, "server", "mod-atherion-characters", "data", "sql"), os.path.join(common.REPO, "server", "mod-atherion-wardrobe", "data", "sql"), os.path.join(common.PIPELINE, "out", "sql")]
OPCODE = re.compile(r"\b((?:CMSG|SMSG)_[A-Z0-9_]+)\b[ \t=]*\s*(0x0[0-9A-Fa-f]{3})\b")


def connect():
    import pymysql
    conf = os.path.join(common.WORKSPACE, "server", "configs", "worldserver.conf")
    with open(conf, encoding="utf-8", errors="replace") as f:
        text = f.read()
    out = {}
    for key, name in (("WorldDatabaseInfo", "world"), ("CharacterDatabaseInfo", "characters")):
        m = re.search(r'^%s\s*=\s*"([^"]+)"' % key, text, re.M)
        host, port, user, password, database = m.group(1).split(";")
        out[name] = pymysql.connect(host=host, port=int(port), user=user, password=password, database=database, connect_timeout=4, read_timeout=120)
    return out


def columns_of(db):
    with db.cursor() as cur:
        cur.execute("select table_name, column_name from information_schema.columns where table_schema = database()")
        out = collections.defaultdict(set)
        for table, column in cur.fetchall():
            out[table.lower()].add(column.lower())
    return out


CREATE = re.compile(r"CREATE TABLE(?: IF NOT EXISTS)?\s+`?(\w+)`?\s*\((.*?)\)\s*(?:ENGINE|COLLATE|DEFAULT|;)", re.I | re.S)
ALTER_ADD = re.compile(r"ALTER TABLE\s+`?(\w+)`?\s+(.*?);", re.I | re.S)
INSERT = re.compile(r"(?:INSERT(?:\s+IGNORE)?|REPLACE)\s+INTO\s+`?(\w+)`?\s*\(([^)]*)\)", re.I)
UPDATE = re.compile(r"^\s*UPDATE\s+`?(\w+)`?\s+SET\s+(.*?)(?:\s+WHERE\b|;)", re.I | re.S | re.M)
DELETE = re.compile(r"DELETE FROM\s+`?(\w+)`?", re.I)
COLUMN_DEF = re.compile(r"^\s*`?(\w+)`?\s+(?:bigint|int|smallint|tinyint|mediumint|float|double|decimal|varchar|char|text|longtext|mediumtext|tinytext|blob|longblob|timestamp|datetime|date|enum|set|binary|varbinary|bit)\b", re.I | re.M)
ADD_COLUMN = re.compile(r"\bADD(?:\s+COLUMN)?(?:\s+IF NOT EXISTS)?\s+`?(\w+)`?\s+(?:bigint|int|smallint|tinyint|mediumint|float|double|decimal|varchar|char|text|longtext|mediumtext|tinytext|blob|longblob|timestamp|datetime|date|enum|set|binary|varbinary|bit)\b", re.I)
CHANGE_COLUMN = re.compile(r"\bCHANGE(?:\s+COLUMN)?\s+`?\w+`?\s+`?(\w+)`?", re.I)


def walk_sql(result, columns):
    files = []
    for root in SQL_ROOTS:
        for path in glob.glob(os.path.join(root, "**", "*.sql"), recursive=True):
            files.append(path)
    made = collections.defaultdict(set)
    texts = {}
    for path in files:
        # the world dumps run to megabytes; only the statements' heads matter
        text = common.read_text(path)
        texts[path] = text
        for table, body in CREATE.findall(text):
            made[table.lower()].update(c.lower() for c in COLUMN_DEF.findall(body))
        for table, body in ALTER_ADD.findall(text):
            made[table.lower()].update(c.lower() for c in ADD_COLUMN.findall(body))
            made[table.lower()].update(c.lower() for c in CHANGE_COLUMN.findall(body))
    statements = checked = 0
    for path, text in texts.items():
        rel = os.path.relpath(path, common.REPO)
        for table, head in INSERT.findall(text):
            statements += 1
            low = table.lower()
            known = columns.get(low, set()) | made.get(low, set())
            if not known:
                result.fault("%s: INSERT INTO %s, no such table in the database or the SQL here" % (rel, table))
                continue
            checked += 1
            for column in re.split(r"\s*,\s*", head.strip()):
                column = column.strip("` \r\n\t").lower()
                if column and column not in known:
                    result.fault("%s: %s has no column %s" % (rel, table, column))
        for table, body in UPDATE.findall(text):
            statements += 1
            low = table.lower()
            known = columns.get(low, set()) | made.get(low, set())
            if not known:
                result.fault("%s: UPDATE %s, no such table" % (rel, table))
                continue
            checked += 1
            for column in re.findall(r"(?:^|,)\s*`?(\w+)`?\s*=", re.sub(r"'[^']*'", "''", body)):
                if column.lower() not in known:
                    result.fault("%s: %s has no column %s" % (rel, table, column))
        for table in DELETE.findall(text):
            statements += 1
            if table.lower() not in columns and table.lower() not in made:
                result.fault("%s: DELETE FROM %s, no such table" % (rel, table))
    result.note("%d SQL files, %d statements walked against the database's columns and the tables these files make" % (len(files), statements))


def opcodes(result):
    server = collections.defaultdict(set)
    client = collections.defaultdict(set)
    for side, folders in ((server, [os.path.join(common.REPO, "server")]), (client, [os.path.join(common.CLIENT, "WoW", "Source")])):
        for folder in folders:
            for root, _, names in os.walk(folder):
                for name in names:
                    if name.endswith((".cpp", ".h", ".inc", ".patch")):
                        text = common.read_text(os.path.join(root, name))
                        for symbol, value in OPCODE.findall(text):
                            side[symbol].add(int(value, 16))
    by_value = collections.defaultdict(set)
    for side in (server, client):
        for symbol, values in side.items():
            if len(values) > 1:
                result.fault("opcode %s has %d values on one side: %s" % (symbol, len(values), ", ".join(hex(v) for v in sorted(values))))
            for value in values:
                by_value[value].add(symbol)
    for value, symbols in sorted(by_value.items()):
        cmsg = [s for s in symbols if s.startswith("CMSG")]
        smsg = [s for s in symbols if s.startswith("SMSG")]
        if len(cmsg) > 1 or len(smsg) > 1:
            result.fault("opcode 0x%04X has several names: %s" % (value, ", ".join(sorted(symbols))))
    only_client = sorted(set(client) - set(server))
    only_server = sorted(set(server) - set(client))
    result.note("%d opcode names, %d values; on one side only: client %d, server %d" % (len(set(client) | set(server)), len(by_value), len(only_client), len(only_server)))
    # one side may hold the number with no name (Net::Packet(0x071A)): a value read on the other side at all
    numbers = {"client": set(), "server": set()}
    for key, folder in (("client", os.path.join(common.CLIENT, "WoW", "Source")), ("server", os.path.join(common.REPO, "server"))):
        for root, _, names in os.walk(folder):
            for name in names:
                if name.endswith((".cpp", ".h", ".inc", ".patch")):
                    numbers[key].update(int(v, 16) for v in re.findall(r"\b0x0[567][0-9A-Fa-f]{2}\b", common.read_text(os.path.join(root, name))))
    for symbol in only_client:
        if not client[symbol] & numbers["server"]:
            result.fault("%s (%s) is named by the client alone, no such number in the realm's code" % (symbol, ", ".join(hex(v) for v in client[symbol])))
    for symbol in only_server:
        if not server[symbol] & numbers["client"]:
            result.fault("%s (%s) is named by the realm alone, no such number in the client's code" % (symbol, ", ".join(hex(v) for v in server[symbol])))
    for symbol in set(client) & set(server):
        if client[symbol] != server[symbol]:
            result.fault("%s: client %s, realm %s" % (symbol, sorted(client[symbol]), sorted(server[symbol])))
    # inside the extension range the realm's socket reads (core patch 01: below 0x0A00)
    for value in by_value:
        if value >= 0x0A00 or value < 0x0520:
            result.fault("opcode 0x%04X is outside the range the realm's socket takes as an extension" % value)


def client_ids(shared, table, recs):
    rec = recs[table]
    base = rec.filename.rsplit(common.BSL, 1)[1]
    stem = base.rsplit(".", 1)[0]
    out = set()
    for path in [rec.filename] + ["DBFilesClient" + common.BSL + "Atherion" + common.BSL + (base if n == 1 else "%s.%d.dbc" % (stem, n)) for n in range(1, 17)]:
        data = shared.chain.read(path)
        if data and data[:4] == b"WDBC":
            count, cols, size, length = struct.unpack_from("<4I", data, 4)
            for i in range(count):
                out.add(struct.unpack_from("<i", data, 20 + i * size)[0])
    return out


def realm_against_client(result, shared, world):
    recs = check_data.records()
    checks = [
        ("item_template", "displayid", "entry", "ItemDisplayInfo"),
        ("item_template", "spellid_1", "entry", "Spell"),
        ("item_template", "spellid_2", "entry", "Spell"),
        ("creature_template_model", "CreatureDisplayID", "CreatureID", "CreatureDisplayInfo"),
        ("gameobject_template", "displayId", "entry", "GameObjectDisplayInfo"),
        ("creature_template_spell", "Spell", "CreatureID", "Spell"),
        ("npc_trainer", "SpellID", "ID", "Spell"),
    ]
    for table, column, key, target in checks:
        ids = client_ids(shared, target, recs)
        with world.cursor() as cur:
            cur.execute("select %s, %s from %s where %s > 0" % (column, key, table, column))
            rows = cur.fetchall()
        bad = [(value, who) for value, who in rows if value not in ids]
        distinct = {b[0] for b in bad}
        result.note("%s.%s: %d rows; %d name a %s the client has not got, %d distinct" % (table, column, len(rows), len(bad), target, len(distinct)))
        # the realm's own rows sit past stock's ids; a stock AzerothCore row of a later expansion that nothing spawns draws for nobody
        ours = [b for b in bad if int(b[1]) >= 200000]
        if table == "gameobject_template" and ours:
            with world.cursor() as cur:
                cur.execute("select distinct id from gameobject where id in (%s)" % ",".join(str(int(b[1])) for b in ours))
                spawned = {r[0] for r in cur.fetchall()}
            result.note("  of them %d past id 200000, spawned %d" % (len(ours), len(spawned)))
            ours = [b for b in ours if b[1] in spawned]
        if ours:
            result.fault("%s.%s: %d of the realm's own rows name a %s the client has not got, %d distinct, such as %s on %s" % (table, column, len(ours), target, len({b[0] for b in ours}), ours[0][0], ours[0][1]))
    # every item of retail's range: a row in the client's Item table, or its icon and slot are a question mark
    items = client_ids(shared, "Item", recs)
    with world.cursor() as cur:
        cur.execute("select entry from item_template where entry >= 200000")
        rows = [r[0] for r in cur.fetchall()]
    missing = [r for r in rows if r not in items]
    result.note("item_template, the realm's own items: %d; not in the client's Item table: %d" % (len(rows), len(missing)))
    if missing:
        result.fault("%d of the realm's items are in no Item table part of the client, such as %s" % (len(missing), sorted(missing)[:5]))


def run(result, shared):
    code, text = common.run_tool([os.path.join(common.REPO, "server", "core", "series.py"), "--check"])
    result.note("series.py --check, exit %d: %s" % (code, text.strip().split("\n")[-1][:200]))
    if code:
        result.fault("series.py --check: %s" % text.strip().split("\n")[-1][:300])
    # far sight: each reader of how far a player sees named, 3.3.5's rules on the game's range (docs/ledger/LR40.md)
    code, text = common.run_tool([os.path.join(common.TOOLS, "far_sight_check.py"), "--mutate"])
    for line in text.strip().split("\n"):
        if line.startswith("the walk:") or line.startswith(" mutated"):
            result.note("far sight: " + line.strip()[:200])
        if line.startswith(" FAULT") or line.startswith(" MISSED"):
            result.fault("far sight: " + line.strip()[:300])
    if code and not any("far sight" in f for f in result.faults):
        result.fault("far_sight_check.py exits %d: %s" % (code, text.strip()[-200:]))
    opcodes(result)
    code, text = common.run_tool([os.path.join(common.REPO, "server", "sql_applied.py"), "--print"])
    result.note("sql_applied.py --print, exit %d: %s" % (code, text.strip().split("\n")[-1][:160]))
    try:
        dbs = connect()
    except Exception as e:
        result.fault("the realm's database did not answer (%s): SQL columns and the realm's rows not walked" % type(e).__name__)
        return
    columns = columns_of(dbs["world"])
    characters = columns_of(dbs["characters"])
    for table, cols in characters.items():
        columns[table] |= cols
    walk_sql(result, columns)
    realm_against_client(result, shared, dbs["world"])
    for db in dbs.values():
        db.close()
    # the binary against the last commit under server/
    exe = os.path.join(common.WORKSPACE, "server", "worldserver.exe")
    if os.path.exists(exe):
        built = os.path.getmtime(exe)
        out = subprocess.run(["git", "log", "-1", "--format=%ct %h %s", "--", "server/core", "server/mod-atherion-characters/src", "server/mod-atherion-wardrobe/src"], capture_output=True, text=True, cwd=common.REPO).stdout.strip()
        if out:
            stamp, rest = out.split(" ", 1)
            result.note("worldserver.exe built %s; last change under server/: %s" % (__import__("time").strftime("%Y-%m-%d %H:%M", __import__("time").localtime(built)), rest[:90]))
            if int(stamp) > built:
                result.fault("the realm's binary is older than the last commit under server/: it needs a rebuild: %s" % rest[:90])
    result.cannot("Whether a packet's fields agree byte by byte between the two sides is not read here; `client/Tools/Parity/wire/` does that with a realm up.")
