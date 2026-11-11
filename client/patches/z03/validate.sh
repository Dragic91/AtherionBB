cd /mnt/e/Bronzebeard/work/z03/stage
fail=0; n=0
while IFS= read -r -d '' f; do n=$((n+1)); out=$(sed "1s/^﻿//" "$f" > /tmp/z03chk.lua && luac5.1 -p /tmp/z03chk.lua 2>&1) || { echo "LUA FAIL $f: $out"; fail=1; }; done < <(find . -iname '*.lua' -print0)
echo "lua files checked: $n"
m=0
while IFS= read -r -d '' f; do m=$((m+1)); xmllint --noout "$f" 2>&1 | head -3 || true; done < <(find . -iname '*.xml' -print0)
echo "xml files checked: $m"
for f in $(find . -iname '*.xml'); do xmllint --noout "$f" >/dev/null 2>&1 || { echo "XML FAIL $f"; fail=1; }; done
find . -ipath '*dbfilesclient*' | head; echo "dbc entries: $(find . -ipath '*dbfilesclient*' | wc -l)"
echo "fail=$fail"
