"""The client's run messages against the realm's (mod-atherion-runs' PROTOCOL.md), field by field.

  python -I pipeline/tools/manastorm_protocol_check.py --check [--protocol PATH]            exit 1 on any difference
  python -I pipeline/tools/manastorm_protocol_check.py --check --mutate [--protocol PATH]   0x0794's state byte dropped from the
                                                                                            client's side as read (must fail)

The realm's side: PROTOCOL.md's two tables (client to server: opcode, size, payload; server to client: opcode, payload) and its
"Not sent yet" list. Its payloads name each field as `type name` in backticks, a repetition as `n x {...}` or `n x \\`type\\``.
The client's side: the layouts in RunState.h's opcode enum (the layout each handler in RunProtocol.cpp / RunApi.cpp reads), the
handler table kHandlers (the opcodes the client reads) and each sender's byte count (Send(opcode, packet, bytes)).
Faults: an opcode one side has and the other neither has nor lists as not sent; a server-to-client message whose fields (types
in order, repetitions with their element types) differ; a client-to-server message whose fields are not the realm's in order, or
whose size the realm does not take. PROTOCOL.md is found at server/mod-atherion-runs/PROTOCOL.md, else MANASTORM_PROTOCOL, else
agent 3's lane (lanes/ms-runs1).
"""
import argparse
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WORLD = os.path.join(REPO, "client", "WoW", "Source", "Retail", "Game", "World")
TYPES = {"u8": 1, "u16": 2, "u32": 4, "u64": 8, "f32": 4, "float": 4, "str": None, "string": None}
CANON = {"float": "f32", "string": "str"}


def protocol_path(given):
    for p in (given, os.path.join(REPO, "server", "mod-atherion-runs", "PROTOCOL.md"), os.environ.get("MANASTORM_PROTOCOL"),
              os.path.join(os.path.dirname(os.path.dirname(REPO)), "lanes", "ms-runs1", "server", "mod-atherion-runs", "PROTOCOL.md"),
              os.path.join(os.path.dirname(REPO), "ms-runs1", "server", "mod-atherion-runs", "PROTOCOL.md"),
              # from the main tree (AtherionWoW beside lanes/): the lanes folder is the repo's sibling
              os.path.join(os.path.dirname(REPO), "lanes", "ms-runs1", "server", "mod-atherion-runs", "PROTOCOL.md")):
        if p and os.path.exists(p):
            return p
    return None


def build(tokens):
    """tokens: ("t", type) / ("x",) / ("{",) / ("}",) -> a list of types and ("*", [...]) repetitions"""
    out, stack, pending = [], [], False
    cur = out
    for tok in tokens:
        if tok[0] == "x":
            pending = True
        elif tok[0] == "{":
            group = []
            stack.append((cur, pending))
            if pending:
                cur.append(("*", group))
                cur = group
            # a brace no repetition opens only groups what is in it
            pending = False
        elif tok[0] == "}":
            if stack:
                parent, was = stack.pop()
                if was:
                    cur = parent
        elif tok[0] == "t":
            if pending:
                cur.append(("*", [tok[1]]))
                pending = False
            else:
                cur.append(tok[1])
    return out


def text(layout):
    return " ".join(x if isinstance(x, str) else "*(%s)" % text(x[1]) for x in layout) or "(empty)"


def fixed_size(layout):
    total = 0
    for x in layout:
        if not isinstance(x, str) or TYPES[x] is None:
            return None
        total += TYPES[x]
    return total


def realm_tokens(payload):
    payload = re.sub(r"\([^(){}]*\)", "", payload)   # notes in parentheses (a type's values, how a field is indexed)
    toks = []
    for m in re.finditer(r"`([^`]*)`|×|\{|\}", payload):
        if m.group(1) is not None:
            word = m.group(1).split()[0] if m.group(1).split() else ""
            if word in TYPES:
                toks.append(("t", CANON.get(word, word)))
        elif m.group(0) == "×":
            toks.append(("x",))
        else:
            toks.append((m.group(0),))
    return toks


def client_tokens(layout):
    toks = []
    for m in re.finditer(r"\b(u8|u16|u32|u64|float|string|f32|str)\b|\bx\b|\{|\}", layout):
        if m.group(1):
            toks.append(("t", CANON.get(m.group(1), m.group(1))))
        elif m.group(0) == "x":
            toks.append(("x",))
        else:
            toks.append((m.group(0),))
    return toks


def read_realm(path):
    c2s, s2c, unsent = {}, {}, set()
    section = None
    for line in open(path, encoding="utf-8"):
        if line.startswith("## Client to server"):
            section = "c2s"
        elif line.startswith("## Server to client"):
            section = "s2c"
        elif line.startswith("## Not sent yet"):
            section = "unsent"
        elif line.startswith("## "):
            section = None
        if section == "unsent":
            for a, b in re.findall(r"0x(07[0-9A-F]{2})(?:-0x(07[0-9A-F]{2}))?", line):
                lo, hi = int(a, 16), int(b or a, 16)
                unsent.update(range(lo, hi + 1))
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.startswith("| 0x") else None
        if not cells:
            continue
        op = int(cells[0], 16)
        if section == "c2s":
            sizes = {int(x) for x in re.findall(r"\d+", cells[2])}
            c2s[op] = (sizes, build(realm_tokens(cells[3])), cells[3])
        elif section == "s2c":
            payload = cells[2] if cells[2].lower() != "empty" else ""
            s2c[op] = (build(realm_tokens(payload)), cells[2])
    return c2s, s2c, unsent


