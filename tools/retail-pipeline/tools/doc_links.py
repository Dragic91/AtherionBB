"""Every relative link in the repository's own Markdown, checked: the file exists, and its #anchor is a heading there.

  python -I pipeline/tools/doc_links.py            prints each broken link, exits 1 if there is one

docs/archive/ and generated pages are read too: a dead link is dead wherever it stands. Other projects' documents
(references/, third_party, core, sdk) are not ours to mend. Web links are not fetched.
"""
import os
import re
import subprocess
import sys
import urllib.parse

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SKIP = ("references/", "client/ThirdParty/", "pipeline/third_party/", "core/", "sdk/")
LINK = re.compile(r"(?<!\!)\[[^\]\n]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
IMAGE = re.compile(r"\!\[[^\]\n]*\]\(([^)\s]+)\)")
HEADING = re.compile(r"^#{1,6}\s+(.*?)\s*#*\s*$", re.M)
FENCE = re.compile(r"^```.*?^```", re.M | re.S)
CODE = re.compile(r"`[^`\n]*`")


def slug(heading):
    """GitHub's anchor of a heading: lower case, punctuation gone, spaces to hyphens."""
    text = CODE.sub(lambda m: m[0].strip("`"), heading)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text).replace("*", "")
    return re.sub(r"[^\w\- ]", "", text.strip().lower()).replace(" ", "-")


def anchors(path):
    with open(path, encoding="utf-8", errors="ignore") as f:
        text = FENCE.sub("", f.read())
    seen = {}
    out = set()
    for m in HEADING.finditer(text):
        s = slug(m[1])
        n = seen.get(s, 0)
        seen[s] = n + 1
        out.add(s if not n else "%s-%d" % (s, n))
    return out


def main():
    names = subprocess.run(["git", "ls-files", "*.md"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True).stdout.split("\n")
    bad = checked = 0
    for name in names:
        if not name or name.startswith(SKIP):
            continue
        path = os.path.join(ROOT, name)
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="ignore") as f:
            text = CODE.sub("", FENCE.sub("", f.read()))
        for target in LINK.findall(text) + IMAGE.findall(text):
            if re.match(r"[a-z][a-z0-9+.-]*:", target, re.I):
                continue
            checked += 1
            file_part, _, anchor = target.partition("#")
            file_part = urllib.parse.unquote(file_part)
            where = os.path.normpath(os.path.join(os.path.dirname(path), file_part)) if file_part else path
            if not os.path.exists(where):
                print("%s: no file: %s" % (name, target))
                bad += 1
            elif anchor and os.path.isfile(where) and where.endswith(".md") and urllib.parse.unquote(anchor).lower() not in anchors(where):
                print("%s: no heading: %s" % (name, target))
                bad += 1
    print("%d links, %d broken" % (checked, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
