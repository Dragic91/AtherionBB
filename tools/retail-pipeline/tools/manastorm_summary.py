"""Agent 2's headline counts, from the committed tables (S3 review 5, finding 7): docs/manastorm/data/summary_client.tsv (key, value), for main's
generated pages.

  python -I pipeline/tools/manastorm_summary.py           writes summary_client.tsv
  python -I pipeline/tools/manastorm_summary.py --check   fails when the committed file differs from the tables now

What each counts:
  collisions                 rows of assets_dbc_collisions.tsv whose status is collision (a new id, or agent 1's renumbering)
  collisions_unresolved      of them, with no new id
  moved                      rows moved to a block (assets_id_ranges.tsv)
  own_files, own_bytes       assets_files.tsv's own rows: every file Manastorm's content reaches
  archive_<name>_files/bytes the files each Manastorm archive carries: own files packed at their own path, every relocation entry
                             (moved, cloned, renamed, rewritten in place, relocated) at its archive, and the built ManastormEncounter.dbc
  archives_files/bytes       their sums
  relocation_files           assets_relocation.tsv's rows (every file placed under a Manastorm path or rewritten in place)
  relocated                  of them, Ascension's bytes moved under a token because ours holds other bytes at the path
  relocation_rewrites        the references rewritten
  minimap_entries            maps_minimap.tsv's entries to add (one <folder>\\mapX_Y.blp line of Ascension's md5translate.trs under a folder of
                             the 27 maps, which ours lacks)
  minimap_sections           the folders with at least one
  archives_opened_today      the archives our client opens (offline/common.py chain_order: Client.cpp OpenArchives, PatchFiles.cpp)
  archives_opened_with_port  that plus the five Manastorm archives
  archives_on_disk_today     every .MPQ file under Data (the client opens all but backup-enUS and base-enUS)

  The add-on's dependencies on Ascension's interface (ui_dependencies.tsv, one row a name the touch set uses):
  ui_dependencies.total               every name
  ui_dependencies.own                 the add-on's own (defined in Ascension_Manastorm: the port's own add-on carries them)
  ui_dependencies.natives             natives (C_Manastorm, Extensions.dll's, 3.3.5's and retail's)
  ui_dependencies.ascension_interface the rest: names of Ascension's interface (FrameXML, SharedXML, its add-ons and strings), split into
    ui_dependencies.retail_same_name      retail's interface has a function, global, template or string of the same name
    ui_dependencies.retail_system         a retail system does the job (alerts, StaticPopup, minimap, character panel, group finder,
                                          UIParent, map pins, class power bars: manastorm_ui_deps.SYSTEMS)
    ui_dependencies.port_supplies         absent from our client: the port supplies it (its own code or GlobalStrings rows)
    ui_dependencies.not_supplied          used only by a file of a system the port does not carry (manastorm_ui_deps.NOT_PORTED_FILES):
                                          nothing supplies it
  The UI tables (manastorm_ui.py, rows of each): ui_frames (ui_frames.tsv: every region, frame and template call of the add-on's
  XML), ui_buttons, ui_transitions, ui_sounds, ui_api (ui_api.tsv), and ui_natives (ui_natives.tsv) with ui_natives_<kind> per kind
  (function, event, opcode, cvar, native).
  The readers walked in our client: unit_readers (client_unit_readers.tsv: 0x07A6's fields) with unit_readers_unit_record and
  unit_readers_by_entry; range_readers (client_range_readers.tsv); retail_map_readers (maps_retail_readers.tsv);
  account_currency_readers (client_account_currency_readers.tsv: every reader of an item's or a currency's count, and the add-on's), with
  account_currency_readers_seam (the functions that answer 0x07AE's balance or its known marks; of them
  account_currency_readers_known_bits, the readers of the known-currency bits that take the client's marks), account_currency_readers_through (reach the count only
  through a seam) and account_currency_readers_never (count what Bedlam Bullion can never be, or no count).
  Retail's Map and AreaTable at our ids: retail_maps_named (maps_retail.tsv, the 27), retail_maps_colliding (a retail Map row at the
  id), areas_named (own AreaTable rows of assets_dbc_rows.tsv), retail_areas_colliding (a retail AreaTable row at the id, retail_db2.py
  at the pinned build). appended_CurrencyTypes, appended_CurrencyCategory: the currencies' rows our tables gain
  (assets_dbc_collisions.tsv).
  currency_bit_<id>: the known-currency bit each appended CurrencyTypes row takes (assets_currency_bits.tsv). token_family_items:
  Manastorm's items served with the currency-token bag family (assets_token_family_items.tsv). messages, messages_shown,
  messages_never_word3: ManastormMessages rows, and of them those the port's toast shows (word 3 = 0) and never shows (word 3 set:
  messages_client.tsv).
  run_protocol_messages, run_protocol_proposed: the messages of our block the client reads or sends, and of them those whose layout
  (or the fields after Ascension's) is the client's proposal, not adopted yet (run_protocol.tsv). retail_map_readers_guarded: the
  readers of maps_retail_readers.tsv that read through the guard (RetailMapFor / RetailAreaFor).
"""
import argparse
import collections
import csv
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "offline"))
import paths  # noqa: E402

