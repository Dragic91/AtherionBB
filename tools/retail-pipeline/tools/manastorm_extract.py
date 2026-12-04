#!/usr/bin/env python3
"""Manastorm S1 extract: CoA's Manastorm data as diffable TSVs (docs/goals/MANASTORM_PORT.md section 8).

Reads, offline and read-only:
  * the module SQL of mod-manastorm-endless (data/sql/db-world, db-characters, optional,
    docs/manual-sql-postinstall), every statement with its file and line;
  * the core SQL that names Manastorm (data/sql/updates/pending_*, and from the big base and
    archive dumps only the rows that name Manastorm);
  * the repack database copy (MySQL 8.4.9 on a copy of the repack's data directory, reached
    over shared memory; see MANASTORM_REFERENCE_ARCHITECTURE.md "Sources"), every custom
    Manastorm table whole and every core row the Manastorm ID closure reaches;
  * the C++ of the module and of src/server/coa (numeric constants, config keys).

Writes under docs/manastorm/data/ (each row names its origin and source):
  sql_files.tsv, sql_statements.tsv, extract_counts.tsv   every file, statement, row count (counts.tsv is S5's)
  <kind>.tsv for creatures, spawns, movement, gameobjects, gossip, scripted, spells,
      areatriggers_teleports, quests_loot_vendors, maps, events, other_core
      (origin, source, line, op, schema, table, key, data as JSON)
  custom_<table>.tsv                                      each custom table, its own columns
  config.tsv                                              config keys and defaults (conf + C++)
  cpp_constants.tsv                                       numeric constants in the C++, with the
                                                          tables the value is found in
  db_vs_module.tsv, db_vs_module_summary.tsv              repack DB against the module's replayed
                                                          final state, per table and key
  db_realm_diffs.tsv                                      the three repack world schemas against
                                                          each other, per Manastorm table
  dbc_<Name>.tsv                                          the server's Manastorm DBCs
  boss_scripts.tsv, boss_mechanics.tsv                    each objective boss's own script (C++ or
                                                          SmartAI) read to the line, and its file
                                                          against our core
  closure.tsv                                             every ID the closure reached, with why
  extract_manifest.tsv                                    inputs (commit, hashes) and the run

Run:  python -I pipeline/tools/manastorm_extract.py [--ref <CoA checkout>] [--out <dir>]
      [--no-db] [--mysql <mysql.exe>] [--shm <shared-memory base name>]
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
REPO = HERE.parents[2]
WORKSPACE = REPO.parent if REPO.parent.name != 'lanes' else REPO.parent.parent
DEFAULT_REF = WORKSPACE / 'manastorm-ref' / 'coa-029d5025e'
DEFAULT_MYSQL = WORKSPACE / 'manastorm-ref' / 'coa-db' / 'bin' / 'mysql.exe'
DEFAULT_SHM = 'COAREF3399'
MODULE = 'modules/mod-manastorm-endless'

csv.field_size_limit(1 << 30)

# --------------------------------------------------------------------------------------------
# Kinds: which TSV a core table's rows go to (section 8's list). Custom tables get their own.
# --------------------------------------------------------------------------------------------
KIND_OF_TABLE = {}
for kind, tables in {
    'creatures': ['creature_template', 'creature_template_model', 'creature_model_info',
                  'creature_equip_template', 'creature_template_addon', 'creature_template_resistance',
                  'creature_template_spell', 'creature_template_movement', 'creature_onkill_reputation',
                  'creature_template_locale', 'creature_immunities', 'creature_classlevelstats'],
    'spawns': ['creature', 'creature_addon', 'pool_creature', 'linked_respawn', 'spawn_group',
               'spawn_group_template', 'creature_sparring'],
    'movement': ['waypoint_data', 'waypoints', 'creature_formations', 'vehicle_template_accessory',
                 'vehicle_accessory', 'npc_spellclick_spells', 'script_waypoint', 'creature_movement_override'],
    'gameobjects': ['gameobject_template', 'gameobject_template_addon', 'gameobject', 'gameobject_addon',
                    'pool_gameobject', 'gameobject_template_locale'],
    'gossip': ['gossip_menu', 'gossip_menu_option', 'npc_text', 'broadcast_text', 'npc_text_locale',
               'broadcast_text_locale', 'gossip_menu_option_locale', 'points_of_interest'],
    'scripted': ['smart_scripts', 'coa_boss', 'coa_boss_schedule', 'coa_boss_summon', 'creature_text', 'conditions', 'event_scripts', 'waypoint_scripts',
                 'spell_scripts', 'creature_text_locale'],
    'spells': ['spell_script_names', 'spell_dbc', 'spell_linked_spell', 'spell_proc', 'spell_proc_event',
               'spell_bonus_data', 'spell_custom_attr', 'spell_area', 'spell_target_position',
               'spell_cooldown_overrides', 'spelldifficulty_dbc', 'spell_ranks', 'spell_group',
               'spell_required', 'spell_mixology', 'spell_threat', 'spell_enchant_proc_data'],
    'areatriggers_teleports': ['areatrigger_teleport', 'areatrigger', 'areatrigger_scripts', 'game_tele',
                               'areatrigger_involvedrelation', 'areatrigger_tavern'],
    'quests_loot_vendors': ['quest_template', 'quest_template_addon', 'quest_offer_reward', 'quest_request_items',
                            'creature_queststarter', 'creature_questender', 'gameobject_queststarter',
                            'gameobject_questender', 'item_template', 'item_loot_template',
                            'creature_loot_template', 'gameobject_loot_template', 'reference_loot_template',
                            'skinning_loot_template', 'pickpocketing_loot_template', 'disenchant_loot_template',
                            'prospecting_loot_template', 'milling_loot_template', 'spell_loot_template',
                            'mail_loot_template', 'npc_vendor', 'npc_trainer', 'item_set_names',
                            'item_template_locale', 'item_enchantment_template'],
    'maps': ['instance_template', 'instance_encounters', 'access_requirement', 'dungeon_access_template',
             'dungeon_access_requirements', 'lfg_dungeon_template', 'lfg_dungeon_rewards', 'map_dbc',
             'lfg_entrances'],
    'events': ['game_event', 'game_event_creature', 'game_event_gameobject', 'game_event_condition',
               'game_event_npc_vendor', 'game_event_pool', 'game_event_seasonal_questrelation',
               'game_event_model_equip', 'game_event_npcflag', 'game_event_arena_seasons',
               'game_event_battleground_holiday', 'game_event_prerequisite', 'game_event_quest_condition'],
}.items():
    for t in tables:
        KIND_OF_TABLE[t] = kind

KINDS = ['creatures', 'spawns', 'movement', 'gameobjects', 'gossip', 'scripted', 'spells',
         'areatriggers_teleports', 'quests_loot_vendors', 'maps', 'events', 'other_core']


def is_custom(table: str) -> bool:
    t = table.lower()
    return ('manastorm' in t) or t.startswith('tmp_ms_')


def kind_of(table: str) -> str:
    if is_custom(table):
        return 'custom'
    return KIND_OF_TABLE.get(table.lower(), 'other_core')


# --------------------------------------------------------------------------------------------
# SQL lexer: statements with their first line; tokens with lines. MySQL rules: '' and \x in
# strings, `ident`, -- / # / /* */ comments, DELIMITER lines.
# --------------------------------------------------------------------------------------------
class Tok:
    __slots__ = ('kind', 'val', 'line')

    def __init__(self, kind, val, line):
        self.kind, self.val, self.line = kind, val, line

    def __repr__(self):
        return f'{self.kind}:{self.val!r}@{self.line}'


ESC = {'0': '\0', "'": "'", '"': '"', 'b': '\b', 'n': '\n', 'r': '\r', 't': '\t', 'Z': '\x1a', '\\': '\\',
       '%': '\\%', '_': '\\_'}
PUNCT2 = ('<=', '>=', '<>', '!=', ':=', '<<', '>>', '||', '&&')
NUM_RE = re.compile(r'0x[0-9A-Fa-f]+|\d+\.\d*(?:[eE][-+]?\d+)?|\.\d+(?:[eE][-+]?\d+)?|\d+(?:[eE][-+]?\d+)?')
WORD_RE = re.compile(r'[A-Za-z0-9_$]+')
VAR_RE = re.compile(r'@@?[A-Za-z0-9_.$]+')
SQ_RE = re.compile(r"'((?:[^'\\]|\\.|'')*)'", re.S)
DQ_RE = re.compile(r'"((?:[^"\\]|\\.|"")*)"', re.S)
STR_PIECE_RE = {"'": re.compile(r"\\(.)|''", re.S), '"': re.compile(r'\\(.)|""', re.S)}


def split_statements(text: str):
    """Yield (first_line, tokens, raw_text) per statement."""
    i, n, line = 0, len(text), 1
    delim = ';'
    toks, start_line, raw_start = [], None, 0
    at_line_start = True
    while i < n:
        c = text[i]
        # DELIMITER directive (client-side), only at the start of a statement
        if at_line_start and not toks and text.startswith(('DELIMITER', 'delimiter'), i):
            j = text.find('\n', i)
            j = n if j < 0 else j
            parts = text[i:j].split()
            if len(parts) >= 2:
                delim = parts[1]
            i = j
            continue
        if c == '\n':
            line += 1
            i += 1
            at_line_start = True
            continue
        if c in ' \t\r':
            i += 1
            continue
        at_line_start = False
        if c == '-' and text.startswith('--', i) and (i + 2 >= n or text[i + 2] in ' \t\r\n'):
            j = text.find('\n', i)
            i = n if j < 0 else j
            continue
        if c == '#':
            j = text.find('\n', i)
            i = n if j < 0 else j
            continue
        if c == '/' and text.startswith('/*', i):
            j = text.find('*/', i + 2)
            j = n if j < 0 else j + 2
            body = text[i:j]
            if body.startswith('/*!'):  # executable comment: keep its content as tokens
                inner = re.sub(r'^/\*!\d*', '', body)[:-2]
                for _, t2, _ in split_statements(inner + '\n'):
                    for t in t2:
                        t.line += line - 1
                    if start_line is None and t2:
                        start_line = line
                    toks.extend(t2)
            line += body.count('\n')
            i = j
            continue
        if text.startswith(delim, i):
            if toks:
                yield start_line, toks, text[raw_start:i]
            toks, start_line = [], None
            i += len(delim)
            raw_start = i
            continue
        if start_line is None:
            start_line = line
            raw_start = i
        if c in '\'"':
            m = (SQ_RE if c == "'" else DQ_RE).match(text, i)
            if m:
                body, j = m.group(1), m.end()
            else:
                body, j = text[i + 1:], n
            val = body
            if '\\' in body or c + c in body:
                val = STR_PIECE_RE[c].sub(lambda mm: c if mm.group(0) == c + c else ESC.get(mm.group(1), mm.group(1)), body)
            toks.append(Tok('str', val, line))
            line += body.count('\n')
            i = j
            continue
        if c == '`':
            j = text.find('`', i + 1)
            toks.append(Tok('id', text[i + 1:j], line))
            i = j + 1
            continue
        m = NUM_RE.match(text, i)
        if m and not (text[i].isalpha()):
            # a number not glued to an identifier (e.g. 1e3 vs 1abc)
            end = m.end()
            if end < n and (text[end].isalnum() or text[end] == '_'):
                m2 = WORD_RE.match(text, i)
                toks.append(Tok('word', m2.group(0), line))
                i = m2.end()
                continue
            toks.append(Tok('num', m.group(0), line))
            i = end
            continue
        if c == '@':
            m = VAR_RE.match(text, i)
            if m:
                toks.append(Tok('var', m.group(0), line))
                i = m.end()
                continue
        if c.isalpha() or c == '_' or c == '$':
            m = WORD_RE.match(text, i)
            toks.append(Tok('word', m.group(0), line))
            i = m.end()
            continue
        two = text[i:i + 2]
        if two in PUNCT2:
            toks.append(Tok('op', two, line))
            i += 2
            continue
        toks.append(Tok('op', c, line))
        i += 1
    if toks:
        yield start_line, toks, text[raw_start:]


def kw(t, *words):
    return t is not None and t.kind == 'word' and t.val.upper() in words


# --------------------------------------------------------------------------------------------
# Values: a tuple element is a string, a number, NULL, or an expression kept as text and
# evaluated when it only uses numbers, session variables and arithmetic.
# --------------------------------------------------------------------------------------------
def tokens_text(toks):
    out = []
    for t in toks:
        if t.kind == 'str':
            out.append("'" + t.val.replace("\\", "\\\\").replace("'", "\\'") + "'")
        elif t.kind == 'id':
            out.append('`' + t.val + '`')
        else:
            out.append(t.val)
    s = ' '.join(out)
    s = re.sub(r' ?([(),.]) ?', r'\1', s)
    return s


class Expr:
    """Evaluate a small MySQL expression over constants, variables and a row."""

    def __init__(self, toks, variables, row=None, values=None):
        self.t, self.i, self.vars, self.row, self.values = toks, 0, variables, row, values

    class Unsupported(Exception):
        pass

    def peek(self, k=0):
        j = self.i + k
        return self.t[j] if j < len(self.t) else None

    def take(self):
        t = self.peek()
        self.i += 1
        return t

    def expect_op(self, v):
        t = self.take()
        if t is None or t.val != v:
            raise Expr.Unsupported(f'expected {v}')

    def parse(self):
        v = self.p_or()
        if self.peek() is not None:
            raise Expr.Unsupported(f'trailing {self.peek()}')
        return v

    def p_or(self):
        v = self.p_and()
        while kw(self.peek(), 'OR') or (self.peek() and self.peek().val == '||'):
            self.take()
            r = self.p_and()
            v = None if (v is None or r is None) and not (truthy(v) or truthy(r)) else int(truthy(v) or truthy(r))
        return v

    def p_and(self):
        v = self.p_not()
        while kw(self.peek(), 'AND') or (self.peek() and self.peek().val == '&&'):
            self.take()
            r = self.p_not()
            v = int(truthy(v) and truthy(r)) if v is not None and r is not None else (0 if v == 0 or r == 0 else None)
        return v

    def p_not(self):
        if kw(self.peek(), 'NOT'):
            self.take()
            v = self.p_not()
            return None if v is None else int(not truthy(v))
        return self.p_cmp()

    def p_cmp(self):
        v = self.p_bitor()
        while True:
            t = self.peek()
            if t is None:
                return v
            if t.kind == 'op' and t.val in ('=', '<>', '!=', '<', '>', '<=', '>='):
                self.take()
                r = self.p_bitor()
                v = compare(t.val, v, r)
                continue
            if kw(t, 'IS'):
                self.take()
                neg = False
                if kw(self.peek(), 'NOT'):
                    self.take()
                    neg = True
                if not kw(self.take(), 'NULL'):
                    raise Expr.Unsupported('IS')
                v = int((v is None) != neg)
                continue
            neg = False
            if kw(t, 'NOT') and (kw(self.peek(1), 'IN') or kw(self.peek(1), 'BETWEEN') or kw(self.peek(1), 'LIKE')):
                self.take()
                neg = True
                t = self.peek()
            if kw(t, 'IN'):
                self.take()
                self.expect_op('(')
                items = []
                if kw(self.peek(), 'SELECT'):
                    raise Expr.Unsupported('IN subquery')
                while True:
                    items.append(self.p_bitor())
                    t2 = self.take()
                    if t2 is None:
                        raise Expr.Unsupported('IN')
                    if t2.val == ')':
                        break
                    if t2.val != ',':
                        raise Expr.Unsupported('IN sep')
                if v is None:
                    v = None
                else:
                    hit = any(compare('=', v, x) == 1 for x in items)
                    v = int(hit != neg)
                continue
            if kw(t, 'BETWEEN'):
                self.take()
                lo = self.p_bitor()
                if not kw(self.take(), 'AND'):
                    raise Expr.Unsupported('BETWEEN')
                hi = self.p_bitor()
                r = compare('>=', v, lo) == 1 and compare('<=', v, hi) == 1
                v = int(r != neg)
                continue
            if kw(t, 'LIKE'):
                self.take()
                pat = self.p_bitor()
                if v is None or pat is None:
                    v = None
                else:
                    rx = '^' + ''.join('.*' if ch == '%' else '.' if ch == '_' else re.escape(ch) for ch in str(pat)) + '$'
                    v = int(bool(re.match(rx, str(v), re.I | re.S)) != neg)
                continue
            return v

    def p_bitor(self):
        v = self.p_bitand()
        while self.peek() is not None and self.peek().kind == 'op' and self.peek().val == '|':
            self.take()
            v = arith('|', v, self.p_bitand())
        return v

    def p_bitand(self):
        v = self.p_shift()
        while self.peek() is not None and self.peek().kind == 'op' and self.peek().val == '&':
            self.take()
            v = arith('&', v, self.p_shift())
        return v

    def p_shift(self):
        v = self.p_add()
        while self.peek() is not None and self.peek().kind == 'op' and self.peek().val in ('<<', '>>'):
            op = self.take().val
            v = arith(op, v, self.p_add())
        return v

    def p_add(self):
        v = self.p_mul()
        while self.peek() is not None and self.peek().kind == 'op' and self.peek().val in ('+', '-'):
            op = self.take().val
            v = arith(op, v, self.p_mul())
        return v

    def p_mul(self):
        v = self.p_unary()
        while self.peek() is not None and ((self.peek().kind == 'op' and self.peek().val in ('*', '/', '%'))
                                           or kw(self.peek(), 'DIV', 'MOD')):
            op = self.take().val.upper()
            v = arith(op, v, self.p_unary())
        return v

    def p_unary(self):
        t = self.peek()
        if t is not None and t.kind == 'op' and t.val in ('-', '+', '~', '!'):
            self.take()
            v = self.p_unary()
            if v is None:
                return None
            if t.val == '-':
                return -num(v)
            if t.val == '~':
                return (~int(num(v))) & 0xFFFFFFFFFFFFFFFF
            if t.val == '!':
                return int(not truthy(v))
            return num(v)
        return self.p_atom()

    def p_atom(self):
        t = self.take()
        if t is None:
            raise Expr.Unsupported('eof')
        if t.kind == 'num':
            return parse_num(t.val)
        if t.kind == 'str':
            return t.val
        if t.kind == 'var':
            if t.val in self.vars:
                return self.vars[t.val]
            raise Expr.Unsupported(f'unknown variable {t.val}')
        if t.kind == 'op' and t.val == '(':
            if kw(self.peek(), 'SELECT'):
                raise Expr.Unsupported('subquery')
            v = self.p_or()
            self.expect_op(')')
            return v
        if kw(t, 'NULL'):
            return None
        if kw(t, 'TRUE'):
            return 1
        if kw(t, 'FALSE'):
            return 0
        if t.kind in ('id', 'word'):
            nxt = self.peek()
            if nxt is not None and nxt.kind == 'op' and nxt.val == '(' and t.kind == 'word':
                return self.p_func(t.val.upper())
            name = t.val
            if nxt is not None and nxt.kind == 'op' and nxt.val == '.':  # alias.column
                self.take()
                name = self.take().val
            if self.row is None:
                raise Expr.Unsupported(f'column {name} outside a row')
            lk = {k.lower(): k for k in self.row}
            if name.lower() not in lk:
                raise Expr.Unsupported(f'column {name} not in row')
            return self.row[lk[name.lower()]]
        raise Expr.Unsupported(f'atom {t}')

    def p_func(self, name):
        if name == 'VALUES' and self.values is not None:
            self.expect_op('(')
            c = self.take().val
            self.expect_op(')')
            lk = {k.lower(): k for k in self.values}
            if c.lower() not in lk:
                raise Expr.Unsupported(f'VALUES({c})')
            return self.values[lk[c.lower()]]
        self.expect_op('(')
        args = []
        if self.peek() is not None and self.peek().val == ')':
            self.take()
        else:
            while True:
                args.append(self.p_or())
                t = self.take()
                if t is None:
                    raise Expr.Unsupported('func')
                if t.val == ')':
                    break
                if t.val != ',':
                    raise Expr.Unsupported('func sep')
        if name == 'VALUES' and self.values is not None:
            raise Expr.Unsupported('VALUES() handled by its caller')
        if name == 'IF' and len(args) == 3:
            return args[1] if truthy(args[0]) else args[2]
        if name in ('IFNULL', 'COALESCE'):
            return next((a for a in args if a is not None), None)
        if name == 'CONCAT':
            return None if any(a is None for a in args) else ''.join(fmt_num(a) for a in args)
        if name in ('GREATEST', 'LEAST') and args and None not in args:
            return (max if name == 'GREATEST' else min)(num(a) for a in args)
        if name == 'ROUND' and args:
            return round(num(args[0]), int(num(args[1])) if len(args) > 1 else 0)
        if name == 'FLOOR' and args:
            import math
            return math.floor(num(args[0]))
        raise Expr.Unsupported(f'function {name}')


def truthy(v):
    if v is None:
        return False
    if isinstance(v, str):
        try:
            return float(v) != 0
        except ValueError:
            return False
    return v != 0


def parse_num(s):
    s = str(s)
    if s.lower().startswith('0x'):
        return int(s, 16)
    if re.fullmatch(r'-?\d+', s):
        return int(s)
    return float(s)


def num(v):
    if isinstance(v, (int, float)):
        return v
    if v is None:
        return 0
    try:
        return parse_num(v.strip())
    except (ValueError, AttributeError):
        m = re.match(r'\s*-?\d+(\.\d+)?', str(v))
        return parse_num(m.group(0)) if m else 0


def arith(op, a, b):
    if a is None or b is None:
        return None
    a, b = num(a), num(b)
    if op == '+':
        return a + b
    if op == '-':
        return a - b
    if op == '*':
        return a * b
    if op == '/':
        return None if b == 0 else a / b
    if op in ('%', 'MOD'):
        return None if b == 0 else a % b
    if op == 'DIV':
        return None if b == 0 else int(a // b)
    a, b = int(a), int(b)
    return {'|': a | b, '&': a & b, '<<': a << b, '>>': a >> b}[op]


def compare(op, a, b):
    if a is None or b is None:
        return None
    if isinstance(a, str) and isinstance(b, str):
        x, y = a.lower(), b.lower()
    else:
        x, y = num(a), num(b)
    return int({'=': x == y, '<>': x != y, '!=': x != y, '<': x < y, '>': x > y, '<=': x <= y, '>=': x >= y}[op])


def fmt_num(v):
    if v is None:
        return None
    if isinstance(v, float):
        if v.is_integer() and abs(v) < 1e15:
            return str(int(v))
        return repr(v)
    return str(v)


def same_value(a, b):
    """Equal as MySQL stores them: FLOAT columns keep about six significant digits."""
    if a == b:
        return True
    if a is None or b is None:
        return False
    sa, sb = str(a), str(b)
    if not re.search(r'[.eE]', sa + sb):
        return sa == sb          # integers and text compare exactly
    try:
        x, y = float(a), float(b)
    except (TypeError, ValueError):
        return False
    return abs(x - y) <= 1e-5 * max(1.0, abs(x), abs(y))


def canon(v):
    """Canonical text of a value for comparison between SQL and the database."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return fmt_num(v)
    s = str(v)
    if re.fullmatch(r'-?\d+\.\d+', s):
        f = float(s)
        return fmt_num(f)
    return s


