#!/usr/bin/env python3
"""P19.N2 (creature identity) + P19.N3 (Health/Mana multipliers): decide every differs row of
refs/parity/P19-creatures.tsv against the Bronzebeard creature cache and write the pending SQL.

Read-only on its inputs. Usage (WSL):
  python3 -I gen_n23.py <db export dir> <classlevelstats.tsv> <dbc dir> <out dir>
"""
import collections
import csv
import difflib
import gzip
import os
import re
import struct
import sys

csv.field_size_limit(1 << 30)
DB, CLS, DBC, OUT = sys.argv[1:5]
os.makedirs(OUT, exist_ok=True)
CACHE = "/mnt/e/Bronzebeard/refs-data/hertigservices__ascension-data/cachedata/by-mode/warcraft-reborn/creaturecache.tsv.gz"
CACHE_SHORT = "ascension-data/cachedata/by-mode/warcraft-reborn/creaturecache.tsv.gz"
TSV = "/mnt/e/Bronzebeard/repo/refs/parity/P19-creatures.tsv"
N2_FIELDS = ("name", "subname", "IconName", "type", "family", "rank", "KillCredit1", "KillCredit2", "models")
N3_FIELDS = ("HealthModifier", "ManaModifier")
# CoA creature scaling at its configured values (modules coa.conf:107-110); the largest health factor any context applies
MAX_SCALE = 5.0


def rdb(name, key=None):
    with open(os.path.join(DB, name + ".tsv"), encoding="utf-8", errors="replace", newline="") as fh:
        hdr = fh.readline().rstrip("\n").split("\t")
        rows = [dict(zip(hdr, p)) for p in (ln.rstrip("\n").split("\t") for ln in fh) if len(p) == len(hdr)]
    return {r[key]: r for r in rows} if key else rows


def wdbc_ids(name):
    b = open(os.path.join(DBC, name), "rb").read()
    magic, nrec, nf, rs, ss = struct.unpack_from("<4s4I", b, 0)
    assert magic == b"WDBC", name
    return {struct.unpack_from("<I", b, 20 + i * rs)[0] for i in range(nrec)}


ct = rdb("creature_template", "entry")
ctm = collections.defaultdict(list)
for r in rdb("creature_template_model"):
    ctm[r["CreatureID"]].append(r)
qt = rdb("quest_template", "ID")
spawned = collections.Counter(r["id"] for r in rdb("creature"))
sai_kc = collections.defaultdict(set)  # entry credited by SMART_ACTION_CALL_KILLEDMONSTER (33)
for r in rdb("smart_scripts"):
    if r["action_type"] == "33":
        sai_kc[r["action_param1"]].add(r["entryorguid"])
cls = {}
with open(CLS, encoding="utf-8") as fh:
    for r in csv.DictReader(fh, delimiter="\t"):
        cls[(int(r["level"]), int(r["class"]))] = r
DISPLAY = wdbc_ids("CreatureDisplayInfo.dbc")
FAMILY = wdbc_ids("CreatureFamily.dbc") | {0}
CTYPE = wdbc_ids("CreatureType.dbc") | {0}

CC = {}
with gzip.open(CACHE, "rt", encoding="utf-8", errors="replace", newline="") as fh:
    for n, r in enumerate(csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE), start=2):
        r["_row"] = n
        CC[r["entry"]] = r

rows = collections.defaultdict(dict)  # entry -> field -> (tsv line, row)
with open(TSV, encoding="utf-8", newline="") as fh:
    for n, r in enumerate(csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE), start=2):
        if r["kind"] == "differs" and r["scope"] == "ok" and r["field"] in N2_FIELDS + N3_FIELDS:
            rows[r["id"]][r["field"]] = (n, r)


def toks(s):
    return {t for t in re.findall(r"[a-z0-9]+", re.sub(r"'s\b", "", s.lower())) if len(t) > 2}


