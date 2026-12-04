"""Where a Manastorm file whose path our client already uses for another file goes (main's decision, MANASTORM_PROGRESS.md "S1/S2 review",
2026-11-07 20:31), and the check that proves the plan.

Each conflict is traced to its roots (the seeds whose rows name it, through every file that names it):
  - reached only through maps' terrain, placements or minimaps: Ascension's remaster of its whole world on a stock map (every enabled floor
    is a stock 3.3.5 map, section 1b): "ours kept";
  - reached through Manastorm's own spell visuals, creature displays, items or objects (alone, or as well as a map): Ascension's bytes ship
    under a Manastorm path of the same length -- the first path part replaced by a fixed token of equal length -- and every reference to it in
    Manastorm's own files is rewritten in place (M2 texture names, WMO MOTX / MODN / MOSB; the DBC strings of our appended rows, S5). A file
    whose dependencies hold a moved file is cloned the same way, from Manastorm's own roots down, never from a map. Equal lengths: no offset
    moves. A moved M2 takes its skins and .anim files with it (the client derives their names from the model's), a moved WMO root its groups,
    a moved creature model the texture variations its display names beside it;
  - an interface file: moved the same way only if the Ascension_Manastorm add-on or its FrameXML overlay (ManastormUtil.lua, UIParent.lua)
    names it itself, or the add-on draws it through an atlas; the rest (Fonts.xml-wide art, fonts) stay ours -- S7's rule: unless the layout
    check shows a Manastorm frame needs Ascension's.
A file under a folder the client builds from a name (Item\\ObjectComponents, Item\\TextureComponents, Textures\\BakedNpcTextures) cannot move
by its path: listed for main.

The check (`check`): every new path collides with no path of any archive (ours, the official CoA client, the repack) and no token is an
existing top folder; every rewritten reference, read back from the planned bytes by the same readers the walk uses, names a planned file whose
SHA-256 is the one intended, and no reference to a moved file is left unrewritten.
"""
import collections
import hashlib
import os
import re
import struct

import manastorm_chain as mc
import manastorm_formats as fmt

BSL = "\\"
OWN_ROOTS = {"creature", "display", "spell", "spellvisual", "item", "itemdisplay", "gameobject", "godisplay", "sound", "music", "achievement",
             "encounter"}
UI_ROOTS = {"file", "icon", "message", "lfg"}
FIXED_FOLDERS = ("item\\objectcomponents\\", "item\\texturecomponents\\", "textures\\bakednpctextures\\")
# The art the Ascension pieces of the built-in add-on name and our client has not got (manastorm_assets.pieces_files: S7's rule for
# Ascension's FrameXML-wide art, "added if S7's layout check shows a Manastorm frame needs it", shown by agent 4's forced run of
# 2026-11-08). Only absent files: where ours has a file at the path, ours is kept (relocating Ascension's copy would need the pieces
# rewritten, which they are not).
PIECES = set()
OVERLAY = ("interface\\addons\\ascension_manastorm\\", "interface\\framexml\\util\\manastormutil.lua", "interface\\framexml\\uiparent.lua")
CODE = (".lua", ".xml", ".toc")
DERIVED = re.compile(r"^(skin profile|sequence|group) ")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def client_built(key, e):
    """A file a table row names by a bare name, under a folder the client builds itself (an item display's model and textures, a baked NPC
    texture): its folder cannot change. The same folder's files named by a full path inside another file (a model's texture) can."""
    return key.startswith(FIXED_FOLDERS) and any(own for _, own in e["direct"])


def roots(walk):
    """lower path -> the root tags it is reached from: an own seed's kind, or map:<id> (any map, ours or Manastorm's)."""
    memo, busy = {}, set()

    def of(key):
        if key in memo:
            return memo[key]
        if key in busy:
            return set()
        busy.add(key)
        e = walk.files.get(key)
        out = set()
        if e:
            for tag, own in e["direct"]:
                if own or tag.startswith("map:"):
                    out.add(tag)
            for p in e["parents"]:
                out |= of(p)
        busy.discard(key)
        memo[key] = out
        return out
    for k in walk.files:
        of(k)
    return memo


