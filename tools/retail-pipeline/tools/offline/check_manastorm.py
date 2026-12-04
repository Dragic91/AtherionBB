"""Manastorm's client assets (S2): every reference resolves or is in the committed list of what Ascension's own client lacks, the UI tables
equal the archives, and every file the pack would carry is one our engine loads. Runs manastorm_assets.py check, manastorm_ui.py --check and
manastorm_formats_scan.py, manastorm_retail_visuals.py, manastorm_assets.py relocate-check and manastorm_ui_deps.py --check, the range and map readers, aura 313, the spell set,
the encounter table, the id ledgers, the creature-record readers and S5.4's shared DBC rows (manastorm_dbc.py --check), each as its own process (they read the CoA clients' archives read-only).

To join offline_check.py's run, main adds "manastorm" to its CHECKS list (a shared file: agent 2 does not edit it).
"""
import os

import common

TOOLS = common.TOOLS


def run(result, shared):
    for args, what in ((["manastorm_assets.py", "check"], "the asset walk against assets_missing.tsv"),
                       (["manastorm_ui.py", "--check"], "the UI tables against the archives"),
                       (["manastorm_formats_scan.py"], "the pack's files against what our engine loads"),
                       (["manastorm_retail_visuals.py"], "Manastorm's spells against our retail visual layer"),
                       (["manastorm_assets.py", "relocate-check"], "the relocation, renames and in-place rewrites, read back"),
                       (["manastorm_ui_deps.py", "--check"], "the add-on's dependencies on Ascension's interface against the archives"),
                       (["manastorm_range_readers.py", "--check"], "every range and melee reader of our client against its table"),
                       (["manastorm_retail_maps.py", "--check"], "every reader of retail's map- and area-keyed tables against its table"),
                       (["manastorm_aura313.py"], "no spell of ours, base or appendix, carries aura 313"),
                       (["manastorm_spell_set.py"], "agent 1's spell set (spell_append.tsv) equals the client's appended Spell rows"),
                       (["manastorm_encounters.py", "--check"], "Manastorm's encounters in their own table, none appended to DungeonEncounter"),
                       (["manastorm_ledgers.py", "--check"], "every id block and kept CoA id against our id ledgers' allocators"),
                       (["manastorm_unit_readers.py", "--check"], "every reader of a creature's name, subname, classification and type flags"),
                       (["manastorm_currency_readers.py", "--check"], "every reader of Bedlam Bullion's count (an account balance, 0x07AE)"),
                       (["manastorm_messages.py", "--check"], "the message table under the word 3 rule, read by the port's handler only"),
                       (["manastorm_client_seams.py", "--check"], "the run's seams in the client's source: the account currencies, the range lift, 0x07A6's store"),
                       (["manastorm_client_data.py", "--check"], "the client's compiled-in gadget table and the protocol table against RunState.h"),
                       (["manastorm_protocol_check.py", "--check"], "the client's run messages against the realm's PROTOCOL.md, field by field"),
                       (["manastorm_summary.py", "--check"], "agent 2's headline counts (summary_client.tsv) against the tables"),
                       (["manastorm_dbc.py", "--check"], "S5.4's shared DBC rows: ids, collisions on both sides, every reference to its "
                                                         "end, the files they name, the world migrations' displays, maps and costs")):
        code, text = common.run_tool([os.path.join(TOOLS, args[0])] + args[1:])
        last = [l for l in text.splitlines() if l.strip()][-1:] or ["(no output)"]
        result.note("%s: %s" % (what, last[0]))
        if code:
            for line in text.splitlines():
                if line.startswith("FAULT"):
                    result.fault("%s: %s" % (args[0], line))
            if not any(f.startswith(args[0]) for f in result.faults):
                result.fault("%s exited %d: %s" % (args[0], code, last[0]))
    result.cannot("that a client loads the files (S7's scripted client walk does); that the art looks as Ascension's")
