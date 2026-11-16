#!/usr/bin/env python3
"""Atherion: replace the logo in the top banner of the client's loading screens with the Atherion emblem.

The client's loading screens (Data\\patch-A.MPQ, Interface\\GLUES\\LOADINGSCREENS\\*, staged by build_stage.py step 5)
carry a "Project Ascension" (or another) logo plaque on a parchment banner that is the same image on every screen of
the same size. For each screen:
  1. the clean banner = per-pixel median of that banner over all screens of the same size (the logos sit at different
     places, so the median is the bare parchment);
  2. the logo = banner pixels that differ from the clean banner; its plaque outline (the part that hangs below the
     banner into the art) comes from fitting the plaque silhouette of the client's own AscensionLogo.blp to that mask;
  3. the banner pixels go back to the clean banner, the hanging part is filled from the surrounding art, and the
     Atherion emblem (brand/atherion/atherion-emblem-trim.png, the owner's logo) is drawn with one geometry for every
     screen (place_emblem, EMB_*: same height, same distance from the top edge, round on screen at the texture's
     display aspect), centred where the plaque was;
  4. only the DXT blocks that changed are re-encoded, in every mip level; every other block stays byte-identical.
Screens whose banner has no logo come back unchanged. No client data is written to git: the input and output live in
the work tree (build_stage.py calls process_all()); this file holds only code.
Run alone for a preview:  loadscreens.py preview <out_dir> [names...]   (PNG before/after of the named screens)
Needs numpy, scipy, Pillow (WSL python3)."""
import os, struct, sys
import numpy as np
from PIL import Image
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
EMBLEM_PNG = os.path.join(REPO, 'brand', 'atherion', 'atherion-emblem-trim.png')   # 1269x821 master (crisper than the 500 px login copy)
SCREENS_DIR = '/mnt/e/Bronzebeard/work/z03/fromA/Interface/GLUES/LOADINGSCREENS'
PLAQUE_BLP = '/mnt/e/Bronzebeard/work/z03/fromA/Interface/GLUES/MainMenu/AscensionLogo.blp'
TOP = 320            # rows (of 1024) searched for the banner + logo
DIFF = 30            # sum of |RGB| difference from the clean banner that counts as logo
MIN_IOU = 0.6        # plaque silhouette fit below this = no logo plaque here (screen left unchanged)
PLAQUE_W = {(1024, 1024): 454, (2048, 1024): 656}   # standard plaque width (texels); a fit 15 % off it caught art too
# Emblem geometry, the same on every screen (0.4.2; owner 2026-11-16: the 0.4.0/0.4.1 emblem was scaled from each plaque,
# centred on it and so cut by the top edge, and looked small): height EMB_H of the texture height (on screen the same
# visual weight as Ascension's plaque: 0.30 of the screen height, i.e. 230 px at 768), top edge EMB_TOP below the
# texture's top (inside the banner's knot band, clear of the edge), horizontally centred where Ascension's plaque was (so
# the emblem covers the spot the plaque leaves behind) but kept EMB_SIDE inside the left/right edges. Its width follows
# the on-screen aspect of the texture (square textures are shown at 4:3, WIDE ones at 16:9) so the ring stays round.
EMB_H, EMB_TOP, EMB_SIDE = 0.30, 0.025, 0.02


# ---------------------------------------------------------------- BLP2 / DXT codec (encoding 2, alpha 0/1/8)
def rgb565_to_rgb(c):
    r = (c >> 11) & 31; g = (c >> 5) & 63; b = c & 31
    return np.stack([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)], -1).astype(np.int32)


