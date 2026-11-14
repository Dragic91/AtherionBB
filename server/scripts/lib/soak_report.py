#!/usr/bin/env python3
"""Soak report for server/scripts/72-soak.sh (audit O6). Reads samples.jsonl, prints the report, exit 0 PASS / 1 FAIL / 3 RUNNING.

  soak_report.py <samples.jsonl>    env: SOAK_ID SOAK_START SOAK_HOURS SOAK_HOST
  soak_report.py --selftest         checks the verdict logic on synthetic samples
"""
import json, os, sys, datetime

GAP_S = 150          # two samples further apart than this = a gap in the record
MIN_COVERAGE = 0.95  # share of the expected minute samples that must exist


def fmt_t(t):
    return datetime.datetime.fromtimestamp(t).astimezone().isoformat(timespec="seconds")


def fmt_d(s):
    s = int(s); return f"{s // 3600} h {s % 3600 // 60:02d} min"


def analyse(samples, start, hours, now=None):
    """Pure analysis. samples: list of dicts (72-soak.sh sample records), sorted by t."""
    a = {"n": len(samples), "issues": [], "planned": [], "unplanned": [], "gaps": [], "crit": []}
    if not samples:
        a["verdict"] = "RUNNING" if now is not None and now < start + hours * 3600 else "FAIL"
        a["issues"].append("no samples")
        return a
    t0, t1 = samples[0]["t"], samples[-1]["t"]
    a["first"], a["last"] = t0, t1
    a["covered_s"] = t1 - start
    expected = max(1, (t1 - start) // 60)
    a["coverage"] = min(1.0, len(samples) / expected)
    seg_start = t0; segs = []
    prev = None
    for s in samples:
        if prev is not None:
            if s["t"] - prev["t"] > GAP_S:
                a["gaps"].append((prev["t"], s["t"]))
            for svc in ("world", "auth"):
                p0, p1 = prev[svc]["pid"], s[svc]["pid"]
                if p0 == p1:
                    continue
                maint = prev.get("maint") or s.get("maint")
                ev = {"t": s["t"], "svc": svc, "from": p0, "to": p1, "maint": maint,
                      "owner": prev.get("maint_owner") or s.get("maint_owner")}
                (a["planned"] if maint else a["unplanned"]).append(ev)
                segs.append((seg_start, prev["t"])); seg_start = s["t"]
            if s.get("crash_tails", 0) > prev.get("crash_tails", 0):
                a["issues"].append(f"{fmt_t(s['t'])}: new watchdog crash tail ({prev.get('crash_tails')} -> {s.get('crash_tails')})")
        if s.get("status") in ("crit", "error") and not s.get("maint"):
            a["crit"].append(s)
        prev = s
    segs.append((seg_start, t1))
    a["longest_segment_s"] = max(e - b for b, e in segs)

    def series(key, svc=None):
        out = []
        for s in samples:
            v = s[svc][key] if svc else s.get(key)
            if isinstance(v, (int, float)):
                out.append((s["t"], v))
        return out
    a["players"] = [v for _, v in series("players")]
    a["mem_avail"] = [v for _, v in series("mem_avail_mb")]
    a["swap"] = [v for _, v in series("swap_used_mb")]
    a["load1"] = [s["load"][0] for s in samples if s.get("load")]
    for svc in ("world", "auth"):
        rss = series("rss_kb", svc)
        a[svc + "_rss"] = [v / 1024 for _, v in rss]
        # RSS slope within the longest run of one pid (leak indicator), MB/h, least squares
        best = []; cur = []; last_pid = object()
        for s in samples:
            if s[svc]["pid"] != last_pid:
                if len(cur) > len(best): best = cur
                cur = []; last_pid = s[svc]["pid"]
            if isinstance(s[svc]["rss_kb"], int):
                cur.append((s["t"], s[svc]["rss_kb"] / 1024))
        if len(cur) > len(best): best = cur
        if len(best) >= 10:
            n = len(best); mx = sum(t for t, _ in best) / n; my = sum(v for _, v in best) / n
            den = sum((t - mx) ** 2 for t, _ in best)
            a[svc + "_slope_mb_h"] = (sum((t - mx) * (v - my) for t, v in best) / den * 3600) if den else 0.0
        cpu = []
        for p, s in zip(samples, samples[1:]):
            if p[svc]["pid"] == s[svc]["pid"] and isinstance(p[svc]["ticks"], int) and isinstance(s[svc]["ticks"], int) and s["t"] > p["t"]:
                cpu.append((s[svc]["ticks"] - p[svc]["ticks"]) / s.get("hz", 100) / (s["t"] - p["t"]) * 100)
        a[svc + "_cpu"] = cpu
    status_counts = {}
    for s in samples:
        k = (s.get("status") or "?") + ("/maint" if s.get("maint") else "")
        status_counts[k] = status_counts.get(k, 0) + 1
    a["status_counts"] = status_counts

    done = a["covered_s"] >= hours * 3600
    if a["unplanned"]: a["issues"].append(f"{len(a['unplanned'])} unplanned server restart(s)/exit(s)")
    if a["crit"]: a["issues"].append(f"{len(a['crit'])} CRIT/error health sample(s) outside maintenance")
    if a["coverage"] < MIN_COVERAGE: a["issues"].append(f"sample coverage {a['coverage']:.1%} < {MIN_COVERAGE:.0%}")
    if a["issues"]:
        a["verdict"] = "FAIL"
    elif not done:
        a["verdict"] = "RUNNING" if now is not None and now < start + hours * 3600 + 600 else "FAIL"
        if a["verdict"] == "FAIL": a["issues"].append(f"covered {fmt_d(a['covered_s'])} < {hours} h")
    else:
        a["verdict"] = "PASS"
    return a


def stats(xs, unit="", nd=0):
    if not xs: return "n/a"
    f = f"{{:.{nd}f}}"
    return f"min {f.format(min(xs))}{unit} · avg {f.format(sum(xs) / len(xs))}{unit} · max {f.format(max(xs))}{unit}"


def render(a, env):
    sid, start, hours = env["SOAK_ID"], int(env["SOAK_START"]), int(env["SOAK_HOURS"])
    L = [f"SOAK {sid} — read-only {hours} h soak of the running realm (server/scripts/72-soak.sh, audit O6, GOAL §1)",
         f"host {env.get('SOAK_HOST', '?')} · started {fmt_t(start)} · report written {fmt_t(int(datetime.datetime.now().timestamp()))}",
         "Method: one sample a minute (systemd --user timer): 71-health.sh JSON + /proc pid/RSS/CPU of authserver and",
         "worldserver + MemAvailable/swap/load. Nothing was started, stopped or restarted by the soak. Load = whatever",
         "players/agents did on the realm; the gameplay harness was NOT driven by the soak (GOAL §1 asks for that too).", ""]
    if not a["n"]:
        L.append("no samples."); L.append(f"SOAK: {a['verdict']}"); return "\n".join(L)
    L += [f"Covered: {fmt_t(a['first'])} .. {fmt_t(a['last'])} = {fmt_d(a['covered_s'])} of {hours} h · samples {a['n']} "
          f"(coverage {a['coverage']:.1%}) · gaps > {GAP_S}s: {len(a['gaps'])}",
          f"Health samples: " + ", ".join(f"{k} {v}" for k, v in sorted(a["status_counts"].items())),
          f"Longest segment without a server restart: {fmt_d(a['longest_segment_s'])}", ""]
    L.append("Restarts / exits:")
    if not a["planned"] and not a["unplanned"]: L.append("  none — the same authserver and worldserver pid for the whole soak")
    for e in a["unplanned"]: L.append(f"  UNPLANNED {fmt_t(e['t'])} {e['svc']}server pid {e['from']} -> {e['to']} (no maintenance flag)")
    for e in a["planned"]: L.append(f"  planned   {fmt_t(e['t'])} {e['svc']}server pid {e['from']} -> {e['to']} (maintenance {e['maint']} by {e['owner']})")
    for b, e in a["gaps"][:20]: L.append(f"  gap {fmt_t(b)} .. {fmt_t(e)} ({e - b} s without a sample)")
    L += ["", "Resources:",
          f"  players online      {stats(a['players'])}",
          f"  worldserver RSS     {stats(a['world_rss'], ' MB')}" + (f" · slope {a['world_slope_mb_h']:+.1f} MB/h (longest pid run)" if 'world_slope_mb_h' in a else ""),
          f"  worldserver CPU     {stats(a['world_cpu'], ' %', 1)}",
          f"  authserver RSS      {stats(a['auth_rss'], ' MB')}" + (f" · slope {a['auth_slope_mb_h']:+.1f} MB/h" if 'auth_slope_mb_h' in a else ""),
          f"  authserver CPU      {stats(a['auth_cpu'], ' %', 1)}",
          f"  MemAvailable (WSL)  {stats(a['mem_avail'], ' MB')}",
          f"  swap used           {stats(a['swap'], ' MB')}",
          f"  load average (1 m)  {stats(a['load1'], '', 2)}", ""]
    if a["crit"]:
        L.append("CRIT samples outside maintenance (first 20):")
        for s in a["crit"][:20]: L.append(f"  {fmt_t(s['t'])} {s.get('status')}: {'; '.join(s.get('problems') or [])[:300]}")
        L.append("")
    if a["issues"]:
        L.append("Issues:"); L += [f"  - {i}" for i in a["issues"]]; L.append("")
    L.append(f"SOAK: {a['verdict']}")
    return "\n".join(L)


def selftest():
    def mk(t, wpid=10, apid=20, st="ok", maint=None, rss=1000_000, ticks=0, crash=0):
        return {"t": t, "status": st, "problems": [], "maint": maint, "maint_owner": "95-gate.sh" if maint else None,
                "players": 1, "world": {"pid": wpid, "ticks": ticks, "rss_kb": rss}, "auth": {"pid": apid, "ticks": 0, "rss_kb": 50_000},
                "mem_avail_mb": 9000, "swap_used_mb": 100, "load": [0.5, 0.4, 0.3], "crash_tails": crash, "hz": 100}
    S = 1_000_000; H = 2
    full = [mk(S + 60 * i, ticks=6000 * i, rss=1_000_000 + i * 100) for i in range(1, H * 60 + 2)]
    a = analyse(full, S, H); assert a["verdict"] == "PASS", a["issues"]
    assert abs(a["world_cpu"][0] - 100.0) < 0.01  # 6000 ticks/60 s at 100 Hz = 1 core
    assert a["world_slope_mb_h"] > 0
    crash = [dict(s) for s in full]; crash[50] = mk(crash[50]["t"], wpid=11); crash[51:] = [mk(s["t"], wpid=11) for s in crash[51:]]
    a = analyse(crash, S, H); assert a["verdict"] == "FAIL" and len(a["unplanned"]) == 1, a
    planned = [dict(s) for s in full]
    planned[50] = mk(planned[50]["t"], wpid=11, maint="hold"); planned[49] = mk(planned[49]["t"], maint="hold")
    planned[51:] = [mk(s["t"], wpid=11) for s in planned[51:]]
    a = analyse(planned, S, H); assert a["verdict"] == "PASS" and len(a["planned"]) == 1 and not a["unplanned"], a
    assert a["longest_segment_s"] < H * 3600
    gappy = full[:30] + full[90:]
    a = analyse(gappy, S, H); assert a["verdict"] == "FAIL" and a["gaps"], a
    critty = [dict(s) for s in full]; critty[10] = mk(critty[10]["t"], st="crit")
    a = analyse(critty, S, H); assert a["verdict"] == "FAIL" and a["crit"], a
    critm = [dict(s) for s in full]; critm[10] = mk(critm[10]["t"], st="crit", maint="stop")
    a = analyse(critm, S, H); assert a["verdict"] == "PASS", a["issues"]
    ct = [dict(s) for s in full]; ct[70:] = [mk(s["t"], crash=1) for s in ct[70:]]
    a = analyse(ct, S, H); assert a["verdict"] == "FAIL", a
    part = full[:30]
    a = analyse(part, S, H, now=part[-1]["t"] + 30); assert a["verdict"] == "RUNNING", a
    a = analyse(part, S, H); assert a["verdict"] == "FAIL", a  # final report of a short record
    a = analyse([], S, H, now=S + 10); assert a["verdict"] == "RUNNING"
    r = render(analyse(full, S, H), {"SOAK_ID": "selftest", "SOAK_START": S, "SOAK_HOURS": H})
    assert r.endswith("SOAK: PASS") and "none — the same" in r
    print("SOAK SELFTEST: PASSED (10 cases)")


def main():
    if sys.argv[1:] == ["--selftest"]:
        selftest(); return 0
    path = sys.argv[1]
    samples = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try: samples.append(json.loads(line))
                    except json.JSONDecodeError: pass
    samples.sort(key=lambda s: s["t"])
    env = os.environ
    final = env.get("SOAK_FINAL") == "1"  # the timer's last run: a short record is FAIL, never RUNNING
    a = analyse(samples, int(env["SOAK_START"]), int(env["SOAK_HOURS"]), now=None if final else int(datetime.datetime.now().timestamp()))
    print(render(a, env))
    return {"PASS": 0, "FAIL": 1, "RUNNING": 3}[a["verdict"]]


if __name__ == "__main__":
    sys.exit(main())