COA_CLASS_SCRIPT = re.compile(r"barbarian|witch_?doctor|demon_?hunter|witch_?hunter|stormbringer|xoroth|guardian_class|sun_?cleric|"
                              r"arugal|ranger|chronomancer|necromancer|pyromancer|cultist|starcaller|venomancer|reaper|prophet|"
                              r"runemaster|templar|tinker|bloodmage|primalist|felsworn|spiritmage|sanguine", re.I)
# same creature under another name (checked by hand: subname, spawn and role agree)
SAME_CREATURE = {"10182": "stock 3.3.5 renamed the Classic Rexxar 10182 (Champion of the Horde, Desolace) to Rokaro"}


# creatures whose HealthModifier a pending SQL tuned to health observed on live Ascension (unscaled trial targets)
LIVE_HEALTH_TUNED = {e: "rev_20261031_70_coa_trollbane_paragons" for e in ("254168", "254169", "254170", "254171", "254172", "254173", "254176")}
LIVE_HEALTH_TUNED.update({e: "rev_20261102_300_coa_trials_611_614_kill_targets" for e in ("107028", "449327", "610896", "772529", "774803", "918530")})
LIVE_HEALTH_TUNED["255146"] = "rev_20261031_75_coa_yilda_witch_of_the_swamp"
spawn_maps = collections.defaultdict(set)
for r in rdb("creature"):
    spawn_maps[r["id"]].add(r["map"])


def world_compensated(e, ours, cache):
    """ours == cache / (CoA World.Health 1.17 + 0.013 * level) within 1.2 %, for an open-world-only creature."""
    d = ct[e]
    if not ours or not spawn_maps[e] or not spawn_maps[e] <= {"0", "1"}:
        return False
    return any(abs(ours * (1.17 + 0.013 * lv) / cache - 1) < 0.012 for lv in {int(d["minlevel"]), int(d["maxlevel"])})


def cache_models(c):
    return [int(c[f"modelid{i}"]) for i in range(1, 5) if c[f"modelid{i}"] not in ("", "0")]


def qreq(entry):
    return [q for q, d in qt.items() if entry in (d["RequiredNpcOrGo1"], d["RequiredNpcOrGo2"], d["RequiredNpcOrGo3"], d["RequiredNpcOrGo4"])]


# ---------------------------------------------------------------- decide
plan = []  # dict(entry, field, old, new, status, reason, tsv_line, cache_row)
reuse = {}
for e, fs in rows.items():
    d, c = ct[e], CC[e]
    # ID reuse: the live name shares no word with ours and our entry is spawned or scripted -> a different creature
    if "name" in fs:
        a, b = c["name"], d["name"]
        scripted = d["ScriptName"] != "" or d["AIName"] != ""
        similar = bool(toks(a) & toks(b)) or difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio() >= 0.6
        if not similar and e not in SAME_CREATURE and (spawned[e] or scripted):
            reuse[e] = f"ID reuse: live {e} is '{a}', ours is '{b}' ({spawned[e]} spawns, script '{d['ScriptName'] or d['AIName']}')"
    if COA_CLASS_SCRIPT.search(d["ScriptName"]):
        reuse[e] = f"CoA-only: a summon of a CoA class (script {d['ScriptName']}), N/A-BB (D-009: 9 classes)"

