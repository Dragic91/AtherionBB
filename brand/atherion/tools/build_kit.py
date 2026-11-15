#!/usr/bin/env python3
"""Build the Atherion brand kit from the owner's two source logos (brand/atherion/src/).

Run from WSL/Linux (Pillow + numpy + scipy):
    python3 brand/atherion/tools/build_kit.py            # writes everything under brand/atherion/
The Tauri icon set is then made from atherion-crest-1024.png with the launcher's pinned Tauri CLI (see README.md).
No logo pixels are generated: every output is the owner's art, matted (emblem), trimmed, padded or resized.
"""
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "src")
DARK = (14, 11, 8)  # warm near-black, matches the site/launcher background token


def out(*p):
    path = os.path.join(ROOT, *p)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path


def trim(im: Image.Image, pad: int = 0) -> Image.Image:
    a = np.asarray(im)[..., 3]
    ys, xs = np.nonzero(a > 8)
    box = (max(xs.min() - pad, 0), max(ys.min() - pad, 0), min(xs.max() + 1 + pad, im.width), min(ys.max() + 1 + pad, im.height))
    return im.crop(box)


def square(im: Image.Image, margin: float = 0.0) -> Image.Image:
    side = round(max(im.size) * (1 + 2 * margin))
    c = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    c.paste(im, ((side - im.width) // 2, (side - im.height) // 2), im)
    return c


def resize(im: Image.Image, size, sharpen: bool = False) -> Image.Image:
    # premultiplied resize so transparent pixels never bleed colour into the edge
    arr = np.asarray(im).astype(np.float32) / 255.0
    pm = arr.copy()
    pm[..., :3] *= pm[..., 3:4]
    chans = [Image.fromarray((pm[..., i] * 255).astype(np.uint8)).resize(size, Image.LANCZOS) for i in range(4)]
    r = np.dstack([np.asarray(c).astype(np.float32) / 255.0 for c in chans])
    a = r[..., 3:4]
    r[..., :3] = np.where(a > 1e-4, r[..., :3] / np.maximum(a, 1e-4), 0)
    res = Image.fromarray((np.clip(r, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA")
    if sharpen:
        rgb = res.convert("RGB").filter(ImageFilter.UnsharpMask(radius=0.6, percent=60, threshold=1))
        rgb.putalpha(res.getchannel("A"))
        res = rgb
    return res


def on_bg(im: Image.Image, color) -> Image.Image:
    bg = Image.new("RGBA", im.size, color + (255,))
    return Image.alpha_composite(bg, im)


def main() -> None:
    # --- masters ---------------------------------------------------------------------------------------------
    crest = Image.open(os.path.join(SRC, "crest.png")).convert("RGBA")
    a = np.asarray(crest).copy()
    al = a[..., 3].astype(np.float32)
    a[..., 3] = np.clip(al * 255.0 / al.max(), 0, 255).astype(np.uint8)  # source opaque level is 253 -> 255
    crest = Image.fromarray(a, "RGBA")
    crest.save(out("atherion-crest.png"), optimize=True)

    emblem_path = out("atherion-emblem.png")
    subprocess.run([sys.executable, os.path.join(HERE, "matte_emblem.py"), os.path.join(SRC, "emblem.png"), emblem_path], check=True)
    emblem = Image.open(emblem_path).convert("RGBA")

    crest_t = trim(crest)
    emblem_t = trim(emblem)
    crest_sq = square(crest_t)  # tight square, transparent
    crest_sq.save(out("atherion-crest-trim.png"), optimize=True)
    emblem_t.save(out("atherion-emblem-trim.png"), optimize=True)
    resize(square(crest_t, 0.02), (1024, 1024)).save(out("atherion-crest-1024.png"), optimize=True)

    # --- web sizes (website + launcher UI) --------------------------------------------------------------------
    for w in (480, 960):
        h = round(emblem_t.height * w / emblem_t.width)
        e = resize(emblem_t, (w, h))
        e.save(out("web", f"atherion-emblem-{w}.png"), optimize=True)
        e.save(out("web", f"atherion-emblem-{w}.webp"), quality=90, method=6)
    for s in (64, 128, 256, 512):
        c = resize(crest_sq, (s, s), sharpen=s <= 64)
        c.save(out("web", f"atherion-crest-{s}.png"), optimize=True)
        c.save(out("web", f"atherion-crest-{s}.webp"), quality=92, method=6)

    # --- favicons ---------------------------------------------------------------------------------------------
    fav = {}
    for s in (16, 32, 48, 192, 512):
        fav[s] = resize(crest_sq, (s, s), sharpen=s <= 48)
        fav[s].save(out("favicon", f"favicon-{s}.png" if s <= 48 else f"icon-{s}.png"), optimize=True)
    # Pillow drops ICO sizes larger than the base image: save from the largest frame
    fav[48].save(out("favicon", "favicon.ico"), sizes=[(16, 16), (32, 32), (48, 48)], append_images=[fav[16], fav[32]])
    # apple-touch-icon: iOS fills transparency with black anyway; use the brand dark with a small margin
    on_bg(resize(square(crest_t, 0.08), (180, 180)), DARK).convert("RGB").save(out("favicon", "apple-touch-icon.png"), optimize=True)
    # maskable (Android adaptive): art inside the 80 % safe zone on the brand dark
    on_bg(resize(square(crest_t, 0.16), (512, 512)), DARK).convert("RGB").save(out("favicon", "icon-maskable-512.png"), optimize=True)

    # --- launcher Windows icon (16-256) -------------------------------------------------------------------------
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    imgs = [resize(crest_sq, (s, s), sharpen=s <= 48) for s in sizes]
    imgs[-1].save(out("launcher", "atherion.ico"), sizes=[(s, s) for s in sizes], append_images=imgs[:-1])

    # --- social / Open Graph (1200x630, opaque) -----------------------------------------------------------------
    W, H = 1200, 630
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt(((xx - W / 2) / (W * 0.62)) ** 2 + ((yy - H * 0.48) / (H * 0.75)) ** 2)
    t = np.clip(d, 0, 1)[..., None]
    centre = np.array([46, 32, 18], np.float32)
    edge = np.array(DARK, np.float32)
    bg = (centre * (1 - t) + edge * t).astype(np.uint8)
    og = Image.fromarray(np.dstack([bg, np.full((H, W), 255, np.uint8)]), "RGBA")
    eh = 540
    ew = round(emblem_t.width * eh / emblem_t.height)
    e = resize(emblem_t, (ew, eh))
    og.alpha_composite(e, ((W - ew) // 2, (H - eh) // 2))
    og.convert("RGB").save(out("social", "og-image.png"), optimize=True)
    og.convert("RGB").save(out("social", "og-image.jpg"), quality=90)
    print("brand kit written to", ROOT)
    sync()


def sync() -> None:
    """Copy the files the products use (byte-identical; the launcher's no-raster check compares them with web/)."""
    import shutil

    repo = os.path.dirname(os.path.dirname(ROOT))
    site = os.path.join(repo, "website", "public")
    ui = os.path.join(repo, "launcher", "ui-v3", "static", "brand")
    web_files = [f"atherion-crest-{s}.{e}" for s in (64, 128, 256, 512) for e in ("webp", "png")] + [
        f"atherion-emblem-{w}.{e}" for w in (480, 960) for e in ("webp", "png")]
    os.makedirs(os.path.join(site, "brand"), exist_ok=True)
    for f in web_files:
        shutil.copyfile(os.path.join(ROOT, "web", f), os.path.join(site, "brand", f))
    shutil.copyfile(os.path.join(ROOT, "social", "og-image.jpg"), os.path.join(site, "brand", "og-image.jpg"))
    for f in ("favicon.ico", "apple-touch-icon.png", "icon-192.png", "icon-512.png", "icon-maskable-512.png"):
        shutil.copyfile(os.path.join(ROOT, "favicon", f), os.path.join(site, f))
    for s in (16, 32, 48):
        shutil.copyfile(os.path.join(ROOT, "favicon", f"favicon-{s}.png"), os.path.join(site, f"favicon-{s}.png"))
    os.makedirs(ui, exist_ok=True)
    for f in web_files:
        if f.endswith(".webp"):  # the launcher UI ships WebP only
            shutil.copyfile(os.path.join(ROOT, "web", f), os.path.join(ui, f))
    print("synced to website/public and launcher/ui-v3/static/brand")


if __name__ == "__main__":
    main()
