"""导入会话记录：按时间间隔切窗，窗口内保留其他说话人的话作为上下文。

输入 JSONL，每行 {"time": "...", "speaker": "...", "text": "..."}。
只给目标说话人建索引；窗口内其他人的发言照原样保留在正文里。
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime
from pathlib import Path

SCHEMA = """
create table if not exists content(
  source text, type text, id text primary key, title text, url text,
  published_at text, text text, complete integer, author_id text,
  body_sha256 text, extra text
)
"""


def _parse_time(value: str) -> datetime:
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return datetime.strptime(value, "%Y-%m-%d %H:%M:%S")


def import_messages(db: Path, source: Path, speaker: str, gap_minutes: int = 30) -> int:
    """Import message windows where the target speaker appears. Returns documents written."""
    messages = []
    for line in source.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            messages.append((_parse_time(row["time"]), row["speaker"], row["text"]))

    messages.sort(key=lambda m: m[0])
    windows: list[list[tuple]] = []
    current: list[tuple] = []
    for msg in messages:
        if current and (msg[0] - current[-1][0]).total_seconds() > gap_minutes * 60:
            windows.append(current)
            current = []
        current.append(msg)
    if current:
        windows.append(current)

    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db)
    conn.execute(SCHEMA)
    count = 0
    for window in windows:
        if not any(m[1] == speaker for m in window):
            continue
        body = "\n".join(f"{m[0]:%Y-%m-%d %H:%M} {m[1]}：{m[2]}" for m in window)
        first = next(m for m in window if m[1] == speaker)
        title = first[2][:30].replace("\n", " ")
        doc_id = hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]
        conn.execute(
            "insert or replace into content(source,type,id,title,url,published_at,text,complete,author_id,body_sha256,extra) "
            "values (?,?,?,?,?,?,?,1,?,?,?)",
            (
                "messages", "message", doc_id, title, "",
                f"{window[0][0]:%Y-%m-%d %H:%M}", body, speaker,
                hashlib.sha256(body.encode("utf-8")).hexdigest(), str(source),
            ),
        )
        count += 1
    conn.commit()
    conn.close()
    return count
