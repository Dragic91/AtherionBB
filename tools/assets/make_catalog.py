#!/usr/bin/env python3
"""Write CATALOG.md + 6 contact sheets for the private asset pack, and a commit-safe CATALOG-TEMPLATE.md.

Inputs (from extract_asset_pack.py / make_hero_loops.py, all under --pack, outside the repo):
  pack-manifest.json, video/loops.json
Outputs:
  <pack>/CATALOG.md                    every asset: file(s), size, source MPQ path, version, suggested uses
  <pack>/contact-sheets/NN-*.jpg       labelled thumbnail grids for designers
  --template <repo>/tools/assets/CATALOG-TEMPLATE.md   structure + counts only (no client data, no images)
Usage (WSL): python3 -I make_catalog.py --pack /mnt/e/Bronzebeard/assets-private --template CATALOG-TEMPLATE.md
"""
import argparse, json, os, re
from PIL import Image, ImageDraw, ImageFont

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONTB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

# keyword -> feature-inventory row ids (docs/feature-inventory.md)
FEATURE_RULES = [
    (r"bronzebeard|magni|realmlist", ["A01"]),
    (r"class-crest|classicon|crest-|cardframe|caoverhaul|bg-(warrior|paladin|hunter|rogue|priest|shaman|mage|warlock|druid)",
     ["A02", "A03", "A05"]),
    (r"tournaments-banner|achievement-character|races|charactercreate", ["A04"]),
    (r"talent|caoverhaul|characteradvancement|spec", ["A05"]),
    (r"trainer|classtrainer", ["A06"]),
    (r"experience|level-?60|level-?ten|levelup", ["A09"]),
    (r"outland|northrend|lichking|wrath|frozen|icecrown|naxx", ["A10", "M04"]),
    (r"prestige", ["A11"]),
    (r"mystic|enchant|altar", ["B01", "B02", "B03"]),
    (r"heirloom", ["B04"]),
    (r"scaling", ["B05", "B06"]),
    (r"worldforged", ["C02"]),
    (r"worldboss|kazzak|azuregos|emeriss|lethon|taerar|ysondre|kaldros|depthbreaker", ["C05"]),
    (r"challenge|trial|hardcore|death", ["D01", "D02", "D05"]),
    (r"adventure", ["D03"]),
    (r"mythic|keystone", ["E01"]),
    (r"molten|onyxia|blackwing|zulgurub|ahnqiraj|aqtemple|aqruins|raid|naxxramas", ["E02", "M02"]),
    (r"lfg|dungeon|deadmines|stockade|gnomeregan|uldaman|blackrock|scholomance|stratholme|maraudon|diremaul|sunkentemple|wailingcaverns|razorfen|shadowfang|scarlet|ragefire|blackfathom|zulfarrak", ["E03", "M02"]),
    (r"pvp|arena|warsong|arathi|alterac|battleground|norisk", ["E04", "E06", "M03"]),
    (r"alliance|horde|faction", ["E05"]),
    (r"craft|profession|artisan|codex", ["F01", "F03"]),
    (r"woodcut|woodwork|sawmill", ["F02"]),
    (r"achievement|realm-?wide|bank", ["F05"]),
    (r"transmog|collection|vanity|allegiance", ["G01"]),
    (r"pta|pathtoascension|path-?to-?ascension|tutorial|bookofascension", ["G03"]),
    (r"callboard|call-board|teleporter|retreat|treasure", ["G04"]),
    (r"manastorm", ["G06"]),
    (r"^maps/", ["M01"]),
]
CATS = [
    ("realm", "Realm card art & realm titles"), ("logos", "Logos, brand, class crests"),
    ("maps", "Zone paintings (stitched world-map art)"),
    ("dungeonmaps", "Dungeon & raid floor maps (stitched)"), ("loading", "Loading screens"),
    ("glue", "Character select / creation / login-scene art"), ("credits", "Credits concept art (stitched)"),
    ("lfg", "Dungeon & raid art (LFG)"), ("achieve", "Achievement frame art"),
    ("ascui", "Ascension UI art (Character Advancement, Collections, Store, systems)"),
    ("tutorial", "Path to Ascension tutorial images"), ("icons", "Icons (selected sets)"),
]
PRIORITY_ZONES = ["ironforge", "dunmorogh", "searinggorge", "burningsteppes", "blackrockmountain",
                  "upperblackrockmountain", "lowerblackrockmountain", "stormwind", "stormwindcity", "ogrimmar",
                  "ungorocrater", "silithus", "winterspring", "stranglethorn", "ahnqiraj", "ruinsofahnqiraj",
                  "ahnqirajthefallenkingdom", "dunkazad", "depthbreakerhollow"]


