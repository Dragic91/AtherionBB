"""List failed gameplay cases of a verify_all report.  usage: gp_failures.py <report.json> [--ids]

Default output: one block per failed case ("### <id> -> <status>" plus message and case directory).
--ids prints only the failed case ids, one per line (used by 95-gate.sh to rerun them alone).
"""
import glob
import json
import pathlib
import sys


def cases_of(report: pathlib.Path):
    g = report.parent / "gameplay.json"
    if not g.exists():
        found = glob.glob(str(report.parent / "**" / "gameplay.json"), recursive=True)
        if not found:
            return []
        g = pathlib.Path(found[0])
    j = json.loads(g.read_text(encoding="utf-8"))
    cases = j.get("cases") or j.get("results") or j.get("scenarios") or []
    if isinstance(cases, dict):
        cases = [dict(id=k, **v) if isinstance(v, dict) else {"id": k, "status": v} for k, v in cases.items()]
    return cases


def main(argv):
    if not argv:
        print(__doc__, file=sys.stderr)
        return 2
    report = pathlib.Path(argv[0])
    fails = [c for c in cases_of(report)
             if str(c.get("status", c.get("result", ""))).lower() not in ("passed", "pass", "ok")]
    if "--ids" in argv[1:]:
        for c in fails:
            print(c.get("id") or c.get("scenario"))
        return 0
    print(f"failed: {len(fails)}")
    for c in fails:
        print(f"\n### {c.get('id') or c.get('scenario')} -> {c.get('status') or c.get('result')}")
        for k in ("message", "reason", "error"):
            if c.get(k):
                print(f"  {k}: {json.dumps(c[k])[:1500]}")
        for k in ("directory", "result_path", "log", "path"):
            if isinstance(c.get(k), str) and "/" in c[k]:
                print(f"  {k}: {c[k]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
