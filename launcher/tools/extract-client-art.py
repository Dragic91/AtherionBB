#!/usr/bin/env python3
"""Extract real WoW/Ascension art from the player's own client for the launcher UI (D-032).

The script is ours; its outputs are client-origin art: they are never committed (static/client-art/ is
gitignored), never part of a public build or feed, and ship only on the private feed (D-011).

Reads the client's MPQ archives READ-ONLY with mpqcli, picks the copy from the archive that wins the
client's load order (the last archive containing a path wins: base < locale < patch / patch-N < patch-<letters>),
and converts BLP (BLP1/BLP2) to WebP with Pillow. Nothing is upscaled; images keep their native size.

Usage (Linux/WSL or Windows Python with Pillow):
  python3 -I extract-client-art.py --client E:/Bronzebeard/game/client \
      --mpqcli E:/Bronzebeard/tools/mpqcli/v0.12.0/mpqcli-windows-x86_64.exe \
      --list launcher/tools/client-art.list --out launcher/ui-v3/static/client-art \
      [--listings E:/Bronzebeard/game/listings]   # optional cached `mpqcli list` output, Data_<rel>.txt
List file: one entry per line, `MPQ path | output name | use`, `#` starts a comment.
"""
import argparse, json, os, shutil, struct, subprocess, sys, tempfile

try:
    from PIL import Image
except ImportError:
    sys.exit("Pillow is required (Debian/Ubuntu/WSL: sudo apt-get install -y python3-pil; Windows: pip install pillow)")

IN_WSL = sys.platform.startswith("linux") and "microsoft" in os.uname().release.lower()


def native(path, exe):
    """Windows .exe launched from WSL needs Windows paths."""
    if IN_WSL and exe.lower().endswith(".exe"):
        return subprocess.run(["wslpath", "-w", path], capture_output=True, text=True, check=True).stdout.strip()
    return path


def load_key(rel):
    """Sort key for the client's archive load order (low first, the last one wins)."""
    parts = rel.replace("\\", "/").split("/")
    name = parts[-1].lower().rsplit(".", 1)[0]
    in_locale = len(parts) > 1
    base = ["common", "common-2", "expansion", "lichking"]
    loc = ["backup-%", "base-%", "locale-%", "speech-%", "expansion-locale-%", "expansion-speech-%", "lichking-locale-%", "lichking-speech-%"]
    generic = name
    if in_locale:
        generic = name.replace(parts[-2].lower(), "%")
    if not in_locale and name in base:
        return (0, base.index(name), "")
    if in_locale and generic in loc:
        return (1, loc.index(generic), "")
    numbered = {"patch": 0, "patch-%": 1, "patch-2": 2, "patch-%-2": 3, "patch-3": 4, "patch-%-3": 5, "patch-4": 6, "patch-5": 7}
    if generic in numbered:
        return (2, numbered[generic], "")
    return (3, 0, name)  # patch-A … patch-Z, patch-CA … (custom letters, alphabetical)


def archives(client):
    data = os.path.join(client, "Data")
    found = []
    for root, dirs, files in os.walk(data):
        relroot = os.path.relpath(root, data)
        depth = 0 if relroot == "." else relroot.count(os.sep) + 1
        if depth > 1:
            continue
        # Data/<locale>/ is loaded; other sub-folders (e.g. other realms' patch sets) are not.
        if depth == 1 and not (len(relroot) == 4 and relroot[:2].islower() and relroot[2:].isupper()):
            dirs[:] = []
            continue
        for f in files:
            if f.lower().endswith(".mpq"):
                found.append(os.path.normpath(os.path.join(relroot, f)) if depth else f)
    return sorted(found, key=load_key)


def listing(client, rel, mpqcli, listings):
    if listings:
        cached = os.path.join(listings, "Data_" + rel.replace(os.sep, "_").replace("/", "_") + ".txt")
        if os.path.exists(cached):
            with open(cached, encoding="latin-1") as fh:
                return [l.strip() for l in fh if l.strip()]
    arc = os.path.join(client, "Data", rel)
    out = subprocess.run([mpqcli, "list", native(arc, mpqcli)], capture_output=True, text=True, encoding="latin-1")
    return [l.strip() for l in out.stdout.splitlines() if l.strip()]


def read_list(path):
    entries = []
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            cols = [c.strip() for c in line.split("|")]
            if len(cols) < 2:
                sys.exit(f"{path}:{n}: expected 'MPQ path | output name | use'")
            opts = {}
            for tok in (cols[3].split() if len(cols) > 3 else []):
                k, _, v = tok.partition("=")
                opts[k] = v
            entries.append({"mpq": cols[0], "out": cols[1], "use": cols[2] if len(cols) > 2 else "", "opts": opts})
    return entries


