#!/bin/sh
# Every file under docs/manastorm/data against HEAD by blob: git hash-object (the bytes git would store, after the
# checkout's line-ending filter) must equal the committed blob. Prints the count and any that differ or are new.
cd "$(dirname "$0")/../.." || exit 2
n=0; bad=0
for f in docs/manastorm/data/*; do
  n=$((n+1))
  head=$(git rev-parse -q --verify "HEAD:$f" 2>/dev/null)
  if [ -z "$head" ]; then echo "NOT IN HEAD: $f"; bad=$((bad+1)); continue; fi
  [ "$(git hash-object "$f")" = "$head" ] || { echo "DIFFERS: $f"; bad=$((bad+1)); }
done
echo "bytecheck: $n files, $bad differ from HEAD"
[ "$bad" -eq 0 ]