def kinds(tags):
    own = {t for t in tags if t in OWN_ROOTS}
    maps = {t for t in tags if t.startswith("map:")}
    ui = {t for t in tags if t in UI_ROOTS}
    return own, maps, ui


NEW_VALUE = {}     # a client-built row value -> its new value of the same length (set by plan())
ROW_STATUS = {}    # (table, id) -> the collision status of a Manastorm row (manastorm_assets.collisions): absent / collision rows are ours to name
OWN_MAPS = set()   # Ascension's own maps (no row in our Map table): 821, 908, 1760-1806 (set by plan())


def own_map_tags(maps):
    return {m for m in maps if int(m[4:]) in OWN_MAPS}


def addon_named(walk, ui_atlas_files):
    """Interface files the add-on or its overlay names itself (a direct parent), or draws through an atlas (ui_frames.tsv)."""
    out = set(k.lower() for k in ui_atlas_files)
    for k, e in walk.files.items():
        if e and any(p.startswith(OVERLAY) or p in OVERLAY for p in e["parents"]):
            out.add(k)
    return out


def tokens_for(components, taken_tops, forced=None):
    """A token per first path part, of its length: 'MS' + the part from its third letter, lower case; unique, never an existing top folder."""
    out, used = {}, set()
    for c in sorted(components):
        t = (forced or {}).get(c) or ("MS" + c[2:].lower() if len(c) > 2 else None)
        if t is None or len(t) != len(c):
            raise ValueError("no token of length %d for %r" % (len(c), c))
        out[c] = t
        used.add(t.lower())
    return out


def new_path(path, toks):
    first, rest = path.split(BSL, 1)
    return toks[first.lower()] + BSL + rest