def open_blp(blp):
    """Pillow decodes BLP1 and BLP2 (palette, DXT); BLP2 encoding 3 (raw BGRA) is decoded here."""
    with open(blp, "rb") as fh:
        head = fh.read(148)
        if head[:4] == b"BLP2" and head[8] == 3:
            w, h = struct.unpack_from("<II", head, 12)
            off, size = struct.unpack_from("<I", head, 20)[0], struct.unpack_from("<I", head, 84)[0]
            fh.seek(off)
            return Image.frombuffer("RGBA", (w, h), fh.read(size or w * h * 4), "raw", "BGRA", 0, 1)
    im = Image.open(blp)
    im.load()
    return im


def convert(blp, dest, opts=None):
    """Options (4th list column): crop=x0,y0,x1,y1 (cut away a frame/banner), trim (crop to the opaque
    area), sm=W (also write <name>-sm.webp, downscaled to width W for cards). Never upscales."""
    opts = opts or {}
    im = open_blp(blp)
    has_alpha = im.mode in ("RGBA", "LA", "P") and im.convert("RGBA").getextrema()[3][0] < 255
    im = im.convert("RGBA" if has_alpha else "RGB")
    if opts.get("crop"):
        im = im.crop(tuple(int(v) for v in opts["crop"].split(",")))
    if "trim" in opts and has_alpha:
        box = im.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox()
        if box:
            im = im.crop(box)
    small = im.width * im.height <= 256 * 256
    im.save(dest, "WEBP", quality=88, method=6, lossless=small)
    if opts.get("sm") and im.width > int(opts["sm"]):
        w = int(opts["sm"])
        im.resize((w, round(im.height * w / im.width)), Image.LANCZOS).save(dest[:-5] + "-sm.webp", "WEBP", quality=84, method=6)
    return im.width, im.height


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--client", required=True, help="client folder (contains Data\\) - read only")
    ap.add_argument("--mpqcli", required=True)
    ap.add_argument("--list", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--listings", help="optional folder of cached archive listings (Data_<rel>.txt)")
    args = ap.parse_args()

    entries = read_list(args.list)
    order = archives(args.client)
    if not order:
        sys.exit(f"no MPQ archives under {args.client}/Data")
    wanted = {e["mpq"].lower() for e in entries}
    winner = {}
    for rel in order:  # low → high priority; later archives overwrite
        for p in listing(args.client, rel, args.mpqcli, args.listings):
            if p.lower() in wanted:
                winner[p.lower()] = (rel, p)

    os.makedirs(args.out, exist_ok=True)
    manifest, missing = {}, []
    work = tempfile.mkdtemp(prefix="bb-client-art-")
    try:
        for e in entries:
            hit = winner.get(e["mpq"].lower())
            if not hit:
                missing.append(e["mpq"])
                print(f"MISSING  {e['mpq']}")
                continue
            rel, inner = hit
            tmp = os.path.join(work, e["out"])
            os.makedirs(tmp, exist_ok=True)
            arc = os.path.join(args.client, "Data", rel)
            subprocess.run([args.mpqcli, "extract", "-f", inner, "-o", native(tmp, args.mpqcli), native(arc, args.mpqcli)],
                           capture_output=True, check=False)
            blps = [os.path.join(r, f) for r, _, fs in os.walk(tmp) for f in fs]
            if not blps:
                missing.append(e["mpq"])
                print(f"FAILED   {e['mpq']} ({rel})")
                continue
            dest = os.path.join(args.out, e["out"] + ".webp")
            try:
                w, h = convert(blps[0], dest, e["opts"])
            except Exception as err:  # noqa: BLE001 - report and continue with the next entry
                missing.append(e["mpq"])
                print(f"FAILED   {e['mpq']} ({rel}): {err}")
                continue
            manifest[e["out"]] = {"source": inner, "archive": "Data/" + rel.replace(os.sep, "/"), "use": e["use"],
                                  "width": w, "height": h, "bytes": os.path.getsize(dest), "origin": "client"}
            print(f"OK       {e['out']}.webp  {w}x{h}  <= {rel}:{inner}")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    with open(os.path.join(args.out, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump({"origin": "client", "note": "client-origin art (D-032): private feed only, never commit or publish",
                   "files": manifest, "missing": missing}, fh, indent=1)
    print(f"\n{len(manifest)} written, {len(missing)} missing -> {args.out}")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