# --------------------------------------------------------------------------------------------
# Statement parsing
# --------------------------------------------------------------------------------------------
def split_top(toks, sep=','):
    parts, depth, cur = [], 0, []
    for t in toks:
        if t.kind == 'op' and t.val == '(':
            depth += 1
        elif t.kind == 'op' and t.val == ')':
            depth -= 1
        if depth == 0 and t.kind == 'op' and t.val == sep:
            parts.append(cur)
            cur = []
        else:
            cur.append(t)
    parts.append(cur)
    return parts


def read_table_name(toks, i):
    """schema.table or table at toks[i]; returns (schema, table, next index)."""
    a = toks[i].val
    if i + 2 < len(toks) and toks[i + 1].kind == 'op' and toks[i + 1].val == '.':
        return a, toks[i + 2].val, i + 3
    return None, a, i + 1


def value_of(elem, variables):
    if len(elem) == 1:
        t = elem[0]
        if t.kind == 'str':
            return t.val, True
        if t.kind == 'num':
            return parse_num(t.val), True
        if kw(t, 'NULL'):
            return None, True
    try:
        return Expr(elem, variables).parse(), True
    except Expr.Unsupported:
        return '<expr> ' + tokens_text(elem), False


class Statement:
    __slots__ = ('file', 'line', 'op', 'schema', 'table', 'columns', 'rows', 'row_lines', 'text', 'toks',
                 'flags', 'note', 'replay', 'upsert')

    def __init__(self, file, line, op, toks, text):
        self.file, self.line, self.op, self.toks, self.text = file, line, op, toks, text
        self.schema = self.table = None
        self.columns, self.rows, self.row_lines = None, [], []
        self.flags, self.note, self.replay = set(), '', ''
        self.upsert = None


def parse_statement(file, line, toks, raw, variables):
    head = toks[0].val.upper() if toks[0].kind == 'word' else toks[0].val
    st = Statement(file, line, head, toks, raw)
    if head in ('INSERT', 'REPLACE'):
        i = 1
        while i < len(toks) and kw(toks[i], 'IGNORE', 'LOW_PRIORITY', 'DELAYED', 'HIGH_PRIORITY', 'INTO'):
            if kw(toks[i], 'IGNORE'):
                st.flags.add('IGNORE')
            i += 1
        st.schema, st.table, i = read_table_name(toks, i)
        if i < len(toks) and toks[i].kind == 'op' and toks[i].val == '(' and not kw(toks[i + 1], 'SELECT'):
            j = i + 1
            depth = 1
            while depth:
                if toks[j].val == '(':
                    depth += 1
                elif toks[j].val == ')':
                    depth -= 1
                j += 1
            st.columns = [t.val for t in toks[i + 1:j - 1] if t.kind in ('id', 'word')]
            i = j
        if i < len(toks) and kw(toks[i], 'VALUES', 'VALUE'):
            i += 1
            # tuples until ON DUPLICATE / AS alias / end
            end = len(toks)
            depth = 0
            for k in range(i, len(toks)):
                if toks[k].val == '(':
                    depth += 1
                elif toks[k].val == ')':
                    depth -= 1
                elif depth == 0 and (kw(toks[k], 'ON') or kw(toks[k], 'AS')):
                    end = k
                    break
            if end < len(toks):
                if kw(toks[end], 'ON'):
                    st.flags.add('UPSERT')
                    st.upsert = toks[end + 4:]
                    st.note = tokens_text(toks[end + 4:]) if len(toks) > end + 4 else ''
            for tup in split_top(toks[i:end]):
                if not tup:
                    continue
                if tup[0].val != '(' or tup[-1].val != ')':
                    st.flags.add('BADTUPLE')
                    continue
                elems = split_top(tup[1:-1])
                vals, ok = [], True
                for e in elems:
                    v, good = value_of(e, variables)
                    ok &= good
                    vals.append(v)
                if not ok:
                    st.flags.add('EXPR')
                st.rows.append(vals)
                st.row_lines.append(tup[0].line)
            st.op = head
        elif i < len(toks) and kw(toks[i], 'SET'):
            assigns = split_top(toks[i + 1:])
            cols, vals = [], []
            for a in assigns:
                if len(a) >= 3 and a[1].val == '=':
                    cols.append(a[0].val)
                    vals.append(value_of(a[2:], variables)[0])
            st.columns, st.rows, st.row_lines = cols, [vals], [toks[i].line]
        else:
            st.op = head + '_SELECT'
            st.upsert = toks[i:]
    elif head == 'UPDATE':
        i = 1
        while kw(toks[i], 'LOW_PRIORITY', 'IGNORE'):
            i += 1
        st.schema, st.table, i = read_table_name(toks, i)
    elif head == 'DELETE':
        i = 1
        while kw(toks[i], 'LOW_PRIORITY', 'QUICK', 'IGNORE'):
            i += 1
        if kw(toks[i], 'FROM'):
            st.schema, st.table, _ = read_table_name(toks, i + 1)
        else:
            st.flags.add('MULTI')
            # DELETE alias FROM table AS alias ...
            for k in range(i, len(toks)):
                if kw(toks[k], 'FROM'):
                    st.schema, st.table, _ = read_table_name(toks, k + 1)
                    break
    elif head in ('CREATE', 'DROP', 'ALTER', 'TRUNCATE', 'RENAME'):
        i = 1
        while i < len(toks) and kw(toks[i], 'TEMPORARY', 'TABLE', 'IF', 'NOT', 'EXISTS', 'ONLINE', 'IGNORE'):
            if kw(toks[i], 'TEMPORARY'):
                st.flags.add('TEMPORARY')
            if kw(toks[i], 'EXISTS'):
                st.flags.add('IFEXISTS')
            i += 1
        sub = toks[1].val.upper() if len(toks) > 1 else ''
        if head == 'CREATE' and sub in ('PROCEDURE', 'FUNCTION', 'TRIGGER', 'VIEW', 'DEFINER', 'OR', 'INDEX', 'DATABASE', 'SCHEMA'):
            st.op = head + '_' + sub
            m = next((k for k in range(1, len(toks)) if kw(toks[k], 'PROCEDURE', 'FUNCTION', 'VIEW', 'TRIGGER')), None)
            if m is not None and m + 1 < len(toks):
                st.schema, st.table, _ = read_table_name(toks, m + 1)
        elif head == 'DROP' and sub in ('PROCEDURE', 'FUNCTION', 'TRIGGER', 'VIEW', 'INDEX', 'DATABASE', 'SCHEMA'):
            st.op = head + '_' + sub
            j = 2
            while j < len(toks) and kw(toks[j], 'IF', 'EXISTS'):
                j += 1
            if j < len(toks):
                st.schema, st.table, _ = read_table_name(toks, j)
        elif i < len(toks) and toks[i].kind in ('id', 'word'):
            if head == 'RENAME':
                st.schema, st.table, _ = read_table_name(toks, 2)
            else:
                st.schema, st.table, _ = read_table_name(toks, i)
    elif head == 'CALL':
        st.schema, st.table, _ = read_table_name(toks, 1)
    return st


# --------------------------------------------------------------------------------------------
# The model: tables keyed by primary key, statements replayed in updater order
# --------------------------------------------------------------------------------------------
class Table:
    def __init__(self, name, columns=None, pk=None, defaults=None):
        self.name = name
        self.columns = list(columns or [])
        self.pk = list(pk or [])
        self.defaults = dict(defaults or {})
        self.rows = collections.OrderedDict()   # key -> dict
        self.origin = {}                         # key -> 'file:line'
        self.seq = 0

    def colmap(self):
        return {c.lower(): c for c in self.columns}

    def key_of(self, row):
        if self.pk:
            lk = {k.lower(): v for k, v in row.items()}
            return tuple(canon(lk.get(c.lower())) for c in self.pk)
        self.seq += 1
        return ('#', self.seq)


def parse_create(st):
    """columns, pk, defaults of a CREATE TABLE statement."""
    toks = st.toks
    start = next(k for k, t in enumerate(toks) if t.val == '(')
    depth, end = 0, None
    for k in range(start, len(toks)):
        if toks[k].val == '(':
            depth += 1
        elif toks[k].val == ')':
            depth -= 1
            if depth == 0:
                end = k
                break
    cols, pk, defaults = [], [], {}
    for part in split_top(toks[start + 1:end]):
        if not part:
            continue
        p0 = part[0]
        if kw(p0, 'PRIMARY'):
            inner = [t.val for t in part if t.kind in ('id', 'word') and t.val.upper() not in ('PRIMARY', 'KEY', 'USING', 'BTREE', 'HASH')]
            pk = inner
        elif kw(p0, 'KEY', 'INDEX', 'UNIQUE', 'CONSTRAINT', 'FOREIGN', 'FULLTEXT', 'CHECK', 'SPATIAL'):
            continue
        else:
            name = p0.val
            cols.append(name)
            for k, t in enumerate(part):
                if kw(t, 'DEFAULT') and k + 1 < len(part):
                    nx = part[k + 1]
                    if nx.kind == 'str':
                        defaults[name] = nx.val
                    elif nx.kind == 'num':
                        defaults[name] = parse_num(nx.val)
                    elif nx.val == '-' and k + 2 < len(part):
                        defaults[name] = -parse_num(part[k + 2].val)
                    elif kw(nx, 'NULL'):
                        defaults[name] = None
                    elif kw(nx, 'CURRENT_TIMESTAMP'):
                        defaults[name] = '<CURRENT_TIMESTAMP>'
                if kw(t, 'PRIMARY') and k + 1 < len(part) and kw(part[k + 1], 'KEY'):
                    pk = [name]
    return cols, pk, defaults


def where_tokens(toks):
    for k, t in enumerate(toks):
        if kw(t, 'WHERE'):
            return toks[k + 1:]
    return None


def strip_tail(toks):
    """Drop ORDER BY / LIMIT tails (not used by the module SQL with effect on sets)."""
    for k, t in enumerate(toks):
        if kw(t, 'ORDER', 'LIMIT'):
            return toks[:k], True
    return toks, False