def plan(walk, enabled_physical, ui_atlas_files, forced_tokens=None, forced_rename=None, row_status=None):
    """Dispositions for the conflicts, the files of Ascension's own maps, the files placed under Manastorm paths, and the renamed files of
    folders the client builds from a row's name (main's decisions of 21:25)."""
    ROW_STATUS.clear()
    ROW_STATUS.update(row_status or {})
    OWN_MAPS.clear()
    coa_maps = mc.dbc("coa", "Map")
    OWN_MAPS.update(i for i in coa_maps.ids() if i not in walk.our_maps)
    R = roots(walk)
    named = addon_named(walk, ui_atlas_files)
    NEW_VALUE.clear()
    values = set()
    for k, e in walk.files.items():
        if e and e["own"] and k.startswith(FIXED_FOLDERS):
            values.update(r[3] for r in e.get("rows", []))
    by_new = collections.defaultdict(set)
    for v in values:
        by_new[("MS" + v[2:]).lower()].add(v)
    for v in values:
        NEW_VALUE[v] = "MS" + v[2:] if len({x.lower() for x in by_new[("MS" + v[2:]).lower()]}) == 1 else v[0] + "MS" + v[3:]
    disp, moved_reason = {}, {}
    fixed = []
    maps_only = set()
    renamed = {}
    for k, e in walk.files.items():
        if not e or not e["own"]:
            continue
        if k.startswith("character\\") or k.endswith(CODE):
            continue   # race models: ours kept (our client draws bodies as retail bodies); interface code: ported, never shipped as is
        own, maps, ui = kinds(R.get(k, set()))
        used_maps = {m for m in maps if int(m[4:]) in enabled_physical}
        conflict = e.get("ours", "").startswith("DIFFERENT") and e.get("difference", "").startswith("CONFLICT")
        if conflict:
            if own_map_tags(maps) and not own:
                own = {"map"}   # reached through Ascension's own map: it comes whole, Ascension's bytes kept (moved or rewritten in place)
            if own:
                if client_built(k, e):
                    r = rename_for(walk, k, e, forced_rename)
                    if r is None:
                        disp[k] = "ours kept: Ascension's remaster of a stock item (the row that names it is ours)"
                    else:
                        renamed[k] = r
                        moved_reason[k] = "renamed in its client-built folder: %s" % r["why"]
                else:
                    moved_reason[k] = "relocated (own roots: %s)" % ",".join(sorted(own))
            elif ui:
                if k in named:
                    moved_reason[k] = "relocated (named by the add-on or its overlay)"
                else:
                    disp[k] = ("ours kept (interface-wide; S7 rule: kept unless S7's layout check shows a Manastorm frame needs Ascension's)")
            elif maps:
                disp[k] = "ours kept: Ascension's world art on a stock map; Manastorm floors are our stock maps"
            else:
                disp[k] = "CONFLICT (no root found: a walk fault)"
        elif e.get("ours") == "absent" and maps and not own and own_map_tags(maps) and (not ui or k.startswith("interface\\worldmap\\")):
            maps_only.add(k)   # a file Ascension's own maps use: packed whole with them in manastorm-maps (main, 21:25)
        elif e.get("ours") == "absent" and maps and not own and not ui and not used_maps:
            disp[k] = "deferred: on stock maps no enabled floor uses (%s); packed when a segment there is enabled" % ",".join(sorted(maps)[:6])
        elif e.get("ours") == "absent" and ui and not own:
            direct = {t for t, o in e["direct"] if o}
            if k.startswith("interface\\worldmap\\") and maps and not used_maps:
                disp[k] = "deferred: world map art of stock maps no enabled floor uses (%s)" % ",".join(sorted(maps)[:6])
            elif not (k in named or k in PIECES or direct & {"icon", "message", "lfg"} or re.search(r"manastorm|millificent", k)):
                disp[k] = ("not packed: Ascension's FrameXML-wide interface art, reached through FrameXML files that name Manastorm, not through "
                           "the add-on or its overlay (S7 rule: added if S7's layout check shows a Manastorm frame needs it)")
    # the clone closure: from own roots (and moved interface files) down to every moved file
    memo = {}

    def needs(k, depth=0):
        if k in memo:
            return memo[k]
        if depth > 60:
            return False
        memo[k] = False
        e = walk.files.get(k)
        if not e:
            return False
        hit = k in moved_reason
        for d in e["deps"]:
            dk = d.lower()
            if walk.files.get(dk) and needs(dk, depth + 1):
                hit = True
        memo[k] = hit
        return hit
    clones = {}
    for k, e in walk.files.items():
        if not e or not e["own"] or k in moved_reason or k.endswith(CODE) or k.startswith("character\\"):
            continue
        own, maps, ui = kinds(R.get(k, set()))
        if (own or k in named or own_map_tags(maps)) and needs(k):
            if client_built(k, e):
                r = rename_for(walk, k, e, forced_rename)
                if r is None:
                    disp[k] = "ours kept: Ascension's remaster of a stock item (the row that names it is ours)"
                    continue
                renamed[k] = r
                clones[k] = "renamed clone in its client-built folder (names a moved file): %s" % r["why"]
                continue
            derived_moving = any(DERIVED.match(why) and dep.lower() in moved_reason for dep, why, _ in e.get("depwhy", []))
            if not own and not k in named and walk.files[k].get("ours") == "absent" and not derived_moving:
                clones[k] = "rewritten in place (a file of Ascension's own map %s that names a moved file)" % ",".join(sorted(own_map_tags(maps))[:4])
            else:
                clones[k] = "cloned (names a moved file; own roots: %s)" % ",".join(sorted(own) or sorted(own_map_tags(maps))[:4] or ["interface"])
    rows_renamed = {r["key"]: (r["old_name"], r["new_name"]) for r in renamed.values()}
    for k, e in walk.files.items():
        if not e or k in renamed:
            continue
        for row in e.get("rows", []):
            key = tuple(row[:3])
            if key in rows_renamed and rows_renamed[key][0].lower() in e["path"].lower().rsplit(BSL, 1)[1]:
                old, new = rows_renamed[key]
                renamed[k] = {"key": key, "row": "%s %d col %d" % key, "old_name": old, "new_name": new,
                              "new": rename_path(e["path"], old, new), "why": "named by the same row as a renamed file, %s %d col %d" % key}
                clones[k] = "renamed with its row (%s %d col %d '%s' -> '%s'): the client builds this file's name from the same value" % (key + (old, new))
                break
    moving = dict(moved_reason)
    moving.update(clones)
    # what moves with a moved file: skins, .anims and WMO groups by name; a creature model's texture variations
    for k in list(moving):
        e = walk.files[k]
        if moving[k].startswith("rewritten in place"):
            continue   # it keeps its path, so the names derived from it stay too
        for dep, why, _ in e.get("depwhy", []):
            dk = dep.lower()
            if DERIVED.match(why) and walk.files.get(dk) and dk not in moving:
                moving[dk] = "moved with %s (its name is derived from it)" % e["path"]
        for t in walk.siblings.get(k, []):
            if walk.files.get(t) and t not in moving:
                moving[t] = "moved with %s (a texture variation its display names beside it)" % e["path"]
    # moved with a renamed file: its skins and .anims take the new name too
    for k in list(moving):
        if k in renamed:
            e = walk.files[k]
            for dep, why, _ in e.get("depwhy", []):
                dk = dep.lower()
                if DERIVED.match(why) and walk.files.get(dk):
                    renamed[dk] = {"new": rename_path(walk.files[dk]["path"], renamed[k]["old_name"], renamed[k]["new_name"]),
                                   "why": "with %s" % e["path"], "row": renamed[k]["row"], "key": renamed[k]["key"],
                                   "old_name": renamed[k]["old_name"], "new_name": renamed[k]["new_name"], "derived": True}
                    moving[dk] = "renamed with %s" % e["path"]
    comps = {walk.files[k]["path"].split(BSL, 1)[0].lower() for k in moving if k not in renamed}
    taken_tops = set()
    for name in ("ours", "coa", "repack"):
        for key in mc.chain(name).where():
            taken_tops.add(key.split(BSL, 1)[0])
    toks = tokens_for(comps, taken_tops, forced_tokens)
    entries = {}
    for k, why in moving.items():
        e = walk.files[k]
        if k in renamed:
            new = renamed[k]["new"]
        elif why.startswith("rewritten in place"):
            new = e["path"]   # a file of Ascension's own map, absent from ours: rewritten in place under its own path
        else:
            new = new_path(e["path"], toks)
        entries[k] = {"source": e["path"], "new": new, "reason": why, "roots": ",".join(sorted(R.get(k, set())))[:200],
                      "in_place": new == e["path"], "row": renamed.get(k, {}).get("row")}
    for k in moving:
        if k in walk.files and walk.files[k]:
            own, maps, ui = kinds(R.get(k, set()))
            if not own and not ui and maps and own_map_tags(maps) == maps:
                maps_only.add(k)   # moved, but used only by Ascension's own maps: in manastorm-maps with them
            if k in moved_reason:
                disp[k] = "relocated: Ascension's bytes under %s" % entries[k]["new"]
            elif entries[k]["in_place"]:
                disp[k] = ("rewritten in place at its own path, in Data/Atherion/manastorm-maps.MPQ: its references to moved files point at "
                           "their new paths")
            elif k in renamed and walk.files[k].get("ours") == "absent" and all(
                    tuple(r[:3]) in {x["key"] for x in renamed.values()} for r in walk.files[k].get("rows", [])):
                disp[k] = "replaced by its renamed copy %s (every row naming it is renamed)" % entries[k]["new"]
            elif k in clones and not maps and walk.files[k].get("ours") == "absent":
                disp[k] = "replaced by its clone %s (reached only from Manastorm's own roots)" % entries[k]["new"]
    # the rows S5 rewrites: each renamed row's string column takes the new value
    row_rewrites = {}
    for k, r in renamed.items():
        if k in entries:
            row_rewrites[r["key"]] = (r["old_name"], r["new_name"])
    return {"entries": entries, "tokens": toks, "taken_tops": taken_tops, "disp": disp, "fixed": fixed, "roots": R, "named": named,
            "maps_only": maps_only, "renamed": renamed, "row_rewrites": row_rewrites}


