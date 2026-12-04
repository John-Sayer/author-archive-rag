#!/usr/bin/env bash
# 不依赖模型的最小验收：导入示例语料 → 建关键词索引 → 检索 → 读全文 → 核对引文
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

"$PY" -m archive_rag.cli --config "$CFG" import-md demo/corpus --author demo
"$PY" -m archive_rag.cli --config "$CFG" index --no-vectors
"$PY" -m archive_rag.cli --config "$CFG" search 读书 笔记 摘抄 | grep -q "读书慢下来才有用"
"$PY" -m archive_rag.cli --config "$CFG" ask --q "读书总是读完就忘" 读书 笔记 | grep -q "编号"
"$PY" -m archive_rag.cli --config "$CFG" status | grep -q "6 篇可检索"

ID="$("$PY" -c "
import sqlite3
c = sqlite3.connect('demo/archive.sqlite')
print(c.execute(\"select id from content where title='读书慢下来才有用'\").fetchone()[0])
")"
"$PY" -m archive_rag.cli --config "$CFG" read "$ID" | grep -q "慢读不是逐字念"
"$PY" -m archive_rag.cli --config "$CFG" verify "$ID" "慢读不是逐字念" | grep -q "^OK"
if "$PY" -m archive_rag.cli --config "$CFG" verify "$ID" "慢读就是逐字念" | grep -q "^OK"; then
  echo "引文核对没有拦住篡改" >&2
  exit 1
fi
echo "smoke: OK"
