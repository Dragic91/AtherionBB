#!/usr/bin/env python3
"""Build the private Bronzebeard asset pack from the owner's own client (D-032: never commit, never publish).

Reads the client READ-ONLY (MPQs via mpqcli, cached listings for the load order) and writes images to --out:
  <out>/<category>/<name>.{png,webp,jpg}   + <out>/pack-manifest.json
Rules (see asset-pack.list for the selection):
  * load order = launcher/tools/extract-client-art.py (last archive containing a path wins);
  * a patch-B member dated >= 2026-09-05 is a CoA rewrite (Z03): the newest pre-CoA copy is used instead;
  * loading screens prefer the Blizzard stock copy; Ascension copies with the gold frame/banner plate are cropped;
  * images keep native size (only loading screens of a square texture are aspect-corrected, by downscaling);
  * alpha images -> PNG + WebP (lossless if <= 256x256); opaque -> WebP q92 + JPG q92; icons -> PNG.

Usage (WSL):
  python3 -I extract_asset_pack.py --client /mnt/e/Bronzebeard/game/client \
     --mpqcli /mnt/e/Bronzebeard/tools/mpqcli/v0.12.0/mpqcli-windows-x86_64.exe \
     --listings /mnt/e/Bronzebeard/game/listings --list asset-pack.list --out /mnt/e/Bronzebeard/assets-private \
     [--only cat1,cat2] [--jobs 8]
"""
import argparse, json, os, re, shutil, sys, tempfile, threading
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client_index as ci  # noqa: E402
from PIL import Image, ImageStat  # noqa: E402

COA_CUTOFF = "2026-09-05"
STOCK = ("common", "expansion", "lichking", "enUS/", "patch.MPQ", "patch-2.MPQ", "patch-3.MPQ", "patch-4.MPQ",
         "patch-5.MPQ")
BS = "\\"
LOCK = threading.Lock()


def is_coa(entry):
    return entry["archive"] == "patch-B.MPQ" and (entry.get("date") or "") >= COA_CUTOFF


def is_stock(archive):
    return archive.startswith(STOCK)


def read_list(path):
    rows = []
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            if line.lstrip().startswith("#") or not line.strip():
                continue
            cols = [c.strip() for c in line.rstrip("\n").split("|")]
            # the regex itself may contain '|': category | regex... | options | use  -> rejoin the middle
            cat, use, opts = cols[0], cols[-1], cols[-2]
            rx = "|".join(cols[1:-2])
            o = {}
            for tok in opts.split():
                k, _, v = tok.partition("=")
                o[k] = v or True
            rows.append({"cat": cat, "rx": re.compile(rx.strip(), re.I), "opts": o, "use": use, "line": n})
    return rows


def slug(s):
    s = re.sub(r"\.(blp|tga)$", "", s, flags=re.I)
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