class Model:
    def __init__(self, schema_lookup):
        self.tables = {}
        self.schema_lookup = schema_lookup  # name -> (columns, pk) from the database, or None
        self.unreplayed = []

    def table(self, name, create=True):
        k = name.lower()
        if k not in self.tables and create:
            info = self.schema_lookup(name)
            if info:
                self.tables[k] = Table(name, info[0], info[1], info[2] if len(info) > 2 else None)
            else:
                self.tables[k] = Table(name)
        return self.tables.get(k)

    def apply(self, st, variables):
        op, name = st.op, st.table
        try:
            if op in ('INSERT', 'REPLACE'):
                t = self.table(name)
                cols = st.columns or t.columns
                if not cols:
                    raise Expr.Unsupported('no column list and no known schema')
                cm = t.colmap()
                for c in cols:
                    if c.lower() not in cm:
                        t.columns.append(c)
                        cm[c.lower()] = c
                upd = None
                if 'UPSERT' in st.flags:
                    upd = []
                    for asg in split_top(st.upsert or []):
                        if len(asg) < 3 or asg[1].val != '=':
                            raise Expr.Unsupported('ON DUPLICATE KEY UPDATE form')
                        upd.append((asg[0].val, asg[2:]))
                for vals, ln in zip(st.rows, st.row_lines):
                    if len(vals) != len(cols):
                        raise Expr.Unsupported(f'tuple width {len(vals)} != {len(cols)}')
                    row = {cm[c.lower()]: v for c, v in zip(cols, vals)}
                    for c in t.columns:
                        if c not in row:
                            row[c] = t.defaults.get(c)
                    key = t.key_of(row)
                    where = f'{st.file}:{ln}'
                    if key in t.rows:
                        if op == 'REPLACE':
                            t.rows[key] = row
                            t.origin[key] = where
                        elif upd is not None:
                            old = dict(t.rows[key])
                            new = dict(old)
                            for dst, e in upd:
                                new[cm.get(dst.lower(), dst)] = Expr(e, variables, new, row).parse()
                            t.rows[key] = new
                            t.origin[key] = t.origin.get(key, '') + f' ~{where}'
                        elif 'IGNORE' in st.flags:
                            pass
                        else:
                            st.note = (st.note + '; ' if st.note else '') + 'duplicate key (MySQL would stop here)'
                    else:
                        t.rows[key] = row
                        t.origin[key] = where
                return 'applied'
            if op == 'UPDATE':
                toks = st.toks
                # only a single table: UPDATE t SET ... [WHERE ...]
                setk = next((k for k, x in enumerate(toks) if kw(x, 'SET')), None)
                if setk is None or setk != (4 if st.schema else 2):
                    raise Expr.Unsupported('UPDATE with alias or join')
                body, cut = strip_tail(toks[setk + 1:])
                if cut:
                    raise Expr.Unsupported('ORDER/LIMIT')
                wk = next((k for k, x in enumerate(body) if kw(x, 'WHERE')), None)
                sets = body if wk is None else body[:wk]
                cond = None if wk is None else body[wk + 1:]
                assigns = []
                for a in split_top(sets):
                    if len(a) < 3 or a[1].val != '=':
                        raise Expr.Unsupported('SET form')
                    assigns.append((a[0].val, a[2:]))
                t = self.table(name)
                cm = t.colmap()
                n = 0
                for key, row in list(t.rows.items()):
                    if cond is None or truthy(Expr(cond, variables, row).parse()):
                        new = dict(row)
                        for c, e in assigns:
                            new[cm.get(c.lower(), c)] = Expr(e, variables, new).parse()
                        t.rows[key] = new
                        t.origin[key] = t.origin.get(key, '') + f' +{st.file}:{st.line}'
                        n += 1
                st.note = f'{n} rows'
                return 'applied'
            if op == 'DELETE':
                if 'MULTI' in st.flags:
                    raise Expr.Unsupported('multi-table DELETE')
                toks = st.toks
                fk = next(k for k, x in enumerate(toks) if kw(x, 'FROM'))
                after = fk + (4 if st.schema else 2)
                rest, cut = strip_tail(toks[after:])
                if cut:
                    raise Expr.Unsupported('ORDER/LIMIT')
                if rest and not kw(rest[0], 'WHERE'):
                    raise Expr.Unsupported('DELETE with alias/using')
                cond = rest[1:] if rest else None
                t = self.table(name)
                n = 0
                for key, row in list(t.rows.items()):
                    if cond is None or truthy(Expr(cond, variables, row).parse()):
                        del t.rows[key]
                        t.origin.pop(key, None)
                        n += 1
                st.note = f'{n} rows'
                return 'applied'
            if op in ('INSERT_SELECT', 'REPLACE_SELECT'):
                body = st.upsert or []
                if not body or not kw(body[0], 'SELECT'):
                    raise Expr.Unsupported('INSERT ... SELECT form')
                if any(kw(x, 'JOIN', 'GROUP', 'UNION', 'HAVING', 'ORDER', 'LIMIT', 'DISTINCT') for x in body):
                    raise Expr.Unsupported('INSERT ... SELECT with join/group/union')
                fk = next((k for k, x in enumerate(body) if kw(x, 'FROM')), None)
                if fk is None:
                    raise Expr.Unsupported('INSERT ... SELECT without FROM')
                exprs = split_top(body[1:fk])
                ssch, src, j = read_table_name(body, fk + 1)
                if j < len(body) and kw(body[j], 'AS'):
                    j += 2
                elif j < len(body) and body[j].kind in ('id', 'word') and not kw(body[j], 'WHERE'):
                    j += 1
                cond = None
                if j < len(body):
                    if not kw(body[j], 'WHERE'):
                        raise Expr.Unsupported('INSERT ... SELECT tail')
                    cond = body[j + 1:]
                if any(t.val == '(' and kw(nx, 'SELECT') for t, nx in zip(body, body[1:])):
                    raise Expr.Unsupported('INSERT ... SELECT with subquery')
                srct = self.tables.get(src.lower())
                if srct is None or (not srct.rows and not is_custom(src)):
                    raise Expr.Unsupported(f'source table {src} not modelled')
                t = self.table(name)
                cols = st.columns or t.columns
                if len(cols) != len(exprs):
                    raise Expr.Unsupported('INSERT ... SELECT width')
                cm = t.colmap()
                n = 0
                for srow in list(srct.rows.values()):
                    if cond is not None and not truthy(Expr(cond, variables, srow).parse()):
                        continue
                    row = {cm.get(c.lower(), c): Expr(e, variables, srow).parse() for c, e in zip(cols, exprs)}
                    for c in t.columns:
                        row.setdefault(c, t.defaults.get(c))
                    key = t.key_of(row)
                    if key in t.rows and op == 'INSERT_SELECT':
                        if 'IGNORE' in st.flags:
                            continue
                        st.note = (st.note + '; ' if st.note else '') + 'duplicate key (MySQL would stop here)'
                        continue
                    t.rows[key] = row
                    t.origin[key] = f'{st.file}:{st.line}'
                    n += 1
                st.note = f'{n} rows from {src}'
                return 'applied'
            if op == 'CALL':
                raise Expr.Unsupported('procedure call')
            if op in ('EXECUTE',):
                raise Expr.Unsupported('dynamic SQL (PREPARE/EXECUTE)')
            if op == 'TRUNCATE':
                t = self.table(name)
                t.rows.clear()
                return 'applied'
            if op == 'CREATE' and name:
                if any(kw(x, 'SELECT', 'LIKE') for x in st.toks[3:4]):
                    raise Expr.Unsupported('CREATE ... SELECT/LIKE')
                k = name.lower()
                if k in self.tables and self.tables[k].columns and 'IFEXISTS' in st.flags:
                    return 'applied (exists)'
                try:
                    cols, pk, defaults = parse_create(st)
                except (StopIteration, IndexError):
                    raise Expr.Unsupported('CREATE form')
                old = self.tables.get(k)
                self.tables[k] = Table(name, cols, pk, defaults)
                if old is not None and old.rows:
                    self.tables[k].rows = old.rows
                return 'applied'
            if op == 'DROP' and name:
                self.tables.pop(name.lower(), None)
                return 'applied'
            if op == 'ALTER' and name:
                t = self.table(name)
                txt = tokens_text(st.toks)
                for m in re.finditer(r'ADD(?: COLUMN)? `?(\w+)`? [^,]*?(?:DEFAULT (\'[^\']*\'|-?[\d.]+|NULL))?(?:,|$)', txt, re.I):
                    c = m.group(1)
                    if c.upper() in ('INDEX', 'KEY', 'PRIMARY', 'UNIQUE', 'CONSTRAINT'):
                        continue
                    if c.lower() not in t.colmap():
                        t.columns.append(c)
                        dv = m.group(2)
                        dv = None if dv is None or dv.upper() == 'NULL' else (dv.strip("'") if dv.startswith("'") else parse_num(dv))
                        t.defaults[c] = dv
                        for row in t.rows.values():
                            row.setdefault(c, dv)
                return 'applied (columns only)'
            if op == 'SET':
                for a in split_top(st.toks[1:]):
                    if len(a) >= 3 and a[0].kind == 'var' and a[1].val in ('=', ':='):
                        try:
                            variables[a[0].val] = Expr(a[2:], variables).parse()
                        except Expr.Unsupported:
                            variables.pop(a[0].val, None)
                            st.note = (st.note + '; ' if st.note else '') + f'{a[0].val} not evaluable'
                return 'applied'
        except Expr.Unsupported as e:
            self.unreplayed.append((st, str(e)))
            return f'unreplayed: {e}'
        except (KeyError, IndexError, StopIteration) as e:
            self.unreplayed.append((st, repr(e)))
            return f'unreplayed: {e!r}'
        return 'not replayed (no effect on rows)'


# --------------------------------------------------------------------------------------------
# Inputs
# --------------------------------------------------------------------------------------------
def git(ref, *args):
    return subprocess.run(['git', '-C', str(ref), *args], capture_output=True, text=True, encoding='utf-8',
                          errors='replace').stdout


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def module_sql_files(ref):
    root = ref / MODULE
    out = []
    for p in sorted((root / 'data' / 'sql').rglob('*.sql')):
        rel = p.relative_to(ref).as_posix()
        if '/db-world/' in rel:
            role, db, applied = 'module-world', 'world', True
        elif '/db-characters/' in rel:
            role, db, applied = 'module-characters', 'characters', True
        elif '/optional/' in rel:
            role, db, applied = 'module-optional', 'world' if 'world' in p.name else 'characters', False
        else:
            role, db, applied = 'module-other', 'world', False
        out.append((rel, role, db, applied))
    for p in sorted((root / 'docs' / 'manual-sql-postinstall').glob('*.sql')):
        rel = p.relative_to(ref).as_posix()
        db = 'characters' if 'Character' in p.name else 'world'
        out.append((rel, 'module-manual', db, False))
    return out


def core_sql_files(ref):
    # files whose content names Manastorm, and files whose name does (zz_manastorm_cogsworth_ranks.sql
    # names it only in its file name)
    names = git(ref, 'grep', '-il', 'manastorm', 'HEAD', '--', 'data/sql').split('\n')
    names += [n for n in git(ref, 'ls-files', '--', 'data/sql').split('\n') if 'manastorm' in n.lower()]
    names = sorted({n.strip().split(':', 1)[-1] for n in names if n.strip()})
    out = []
    for n in names:
        n = n.strip()
        if not n:
            continue
        rel = n.split(':', 1)[1] if n.startswith('HEAD:') else n
        named = 'manastorm' in Path(rel).name.lower()
        dbn = 'characters' if 'characters' in rel else 'world'
        if '/updates/' in rel:
            # applied by the updater; a file not named for Manastorm counts only for its rows that name it
            out.append((rel, 'core-update' + ('' if named else '-rows-naming-manastorm'), dbn, True))
        else:
            out.append((rel, 'core-dump-rows-naming-manastorm', dbn, False))
    return sorted(out)


class DB:
    def __init__(self, mysql, shm):
        self.mysql, self.shm = str(mysql), shm

    def query(self, sql, schema=None):
        args = [self.mysql, '--protocol=MEMORY', f'--shared-memory-base-name={self.shm}', '-uroot',
                '--default-character-set=utf8mb4', '-B', '--raw', '--skip-column-names']
        if schema:
            args.insert(1, f'--database={schema}')
        p = subprocess.run(args, input=(sql + ';\n').encode('utf-8'), capture_output=True)
        if p.returncode:
            raise RuntimeError(p.stderr.decode('utf-8', 'replace') + '\n' + sql[:300])
        out = p.stdout.decode('utf-8', 'surrogateescape').replace('\r\n', '\n')
        rows = []
        for ln in out.split('\n'):
            if ln == '':
                continue
            rows.append([None if f == 'NULL' else f for f in ln.split('\t')])
        return rows

    def rows(self, schema, table, cols, where=None):
        # the value escaped first, the NULL marker after it (marking first had the marker escaped too: every NULL
        # came back as the text "\N")
        sel = ', '.join(f"IFNULL(REPLACE(REPLACE(REPLACE(CAST(`{c}` AS CHAR), '\\\\', '\\\\\\\\'), '\\t', '\\\\t'), '\\n', '\\\\n'), '\\\\N')" for c in cols)
        q = f'SELECT {sel} FROM `{schema}`.`{table}`' + (f' WHERE {where}' if where else '')
        out = []
        for r in self.query(q):
            out.append([None if v == '\\N' else v.replace('\\n', '\n').replace('\\t', '\t').replace('\\\\', '\\') for v in r])
        return out


def db_schema_info(db, schemas):
    info = {}
    for s in schemas:
        cols = collections.defaultdict(list)
        pks = collections.defaultdict(list)
        defaults = collections.defaultdict(dict)
        for t, c, key, d in db.query(
                "SELECT table_name, column_name, column_key, column_default FROM information_schema.columns "
                f"WHERE table_schema='{s}' ORDER BY table_name, ordinal_position"):
            cols[t].append(c)
            if d is not None:
                defaults[t][c] = parse_num(d) if re.fullmatch(r'-?\d+(\.\d+)?', d) else d
        for t, c in db.query(
                "SELECT table_name, column_name FROM information_schema.key_column_usage "
                f"WHERE table_schema='{s}' AND constraint_name='PRIMARY' ORDER BY table_name, ordinal_position"):
            pks[t].append(c)
        info[s] = {t.lower(): (cols[t], pks.get(t, []), defaults.get(t, {}), t) for t in cols}
    return info


# --------------------------------------------------------------------------------------------
# C++ constants and config
# --------------------------------------------------------------------------------------------
CONST_RES = [
    re.compile(r'\bconstexpr\s+(?:static\s+)?(?:u?int(?:8|16|32|64)?|std::u?int\d+_t|size_t|float|double|auto)\s+(\w+)\s*=\s*([-+]?(?:0x[0-9A-Fa-f]+|\d+(?:\.\d+)?)[uUlLfF]*)\s*;'),
    re.compile(r'\b(?:static\s+)?const\s+(?:u?int(?:8|16|32|64)?|float|double)\s+(\w+)\s*=\s*([-+]?(?:0x[0-9A-Fa-f]+|\d+(?:\.\d+)?)[uUlLfF]*)\s*;'),
    re.compile(r'^\s*#\s*define\s+(\w+)\s+\(?([-+]?(?:0x[0-9A-Fa-f]+|\d+(?:\.\d+)?))[uUlLfF]*\)?\s*$'),
    re.compile(r'^\s*(\w+)\s*=\s*([-+]?(?:0x[0-9A-Fa-f]+|\d+))[uUlL]*\s*,?\s*(?://.*)?$'),  # enum members
]
CONFIG_HEAD_RE = re.compile(r'GetOption<\s*([\w:]+)\s*>\s*\(\s*"([^"]+)"')
CONFIG_RE2 = re.compile(r'Get(?:Bool|Int|Float|String)Default\s*\(\s*"([^"]+)"\s*,\s*([^)]*?)\)')


def cpp_files(ref):
    files = []
    for p in sorted((ref / MODULE / 'src').glob('*')):
        if p.suffix in ('.cpp', '.h'):
            files.append(p)
    names = git(ref, 'grep', '-il', 'manastorm', 'HEAD', '--', 'src').split('\n')
    for n in names:
        n = n.strip()
        if n:
            files.append(ref / (n.split(':', 1)[1] if n.startswith('HEAD:') else n))
    for extra in ('src/server/coa/AscensionManastorm.cpp',):
        p = ref / extra
        if p.exists() and p not in files:
            files.append(p)
    return files


def scan_cpp(ref):
    consts, configs = [], []
    for p in cpp_files(ref):
        rel = p.relative_to(ref).as_posix()
        try:
            lines = p.read_text(encoding='utf-8', errors='replace').split('\n')
        except OSError:
            continue
        for ln, s in enumerate(lines, 1):
            for rx in CONST_RES:
                m = rx.search(s)
                if m:
                    name, val = m.group(1), re.sub(r'[uUlLfF]+$', '', m.group(2))
                    if rx is CONST_RES[3] and not re.match(r'^[A-Z][A-Za-z0-9_]*$', name):
                        continue
                    consts.append((rel, ln, name, val, s.strip()[:200]))
                    break
            for m in CONFIG_HEAD_RE.finditer(s):
                # the default runs to the call's closing parenthesis, which may be lines later
                rest = s[m.end():] + ' ' + ' '.join(x.strip() for x in lines[ln:ln + 4])
                depth, j = 1, 0
                while j < len(rest) and depth:
                    depth += {'(': 1, ')': -1}.get(rest[j], 0)
                    j += 1
                dflt = rest[:j - 1].strip().lstrip(',').strip() if depth == 0 else rest.strip()
                configs.append(('cpp', rel, ln, m.group(2), dflt, m.group(1), s.strip()[:200]))
            for m in CONFIG_RE2.finditer(s):
                configs.append(('cpp', rel, ln, m.group(1), m.group(2).strip(), '', s.strip()[:200]))
    return consts, configs


def scan_conf(ref):
    rows = []
    files = [ref / MODULE / 'conf' / 'manastorm-endless.conf.dist']
    for extra in ('src/server/coa/conf/coa.conf.dist', 'src/server/apps/worldserver/worldserver.conf.dist'):
        if (ref / extra).exists():
            files.append(ref / extra)
    for p in files:
        rel = p.relative_to(ref).as_posix()
        lines = p.read_text(encoding='utf-8', errors='replace').split('\n')
        comment = []
        for ln, s in enumerate(lines, 1):
            st = s.strip()
            if st.startswith('#'):
                comment.append(st.lstrip('#').strip())
                continue
            m = re.match(r'^([A-Za-z][\w.]*)\s*=\s*(.*)$', st)
            if m:
                key, val = m.group(1), m.group(2).strip()
                text = ' '.join(c for c in comment if c)[-600:]
                if 'module-manastorm' in rel or 'manastorm' in (key + ' ' + text).lower() or 'endless' in rel:
                    rows.append(('conf', rel, ln, key, val, '', text))
                comment = []
            elif not st:
                comment = []
    return rows


# --------------------------------------------------------------------------------------------
# The server's Manastorm DBCs (the module reads Manastorm.dbc in Mode 2; the others are the
# native client's tables the server carries). Layouts from the module's own reader
# (ManastormDataStore.cpp: 9 words; ManastormDefines.h: words 0-3 identity, 4-8 floats) and,
# for the others, the words as stored: an integer, or a float marked f when the word is not a
# small integer. No semantics are claimed for words the source does not name.
# --------------------------------------------------------------------------------------------
DBC_LAYOUTS = {
    'Manastorm': ['segment_id', 'map_id', 'difficulty', 'dungeon_encounter_id', 'w4f_reward_end_mult',
                  'w5f_reward_encounter_mult', 'w6f_experience_factor1', 'w7f_unresolved', 'w8f_experience_factor2'],
    'ManastormMessages': None,
    'ManastormModifiers': [f'w{i}' for i in range(15)],
    'ManastormPlayerGroupModifiers': [f'w{i}' for i in range(5)],
}


def word_text(u):
    import struct
    if u < 0x01000000:
        return str(u)
    f = struct.unpack('<f', struct.pack('<I', u))[0]
    if f != f or abs(f) > 1e9:
        return str(u)
    return f'{f:.6g}f'


def dump_dbcs(dbc_dir, out):
    import struct
    rows_out = {}
    for name, layout in DBC_LAYOUTS.items():
        p = Path(dbc_dir) / f'{name}.dbc'
        if not p.exists():
            rows_out[name] = 'absent'
            continue
        b = p.read_bytes()
        magic, n, f, rs, ss = struct.unpack('<4s4I', b[:20])
        sb = b[20 + n * rs:]

        def sstr(o):
            if not o or o >= len(sb):
                return ''
            return sb[o:sb.index(bytes(1), o)].decode('utf-8', 'replace')
        rows = []
        for i in range(n):
            u = struct.unpack(f'<{f}I', b[20 + i * rs:20 + i * rs + 4 * f])
            if name == 'ManastormMessages':
                other = sum(1 for k in list(range(6, 21)) + list(range(23, 38)) if sstr(u[k]))
                rows.append([u[0], u[1], u[2], u[3], sstr(u[4]), sstr(u[5]), u[21], sstr(u[22]), u[38], other])
            elif name == 'Manastorm':
                import struct as st2
                rows.append(list(u[:4]) + [f"{st2.unpack('<f', st2.pack('<I', x))[0]:.6g}" for x in u[4:9]])
            else:
                rows.append([word_text(x) for x in u])
        header = (['id', 'f1', 'f2', 'f3', 'icon', 'title_enUS', 'title_flags', 'description_enUS', 'description_flags',
                   'other_locale_strings'] if name == 'ManastormMessages' else layout)
        write_tsv(out / f'dbc_{name}.tsv', header, rows)
        rows_out[name] = f'{n} rows, {f} fields, sha256 {sha256(p)[:16]}'
    return rows_out


# --------------------------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------------------------
def tsv_cell(v):
    if v is None:
        return '\\N'
    s = fmt_num(v) if isinstance(v, (int, float)) else str(v)
    return s.replace('\\', '\\\\').replace('\t', '\\t').replace('\n', '\\n').replace('\r', '\\r')


