"""The client's Manastorm message table and main's word 3 rule (decided 2026-11-08, design section 19: a ManastormMessages row with word 3
set is never shown; 0x9BD is not ported).

Ascension's client toasts a row of ManastormMessages.dbc (shipped as Ascension has it, `manastorm-tables.MPQ`) when a stage completes:
0x65E's handler (Extensions.dll 0x102D5080) fires MANASTORM_LEVEL_UNLOCKED(icon, title, description) for each row whose word 1 is the
client's difficulty, word 2 the completed level, and word 3 is 0 or a game event 0x9BD says is active. Ours has no game events: the port's
handler of the stage-completed message (0x0797) fires the event for rows with word 3 = 0 only. The add-on never reads the table: its
toast (`ToastNotificationSystem:MANASTORM_LEVEL_UNLOCKED`, FrameXML\\Notifications\\ToastNotificationSystem.lua:303-307, an overlay
piece) only shows what the event hands it.

  python -I pipeline/tools/manastorm_messages.py            writes docs/manastorm/data/messages_client.tsv (every row: its words, its text,
                                                            shown or never)
  python -I pipeline/tools/manastorm_messages.py --check    fails when the committed table differs from the DBC under the rule, when a
                                                            file of Ascension's interface reads the table, or when ui_natives.tsv's
                                                            MANASTORM_LEVEL_UNLOCKED row does not state the rule
  python -I pipeline/tools/manastorm_messages.py --check --mutate shown|reader|native   one fault on purpose (must exit 1)
"""
import argparse
import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import manastorm_chain as mc  # noqa: E402
import paths  # noqa: E402

DATA = os.path.join(os.path.dirname(paths.ROOT), "docs", "manastorm", "data")
OUT = os.path.join(DATA, "messages_client.tsv")
COLS = ["id", "difficulty", "level", "word3_event", "shown", "icon", "title", "description"]
RULE = "word 3 set: never shown"
READER = re.compile(r"ManastormMessages|GetManastormMessage|C_Manastorm\.GetMessage", re.I)


def build():
    t = mc.dbc("coa", "ManastormMessages")
    rows = []
    for i in range(t.count):
        w3 = t.u32(i, 3)
        rows.append({"id": t.u32(i, 0), "difficulty": t.u32(i, 1), "level": t.u32(i, 2), "word3_event": w3,
                     "shown": "yes (word 3 is 0)" if w3 == 0 else "never (%s: the game event %d is AzerothCore's, not Ascension's; "
                                                                     "main, 2026-11-08)" % (RULE, w3),
                     "icon": t.str(i, 4), "title": t.str(i, 5), "description": t.str(i, 22).replace("\t", " ").replace("\n", " ")})
    return rows


def render(rows):
    return "\t".join(COLS) + "\n" + "".join("\t".join(str(r[c]) for c in COLS) + "\n" for r in rows)


def readers(mutate=False):
    """Every Lua or XML file of Ascension's interface that reads the message table itself."""
    coa = mc.chain("coa")
    hits = []
    for k, v in coa.where().items():
        if k.startswith("interface\\") and k.endswith((".lua", ".xml")) and v[0] >= 0:
            data = coa.read(v[1]) or b""
            for n, line in enumerate(data.decode("utf-8", "replace").split("\n"), 1):
                if READER.search(line) and not line.lstrip().startswith("--"):
                    hits.append("%s:%d" % (v[1], n))
    if mutate:
        hits.append("Interface\\AddOns\\Ascension_Manastorm\\Manastorm.lua:1 (MUTATION: a read of ManastormMessages)")
        print("MUTATION reader: the add-on read as reading the message table")
    return hits


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--mutate", choices=["shown", "reader", "native"])
    a = ap.parse_args()
    rows = build()
    never = sum(1 for r in rows if r["word3_event"])
    print("ManastormMessages rows %d: shown %d, never %d (word 3 set)" % (len(rows), len(rows) - never, never))
    if not a.check:
        open(OUT, "w", encoding="utf-8", newline="\n").write(render(rows))
        return 0
    faults = []
    have = open(OUT, encoding="utf-8", newline="").read().replace("\r\n", "\n") if os.path.exists(OUT) else ""
    committed = list(csv.DictReader(have.splitlines(), delimiter="\t")) if have else []
    if a.mutate == "shown":
        victim = next(r for r in committed if r["word3_event"] != "0")
        victim["shown"] = "yes (word 3 is 0)"
        print("MUTATION shown: row %s (word 3 %s) marked shown" % (victim["id"], victim["word3_event"]))
    for r in committed:
        shown = r["shown"].startswith("yes")
        if shown != (r["word3_event"] == "0"):
            faults.append("messages_client.tsv row %s: word 3 is %s, and it is marked %r" % (r["id"], r["word3_event"], r["shown"][:30]))
    if not a.mutate and have != render(rows):
        faults.append("messages_client.tsv differs from ManastormMessages.dbc under the rule: regenerate")
    for h in readers(a.mutate == "reader"):
        faults.append("a file of Ascension's interface reads the message table itself (the rule lives in the port's handler only): " + h)
    nat = [r for r in csv.DictReader(open(os.path.join(DATA, "ui_natives.tsv"), encoding="utf-8"), delimiter="\t")
           if r["name"] == "MANASTORM_LEVEL_UNLOCKED"]
    text = nat[0]["state_read_or_sent"] if nat else ""
    if a.mutate == "native":
        text = text.replace(RULE, "")
        print("MUTATION native: the rule taken out of ui_natives.tsv's MANASTORM_LEVEL_UNLOCKED row")
    if RULE not in text:
        faults.append("ui_natives.tsv: the MANASTORM_LEVEL_UNLOCKED row does not state the port's rule (%r)" % RULE)
    for f in faults[:20]:
        print("FAULT " + f)
    print("the message table, its readers and the native's rule agree" if not faults else "faults %d" % len(faults))
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
