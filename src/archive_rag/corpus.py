"""只读访问语料库，校验 content 表结构。"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

REQUIRED_COLUMNS = {
    "source", "type", "id", "title", "url",
    "published_at", "text", "complete", "author_id",
}


@dataclass(frozen=True)
class Document:
    id: str
    type: str
    title: str
    url: str
    published_at: str
    text: str
    source: str
    author_id: str
    body_sha256: str = ""


def connect(db: Path) -> sqlite3.Connection:
    """Open the corpus read-only. Raises FileNotFoundError if it does not exist."""
    if not db.exists():
        raise FileNotFoundError(f"语料库不存在：{db}")
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def check_schema(conn: sqlite3.Connection) -> None:
    """Raise ValueError listing missing columns."""
    cols = {r[1] for r in conn.execute("pragma table_info(content)")}
    if not cols:
        raise ValueError("语料库里没有 content 表，字段要求见 SCHEMA.md")
    missing = REQUIRED_COLUMNS - cols
    if missing:
        raise ValueError(f"content 表缺少字段：{', '.join(sorted(missing))}；见 SCHEMA.md")


def _sha_expr(conn: sqlite3.Connection) -> str:
    """body_sha256 是可选列；外部库没有这一列时用空串代替。"""
    cols = {r[1] for r in conn.execute("pragma table_info(content)")}
    return "coalesce(body_sha256,'')" if "body_sha256" in cols else "''"


def documents(conn: sqlite3.Connection, author_ids: tuple[str, ...] = (), limit: int | None = None) -> list[Document]:
    sql = ("select id,type,title,url,published_at,text,source,author_id,"
           f"{_sha_expr(conn)} as body_sha256 from content where complete=1")
    params: list[str] = []
    if author_ids:
        sql += f" and author_id in ({','.join('?' * len(author_ids))})"
        params.extend(author_ids)
    sql += " order by published_at, id"
    if limit:
        sql += f" limit {int(limit)}"
    return [Document(**dict(r)) for r in conn.execute(sql, params)]


def get(conn: sqlite3.Connection, doc_id: str) -> Document | None:
    row = conn.execute(
        "select id,type,title,url,published_at,text,source,author_id,"
        f"{_sha_expr(conn)} as body_sha256 from content where id=? and complete=1",
        (doc_id,),
    ).fetchone()
    return Document(**dict(row)) if row else None