def write_tsv(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\t'.join(header) + '\n')
        n = 0
        for r in rows:
            f.write('\t'.join(tsv_cell(v) for v in r) + '\n')
            n += 1
    return n


class Store:
    """One row per distinct record of a table: its key, its values, and every place it comes from.

    A source is `<file label>:<line>` for SQL (the label from sql_files.tsv) or `db` for the repack
    database; `via` says why a database row is in the closure. Values are positional against the
    table's columns in table_columns.tsv when a tuple gives every column, else a JSON object of the
    columns it gives."""

    def __init__(self):
        self.tables = {}     # lower name -> OrderedDict((key, data) -> [sources, ops, vias])
        self.final = {}      # lower name -> {key: data} the module's replayed final state
        self.columns = {}    # lower name -> [columns]
        self.pk = {}
        self.real = {}

    def declare(self, table, columns, pk):
        tl = table.lower()
        self.real.setdefault(tl, table)
        if columns and not self.columns.get(tl):
            self.columns[tl] = list(columns)
        if pk and not self.pk.get(tl):
            self.pk[tl] = list(pk)
        self.tables.setdefault(tl, collections.OrderedDict())

    def encode(self, tl, row):
        cols = self.columns.get(tl) or []
        lk = {k.lower(): v for k, v in row.items()}
        if cols and set(lk) == {c.lower() for c in cols}:
            data = json.dumps([canon(lk[c.lower()]) for c in cols], ensure_ascii=False, separators=(',', ':'))
        else:
            data = json.dumps({k: canon(v) for k, v in row.items()}, ensure_ascii=False, separators=(',', ':'))
        pk = self.pk.get(tl) or []
        key = '|'.join(canon(lk.get(c.lower())) or '' for c in pk) if pk and all(c.lower() in lk for c in pk) else ''
        return key, data

    def set_final(self, table, row):
        """Mark the record the module's SQL leaves after the updater-order replay."""
        tl = table.lower()
        if tl in self.tables:
            key, data = self.encode(tl, row)
            self.final.setdefault(tl, {})[key] = data

    def add(self, table, row, source, op='', via=''):
        tl = table.lower()
        self.declare(table, None, None)
        key, data = self.encode(tl, row)
        ent = self.tables[tl].setdefault((key, data), [[], set(), set()])
        ent[0].append(source)
        if op:
            ent[1].add(op)
        if via:
            ent[2].add(via)

    def rows(self, tl):
        def sk(item):
            (key, data), _ = item
            return [(0, int(x), '') if re.fullmatch(r'-?\d+', x or '') else (1, 0, x or '') for x in key.split('|')], data
        fin = self.final.get(tl, {})
        for (key, data), (srcs, ops, vias) in sorted(self.tables[tl].items(), key=sk):
            flag = 'module' if key and fin.get(key) == data else ''
            yield key, ';'.join(srcs), ','.join(sorted(ops)), '; '.join(sorted(vias)), data, flag


def jdump(d):
    return json.dumps({k: (canon(v)) for k, v in d.items()}, ensure_ascii=False, separators=(',', ':'))


# --------------------------------------------------------------------------------------------
# The objective bosses' own scripts (the module scripts no fight: each boss keeps CoA's dungeon
# script, C++ by ScriptName or SmartAI). Per boss: the script file and how it compares with the
# same path in our core, and every spell, scheduled event, cast, health phase and text, with line.
# --------------------------------------------------------------------------------------------
def _read_tsv_unesc(path):
    def unesc(c):
        if c == '\\N':
            return ''
        return re.sub(r'\\(.)', lambda m: {'t': '\t', 'n': '\n', 'r': '\r', '\\': '\\'}.get(m.group(1), m.group(1)), c) if '\\' in c else c
    if not path.exists():
        return []
    with open(path, encoding='utf-8', newline='') as f:
        r = csv.reader(f, delimiter='\t', quoting=csv.QUOTE_NONE)
        head = next(r, None)
        return [dict(zip(head, (unesc(c) for c in row))) for row in r]


SCRIPT_PATTERNS = [
    ('spell', re.compile(r'\b(SPELL_\w+)\s*=\s*(\d+)')),
    ('text', re.compile(r'\b((?:SAY|YELL|EMOTE|TEXT)_\w+)\s*=\s*(\d+)')),
    ('event', re.compile(r'\b(?:ScheduleEvent|RescheduleEvent|RepeatEvent)\s*\(\s*([\w:]+)?\s*,?\s*([^;]*?)\)\s*;')),
    ('scheduler', re.compile(r'\bscheduler\s*\.\s*Schedule\s*\(\s*([^,;]+?)\s*,')),
    ('cast', re.compile(r'\b(?:DoCast\w*|CastSpell|DoCastAOE|DoCastVictim|DoCastSelf)\s*\(([^;]*?\b(SPELL_\w+|\d{3,})\b[^;]*)\)')),
    ('talk', re.compile(r'\bTalk\s*\(\s*(\w+)')),
    ('health_phase', re.compile(r'\b(HealthBelowPct|HealthAbovePct|HealthBelowPctDamaged|GetHealthPct\s*\(\s*\)\s*[<>]=?)\s*\(?\s*(\d+)')),
    ('summon', re.compile(r'\b(SummonCreature|DoSummon\w*)\s*\(\s*(\w+)')),
    ('phase', re.compile(r'\b(SetPhase|events\.SetPhase|PHASE_\w+\s*=\s*\d+)')),
]


def find_script_file(src_root, name):
    """The file that registers a script name (new X, RegisterXAI(X), "X")."""
    pats = [re.compile(r'Register\w*\(\s*' + re.escape(name) + r'\s*[,)]'), re.compile(r'\bnew\s+' + re.escape(name) + r'\s*\('),
            re.compile(r'"' + re.escape(name) + r'"')]
    hits = []
    roots = src_root if isinstance(src_root, (list, tuple)) else [src_root]
    files = [p for r in roots for p in r.rglob('*.cpp')]
    for p in files:
        try:
            t = p.read_text(encoding='utf-8', errors='replace')
        except OSError:
            continue
        if name in t and any(rx.search(t) for rx in pats):
            hits.append(p)
    return hits


def boss_scripts(out, ref, our_core):
    cols = {r['table'].lower(): r['columns'].split(',') for r in _read_tsv_unesc(out / 'table_columns.tsv')}

    def table_rows(kind_file, table):
        res = []
        for r in _read_tsv_unesc(out / kind_file):
            if r['table'].lower() == table:
                d = json.loads(r['data'])
                res.append(dict(zip(cols[table], d)) if isinstance(d, list) else d)
        return res
    segs = [s for s in _read_tsv_unesc(out / 'custom_manastorm_segment.tsv') if s.get('final') == 'module']
    by_entry = collections.defaultdict(list)
    for s in segs:
        e = int(s['runtime_objective_creature_entry'] or 0) or int(s['objective_creature_entry'] or 0)
        by_entry[e].append(s)
    ct = {int(d['entry']): d for d in table_rows('creatures.tsv', 'creature_template')}
    smart = collections.defaultdict(list)
    for d in table_rows('scripted.tsv', 'smart_scripts'):
        if d.get('source_type') == '0':
            smart[int(d['entryorguid'])].append(d)
    texts = collections.defaultdict(list)
    for d in table_rows('scripted.tsv', 'creature_text'):
        texts[int(d['CreatureID'])].append(d)
    # every script of the tree: the core's and every module's (mod-coa-raid-difficulty holds the CoA raid bosses)
    src_root = [ref / 'src' / 'server' / 'scripts'] + sorted(p / 'src' for p in (ref / 'modules').iterdir() if (p / 'src').is_dir())
    file_cache = {}
    summary, mech = [], []
    for e in sorted(by_entry):
        t = ct.get(e, {})
        sname, ainame = t.get('ScriptName') or '', t.get('AIName') or ''
        seg_ids = ','.join(sorted({s['segment_id'] for s in by_entry[e]}, key=int))
        maps = ','.join(sorted({s['runtime_map_id'] if s['runtime_map_id'] not in ('', '0') else s['map_id'] for s in by_entry[e]}, key=int))
        enabled = sum(1 for s in by_entry[e] if s['enabled'] == '1')
        files, status, nspell, nevent = [], '', 0, 0
        if sname:
            if sname not in file_cache:
                file_cache[sname] = find_script_file(src_root, sname)
            files = file_cache[sname]
            for fp in files:
                rel = fp.relative_to(ref).as_posix()
                ours = our_core / rel
                if not ours.exists():
                    st = 'absent in our core'
                elif sha256(ours) == sha256(fp):
                    st = 'identical to our core'
                else:
                    st = 'differs from our core'
                status = (status + '; ' if status else '') + f'{rel} ({st})'
                lines = fp.read_text(encoding='utf-8', errors='replace').split('\n')
                for ln, s in enumerate(lines, 1):
                    for kind, rx in SCRIPT_PATTERNS:
                        for m in rx.finditer(s):
                            mech.append((e, t.get('name', ''), rel, ln, kind, re.sub(r'\s+', ' ', m.group(0))[:200]))
                            nspell += kind == 'spell'
                            nevent += kind in ('event', 'scheduler')
        for d in smart.get(e, []):
            mech.append((e, t.get('name', ''), 'smart_scripts', d.get('id'), 'smart',
                         f"event {d.get('event_type')}({d.get('event_param1')},{d.get('event_param2')},{d.get('event_param3')},{d.get('event_param4')}) "
                         f"phase {d.get('event_phase_mask')} chance {d.get('event_chance')} -> action {d.get('action_type')}"
                         f"({d.get('action_param1')},{d.get('action_param2')},{d.get('action_param3')}) target {d.get('target_type')}: {d.get('comment')}"))
        for d in texts.get(e, []):
            mech.append((e, t.get('name', ''), 'creature_text', f"{d.get('GroupID')}.{d.get('ID')}", 'creature_text',
                         f"type {d.get('Type')} sound {d.get('Sound')}: {d.get('Text')}"[:200]))
        if sname and not files:
            status = f'MISSING: no script file registers ScriptName {sname} anywhere in the tree'
        summary.append((e, t.get('name', ''), seg_ids, maps, enabled, len(by_entry[e]), ainame, sname, status or ('SmartAI' if ainame == 'SmartAI' else 'no script'),
                        nspell, nevent, len(smart.get(e, [])), len(texts.get(e, []))))
    write_tsv(out / 'boss_scripts.tsv', ['entry', 'name', 'segments', 'maps', 'enabled_segments', 'segments_total', 'AIName', 'ScriptName',
                                         'script file (against our core)', 'spells_defined', 'events_scheduled', 'smart_rows', 'texts'], summary)
    write_tsv(out / 'boss_mechanics.tsv', ['entry', 'name', 'source', 'line_or_id', 'kind', 'detail'], mech)
    return len(summary), len(mech)


# --------------------------------------------------------------------------------------------
# The core's own Manastorm tables (src/server/coa): the gadget upgrade ranks the module still
# uses (AscensionManastormGadgets.h), and, for the comparison with the module, the zip-era
# core-built version's hand-placed scenes (AscensionManastormData.h) and the client's
# checkpoint arrays (AscensionManastormCheckpoints.h).
# --------------------------------------------------------------------------------------------
def core_tables(ref, out):
    res = {}
    base = ref / 'src' / 'server' / 'coa'
    g = (base / 'AscensionManastormGadgets.h').read_text(encoding='utf-8', errors='replace').split('\n')
    rows = []
    for ln, t in enumerate(g, 1):
        m = re.match(r'\s*\{(\d+),\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+),\s*(true|false)\}', t)
        if m:
            rows.append(['src/server/coa/AscensionManastormGadgets.h', ln] + list(m.groups()))
    res['core_gadgets'] = write_tsv(out / 'core_gadgets.tsv', ['source', 'line', 'item', 'spell', 'previous_spell', 'family',
                                                                'rank', 'cost', 'passive'], rows)
    d = (base / 'AscensionManastormData.h').read_text(encoding='utf-8', errors='replace')
    body = d[d.find('Scenes = {{'):]
    rows = []
    spawn_rx = re.compile(r'\{(\d+),\s*(-?[\d.]+)f,\s*(-?[\d.]+)f,\s*(-?[\d.]+)f,\s*(-?[\d.]+)f\}')
    for m in re.finditer(r'\{\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+),\s*(.*?)\}\}\s*\n\s*\}', body, re.S):
        ln = d[:d.find('Scenes = {{')].count('\n') + body[:m.start()].count('\n') + 2
        spawns = spawn_rx.findall(m.group(6))
        ent, boss, guards = (spawns + [None, None])[0], (spawns + [None, None])[1], spawns[2:]
        rows.append(['src/server/coa/AscensionManastormData.h', ln, *m.group(1, 2, 3, 4, 5),
                     ' '.join(ent) if ent else '', ' '.join(boss) if boss else '',
                     '; '.join(' '.join(x) for x in guards)])
    res['core_zip_scenes'] = write_tsv(out / 'core_zip_scenes.tsv', ['source', 'line', 'stage', 'endgame_stage', 'map', 'encounter',
                                                                     'unlock', 'entrance (entry x y z o)', 'boss (entry x y z o)',
                                                                     'guards (entry x y z o; ...)'], rows)
    c = (base / 'AscensionManastormCheckpoints.h').read_text(encoding='utf-8', errors='replace')
    rows = []
    for m in re.finditer(r'(Checkpoints\d)\s*=\s*\{(.*?)\};', c, re.S):
        vals = [int(x) for x in re.findall(r'\d+', m.group(2))]
        rows += [[m.group(1), v] for v in vals]
    res['core_checkpoints'] = write_tsv(out / 'core_checkpoints.tsv', ['array (0 normal, 2 endgame)', 'depth'], rows)
    return res


# --------------------------------------------------------------------------------------------
# How CoA turns dungeons into Manastorm floors, per map (section 1c): segments by track and
# enablement, distinct objectives, enabled route spawns, Chaotic Link stacks, start depths, and the
# native (Manastorm.dbc) maps a runtime map stands in for.
# --------------------------------------------------------------------------------------------
def segments_by_map(out, dbc_dir):
    import struct
    maps = {}
    mp = Path(dbc_dir) / 'Map.dbc'
    if mp.exists():
        b = mp.read_bytes()
        _, n, f, rs, ss = struct.unpack('<4s4I', b[:20])
        sb = b[20 + n * rs:]
        for i in range(n):
            u = struct.unpack_from(f'<{f}I', b, 20 + i * rs)
            so = u[5]
            maps[u[0]] = (sb[so:sb.index(bytes(1), so)].decode('utf-8', 'replace') if 0 < so < len(sb) else '', u[2])
    segs = [r for r in _read_tsv_unesc(out / 'custom_manastorm_segment.tsv') if r.get('final') == 'module']
    spawns = collections.Counter(r['segment_id'] for r in _read_tsv_unesc(out / 'custom_manastorm_segment_spawn.tsv')
                                 if r.get('final') == 'module' and r['enabled'] == '1')
    by = collections.defaultdict(list)
    for r in segs:
        rt = int(r['runtime_map_id'] or 0) if r['runtime_map_override_enabled'] == '1' else int(r['map_id'])
        by[rt].append(r)
    rows = []
    for m in sorted(by):
        ss = by[m]
        en = [r for r in ss if r['enabled'] == '1']
        rows.append([m, maps.get(m, ('', ''))[0], maps.get(m, ('', ''))[1], len(ss), len(en),
                     sum(1 for r in en if r['difficulty'] == '0'), sum(1 for r in en if r['difficulty'] == '2'),
                     len({r['objective_creature_entry'] for r in ss}), sum(spawns[r['segment_id']] for r in en),
                     '-'.join(sorted({r['chaotic_link_stacks'] for r in en}, key=int)),
                     ','.join(sorted({r['min_depth'] for r in en}, key=int)),
                     ','.join(sorted({r['map_id'] for r in ss}, key=int)),
                     sum(1 for r in en if int(r['flags'] or 0) & 1)])
    return write_tsv(out / 'segments_by_map.tsv', ['runtime_map', 'name (CoA Map.dbc enUS)', 'instance_type', 'segments', 'enabled',
                                                   'enabled_normal', 'enabled_endgame', 'objectives', 'enabled_route_spawns',
                                                   'link_stacks (enabled)', 'min_depths (enabled)', 'native_maps',
                                                   'enabled_starting_unlocked'], rows)


# --------------------------------------------------------------------------------------------
# Which C++ constants are spell IDs: by use, not by name. A constant is a spell ID only where the
# code uses it as one: passed to a spell API, compared with a spell ID, a case of a switch on a
# spell ID, or an element of a table of spell IDs. A field index, count, column, offset, mask, size,
# interval or opcode is not. Every constant whose name says spell is classified, with the line
# that shows its use; only "spell" rows in the Manastorm code (the module, AscensionManastorm*)
# are Manastorm spell IDs.
# --------------------------------------------------------------------------------------------
SPELL_API = (r'(?:sSpellStore\.LookupEntry|sSpellMgr->GetSpellInfo|CastSpell|CastCustomSpell|CastSpellExtraArgs|AddAura|HasAura\w*|RemoveAura\w*|RemoveAurasDueToSpell|'
             r'GetAura\w*|GetSpellInfo|AssertSpellInfo|HasSpell\w*|learnSpell|LearnSpell|removeSpell|RemoveSpell\w*|'
             r'AddSpellCooldown|ModifySpellCooldown|RemoveSpellCooldown|HasSpellCooldown|GetSpellCooldownDelay|DoCast\w*|'
             r'SetAuraStack|GetAuraCount|TriggerSpell|SpellCastTargets|SendSpell\w*|IsSpellAffected\w*|RemoveOwnedAura|'
             r'GetSpellCharges|SetSpellCharges|DoCastSpell|CastSpellOnSelf|AddSpell|_addSpell|IsInSpellList)')
SPELL_ID_EXPR = r'(?:spell\w*|Spell\w*|\w*SpellId|\w*spellId|Id|GetId\(\)|m_spellInfo->Id|spellInfo->Id|->Id|\.Id|aura\w*|Aura\w*)'
NOT_SPELL_NAME = re.compile(r'FIELD|COUNT|INDEX|OFFSET|MASK|SIZE|WORD|COLUMN|DWORDS?|INTERVAL|_MS$|OPCODE|SMSG|CMSG|^CR_|'
                            r'^MAX_|^MIN_|NESTED|^EVENT_|_BATCH|LIMIT|FLAG|^CURRENT_|_NONE$|_DAMAGE$|SPELL_VISUAL$', re.I)


SPELL_USE_BY_HAND = {
    ('src/server/game/Entities/Unit/Unit.cpp', 'SPELL_AURA_OF_DESPAIR_1'):
        'src/server/game/Entities/Unit/Unit.cpp:11303: compared with itr->second of SpellImmuneContainer, '
        'whose second is the spellId (Unit.h:2130)',
    ('src/server/game/Entities/Unit/Unit.cpp', 'SPELL_AURA_OF_DESPAIR_2'):
        'src/server/game/Entities/Unit/Unit.cpp:11303+: compared with itr->second of SpellImmuneContainer (spellId, Unit.h:2130)',
}


def classify_spell_constants(ref, consts, data_spells=None):
    data_spells = data_spells or {}
    texts = {}

    def text(rel):
        if rel not in texts:
            try:
                texts[rel] = (ref / rel).read_text(encoding='utf-8', errors='replace').split('\n')
            except OSError:
                texts[rel] = []
        return texts[rel]
    module_files = [p.relative_to(ref).as_posix() for p in sorted((ref / MODULE / 'src').glob('*'))]
    rows = []
    name_rx = re.compile(r'(^|_)SPELL(_|$)|Spell(Id)?$|^Spell[A-Z]|Aura$|AuraId|Spell[A-Z]\w*$', re.I)
    for rel, ln, name, val, ctx in consts:
        if not name_rx.search(name) or not re.fullmatch(r'-?(0x[0-9A-Fa-f]+|\d+)', val):
            continue
        manastorm_code = rel.startswith(MODULE + '/') or 'AscensionManastorm' in rel
        scope = [rel] + ([f for f in module_files if f != rel] if rel.endswith('.h') or rel.startswith(MODULE) else [])
        wrx = re.compile(r'\b' + re.escape(name) + r'\b')
        api_rx = re.compile(SPELL_API + r'\s*\([^;]*\b' + re.escape(name) + r'\b')
        cmp_rx = re.compile(SPELL_ID_EXPR + r'\s*(?:[!=]=|[<>]=?)\s*(?:\w+::)?' + re.escape(name) + r'\b|\b' + re.escape(name) + r'\s*(?:[!=]=|[<>]=?)\s*' + SPELL_ID_EXPR)
        evidence, verdict = '', ''
        uses = 0
        for f in scope:
            lines = text(f)
            for i, s in enumerate(lines, 1):
                if (f == rel and i == ln) or not wrx.search(s):
                    continue
                st = s.strip()
                if st.startswith('//'):
                    continue
                uses += 1
                # the whole statement around the use: back to the previous ; { or }, forward to the next ;
                j0 = i
                while j0 > 1 and j0 > i - 12 and not lines[j0 - 2].rstrip().endswith((';', '{', '}')):
                    j0 -= 1
                j1 = i
                while j1 < len(lines) and j1 < i + 12 and not lines[j1 - 1].rstrip().endswith((';', '{', '}')):
                    j1 += 1
                stmt = re.sub(r'::\s+', '::', ' '.join(x.strip() for x in lines[j0 - 1:j1]))
                if re.search(r'WorldPacket\s+\w+\s*\(\s*' + re.escape(name) + r'\b', stmt):
                    evidence, verdict = f'{f}:{i}: opcode of a WorldPacket: {stmt[:150]}', 'opcode'
                    break
                if api_rx.search(stmt) or cmp_rx.search(stmt):
                    evidence, verdict = f'{f}:{i}: {stmt[:180]}', 'spell'
                    break
                # assigned to, or initialising, a variable named for spells; returned by a function named for spells
                m = re.search(r'\b(\w*(?:[Ss]pell|[Aa]ura)\w*)\s*(?:\[[^\]]*\])?\s*(?:=|\{)[^;]*\b' + re.escape(name) + r'\b', stmt)
                if m and not re.search(r'\b(?:constexpr|define)\b', stmt):
                    evidence, verdict = f'{f}:{i}: into {m.group(1)}: {stmt[:160]}', 'spell'
                    break
                if re.match(r'return\b', stmt):
                    for j in range(i - 1, max(0, i - 60), -1):
                        h = lines[j - 1]
                        fm = re.match(r'^\s*(?:[\w:<>*&]+\s+)+\**(\w+)\s*\(', h)
                        if fm and fm.group(1) in ('if', 'for', 'while', 'switch', 'return', 'case'):
                            fm = None
                        if fm:
                            if re.search(r'[Ss]pell|[Aa]ura', fm.group(1)):
                                evidence, verdict = f'{f}:{i}: returned by {fm.group(1)}() ({f}:{j})', 'spell'
                            break
                    if verdict:
                        break
                # a range-for over an initializer list whose loop variable is a spell
                m = re.search(r'for\s*\([^:;]*\b(\w+)\s*:\s*\{[^}]*\b' + re.escape(name) + r'\b', stmt)
                if m and re.search(r'[Ss]pell|[Aa]ura', m.group(1)):
                    evidence, verdict = f'{f}:{i}: range-for {m.group(1)}: {stmt[:160]}', 'spell'
                    break
                # an argument of a helper whose parameter at that position is named for spells
                for cm in re.finditer(r'\b(\w+)\s*\(([^;]*)\)', stmt):
                    fn, args = cm.group(1), cm.group(2)
                    parts = [x.strip() for x in re.split(r',(?![^(]*\))', args)]
                    pos = next((k for k, x in enumerate(parts) if re.search(r'\b' + re.escape(name) + r'\b', x)), None)
                    if pos is None or fn in ('if', 'for', 'while', 'switch', 'return', 'sizeof'):
                        continue
                    for g in scope + [rel]:
                        dm = re.search(r'\b' + re.escape(fn) + r'\s*\(([^;{)]*)\)\s*(?:const)?\s*(?:\{|$)', '\n'.join(text(g)), re.M)
                        if dm:
                            params = [x.strip() for x in dm.group(1).split(',')]
                            if pos < len(params) and re.search(r'([Ss]pell|[Aa]ura)\w*\s*$', params[pos]):
                                evidence, verdict = f'{f}:{i}: argument {pos} of {fn}({params[pos]}) ({g})', 'spell'
                            break
                    if verdict:
                        break
                if verdict:
                    break
                if re.search(r'\bcase\s+(?:\w+::)*' + re.escape(name) + r'\s*:', stmt) or re.search(r'\bcase\s+(?:\w+::)?' + re.escape(name) + r'\s*:', s):
                    # a case of a switch on a spell id
                    for j in range(i - 1, max(0, i - 80), -1):
                        m = re.search(r'switch\s*\(([^)]*)\)', lines[j - 1])
                        if m:
                            if re.search(r'[Ss]pell|Id\b|GetId', m.group(1)):
                                evidence, verdict = f'{f}:{i}: case in switch ({m.group(1).strip()}) at {f}:{j}', 'spell'
                            break
                    if verdict:
                        break
                if re.search(r'\[\s*' + re.escape(name) + r'\s*\]|[<>]=?\s*' + re.escape(name) + r'\b|\b' + re.escape(name) + r'\s*[-+*/]', s) and not evidence:
                    evidence = f'{f}:{i}: {st[:160]}'
            if verdict:
                break
        if not verdict:
            # a spell table: the constant inside a braced initializer of something named for spells
            for f in scope:
                lines = text(f)
                for i, s in enumerate(lines, 1):
                    if (f == rel and i == ln) or not wrx.search(s):
                        continue
                    for j in range(i, max(0, i - 40), -1):
                        h = lines[j - 1]
                        m = re.search(r'(\w+)\s*(?:\[[^\]]*\])?\s*=\s*(?:\{|$)|std::(?:array|set|unordered_set|vector)<[^>]*>\s+(\w+)', h)
                        if m:
                            nm = m.group(1) or m.group(2)
                            if re.search(r'[Ss]pell|[Aa]ura', nm or ''):
                                evidence, verdict = f'{f}:{i}: element of {nm} ({f}:{j})', 'spell'
                            break
                    if verdict:
                        break
                if verdict:
                    break
        if not verdict and not uses:
            v = int(val, 16) if val.lower().startswith('0x') else int(val)
            if v in data_spells and not NOT_SPELL_NAME.search(name):
                verdict = 'spell'
                evidence = f'unused in the code; its value is a spell by data: {data_spells[v]}'
            else:
                verdict = 'unused: defined, never used in its file(s); not a Manastorm ID'
                evidence = f'{rel}:{ln}: {ctx[:160]}'
        if not verdict:
            if NOT_SPELL_NAME.search(name):
                verdict = 'not a spell (field, count, index, interval, opcode or event id by its name and use)'
                evidence = evidence or f'{rel}:{ln}: {ctx[:160]}'
            else:
                verdict = 'UNVERIFIED: named as a spell, no spell use found in its file'
                evidence = evidence or f'{rel}:{ln}: {ctx[:160]}'
        elif NOT_SPELL_NAME.search(name):
            verdict = 'not a spell (its name says field/count/index; the spell-shaped use is of another value)'
        # read by hand, the use recorded: a comparison with a container's spell id
        if (rel, name) in SPELL_USE_BY_HAND:
            verdict, evidence = 'spell', SPELL_USE_BY_HAND[(rel, name)]
        if verdict == 'opcode':
            verdict = 'not a spell (an opcode: the first argument of a WorldPacket)'
        rows.append([rel, ln, name, val, 'yes' if manastorm_code else 'no',
                     ('Manastorm spell' if manastorm_code else 'spell outside the Manastorm code') if verdict == 'spell' else verdict,
                     evidence])
    return rows


# --------------------------------------------------------------------------------------------
# The objective bosses' script files that differ from our core, hunk by hunk (review item 2).
# Ours is the checkout (aa921a00a + our patches; none of our patches touches these files);
# AzerothCore's own later work is origin/master in the same repository; each CoA hunk is blamed in
# CoA's history, and the commit tells who made it: in AzerothCore's history -> AzerothCore upstream;
# otherwise CoA's own, classified by its subject and the hunk's text.
# --------------------------------------------------------------------------------------------
HUNK_MANASTORM = re.compile(r'manastorm|ScriptedPrivate|IsScriptedPrivateInstance|endless', re.I)
HUNK_ASCENSION = re.compile(r'ascension|\bcoa\b|mythic|ascended|heroic|flex|wildcard|release|DIFFICULTY|IsHeroic|GetDifficulty|'
                            r'coa_|CoA[A-Z]|bloodforged|mystic|affix|keystone|challenge', re.I)
HUNK_BUGFIX = re.compile(r'\bfix|crash|evade|reset|null|nullptr|exploit|stuck|bug|guard|prevent|correct|restore', re.I)


def boss_script_hunks(out, ref, our_core):
    import difflib
    rows = []
    summary = collections.Counter()
    acmaster = git(our_core, 'rev-parse', '--verify', '-q', 'origin/master').strip()
    acbase = git(our_core, 'rev-parse', 'HEAD').strip()
    commit_cache = {}
    anc_cache = {}

    def before_base(commit):
        if commit not in anc_cache:
            r = subprocess.run(['git', '-C', str(our_core), 'merge-base', '--is-ancestor', commit, acbase], capture_output=True)
            anc_cache[commit] = r.returncode == 0
        return anc_cache[commit]

    def in_ac(commit):
        if commit not in commit_cache:
            r = subprocess.run(['git', '-C', str(our_core), 'cat-file', '-e', commit + '^{commit}'], capture_output=True)
            commit_cache[commit] = r.returncode == 0
        return commit_cache[commit]
    for b in _read_tsv_unesc(out / 'boss_scripts.tsv'):
        for part in (b['script file (against our core)'] or '').split('; '):
            if 'differs from our core' not in part:
                continue
            rel = part.split(' (')[0]
            ours = (our_core / rel).read_text(encoding='utf-8', errors='replace').split('\n')
            theirs = (ref / rel).read_text(encoding='utf-8', errors='replace').split('\n')
            master = git(our_core, 'show', f'{acmaster}:{rel}').split('\n') if acmaster else []
            sm = difflib.SequenceMatcher(None, ours, theirs, autojunk=False)
            for tag, i1, i2, j1, j2 in sm.get_opcodes():
                if tag == 'equal':
                    continue
                old, new = ours[i1:i2], theirs[j1:j2]
                text_new = '\n'.join(new)
                text_old = '\n'.join(old)
                # is CoA's side already AzerothCore master's?
                mtext = '\n'.join(master)
                upstream_after = bool(master) and (not new or text_new in mtext) and (not old or text_old not in mtext)
                commits = []
                if new:
                    bl = git(ref, 'blame', '--line-porcelain', '-L', f'{j1 + 1},{j2}', 'HEAD', '--', rel)
                    commits = sorted(set(re.findall(r'^([0-9a-f]{40}) ', bl, re.M)))
                else:
                    # a deletion: the commit that removed it touches the neighbouring CoA line
                    k = max(1, j1)
                    bl = git(ref, 'blame', '--line-porcelain', '-L', f'{k},{k}', 'HEAD', '--', rel)
                    commits = sorted(set(re.findall(r'^([0-9a-f]{40}) ', bl, re.M)))
                subj = []
                coa_own = []
                for c in commits:
                    s = git(ref, 'log', '-1', '--format=%h %ad %s', '--date=short', c).strip()
                    subj.append(s)
                    if not in_ac(c):
                        coa_own.append(s)
                hunk_text = text_old + '\n' + text_new + '\n' + ' '.join(subj)
                if upstream_after:
                    cls = f'AzerothCore upstream change after aa921a00a (already in origin/master {acmaster[:9]})'
                elif commits and not coa_own and all(before_base(c) for c in commits):
                    cls = ('CoA keeps an older AzerothCore state (its lines come from AzerothCore commits before aa921a00a, '
                           'which AzerothCore changed later)')
                elif commits and not coa_own:
                    cls = 'AzerothCore upstream change after aa921a00a (blamed commits in AzerothCore\'s history, not in our base)'
                elif HUNK_MANASTORM.search(hunk_text):
                    cls = 'Manastorm-specific'
                elif HUNK_ASCENSION.search(hunk_text):
                    cls = 'Ascension mechanic change'
                elif HUNK_BUGFIX.search(hunk_text):
                    cls = 'bug fix (CoA)'
                else:
                    cls = 'CoA change, kind not evident from its text or commit (UNVERIFIED)'
                if cls.startswith('AzerothCore'):
                    disp = 'kept as ours: our core takes it by its own upstream merge; Manastorm floors do not depend on it'
                elif cls.startswith('CoA keeps an older'):
                    disp = 'kept as ours: our core has the newer AzerothCore version; Manastorm floors do not depend on the old one'
                elif cls == 'Manastorm-specific':
                    disp = ('adjusted: CoA behaviour inside Manastorm runs only, through the run framework\'s hook '
                            '(the map is a scripted private instance / run flag), never in normal or heroic play')
                elif cls == 'Ascension mechanic change':
                    disp = ('adjusted: Manastorm floors keep CoA\'s boss behaviour through a script variant chosen when '
                            'the map is a Manastorm stage; outside Manastorm our 3.3.5 script stays')
                elif cls == 'bug fix (CoA)':
                    disp = ('kept for Manastorm through the same stage-only variant; offered to our core separately only '
                            'after S3 proves the bug in our script')
                else:
                    disp = 'UNVERIFIED: read in S3 before any disposition'
                summary[(rel, cls)] += 1
                rows.append([b['entry'], b['name'], rel, f'{i1 + 1}-{i2}', f'{j1 + 1}-{j2}', tag, len(old), len(new), cls, disp,
                             ' | '.join(subj)[:300], (('- ' + ' / '.join(x.strip() for x in old[:4]))[:200] + '  =>  ' +
                                                     ('+ ' + ' / '.join(x.strip() for x in new[:4]))[:200])])
    write_tsv(out / 'boss_script_hunks.tsv', ['entry', 'boss', 'file', 'our_lines', 'coa_lines', 'op', 'old_n', 'new_n',
                                              'class', 'disposition (section 1b)', 'blamed CoA commits', 'excerpt'], rows)
    return len(rows), summary


# --------------------------------------------------------------------------------------------
# Every script hook the module overrides, its signature against our core's declaration (review 3).
# Types are compared with parameter names, defaults and comments removed.
# --------------------------------------------------------------------------------------------
def _norm_params(p):
    p = re.sub(r'/\*.*?\*/', '', p)
    p = re.sub(r'//[^\n]*', '', p)
    parts = []
    depth, cur = 0, ''
    for ch in p:
        if ch in '<(':
            depth += 1
        elif ch in '>)':
            depth -= 1
        if ch == ',' and depth == 0:
            parts.append(cur)
            cur = ''
        else:
            cur += ch
    if cur.strip():
        parts.append(cur)
    out = []
    for x in parts:
        x = x.split('=')[0].strip()
        x = re.sub(r'\s+', ' ', x)
        x = re.sub(r'\s*([*&])\s*', r'\1 ', x).strip()
        m = re.match(r'^(.*?[\w>*&])\s+(\w+)$', x)
        if m and m.group(2) not in ('const',) and not m.group(1).endswith('::'):
            x = m.group(1)
        out.append(re.sub(r'\s+', '', x))
    return out


def hook_signatures(out, ref, our_core):
    game = our_core / 'src' / 'server' / 'game'
    decl_files = [f for d in ('Scripting', 'AI', 'Spells') for f in (game / d).rglob('*.h')]
    decls = collections.defaultdict(list)
    for f in decl_files:
        t = f.read_text(encoding='utf-8', errors='replace')
        for m in re.finditer(r'virtual\s+([\w:<>*&\s]+?)\s+(\w+)\s*\(([^;{]*?)\)\s*(const)?\s*(?:\{|=|;)', t, re.S):
            cls = None
            before = t[:m.start()]
            cm = list(re.finditer(r'class\s+(\w+)\s*:\s*public\s+\w+', before))
            cls = cm[-1].group(1) if cm else ''
            decls[m.group(2)].append((cls, re.sub(r'\s+', ' ', m.group(1)).strip(), _norm_params(m.group(3)), bool(m.group(4)),
                                     f.relative_to(our_core).as_posix(), before.count('\n') + 1))
    rows = []
    for f in sorted((ref / MODULE / 'src').glob('*.cpp')):
        t = f.read_text(encoding='utf-8', errors='replace')
        for m in re.finditer(r'(?:^|\n)\s*([\w:<>*&]+(?:\s+[\w:<>*&]+)*?)\s+(\w+)\s*\(([^;{]*?)\)\s*(const)?\s*override', t, re.S):
            ret, name, params, const = re.sub(r'\s+', ' ', m.group(1)).strip(), m.group(2), _norm_params(m.group(3)), bool(m.group(4))
            ret = re.sub(r'^(?:\[\[\w+\]\]\s*)', '', ret)
            ln = t[:m.start(2)].count('\n') + 1
            cands = decls.get(name, [])
            if not cands:
                rows.append([f.name, ln, name, ', '.join(params), '', 'absent in our core', ''])
                continue
            match = [c for c in cands if c[2] == params and c[3] == const]
            if match:
                c = match[0]
                rows.append([f.name, ln, name, ', '.join(params), f'{c[0]}::{name}({", ".join(c[2])})', 'identical',
                             f'{c[4]}:{c[5]}'])
            else:
                c = cands[0]
                rows.append([f.name, ln, name, ', '.join(params), ' | '.join(f'{x[0]}::{name}({", ".join(x[2])}){" const" if x[3] else ""}' for x in cands),
                             'differs', '; '.join(f'{x[4]}:{x[5]}' for x in cands)])
    return write_tsv(out / 'hook_signatures.tsv', ['module_file', 'line', 'hook', 'module_params', 'our_core_declaration', 'result',
                                                   'our_core_source'], rows)


# --------------------------------------------------------------------------------------------
# Ascension's own Manastorm DBCs (the Bronzebeard copy) against CoA's (review 3: whether CoA's
# reward numbers match Ascension's where Ascension's data shows them): every word of every row.
# --------------------------------------------------------------------------------------------
def _dbc_words(path):
    import struct
    b = Path(path).read_bytes()
    _, n, f, rs, ss = struct.unpack('<4s4I', b[:20])
    sb = b[20 + n * rs:]
    rows = {}
    for i in range(n):
        u = struct.unpack_from(f'<{f}I', b, 20 + i * rs)
        rows[u[0]] = u
    return f, rows, sb


def compare_ascension_dbcs(out, asc_dir, coa_dir):
    import struct
    res = {}
    diff_rows = []
    for name in DBC_LAYOUTS:
        pa, pc = Path(asc_dir) / f'{name}.dbc', Path(coa_dir) / f'{name}.dbc'
        if not pa.exists() or not pc.exists():
            res[name] = 'absent'
            continue
        fa, ra, sa = _dbc_words(pa)
        fc, rc, sc = _dbc_words(pc)
        layout = DBC_LAYOUTS[name] or [f'w{i}' for i in range(max(fa, fc))]

        def val(u, k, sb, nm=name):
            x = u[k]
            if nm == 'ManastormMessages' and k in (4, 5, 22):
                return sb[x:sb.index(bytes(1), x)].decode('utf-8', 'replace') if 0 < x < len(sb) else ''
            if nm == 'ManastormMessages' and (6 <= k <= 20 or 23 <= k <= 37):
                return None   # other locales
            if nm == 'Manastorm' and k >= 4:
                return f"{struct.unpack('<f', struct.pack('<I', x))[0]:.6g}"
            return word_text(x)
        only_a = sorted(set(ra) - set(rc))
        only_c = sorted(set(rc) - set(ra))
        changed = 0
        # CoA's table one word wider: find the word CoA inserted (the alignment that matches most words)
        inserted = None
        common = sorted(set(ra) & set(rc))
        if fc == fa + 1 and common:
            best = None
            for k in range(fc):
                score = sum(1 for key in common[:2000] for w in range(fa)
                            if ra[key][w] == rc[key][w if w < k else w + 1])
                if best is None or score > best[0]:
                    best = (score, k)
            inserted = best[1]
        amap = list(range(fa)) if inserted is None else [w if w < inserted else w + 1 for w in range(fa)]
        for k in only_a:
            diff_rows.append((name, k, 'only in Ascension', '', ''))
        for k in only_c:
            diff_rows.append((name, k, 'only in CoA', '', ''))
        for k in sorted(set(ra) & set(rc)):
            d = []
            for w in range(min(fa, len(amap))):
                cw = amap[w]
                va, vc = val(ra[k], w, sa), val(rc[k], cw, sc)
                if name == 'Manastorm' and w >= 4:
                    va = f"{struct.unpack('<f', struct.pack('<I', ra[k][w]))[0]:.6g}"
                if va is None or va == vc:
                    continue
                d.append(f'{layout[cw] if cw < len(layout) else "w" + str(cw)}: {vc} -> {va}')
            if d:
                changed += 1
                diff_rows.append((name, k, 'differs (CoA -> Ascension)', '; '.join(d)[:600], ''))
        if inserted is not None:
            diff_rows.append((name, '', f'CoA inserted word {inserted} ({layout[inserted] if inserted < len(layout) else ""}); '
                                          'the words after it are compared one place later', '', ''))
        res[name] = (('' if inserted is None else f'CoA inserted word {inserted}; ') +
                     f'Ascension {len(ra)} rows {fa} fields sha {sha256(pa)[:16]}; CoA {len(rc)} rows {fc} fields sha '
                     f'{sha256(pc)[:16]}; only Ascension {len(only_a)}, only CoA {len(only_c)}, differing {changed}')
    write_tsv(out / 'dbc_ascension_vs_coa.tsv', ['dbc', 'id', 'status', 'words (CoA -> Ascension)', 'note'], diff_rows)
    return res


# --------------------------------------------------------------------------------------------
# Spells S3 renumbers into our dense block (main's decision, review 4): AzerothCore sizes
# SpellMgr::mSpellInfoMap and the DBC store by the highest spell id. Every reference to them:
# the extract's rows (table, key, column), CoA's source and SQL (file, line), and every field of
# CoA's and Ascension's Spell.dbc that holds the id (spell, field).
# --------------------------------------------------------------------------------------------
def _renumber_table():
    """old spell -> new spell, from the committed spell_renumber.tsv (2100261 stays: main's reversal, S3 review 6)."""
    p = REPO / 'docs' / 'manastorm' / 'data' / 'spell_renumber.tsv'
    out = {}
    if p.exists():
        for ln in p.read_text(encoding='utf-8').splitlines()[1:]:
            c = ln.split('\t')
            if len(c) >= 2 and c[0].isdigit() and c[1].isdigit():
                out[int(c[0])] = int(c[1])
    return out


RENUMBER = _renumber_table()
RENUMBER_SPELLS = tuple(sorted(RENUMBER))
SPELL_DBC_FIELDS = {0: 'ID'}
for _k, _n in ((71, 'Effect'), (74, 'EffectDieSides'), (80, 'EffectBasePoints'), (83, 'EffectMechanic'),
               (86, 'EffectImplicitTargetA'), (89, 'EffectImplicitTargetB'), (92, 'EffectRadiusIndex'),
               (95, 'EffectApplyAuraName'), (98, 'EffectAmplitude'), (110, 'EffectMiscValue'),
               (113, 'EffectMiscValueB'), (116, 'EffectTriggerSpell')):
    for _i in range(3):
        SPELL_DBC_FIELDS[_k + _i] = f'{_n}[{_i}]'


def renumber_references(out, ref, spell_dbcs, published=None):
    import struct
    rows = []
    want = {str(v) for v in RENUMBER_SPELLS}
    cols = {r['table'].lower(): r['columns'].split(',') for r in _read_tsv_unesc(out / 'table_columns.tsv')}
    # this run's tables, and the published tables this run does not write (agent 2's assets_*.tsv, ui_*.tsv)
    own = {p.name for p in out.glob('*.tsv')}
    tables = sorted(out.glob('*.tsv')) + (sorted(p for p in Path(published).glob('*.tsv') if p.name not in own) if published else [])
    for p in tables:
        if p.name in ('spell_renumber_refs.tsv', 'spell_renumber.tsv', 'cpp_constants.tsv', 'closure.tsv') or p.name.startswith(('s0_', 'ui_')):
            continue
        for r in _read_tsv_unesc(p):
            jcol = 'data' if 'data' in r else 'row' if 'row' in r else None
            d = None
            if jcol and 'table' in r:   # the extract's rows (data) and the overlay's (row): JSON
                try:
                    d = json.loads(r[jcol] or '')
                except ValueError:
                    d = None
            if isinstance(d, (dict, list)):
                if isinstance(d, list):
                    d = dict(zip(cols.get(r['table'].lower(), []), d))
                for c, v in d.items():
                    if str(v) in want:
                        rows.append([v, 'extract row', f'{p.name}: {r["table"]} key {r.get("key", "")} column {c}', (r.get('sources') or '')[:120]])
            else:
                for c, v in r.items():
                    if c in ('sources',) or v is None:
                        continue
                    if v in want:
                        rows.append([v, 'extract row', f'{p.name}: key {r.get("key", r.get("id", r.get("entry", "")))} column {c}', (r.get('sources') or '')[:120]])
                    else:   # an ID inside a text cell (boss_mechanics.tsv's detail, a comment)
                        for w in want:
                            if re.search(r'(?<![\d.])' + w + r'(?![\d.])', v):
                                rows.append([int(w), 'extract text', f'{p.name}: key {r.get("key", r.get("entry", ""))} column {c}', v[:160]])
    for v in RENUMBER_SPELLS:
        for ln in git(ref, 'grep', '-n', '-w', str(v), 'HEAD', '--', '.').split('\n'):
            if ln.strip():
                f, n, txt = (ln.split(':', 1)[1].split(':', 2) + ['', ''])[:3]
                rows.append([v, 'CoA source/SQL', f'{f}:{n}', txt.strip()[:160]])
    for label, path in spell_dbcs:
        if not Path(path).exists():
            continue
        b = Path(path).read_bytes()
        _, n, f, rs, ss = struct.unpack('<4s4I', b[:20])
        sb = b[20 + n * rs:]
        for v in RENUMBER_SPELLS:
            pat = struct.pack('<I', v)
            pos = b.find(pat, 20)
            while 0 <= pos < 20 + n * rs:
                if (pos - 20) % 4 == 0:
                    row, off = divmod(pos - 20, rs)
                    field = off // 4
                    base = 20 + row * rs
                    sid = struct.unpack_from('<I', b, base)[0]
                    so = struct.unpack_from('<I', b, base + 136 * 4)[0]
                    nm = sb[so:sb.index(bytes(1), so)].decode('utf-8', 'replace') if 0 < so < len(sb) else ''
                    rows.append([v, label, f'spell {sid} ({nm}) field {field} {SPELL_DBC_FIELDS.get(field, "")}'.strip(), ''])
                pos = b.find(pat, pos + 1)
    # the client's appendix (agent 2's assets_dbc_rows.tsv): a Spell row it copies from CoA's Spell.dbc carries every
    # field that DBC row holds, so each Spell.dbc hit on a copied row is a reference in the appendix too
    appendix = {r['id'] for r in _read_tsv_unesc(out / 'assets_dbc_rows.tsv') if r.get('table') == 'Spell'}         if (out / 'assets_dbc_rows.tsv').exists() else set()
    for r in list(rows):
        m = re.match(r'spell (\d+) \((.*?)\) field (\d+) (.*)', r[2]) if r[1] == 'CoA Spell.dbc' else None
        if m and m.group(1) in appendix:
            rows.append([r[0], "client appendix (assets_dbc_rows.tsv: copied from CoA's Spell.dbc)",
                         f'Spell row {m.group(1)} ({m.group(2)}) field {m.group(3)} {m.group(4)}', 'rewrite it when the row is written'])
    rows = [[r[0], RENUMBER.get(int(r[0]), '')] + list(r[1:]) for r in rows]
    return write_tsv(out / 'spell_renumber_refs.tsv', ['spell', 'new id', 'where', 'reference', 'context'], rows)


# --------------------------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--ref', type=Path, default=DEFAULT_REF)
    ap.add_argument('--out', type=Path, default=REPO / 'docs' / 'manastorm' / 'data')
    ap.add_argument('--no-db', action='store_true')
    ap.add_argument('--mysql', type=Path, default=DEFAULT_MYSQL)
    ap.add_argument('--shm', default=DEFAULT_SHM)
    ap.add_argument('--world', default='acore_world')
    ap.add_argument('--characters', default='acore_characters')
    ap.add_argument('--our-core', type=Path, default=WORKSPACE / 'azerothcore-wotlk')
    ap.add_argument('--ascension-dbc', type=Path, default=Path('D:/WOW FILE BITNO/Ascension DBC Bronzebeard'))
    ap.add_argument('--dbc', type=Path, default=Path('E:/WOW COA COMPILE SOURCE AND GAME/CoA-MOJ-SERVER/Data/dbc'))
    ap.add_argument('--renumber-refs-only', action='store_true',
                    help='rebuild only spell_renumber_refs.tsv from the published tables and spell_renumber.tsv (no database, no extract)')
    a = ap.parse_args()
    import shutil
    import tempfile
    ref, final_out = a.ref.resolve(), a.out
    if a.renumber_refs_only:
        # built in a temporary folder from the published tables; published only when it names a reference for every spell
        tmp = Path(tempfile.mkdtemp(prefix='manastorm-renumber-'))
        for name in ('table_columns.tsv', 'assets_dbc_rows.tsv'):
            shutil.copyfile(final_out / name, tmp / name)
        n = renumber_references(tmp, ref, published=final_out, spell_dbcs=[('CoA Spell.dbc', a.dbc / 'Spell.dbc'),
                                                                            ('Ascension Spell.dbc', Path('D:/ASCENSION DBC/Spell.dbc'))])
        named = {int(r['spell']) for r in _read_tsv_unesc(tmp / 'spell_renumber_refs.tsv')}
        lacking = [v for v in RENUMBER_SPELLS if v not in named]
        if lacking:
            print(f'FAIL: no reference found for {lacking}; nothing published, the table stays in {tmp}')
            return 1
        shutil.copyfile(tmp / 'spell_renumber_refs.tsv', final_out / 'spell_renumber_refs.tsv')
        print(f'published spell_renumber_refs.tsv: {n} references for {len(RENUMBER_SPELLS)} spells ({RENUMBER})')
        return 0
    # every table is built in a temporary folder and published only when the run holds
    out = Path(tempfile.mkdtemp(prefix='manastorm-extract-'))
    for name in ('assets_dbc_rows.tsv',):   # agent 2's table the renumbering references read
        if (final_out / name).exists():
            shutil.copyfile(final_out / name, out / name)
    commit = git(ref, 'rev-parse', 'HEAD').strip()
    print(f'reference {ref} at {commit}')

    db = None if a.no_db else DB(a.mysql, a.shm)
    schema = {}
    if db:
        schema = db_schema_info(db, [a.world, a.characters])

    def lookup_for(dbname):
        s = a.world if dbname == 'world' else a.characters

        def look(table):
            i = schema.get(s, {}).get(table.lower())
            return (i[0], i[1], i[2]) if i else None
        return look

    # ---- parse every SQL file
    files = module_sql_files(ref) + core_sql_files(ref)
    parsed = []   # (rel, role, db, applied, sha, [Statement])
    for rel, role, dbn, applied in files:
        p = ref / rel
        text = p.read_text(encoding='utf-8', errors='surrogateescape')
        variables = {}
        sts = []
        for line, toks, raw in split_statements(text):
            st = parse_statement(rel, line, toks, raw, variables)
            if st.op == 'SET':  # evaluate session variables in file order for later tuples
                Model(lambda t: None).apply(st, variables)
            sts.append(st)
        parsed.append((rel, role, dbn, applied, sha256(p), sts))
        print(f'  {rel}: {len(sts)} statements, {sum(len(s.rows) for s in sts)} tuples')

    tuples_in_file = {x[0]: sum(len(s.rows) for s in x[5]) for x in parsed}
    # dumps: keep only rows that name Manastorm
    for rel, role, dbn, applied, sha, sts in parsed:
        if not role.endswith('rows-naming-manastorm'):
            continue
        for st in sts:
            if st.op not in ('INSERT', 'REPLACE') and not is_custom(st.table or ''):
                st.flags.add('NOT-MANASTORM')
            if st.rows:
                keep = [(r, l) for r, l in zip(st.rows, st.row_lines)
                        if any(isinstance(v, str) and 'manastorm' in v.lower() for v in r)]
                st.note = f'{len(keep)} of {len(st.rows)} tuples name Manastorm'
                st.rows = [r for r, _ in keep]
                st.row_lines = [l for _, l in keep]

    # ---- replay, in the updater's order (one set sorted by file name, core and module alike)
    models = {'world': Model(lookup_for('world')), 'characters': Model(lookup_for('characters'))}
    order = sorted([x for x in parsed if x[3]], key=lambda x: (x[2], Path(x[0]).name))
    order_index = {}
    for n, (rel, role, dbn, applied, sha, sts) in enumerate(order):
        order_index[rel] = n + 1
        variables = {}
        for st in sts:
            if role.endswith('rows-naming-manastorm') and not is_custom(st.table or '') and st.op != 'SET':
                st.replay = 'not replayed (core file not named for Manastorm; statement outside Manastorm tables)'
                continue
            st.replay = models[dbn].apply(st, variables)
    for rel, role, dbn, applied, sha, sts in parsed:
        if not applied:
            for st in sts:
                st.replay = 'not applied by the updater'

    # ---- files, statements, counts
    # a short label per file: M### for the module's files, C### for the core's, in path order (sql_files.tsv)
    label = {}
    nm = nc = 0
    for rel, role, *_ in sorted(parsed, key=lambda x: (not x[1].startswith('module'), x[0])):
        if role.startswith('module'):
            nm += 1
            label[rel] = f'M{nm:03d}'
        else:
            nc += 1
            label[rel] = f'C{nc:03d}'
    file_rows, stmt_rows, counts = [], [], collections.Counter()
    for rel, role, dbn, applied, sha, sts in parsed:
        file_rows.append((label[rel], rel, role, dbn, 'yes' if applied else 'no', order_index.get(rel, ''), sha,
                          len(sts), tuples_in_file.get(rel, 0), sum(len(s.rows) for s in sts)))
        # consecutive statements of one kind on one table, replayed alike, are one run (first and last line)
        run = None
        for st in sts:
            tbl = st.table or ''
            counts[(rel, tbl, st.op)] += len(st.rows) if st.op in ('INSERT', 'REPLACE') else 1
            if role.endswith('rows-naming-manastorm') and not st.rows and not is_custom(tbl):
                continue
            sig = (st.op, st.schema or '', tbl, ','.join(sorted(st.flags - {'EXPR'})), st.replay.split(':')[0])
            if run is not None and run[0] == sig and st.op in ('INSERT', 'REPLACE', 'DELETE', 'UPDATE') \
                    and not st.replay.startswith('unreplayed'):
                run[1][2] = st.line
                run[1][6] += 1
                run[1][7] += len(st.rows)
                continue
            run = [sig, [label[rel], st.line, st.line, st.op, st.schema or '', tbl, 1, len(st.rows), sig[3], st.replay,
                         st.note[:300], tokens_text(st.toks)[:240]]]
            stmt_rows.append(run[1])
    write_tsv(out / 'sql_files.tsv', ['label', 'file', 'role', 'database', 'applied_by_updater', 'updater_order', 'sha256',
                                      'statements', 'tuples_in_file', 'tuples_kept'], file_rows)
    write_tsv(out / 'sql_statements.tsv', ['file', 'first_line', 'last_line', 'op', 'schema', 'table', 'statements',
                                           'tuples', 'flags', 'replay', 'note (first statement)', 'text_head (first statement)'],
              stmt_rows)
    write_tsv(out / 'extract_counts.tsv', ['file', 'table', 'op', 'count (tuples for INSERT/REPLACE, else statements)'],
              [(f, t, o, n) for (f, t, o), n in sorted(counts.items())])

    # ---- every SQL tuple into its kind's TSV
    store = Store()
    tuples_written = collections.Counter()
    for rel, role, dbn, applied, sha, sts in parsed:
        origin = 'core-sql' if role.startswith('core') else 'sql'
        model = models[dbn]
        file_creates = {}   # a column-less INSERT follows the table as this file last created it
        for st in sts:
            if st.op == 'CREATE' and st.table:
                try:
                    file_creates[st.table.lower()] = parse_create(st)[0]
                except (StopIteration, IndexError):
                    pass
                continue
            if st.op not in ('INSERT', 'REPLACE') or not st.rows:
                continue
            info = lookup_for(dbn)(st.table)
            t = model.table(st.table, create=False)
            store.declare(st.table, (info[0] if info else None) or (t.columns if t else None) or st.columns,
                          (info[1] if info else None) or (t.pk if t else None))
            tcols = file_creates.get(st.table.lower()) or store.columns.get(st.table.lower()) or []
            cols = st.columns or tcols
            op = st.op + ('+UPSERT' if 'UPSERT' in st.flags else '') + ('+IGNORE' if 'IGNORE' in st.flags else '')
            for vals, ln in zip(st.rows, st.row_lines):
                if cols and len(cols) == len(vals):
                    row = dict(zip(cols, vals))
                else:
                    row = {f'#{i}': v for i, v in enumerate(vals)}
                store.add(st.table, row, f'{label[rel]}:{ln}', op)
                tuples_written[rel] += 1

    # ---- the database: custom tables whole, and the ID closure in the core tables
    db_counts = []
    realm_diff_rows = []
    db_final = {}
    if db:
        ws, cs = a.world, a.characters
        winfo, cinfo = schema[ws], schema[cs]

        def dbrows(sname, info, table, where=None):
            cols, pk, _, real = info[table.lower()]
            rs = db.rows(sname, real, cols, where)
            return cols, pk, real, [dict(zip(cols, r)) for r in rs]

        for sname, info in ((ws, winfo), (cs, cinfo)):
            for tl, (cols, pk, _, real) in sorted(info.items()):
                if not is_custom(real):
                    continue
                cols, pk, real, rs = dbrows(sname, info, real)
                name = real.lower()
                store.declare(real, cols, pk)
                for r in rs:
                    store.add(real, r, 'db' if sname in (ws, cs) else f'db:{sname}', '', '')
                db_final[(sname, name)] = (pk, {tuple(canon(r[c]) for c in pk): r for r in rs})
                db_counts.append((f'{sname}.{real}', len(rs)))

        # three world schemas against each other
        others = [s for s in ('acore_world_wildcard', 'acore_world_reborn') if s != ws]
        oinfo = db_schema_info(db, others)
        for s in others:
            for tl, (cols, pk, _, real) in sorted(winfo.items()):
                if not is_custom(real) or tl not in oinfo[s]:
                    if is_custom(real):
                        realm_diff_rows.append((real, s, '', 'table missing', ''))
                    continue
                a_rows = db_final.get((ws, real.lower()), (pk, {}))[1]
                ocols, opk, _, oreal = oinfo[s][tl]
                b_rows = {tuple(canon(r[c]) for c in opk): r for r in
                          [dict(zip(ocols, x)) for x in db.rows(s, oreal, ocols)]}
                for k in sorted(set(a_rows) | set(b_rows), key=str):
                    ra, rb = a_rows.get(k), b_rows.get(k)
                    if ra is None or rb is None:
                        realm_diff_rows.append((real, s, '|'.join(map(str, k)), 'only in ' + (s if ra is None else ws), ''))
                        continue
                    d = {c: (canon(ra.get(c)), canon(rb.get(c))) for c in set(ra) | set(rb)
                         if not same_value(canon(ra.get(c)), canon(rb.get(c)))}
                    if d:
                        realm_diff_rows.append((real, s, '|'.join(map(str, k)), 'differs',
                                                json.dumps(d, ensure_ascii=False)))

        # the ID closure
        def ints(vals):
            out = set()
            for v in vals:
                try:
                    i = int(float(v))
                    if i > 0:
                        out.add(i)
                except (TypeError, ValueError):
                    pass
            return out

        def col(table, c, sname=ws):
            r = db_final.get((sname, table), (None, {}))[1]
            return ints(x.get(c) for x in r.values())

        cl = collections.defaultdict(set)   # kind -> ids
        via = collections.defaultdict(dict)  # (kind, id) -> reason
        def add(kind, ids, reason):
            for i in ids:
                if i not in cl[kind]:
                    cl[kind].add(i)
                    via[(kind, i)] = reason

        segs = db_final.get((ws, 'manastorm_segment'), (None, {}))[1]
        add('creature', col('manastorm_segment', 'objective_creature_entry'), 'manastorm_segment.objective_creature_entry')
        add('creature', col('manastorm_segment', 'runtime_objective_creature_entry'), 'manastorm_segment.runtime_objective_creature_entry')
        add('creature', col('manastorm_affix_catalog', 'helper_creature_entry_1'), 'manastorm_affix_catalog.helper_creature_entry_1')
        add('creature', col('manastorm_affix_catalog', 'helper_creature_entry_2'), 'manastorm_affix_catalog.helper_creature_entry_2')
        add('creature', col('manastorm_greedy_demon_rule', 'creature_entry'), 'manastorm_greedy_demon_rule.creature_entry')
        add('creature', col('manastorm_treasure_keeper_rule', 'creature_entry'), 'manastorm_treasure_keeper_rule.creature_entry')
        add('creature', col('manastorm_private_creature', 'id'), 'manastorm_private_creature.id')
        add('spawn_guid', col('manastorm_segment_spawn', 'spawn_guid'), 'manastorm_segment_spawn.spawn_guid')
        add('spawn_guid', col('manastorm_chaotic_link_spawn', 'spawn_guid'), 'manastorm_chaotic_link_spawn.spawn_guid')
        add('go_guid', col('manastorm_hub_return', 'gameobject_guid'), 'manastorm_hub_return.gameobject_guid')
        add('tele', col('manastorm_segment', 'start_game_tele_id'), 'manastorm_segment.start_game_tele_id')
        add('map', col('manastorm_segment', 'map_id') | col('manastorm_segment', 'runtime_map_id'), 'manastorm_segment.map_id/runtime_map_id')
        for t, c in (('manastorm_cache_bracket', 'cache_item_entry'), ('manastorm_cache_unlock_requirement', 'item_entry'),
                     ('manastorm_reward_rule', 'item_entry'), ('manastorm_potential_reward', 'item_entry'),
                     ('manastorm_treasure_keeper_rule', 'ability_case_item'), ('manastorm_treasure_keeper_rule', 'talent_case_item')):
            add('item', col(t, c), f'{t}.{c}')
        add('item', col('character_manastorm_pending_currency', 'item_entry', cs), 'character_manastorm_pending_currency.item_entry')
        for c in ('root_spell_id', 'death_trigger_spell_id', 'secondary_death_trigger_spell_id'):
            add('spell', col('manastorm_affix_catalog', c), f'manastorm_affix_catalog.{c}')
        add('spell', col('manastorm_affix_rank_spell', 'spell_id'), 'manastorm_affix_rank_spell.spell_id')
        add('message', col('manastorm_unlock_message', 'message_id'), 'manastorm_unlock_message.message_id')
        # rows the module SQL itself writes into core tables
        for rel, role, dbn, applied, sha, sts in parsed:
            if dbn != 'world' or role.endswith('rows-naming-manastorm'):
                continue
            for st in sts:
                if st.op not in ('INSERT', 'REPLACE') or not st.rows or is_custom(st.table or ''):
                    continue
                t = (st.table or '').lower()
                cols = [c.lower() for c in (st.columns or (lookup_for('world')(st.table) or ([],))[0])]
                for vals in st.rows:
                    r = dict(zip(cols, vals))
                    pick = {'creature_template': ('creature', 'entry'), 'creature_template_model': ('creature', 'creatureid'),
                            'creature': ('spawn_guid', 'guid'), 'gameobject_template': ('gameobject', 'entry'),
                            'gameobject': ('go_guid', 'guid'), 'item_template': ('item', 'entry'),
                            'item_loot_template': ('item', 'entry'), 'game_tele': ('tele', 'id'),
                            'npc_vendor': ('creature', 'entry'), 'spell_script_names': ('spell', 'spell_id'),
                            'creature_model_info': ('display', 'displayid')}.get(t)
                    if pick:
                        add(pick[0], ints([r.get(pick[1])]), f'module SQL {st.file}:{st.line}')
                    if t == 'npc_vendor':
                        add('item', ints([r.get('item')]), f'module SQL {st.file}:{st.line} (vendor item)')
                    if t == 'creature':
                        add('creature', ints([r.get('id1'), r.get('id')]), f'module SQL {st.file}:{st.line}')
                    if t == 'gameobject':
                        add('gameobject', ints([r.get('id')]), f'module SQL {st.file}:{st.line}')
                    if t == 'spell_script_names' and r.get('spell_id') is not None:
                        add('spell', ints([abs(int(num(r.get('spell_id'))))]), f'module SQL {st.file}:{st.line}')
                for m in re.finditer(r'`?(entry|Entry|id|ID|guid|spell_id|item)`?\s*(?:=|IN)\s*\(?([\d,\s]+)\)?', tokens_text(st.toks) if st.op in ('UPDATE', 'DELETE') else ''):
                    pass
        for rel, role, dbn, applied, sha, sts in parsed:
            for st in sts:
                if st.op in ('UPDATE', 'DELETE') and st.table and not is_custom(st.table):
                    t = st.table.lower()
                    txt = tokens_text(st.toks)
                    ids = set()
                    for m in re.finditer(r'`(?:entry|Entry|guid|spell_id|ID|id)`\s*(?:=\s*(\d+)|IN\s*\(([\d, ]+)\))', txt):
                        ids |= ints((m.group(1) or m.group(2)).split(','))
                    kindmap = {'creature_template': 'creature', 'creature_template_model': 'creature', 'gameobject_template': 'gameobject',
                               'item_template': 'item', 'item_loot_template': 'item', 'npc_vendor': 'creature',
                               'spell_script_names': 'spell', 'reference_loot_template': 'reference'}
                    if t in kindmap:
                        add(kindmap[t], ids, f'module SQL {st.file}:{st.line} ({st.op})')

        # C++ constants by name (the identifier says what the number is)
        consts, cpp_configs = scan_cpp(ref)
        name_kinds = [(re.compile(r'(^|_)(NPC|CREATURE|ENTRY_NPC|BOSS|HELPER_ENTRY|GUARD_ENTRY)(_|$)|Entry$|CreatureEntry|NpcEntry', re.I), 'creature'),
                      (re.compile(r'(^|_)SPELL(_|$)|Spell(Id)?$|^Spell[A-Z]|Aura$|AuraId|Visual$', re.I), 'spell'),
                      (re.compile(r'(^|_)(GO|GOB|GAMEOBJECT|OBJECT)(_|$)|GameObject|Gameobject', re.I), 'gameobject'),
                      (re.compile(r'(^|_)ITEM(_|$)|Item(Entry|Id)?$|^Item[A-Z]|Cache[A-Z]?\w*Entry|Currency', re.I), 'item'),
                      (re.compile(r'(^|_)MAP(_|$)|MapId$|Map$', re.I), 'map'),
                      (re.compile(r'(^|_)(TELE|GAME_TELE)(_|$)|Tele(Id)?$', re.I), 'tele'),
                      (re.compile(r'(^|_)(QUEST)(_|$)|Quest(Id)?$', re.I), 'quest'),
                      (re.compile(r'(^|_)(DISPLAY|MODEL)(_|$)|DisplayId$|Model(Id)?$', re.I), 'display'),
                      (re.compile(r'(^|_)(GOSSIP|MENU)(_|$)|Gossip|MenuId', re.I), 'gossip'),
                      (re.compile(r'(^|_)(TEXT|SAY|YELL|EMOTE)(_|$)|TextId|BroadcastText', re.I), 'text'),
                      (re.compile(r'(^|_)(EVENT)(_|$)|GameEvent', re.I), 'event'),
                      (re.compile(r'Opcode|^SMSG|^CMSG|^MSG_', re.I), 'opcode'),
                      (re.compile(r'Message(Id)?$|^MESSAGE', re.I), 'message')]
        const_rows = []
        for rel, ln, name, val, ctx in consts:
            kind = next((k for rx, k in name_kinds if rx.search(name)), '')
            const_rows.append([rel, ln, name, val, kind, '', ctx])
        # where each number is found in the database
        numeric = {int(r[3], 16) if r[3].lower().startswith('0x') else int(float(r[3])) for r in const_rows
                   if re.fullmatch(r'-?(0x[0-9a-fA-F]+|\d+)', r[3])}
        numeric = {n for n in numeric if n >= 100}
        found = collections.defaultdict(list)
        probes = [('creature_template', 'entry'), ('gameobject_template', 'entry'), ('item_template', 'entry'),
                  ('game_tele', 'id'), ('quest_template', 'ID'), ('spell_dbc', 'ID'), ('creature', 'guid'),
                  ('gameobject', 'guid'), ('gossip_menu', 'MenuID'), ('npc_text', 'ID'), ('broadcast_text', 'ID'),
                  ('game_event', 'eventEntry'), ('spell_script_names', 'spell_id')]
        nums = sorted(numeric)
        for t, c in probes:
            if t.lower() not in winfo:
                continue
            real = winfo[t.lower()][3]
            for chunk in range(0, len(nums), 2000):
                part = nums[chunk:chunk + 2000]
                for (v,) in db.query(f"SELECT DISTINCT `{c}` FROM `{ws}`.`{real}` WHERE `{c}` IN ({','.join(map(str, part))})"):
                    found[int(v)].append(t)
        for r in const_rows:
            try:
                v = int(r[3], 16) if r[3].lower().startswith('0x') else int(float(r[3]))
            except ValueError:
                continue
            r[5] = ','.join(found.get(v, []))
            kind_by_name = r[4]
            tables_hit = found.get(v, [])
            # only the Manastorm code itself feeds the closure: the module and the core's
            # AscensionManastorm* files. Core files that merely mention Manastorm (Unit.h,
            # AscensionCompat.cpp, ...) keep their constants in cpp_constants.tsv as evidence only.
            # Opcodes, field indices and visual ids are not spells or creatures whatever their name says.
            manastorm_code = r[0].startswith(MODULE + '/') or 'AscensionManastorm' in r[0]
            if not manastorm_code or re.search(r'OPCODE|SMSG|CMSG|^CURRENT_|_FIELD$|FIELD_|INDEX|VISUAL', r[2]):
                continue
            k2 = {'creature': 'creature_template', 'gameobject': 'gameobject_template', 'item': 'item_template',
                  'tele': 'game_tele', 'quest': 'quest_template'}.get(kind_by_name)
            if k2 and k2 in tables_hit:
                add({'creature_template': 'creature', 'gameobject_template': 'gameobject', 'item_template': 'item',
                     'game_tele': 'tele', 'quest_template': 'quest'}[k2], {v}, f'C++ {r[0]}:{r[1]} {r[2]}')
            elif kind_by_name == 'spell':
                pass   # spells from C++ come from cpp_spell_constants (by use), below
        write_tsv(out / 'cpp_constants.tsv', ['file', 'line', 'name', 'value', 'kind_by_name', 'found_in_db_tables', 'context'],
                  const_rows)
        # spell constants by use (the closure took them by name before this)
        data_spells = {}
        for t, cs in (('manastorm_affix_rank_spell', ('spell_id',)),
                      ('manastorm_affix_catalog', ('root_spell_id', 'death_trigger_spell_id', 'secondary_death_trigger_spell_id'))):
            for r in db_final.get((ws, t), (None, {}))[1].values():
                for c in cs:
                    try:
                        data_spells.setdefault(int(r[c]), f'{t}.{c}')
                    except (TypeError, ValueError):
                        pass
        spell_class = classify_spell_constants(ref, consts, data_spells)
        for rel, ln, name, val, mcode, verdict, ev in spell_class:
            if verdict == 'Manastorm spell':
                add('spell', {int(val, 16) if val.lower().startswith('0x') else int(val)}, f'C++ {rel}:{ln} {name}')
        write_tsv(out / 'cpp_spell_constants.tsv', ['file', 'line', 'name', 'value', 'manastorm_code', 'verdict', 'evidence'],
                  spell_class)

        # spawns of the segments' route creatures and their templates
        def fetch(table, where, kind_reason):
            tl = table.lower()
            if tl not in winfo:
                db_counts.append((f'{ws}.{table} [{kind_reason}]', 'table absent'))
                return []
            try:
                cols, pk, real, rs = dbrows(ws, winfo, tl, where)
                store.declare(real, cols, pk)
            except RuntimeError as e:
                print(f'FETCH FAILED {table}: {str(e).splitlines()[0]}', file=sys.stderr)
                db_counts.append((f'{ws}.{table} [{kind_reason}]', 'query failed: ' + str(e).splitlines()[0]))
                return []
            for r in rs:
                store.add(real, r, 'db', '', kind_reason)
            db_counts.append((f'{ws}.{real} [{kind_reason}]', len(rs)))
            return rs

        def inlist(ids):
            return ','.join(str(i) for i in sorted(ids)) or 'NULL'

        # instance maps among the segment maps: their whole spawn lists are the floors' content
        inst_maps = set()
        if 'instance_template' in winfo:
            inst_maps = ints(v for (v,) in db.query(f'SELECT map FROM `{ws}`.instance_template WHERE map IN ({inlist(cl["map"])})'))
        spawn_rows = fetch('creature', f'guid IN ({inlist(cl["spawn_guid"])}) OR map IN ({inlist(inst_maps)})',
                           'segment route guid, or a spawn on a segment instance map')
        for r in spawn_rows:
            for c in ('id1', 'id2', 'id3', 'id'):
                if c in r:
                    add('creature', ints([r[c]]), 'creature spawn (segment)')
        go_rows = fetch('gameobject', f'guid IN ({inlist(cl["go_guid"])}) OR map IN ({inlist(inst_maps)}) OR id IN ({inlist(cl["gameobject"])})',
                        'hub return, module gameobject, or a spawn on a segment instance map')
        for r in go_rows:
            add('gameobject', ints([r.get('id')]), 'gameobject spawn')
        guids = ints(r['guid'] for r in spawn_rows)
        fetch('creature_addon', f'guid IN ({inlist(guids)})', 'addon of a closure spawn')
        fetch('creature_formations', f'leaderGUID IN ({inlist(guids)}) OR memberGUID IN ({inlist(guids)})', 'formation of a closure spawn')
        paths = set()
        if 'creature_addon' in winfo:
            paths = ints(v for (v,) in db.query(f'SELECT path_id FROM `{ws}`.creature_addon WHERE guid IN ({inlist(guids)})'))
        fetch('waypoint_data', f'id IN ({inlist(paths)})', 'path of a closure spawn')
        fetch('linked_respawn', f'guid IN ({inlist(guids)}) OR linkedGuid IN ({inlist(guids)})', 'linked respawn of a closure spawn')
        fetch('pool_creature', f'guid IN ({inlist(guids)})', 'pool of a closure spawn')
        fetch('game_event_creature', f'guid IN ({inlist(guids)})', 'event of a closure spawn')
        gguids = ints(r['guid'] for r in go_rows)
        fetch('gameobject_addon', f'guid IN ({inlist(gguids)})', 'addon of a closure gameobject')
        fetch('game_event_gameobject', f'guid IN ({inlist(gguids)})', 'event of a closure gameobject')
        # mod-coa-raid-difficulty's database AI (CoaBossAI.cpp): the boss rows, cast schedules and summons of the
        # closure's creatures, their spells and summoned creatures into the closure
        base_entries = cl['creature'] | {e % 100000 for e in cl['creature']}
        for t_, c_ in (('coa_boss', 'entry'), ('coa_boss_schedule', 'entry'), ('coa_boss_summon', 'entry')):
            rs_ = fetch(t_, f'{c_} IN ({inlist(base_entries)})', 'CoA boss AI row of a closure creature (mod-coa-raid-difficulty)')
            for r_ in rs_:
                for c in ('spell_d0', 'spell_d1', 'spell_d2', 'spell_d3', 'effect_d0', 'effect_d1', 'effect_d2', 'effect_d3',
                          'summon_buff_spell'):
                    if r_.get(c) not in (None, '0'):
                        add('spell', ints([r_[c]]), f'{t_}.{c} of {r_.get("entry")}')
                for c in ('summon_entry', 'replace_entry'):
                    if r_.get(c) not in (None, '0'):
                        add('creature', ints([r_[c]]), f'{t_}.{c} of {r_.get("entry")}')
        # templates
        ct = fetch('creature_template', f'entry IN ({inlist(cl["creature"])})', 'closure creature')
        for r in ct:
            add('gossip_menu', ints([r.get('gossip_menu_id')]), f'creature_template {r["entry"]}.gossip_menu_id')
            for c in ('difficulty_entry_1', 'difficulty_entry_2', 'difficulty_entry_3', 'KillCredit1', 'KillCredit2'):
                if r.get(c):
                    add('creature_ref', ints([r[c]]), f'creature_template {r["entry"]}.{c}')
            for c in ('lootid',):
                if r.get(c):
                    add('creature_loot', ints([r[c]]), f'creature_template {r["entry"]}.lootid')
        ents = cl['creature']
        fetch('creature_template_model', f'CreatureID IN ({inlist(ents)})', 'closure creature')
        displays = set()
        if 'creature_template_model' in winfo:
            displays = ints(v for (v,) in db.query(f'SELECT CreatureDisplayID FROM `{ws}`.creature_template_model WHERE CreatureID IN ({inlist(ents)})'))
        add('display', displays, 'creature_template_model')
        fetch('creature_model_info', f'DisplayID IN ({inlist(cl["display"])})', 'closure display')
        for t in ('creature_template_addon', 'creature_template_resistance', 'creature_template_spell',
                  'creature_template_movement', 'creature_onkill_reputation', 'creature_equip_template'):
            fetch(t, f'{"CreatureID" if t in ("creature_template_resistance", "creature_template_spell", "creature_template_movement", "creature_equip_template") else "entry"} IN ({inlist(ents)})'
                  if t not in ('creature_onkill_reputation',) else f'creature_id IN ({inlist(ents)})', 'closure creature')
        fetch('smart_scripts', f'(source_type=0 AND entryorguid IN ({inlist(ents)})) OR (source_type=0 AND -entryorguid IN ({inlist(guids)})) '
                               f'OR (source_type=1 AND entryorguid IN ({inlist(cl["gameobject"])}))', 'closure creature or gameobject')
        # actionlists 9 called by those
        al = set()
        if 'smart_scripts' in winfo:
            for (a1, a2, a3, at) in db.query(f'SELECT action_param1, action_param2, action_param3, action_type FROM `{ws}`.smart_scripts '
                                             f'WHERE source_type IN (0,1) AND (entryorguid IN ({inlist(ents)}) OR -entryorguid IN ({inlist(guids)}))'):
                if at == '80':
                    al.add(int(a1))
                if at in ('87', '88'):
                    al |= ints([a1, a2, a3])
        fetch('smart_scripts', f'source_type=9 AND entryorguid IN ({inlist(al)})', 'actionlist of a closure script')
        fetch('creature_text', f'CreatureID IN ({inlist(ents)})', 'closure creature')
        btxt = set()
        if 'creature_text' in winfo:
            btxt = ints(v for (v,) in db.query(f'SELECT BroadcastTextId FROM `{ws}`.creature_text WHERE CreatureID IN ({inlist(ents)})'))
        menus = cl['gossip_menu']
        fetch('gossip_menu', f'MenuID IN ({inlist(menus)})', 'closure gossip')
        textids = set()
        if 'gossip_menu' in winfo:
            textids = ints(v for (v,) in db.query(f'SELECT TextID FROM `{ws}`.gossip_menu WHERE MenuID IN ({inlist(menus)})'))
        fetch('gossip_menu_option', f'MenuID IN ({inlist(menus)})', 'closure gossip')
        if 'gossip_menu_option' in winfo:
            btxt |= ints(v for (v,) in db.query(f'SELECT OptionBroadcastTextID FROM `{ws}`.gossip_menu_option WHERE MenuID IN ({inlist(menus)})'))
        fetch('npc_text', f'ID IN ({inlist(textids)})', 'closure gossip text')
        if 'npc_text' in winfo:
            for row in db.query(f'SELECT BroadcastTextID0,BroadcastTextID1,BroadcastTextID2,BroadcastTextID3,BroadcastTextID4,BroadcastTextID5,BroadcastTextID6,BroadcastTextID7 FROM `{ws}`.npc_text WHERE ID IN ({inlist(textids)})'):
                btxt |= ints(row)
        fetch('broadcast_text', f'ID IN ({inlist(btxt)})', 'closure text')
        fetch('conditions', f'(SourceTypeOrReferenceId=22 AND SourceEntry IN ({inlist(ents)})) OR (SourceTypeOrReferenceId IN (14,15) AND SourceGroup IN ({inlist(menus)})) '
                            f'OR (SourceTypeOrReferenceId=13 AND SourceEntry IN ({inlist(cl["spell"])})) OR (SourceTypeOrReferenceId=17 AND SourceEntry IN ({inlist(cl["spell"])})) '
                            f'OR (SourceTypeOrReferenceId=23 AND SourceGroup IN ({inlist(ents)}))', 'closure creature, gossip or spell')
        fetch('npc_vendor', f'entry IN ({inlist(ents)})', 'closure creature')
        if 'npc_vendor' in winfo:
            add('item', ints(v for (v,) in db.query(f'SELECT item FROM `{ws}`.npc_vendor WHERE entry IN ({inlist(ents)})')), 'npc_vendor of a closure creature')
        # gameobjects
        gos = cl['gameobject']
        fetch('gameobject_template', f'entry IN ({inlist(gos)})', 'closure gameobject')
        fetch('gameobject_template_addon', f'entry IN ({inlist(gos)})', 'closure gameobject')
        # items, loot
        items = cl['item']
        fetch('item_template', f'entry IN ({inlist(items)})', 'closure item')
        lr = fetch('item_loot_template', f'Entry IN ({inlist(items)})', 'loot of a closure item')
        refs = ints(r.get('Reference') for r in lr)
        refs |= cl['reference']
        seen = set()
        while refs - seen:
            new = refs - seen
            seen |= new
            rr = fetch('reference_loot_template', f'Entry IN ({inlist(new)})', 'reference reached from a closure loot')
            refs |= ints(r.get('Reference') for r in rr)
        fetch('creature_loot_template', f'Entry IN ({inlist(cl["creature_loot"])}) AND Entry IN (SELECT lootid FROM `{ws}`.creature_template WHERE entry IN ({inlist(cl["creature"] - set())}) AND (entry IN ({inlist(col("manastorm_segment", "objective_creature_entry") | col("manastorm_treasure_keeper_rule", "creature_entry") | col("manastorm_greedy_demon_rule", "creature_entry"))})))',
              'loot of a segment objective, treasure keeper or greedy demon')
        # teleports, maps, spells, events
        fetch('game_tele', f'id IN ({inlist(cl["tele"])}) OR name LIKE \'%manastorm%\'', 'segment start, module teleport, or named Manastorm')
        fetch('instance_template', f'map IN ({inlist(cl["map"])})', 'segment map')
        fetch('instance_encounters', f'creditEntry IN ({inlist(cl["creature"])})', 'credit of a closure creature')
        fetch('access_requirement', f'mapId IN ({inlist(cl["map"])})', 'segment map')
        fetch('dungeon_access_template', f'map_id IN ({inlist(cl["map"])})', 'segment map')
        fetch('lfg_dungeon_template', f'map_id IN ({inlist(cl["map"])})', 'segment map')
        fetch('areatrigger_teleport', f'target_map IN ({inlist(cl["map"])}) OR Name LIKE \'%manastorm%\'', 'into a segment map')
        fetch('spell_script_names', f'ScriptName LIKE \'%manastorm%\' OR ABS(spell_id) IN ({inlist(cl["spell"])})', 'Manastorm script or closure spell')
        fetch('spell_dbc', f'ID IN ({inlist(cl["spell"])})', 'closure spell')
        fetch('spell_linked_spell', f'ABS(spell_trigger) IN ({inlist(cl["spell"])}) OR ABS(spell_effect) IN ({inlist(cl["spell"])})', 'closure spell')
        fetch('spell_proc', f'ABS(SpellId) IN ({inlist(cl["spell"])})', 'closure spell')
        fetch('spell_custom_attr', f'spell_id IN ({inlist(cl["spell"])})', 'closure spell')
        fetch('spell_target_position', f'ID IN ({inlist(cl["spell"])})', 'closure spell')
        fetch('spell_area', f'spell IN ({inlist(cl["spell"])})', 'closure spell')
        ev = set()
        if 'game_event_creature' in winfo:
            ev = ints(abs(int(v)) for (v,) in db.query(f'SELECT eventEntry FROM `{ws}`.game_event_creature WHERE guid IN ({inlist(guids)})'))
        fetch('game_event', f'eventEntry IN ({inlist(ev)}) OR description LIKE \'%manastorm%\'', 'event of a closure spawn, or named Manastorm')
        # every core table row naming Manastorm in a text column (indirect, by name)
        for tl, (cols, pk, _, real) in sorted(winfo.items()):
            if is_custom(real) or tl in ('broadcast_text_locale', 'creature_template_locale', 'item_template_locale', 'quest_template_locale'):
                continue
            txt = [c for c, tp in db.query(f"SELECT column_name, data_type FROM information_schema.columns WHERE table_schema='{ws}' AND table_name='{real}' AND data_type IN ('varchar','text','mediumtext','longtext','char','tinytext')")]
            if not txt:
                continue
            where = ' OR '.join(f"`{c}` LIKE '%manastorm%'" for c in txt)
            n = db.query(f'SELECT COUNT(*) FROM `{ws}`.`{real}` WHERE {where}')[0][0]
            if int(n):
                fetch(real, where, 'a text column names Manastorm')
        write_tsv(out / 'closure.tsv', ['kind', 'id', 'first_reason'],
                  sorted(((k, i, via[(k, i)]) for k, s in cl.items() for i in s), key=lambda x: (x[0], x[1])))
    else:
        consts, cpp_configs = scan_cpp(ref)
        write_tsv(out / 'cpp_constants.tsv', ['file', 'line', 'name', 'value', 'kind_by_name', 'found_in_db_tables', 'context'],
                  [[*r[:4], '', '', r[4]] for r in consts])

    # ---- kind TSVs
    # the module's final state per record (replayed SQL in the updater's order)
    for m in models.values():
        for t in m.tables.values():
            for row in t.rows.values():
                store.set_final(t.name, row)
    header = ['table', 'key', 'sources', 'ops', 'via', 'final', 'data']
    kind_counts, custom_counts = {}, {}
    by_kind = collections.defaultdict(list)
    for tl in store.tables:
        by_kind[kind_of(tl)].append(tl)
    for old in out.glob('custom_*.tsv'):
        old.unlink()
    for k in KINDS:
        def gen(k=k):
            for tl in sorted(by_kind.get(k, [])):
                for key, srcs, ops, via, data, flag in store.rows(tl):
                    yield store.real[tl], key, srcs, ops, via, flag, data
        kind_counts[k] = write_tsv(out / f'{k}.tsv', header, gen())
    for tl in sorted(by_kind.get('custom', [])):
        cols = store.columns.get(tl) or []

        def gen2(tl=tl, cols=cols):
            lc = {c.lower() for c in cols}
            for key, srcs, ops, via, data, flag in store.rows(tl):
                d = json.loads(data)
                if isinstance(d, list):
                    vals = d
                else:
                    lk = {kk.lower(): v for kk, v in d.items()}
                    vals = [lk.get(c.lower(), '<not given>') for c in cols]
                    extra = {kk: v for kk, v in d.items() if kk.lower() not in lc}
                    if extra:
                        vals = vals + [json.dumps(extra, ensure_ascii=False)]
                yield [key, srcs, ops, via, flag] + vals
        custom_counts[tl] = write_tsv(out / f'custom_{tl}.tsv', ['key', 'sources', 'ops', 'via', 'final'] + cols, gen2())
    write_tsv(out / 'table_columns.tsv', ['table', 'kind', 'primary_key', 'columns'],
              sorted((store.real[tl], kind_of(tl), ','.join(store.pk.get(tl) or []), ','.join(store.columns.get(tl) or []))
                     for tl in store.tables))

    # ---- config
    conf_rows = scan_conf(ref) + cpp_configs
    write_tsv(out / 'config.tsv', ['origin', 'source', 'line', 'key', 'default', 'type', 'comment_or_context'], conf_rows)

    # ---- repack database against the module's replayed final state
    diff_rows, summary = [], []
    unre_by_table = collections.Counter()
    for m in models.values():
        for st, why in m.unreplayed:
            unre_by_table[(st.table or '').lower()] += 1
    if db:
        for dbn, sname in (('world', a.world), ('characters', a.characters)):
            m = models[dbn]
            names = {t for (s, t) in db_final if s == sname} | {k for k in m.tables if is_custom(k)}
            for name in sorted(names):
                mt = m.tables.get(name)
                dpk, drows = db_final.get((sname, name), (None, {}))
                if mt is None:
                    summary.append((dbn, name, 0, len(drows), 0, len(drows), 0, 0, 'table only in the database'))
                    continue
                if (sname, name) not in db_final:
                    tmp = any('TEMPORARY' in st.flags for x in parsed for st in x[5]
                              if (st.table or '').lower() == name and st.op == 'CREATE')
                    summary.append((dbn, name, len(mt.rows), 0, len(mt.rows), 0, 0, 0,
                                    'temporary table of the build (not kept)' if tmp else 'table not in the database'))
                    continue
                pk = dpk or mt.pk
                mrows = {}
                for r in mt.rows.values():
                    lk = {kk.lower(): v for kk, v in r.items()}
                    mrows[tuple(canon(lk.get(c.lower())) for c in pk)] = (r, mt.origin.get(mt.key_of(r) if mt.pk else None, ''))
                for k, r in mt.rows.items():
                    pass
                only_m = only_d = differ = same = 0
                origins = {tuple(canon(x) for x in k): mt.origin.get(k, '') for k in mt.rows} if mt.pk else {}
                for k in sorted(set(mrows) | set(drows), key=lambda x: [str(v) for v in x]):
                    mr, dr = mrows.get(k, (None, ''))[0], drows.get(k)
                    if dr is None:
                        only_m += 1
                        diff_rows.append((dbn, name, '|'.join(map(str, k)), 'only in module SQL', origins.get(k, ''), ''))
                        continue
                    if mr is None:
                        only_d += 1
                        diff_rows.append((dbn, name, '|'.join(map(str, k)), 'only in repack DB', '', ''))
                        continue
                    lm = {kk.lower(): canon(v) for kk, v in mr.items()}
                    d = {c: [lm.get(c.lower()), canon(dr.get(c))] for c in dr
                         if not same_value(lm.get(c.lower(), '<absent>'), canon(dr.get(c)))}
                    if d:
                        differ += 1
                        diff_rows.append((dbn, name, '|'.join(map(str, k)), 'differs [module, repack]', origins.get(k, ''),
                                          json.dumps(d, ensure_ascii=False)))
                    else:
                        same += 1
                note = f'{unre_by_table[name]} unreplayed statements on this table (sql_unreplayed.tsv)' if unre_by_table[name] else ''
                if mt and any('TEMPORARY' in st.flags for x in parsed for st in x[5] if (st.table or '').lower() == name and st.op == 'CREATE'):
                    note = (note + '; ' if note else '') + 'temporary table of the build (not kept)'
                summary.append((dbn, name, len(mrows), len(drows), only_m, only_d, differ, same, note))
        write_tsv(out / 'db_vs_module.tsv', ['database', 'table', 'key', 'status', 'module_origin', 'columns'], diff_rows)
        write_tsv(out / 'db_vs_module_summary.tsv', ['database', 'table', 'module_rows', 'repack_rows', 'only_module',
                                                     'only_repack', 'differ', 'same', 'note'], summary)
        write_tsv(out / 'db_realm_diffs.tsv', ['table', 'schema', 'key', 'status', 'columns [acore_world, other]'], realm_diff_rows)

    unre = [(st.file, st.line, st.op, st.table or '', why, tokens_text(st.toks)[:240]) for st, why in
            models['world'].unreplayed + models['characters'].unreplayed]
    write_tsv(out / 'sql_unreplayed.tsv', ['file', 'line', 'op', 'table', 'why', 'text_head'], unre)

    # ---- manifest
    man = [('reference', str(ref)), ('commit', commit),
           ('module_sql_files', sum(1 for x in parsed if x[1].startswith('module'))),
           ('core_sql_files', sum(1 for x in parsed if x[1].startswith('core'))),
           ('statements', sum(len(x[5]) for x in parsed)), ('statement_runs', len(stmt_rows)), ('tuples', sum(len(s.rows) for x in parsed for s in x[5])),
           ('tuples_written', sum(tuples_written.values())), ('unreplayed_statements', len(unre))]
    man += [(f'kind:{k}', n) for k, n in kind_counts.items()]
    man += [(f'custom:{k}', n) for k, n in custom_counts.items()]
    man += [(f'db:{k}', n) for k, n in db_counts]
    man += [('config_rows', len(conf_rows))]
    man += [(f'dbc:{k}', v) for k, v in dump_dbcs(a.dbc, out).items()] + [('dbc_dir', str(a.dbc))]
    man += [(k, v) for k, v in core_tables(ref, out).items()]
    man += [('segments_by_map', segments_by_map(out, a.dbc))]
    nb, nm = boss_scripts(out, ref, a.our_core)
    man += [('boss_scripts', nb), ('boss_mechanics', nm), ('our_core', str(a.our_core))]
    nh, _ = boss_script_hunks(out, ref, a.our_core)
    man += [('hook_signatures', hook_signatures(out, ref, a.our_core))]
    man += [(f'ascension_dbc:{k}', v) for k, v in compare_ascension_dbcs(out, a.ascension_dbc, a.dbc).items()]
    man += [('spell_renumber_refs', renumber_references(out, ref, published=final_out, spell_dbcs=[('CoA Spell.dbc', a.dbc / 'Spell.dbc'),
                                                                     ('Ascension Spell.dbc', Path('D:/ASCENSION DBC/Spell.dbc'))]))]
    man += [('boss_script_hunks', nh)]
    if db:
        man += [('db_version', db.query('SELECT VERSION()')[0][0]), ('db_world', a.world), ('db_characters', a.characters)]
    write_tsv(out / 'extract_manifest.tsv', ['what', 'value'], man)
    for k, v in man:
        print(f'{k}\t{v}')
    # every SQL tuple must land in a table
    total = sum(len(s.rows) for x in parsed for s in x[5] if s.op in ('INSERT', 'REPLACE'))
    if total != sum(tuples_written.values()):
        print(f'FAIL: {total} tuples parsed, {sum(tuples_written.values())} written; nothing published, the tables stay in {out}',
              file=sys.stderr)
        return 1
    for old in final_out.glob('custom_*.tsv'):   # a custom table this run no longer has goes
        if not (out / old.name).exists():
            old.unlink()
    final_out.mkdir(parents=True, exist_ok=True)
    for f in sorted(out.iterdir()):
        if f.name != 'assets_dbc_rows.tsv':
            shutil.copyfile(f, final_out / f.name)
    shutil.rmtree(out, ignore_errors=True)
    print(f'published to {final_out}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