def client_builds(source, row_value_now, old_value):
    """The path our client builds for a client-built file from what its row holds now: the file's folder and name with the row's original
    value replaced by what the row holds (the suffixes -- race and sex, _U / _M / _F, .skin numbers -- are the client's own)."""
    return rename_path(source, old_value, row_value_now)


def rename_path(path, old, new):
    """The file's name with the row's value replaced by the new one (same length), its folder kept."""
    folder, base = path.rsplit(BSL, 1)
    i = base.lower().find(old.lower())
    return folder + BSL + base[:i] + new + base[i + len(old):]


def rename_for(walk, k, e, forced=None):
    """A client-built file named by a Manastorm row of our own (appended or collision-moved): its new name, 'MS' over the row value's first
    two letters (same length). None where every row naming it is one of our stock rows (main: ours kept)."""
    for table, rid, col, value in e.get("rows", []):
        st = ROW_STATUS.get((table, rid), "")
        if not (st.startswith("absent") or st.startswith("collision")):
            continue   # ours has this row as it is (same, or kept ours): our row names our file -- Ascension's remaster of a stock item
        if value.lower() not in e["path"].lower().rsplit(BSL, 1)[1]:
            continue
        new_value = (forced or {}).get(value) or NEW_VALUE.get(value) or ("MS" + value[2:])
        return {"row": "%s %d col %d" % (table, rid, col), "key": (table, rid, col), "old_name": value, "new_name": new_value,
                "new": rename_path(e["path"], value, new_value), "why": "%s %d col %d '%s' -> '%s'" % (table, rid, col, value, new_value)}
    return None


