#!/usr/bin/env python3
"""Render a transparent PNG on dark, light and mid backgrounds (plus 3x edge zooms) for visual QA.

python3 preview.py <in.png> <out.png> [zoom boxes as x0,y0,x1,y1 ...]
"""
import sys

from PIL import Image

src = Image.open(sys.argv[1]).convert("RGBA")
boxes = [tuple(int(v) for v in b.split(",")) for b in sys.argv[3:]]
bgs = [(12, 10, 8), (245, 243, 238), (90, 110, 140)]
scale = 640 / src.width
small = src.resize((640, round(src.height * scale)), Image.LANCZOS)
rows = []
for c in bgs:
    row = [Image.alpha_composite(Image.new("RGBA", small.size, c + (255,)), small)]
    for b in boxes:
        z = src.crop(b)
        z = z.resize((z.width * 3, z.height * 3), Image.NEAREST)
        row.append(Image.alpha_composite(Image.new("RGBA", z.size, c + (255,)), z))
    rows.append(row)
W = sum(t.width for t in rows[0]) + 8 * len(rows[0])
H = sum(max(t.height for t in r) for r in rows) + 8 * len(rows)
out = Image.new("RGBA", (W, H), (255, 0, 255, 255))
y = 0
for r in rows:
    x = 0
    for t in r:
        out.paste(t, (x, y))
        x += t.width + 8
    y += max(t.height for t in r) + 8
out.convert("RGB").save(sys.argv[2])