final_kc = {e: [ct[e]["KillCredit1"], ct[e]["KillCredit2"]] for e in ct}
for e, fs in sorted(rows.items(), key=lambda x: int(x[0])):
    d, c = ct[e], CC[e]
    for f, (line, r) in sorted(fs.items()):
        p = dict(entry=e, name=c["name"], field=f, old=r["db_value"], new=r["cache_value"], tsv_line=line, cache_row=c["_row"])
        if e in reuse:
            if reuse[e].startswith("CoA-only"):
                p.update(status="out_of_scope", reason=reuse[e])
            else:
                p.update(status="open", reason=reuse[e] + "; the live creature needs its own template (N5)")
        elif f in ("name", "subname", "IconName"):
            p.update(new=c[f], status="fix", reason="cache identity")
        elif f == "type":
            ok = int(c["type"]) in CTYPE
            p.update(new=c["type"], status="fix" if ok else "open", reason="cache identity" if ok else "type not in CreatureType.dbc")
        elif f == "family":
            ok = int(c["family"]) in FAMILY
            p.update(new=c["family"], status="fix" if ok else "open", reason="cache identity" if ok else "family not in CreatureFamily.dbc")
        elif f == "rank":
            p.update(new=c["rank"], status="fix", reason="cache identity")
        elif f == "models":
            cm = cache_models(c)
            miss = [m for m in cm if m not in DISPLAY]
            p.update(new=",".join(map(str, cm)), status="open" if miss or not cm else "fix",
                     reason=f"display {miss} not in CreatureDisplayInfo.dbc" if miss else "no cache model" if not cm else "cache models")
        elif f.startswith("KillCredit"):
            # AC credits the entry itself and then every KillCredit (Player::KilledMonster, PlayerQuest.cpp:2204-2214), so a
            # credit equal to the entry, or KC1 == KC2, counts one kill twice. Live sent such pairs; the same single credit
            # here is the unique, non-self list. A target without a template is zeroed by the core at load (ObjectMgr.cpp:1261-1266).
            i = int(f[-1]) - 1
            y = c[f]
            want, missing = [], []
            for v in (c["KillCredit1"], c["KillCredit2"]):
                if v in ("0", e) or v in want:
                    continue
                (want if v in ct else missing).append(v)
            want += ["0"] * (2 - len(want))
            new = want[i]
            if y != "0" and y != e and y in missing:
                p.update(new=y, status="open", reason=f"credit target {y} has no creature_template (the core would log it and zero it); N5")
            elif new == d[f]:
                p.update(new=new, status="equivalent",
                         reason=f"live sends {c['KillCredit1']}/{c['KillCredit2']}; without the self/duplicate credit that is ours "
                                f"({d['KillCredit1']}/{d['KillCredit2']}), which AC would otherwise count twice")
            else:
                note = "" if new == y else f" (live {c['KillCredit1']}/{c['KillCredit2']} without the self/duplicate credit)"
                p.update(new=new, status="fix", reason="cache kill credit" + note)
                final_kc[e][i] = new
        elif f in N3_FIELDS:
            v = float(c[f])
            p.update(new=c[f])
            if f == "HealthModifier":
                lo = cls.get((max(1, int(d["minlevel"])), int(d["unit_class"] or 1)))
                hi = cls.get((min(100, int(d["maxlevel"])), int(d["unit_class"] or 1)))
                ex = str(min(2, int(d["exp"])))
                if lo is None or hi is None:
                    p.update(status="fix", reason="cache multiplier (no class/level row to bound)")
                elif v <= 0:
                    p.update(status="open", reason=f"cache {c[f]} would give the creature 0 health (a sentinel, not a multiplier): ours kept")
                elif e in LIVE_HEALTH_TUNED:
                    how = ("= cache / the open-world health scaling at its level" if world_compensated(e, float(d[f]), v)
                           else "set to the health seen on Ascension footage")
                    p.update(status="kept", reason=f"ours {d[f]} {how} ({LIVE_HEALTH_TUNED[e]}): on Ascension these trial "
                             "targets are not raised by open-world scaling (Zazera took 13480 damage = cache 9.0 unscaled; "
                             "Yahola 68290 observed vs 41299 from the cache 9.0 here), asserted by trollbane-paragons-spawned / "
                             "trials-611-614-kill-targets-spawned. The raw cache value would miss the live health: ours kept")
                elif int(hi["basehp" + ex]) * v * MAX_SCALE >= 2 ** 32:
                    p.update(status="open", reason="health would overflow uint32 with scaling")
                else:
                    p.update(status="fix", reason="cache multiplier")
            else:
                p.update(status="fix", reason="cache multiplier")
        plan.append(p)