# --- rewriting -----------------------------------------------------------------------------------------------------------------------------

def rewrite_spans(path, data, moved_new):
    """(offset, old bytes, new bytes) for each reference in this file to a moved file: M2 texture names, WMO MOTX / MODN / MOSB strings, ADT
    MTEX / MMDX / MWMO strings. moved_new: lower path -> (new path, ("token", token) or ("rename", old value, new value))."""
    low = path.lower()
    spans = []

    def consider(off, s):
        key = fmt.model_path(s).lower() if s.lower().endswith((".mdx", ".mdl")) else fmt.normpath_like(s).lower()
        hit = moved_new.get(key)
        if hit:
            new, how = hit
            if how[0] == "token":
                first = s.split(BSL, 1)[0].split("/", 1)[0]
                if len(how[1]) != len(first):
                    raise ValueError("token length differs for %s" % s)
                spans.append((off, s[:len(first)].encode("latin-1"), how[1].encode("latin-1")))
            else:
                cut = max(s.rfind(BSL), s.rfind("/")) + 1
                i = s.lower().find(how[1].lower(), cut)
                if i < 0 or len(how[1]) != len(how[2]):
                    raise ValueError("rename does not fit %s" % s)
                spans.append((off + i, s[i:i + len(how[1])].encode("latin-1"), how[2].encode("latin-1")))
    if low.endswith(".m2") and data[:4] == b"MD20":
        ntex, otex = struct.unpack_from("<II", data, 0x50)
        for i in range(ntex):
            ttype, tflags, nlen, nofs = struct.unpack_from("<IIII", data, otex + i * 16)
            if ttype == 0 and nlen > 1:
                consider(nofs, data[nofs:nofs + nlen].split(b"\0")[0].decode("latin-1"))
    elif low.endswith((".wmo", ".adt")) and not re.search(r"_\d{3}\.wmo$", low):
        i = 0
        while i + 8 <= len(data):
            tag = data[i:i + 4][::-1].decode("latin-1")
            size = struct.unpack_from("<I", data, i + 4)[0]
            if tag in ("MOTX", "MODN", "MOSB", "MTEX", "MMDX", "MWMO"):
                body_at = i + 8
                j = 0
                while j < size:
                    end = data.index(b"\0", body_at + j)
                    if end > body_at + j:
                        consider(body_at + j, data[body_at + j:end].decode("latin-1"))
                    j = end - body_at + 1
            i += 8 + size
    return spans


def apply(data, spans, skip=0):
    b = bytearray(data)
    for n, (off, old, new) in enumerate(spans):
        if n < skip:
            continue
        assert bytes(b[off:off + len(old)]).lower() == old.lower(), "span mismatch"
        b[off:off + len(new)] = new
    return bytes(b)


