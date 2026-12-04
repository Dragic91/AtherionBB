"""The sky's textures, resampled for the dome they stretch over: Data/Atherion/retail-sky-resampled.MPQ. No file here holds more than its source: UPSCALED, never "4K detail".

  python -I tools/retail_sky_hd.py plan <audit.json> <plan.json>       which texture to what size, each scene's memory (client/Tools/Parity/rendering/sky_audit.py writes audit.json)
  python -I tools/retail_sky_hd.py build <plan.json> <folder> [--only substring] [--check] [--part 1/4]
  python -I tools/retail_sky_hd.py pack <folder> <archive>
  python -I tools/retail_sky_hd.py bodies <archive>                     the sun, the moons, their glares: Data/Atherion/retail-sky-planets.MPQ

Retail's own files are the same size as these but for the 30 that sky_models.py named (docs/verification/SKY.md): its largest sky texture is 2048. A sky bowl's 512 texels cross a third of a sphere, so at 1920 by 1080 a
texel covers up to 20 pixels, a DXT block 80, and DXT's steps at the block's edge are what shows: every block is a flat cell with a kink at its border. Hence, in this order:

1. decode mip 0, take the steps off the blocks' edges where the image around them is smooth (a weak deblocking filter, its step limited: true edges stay);
2. resample in linear light, colour and alpha each on its own, as the GPU filters a texture whose colour is not premultiplied and as these files keep colour under alpha 0 (orgri_cloud06: 215 of blue where alpha is 0, a premultiplied pass left 80): a monotone cubic through the texels, wrapped as M2Shared binds it: so no ring, and the mean stays;
3. mips by a 2 by 2 box likewise, down to 1 by 1;
   a file whose mean colour moves more than 1.5 codes that way (a contrasty cloud: a mean of linear values is brighter than a mean of encoded ones, and the engine blends encoded values) goes through 2 and 3 in encoded values instead;
4. BC7 mode 6: one line of 16 levels in RGBA, 7 + 1 bits an endpoint, 16 bytes a block as DXT5. Mode 6 has no 5:6:5 steps: a slow gradient is what it is best at.

The loader takes these as DXT5 (the same 16 bytes a block, the same sizes, header enc 2 alpha type 7); CGxTexFlags' m_bc7 tells CGxDeviceD3d11::ITexCreate to make the texture BC7. They sit at HD\\<the model's path>, the
originals stay. M2Shared takes one for a sky model where the device has BC7 and skyHdTextures is on: so the failure path is the original file. Where:

- a texture on under half a steradian of dome is left: it never fills a screen;
- the size is the smallest that gives a texel a pixel at 1920 wide, 4096 at the most, smaller if the image is so smooth that bilinear from the smaller size is under half a code from the ideal;
- each scene's sum is held to BUDGET by giving back the textures that lose least.
"""
import io
import json
import math
import os
import struct
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, 'E:/WOW FRESH AZEROTH CORE SERVER/AtherionWoW/pipeline/tools')  # StormLib.dll is built there
import storm  # noqa: E402

DATA = 'E:/WOW FRESH AZEROTH CORE SERVER/Azeroth Core Client/Data/'
BUDGET_MB = 96.0
MAX_SIDE = 4096
HD_ROOT = "HD\\"
LEAST_DOME = 0.5


