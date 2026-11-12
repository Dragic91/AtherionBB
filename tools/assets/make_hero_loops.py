#!/usr/bin/env python3
"""Cut seamless, silent hero loops from the client's cinematics (D-032: outputs are private, never commit/publish).

Reads Data/enUS/Interface/Cinematics/*.avi from the client READ-ONLY (loose files, MPEG-4 ASP 1024 px, 24 fps).
For each line of hero-loops.list:
  1. trims the listed segments (frame-accurate), joins them with 0.6 s dissolves -> lossless intermediate;
  2. closes the loop: the tail dissolves (1.0 s) into the head, so the last frame flows into the first;
  3. light denoise (hqdn3d) of the MPEG-4 blocking, Lanczos scale to 1280 and 1920 wide (UPSCALED: the source is
     1024 px wide; noted in the catalog), mild unsharp;
  4. encodes WebM VP9 and MP4 H.264 (yuv420p, +faststart, no audio), raising CRF until each file is <= --max-mb;
  5. writes poster frames (JPG + WebP, 1920 and 1280) and loops.json (timestamps, sizes, CRF).

Usage (WSL, needs ffmpeg + ffprobe):
  python3 -I make_hero_loops.py --client /mnt/e/Bronzebeard/game/client --list hero-loops.list \
      --out /mnt/e/Bronzebeard/assets-private/video [--only name,name] [--max-mb 6]
"""
import argparse, json, os, shutil, subprocess, sys, tempfile

CINE = os.path.join("Data", "enUS", "Interface", "Cinematics")
XF_JOIN, XF_LOOP = 0.6, 1.0
WIDTHS = (1280, 1920)


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit("ffmpeg failed:\n" + " ".join(cmd) + "\n" + r.stderr[-3000:])
    return r


def probe_dur(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", path]).stdout
    return float(out.strip())


def fps_of(path):
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate",
               "-of", "default=nw=1:nk=1", path]).stdout.strip()
    n, d = out.split("/")
    return n + "/" + d


def read_list(path):
    rows = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            name, clip, segs, use = [c.strip() for c in line.split("|", 3)]
            seglist = [tuple(float(x) for x in s.split("-")) for s in segs.split("+")]
            rows.append({"name": name, "clip": clip, "segments": seglist, "use": use})
    return rows


def lossless(out):
    return ["-an", "-c:v", "libx264", "-qp", "0", "-preset", "ultrafast", "-pix_fmt", "yuv420p", out]


def build_intermediate(src, segs, fps, work):
    """Segments -> one stream with dissolves between them -> loop closure."""
    ins, parts = [], []
    for i, (a, b) in enumerate(segs):
        ins += ["-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", src]
        parts.append(f"[{i}:v]fps={fps},settb=AVTB,setpts=PTS-STARTPTS,format=yuv420p[s{i}]")
    graph, last, length = parts, "s0", segs[0][1] - segs[0][0]
    for i in range(1, len(segs)):
        off = length - XF_JOIN
        graph.append(f"[{last}][s{i}]xfade=transition=fade:duration={XF_JOIN}:offset={off:.3f}[j{i}]")
        last, length = f"j{i}", off + (segs[i][1] - segs[i][0])
    joined = os.path.join(work, "joined.mkv")
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", *ins, "-filter_complex", ";".join(graph), "-map", f"[{last}]",
         *lossless(joined)])
    T = probe_dur(joined)
    # Loop closure: A = [F, T], B = [0, F]; xfade A->B over the last F seconds; length T - F.
    loop = os.path.join(work, "loop.mkv")
    g = (f"[0:v]split[x][y];[x]trim=start={XF_LOOP},setpts=PTS-STARTPTS[a];"
         f"[y]trim=end={XF_LOOP},setpts=PTS-STARTPTS[b];"
         f"[a][b]xfade=transition=fade:duration={XF_LOOP}:offset={T - 2 * XF_LOOP:.3f}[o]")
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", joined, "-filter_complex", g, "-map", "[o]", *lossless(loop)])
    return loop


