#!/usr/bin/env bash
# 发布前扫描：不得包含语料、索引、模型、个人路径或密钥
set -euo pipefail
cd "$(dirname "$0")/.."

fail=0

bad_files="$(git ls-files | grep -Ei '\.(sqlite|sqlite3|npy|pkl|jsonl|bin|safetensors)$|^models/|^index|^logs/|^\.parity/' || true)"
if [ -n "$bad_files" ]; then
  echo "禁止提交的文件：" >&2
  echo "$bad_files" >&2
  fail=1
fi

# 通用个人路径；macOS / Linux / Windows 三套写法都拦
bad_paths="$(git grep -nE '([A-Za-z]:\\Users\\[^\\]+|/Users/[^/]+/|/home/[^/]+/)' -- . ':!checks/privacy_scan.sh' || true)"
if [ -n "$bad_paths" ]; then
  echo "发现个人路径：" >&2
  echo "$bad_paths" >&2
  fail=1
fi

bad_keys="$(git grep -nE 'sk-[A-Za-z0-9]{16,}|api[_-]?key[[:space:]]*=[[:space:]]*["'"'"'][^"'"'"']+|Bearer [A-Za-z0-9._-]{20,}' -- . || true)"
if [ -n "$bad_keys" ]; then
  echo "发现疑似密钥：" >&2
  echo "$bad_keys" >&2
  fail=1
fi

# 私有词表放在仓库外，避免把私有标识写进公开脚本
if [ -n "${ARCHIVE_RAG_PRIVATE_PATTERNS:-}" ] && [ -f "${ARCHIVE_RAG_PRIVATE_PATTERNS}" ]; then
  bad_private="$(git grep -nFf "${ARCHIVE_RAG_PRIVATE_PATTERNS}" -- . ':!checks/privacy_scan.sh' || true)"
  if [ -n "$bad_private" ]; then
    echo "命中私有词表：" >&2
    echo "$bad_private" >&2
    fail=1
  fi
fi

if [ "$fail" -eq 0 ]; then
  echo "privacy-scan: OK"
fi
exit "$fail"