def mip_bytes(w, h):
    total = 0
    while True:
        total += max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * 16
        if w == 1 and h == 1:
            return total
        w = max(1, w // 2)
        h = max(1, h // 2)


def order():
    import glob
    atherion = sorted(glob.glob(DATA + 'Atherion/*.MPQ'), key=lambda p: os.path.basename(p).lower(), reverse=True)
    atherion = [p for p in atherion if 'retail-sky-hd' not in p.lower()]
    sorted0 = sorted(glob.glob(DATA + 'patch-?.MPQ') + glob.glob(DATA + 'enUS/patch-enUS-?.MPQ'), key=lambda p: os.path.relpath(p, DATA).lower(), reverse=True)
    pass1 = [DATA + 'patch.MPQ', DATA + 'enUS/patch-enUS.MPQ']
    base = [DATA + n for n in ('expansion.MPQ', 'lichking.MPQ', 'common.MPQ', 'common-2.MPQ')] + [DATA + 'enUS/' + n for n in ('locale-enUS.MPQ', 'expansion-locale-enUS.MPQ', 'lichking-locale-enUS.MPQ')]
    return atherion + sorted0 + pass1 + [p for p in base if os.path.exists(p)]


# ---------------------------------------------------------------------------------------------
# image

def srgb_to_linear(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(c):
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1.0 / 2.4) - 0.055)


def decode(data):
    return np.asarray(Image.open(io.BytesIO(data)).convert("RGBA"), dtype=np.float32) / 255.0


def deblock(img):
    """A weak filter across each 4th column and row: 3 (q0 - p0) - (q1 - p1), an eighth of it, limited; where the step is larger than LIMIT, an edge of the picture, nothing"""
    limit = 12.0 / 255.0
    out = img.copy()
    for axis in (1, 0):
        size = out.shape[axis]
        if size < 8:
            continue
        p0 = np.arange(3, size - 1, 4)
        q0 = p0 + 1
        p1 = p0 - 1
        q1 = (q0 + 1) % size
        take = lambda i: np.take(out, i, axis=axis)
        a, b, c, d = take(p1), take(p0), take(q0), take(q1)
        delta = (3.0 * (c - b) - (d - a)) / 8.0
        gate = np.abs(c - b) < limit
        delta = np.where(gate, np.clip(delta, -limit, limit), 0.0)
        shape = [1, 1, 1]
        index_b = [slice(None)] * 3
        index_c = [slice(None)] * 3
        index_a = [slice(None)] * 3
        index_d = [slice(None)] * 3
        index_b[axis] = p0
        index_c[axis] = q0
        index_a[axis] = p1
        index_d[axis] = q1
        out[tuple(index_b)] = np.clip(b + delta, 0.0, 1.0)
        out[tuple(index_c)] = np.clip(c - delta, 0.0, 1.0)
        out[tuple(index_a)] = np.clip(a + delta * 0.375, 0.0, 1.0)
        out[tuple(index_d)] = np.clip(d - delta * 0.375, 0.0, 1.0)
    return out


def to_linear(img):
    out = img.copy()
    out[..., :3] = srgb_to_linear(img[..., :3])
    return out


def to_encoded(img):
    return np.concatenate([linear_to_srgb(img[..., :3]), np.clip(img[..., 3:4], 0.0, 1.0)], axis=2).astype(np.float32)


def resample_axis(img, size, axis):
    """To size along axis, wrapped, by a monotone cubic (Fritsch and Butland's slopes): through every source texel, inside the two about each result, so no ring and no black level clipped
    (Mitchell's negative lobes, clamped, raised a sparse cloud's mean by 19 codes). A Hermite spline's integral over a wrapped row is the samples' mean: the mean stays."""
    source = img.shape[axis]
    if source == size:
        return img
    img = np.moveaxis(img, axis, 0)
    before = img - np.roll(img, 1, axis=0)
    after = np.roll(img, -1, axis=0) - img
    same = before * after > 0.0
    slope = np.where(same, 2.0 * before * after / np.where(same, before + after, 1.0), 0.0).astype(np.float32)
    del before, after, same
    positions = (np.arange(size) + 0.5) * source / size - 0.5
    base = np.floor(positions).astype(np.int64)
    f = (positions - base).astype(np.float32).reshape((-1,) + (1,) * (img.ndim - 1))
    f2 = f * f
    f3 = f2 * f
    near = base % source
    far = (base + 1) % source
    out = (2.0 * f3 - 3.0 * f2 + 1.0) * img[near] + (f3 - 2.0 * f2 + f) * slope[near] + (-2.0 * f3 + 3.0 * f2) * img[far] + (f3 - f2) * slope[far]
    return np.moveaxis(out.astype(np.float32), 0, axis)


def resize(img, width, height):
    # a channel at a time: a 4096 image takes 256 MiB, the job stays under a gigabyte
    out = np.zeros((height, width, img.shape[2]), dtype=np.float32)
    for c in range(img.shape[2]):
        out[..., c] = resample_axis(resample_axis(img[..., c:c + 1], width, 1), height, 0)[..., 0]
    return out


def half(img):
    h, w = img.shape[:2]
    out = img
    if w > 1:
        out = (out[:, 0:w // 2 * 2:2] + out[:, 1:w // 2 * 2:2]) * 0.5
    if h > 1:
        out = (out[0:h // 2 * 2:2] + out[1:h // 2 * 2:2]) * 0.5
    return out


def bilinear_error(img, display):
    """The largest bilinear step from the ideal at a display size, codes of the 99.9th percentile; premultiplied linear in, gamma compared"""
    h, w = img.shape[:2]
    if display[0] <= w:
        return 0.0
    ideal = to_encoded(resize(img, display[0], display[1]))
    # the GPU's bilinear at those positions
    y = (np.arange(display[1]) + 0.5) * h / display[1] - 0.5
    x = (np.arange(display[0]) + 0.5) * w / display[0] - 0.5
    y0 = np.floor(y).astype(np.int64)
    x0 = np.floor(x).astype(np.int64)
    fy = (y - y0).reshape(-1, 1, 1).astype(np.float32)
    fx = (x - x0).reshape(1, -1, 1).astype(np.float32)
    row0 = img[y0 % h]
    row1 = img[(y0 + 1) % h]
    top = row0[:, x0 % w] * (1 - fx) + row0[:, (x0 + 1) % w] * fx
    bottom = row1[:, x0 % w] * (1 - fx) + row1[:, (x0 + 1) % w] * fx
    plain = to_encoded(top * (1 - fy) + bottom * fy)
    return float(np.percentile(np.abs(plain - ideal).max(axis=2), 99.9)) * 255.0


# ---------------------------------------------------------------------------------------------
# BC7 mode 6

WEIGHTS = np.array([0, 4, 9, 13, 17, 21, 26, 30, 34, 38, 43, 47, 51, 55, 60, 64], dtype=np.float32) / 64.0
CUTS = (WEIGHTS[1:] + WEIGHTS[:-1]) * 0.5


def fit(blocks):
    """blocks: n, 16, 4 in codes. Endpoints n, 2, 4 in codes, indices n, 16"""
    mean = blocks.mean(axis=1, keepdims=True)
    d = blocks - mean
    cov = np.einsum('nij,nik->njk', d, d)
    axis = np.tile(np.array([0.577, 0.577, 0.577, 0.1], dtype=np.float32), (len(blocks), 1))
    for _ in range(6):
        axis = np.einsum('njk,nk->nj', cov, axis)
        norm = np.linalg.norm(axis, axis=1, keepdims=True)
        axis = np.where(norm > 1e-6, axis / np.maximum(norm, 1e-6), np.array([0.577, 0.577, 0.577, 0.1], dtype=np.float32))
    t = np.einsum('nij,nj->ni', d, axis)
    low = t.min(axis=1)
    high = t.max(axis=1)
    e0 = mean[:, 0, :] + axis * low[:, None]
    e1 = mean[:, 0, :] + axis * high[:, None]
    span = np.maximum(high - low, 1e-6)
    index = None
    for _ in range(2):
        along = np.clip((t - low[:, None]) / span[:, None], 0.0, 1.0)
        index = np.searchsorted(CUTS, along)
        w = WEIGHTS[index]
        # least squares for the two ends, whatever line they then make
        a = (1.0 - w)
        aa = (a * a).sum(axis=1)
        ww = (w * w).sum(axis=1)
        aw = (a * w).sum(axis=1)
        ap = np.einsum('ni,nij->nj', a, blocks)
        wp = np.einsum('ni,nij->nj', w, blocks)
        det = aa * ww - aw * aw
        ok = np.abs(det) > 1e-3
        e0 = np.where(ok[:, None], (ww[:, None] * ap - aw[:, None] * wp) / np.where(ok, det, 1.0)[:, None], e0)
        e1 = np.where(ok[:, None], (aa[:, None] * wp - aw[:, None] * ap) / np.where(ok, det, 1.0)[:, None], e1)
        e0 = np.clip(e0, 0.0, 255.0)
        e1 = np.clip(e1, 0.0, 255.0)
        line = e1 - e0
        length = np.maximum((line * line).sum(axis=1), 1e-6)
        along = np.clip(np.einsum('nij,nj->ni', blocks - e0[:, None, :], line) / length[:, None], 0.0, 1.0)
        t = along
        low = np.zeros(len(blocks), dtype=np.float32)
        span = np.ones(len(blocks), dtype=np.float32)
    index = np.searchsorted(CUTS, t)
    return e0, e1, index


def quantize(end):
    """7 bits and the one p bit that loses least for all four channels. value = q << 1 | p"""
    best = None
    for p in (0, 1):
        q = np.clip(np.round((end - p) / 2.0), 0, 127)
        error = (((q * 2 + p) - end) ** 2).sum(axis=1)
        if best is None:
            best = (q.copy(), np.zeros(len(end), dtype=np.uint8), error)
        else:
            take = error < best[2]
            best = (np.where(take[:, None], q, best[0]), np.where(take, 1, best[1]).astype(np.uint8), np.where(take, error, best[2]))
    return best[0].astype(np.uint32), best[1]


def encode_mode6(rgba):
    """rgba: h, w, 4 in 0..1; 16 bytes a block, n, 16"""
    h, w = rgba.shape[:2]
    bw = max(1, (w + 3) // 4)
    bh = max(1, (h + 3) // 4)
    # blocks past the image's edge take its last pixel
    padded = rgba
    if w % 4 or h % 4:
        padded = np.pad(rgba, ((0, bh * 4 - h), (0, bw * 4 - w), (0, 0)), mode='edge')
    data = np.round(padded * 255.0).astype(np.uint8).reshape(bh, 4, bw, 4, 4).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 4)
    out = np.zeros((len(data), 16), dtype=np.uint8)
    for start in range(0, len(data), 1 << 16):
        chunk = data[start:start + (1 << 16)].astype(np.float32)
        e0, e1, index = fit(chunk)
        q0, p0 = quantize(e0)
        q1, p1 = quantize(e1)
        # the first index's top bit is implied 0
        swap = index[:, 0] >= 8
        q0, q1 = np.where(swap[:, None], q1, q0), np.where(swap[:, None], q0, q1)
        p0, p1 = np.where(swap, p1, p0), np.where(swap, p0, p1)
        index = np.where(swap[:, None], 15 - index, index).astype(np.uint64)
        low = np.full(len(chunk), 1 << 6, dtype=np.uint64)     # mode 6
        shift = 7
        for channel in range(4):
            low |= q0[:, channel].astype(np.uint64) << np.uint64(shift)
            low |= q1[:, channel].astype(np.uint64) << np.uint64(shift + 7)
            shift += 14
        low |= p0.astype(np.uint64) << np.uint64(63)
        high = p1.astype(np.uint64)
        bit = 1
        high |= index[:, 0] << np.uint64(bit)
        bit += 3
        for i in range(1, 16):
            high |= index[:, i] << np.uint64(bit)
            bit += 4
        out[start:start + len(chunk), 0:8] = np.frombuffer(low.astype('<u8').tobytes(), dtype=np.uint8).reshape(-1, 8)
        out[start:start + len(chunk), 8:16] = np.frombuffer(high.astype('<u8').tobytes(), dtype=np.uint8).reshape(-1, 8)
    return out.tobytes()


def decode_mode6(data, w, h):
    """The check: bytes back to h, w, 4 codes"""
    bw = max(1, (w + 3) // 4)
    bh = max(1, (h + 3) // 4)
    raw = np.frombuffer(data, dtype=np.uint8).reshape(-1, 16)
    low = np.frombuffer(raw[:, :8].tobytes(), dtype='<u8')
    high = np.frombuffer(raw[:, 8:].tobytes(), dtype='<u8')
    ends = []
    shift = 7
    for channel in range(4):
        ends.append(((low >> np.uint64(shift)) & np.uint64(127)).astype(np.int32))
        ends.append(((low >> np.uint64(shift + 7)) & np.uint64(127)).astype(np.int32))
        shift += 14
    p0 = ((low >> np.uint64(63)) & np.uint64(1)).astype(np.int32)
    p1 = (high & np.uint64(1)).astype(np.int32)
    e0 = np.stack([ends[c * 2] * 2 + p0 for c in range(4)], axis=1)
    e1 = np.stack([ends[c * 2 + 1] * 2 + p1 for c in range(4)], axis=1)
    index = np.zeros((len(raw), 16), dtype=np.int32)
    bit = 1
    index[:, 0] = ((high >> np.uint64(bit)) & np.uint64(7)).astype(np.int32)
    bit += 3
    for i in range(1, 16):
        index[:, i] = ((high >> np.uint64(bit)) & np.uint64(15)).astype(np.int32)
        bit += 4
    table = np.array([0, 4, 9, 13, 17, 21, 26, 30, 34, 38, 43, 47, 51, 55, 60, 64])
    wv = table[index][:, :, None]
    px = ((64 - wv) * e0[:, None, :] + wv * e1[:, None, :] + 32) >> 6
    return px.reshape(bh, bw, 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(bh * 4, bw * 4, 4)[:h, :w].astype(np.uint8)


def blp(width, height, mips):
    offsets = []
    sizes = []
    at = 1172
    for data in mips:
        offsets.append(at)
        sizes.append(len(data))
        at += len(data)
    header = b"BLP2" + struct.pack("<I", 1) + bytes([2, 8, 7, 1]) + struct.pack("<II", width, height)
    header += struct.pack("<16I", *(offsets + [0] * (16 - len(offsets))))
    header += struct.pack("<16I", *(sizes + [0] * (16 - len(sizes))))
    return header + bytes(1172 - len(header)) + b"".join(mips)


def build_one(data, width, height, check=False):
    """A texture's bytes, to the size: the BLP's bytes, how far BC7 lands from the image, how far the mean moved, the light it was done in"""
    source = decode(data)
    deblocked = deblock(source)
    want = deblocked[..., :3].reshape(-1, 3).mean(axis=0) * 255.0
    linear = to_linear(deblocked)
    if width != source.shape[1] or height != source.shape[0]:
        linear = resize(linear, width, height)
    moved = float(np.abs(to_encoded(linear)[..., :3].reshape(-1, 3).mean(axis=0) * 255.0 - want).max())
    light = "linear"
    encode = to_encoded
    if moved > 1.5:
        light = "encoded"
        linear = deblocked if width == source.shape[1] and height == source.shape[0] else resize(deblocked, width, height)
        encode = lambda image: np.clip(image, 0.0, 1.0).astype(np.float32)
        moved = float(np.abs(encode(linear)[..., :3].reshape(-1, 3).mean(axis=0) * 255.0 - want).max())
    level = linear
    del linear, source
    mips = []
    worst = 0.0
    while True:
        image = encode(level)
        encoded = encode_mode6(image)
        mips.append(encoded)
        if check and not worst:
            back = decode_mode6(encoded, image.shape[1], image.shape[0]).astype(np.float32)
            worst = float(np.percentile(np.abs(back - image * 255.0), 99.9))
        if level.shape[0] == 1 and level.shape[1] == 1:
            break
        level = half(level)
    return blp(width, height, mips), worst, moved, light


def chain():
    return storm.Chain(order())


# The sun, the moons and their glares: retail's files (0x1005c0730: 186220, 4629581, 4629582, glares 186221, 186182) at the names DNPlanet and DNGlare open, in BGRA as retail keeps the two moons, mips made here: retail's
# sun is 128 DXT3, 16 steps of alpha on its rim, its moon glare 64: both resampled as above. The rest of the size stays retail's.
BODIES = {"Textures\\sunCenter.blp": (186220, 512), "Textures\\moon.blp": (4629581, 0), "Textures\\moon02.blp": (4629582, 0), "Textures\\sunGlare.blp": (186221, 0), "Textures\\moonGlare.blp": (186182, 256)}


def raw_blp(rgba_mips):
    h, w = rgba_mips[0].shape[:2]
    mips = [m[..., [2, 1, 0, 3]].tobytes() for m in rgba_mips]
    offsets = []
    sizes = []
    at = 1172
    for data in mips:
        offsets.append(at)
        sizes.append(len(data))
        at += len(data)
    header = b"BLP2" + struct.pack("<I", 1) + bytes([3, 8, 8, 1]) + struct.pack("<II", w, h)
    header += struct.pack("<16I", *(offsets + [0] * (16 - len(offsets))))
    header += struct.pack("<16I", *(sizes + [0] * (16 - len(sizes))))
    return header + bytes(1172 - len(header)) + b"".join(mips)


def bodies(archive):
    import retail_cdn
    retail_cdn.fetch([v[0] for v in BODIES.values()], lenient=True)
    files = []
    for name, (fdid, side) in BODIES.items():
        data = open(retail_cdn.path(fdid), "rb").read()
        if data[8] == 3:
            w, h = struct.unpack_from("<II", data, 12)
            at = struct.unpack_from("<I", data, 20)[0]
            source = np.frombuffer(data, dtype=np.uint8, count=w * h * 4, offset=at).reshape(h, w, 4)[..., [2, 1, 0, 3]].astype(np.float32) / 255.0
        else:
            source = decode(data)
            source = deblock(source)
        level = to_linear(source)
        if side:
            level = resize(level, side, side)
        mips = []
        while True:
            mips.append((to_encoded(level) * 255.0 + 0.5).astype(np.uint8))
            if level.shape[0] == 1 and level.shape[1] == 1:
                break
            level = half(level)
        blob = raw_blp(mips)
        a = mips[0][..., 3].astype(np.float32)
        row = a[a.shape[0] // 2]
        print(name, source.shape[1], "->", mips[0].shape[1], "%.1f MiB" % (len(blob) / 1048576.0), "alpha on the middle row: over 127 from", int(np.argmax(row > 127)), "to", int(len(row) - np.argmax(row[::-1] > 127)), "of", len(row), "max", row.max(), "colour where seen", mips[0][a > 200][:, :3].mean(axis=0).round(1) if (a > 200).any() else None)
        files.append((name, blob))
    storm.write_archive(archive, files)


def plan(audit_path, out_path):
    audit = json.load(open(audit_path))
    tex = audit["textures"]
    ch = chain()
    todo = {}
    # texture: how much dome and how fine at its largest use
    for model in audit["models"]:
        for b in model["batches"]:
            name = (b.get("texture") or "").lower()
            if "tpp1080p" not in b or name not in tex or "w" not in tex[name]:
                continue
            if b.get("omega", 0.0) < LEAST_DOME or b["tpp1080p"] >= 1.0:
                continue
            row = todo.setdefault(name, {"name": tex[name]["name"], "w": tex[name]["w"], "h": tex[name]["h"], "tpp": 9.0, "omega": 0.0})
            row["tpp"] = min(row["tpp"], max(b["tpp1080p"], 1e-3))
            row["omega"] = max(row["omega"], b.get("omega", 0.0))
    print("textures under a texel a pixel on half a steradian or more:", len(todo), flush=True)
    for at, (name, row) in enumerate(sorted(todo.items())):
        data = ch.read(row["name"])
        side = max(row["w"], row["h"])
        want = side
        while want < MAX_SIDE and side / row["tpp"] > want:
            want *= 2
        image = to_linear(deblock(decode(data)))
        aspect = row["h"] / row["w"]
        # what bilinear from each smaller size misses at the wanted size's worth of pixels, 512 by 512 of it: that much of the image is enough to rank
        crop = image[:min(image.shape[0], 256), :min(image.shape[1], 256)]
        factor = want / side
        pick = want
        size = side
        errors = {}
        while size <= want:
            scaled = resize(crop, max(1, int(crop.shape[1] * size / side)), max(1, int(crop.shape[0] * size / side)))
            target = (max(1, int(crop.shape[1] * factor * 2)), max(1, int(crop.shape[0] * factor * 2)))
            target = (min(target[0], 1024), min(target[1], 1024))
            errors[size] = round(bilinear_error(scaled, target), 3)
            if errors[size] < 0.5:
                pick = size
                break
            size *= 2
        row["want"] = want
        row["pick"] = pick
        row["errors"] = errors
        print("%3d %-60s %4d tpp %.3f om %.1f want %d pick %d %s" % (at, row["name"][-60:], side, row["tpp"], row["omega"], want, pick, errors), flush=True)
    # each scene to the budget: the textures that lose least give back first
    scenes = {}
    for model in audit["models"]:
        names = {(b.get("texture") or "").lower() for b in model["batches"]}
        scenes[model["model"]] = sorted(names & set(todo))
    def mb(row):
        return mip_bytes(row["pick"], max(1, int(row["pick"] * row["h"] / row["w"]))) / 1048576.0
    # each texture's size must hold for every scene it shows in, a texture only comes down
    changed = True
    while changed:
        changed = False
        for model, names in scenes.items():
            total = sum(mb(todo[n]) for n in names)
            while total > BUDGET_MB:
                candidates = [todo[n] for n in names if todo[n]["pick"] > max(todo[n]["w"], todo[n]["h"])]
                if not candidates:
                    break
                row = max(candidates, key=lambda r: (r["pick"] * r["tpp"]) / max(r["w"], r["h"]))
                row["pick"] //= 2
                changed = True
                total = sum(mb(todo[n]) for n in names)
    keep = {n: r for n, r in todo.items() if r["pick"] > max(r["w"], r["h"]) or (tex[n].get("block") or 0) >= 2.0}
    counts = {}
    for r in keep.values():
        counts[r["pick"]] = counts.get(r["pick"], 0) + 1
    print("files", len(keep), "by long side", sorted(counts.items()), "archive MiB", round(sum(mb(r) for r in keep.values())))
    worst = sorted(((sum(mb(keep[n]) for n in names if n in keep), m) for m, names in scenes.items()), reverse=True)[:6]
    print("worst scenes MiB", [(round(a), b[-30:]) for a, b in worst], flush=True)
    json.dump({"todo": keep, "scenes": scenes}, open(out_path, "w"), indent=0)


def build(plan_path, folder):
    """Each file into a folder, those there left: the textures take minutes, --part 1/4 for one process of four, below normal priority: the machine is shared"""
    import ctypes
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
    p = json.load(open(plan_path))
    ch = chain()
    only = sys.argv[sys.argv.index("--only") + 1].lower() if "--only" in sys.argv else None
    check = "--check" in sys.argv
    part = sys.argv[sys.argv.index("--part") + 1].split("/") if "--part" in sys.argv else ("1", "1")
    os.makedirs(folder, exist_ok=True)
    for at, (name, row) in enumerate(sorted(p["todo"].items())):
        if only and only not in name:
            continue
        if at % int(part[1]) != int(part[0]) - 1:
            continue
        path = os.path.join(folder, name.replace("\\", "#").replace("/", "#"))
        if os.path.exists(path) and not check:
            continue
        data = ch.read(row["name"])
        if row["w"] > row["h"]:
            width, height = row["pick"], max(1, int(row["pick"] * row["h"] / row["w"]))
        else:
            height, width = row["pick"], max(1, int(row["pick"] * row["w"] / row["h"]))
        blob, worst, moved, light = build_one(data, width, height, check)
        with open(path + ".tmp", "wb") as f:
            f.write(blob)
        os.replace(path + ".tmp", path)
        print("%3d %-60s %dx%d %.1f MiB mean moved %.2f, %s %s" % (at, row["name"][-60:], width, height, len(blob) / 1048576.0, moved, light, ("bc7 p99.9 %.1f codes" % worst) if check else ""), flush=True)


def pack(folder, archive):
    files = []
    total = 0
    for name in sorted(os.listdir(folder)):
        if name.endswith(".tmp"):
            continue
        with open(os.path.join(folder, name), "rb") as f:
            blob = f.read()
        files.append((HD_ROOT + name.replace("#", "\\"), blob))
        total += len(blob)
    storm.write_archive(archive, files)
    print("files", len(files), "MiB", round(total / 1048576.0))


if __name__ == "__main__":
    if sys.argv[1] == "plan":
        plan(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == "build":
        build(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == "pack":
        pack(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == "bodies":
        bodies(sys.argv[2])