def read_client(mutate):
    enum = re.compile(r"^\s*((?:C|S)?MSG_RUN_\w+) = (0x07[0-9A-F]{2}),\s*//\s*(.*)$")
    layouts, cur = {}, None
    for line in open(os.path.join(WORLD, "RunState.h"), encoding="utf-8"):
        m = enum.match(line)
        if m:
            cur = [m.group(1), int(m.group(2), 16), m.group(3)]
            layouts[cur[1]] = cur
        elif cur and re.match(r"^\s*//\s", line) and "=" not in line:
            cur[2] += " " + line.strip()[2:].strip()
        else:
            cur = None
    out = {}
    for op, (name, _, comment) in layouts.items():
        # the layout: the braces' contents up to the Ascension opcode (0x6..), the part a reader reads
        lay = re.split(r"\s{2,}0x[0-9A-F]{3}\b|\s\(0x0570", comment)[0]
        lay = re.sub(r"\((?:[^()]*)\)", "", lay)   # notes in parentheses
        if mutate and op == 0x0794:
            lay = lay.replace("u8 state, ", "")
        out[op] = (name, build(client_tokens(lay)), lay)
    src = open(os.path.join(WORLD, "RunProtocol.cpp"), encoding="utf-8").read()
    handled = {name for name in re.findall(r"\{ ((?:C|S)?MSG_RUN_\w+), &On\w+ \}", src)}
    sends = {name: int(n) for name, n in re.findall(r"Send\(((?:C|S)?MSG_RUN_\w+), packet, (\d+)\)", src)}
    if "packet.U16(Run::kVersion)" in src:
        sends["MSG_RUN_VERSION"] = 2
    return out, handled, sends


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--mutate", action="store_true")
    ap.add_argument("--protocol")
    a = ap.parse_args()
    path = protocol_path(a.protocol)
    if not path:
        print("FAULT PROTOCOL.md not found (server/mod-atherion-runs, MANASTORM_PROTOCOL, lanes/ms-runs1)")
        return 1
    if a.mutate:
        print("MUTATION: 0x0794's state byte dropped from the client's layout as read")
    c2s, s2c, unsent = read_realm(path)
    mine, handled, sends = read_client(a.mutate)
    by_name = {v[0]: k for k, v in mine.items()}
    faults, equal = [], 0
    for op, (name, layout, lay) in sorted(mine.items()):
        if name.startswith("CMSG_") or name.startswith("MSG_"):
            if op not in c2s:
                if not name.startswith("MSG_") or op not in s2c:
                    faults.append("0x%04X %s: the client sends it, the realm's table has no such message" % (op, name))
                    continue
            if op in c2s:
                sizes, theirs, raw = c2s[op]
                size = sends.get(name)
                if size is None:
                    if name in ("CMSG_RUN_SLOT_KEYSTONE", "CMSG_RUN_CLAIM_VAULT"):
                        size = fixed_size(layout)   # declared, no sender built yet (Mythic+)
                    else:
                        faults.append("0x%04X %s: no sender with a byte count in RunProtocol.cpp" % (op, name))
                        continue
                if fixed_size(layout) != size:
                    faults.append("0x%04X %s: the layout is %s bytes, the sender sends %d" % (op, name, fixed_size(layout), size))
                if size not in sizes:
                    faults.append("0x%04X %s: the client sends %d bytes, the realm takes %s" % (op, name, size, sorted(sizes)))
                if text(layout) != text(theirs[:len(layout)]) or fixed_size(theirs[:len(layout)]) != size:
                    faults.append("0x%04X %s: client to server fields %s, the realm's %s" % (op, name, text(layout), text(theirs)))
                else:
                    equal += 1
        if name.startswith("SMSG_") or name.startswith("MSG_"):
            if name not in handled:
                faults.append("0x%04X %s: declared and not in kHandlers" % (op, name))
            if op not in s2c:
                if op not in unsent:
                    faults.append("0x%04X %s: the client reads it, the realm neither sends it nor lists it as not sent" % (op, name))
                continue
            theirs, raw = s2c[op]
            if text(layout) != text(theirs):
                faults.append("0x%04X %s: the client reads %s, the realm sends %s" % (op, name, text(layout), text(theirs)))
            else:
                equal += 1
    for op in sorted(set(c2s) | set(s2c)):
        if op not in mine:
            faults.append("0x%04X: in PROTOCOL.md, not in the client's table" % op)
    for f in faults:
        print("FAULT " + f)
    print("PROTOCOL.md %s: client to server %d, server to client %d, not sent yet %d; the client's messages %d, equal %d, faults %d"
          % (os.path.relpath(path, os.path.dirname(REPO)), len(c2s), len(s2c), len(unsent), len(mine), equal, len(faults)))
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
