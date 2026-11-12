#!/usr/bin/env python3
"""[0.2.0 only — no longer used since 0.2.1, which shows the client realm-title lettering instead; kept so 0.2.0
stays reproducible for rollback.] Render the Bronzebeard login logo frame (our own art) as a 32-bit TGA for the glue screen.

Layout (1024x512 px, shown as 512x256 glue units): a transparent window (the client's own Bronzebeard
realm-card art is drawn *behind* it by AccountLogin.xml, it is not part of this file), a bronze border,
a dark band at the bottom with our wordmark: the launcher mark (bronze disc, two white peaks) +
"BRONZEBEARD" + "WARCRAFT REBORN" in Plus Jakarta Sans (SIL OFL, the launcher's display font).
Usage: make_logo.py <font.woff2> <out.tga> <preview.png> [probe-colour]"""
import sys, io
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

BRAND = (0xE8, 0x73, 0x1C)
W, H = 1024, 512

def font_at(woff2, wght, size):
    f = TTFont(woff2)
    inst = instancer.instantiateVariableFont(f, {'wght': wght})
    inst.flavor = None
    buf = io.BytesIO(); inst.save(buf); buf.seek(0)
    return ImageFont.truetype(buf, size)

def main():
    woff2, out_tga, out_png = sys.argv[1:4]
    probe = sys.argv[4] if len(sys.argv) > 4 else None
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    if probe:  # ordering probe: a solid block, nothing else
        ImageDraw.Draw(im).rectangle([0, 0, W - 1, H - 1], fill=probe)
        im.save(out_png); im.save(out_tga); return
    # inner window: x 48..976, y 40..472 (px). Bottom band from y=330 darkens the art for the text.
    band = Image.new('RGBA', (W, H), (0, 0, 0, 0)); bd = ImageDraw.Draw(band)
    for y in range(260, 472):
        a = int(min(1.0, (y - 260) / 110.0) * 215)
        bd.line([(48, y), (976, y)], fill=(12, 10, 9, a))
    for y in range(40, 90):  # light top vignette
        a = int((1 - (y - 40) / 50.0) * 120)
        bd.line([(48, y), (976, y)], fill=(12, 10, 9, a))
    im = Image.alpha_composite(im, band)
    d = ImageDraw.Draw(im)
    # border: outer dark line, bronze frame, inner highlight
    d.rounded_rectangle([30, 22, 994, 490], radius=18, outline=(20, 14, 10, 255), width=22)
    d.rounded_rectangle([36, 28, 988, 484], radius=16, outline=BRAND + (255,), width=10)
    d.rounded_rectangle([46, 38, 978, 474], radius=10, outline=(255, 196, 140, 200), width=2)
    # wordmark
    big = font_at(woff2, 800, 92); small = font_at(woff2, 700, 30)
    name, sub = 'BRONZEBEARD', 'WARCRAFT REBORN'
    nb = d.textbbox((0, 0), name, font=big); sb = d.textbbox((0, 0), sub, font=small, spacing=0)
    mark = 92; gap = 22
    nw = nb[2] - nb[0]
    total = mark + gap + nw
    x0 = (W - total) // 2; ty = 334
    # mark: disc + peaks (launcher Logo.svelte, 32-unit viewBox scaled)
    s = mark / 32.0; mx, my = x0, ty + 6
    d.ellipse([mx, my, mx + mark, my + mark], fill=BRAND + (255,))
    peaks = [(5.5, 22.5), (12.6, 10.2), (16.7, 17.2), (19.1, 13.3), (26.5, 22.5)]
    d.polygon([(mx + px * s, my + py * s) for px, py in peaks], fill=(255, 255, 255, 255))
    snow = [(12.6, 10.2), (10.3, 14.2), (11.7, 13.6), (12.6, 14.8), (13.5, 13.6), (14.7, 14.1)]
    d.polygon([(mx + px * s, my + py * s) for px, py in snow], fill=BRAND + (140,))
    tx = x0 + mark + gap
    # soft shadow behind the text
    sh = Image.new('RGBA', (W, H), (0, 0, 0, 0)); sd = ImageDraw.Draw(sh)
    sd.text((tx + 3, ty - nb[1] + 3), name, font=big, fill=(0, 0, 0, 230))
    sd.text((tx + 6 + 2, ty + 86 - sb[1] + 2), sub, font=small, fill=(0, 0, 0, 230))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(4)))
    d = ImageDraw.Draw(im)
    d.text((tx, ty - nb[1]), name, font=big, fill=(255, 255, 255, 255))
    # letter-spaced subtitle
    x = tx + 6
    for ch in sub:
        d.text((x, ty + 86 - sb[1]), ch, font=small, fill=(255, 214, 170, 235))
        x += d.textlength(ch, font=small) + 7
    im.save(out_png)
    im.save(out_tga)  # PIL writes uncompressed 32-bit TGA for RGBA

if __name__ == '__main__':
    main()
