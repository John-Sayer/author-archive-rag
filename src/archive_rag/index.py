"""建索引：切块写入 chunks.sqlite，可选地算 bge-m3 向量。未改动的文章直接复用旧索引。"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

from . import chunking, corpus
from .config import Config


@dataclass
class _Old:
    keys: dict[str, str]
    rows: dict[str, list[tuple]]
    vectors: dict[str, object] | None


def display_title(cfg: Config, doc: corpus.Document) -> str:
    if cfg.use_title or doc.type in cfg.keep_title_types:
        return doc.title or ""
    return ""


def _doc_key(cfg: Config, doc: corpus.Document) -> str:
    """正文、类型、参与检索的标题一起决定是否复用；任何一项变了都要重算。"""
    return hashlib.sha256(
        f"{doc.body_sha256}\0{doc.type}\0{display_title(cfg, doc)}".encode("utf-8")
    ).hexdigest()


def build(cfg: Config, limit: int | None = None, no_vectors: bool = False,
          batch_size: int = 64, full: bool = False) -> dict:
    """Build or update the retrieval index. Returns the metadata written to index/meta.json."""
    conn = corpus.connect(cfg.db)
    corpus.check_schema(conn)
    docs = corpus.documents(conn, cfg.author_ids, limit)

    old = None if full else _load_old(cfg, no_vectors)
    plan: list[tuple[corpus.Document, list[tuple], object | None]] = []
    pending: list[str] = []
    reused = 0
    for doc in docs:
        if old and doc.body_sha256 and old.keys.get(doc.id) == _doc_key(cfg, doc):
            rows = old.rows.get(doc.id, [])
            vec = old.vectors.get(doc.id) if old.vectors is not None else None
            reused += 1
        else:
            rows = _rows_for(cfg, doc)
            vec = None
            pending.extend((f"《{r[3]}》" if r[3] else "") + f"{r[4]}\n{r[5]}" for r in rows)
        plan.append((doc, rows, vec))

    encoded = _encode(cfg, pending, batch_size) if pending and not no_vectors else None
    rows_out: list[tuple] = []
    parts: list = []
    at = 0
    for _doc, rows, vec in plan:
        if vec is None and rows and encoded is not None:
            vec = encoded[at:at + len(rows)]
            at += len(rows)
        rows_out.extend(rows)
        if vec is not None:
            parts.append(vec)

    out = cfg.index_dir
    out.mkdir(parents=True, exist_ok=True)
    _write_chunks(out / "chunks.sqlite", rows_out, [(d.id, _doc_key(cfg, d)) for d in docs])
    _write_vectors(out / "vectors.npy", parts, no_vectors)

    meta = {
        "built_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "docs": len(docs),
        "chunks": len(rows_out),
        "use_title": cfg.use_title,
        "keep_title_types": list(cfg.keep_title_types),
        "author_ids": list(cfg.author_ids),
        "model": None if no_vectors or not parts else str(cfg.models_dir / "bge-m3"),
        "dims": int(parts[0].shape[1]) if parts else None,
        "incremental": {
            "reused_docs": reused,
            "encoded_docs": len(docs) - reused,
            "encoded_chunks": len(pending),
            "full_rebuild": old is None,
        },
    }
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    stale = out / "bm25.pkl"
    if stale.exists():
        stale.unlink()
    return meta


def _rows_for(cfg: Config, doc: corpus.Document) -> list[tuple]:
    tag = chunking.topic_tag(doc.text)
    title = display_title(cfg, doc)
    return [(doc.type, doc.id, seq, title, tag, text)
            for seq, text in enumerate(chunking.chunks_of(doc.text))]


def _load_old(cfg: Config, no_vectors: bool) -> _Old | None:
    chunks_path = cfg.index_dir / "chunks.sqlite"
    meta_path = cfg.index_dir / "meta.json"
    if not chunks_path.exists() or not meta_path.exists():
        return None
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if meta.get("use_title") != cfg.use_title:
        return None
    if meta.get("keep_title_types") != list(cfg.keep_title_types):
        return None
    vec_path = cfg.index_dir / "vectors.npy"
    # 这次要向量、旧索引却没有向量时不能复用，必须全量重算
    if not no_vectors and (not vec_path.exists() or not meta.get("model")):
        return None
    db = sqlite3.connect(f"file:{chunks_path}?mode=ro", uri=True)
    try:
        keys = {d: k or "" for d, k in db.execute("select doc_id, doc_key from docs")}
    except sqlite3.OperationalError:
        db.close()
        return None
    rows: dict[str, list[tuple]] = {}
    for row in db.execute("select type,doc_id,seq,title,tag,text from chunks order by row"):
        rows.setdefault(row[1], []).append(tuple(row))

    vectors = None
    if not no_vectors:
        import numpy as np

        arr = np.load(vec_path)
        by_doc: dict[str, list[int]] = {}
        for i, (doc_id,) in enumerate(db.execute("select doc_id from chunks order by row")):
            by_doc.setdefault(doc_id, []).append(i)
        vectors = {d: arr[ix] for d, ix in by_doc.items() if d in keys}
    db.close()
    return _Old(keys=keys, rows=rows, vectors=vectors)


def _encode(cfg: Config, texts: list[str], batch_size: int):
    model_dir = cfg.models_dir / "bge-m3"
    if not model_dir.exists():
        raise FileNotFoundError(
            f"找不到嵌入模型：{model_dir}\n先运行 python scripts/download_models.py，或用 index --no-vectors 只建关键词索引"
        )
    import numpy as np

    from .deps import require_semantic

    torch, SentenceTransformer, _ = require_semantic()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = SentenceTransformer(str(model_dir), device=device)
    if device == "cuda":
        model.half()
    model.max_seq_length = 512
    return model.encode(
        texts,
        batch_size=batch_size,
        normalize_embeddings=True,
        show_progress_bar=True,
        convert_to_numpy=True,
    ).astype(np.float16)


def _write_chunks(path: Path, rows: list[tuple], doc_keys: list[tuple[str, str]]) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    db.execute(
        "create table chunks(row integer primary key, type text, doc_id text, seq integer, "
        "title text, tag text, text text)"
    )
    db.execute("create table docs(doc_id text primary key, doc_key text)")
    db.executemany(
        "insert into chunks(row,type,doc_id,seq,title,tag,text) values (?,?,?,?,?,?,?)",
        ((i, *r) for i, r in enumerate(rows)),
    )
    db.executemany("insert or replace into docs values(?,?)", doc_keys)
    db.commit()
    db.close()
    os.replace(tmp, path)


def _write_vectors(path: Path, parts: list, no_vectors: bool) -> None:
    import numpy as np

    if no_vectors or not parts:
        path.unlink(missing_ok=True)
        return
    np.save(path, np.vstack(parts))