def vf(width):
    return (f"hqdn3d=1.5:1.5:4:4,scale={width}:-2:flags=lanczos+accurate_rnd+full_chroma_int,"
            f"unsharp=5:5:0.35:5:5:0,format=yuv420p")


def encode(loop, dest, width, kind, max_bytes):
    crf = 31 if kind == "webm" else 21
    while True:
        if kind == "webm":
            codec = ["-c:v", "libvpx-vp9", "-b:v", "0", "-crf", str(crf), "-row-mt", "1", "-deadline", "good",
                     "-cpu-used", "2", "-tile-columns", "2", "-g", "240", "-pass"]
            log = dest + ".2pass"
            base = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", loop, "-vf", vf(width), "-an"]
            run(base + codec + ["1", "-passlogfile", log, "-f", "null", "/dev/null"])
            run(base + codec + ["2", "-passlogfile", log, dest])
            for f in os.listdir(os.path.dirname(dest)):
                if f.startswith(os.path.basename(log)):
                    os.remove(os.path.join(os.path.dirname(dest), f))
        else:
            run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", loop, "-vf", vf(width), "-an", "-c:v", "libx264",
                 "-preset", "slow", "-crf", str(crf), "-profile:v", "high", "-level", "4.1", "-tune", "film",
                 "-g", "48", "-movflags", "+faststart", dest])
        size = os.path.getsize(dest)
        if size <= max_bytes or crf >= (50 if kind == "webm" else 35):
            return crf, size
        crf += 2


def posters(loop, outdir, name, at):
    res = {}
    for w in WIDTHS:
        jpg = os.path.join(outdir, f"{name}-poster-{w}.jpg")
        run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", f"{at:.3f}", "-i", loop, "-frames:v", "1",
             "-vf", vf(w).replace(",format=yuv420p", ""), "-q:v", "2", jpg])
        webp = jpg[:-4] + ".webp"
        run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", jpg, "-c:v", "libwebp", "-quality", "86", webp])
        res[w] = {"jpg": os.path.basename(jpg), "webp": os.path.basename(webp),
                  "jpg_bytes": os.path.getsize(jpg), "webp_bytes": os.path.getsize(webp)}
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--client", required=True)
    ap.add_argument("--list", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", default="")
    ap.add_argument("--max-mb", type=float, default=6.0)
    args = ap.parse_args()
    only = {x for x in args.only.split(",") if x}
    os.makedirs(args.out, exist_ok=True)
    mpath = os.path.join(args.out, "loops.json")
    manifest = json.load(open(mpath)) if os.path.exists(mpath) else {}
    max_bytes = int(args.max_mb * 1000 * 1000)
    for row in read_list(args.list):
        if only and row["name"] not in only:
            continue
        src = os.path.join(args.client, CINE, row["clip"] + ".avi")
        work = tempfile.mkdtemp(prefix="bb-loop-")
        try:
            fps = fps_of(src)
            loop = build_intermediate(src, row["segments"], fps, work)
            dur = probe_dur(loop)
            files = {}
            for w in WIDTHS:
                for kind in ("webm", "mp4"):
                    dest = os.path.join(args.out, f"{row['name']}-{w}.{kind}")
                    crf, size = encode(loop, dest, w, kind, max_bytes)
                    files[f"{w}.{kind}"] = {"file": os.path.basename(dest), "crf": crf, "bytes": size}
                    print(f"  {os.path.basename(dest):40s} crf {crf:2d}  {size / 1e6:5.2f} MB", flush=True)
            post = posters(loop, args.out, row["name"], min(dur * 0.35, dur - 1))
            manifest[row["name"]] = {
                "source": f"Data\\enUS\\Interface\\Cinematics\\{row['clip']}.avi (loose file)",
                "segments_s": row["segments"], "loop_seconds": round(dur, 3), "fps": fps, "use": row["use"],
                "upscaled": "source 1024 px wide -> Lanczos 1280/1920 (hqdn3d + unsharp)", "audio": "none",
                "files": files, "posters": post, "origin": "client (D-032: private only)"}
            print(f"OK {row['name']}  {dur:.2f}s", flush=True)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        with open(mpath, "w") as fh:
            json.dump(manifest, fh, indent=1)


if __name__ == "__main__":
    main()