# kill credit removals: a credit ours gives that live did not; keep it when an in-scope quest would lose its only source
for p in plan:
    if not p["field"].startswith("KillCredit") or p["status"] != "fix" or p["old"] == "0":
        continue
    x = p["old"]
    if x in final_kc[p["entry"]] or x == p["entry"]:
        continue  # still credited by the other slot, or a self credit
    qs = qreq(x)
    # the target itself spawned or credited by SmartAI = the quest has its own source; otherwise our KillCredit is the route
    src = ([x] if spawned[x] else []) + sorted(sai_kc.get(x, ()))
    if qs and not src:
        p.update(status="kept", reason=f"ours credits {x} for quest(s) {','.join(qs)}, whose target is neither spawned nor credited "
                 "by SmartAI; live's route is unknown (no spell in Spell.dbc credits it), so removing it could break the quest: ours kept")
        final_kc[p["entry"]][int(p["field"][-1]) - 1] = x
    else:
        p["reason"] += f"; old credit {x}: quests {qs or 'none'}, remaining sources {src[:5] or 'none'}"

# quests whose credit target gains a source
kc_quests = collections.defaultdict(list)
for p in plan:
    if p["field"].startswith("KillCredit") and p["status"] == "fix" and p["new"] != "0":
        for q in qreq(p["new"]):
            kc_quests[q].append((p["entry"], p["new"]))


# ---------------------------------------------------------------- SQL
def esc(s):
    return s.replace("\\", "\\\\").replace("'", "''")


def rowref(p):
    return f"P19-creatures.tsv:{p['tsv_line']} cache row {p['cache_row']}"


HDR = """-- Bronzebeard P19.{batch}: {what}
-- Source: {src} (what live Bronzebeard clients were sent, SMSG_CREATURE_QUERY_RESPONSE).
-- Fixes refs/parity/P19-creatures.tsv kind=differs, field {fields}: {n} rows (line numbers per statement).
-- In scope only (stage <= 5, Classic, not CoA-only); rows left open are listed in refs/parity/P19-N23-done.tsv.
-- Idempotent: every statement sets the cached value."""


def write(fname, batch, what, fields, stmts):
    with open(os.path.join(OUT, fname), "w", encoding="utf-8", newline="\n") as fh:
        n = sum(len(by[f]) for f in fields)
        fh.write(HDR.format(batch=batch, what=what, src=CACHE_SHORT, fields="/".join(fields), n=n) + "\n")
        for s in stmts:
            fh.write(s + "\n")


fix = [p for p in plan if p["status"] == "fix"]
by = collections.defaultdict(list)
for p in fix:
    by[p["field"]].append(p)

st = []
for f in ("name", "subname", "IconName"):
    for p in by[f]:
        st.append(f"UPDATE `creature_template` SET `{f}` = '{esc(p['new'])}' WHERE `entry` = {p['entry']}; -- {rowref(p)}")
write("rev_20261116_23_bb_p19_n2_01_creature_names.sql", "N2", "creature name, subname and IconName as live sent them",
      ("name", "subname", "IconName"), st)
st = []
for f in ("type", "family"):
    for p in by[f]:
        st.append(f"UPDATE `creature_template` SET `{f}` = {int(p['new'])} WHERE `entry` = {p['entry']}; -- {esc(p['name'])}: {p['old']} -> {p['new']}, {rowref(p)}")
