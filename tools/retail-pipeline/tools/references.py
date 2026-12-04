"""Keep up with the reference repositories we learn from (AGENTS.md, "What the references taught us").

  python tools/references.py updates              fetch every branch of every tracked reference and list the commits
                                                  not reviewed yet, newest first
  python tools/references.py reviewed <name>      mark every branch of <name> reviewed up to its current head

A tracked reference is a submodule under references/ named in TRACKED; the last reviewed commit of each of its
branches is kept in pipeline/references.json (in the repository), so a new session sees what changed since.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STATE = os.path.join(ROOT, "retail-pipeline", "references.json")
# name -> path (a friend's fork of wowdecomp: retail transmog, DX11, M2 animations, retail settings)
TRACKED = {
    "manastorm": os.path.join(ROOT, "references", "manastorm-wooooow"),
}


def git(path, *args):
    return subprocess.run(["git", "-C", path] + list(args), capture_output=True, text=True, check=True).stdout


def branches(path):
    out = {}
    for line in git(path, "for-each-ref", "--format=%(refname:short) %(objectname)", "refs/remotes/origin").splitlines():
        ref, sha = line.split()
        if not ref.endswith("/HEAD") and ref != "origin":
            out[ref[len("origin/"):]] = sha
    return out


def load():
    if os.path.exists(STATE):
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save(state):
    with open(STATE, "w", encoding="utf-8", newline="\n") as f:
        json.dump(state, f, indent=1, sort_keys=True)
        f.write("\n")


def updates():
    state = load()
    for name, path in TRACKED.items():
        git(path, "fetch", "--all", "--prune", "-q")
        seen = state.get(name, {})
        for branch, head in sorted(branches(path).items()):
            since = seen.get(branch)
            rng = "%s..%s" % (since, head) if since else head
            log = git(path, "log", "--format=%h %ad %s", "--date=short", rng).splitlines()
            label = "new branch" if not since else "%d new" % len(log)
            print("%s/%s: %s%s" % (name, branch, label, "" if log or not since else " (up to date)"))
            for line in log[:40]:
                print("    " + line)
            if len(log) > 40:
                print("    ... %d more" % (len(log) - 40))


def reviewed(name):
    state = load()
    state[name] = branches(TRACKED[name])
    save(state)
    print("%s: %d branches marked reviewed" % (name, len(state[name])))


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "updates":
        updates()
    elif len(sys.argv) >= 3 and sys.argv[1] == "reviewed":
        reviewed(sys.argv[2])
    else:
        print(__doc__)