def features(rec):
    s = (rec["id"] + " " + rec["source"]).lower()
    ids = []
    for rx, rows in FEATURE_RULES:
        if re.search(rx, s):
            ids += [r for r in rows if r not in ids]
    return ids


def mb(n):
    return f"{n / 1e6:.2f} MB" if n >= 1e6 else f"{n / 1e3:.0f} KB"


def thumb(path, w, h):
    im = Image.open(path).convert("RGBA")
    im.thumbnail((w, h), Image.LANCZOS)
    bg = Image.new("RGB", (w, h), (24, 22, 20))
    # checker for transparent assets
    for y in range(0, h, 12):
        for x in range(0, w, 12):
            if (x // 12 + y // 12) % 2:
                bg.paste((34, 32, 30), (x, y, x + 12, y + 12))
    bg.paste(im, ((w - im.width) // 2, (h - im.height) // 2), im)
    return bg


def sheet(items, title, dest, cols=8, tw=300, th=200):
    """items: [(image path, label)]"""
    f, fb = ImageFont.truetype(FONT, 13), ImageFont.truetype(FONTB, 26)
    rows = -(-len(items) // cols)
    lab = 34
    W, H = cols * (tw + 8) + 8, 60 + rows * (th + lab + 8)
    S = Image.new("RGB", (W, H), (12, 11, 10))
    d = ImageDraw.Draw(S)
    d.text((10, 14), f"{title}  ({len(items)})  - private client-origin art (D-032), never publish", font=fb,
           fill=(230, 190, 110))
    for i, (p, label) in enumerate(items):
        x, y = 8 + (i % cols) * (tw + 8), 60 + (i // cols) * (th + lab + 8)
        try:
            S.paste(thumb(p, tw, th), (x, y))
        except Exception as e:  # noqa: BLE001
            d.text((x, y), f"ERR {e}", font=f, fill=(255, 80, 80))
        lines = [label[:44], label[44:88]] if len(label) > 44 else [label]
        for j, ln in enumerate(lines):
            d.text((x + 2, y + th + 2 + j * 15), ln, font=f, fill=(215, 210, 200))
    S.save(dest, "JPEG", quality=85, optimize=True, progressive=True)
    return dest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack", required=True)
    ap.add_argument("--template", required=True)
    a = ap.parse_args()
    P = a.pack
    assets = json.load(open(os.path.join(P, "pack-manifest.json")))["assets"]
    loops = json.load(open(os.path.join(P, "video", "loops.json")))
    for r in assets:
        r["features"] = features(r)
    by = {c: [r for r in assets if r["category"] == c] for c, _ in CATS}

    # ---------------- contact sheets ----------------
    cs = os.path.join(P, "contact-sheets")
    os.makedirs(cs, exist_ok=True)
    pick = lambda r: os.path.join(P, next((f for f in r["files"] if f.endswith((".webp", ".png"))), r["files"][0]))
    lab = lambda r: f"{r['id'].split('/', 1)[1]} {r['width']}x{r['height']}"
    hero = [(os.path.join(P, "video", v["posters"]["1280"]["jpg"]), f"VIDEO {k} {v['loop_seconds']:.0f}s")
            for k, v in loops.items()]
    brand = [r for r in by["realm"] + by["logos"] if not r["id"].endswith("-coa")]
    sheets = [
        sheet(hero + [(pick(r), lab(r)) for r in brand], "01 Hero loops + realm art + logos",
              os.path.join(cs, "01-hero-brand.jpg")),
        sheet([(pick(r), lab(r)) for r in sorted(by["loading"], key=lambda r: r["id"])],
              "02 Loading screens (cropped, pre-CoA / Blizzard)", os.path.join(cs, "02-loading-screens.jpg"), cols=12,
              tw=260, th=150),
        sheet([(pick(r), lab(r) + (" *" if r.get("ascension_custom") else "")) for r in
               sorted(by["maps"], key=lambda r: (r["id"].split("/")[1] not in PRIORITY_ZONES, r["id"]))
               + sorted(by["dungeonmaps"], key=lambda r: r["id"])],
              "03 Zone paintings (priority zones first) + dungeon/raid floor maps; * = Ascension custom",
              os.path.join(cs, "03-zone-maps.jpg"), cols=16, tw=200, th=134),
        sheet([(pick(r), lab(r)) for r in by["credits"] + by["glue"]], "04 Credits concept art + glue screens",
              os.path.join(cs, "04-credits-glue.jpg"), cols=12, tw=240, th=160),
        sheet([(pick(r), lab(r)) for r in by["ascui"] + by["lfg"] + by["achieve"]],
              "05 Ascension UI / class art + dungeon & raid art", os.path.join(cs, "05-ascension-ui-dungeons.jpg"),
              cols=16, tw=180, th=150),
        sheet([(pick(r), lab(r)) for r in by["tutorial"]] + [(pick(r), lab(r)) for r in by["icons"]],
              "06 Path to Ascension tutorial images + icons", os.path.join(cs, "06-tutorials-icons.jpg"), cols=24,
              tw=128, th=128),
    ]

    # ---------------- CATALOG.md ----------------
    total = 0
    for root, _, fs in os.walk(P):
        if os.sep + "raw" in root:
            continue
        total += sum(os.path.getsize(os.path.join(root, f)) for f in fs)
    L = ["# Bronzebeard private asset pack - CATALOG", "",
         "Client-origin art (decision D-032): **never commit, never publish, never put in a public build or feed.** "
         "Lives in `E:\\Bronzebeard\\assets-private\\` (outside the repo) and in private builds/feeds only. "
         "Scripts + selection lists: `repo/tools/assets/` (make_hero_loops.py, extract_asset_pack.py, make_catalog.py).",
         "", f"Totals: {len(assets)} images, {len(loops)} hero loops x 4 encodes + 4 posters, "
             f"pack size {total / 1e9:.2f} GB (excluding raw/).", "",
         "Columns: **file** (relative to assets-private) - **size** (W x H, bytes on disk) - **source** (MPQ archive : path; "
         "`pre-coa` = newest copy before the CoA rewrite, `blizzard-stock` = Blizzard original preferred over the "
         "Ascension-framed copy, `stitched` = assembled from tiles) - **uses** (suggested; feature-inventory row ids).", "",
         "Contact sheets: " + ", ".join(f"`contact-sheets/{os.path.basename(s)}`" for s in sheets), ""]
    L += ["## 1. Hero video loops (cinematics)", "",
          "Source: loose `Data\\enUS\\Interface\\Cinematics\\*.avi` (MPEG-4 ASP, 1024 px wide, 24 fps). Silent, seamless "
          "(segments joined with 0.6 s dissolves, loop closed with a 1.0 s dissolve). **Upscaled**: 1024 -> 1280/1920 "
          "with Lanczos after a light hqdn3d denoise + mild unsharp (no higher-resolution source exists in the client). "
          "VP9 WebM (2-pass CRF) and H.264 MP4 (+faststart), CRF raised until each file <= 6 MB.", "",
          "| loop | source clip | segments (s) | length | files (bytes, CRF) | posters | uses |", "|---|---|---|---|---|---|---|"]
    for k, v in loops.items():
        fl = "<br>".join(f"`video/{f['file']}` {mb(f['bytes'])} crf {f['crf']}" for f in v["files"].values())
        po = "<br>".join(f"`video/{p['jpg']}` / `.webp`" for p in v["posters"].values())
        seg = " + ".join(f"{a:.1f}-{b:.1f}" for a, b in v["segments_s"])
        L.append(f"| **{k}** | `{v['source']}` | {seg} | {v['loop_seconds']:.1f} s | {fl} | {po} | {v['use']} |")
    L += ["", "Per-clip shot timestamps (2 fps scan; useful for new loops): see `video/TIMESTAMPS.md`.", ""]
    n = 2
    for c, title in CATS:
        rows = sorted(by[c], key=lambda r: r["id"])
        if not rows:
            continue
        L += [f"## {n}. {title} ({len(rows)})", "", "| file | size | source | version | uses |", "|---|---|---|---|---|"]
        for r in rows:
            files = "<br>".join(f"`{f}`" for f in r["files"])
            note = []
            for k in ("crop", "aspect", "note", "layout"):
                if r.get(k):
                    note.append(r[k])
            if r.get("ascension_custom"):
                note.append("Ascension custom map")
            uses = r["use"] + (f" - rows {', '.join(r['features'])}" if r["features"] else "")
            if note:
                uses += f" _({'; '.join(note)})_"
            L.append(f"| {files} | {r['width']}x{r['height']}, {mb(r['bytes'])} | `{r['archive']}`<br>`{r['source']}` | "
                     f"{r['version']} | {uses} |")
        L.append("")
        n += 1
    open(os.path.join(P, "CATALOG.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")

    # ---------------- template (commit-safe) ----------------
    T = ["# Bronzebeard private asset pack - CATALOG TEMPLATE (commit-safe)", "",
         "Structure of `E:\\Bronzebeard\\assets-private\\CATALOG.md`. **No client art here** - the real catalog, images and "
         "videos stay outside the repo (D-032). Regenerate with:", "", "```bash",
         "# WSL; needs ffmpeg, python3-pil", "cd /mnt/e/Bronzebeard/repo/tools/assets",
         "python3 -I make_hero_loops.py --client /mnt/e/Bronzebeard/game/client --list hero-loops.list --out /mnt/e/Bronzebeard/assets-private/video",
         "python3 -I extract_asset_pack.py --client /mnt/e/Bronzebeard/game/client \\",
         "    --mpqcli /mnt/e/Bronzebeard/tools/mpqcli/v0.12.0/mpqcli-windows-x86_64.exe \\",
         "    --listings /mnt/e/Bronzebeard/game/listings --list asset-pack.list --out /mnt/e/Bronzebeard/assets-private",
         "python3 -I make_catalog.py --pack /mnt/e/Bronzebeard/assets-private --template CATALOG-TEMPLATE.md", "```", "",
         "Folder layout (all under assets-private/):", "",
         "| folder | content | count (last build) |", "|---|---|---|",
         f"| video/ | hero loops `<name>-{{1280,1920}}.{{webm,mp4}}`, posters `<name>-poster-{{1280,1920}}.{{jpg,webp}}`, loops.json, TIMESTAMPS.md | {len(loops)} loops |"]
    for c, title in CATS:
        T.append(f"| {c}/ | {title} | {len(by[c])} |")
    T += ["| contact-sheets/ | 6 labelled JPG grids | 6 |", "| pack-manifest.json | machine-readable list (source, archive, version, size, uses) | - |",
          "", "Catalog sections and columns:", "",
          "1. **Hero video loops** - loop | source clip | segments (s) | length | files (bytes, CRF) | posters | uses",
          "2..N. **One section per folder** - file | size (W x H, bytes) | source (archive : MPQ path) | version | uses (+ feature-inventory row ids)",
          "", "Version values: `winner` (load-order winner), `pre-coa` (newest copy before the Conquest-of-AzerothCore rewrite, "
          "Z03), `blizzard-stock` (Blizzard original preferred over an Ascension-framed loading screen), `stitched` (tiles), "
          "`coa-reference` (post-shutdown copy kept for reference only - do not use).", "",
          "Hero loop selection (cinematic segments, seconds) - see `hero-loops.list`:", "",
          "| loop | clip | segments | use |", "|---|---|---|---|"]
    for k, v in loops.items():
        T.append(f"| {k} | {v['source'].split(chr(92))[-1].split(' ')[0]} | "
                 f"{' + '.join(f'{a:.1f}-{b:.1f}' for a, b in v['segments_s'])} | {v['use']} |")
    open(a.template, "w", encoding="utf-8").write("\n".join(T) + "\n")
    print(f"catalog: {len(assets)} assets, {len(loops)} loops, {total / 1e9:.2f} GB; sheets: {len(sheets)}")


if __name__ == "__main__":
    main()