def build(walk, p, drop_one_rewrite=False):
    """The planned bytes of every moved file."""
    coa = walk.coa
    moved_new = {}
    for k, v in p["entries"].items():
        if v.get("in_place"):
            continue
        r = p.get("renamed", {}).get(k)
        moved_new[k] = (v["new"], ("rename", r["old_name"], r["new_name"]) if r else ("token", v["new"].split(BSL, 1)[0]))
    out = {}
    dropped = None
    for k, ent in p["entries"].items():
        data = coa.read(ent["source"])
        spans = rewrite_spans(ent["source"], data, moved_new)
        skip = 0
        if drop_one_rewrite and spans and dropped is None:
            skip, dropped = 1, (ent["source"], spans[0])
        planned = apply(data, spans, skip)
        ent["rewrites"] = len(spans) - skip
        ent["source_sha"] = sha(data)
        ent["planned_sha"] = sha(planned)
        out[ent["new"].lower()] = planned
    return out, dropped


def check(walk, p, planned):
    """Faults of the plan: collisions, and references that do not resolve to the intended bytes."""
    faults = []
    moved_old = {k: v["new"].lower() for k, v in p["entries"].items() if not v.get("in_place")}
    news = collections.Counter(v["new"].lower() for v in p["entries"].values())
    for n, c in news.items():
        if c > 1:
            faults.append("two moved files share the new path %s" % n)
    in_place = {v["new"].lower() for v in p["entries"].values() if v.get("in_place")}
    for name in ("ours", "coa", "repack"):
        w = mc.chain(name).where()
        for n in news:
            if n in w and not (n in in_place and name != "ours"):
                faults.append("new path %s exists in the %s chain" % (n, name))
    for k, r in p.get("renamed", {}).items():
        ent = p["entries"].get(k)
        if not ent:
            continue
        # the client builds the file's name from what the row holds after S5's rewrite: that must be the planned new path exactly
        now = p["row_rewrites"].get(r["key"], (r["old_name"], r["old_name"]))[1]
        built = client_builds(ent["source"], now, r["old_name"])
        if len(now) != len(r["old_name"]):
            faults.append("row %s's new value %r is not the length of %r" % (r["row"], now, r["old_name"]))
        if built.lower() != ent["new"].lower():
            faults.append("renamed %s planned at %s, but its row (%s) makes the client build %s%s" % (
                ent["source"], ent["new"], r["row"], built, " -- our own file" if built.lower() == ent["source"].lower() else ""))
        if built.rsplit(BSL, 1)[0].lower() != ent["source"].rsplit(BSL, 1)[0].lower():
            faults.append("renamed %s left its folder (%s)" % (ent["source"], built))
    for comp, tok in p["tokens"].items():
        if tok.lower() in p["taken_tops"]:
            faults.append("token %s (for %s) is an existing top folder of an archive" % (tok, comp))
    intended = {v["new"].lower(): v["planned_sha"] for v in p["entries"].values()}
    for k, ent in p["entries"].items():
        data = planned[ent["new"].lower()]
        low = ent["new"].lower()
        reader = fmt.m2 if low.endswith(".m2") else fmt.wmo_root if (low.endswith(".wmo") and not re.search(r"_\d{3}\.wmo$", low)) else \
            fmt.adt if low.endswith(".adt") else None
        if reader is None:
            if sha(data) != ent["source_sha"] and ent["rewrites"] == 0:
                faults.append("%s: bytes changed with no rewrite" % ent["new"])
            continue
        deps, _ = reader(ent["new"], data)
        for d, why in deps:
            dk = fmt.normpath_like(d).lower()
            if dk in intended:
                if sha(planned[dk]) != intended[dk]:
                    faults.append("%s names %s, whose planned bytes are not the intended %s" % (ent["new"], d, intended[dk][:16]))
            elif dk in moved_old:
                faults.append("%s still names %s (moved to %s): a reference left unrewritten, read as our client's other file" % (ent["new"], d, moved_old[dk]))
    return faults
