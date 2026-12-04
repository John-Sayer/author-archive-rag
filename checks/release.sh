#!/usr/bin/env bash
# 发布前检查：隐私、冒烟、增量、可编译、版本一致
set -euo pipefail
cd "$(dirname "$0")/.."

bash checks/privacy_scan.sh
bash checks/smoke.sh
bash checks/incremental.sh

PY="${PYTHON:-python}"
"$PY" -m compileall -q src

"$PY" - <<'EOF'
import json, sys, tomllib
from pathlib import Path

sys.path.insert(0, "src")
import archive_rag

py = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
js = json.loads(Path("package.json").read_text(encoding="utf-8"))["version"]
if not (py == js == archive_rag.__version__):
    print(f"版本不一致：pyproject {py}，package.json {js}，__init__ {archive_rag.__version__}", file=sys.stderr)
    raise SystemExit(1)
print(f"版本：{py}")
EOF

echo "release: OK"
