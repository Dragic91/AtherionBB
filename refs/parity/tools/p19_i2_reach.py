"""P19.I2: obtainability on Bronzebeard for the other-Ascension items (read-only on its inputs).

Runs p19_i1q7_reach.compute (loot, vendors, quests, crafting, containers, Bronzebeard item tables) with the extra
sources a Bronzebeard character has for Ascension-range items:
  - Bronzebeard shop (P20 shop_offer.item_id, bundle lines v-<item>): vanity and items bought with Donation Points
  - recruit-a-friend rewards (recruit_rewards / recruit_milestone_rewards, enabled rows)
  - Molten Core token loot (coa_mc_token_loot -> reference_loot_template)
  - High Risk Bloodforged world drops (coa_bloodforged_catalogue, AscensionBloodforged.cpp: quality 2-4, required
    level <= 60, item level within the stage-5 caps blue <= 57 / epic <= 70, no reputation requirement)
  - Bloodforged copies of a reachable base item (entry 6000000 + base or + base % 100000, name "Bloodforged <base>":
    rare-mob raid gear and Bloodforging conversion) take the base item's scope
usage: imported by p19_i2_gen.py
"""
import collections
import os

import p19_i1q7_reach as reach_mod
from p19_i1q7_common import read_tsv

BLOODFORGED_OFFSET = 6000000
BLUE_CAP, EPIC_CAP = 57, 70  # AscensionBloodforgedPolicy.h, stage 5 (HighRisk.ReleaseStage = 5)


def extra_sources(DB, items):
    seeds, derived = [], []
    T = lambda t: read_tsv(f"{DB}/{t}.tsv") if os.path.exists(f"{DB}/{t}.tsv") else []  # noqa: E731
    for r in T("shop_offer"):
        if r.get("item_id") not in (None, "", "0"):
            seeds.append((r["item_id"], "ok", f"shop_offer {r['sku']}"))
    for r in T("shop_bundle_line"):
        sku = r["line_sku"]
        if sku.startswith("v-") and sku[2:].isdigit():
            seeds.append((sku[2:], "ok", f"shop bundle {r['bundle_sku']}"))
    for t in ("recruit_rewards", "recruit_milestone_rewards"):
        for r in T(t):
            if r.get("enabled", "1") != "0" and r.get("item_id") not in (None, "", "0"):
                seeds.append((r["item_id"], "ok", t))
    for r in T("coa_bloodforged_catalogue"):
        q, il = int(r["quality"]), int(r["item_level"])
        if int(r["required_level"]) > 60 or (q == 3 and il > BLUE_CAP) or (q == 4 and il > EPIC_CAP):
            continue
        it = items.get(r["entry"])
        if it and it.get("RequiredReputationFaction", "0") not in ("", "0"):
            continue
        seeds.append((r["entry"], "ok", "coa_bloodforged_catalogue (High Risk world drop)"))
    for e, r in items.items():
        v = int(e) - BLOODFORGED_OFFSET
        if v <= 0 or not r.get("name", "").startswith("Bloodforged "):
            continue
        for b in {v, v % 100000}:
            br = items.get(str(b))
            if br and r["name"] == "Bloodforged " + br.get("name", ""):
                derived.append((str(b), e, "Bloodforged copy"))
    return seeds, derived


def mc_token_refs(DB):
    """coa_mc_token_loot creature -> reference loot id: handled as creature loot of that creature."""
    return [(r["creature_entry"], r["reference_id"]) for r in read_tsv(f"{DB}/coa_mc_token_loot.tsv")] \
        if os.path.exists(f"{DB}/coa_mc_token_loot.tsv") else []


def compute(DB, spells, items, gated_quests=None):
    seeds, derived = extra_sources(DB, items)
    # MC token loot: the reference's items count as Molten Core loot (map 409, in scope at stage 5)
    refs = collections.defaultdict(list)
    for r in read_tsv(f"{DB}/reference_loot_template.tsv"):
        refs[r["Entry"]].append(r)
    for cre, ref in mc_token_refs(DB):
        stack, seen = [ref], set()
        while stack:
            x = stack.pop()
            if x in seen:
                continue
            seen.add(x)
            for r in refs.get(x, []):
                if r["Reference"] not in ("", "0"):
                    stack.append(r["Reference"])
                elif r["Item"] not in ("", "0"):
                    seeds.append((r["Item"], "ok", f"coa_mc_token_loot {cre}"))
    first, _ = reach_mod.compute(DB, spells, items, seeds=seeds, derived_extra=derived)
    return reach_mod.compute(DB, spells, items, prior=first, gated_quests=gated_quests, seeds=seeds,
                             derived_extra=derived)