DATA = os.path.join(os.path.dirname(paths.ROOT), "docs", "manastorm", "data")
OUT = os.path.join(DATA, "summary_client.tsv")
ARCHIVES = ("manastorm-tables", "manastorm-maps", "manastorm-models", "manastorm-interface", "manastorm-sounds")


def rows(name):
    with open(os.path.join(DATA, name), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def counts():
    out = collections.OrderedDict()
    col = rows("assets_dbc_collisions.tsv")
    coll = [r for r in col if r["status"].startswith("collision")]
    out["collisions"] = len(coll)
    out["collisions_unresolved"] = sum(1 for r in coll if r["proposed_id"] in ("", "None"))
    out["moved"] = sum(int(r["moved"]) for r in rows("assets_id_ranges.tsv"))
    files = rows("assets_files.tsv")
    own = [r for r in files if r["own"] == "1"]
    out["own_files"] = len(own)
    out["own_bytes"] = sum(int(r["size"] or 0) for r in own)
    size = {r["path"].lower(): int(r["size"] or 0) for r in files}
    reloc = rows("assets_relocation.tsv")
    nf, nb = collections.Counter(), collections.Counter()
    for r in own:
        m = re.match(r"Data/Atherion/([\w-]+)\.MPQ, at the same path", r["goes_to"])
        if m:
            nf[m.group(1)] += 1
            nb[m.group(1)] += int(r["size"] or 0)
    for e in reloc:
        a = os.path.splitext(os.path.basename(e["archive"]))[0]
        nf[a] += 1
        nb[a] += size.get(e["source_path"].lower(), 0)
    enc = os.path.join(DATA, "encounters_table.tsv")
    if os.path.exists(enc):
        import manastorm_encounters as me
        import manastorm_chain as mc
        coa = mc.dbc("coa", "DungeonEncounter")
        ids = [int(r["id"]) for r in rows("encounters_table.tsv")]
        nf["manastorm-tables"] += 1
        nb["manastorm-tables"] += len(me.build(coa, ids))
    for a in ARCHIVES:
        out["archive_%s_files" % a] = nf[a]
        out["archive_%s_bytes" % a] = nb[a]
    out["archives_files"] = sum(nf[a] for a in ARCHIVES)
    out["archives_bytes"] = sum(nb[a] for a in ARCHIVES)
    out["relocation_files"] = len(reloc)
    out["relocated"] = sum(1 for e in reloc if e["reason"].startswith("relocated"))
    out["relocation_rewrites"] = sum(int(e["rewrites"] or 0) for e in reloc)
    mm = rows("maps_minimap.tsv")
    out["minimap_entries"] = sum(int(r["entries_to_add"]) for r in mm)
    out["minimap_sections"] = sum(1 for r in mm if int(r["entries_to_add"]))
    import manastorm_ui_deps as uideps
    systems = {w for _, w in uideps.SYSTEMS}
    deps = rows("ui_dependencies.tsv")
    cat = collections.Counter()
    for r in deps:
        s = r["stand_in"]
        if s.startswith("the port's own add-on"):
            k = "own"
        elif r["kind"] == "native":
            k = "natives"
        elif s.startswith(("retail's own", "retail's native")):
            k = "same_in_retail"
        elif s in systems:
            k = "retail_system"
        elif s.startswith("not supplied"):
            k = "not_supplied"
        elif "the port supplies it" in s or "the port's own string" in s:
            k = "port_supplies"
        else:
            raise SystemExit("ui_dependencies.tsv: %s's stand_in is in no category: %s" % (r["name"], s))
        cat[k] += 1
    out["ui_dependencies.total"] = len(deps)
    out["ui_dependencies.own"] = cat["own"]
    out["ui_dependencies.natives"] = cat["natives"]
    out["ui_dependencies.ascension_interface"] = len(deps) - cat["own"] - cat["natives"]
    for k, key in (("same_in_retail", "retail_same_name"), ("retail_system", "retail_system"), ("port_supplies", "port_supplies"),
                   ("not_supplied", "not_supplied")):
        out["ui_dependencies." + key] = cat[k]
    for key, name in (("ui_frames", "ui_frames.tsv"), ("ui_buttons", "ui_buttons.tsv"), ("ui_transitions", "ui_transitions.tsv"),
                      ("ui_sounds", "ui_sounds.tsv"), ("ui_api", "ui_api.tsv")):
        out[key] = len(rows(name))
    nat = rows("ui_natives.tsv")
    out["ui_natives"] = len(nat)
    for kind in sorted({r["kind"] for r in nat}):
        out["ui_natives_" + kind] = sum(1 for r in nat if r["kind"] == kind)
    unit = rows("client_unit_readers.tsv")
    out["unit_readers"] = len(unit)
    out["unit_readers_unit_record"] = sum(1 for r in unit if "unit's record" in r["store_must_reach"])
    out["unit_readers_by_entry"] = sum(1 for r in unit if r["store_must_reach"].startswith("yes"))
    out["range_readers"] = len(rows("client_range_readers.tsv"))
    acr = rows("client_account_currency_readers.tsv")
    out["account_currency_readers"] = len(acr)
    out["account_currency_readers_seam"] = sum(1 for r in acr if r["verdict"].startswith("yes"))
    out["account_currency_readers_known_bits"] = sum(1 for r in acr if r["verdict"] == "yes, here: known bits")
    out["account_currency_readers_through"] = sum(1 for r in acr if r["verdict"].startswith("through"))
    out["account_currency_readers_never"] = sum(1 for r in acr if r["verdict"].startswith("no"))
    out["retail_map_readers"] = len(rows("maps_retail_readers.tsv"))
    maps = rows("maps_retail.tsv")
    out["retail_maps_named"] = len(maps)
    out["retail_maps_colliding"] = sum(1 for r in maps if r["retail_row"] != "none")
    import retail_db2
    areas = [int(r["id"]) for r in rows("assets_dbc_rows.tsv") if r["table"] == "AreaTable" and r["own"] == "1"]
    retail_areas = set(retail_db2.Tables()["AreaTable"].rows.keys())
    out["areas_named"] = len(areas)
    out["retail_areas_colliding"] = sum(1 for a in areas if a in retail_areas)
    msg = rows("messages_client.tsv")
    out["messages"] = len(msg)
    out["messages_shown"] = sum(1 for r in msg if r["shown"].startswith("yes"))
    out["messages_never_word3"] = sum(1 for r in msg if r["shown"].startswith("never"))
    for r in rows("assets_currency_bits.tsv"):
        out["currency_bit_%s" % r["currency"]] = r["our_bit"]
    out["token_family_items"] = len(rows("assets_token_family_items.tsv"))
    proto = rows("run_protocol.tsv")
    out["run_protocol_messages"] = len(proto)
    out["run_protocol_proposed"] = sum(1 for r in proto if "PROPOSED" in r["status"])
    out["retail_map_readers_guarded"] = len({r["reader"] for r in rows("maps_retail_readers.tsv") if "through the guard" in r["table"]} - {"RetailAreaFor"})
    col = rows("assets_dbc_collisions.tsv")
    for table in ("CurrencyTypes", "CurrencyCategory"):
        out["appended_" + table] = sum(1 for r in col if r["table"] == table and r["status"].startswith(("absent", "collision")))
    import common
    opened = len(common.chain_order())
    out["archives_opened_today"] = opened
    out["archives_opened_with_port"] = opened + len(ARCHIVES)
    out["archives_on_disk_today"] = len({p.lower() for p in glob.glob(os.path.join(common.DATA, "**", "*.MPQ"), recursive=True)})
    return out


def render(c):
    return "key\tvalue\n" + "".join("%s\t%s\n" % kv for kv in c.items())


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    text = render(counts())
    if not a.check:
        open(OUT, "w", encoding="utf-8", newline="\n").write(text)
        print(text.strip().replace("\n", "; "))
        return 0
    have = open(OUT, encoding="utf-8", newline="").read().replace("\r\n", "\n") if os.path.exists(OUT) else ""
    if have != text:
        old = dict(l.split("\t", 1) for l in have.strip().split("\n")[1:] if "\t" in l)
        new = dict(l.split("\t", 1) for l in text.strip().split("\n")[1:])
        for k in sorted(set(old) | set(new)):
            if old.get(k) != new.get(k):
                print("FAULT summary_client.tsv %s: committed %s, the tables now %s" % (k, old.get(k), new.get(k)))
        return 1
    print("the committed summary_client.tsv equals the tables")
    return 0


if __name__ == "__main__":
    sys.exit(main())
