"""导入 Markdown 文集：front matter 可选，标题取 front matter、首个一级标题或文件名。"""

from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path

SCHEMA = """
create table if not exists content(
  source text, type text, id text primary key, title text, url text,
  published_at text, text text, complete integer, author_id text,
  body_sha256 text, extra text
)
"""

FIELDS = ("title", "type", "source", "url", "published_at", "id")


def _front_matter(raw: str) -> tuple[dict[str, str], str]:
    if not raw.startswith("---"):
        return {}, raw
    parts = raw.split("---", 2)
    if len(parts) < 3:
        return {}, raw
    meta: dict[str, str] = {}
    for line in parts[1].splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            meta[key.strip()] = value.strip().strip("\"'")
    return meta, parts[2].lstrip("\n")


def _first_heading(text: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return ""


def import_markdown(db: Path, source: Path, author_id: str) -> dict:
    """Import every .md under source. Returns counts of written and duplicate documents."""
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db)
    conn.execute(SCHEMA)
    files = [source] if source.is_file() else sorted(source.rglob("*.md"))
    base = source if source.is_dir() else source.parent
    written = duplicates = 0
    for path in files:
        raw = path.read_text(encoding="utf-8")
        meta, body = _front_matter(raw)
        body_sha = hashlib.sha256(body.encode("utf-8")).hexdigest()
        same = conn.execute("select id from content where body_sha256=? limit 1", (body_sha,)).fetchone()
        declared = meta.get("id")
        # 没有显式 id 时按文件相对路径生成，改同一篇文件会覆盖原记录而不是新增
        rel = path.relative_to(base).as_posix()
        file_id = "md-" + hashlib.sha256(rel.encode("utf-8")).hexdigest()[:16]
        doc_id = same[0] if same else (declared or file_id)
        if same and (declared or file_id) != same[0]:
            duplicates += 1
        title = meta.get("title") or _first_heading(body) or path.stem
        conn.execute(
            "insert or replace into content(source,type,id,title,url,published_at,text,complete,author_id,body_sha256,extra) "
            "values (?,?,?,?,?,?,?,1,?,?,?)",
            (
                meta.get("source", "local"),
                meta.get("type", "article"),
                doc_id,
                title,
                meta.get("url", ""),
                meta.get("published_at", ""),
                body.strip(),
                author_id,
                body_sha,
                str(path),
            ),
        )
        written += 1
    conn.commit()
    conn.close()
    return {"written": written, "duplicates": duplicates}
