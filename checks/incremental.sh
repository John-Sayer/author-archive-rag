#!/usr/bin/env bash
# 增量验收：重复导入不增篇；重复建索引全复用；改一篇只重算一篇
set -euo pipefail
cd "$(dirname "$0")/.."
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*) SEP=';' ;;
  *) SEP=':' ;;
esac
export PYTHONPATH="src${PYTHONPATH:+$SEP$PYTHONPATH}"
export PYTHONIOENCODING=utf-8
CFG="demo/config.toml"
PY="${PYTHON:-python}"

rm -f demo/archive.sqlite
rm -rf demo/index

"$PY" -m archive_rag.cli --config "$CFG" import-md demo/corpus --author demo >/dev/null
"$PY" -m archive_rag.cli --config "$CFG" index --no-vectors >/dev/null
"$PY" -m archive_rag.cli --config "$CFG" index --no-vectors | grep -q "复用 6 篇，重算 0 篇"

printf '\n增量测试追加的一段。\n' >> demo/corpus/01-reading-slowly.md
"$PY" -m archive_rag.cli --config "$CFG" import-md demo/corpus --author demo >/dev/null
"$PY" -m archive_rag.cli --config "$CFG" index --no-vectors | grep -q "重算 1 篇"

git checkout -- demo/corpus/01-reading-slowly.md
"$PY" -m archive_rag.cli --config "$CFG" import-md demo/corpus --author demo >/dev/null
"$PY" -m archive_rag.cli --config "$CFG" index --no-vectors | grep -q "复用 5 篇，重算 1 篇"

COUNT="$("$PY" -c "import sqlite3;print(sqlite3.connect('demo/archive.sqlite').execute('select count(*) from content').fetchone()[0])")"
[ "$COUNT" = "6" ] || { echo "篇数应为 6，实际 $COUNT" >&2; exit 1; }

echo "incremental: OK"