write("rev_20261116_23_bb_p19_n2_02_creature_type_family.sql", "N2", "creature type and family as live sent them", ("type", "family"), st)
st = [f"UPDATE `creature_template` SET `rank` = {int(p['new'])} WHERE `entry` = {p['entry']}; -- {esc(p['name'])}: {p['old']} -> {p['new']}, {rowref(p)}" for p in by["rank"]]
write("rev_20261116_23_bb_p19_n2_03_creature_rank.sql", "N2", "creature rank as live sent it", ("rank",), st)
st = []
for f in ("KillCredit1", "KillCredit2"):
    for p in by[f]:
        st.append(f"UPDATE `creature_template` SET `{f}` = {int(p['new'])} WHERE `entry` = {p['entry']}; -- {esc(p['name'])}: {p['old']} -> {p['new']}, {rowref(p)}")
write("rev_20261116_23_bb_p19_n2_04_creature_kill_credit.sql", "N2",
      "creature KillCredit1/2 as live sent them (only targets that have a template; no in-scope quest loses its last credit source)",
      ("KillCredit1", "KillCredit2"), st)
st = []
for p in by["models"]:
    e = p["entry"]
    old = sorted(ctm.get(e, []), key=lambda r: int(r["Idx"]))
    old_by_disp = {r["CreatureDisplayID"]: r for r in old}
    vals = []
    for i, m in enumerate(int(v) for v in p["new"].split(",")):
        ref = old_by_disp.get(str(m)) or (old[i] if i < len(old) else None)
        scale = ref["DisplayScale"] if ref else "1"
        prob = old_by_disp[str(m)]["Probability"] if str(m) in old_by_disp else "1"
        vals.append(f"({e}, {i}, {m}, {scale}, {prob}, 0)")
    st.append(f"DELETE FROM `creature_template_model` WHERE `CreatureID` = {e}; -- {esc(p['name'])}: {p['old']} -> {p['new']}, {rowref(p)}")
    st.append("INSERT INTO `creature_template_model` (`CreatureID`, `Idx`, `CreatureDisplayID`, `DisplayScale`, `Probability`, `VerifiedBuild`) VALUES "
              + ", ".join(vals) + ";")
write("rev_20261116_23_bb_p19_n2_05_creature_models.sql", "N2",
      "creature display models as live sent them (DisplayScale/Probability kept from the row with the same display, else from the same slot, else 1)",
      ("models",), st)
st = []
for f in N3_FIELDS:
    for p in by[f]:
        st.append(f"UPDATE `creature_template` SET `{f}` = {p['new']} WHERE `entry` = {p['entry']}; -- {esc(p['name'])}: {p['old']}, {rowref(p)}")
write("rev_20261116_23_bb_p19_n3_01_creature_health_mana_modifier.sql", "N3",
      "creature HealthModifier/ManaModifier as live Bronzebeard sent them (owner default P19-N3); replaces the CoA slice of rev_20260919_21 for these creatures",
      N3_FIELDS, st)

with open(os.path.join(OUT, "plan.tsv"), "w", encoding="utf-8", newline="\n") as fh:
    w = csv.writer(fh, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_NONE, escapechar="\\")
    w.writerow(["entry", "name", "field", "old", "new", "status", "reason", "tsv_line", "cache_row"])
    for p in plan:
        w.writerow([p["entry"], p["name"], p["field"], p["old"], p["new"], p["status"], p["reason"], p["tsv_line"], p["cache_row"]])
with open(os.path.join(OUT, "kc_quests.tsv"), "w", encoding="utf-8", newline="\n") as fh:
    fh.write("quest\ttitle\tcredited_by\n")
    for q, v in sorted(kc_quests.items(), key=lambda x: int(x[0])):
        fh.write(f"{q}\t{qt[q]['LogTitle']}\t{';'.join(f'{a}->{b}' for a, b in v)}\n")

cnt = collections.Counter((p["field"], p["status"]) for p in plan)
for k in sorted(cnt):
    print(k, cnt[k])
print("reuse", len(reuse))
for e, v in sorted(reuse.items(), key=lambda x: int(x[0])):
    print(" ", v)
print("kc quests", len(kc_quests))