def decode_color(blk, dxt1):
    """blk: (N, 8) uint8 colour blocks -> (N, 16, 4) RGBA"""
    c0 = blk[:, 0].astype(np.int32) | (blk[:, 1].astype(np.int32) << 8)
    c1 = blk[:, 2].astype(np.int32) | (blk[:, 3].astype(np.int32) << 8)
    idx = (blk[:, 4].astype(np.uint32) | (blk[:, 5].astype(np.uint32) << 8) | (blk[:, 6].astype(np.uint32) << 16)
           | (blk[:, 7].astype(np.uint32) << 24))
    p0, p1 = rgb565_to_rgb(c0), rgb565_to_rgb(c1)
    four = (c0 > c1) | (not dxt1)
    p2 = np.where(four[:, None], (2 * p0 + p1) // 3, (p0 + p1) // 2)
    p3 = np.where(four[:, None], (p0 + 2 * p1) // 3, 0)
    pal = np.stack([p0, p1, p2, p3], 1)                                       # (N, 4, 3)
    a3 = np.where(four, 255, 0)
    pal_a = np.stack([np.full_like(a3, 255)] * 3 + [a3], 1)                   # (N, 4)
    sel = np.stack([(idx >> (2 * i)) & 3 for i in range(16)], 1).astype(np.int64)
    rgb = np.take_along_axis(pal, sel[:, :, None].repeat(3, 2), 1)
    a = np.take_along_axis(pal_a, sel, 1)
    return np.concatenate([rgb, a[:, :, None]], 2)


def encode_color(px):
    """px: (N, 16, 3) int -> (N, 8) uint8, 4-colour mode (c0 > c1), bbox endpoints with inset along the main diagonal"""
    px = px.astype(np.float64)
    mean = px.mean(1, keepdims=True)
    d = px - mean
    cov = np.einsum('nki,nkj->nij', d, d)
    axis = np.ones((len(px), 3)) / np.sqrt(3)
    for _ in range(4):                                                         # power iteration: principal axis
        axis = np.einsum('nij,nj->ni', cov, axis)
        axis /= np.linalg.norm(axis, axis=1, keepdims=True) + 1e-9
    t = np.einsum('nki,ni->nk', d, axis)
    lo, hi = t.min(1), t.max(1)
    inset = (hi - lo) / 16
    e0 = np.clip(mean[:, 0] + axis * (hi - inset)[:, None], 0, 255)
    e1 = np.clip(mean[:, 0] + axis * (lo + inset)[:, None], 0, 255)

    def to565(e):
        e = np.rint(e).astype(np.int32)
        return ((e[:, 0] >> 3) << 11) | ((e[:, 1] >> 2) << 5) | (e[:, 2] >> 3)
    c0, c1 = to565(e0), to565(e1)
    swap = c0 < c1
    c0, c1 = np.where(swap, c1, c0), np.where(swap, c0, c1)
    eq = c0 == c1
    c1 = np.where(eq & (c0 > 0), c0 - 1, c1)
    c0 = np.where(eq & (c0 == 0), 1, c0)
    p0, p1 = rgb565_to_rgb(c0).astype(np.float64), rgb565_to_rgb(c1).astype(np.float64)
    pal = np.stack([p0, p1, (2 * p0 + p1) / 3, (p0 + 2 * p1) / 3], 1)            # (N, 4, 3)
    dist = ((px[:, :, None, :] - pal[:, None, :, :]) ** 2).sum(-1)              # (N, 16, 4)
    sel = dist.argmin(2).astype(np.uint32)
    idx = np.zeros(len(px), np.uint32)
    for i in range(16):
        idx |= sel[:, i] << (2 * i)
    out = np.zeros((len(px), 8), np.uint8)
    out[:, 0], out[:, 1] = c0 & 255, c0 >> 8
    out[:, 2], out[:, 3] = c1 & 255, c1 >> 8
    for k in range(4):
        out[:, 4 + k] = (idx >> (8 * k)) & 255
    return out


def decode_alpha5(blk):
    a0, a1 = blk[:, 0].astype(np.int32), blk[:, 1].astype(np.int32)
    bits = np.zeros(len(blk), np.uint64)
    for k in range(6):
        bits |= blk[:, 2 + k].astype(np.uint64) << np.uint64(8 * k)
    big = np.stack([a0, a1] + [((7 - i) * a0 + i * a1) // 7 for i in range(1, 7)], 1)
    small = np.stack([a0, a1] + [((5 - i) * a0 + i * a1) // 5 for i in range(1, 5)]
                     + [np.zeros_like(a0), np.full_like(a0, 255)], 1)
    pal = np.where((a0 > a1)[:, None], big, small)
    sel = np.stack([(bits >> np.uint64(3 * i)) & np.uint64(7) for i in range(16)], 1).astype(np.int64)
    return np.take_along_axis(pal, sel, 1)


def encode_alpha5(a):
    a = a.astype(np.int32)
    a0, a1 = a.max(1), a.min(1)
    flat = a0 == a1
    a1 = np.where(flat & (a0 > 0), a0 - 1, a1)
    a0 = np.where(flat & (a0 == 0), 1, a0)
    pal = np.stack([a0, a1] + [((7 - i) * a0 + i * a1) // 7 for i in range(1, 7)], 1)
    sel = np.abs(a[:, :, None] - pal[:, None, :]).argmin(2).astype(np.uint64)
    bits = np.zeros(len(a), np.uint64)
    for i in range(16):
        bits |= sel[:, i] << np.uint64(3 * i)
    out = np.zeros((len(a), 8), np.uint8)
    out[:, 0], out[:, 1] = a0, a1
    for k in range(6):
        out[:, 2 + k] = ((bits >> np.uint64(8 * k)) & np.uint64(255)).astype(np.uint8)
    return out


class Blp:
    def __init__(self, data):
        assert data[:4] == b'BLP2' and data[8] == 2, 'only DXT BLP2'
        self.data = bytearray(data)
        _, self.enc, self.ad, self.at, self.mips, self.w, self.h = struct.unpack_from('<I4BII', data, 4)
        self.offs = struct.unpack_from('<16I', data, 20)
        self.sizes = struct.unpack_from('<16I', data, 84)
        self.dxt1 = self.ad in (0, 1)
        self.bsize = 8 if self.dxt1 else 16
        self.levels = [i for i in range(16) if self.offs[i] and self.sizes[i]]

    def dims(self, lv):
        return max(1, self.w >> lv), max(1, self.h >> lv)

    def blocks(self, lv):
        w, h = self.dims(lv)
        bw, bh = max(1, (w + 3) // 4), max(1, (h + 3) // 4)
        raw = np.frombuffer(bytes(self.data[self.offs[lv]:self.offs[lv] + self.sizes[lv]]), np.uint8)
        return raw[:bw * bh * self.bsize].reshape(bh, bw, self.bsize), (bw, bh)

    def decode_blocks(self, blk):
        """(N, bsize) -> (N, 16, 4)"""
        if self.dxt1:
            return decode_color(blk, True)
        rgba = decode_color(blk[:, 8:], False)
        if self.at == 7:
            rgba[:, :, 3] = decode_alpha5(blk[:, :8])
        else:                                                                  # DXT3 explicit 4-bit alpha
            nib = np.stack([(blk[:, i // 2] >> (4 * (i % 2))) & 15 for i in range(16)], 1).astype(np.int32)
            rgba[:, :, 3] = nib * 17
        return rgba

    def encode_blocks(self, px):
        """(N, 16, 4) -> (N, bsize)"""
        col = encode_color(px[:, :, :3])
        if self.dxt1:
            return col
        if self.at == 7:
            alpha = encode_alpha5(px[:, :, 3])
        else:
            nib = np.clip(np.rint(px[:, :, 3] / 17), 0, 15).astype(np.uint8)
            alpha = np.zeros((len(px), 8), np.uint8)
            for i in range(16):
                alpha[:, i // 2] |= nib[:, i] << (4 * (i % 2))
        return np.concatenate([alpha, col], 1)

    def level_image(self, lv):
        blk, (bw, bh) = self.blocks(lv)
        px = self.decode_blocks(blk.reshape(-1, self.bsize)).reshape(bh, bw, 4, 4, 4)
        img = px.transpose(0, 2, 1, 3, 4).reshape(bh * 4, bw * 4, 4)
        w, h = self.dims(lv)
        return img[:h, :w].astype(np.uint8)

    def replace_region(self, lv, img, box):
        """write img (h, w, 4 uint8, full level) back, re-encoding only blocks that touch box (x0, y0, x1, y1)"""
        w, h = self.dims(lv)
        if w < 4 or h < 4:
            bx0, by0, bx1, by1 = 0, 0, max(1, (w + 3) // 4), max(1, (h + 3) // 4)
        else:
            x0, y0, x1, y1 = box
            bx0, by0 = max(0, x0 // 4), max(0, y0 // 4)
            bx1, by1 = min((w + 3) // 4, (x1 + 3) // 4), min((h + 3) // 4, (y1 + 3) // 4)
        if bx1 <= bx0 or by1 <= by0:
            return
        pad = np.zeros((((h + 3) // 4) * 4, ((w + 3) // 4) * 4, 4), np.uint8)
        pad[:h, :w] = img
        pad[h:, :w] = img[-1:] if h % 4 else pad[h:, :w]
        sub = pad[by0 * 4:by1 * 4, bx0 * 4:bx1 * 4]
        nby, nbx = by1 - by0, bx1 - bx0
        px = sub.reshape(nby, 4, nbx, 4, 4).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 4)
        enc = self.encode_blocks(px).reshape(nby, nbx, self.bsize)
        bw = max(1, (w + 3) // 4)
        base = self.offs[lv]
        for r in range(nby):
            start = base + ((by0 + r) * bw + bx0) * self.bsize
            self.data[start:start + nbx * self.bsize] = enc[r].tobytes()


# ---------------------------------------------------------------- logo removal
def load_rgba_png(p):
    return np.asarray(Image.open(p).convert('RGBA'))


def plaque_template():
    d = open(PLAQUE_BLP, 'rb').read()
    if d[8] == 2:
        img = Blp(d).level_image(0)
    else:                                                                      # raw BGRA BLP2 (encoding 3)
        w, h = struct.unpack_from('<II', d, 12); off = struct.unpack_from('<I', d, 20)[0]
        img = np.asarray(Image.frombuffer('RGBA', (w, h), d[off:off + w * h * 4], 'raw', 'BGRA', 0, 1))
    a = img[:, :, 3] > 40
    ys, xs = np.nonzero(a)
    return a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def _block_candidates(stack):
    """stack (S, R, C, bs) uint8 -> per block the distinct values with counts, most frequent first: list of lists"""
    S, R, C, bs = stack.shape
    v = np.ascontiguousarray(stack).view(np.dtype((np.void, bs))).reshape(S, R, C)
    out = [[None] * C for _ in range(R)]
    for r in range(R):
        for c in range(C):
            vals, cnt = np.unique(v[:, r, c], return_counts=True)
            order = np.argsort(-cnt)
            out[r][c] = [(np.frombuffer(vals[i].tobytes(), np.uint8), int(cnt[i])) for i in order[:4]]
    return out


def clean_banners(names, tmpl=None):
    """Per (width, height, DXT block size): the clean parchment banner as DXT blocks and decoded pixels.
    The banner is byte-identical on every screen of a group where no logo covers it, so per block the clean value is
    a value that repeats across screens. Where one logo placement dominates (many square screens have the same
    centred logo), the most frequent value is the logo, so each block takes, among its repeating values, the one
    closest in colour to a reference banner: the most-frequent banner of the wide DXT1 group, whose logos are spread
    out (checked by eye: no logo left in it). Groups with a single screen have no reference and are skipped.
    Returns {(w, h, bs): (blocks (R, C, bs), pixels (R*4, C*4, 3) int16, banner_bottom_px, screens)}"""
    groups = {}
    for n in names:
        b = Blp(open(os.path.join(SCREENS_DIR, n), 'rb').read())
        groups.setdefault((b.w, b.h, b.bsize), []).append(b)
    R = TOP // 4
    cands, fracs = {}, {}
    for key, bl in groups.items():
        if len(bl) < 3:
            continue
        stack = np.stack([b.blocks(0)[0][:R] for b in bl])
        cands[key] = _block_candidates(stack)
        fracs[key] = np.array([[cands[key][r][c][0][1] / len(bl) for c in range(stack.shape[2])] for r in range(R)])
    ref_key = max((k for k in cands if k[0] == 2 * k[1] and k[2] == 8), key=lambda k: len(groups[k]))
    ref_blocks = np.stack([[cands[ref_key][r][c][0][0] for c in range(len(cands[ref_key][0]))] for r in range(R)])
    ref_px = groups[ref_key][0].decode_blocks(ref_blocks.reshape(-1, 8)).reshape(R, -1, 4, 4, 4)
    ref_px = ref_px.transpose(0, 2, 1, 3, 4).reshape(R * 4, -1, 4)[:, :, :3].astype(np.uint8)
    out = {}
    for key, cd in cands.items():
        b0 = groups[key][0]
        C = len(cd[0])
        ref = np.asarray(Image.fromarray(ref_px).resize((C * 4, R * 4), Image.BILINEAR)).astype(np.int32)
        blocks = np.zeros((R, C, b0.bsize), np.uint8)
        for r in range(R):
            for c in range(C):
                opts = [v for v, n in cd[r][c] if n >= 2] or [cd[r][c][0][0]]
                if len(opts) == 1:
                    blocks[r, c] = opts[0]; continue
                px = b0.decode_blocks(np.stack(opts))[:, :, :3].astype(np.int32)          # (k, 16, 3)
                tgt = ref[r * 4:r * 4 + 4, c * 4:c * 4 + 4].reshape(16, 3)
                blocks[r, c] = opts[int(np.abs(px - tgt[None]).sum((1, 2)).argmin())]
        pix = b0.decode_blocks(blocks.reshape(-1, b0.bsize)).reshape(R, C, 4, 4, 4)
        pix = pix.transpose(0, 2, 1, 3, 4).reshape(R * 4, C * 4, 4)[:, :, :3].astype(np.int16)
        rowfrac = np.median(fracs[key], 1)
        bottom = int(np.argmax(rowfrac < 0.3)) * 4 if (rowfrac < 0.3).any() else R * 4
        out[key] = (blocks, pix, bottom, len(groups[key]))
    # a size with a single screen (2048x2048: loadingScreenLordaeron has its own, taller banner) gets no clean banner
    # here; process() handles it with its own banner (self_banner)
    if tmpl is None:
        return out
    # pass 2: per block, the most frequent value among the screens whose own fitted logo (plus 24 px) does not cover
    # that block column, so a dominant logo placement can no longer vote for itself
    for key, (blocks, pix, bottom, n) in list(out.items()):
        bl = groups[key]
        if blocks is None:
            continue
        C = blocks.shape[1]
        free = np.ones((len(bl), C), bool)
        for i, bb in enumerate(bl):
            _, fit = detect(bb, out[key], tmpl)
            if fit:
                x0, _, pw, _, _ = fit
                free[i, max(0, (x0 - 24) // 4):min(C, (x0 + pw + 24 + 3) // 4)] = False
        Rb = bottom // 4
        stack = np.stack([bb.blocks(0)[0][:Rb] for bb in bl])
        v = np.ascontiguousarray(stack).view(np.dtype((np.void, blocks.shape[2]))).reshape(len(bl), Rb, C)
        nb = blocks.copy()
        for c in range(C):
            who = np.nonzero(free[:, c])[0]
            if len(who) < 2:
                continue
            for r in range(Rb):
                vals, cnt = np.unique(v[who, r, c], return_counts=True)
                nb[r, c] = np.frombuffer(vals[cnt.argmax()].tobytes(), np.uint8)
        b0 = bl[0]
        npx = b0.decode_blocks(nb.reshape(-1, b0.bsize)).reshape(nb.shape[0], C, 4, 4, 4)
        npx = npx.transpose(0, 2, 1, 3, 4).reshape(nb.shape[0] * 4, C * 4, 4)[:, :, :3].astype(np.int16)
        out[key] = (nb, npx, bottom, n)
    return out


def self_banner(b):
    """banner of a screen that has no group: the top rows down to the dark border line under the parchment; the clean
    parchment at each pixel is taken from the same row half a texture width away (the logo sits in one half)"""
    img = b.level_image(0)[:, :, :3].astype(np.float32)
    H, W = img.shape[:2]
    edge = np.concatenate([img[:, :W // 10], img[:, -W // 10:]], 1).mean((1, 2))
    ref = np.median(edge[16:64 * H // 1024])
    if ref < 20:
        return None
    low = np.nonzero(edge[64 * H // 1024:H // 2] < 0.6 * ref)[0]
    if not len(low):
        return None
    bottom = int(low[0] + 64 * H // 1024) // 4 * 4
    top = img[:bottom]
    a, c = np.roll(top, W // 2, 1), np.roll(top, -W // 3, 1)
    # per pixel the shifted copy closer to the row's median parchment colour (the other may carry the logo)
    rowmed = np.median(top, 1, keepdims=True)
    pick = np.abs(a - rowmed).sum(-1, keepdims=True) <= np.abs(c - rowmed).sum(-1, keepdims=True)
    med = np.where(pick, a, c).astype(np.int16)
    return None, med, bottom, 1


def detect(b, banner, tmpl):
    """-> (mask_bar bool (bottom, w), fit or None) for one screen against its clean banner"""
    cblocks, med, bottom, _ = banner
    img = b.level_image(0)
    diff = np.abs(img[:bottom, :, :3].astype(np.int16) - med[:bottom]).sum(-1)
    if cblocks is None:                                                        # borrowed, resampled banner
        mask_bar = ndimage.binary_opening(diff > 3 * DIFF, iterations=2)
    else:
        R = bottom // 4
        blockdiff = np.any(b.blocks(0)[0][:R] != cblocks[:R], -1)
        mask_bar = np.repeat(np.repeat(blockdiff, 4, 0), 4, 1)[:bottom, :img.shape[1]] & (diff > DIFF)
    fit = fit_plaque(mask_bar, bottom, tmpl)
    if fit and fit[4] < MIN_IOU:
        fit = None
    return mask_bar, fit


def fit_plaque(mask_bar, bottom, tmpl):
    """mask_bar: bool (rows, w) logo pixels inside the banner -> (x0, y0, pw, ph) of the plaque, or None"""
    cols = np.nonzero(mask_bar.sum(0) >= 3)[0]
    rows = np.nonzero(mask_bar.sum(1) >= 3)[0]
    if len(cols) < 20 or len(rows) < 10:
        return None
    lab, n = ndimage.label(ndimage.binary_closing(mask_bar, iterations=3))
    if n == 0:
        return None
    big = np.argmax(ndimage.sum(mask_bar, lab, range(1, n + 1))) + 1
    ys, xs = np.nonzero(lab == big)
    x0, x1, y0 = xs.min(), xs.max() + 1, ys.min()
    pw = x1 - x0
    best = None
    th, tw = tmpl.shape
    for ph in range(max(10, int(pw * 0.28)), int(pw * 0.75), 3):               # pixel aspect search
        t = np.asarray(Image.fromarray(tmpl.astype(np.uint8) * 255).resize((pw, ph), Image.BILINEAR)) > 127
        vis = t[:max(0, bottom - y0)]
        m = lab[y0:y0 + len(vis), x0:x1] == big
        if vis.size == 0 or m.shape != vis.shape:
            continue
        iou = (vis & m).sum() / max(1, (vis | m).sum())
        if best is None or iou > best[0]:
            best = (iou, ph)
    if best is None:
        return None
    return int(x0), int(y0), int(pw), int(best[1]), float(best[0])


def fill_from_surroundings(img, mask):
    """fill mask pixels (bool) from the nearest unmasked pixel, then smooth inside the mask"""
    if not mask.any():
        return img
    idx = ndimage.distance_transform_edt(mask, return_distances=False, return_indices=True)
    out = img.copy()
    out[mask] = img[idx[0][mask], idx[1][mask]]
    blur = np.stack([ndimage.gaussian_filter(out[:, :, c].astype(np.float32), 6) for c in range(out.shape[2])], -1)
    out[mask] = np.clip(blur[mask], 0, 255).astype(np.uint8)
    return out


def over(dst, src, x, y):
    """alpha-composite src RGBA (uint8) onto dst RGBA at (x, y), clipped"""
    h, w = src.shape[:2]
    H, W = dst.shape[:2]
    sx0, sy0 = max(0, -x), max(0, -y)
    dx0, dy0 = max(0, x), max(0, y)
    dx1, dy1 = min(W, x + w), min(H, y + h)
    if dx1 <= dx0 or dy1 <= dy0:
        return
    s = src[sy0:sy0 + dy1 - dy0, sx0:sx0 + dx1 - dx0].astype(np.float32)
    d = dst[dy0:dy1, dx0:dx1].astype(np.float32)
    a = s[:, :, 3:4] / 255.0
    d[:, :, :3] = s[:, :, :3] * a + d[:, :, :3] * (1 - a)
    dst[dy0:dy1, dx0:dx1] = np.clip(d, 0, 255).astype(np.uint8)


def place_emblem(dst, emblem, cx, aspect=None):
    """draw the emblem on dst (H, W, 4) with the standard geometry (EMB_*), centred at column cx -> (x, y, ew, eh)"""
    H, W = dst.shape[:2]
    if aspect is None:
        aspect = 16 / 9 if W >= 2 * H else 4 / 3                               # on-screen aspect of this texture
    k = W / (H * aspect)                                                       # texels per on-screen pixel, x vs y
    eh = int(round(EMB_H * H))
    ew = int(round(emblem.shape[1] / emblem.shape[0] * eh * k))
    y = int(round(EMB_TOP * H))
    side = int(round(EMB_SIDE * W))
    x = int(min(max(cx - ew // 2, side), W - side - ew))
    em = np.asarray(Image.fromarray(emblem).convert('RGBa').resize((ew, eh), Image.LANCZOS).convert('RGBA'))
    over(dst, em, x, y)
    return x, y, ew, eh


def silhouette(tmpl, pw, ph, thr=64):
    return np.asarray(Image.fromarray(tmpl.astype(np.uint8) * 255).resize((pw, ph), Image.BILINEAR)) > thr


def logo_samples(results, tmpl):
    """from the screens fitted directly: the original pixels of each logo inside the banner (silhouette part), per
    texture size, deduplicated -> {(w, h): [((x0, y0, pw, ph), bottom, pixels int16 (n, 3), rows, cols)]}"""
    out, seen = {}, set()
    for name, (data, info) in results.items():
        if not data or info.get('placement') or info.get('manual'):
            continue
        x0, y0, pw, ph = info['plaque']
        bottom = info['bottom']
        b = Blp(open(os.path.join(SCREENS_DIR, name), 'rb').read())
        img = b.level_image(0)[:, :, :3].astype(np.int16)
        sv = silhouette(tmpl, pw, ph, 160)[:bottom - y0]
        rr, cc = np.nonzero(sv)
        px = img[y0 + rr, x0 + cc]
        key = (b.w, b.h, x0, y0, pw, ph, hash(px[::97].tobytes()))
        if key in seen:
            continue
        seen.add(key)
        out.setdefault((b.w, b.h), []).append(((x0, y0, pw, ph), px, y0 + rr, x0 + cc))
    return out


def try_placements(img, samples):
    """screens whose art reaches into the banner: find the logo by its own pixels. Ascension pasted the same logo
    images at a few standard spots, so a logo seen on another screen of this size matches here almost exactly
    (mean |RGB| difference over its banner-part silhouette < 25); the best match gives the plaque."""
    best = None
    H, W = img.shape[:2]
    im = img[:, :, :3].astype(np.int16)
    for (pl, px, rr, cc) in samples:
        if cc.max() >= W or rr.max() >= H:
            continue
        d = np.abs(im[rr, cc] - px).sum(-1).mean()
        if best is None or d < best[0]:
            best = (d, pl)
    if best and best[0] < 25:
        return best[1] + (float(-best[0]),)
    return None


def slide_fit(mask_bar, bottom, tmpl, shapes):
    """last resort for a logo seen on no other screen while art reaches into the banner: slide each standard plaque
    shape (pw, ph, y0) of this texture size along the banner and take the best IoU between its silhouette and the
    logo mask inside its box (art blobs fill the whole box, a logo fills only its silhouette); accept >= 0.75"""
    from scipy.signal import fftconvolve
    m = mask_bar.astype(np.float32)
    integ = np.pad(m, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    best = None
    for (pw, ph, y0) in shapes:
        sv = silhouette(tmpl, pw, ph)[:bottom - y0].astype(np.float32)
        hh = sv.shape[0]
        if hh <= 0 or pw >= m.shape[1]:
            continue
        band = m[y0:y0 + hh]
        inter = fftconvolve(band, sv[::-1, ::-1], mode='valid')[0]            # (W - pw + 1,)
        xs = np.arange(inter.shape[0])
        inbox = (integ[y0 + hh, xs + pw] - integ[y0, xs + pw] - integ[y0 + hh, xs] + integ[y0, xs])
        iou = inter / np.maximum(1, sv.sum() + inbox - inter)
        x = int(np.argmax(iou))
        if best is None or iou[x] > best[0]:
            best = (float(iou[x]), (x, y0, pw, ph))
    if best and best[0] >= 0.75:
        return best[1] + (best[0],)
    return None


# Screens the automatic passes cannot place (a banner of their own, or art and a logo shape seen nowhere else):
# plaque box (x0, y0, x1, y1) in texture pixels, measured by eye on gridded renders (2026-11-15), and whether the banner
# is the common parchment (then it is restored exactly), the screen's own repeating banner ('shift': copied from further
# along the same rows) or the screen's own art (then the plaque is filled from around it).
MANUAL = {
    'LoadScreenEasternKingdom.blp': ((300, 4, 724, 242), 'own'),
    'LoadScreenEasternKingdomWide.blp': ((330, 4, 696, 240), 'own'),
    'LoadScreenKalimdor.blp': ((300, 4, 724, 242), 'own'),
    'LoadScreenKalimdorWide.blp': ((330, 4, 696, 240), 'own'),
    'LoadScreenTempleOfEmbersDungeon.blp': ((344, 0, 666, 268), 'parchment'),
    'LoadScreenWithoutLoadingScreenWIDE.blp': ((122, 12, 778, 276), 'own'),
    'loadscreennorthrend.blp': ((284, 4, 730, 276), 'own'),
    'loadscreennorthrendwide.blp': ((752, 24, 1408, 276), 'own'),
    'amphitheater_of_anguish_arena.blp': ((74, 24, 366, 248), 'parchment'),
    'loadscreen_mageartifact.blp': ((312, 60, 908, 318), 'shift'),          # banner a shade off the group's (0.4.2)
    'loadingScreenLordaeron.blp': ((100, 28, 950, 490), 'shift'),             # 2048x2048, own banner (0.4.2: was auto)
    'the_inventors_library_arena.blp': ((74, 24, 366, 252), 'parchment'),
}


def process_manual(name, b, banner, tmpl, emblem):
    (x0, y0, x1, y1), kind = MANUAL[name]
    img = b.level_image(0)
    H, W = img.shape[:2]
    new = img.copy()
    pw, ph = x1 - x0, y1 - y0
    if kind in ('parchment', 'shift') and (banner is not None or kind == 'shift'):
        if kind == 'parchment':
            _, med, bottom, _ = banner
            clean = med[y0:min(bottom, y1), x0:x1].astype(np.float32)
        else:
            # the screen's own banner, copied from further along the same rows: the shift that best repeats the strip
            # just right of the box (the knot band and the parchment repeat along the banner)
            bottom = (banner or self_banner(b))[2]
            yb_, ref = min(bottom, y1), img[y0:min(bottom, y1), x1:x1 + 96, :3].astype(np.int32)
            cands = range(x1 - x0 + 8, W - x1 - 96)
            dx = min(cands, key=lambda d: np.abs(img[y0:yb_, x1 + d:x1 + d + 96, :3].astype(np.int32) - ref).mean())
            clean = img[y0:yb_, x0 + dx:x1 + dx, :3].astype(np.float32)
        yb = min(bottom, y1)
        # clean banner inside the box, feathered over 24 px at the left/right box edges (this screen's banner can be
        # a shade off the clean one: a hard edge showed as a visible rectangle in 0.4.1)
        fx = np.minimum(np.arange(x1 - x0), np.arange(x1 - x0)[::-1]).astype(np.float32)
        wgt = np.clip(fx / 24.0, 0, 1)[None, :, None]
        cur = new[y0:yb, x0:x1, :3].astype(np.float32)
        new[y0:yb, x0:x1, :3] = np.clip(clean * wgt + cur * (1 - wgt), 0, 255).astype(np.uint8)
        ry1 = min(H - 1, y1 + 8)
        hgt = ry1 - bottom
        if hgt > 0 and ry1 + hgt < H:
            rx0, rx1 = max(0, x0 - 10), min(W, x1 + 10)
            src = new[ry1:ry1 + hgt, rx0:rx1][::-1].astype(np.float32)
            cur = new[bottom:ry1, rx0:rx1].astype(np.float32)
            fx = np.minimum(np.arange(rx1 - rx0), np.arange(rx1 - rx0)[::-1]).astype(np.float32)
            wgt = np.clip(fx / 14.0, 0, 1)[None, :, None]
            new[bottom:ry1, rx0:rx1] = np.clip(src * wgt + cur * (1 - wgt), 0, 255).astype(np.uint8)
    else:
        mask = np.zeros((H, W), bool)
        mask[y0:y1, x0:x1] = silhouette(tmpl, pw, ph, 16)
        new = fill_from_surroundings(new, ndimage.binary_dilation(mask, iterations=8))
    return new, (x0, y0, pw, ph), place_emblem(new, emblem, (x0 + x1) // 2)


def process(name, banners, tmpl, emblem, placements=None, shapes=None):
    """returns (new BLP bytes or None if unchanged, info dict)"""
    data = open(os.path.join(SCREENS_DIR, name), 'rb').read()
    b = Blp(data)
    if name in MANUAL:
        img = b.level_image(0)
        new, plaque, box = process_manual(name, b, banners.get((b.w, b.h, b.bsize)), tmpl, emblem)
        return write_levels(b, img, new), {'logo': True, 'plaque': plaque, 'manual': True, 'iou': 0, 'bottom': 0,
                                           'emblem': box}
    if (b.w, b.h, b.bsize) not in banners:
        banner = self_banner(b)
        if banner is None:
            return None, {'logo': False, 'reason': 'no banner'}
    else:
        banner = banners[(b.w, b.h, b.bsize)]
    cblocks, med, bottom, _ = banner
    img = b.level_image(0)
    mask_bar, fit = detect(b, banner, tmpl)
    if fit and fit[2] > img.shape[1] * 0.6:
        fit = None
    std = PLAQUE_W.get((b.w, b.h))
    if fit and std and abs(fit[2] - std) > 0.15 * std:     # the mask merged the plaque with art that reaches into the
        fit = None                                         # banner (0.4.1: Karazhan WIDE); the placement pass finds it
    if fit and cblocks is None:                     # resampled own banner: the edges of the plaque wings are faint
        x0_, y0_, pw_, ph_, iou_ = fit
        fit = (max(0, x0_ - int(pw_ * 0.08)), y0_, int(pw_ * 1.16), ph_, iou_)
    placed = False
    if fit is None and placements:
        fit = try_placements(img, placements.get((b.w, b.h), []))
        if fit is None and shapes:
            fit = slide_fit(mask_bar, bottom, tmpl, shapes.get((b.w, b.h), []))
        placed = fit is not None
    if fit is None:
        return None, {'logo': False}
    x0, y0, pw, ph, iou = fit
    new = img.copy()
    # 1. banner back to the clean parchment where it differs (logo), 2 px dilation, only around the fitted plaque
    H, W = img.shape[:2]
    near = np.zeros((bottom, W), bool)
    near[:, max(0, x0 - 12):min(W, x0 + pw + 12)] = True
    lab, nl = ndimage.label(ndimage.binary_dilation(mask_bar, iterations=3) & near)
    keep = [i + 1 for i, sz in enumerate(ndimage.sum(np.ones_like(lab), lab, range(1, nl + 1))) if sz >= 200]
    bar_fix = np.isin(lab, keep)
    if placed:                                      # art reaches into the banner: touch only the plaque silhouette
        sil = np.zeros((bottom, W), bool)
        sv = silhouette(tmpl, pw, ph, 16)[:bottom - y0]
        sil[y0:y0 + sv.shape[0], x0:x0 + sv.shape[1]] = sv[:, :W - x0]
        bar_fix &= ndimage.binary_dilation(sil, iterations=6)
    new[:bottom][bar_fix, :3] = med[:bottom][bar_fix].astype(np.uint8)
    # 2. plaque part below the banner: a rectangle under the plaque (plus 12 % for subtitles such as the WoW logo's)
    #    is refilled with the art just below it, mirrored upwards, feathered into the art at the left/right edges
    rx0, rx1 = max(0, x0 - 10), min(W, x0 + pw + 10)
    ry1 = min(H - 1, int(y0 + ph * 1.16) + 12)
    hgt = ry1 - bottom
    if hgt > 0 and ry1 + hgt < H:
        src = new[ry1:ry1 + hgt, rx0:rx1][::-1].astype(np.float32)
        cur = new[bottom:ry1, rx0:rx1].astype(np.float32)
        fx = np.minimum(np.arange(rx1 - rx0), np.arange(rx1 - rx0)[::-1]).astype(np.float32)
        wgt = np.clip(fx / 14.0, 0, 1)[None, :, None]
        new[bottom:ry1, rx0:rx1] = np.clip(src * wgt + cur * (1 - wgt), 0, 255).astype(np.uint8)
    # 3. Atherion emblem, standard size and height (place_emblem), centred where the plaque was
    box = place_emblem(new, emblem, x0 + pw // 2)
    data = write_levels(b, img, new)
    return data, {'logo': True, 'plaque': (x0, y0, pw, ph), 'iou': round(iou, 3), 'bottom': bottom, 'emblem': box}


def write_levels(b, img, new):
    """re-encode the blocks of every level that the change (new vs img at level 0) touches; returns the BLP bytes"""
    ch = np.any(new != img, -1)
    ys, xs = np.nonzero(ch)
    box = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
    # write level 0 and every mip level (downscaled from the new level 0, only inside the scaled box)
    b.replace_region(0, new, box)
    cur = new
    for lv in b.levels[1:]:
        w, h = b.dims(lv)
        cur = np.asarray(Image.fromarray(cur).resize((w, h), Image.BOX))
        orig = b.level_image(lv)
        s = 2 ** lv
        bx = (box[0] // s - 2, box[1] // s - 2, -(-box[2] // s) + 2, -(-box[3] // s) + 2)
        bx = (max(0, bx[0]), max(0, bx[1]), min(w, bx[2]), min(h, bx[3]))
        merged = orig.copy()
        merged[bx[1]:bx[3], bx[0]:bx[2]] = cur[bx[1]:bx[3], bx[0]:bx[2]]
        b.replace_region(lv, merged, bx)
        cur = merged
    return bytes(b.data)


SPLASH_BLP = '/mnt/e/Bronzebeard/work/z03/fromA/Interface/GLUES/loading.blp'
SPLASH_LOGO_BOX = (36, 6, 476, 272)     # Project Ascension plaque in loading.blp (alpha bbox, measured, + margin)


def splash(emblem):
    r"""Interface\GLUES\loading.blp (the start-up picture, 1024x1024 DXT1 with mips): the plaque in its top-left
    corner is filled from the sky around it and the Atherion emblem goes on top; only touched blocks are re-encoded"""
    b = Blp(open(SPLASH_BLP, 'rb').read())
    img = b.level_image(0)
    x0, y0, x1, y1 = SPLASH_LOGO_BOX
    t = np.asarray(Image.fromarray(plaque_template().astype(np.uint8) * 255).resize((x1 - x0, y1 - y0), Image.BILINEAR)) > 32
    mask = np.zeros(img.shape[:2], bool)
    mask[y0:y1, x0:x1] = t
    mask = ndimage.binary_dilation(mask, iterations=8)
    new = fill_from_surroundings(img, mask)
    place_emblem(new, emblem, (x0 + x1) // 2, aspect=4 / 3)              # same geometry as the loading screens
    ch = np.any(new != img, -1)
    ys, xs = np.nonzero(ch)
    box = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
    b.replace_region(0, new, box)
    cur = new
    for lv in b.levels[1:]:
        w, h = b.dims(lv)
        cur = np.asarray(Image.fromarray(cur).resize((w, h), Image.BOX))
        orig = b.level_image(lv)
        sc = 2 ** lv
        bx = (max(0, box[0] // sc - 2), max(0, box[1] // sc - 2), min(w, -(-box[2] // sc) + 2), min(h, -(-box[3] // sc) + 2))
        merged = orig.copy()
        merged[bx[1]:bx[3], bx[0]:bx[2]] = cur[bx[1]:bx[3], bx[0]:bx[2]]
        b.replace_region(lv, merged, bx)
        cur = merged
    return bytes(b.data)


def emblem_rgba():
    emblem = load_rgba_png(EMBLEM_PNG)
    ys, xs = np.nonzero(emblem[:, :, 3] > 8)
    return np.ascontiguousarray(emblem[ys.min():ys.max() + 1, xs.min():xs.max() + 1])


def screen_names():
    return sorted(os.listdir(SCREENS_DIR))


def process_all(names=None, log=print):
    names = names or screen_names()
    tmpl = plaque_template()
    banners = clean_banners(screen_names(), tmpl)
    for size, (_, _, bottom, n) in banners.items():
        log(f'banner {size[0]}x{size[1]} block {size[2]} B: {n} screens, banner bottom row {bottom}')
    emblem = emblem_rgba()
    out = {}
    for n in names:
        data, info = process(n, banners, tmpl, emblem)
        out[n] = (data, info)
    placements = logo_samples(out, tmpl)
    shapes = {}
    for k, v in placements.items():
        shapes[k] = sorted({(pl[2], pl[3], pl[1]) for pl, _, _, _ in v})
    for n in names:                                  # second pass: standard placements for the screens left over
        if not out[n][0]:
            data, info = process(n, banners, tmpl, emblem, placements, shapes)
            if data:
                info['placement'] = True
                out[n] = (data, info)
    return out


if __name__ == '__main__':
    if len(sys.argv) >= 3 and sys.argv[1] == 'splash':
        os.makedirs(sys.argv[2], exist_ok=True)
        b = Blp(splash(emblem_rgba()))
        Image.fromarray(b.level_image(0)).convert('RGB').save(os.path.join(sys.argv[2], 'loading.after.png'))
    elif len(sys.argv) >= 3 and sys.argv[1] == 'preview':
        od = sys.argv[2]; os.makedirs(od, exist_ok=True)
        names = sys.argv[3:] or None
        res = process_all(names)
        for n, (data, info) in res.items():
            print(n, info)
            if data:
                b = Blp(data)
                Image.fromarray(b.level_image(0)).convert('RGB').save(os.path.join(od, n + '.after.png'))
                Image.fromarray(b.level_image(1)).convert('RGB').save(os.path.join(od, n + '.mip1.png'))
    else:
        sys.exit(__doc__)
