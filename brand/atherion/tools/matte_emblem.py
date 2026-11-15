#!/usr/bin/env python3
"""Remove the baked-in grey/white checkerboard from the owner's Atherion emblem.

The source emblem (src/emblem.png) is fully opaque: its "transparency" checkerboard (two neutral greys, ~195 and
~128, 8 px cells, plus a faint grey smudge near the art) is painted into the pixels. This script:

1. marks background = low-chroma grey pixels in the checker value range that are connected to the image border
   (flood fill, so grey stone inside the dark outline is never touched);
2. builds a soft edge: for foreground pixels next to the background it estimates the local background grey and the
   local inner foreground colour and solves the alpha of the blend (pixel = a*F + (1-a)*B), then writes F as the colour
   (edge decontamination: no grey halo on dark or light pages);
3. removes tiny isolated specks left in the background.

Run (WSL/Linux, Pillow + numpy + scipy):  python3 matte_emblem.py <src.png> <out.png>
"""
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as ndi


def main(src: str, out: str) -> None:
    rgb = np.asarray(Image.open(src).convert("RGB")).astype(np.float32)
    h, w, _ = rgb.shape
    mx = rgb.max(axis=2)
    mn = rgb.min(axis=2)
    lum = rgb.mean(axis=2)
    chroma = mx - mn

    # 1. candidate background: neutral grey in the checker range (dark cells ~120-135, light ~190-205, smudges between)
    cand = (chroma <= 14) & (lum >= 96) & (lum <= 222)
    lab, _ = ndi.label(cand)
    border = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    border = border[border > 0]
    bg = np.isin(lab, border)
    # close pin-holes inside the background (noise pixels slightly outside the range, fully surrounded by bg)
    holes = ndi.binary_fill_holes(~bg) & ~ndi.binary_fill_holes(~ndi.binary_opening(bg, iterations=1))
    fg = ~bg
    # drop foreground specks not connected to the main art (smaller than 60 px)
    flab, n = ndi.label(fg)
    if n:
        sizes = ndi.sum(np.ones_like(flab), flab, index=np.arange(1, n + 1))
        keep = np.zeros(n + 1, bool)
        keep[1:] = sizes >= 60
        fg = keep[flab]
    bg = ~fg
    del holes

    # 2. soft edge band: foreground pixels within 3 px of the background
    dist_fg = ndi.distance_transform_edt(fg)  # distance of fg pixels to nearest bg
    band = fg & (dist_fg <= 3.0)
    inner = fg & (dist_fg > 3.0)

    def local_mean(img, mask, size):
        m = mask.astype(np.float32)
        num = np.stack([ndi.uniform_filter(img[..., c] * m, size) for c in range(img.shape[2])], axis=2)
        den = ndi.uniform_filter(m, size)[..., None]
        return num / np.maximum(den, 1e-6), den[..., 0]

    bcol, bden = local_mean(rgb, bg, 9)
    fcol, fden = local_mean(rgb, inner, 9)
    # where no inner fg pixel is close, fall back to the nearest inner pixel colour
    idx = ndi.distance_transform_edt(~inner, return_distances=False, return_indices=True)
    nearest_inner = rgb[idx[0], idx[1]]
    fcol = np.where((fden > 0.02)[..., None], fcol, nearest_inner)
    idxb = ndi.distance_transform_edt(~bg, return_distances=False, return_indices=True)
    nearest_bg = rgb[idxb[0], idxb[1]]
    bcol = np.where((bden > 0.02)[..., None], bcol, nearest_bg)

    # alpha by projection of (I - B) on (F - B)
    d_fb = fcol - bcol
    d_ib = rgb - bcol
    denom = (d_fb * d_fb).sum(axis=2)
    a_band = np.clip((d_ib * d_fb).sum(axis=2) / np.maximum(denom, 1.0), 0.0, 1.0)
    # unreliable where F and B are almost the same colour: keep opaque
    a_band = np.where(denom < 400.0, 1.0, a_band)
    # pixels deeper than 2 px are always opaque; the outermost ring may fade fully
    a_band = np.where(dist_fg > 2.0, np.maximum(a_band, (dist_fg - 2.0)), a_band)

    alpha = np.zeros((h, w), np.float32)
    alpha[inner] = 1.0
    alpha[band] = a_band[band]
    # decontaminated colour in the band: un-mix the background, constrained toward the local foreground colour
    with np.errstate(divide="ignore", invalid="ignore"):
        unmixed = (rgb - (1.0 - alpha[..., None]) * bcol) / np.maximum(alpha[..., None], 1e-3)
    unmixed = np.clip(unmixed, 0, 255)
    wgt = np.clip(alpha, 0, 1)[..., None] ** 2  # low alpha -> trust the inner colour more
    col = np.where(band[..., None], wgt * unmixed + (1 - wgt) * fcol, rgb)
    col = np.where(bg[..., None], 0.0, col)

    # tiny smoothing of the alpha edge only (sub-pixel AA), keeps interior crisp
    a_s = ndi.gaussian_filter(alpha, 0.5)
    alpha = np.where(band | (bg & (ndi.distance_transform_edt(bg) <= 1.0)), np.minimum(a_s, np.maximum(alpha, a_s)), alpha)
    alpha[bg & (ndi.distance_transform_edt(bg) > 1.0)] = 0.0
    alpha[alpha < 0.02] = 0.0

    outa = np.dstack([np.clip(col, 0, 255), np.clip(alpha * 255.0 + 0.5, 0, 255)]).astype(np.uint8)
    Image.fromarray(outa, "RGBA").save(out, optimize=True)
    print(f"emblem matte: {w}x{h}, transparent {(outa[..., 3] == 0).mean():.3f}, "
          f"partial {((outa[..., 3] > 0) & (outa[..., 3] < 255)).mean():.4f}, opaque {(outa[..., 3] == 255).mean():.3f}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
