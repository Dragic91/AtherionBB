"""Which items a Bronzebeard player can obtain at release stage 5 (Classic gate), from our own DB.

An item is 'ok' when at least one source is on an in-scope map; 'phase' when its only sources are BWL/AQ/Naxx;
'classic' when its only sources are TBC/WotLK; 'na' for N/A-BB maps; 'none' when no DB source was found.
Sources: creature loot/pickpocket/skinning of spawned creatures, GO loot of spawned chests/fishing holes, vendors
(spawned), quest rewards/start/provided items of quests whose starter is spawned, item containers, disenchant/prospect/mill
of reachable items, spells (trainer-taught by a spawned trainer, recipe items, item use spells) that create items,
fishing loot by zone.
"""
import collections

from p19_i1q7_common import map_scope, read_tsv

ORDER = {"ok": 0, "phase": 1, "classic": 2, "na": 3, "none": 4}


def best(a, b):
    return a if ORDER[a] <= ORDER[b] else b


def compute(DB, spells, items, prior=None, gated_quests=None, seeds=None, derived_extra=None):
    """items: entry(str) -> item_template row (full rows). Returns entry -> (scope, why).
    seeds: extra (item, scope, why) sources (P19.I2: shop, vanity, Bloodforged catalogue); derived_extra: extra
    (base item, derived item, why) pairs whose derived item takes the base scope. Both default to none (I1 unchanged).
    prior: the reach of a first pass; a quest that needs an item only obtainable after stage 5 (or in TBC/WotLK) pays
    rewards of that scope (Atiesh needs Naxxramas splinters). gated_quests: quest id -> scope from the audit."""
    prior = prior or {}
    gated_quests = gated_quests or {}
    T = lambda t: read_tsv(f"{DB}/{t}.tsv")  # noqa: E731
    cmaps = collections.defaultdict(set)
    for r in T("creature"):
        cmaps[r["id"]].add(int(r["map"]))
    gmaps = collections.defaultdict(set)
    for r in T("gameobject"):
        gmaps[r["id"]].add(int(r["map"]))

    def scope_of(ms):
        s = "none"
        for m in ms:
            s = best(s, map_scope(m))
        return s

    ct = read_tsv(f"{DB}/creature_template.tsv")
    gt = read_tsv(f"{DB}/gameobject_template.tsv")
    refs = collections.defaultdict(list)
    for r in T("reference_loot_template"):
        refs[r["Entry"]].append(r)

    def expand(rows, seen=None):
        seen = seen or set()
        for r in rows:
            if r["Reference"] not in ("", "0"):
                ref = r["Reference"]
                if ref in seen:
                    continue
                seen.add(ref)
                yield from expand(refs.get(ref, []), seen)
            elif r["Item"] not in ("", "0"):
                yield r["Item"]

    def loot(table):
        d = collections.defaultdict(list)
        for r in T(table):
            d[r["Entry"]].append(r)
        return d

    reach = {}
    why = {}

    def give(item, s, w):
        old = reach.get(item, "none")
        nb = best(old, s)
        if nb != old or item not in reach:
            reach[item] = nb
            why[item] = w
            return True
        return False

    # creatures
    cl, pp, sk = loot("creature_loot_template"), loot("pickpocketing_loot_template"), loot("skinning_loot_template")
    for r in ct:
        s = scope_of(cmaps.get(r["entry"], ()))
        if s == "none":
            continue
        for tbl, col in ((cl, "lootid"), (pp, "pickpocketloot"), (sk, "skinloot")):
            lid = r.get(col, "0")
            if lid not in ("", "0"):
                for it in expand(tbl.get(lid, [])):
                    give(it, s, f"creature {r['entry']} loot")
    # gameobjects: chests (3), fishing holes (25) -> Data1
    gl = loot("gameobject_loot_template")
    for r in gt:
        if r["type"] not in ("3", "25"):
            continue
        s = scope_of(gmaps.get(r["entry"], ()))
        if s == "none":
            continue
        for it in expand(gl.get(r["Data1"], [])):
            give(it, s, f"gameobject {r['entry']} loot")
    # fishing by zone: treat as ok (zone ids of in-scope continents dominate; refined below is not needed)
    for it in expand([x for v in loot("fishing_loot_template").values() for x in v]):
        give(it, "ok", "fishing_loot_template")
    # vendors
    for r in T("npc_vendor"):
        s = scope_of(cmaps.get(r["entry"], ()))
        if s != "none" and int(r["item"]) > 0:
            give(r["item"], s, f"vendor {r['entry']}")
    # quests
    cqs = collections.defaultdict(set)
    for r in T("creature_queststarter"):
        cqs[r["quest"]] |= cmaps.get(r["id"], set())
    for r in T("gameobject_queststarter"):
        cqs[r["quest"]] |= gmaps.get(r["id"], set())
    qstart_item = collections.defaultdict(set)
    for e, r in items.items():
        if r.get("startquest", "0") not in ("", "0"):
            qstart_item[r["startquest"]].add(e)
    quests = T("quest_template")
    qitems = {}
    for q in quests:
        lst = [q.get(f"RewardItem{i}") for i in range(1, 5)] + [q.get(f"RewardChoiceItemID{i}") for i in range(1, 7)] \
            + [q.get("StartItem")] + [q.get(f"ItemDrop{i}") for i in range(1, 5)]
        qitems[q["ID"]] = [x for x in lst if x and x not in ("0", "")]
    # spells: trainer-taught by a spawned trainer
    tr_scope = {}
    for r in T("creature_default_trainer"):
        tr_scope[r["TrainerId"]] = best(tr_scope.get(r["TrainerId"], "none"), scope_of(cmaps.get(r["CreatureId"], ())))
    spell_scope = {}
    for r in T("trainer_spell"):
        s = tr_scope.get(r["TrainerId"], "none")
        if s != "none":
            spell_scope[int(r["SpellId"])] = best(spell_scope.get(int(r["SpellId"]), "none"), s)
    il = loot("item_loot_template")
    dl, pl, ml = loot("disenchant_loot_template"), loot("prospecting_loot_template"), loot("milling_loot_template")
    for tbl in ("mail_loot_template", "spell_loot_template"):
        for it in expand([x for v in loot(tbl).values() for x in v]):
            give(it, "ok", tbl)

    def spell_items(sid, depth=0):
        info = spells.info.get(sid)
        if not info or depth > 3:
            return []
        out = []
        for e, it, tg in zip(info["eff"], info["item"], info["trig"]):
            if e in (24, 157) and it:  # CREATE_ITEM, CREATE_ITEM_2
                out.append(("item", str(it)))
            if e in (36, 57) and tg:  # LEARN_SPELL, LEARN_PET_SPELL
                out.append(("spell", tg))
            if e in (64, 140, 142) and tg:  # TRIGGER_SPELL, FORCE_CAST, TRIGGER_SPELL_WITH_VALUE
                out.extend(spell_items(tg, depth + 1))
        return out

    # Bronzebeard systems that hand out items from their own tables (modules enabled on this realm; Manastorm is N/A-BB)
    import os
    from p19_i1q7_common import dbc  # p19_i1q7_dbc
    for tbl, cols in (("playercreateinfo_item", ("itemid",)), ("ethereal_bazaar_pool", ("item",)),
                      ("ethereal_bazaar_cache_pool", ("cache_item", "reward_item")),
                      ("ethereal_bazaar_set_cache", ("cache_item", "member_item")),
                      ("ascension_cache_content_token", ("CacheItemId", "RewardItemId")),
                      ("ascension_callboard_cache_reward", ("CacheItemId", "RewardItemId")),
                      ("ascension_prestigious_cache_reward", ("CacheItemId", "RewardItemId")),
                      ("coa_challenge_reward", ("itemId",)), ("coa_crows_cache_rewards", ("item",)),
                      ("coa_mc_fire_lord_cache_pool", ("ItemEntry",)), ("coa_mc_item_pool", ("ItemEntry",)),
                      ("achievement_reward", ("ItemID",)), ("game_event_npc_vendor", ("item",)),
                      ("coa_client_vanity_collection", ("ItemID",))):
        if not os.path.exists(f"{DB}/{tbl}.tsv"):
            continue
        for r in T(tbl):
            s = "ok"
            cid = int(r.get("CacheItemId") or 0)
            # staged caches (AscensionCallboardCache.cpp CallboardTiers, AscensionPrestigiousCache.cpp): BWL+ tiers are
            # released after stage 5
            if (tbl == "ascension_callboard_cache_reward" and cid >= 1615006) or (tbl == "ascension_prestigious_cache_reward" and cid >= 1287308):
                s = "phase"
            for c in cols:
                if r.get(c) not in (None, "", "0"):
                    give(r[c], s, tbl)
    nf, rs, recs, st = dbc.read("CharStartOutfit.dbc")
    for r in recs:
        for k in range(2, 26):
            v = dbc.i32(r, k)
            if v > 0:
                give(str(v), "ok", "CharStartOutfit.dbc")
    derived = []  # (base, derived item) - the derived item has the base item's scope
    for tbl, a, bs in (("coa_dungeon_loot_variant", "base_item", ("heroic_item", "mythic_item")),
                       ("worldforged_upgrade", "base_item", ("target_item",))):
        if os.path.exists(f"{DB}/{tbl}.tsv"):
            for r in T(tbl):
                for b in bs:
                    if r.get(b) not in (None, "", "0"):
                        derived.append((r[a], r[b], tbl))

    for it, s, w in seeds or ():
        give(it, s, w)
    derived.extend(derived_extra or ())

    # fixpoint over quests, items and spells
    changed = True
    rounds = 0
    while changed and rounds < 20:
        changed = False
        rounds += 1
        for q in quests:
            s = scope_of(cqs.get(q["ID"], ()))
            for e in qstart_item.get(q["ID"], ()):
                pass
            # quests started by a reachable item count as reachable with that item's scope
            for e in qstart_item.get(q["ID"], ()):
                if e in reach:
                    s = best(s, reach[e])
            if s == "none":
                continue
            for k in range(1, 7):
                ps = prior.get(q.get(f"RequiredItemId{k}") or "0")
                if ps in ("phase", "classic", "na") and ORDER[ps] > ORDER[s]:
                    s = ps
            if gated_quests.get(q["ID"]) in ("phase", "classic", "na") and ORDER[gated_quests[q["ID"]]] > ORDER[s]:
                s = gated_quests[q["ID"]]
            for it in qitems[q["ID"]]:
                changed |= give(it, s, f"quest {q['ID']}")
        for sid, s in list(spell_scope.items()):
            for kind, v in spell_items(sid):
                if kind == "item":
                    changed |= give(v, s, f"spell {sid}")
                elif best(spell_scope.get(v, "none"), s) != spell_scope.get(v, "none"):
                    spell_scope[v] = best(spell_scope.get(v, "none"), s)
                    changed = True
        for a, b, tbl in derived:
            if a in reach:
                changed |= give(b, reach[a], f"{tbl} of {a}")
        for e, s in list(reach.items()):
            r = items.get(e)
            if not r:
                continue
            for it in expand(il.get(e, [])):
                changed |= give(it, s, f"container {e}")
            for tbl, col in ((dl, "DisenchantID"),):
                lid = r.get(col, "0")
                if lid not in ("", "0"):
                    for it in expand(tbl.get(lid, [])):
                        changed |= give(it, s, f"disenchant of {e}")
            for tbl in (pl, ml):
                for it in expand(tbl.get(e, [])):
                    changed |= give(it, s, f"prospect/mill of {e}")
            for k in range(1, 6):
                sid = int(float(r.get(f"spellid_{k}") or 0))
                if sid > 0:
                    if best(spell_scope.get(sid, "none"), s) != spell_scope.get(sid, "none"):
                        spell_scope[sid] = best(spell_scope.get(sid, "none"), s)
                        changed = True
    return reach, why