class Pack:
    def __init__(self, a):
        self.a, self.client, self.mpqcli = a, a.client, a.mpqcli
        self.work = tempfile.mkdtemp(prefix="bb-pack-")
        self.index = ci.build_index(a.client, a.listings)
        self.manifest = []

    # -- versions ------------------------------------------------------------------------------------------------
    def versions(self, key):
        """[(archive, path)] low -> high priority for this path."""
        e = self.index[key]
        return [(arc, e["path"]) for arc in e["overrides"]] + [(e["archive"], e["path"])]

    def choose(self, key, prefer_stock=False):
        e = self.index[key]
        vers = self.versions(key)
        if prefer_stock:
            st = [v for v in vers if is_stock(v[0])]
            if st:
                return st[-1], "blizzard-stock"
        if is_coa(e):
            pre = [v for v in vers[:-1] if v[0] != "patch-B.MPQ"]
            if pre:
                return pre[-1], "pre-coa"
            return None, "coa-only"
        return vers[-1], "winner"

    def fetch(self, arc_path):
        arc, path = arc_path
        f = ci.extract(self.client, self.mpqcli, arc, path, self.work)
        if not f:
            raise RuntimeError(f"extract failed: {arc}:{path}")
        return f

    def load(self, arc_path):
        f = self.fetch(arc_path)
        try:
            if f.lower().endswith(".tga"):
                im = Image.open(f)
                im.load()
            else:
                im = ci.open_blp(f)
            return im
        finally:
            shutil.rmtree(os.path.dirname(f), ignore_errors=True)

    # -- writing -------------------------------------------------------------------------------------------------
    def save(self, im, cat, name, icon=False):
        d = os.path.join(self.a.out, cat)
        os.makedirs(d, exist_ok=True)
        rgba = im.convert("RGBA")
        alpha = rgba.getextrema()[3][0] < 250
        files = []
        base = os.path.join(d, name)
        if icon:
            rgba.save(base + ".png", optimize=True)
            files.append(base + ".png")
        elif alpha:
            rgba.save(base + ".png", optimize=True)
            small = im.width * im.height <= 256 * 256
            rgba.save(base + ".webp", "WEBP", lossless=small, quality=92 if not small else 100, method=6)
            files += [base + ".png", base + ".webp"]
        else:
            rgb = im.convert("RGB")
            rgb.save(base + ".webp", "WEBP", quality=92, method=6)
            rgb.save(base + ".jpg", "JPEG", quality=92, optimize=True, progressive=True, subsampling=0)
            files += [base + ".webp", base + ".jpg"]
        return {"files": [os.path.relpath(f, self.a.out).replace(os.sep, "/") for f in files],
                "bytes": sum(os.path.getsize(f) for f in files), "width": im.width, "height": im.height,
                "alpha": alpha}

    def record(self, row, name, src, version, info, extra=None):
        rec = {"id": f"{row['cat']}/{name}", "category": row["cat"], "source": src[1], "archive": "Data/" + src[0],
               "version": version, "use": row["use"], **info, **(extra or {})}
        with LOCK:
            self.manifest.append(rec)
        print(f"OK  {rec['id']:60s} {info['width']}x{info['height']}  {version:15s} <= {src[0]}", flush=True)

    # -- kinds ---------------------------------------------------------------------------------------------------
    def do_image(self, row, key):
        icon = bool(row["opts"].get("icon"))
        src, version = self.choose(key)
        if not src:
            print(f"SKIP {key} (only a CoA copy exists)")
            return
        name = slug(self.index[key]["path"].split(BS)[-1])
        if row["cat"] in ("ascui", "tutorial", "glue", "lfg", "achieve"):
            parts = self.index[key]["path"].split(BS)
            name = slug("-".join(parts[1:-1][-2:] + [parts[-1]]))
        name = (row["opts"].get("prefix") or "") + name
        im = self.load(src)
        self.record(row, name, src, version, self.save(im, row["cat"], name, icon))
        if row["opts"].get("keepcoa") and is_coa(self.index[key]):
            e = self.index[key]
            cs = (e["archive"], e["path"])
            self.record(row, name + "-coa", cs, "coa-reference", self.save(self.load(cs), row["cat"], name + "-coa"),
                        {"note": "post-shutdown CoA copy, reference only - do not use"})

    def do_worldmap(self, row, key):
        e = self.index[key]
        parts = e["path"].split(BS)
        folder, stem = parts[2], re.sub(r"1\.blp$", "", parts[3], flags=re.I)
        canvas = Image.new("RGB", (1024, 768))
        srcs = []
        for i in range(12):
            k = BS.join(parts[:3] + [f"{stem}{i + 1}.blp"]).lower()
            if k not in self.index:
                print(f"SKIP map {folder}: tile {i + 1} missing")
                return
            src, version = self.choose(k)
            if not src:
                print(f"SKIP map {folder}: CoA-only tile")
                return
            tile = self.load(src).convert("RGB")
            canvas.paste(tile.resize((256, 256), Image.LANCZOS) if tile.size != (256, 256) else tile,
                         ((i % 4) * 256, (i // 4) * 256))
            srcs.append(src[0])
        im = canvas.crop((0, 0, 1002, 668))
        name = slug(stem) if stem.endswith("_") else slug(folder)  # dungeon floors: <Zone><floor>_<tile>
        if stem.endswith("_"):
            name = slug(stem.rstrip("_")[:-len(re.search(r"\d+$", stem.rstrip("_")).group())] +
                        "-floor-" + re.search(r"(\d+)_$", stem).group(1))
        archs = sorted(set(srcs))
        custom = not any(is_stock(a) for a in archs)
        info = self.save(im, row["cat"], name)
        self.record(row, name, (archs[-1], BS.join(parts[:3] + [stem + "1..12.blp"])), "stitched", info,
                    {"tiles_from": archs, "ascension_custom": custom, "zone": folder})

    def do_credits(self, row, key, art):
        e = self.index[key]
        base = re.sub(r"1\.blp$", "", e["path"].split(BS)[-1], flags=re.I)
        meta = art.get(base.lower())
        if not meta:
            return  # e.g. 'Revanent11' matched the regex but is a tile of 'Revanent'
        w, h = meta
        cols, rows = -(-w // 256), -(-h // 256)
        canvas = Image.new("RGBA", (w, h))
        n, archs = 1, set()
        for r in range(rows):
            for c in range(cols):
                k = BS.join(e["path"].split(BS)[:-1] + [f"{base}{n}.blp"]).lower()
                if k not in self.index:
                    print(f"SKIP credits {base}: tile {n} missing")
                    return
                src, _ = self.choose(k)
                tile = self.load(src).convert("RGBA")
                tw, th = min(256, w - c * 256), min(256, h - r * 256)
                canvas.paste(tile.crop((0, 0, tw, th)) if tile.size[0] >= tw and tile.size[1] >= th
                             else tile.resize((tw, th), Image.LANCZOS), (c * 256, r * 256))
                archs.add(src[0])
                n += 1
        name = slug(base)
        info = self.save(canvas, row["cat"], name)
        self.record(row, name, (sorted(archs)[-1], e["path"][:-5] + "1..%d.blp" % (n - 1)), "stitched", info,
                    {"layout": f"{cols}x{rows} tiles, {w}x{h} (GlueXML CreditsFrame.lua)"})

    def do_loadscreen(self, row, key):
        e = self.index[key]
        src, version = self.choose(key, prefer_stock=True)
        if not src:
            print(f"SKIP {key} (CoA only)")
            return
        im = self.load(src).convert("RGB")
        name = slug(e["path"].split(BS)[-1])
        wide = "wide" in name
        extra = {"native": f"{im.width}x{im.height}"}
        framed = False
        if not is_stock(src[0]):
            # Every Ascension-made screen uses the same layout: gold frame bands (rows 0-180 and 872-1024 of 1024)
            # and a "Project Ascension" / "WoW Sargeras Embrace" logo plate reaching row ~250 at a varying x
            # position (verified on a 12-screen sample, incl. art that breaks out of the frame). Colour heuristics
            # missed warm screens, so the crop is applied to every non-Blizzard copy.
            W, H = im.size
            im = im.crop((0, 256 * H // 1024, W, 868 * H // 1024))
            framed = True
            extra["crop"] = "gold frame + logo plate rows removed (keeps rows 256-868 of 1024)"
        if not framed and im.width == im.height:
            # square textures are stretched on screen to 4:3 (normal) or 16:9 (WIDE): correct by downscaling height
            target = 16 / 9 if wide else 4 / 3
            im = im.resize((im.width, round(im.width / target)), Image.LANCZOS)
            extra["aspect"] = f"corrected to {'16:9' if wide else '4:3'} by downscaling height"
        elif framed and extra["native"].split("x")[0] == extra["native"].split("x")[1]:
            k = 1 / (16 / 9) if wide else 3 / 4  # the square source is stretched horizontally on screen
            im = im.resize((im.width, round(im.height * k)), Image.LANCZOS)
            extra["aspect"] = f"crop corrected for {'16:9' if wide else '4:3'} display by downscaling height"
        info = self.save(im, row["cat"], name)
        self.record(row, name, src, version, info, {**extra, "framed": framed})

    # -- run -----------------------------------------------------------------------------------------------------
    def credits_art(self):
        k = "interface\\gluexml\\creditsframe.lua"
        src, _ = self.choose(k)
        f = self.fetch(src)
        art = {}
        for m in re.finditer(r'file="([^"]+)",\s*w=(\d+),\s*h=(\d+)', open(f, encoding="latin-1").read()):
            art[m.group(1).lower()] = (int(m.group(2)), int(m.group(3)))
        shutil.rmtree(os.path.dirname(f), ignore_errors=True)
        return art

    def run(self, rows, only, jobs):
        art = None
        tasks, seen = [], set()
        for row in rows:
            if only and row["cat"] not in only:
                continue
            kind = row["opts"].get("kind", "image")
            minsize = int(row["opts"].get("minsize", 0))
            if kind == "credits" and art is None:
                art = self.credits_art()
            for key, e in self.index.items():
                if not row["rx"].search(e["path"]) or (e["size"] or 0) < minsize or (row["cat"], key) in seen:
                    continue
                if not e["path"].lower().endswith((".blp", ".tga")):
                    continue
                seen.add((row["cat"], key))
                if kind == "worldmap":
                    tasks.append((self.do_worldmap, row, key))
                elif kind == "credits":
                    tasks.append((lambda r, k: self.do_credits(r, k, art), row, key))
                elif kind == "loadscreen":
                    tasks.append((self.do_loadscreen, row, key))
                else:
                    tasks.append((self.do_image, row, key))
        print(f"{len(tasks)} tasks", flush=True)

        def safe(t):
            fn, row, key = t
            try:
                fn(row, key)
            except Exception as err:  # noqa: BLE001
                print(f"FAIL {row['cat']} {key}: {err}", flush=True)

        with ThreadPoolExecutor(jobs) as ex:
            list(ex.map(safe, tasks))
        shutil.rmtree(self.work, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--client", required=True)
    ap.add_argument("--mpqcli", required=True)
    ap.add_argument("--listings", required=True)
    ap.add_argument("--list", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", default="")
    ap.add_argument("--jobs", type=int, default=8)
    a = ap.parse_args()
    only = {x for x in a.only.split(",") if x}
    p = Pack(a)
    p.run(read_list(a.list), only, a.jobs)
    mpath = os.path.join(a.out, "pack-manifest.json")
    old = json.load(open(mpath)) if os.path.exists(mpath) else {"assets": []}
    keep = [r for r in old["assets"] if r["category"] not in ({r["category"] for r in p.manifest} | only)]
    allrec = sorted(keep + p.manifest, key=lambda r: r["id"])
    with open(mpath, "w") as fh:
        json.dump({"origin": "client", "note": "D-032: client-origin art - private only, never commit or publish",
                   "assets": allrec}, fh, indent=1)
    print(f"\n{len(p.manifest)} assets written this run; manifest has {len(allrec)}")


if __name__ == "__main__":
    main()
