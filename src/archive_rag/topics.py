"""主题层：主题表、文章与主题的对应、主题向量。

输入是一个 JSONL，每行 {"doc_id": "...", "topics": [{"kind": "tag", "label": "...", "text": "..."}]}；
也可以用 --from-tags 直接取正文开头的 #标签#。

输出 index/topics.sqlite 和 index/topic_vectors.npy。
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from . import corpus
from .config import Config

KINDS = ("tag", "node", "coll")


@dataclass
class Topics:
    rows: list[tuple]                 # tid, kind, label, size
    vectors: object                   # numpy float32
    members: dict[int, list[str]]
    of_doc: dict[str, list[int]]
    knn: dict[int, list[str]]


def _read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _tag_topics(text: str) -> list[dict]:
    tags = re.findall(r"#([^#\n]{1,40})#", (text or "")[:300])
    return [{"kind": "tag", "label": t.strip()} for t in dict.fromkeys(tags) if t.strip()][:5]


def build(cfg: Config, source: Path | None = None, from_tags: bool = False, propagate: bool = False) -> dict:
    """Build the topic layer. Exactly one of source / from_tags must be given."""
    if bool(source) == bool(from_tags):
        raise ValueError("build-topics 需要 --from <topics.jsonl> 或 --from-tags 其中之一")

    conn = corpus.connect(cfg.db)
    corpus.check_schema(conn)
    docs = {d.id: d for d in corpus.documents(conn, cfg.author_ids)}

    pairs: list[tuple[str, str, str, str]] = []
    if from_tags:
        for doc in docs.values():
            for item in _tag_topics(doc.text):
                pairs.append((doc.id, "tag", item["label"], f"主题：{item['label']}"))
    else:
        for row in _read_jsonl(source):
            doc_id = row.get("doc_id")
            if doc_id not in docs:
                continue
            items = row.get("topics") or [row]
            for item in items:
                kind = item.get("kind", "tag")
                label = (item.get("label") or "").strip()
                if kind not in KINDS or not label:
                    continue
                pairs.append((doc_id, kind, label, item.get("text") or f"主题：{label}"))

    if not pairs:
        raise ValueError("没有可用的主题：正文里没有 #标签#，或输入文件为空")

    key2tid: dict[tuple[str, str], int] = {}
    topics: list[tuple[str, str, str]] = []
    links: set[tuple[str, int]] = set()
    for doc_id, kind, label, text in pairs:
        key = (kind, label)
        if key not in key2tid:
            key2tid[key] = len(topics)
            topics.append((kind, label, text))
        links.add((doc_id, key2tid[key]))

    size: dict[int, int] = {}
    for _, tid in links:
        size[tid] = size.get(tid, 0) + 1

    out = cfg.index_dir
    out.mkdir(parents=True, exist_ok=True)
    knn = _propagate(cfg, links, topics, len(docs)) if propagate else []
    _write(cfg, topics, links, size, knn)
    return {"topics": len(topics), "links": len(links), "knn": len(knn), "docs": len(docs)}


def _propagate(cfg: Config, links: set[tuple[str, int]], topics: list[tuple[str, str]], total_docs: int) -> list[tuple[str, int, str]]:
    """kNN 标签传播：未标注文章取语义最近的 10 篇已标注文章，同一主题出现 ≥3 次才挂上。"""
    import numpy as np

    if not (cfg.index_dir / "vectors.npy").exists():
        raise FileNotFoundError("kNN 补主题需要向量索引；先运行 archive-rag index（不加 --no-vectors）")
    chunks = sqlite3.connect(f"file:{cfg.index_dir / 'chunks.sqlite'}?mode=ro", uri=True)
    rows = [d for (d,) in chunks.execute("select doc_id from chunks order by row")]
    vectors = np.load(cfg.index_dir / "vectors.npy").astype(np.float32)
    ids = sorted(set(rows))
    ix = {d: i for i, d in enumerate(ids)}
    doc_vec = np.zeros((len(ids), vectors.shape[1]), np.float32)
    np.add.at(doc_vec, [ix[d] for d in rows], vectors)
    doc_vec /= np.linalg.norm(doc_vec, axis=1, keepdims=True) + 1e-9

    labeled = {d for d, _ in links if topics[_][0] != "coll"}
    of: dict[str, set[int]] = {}
    for d, t in links:
        if topics[t][0] != "coll":
            of.setdefault(d, set()).add(t)
    lab = [d for d in ids if d in labeled]
    unl = [d for d in ids if d not in labeled]
    if not lab or not unl:
        return []
    L = doc_vec[[ix[d] for d in lab]]
    result: list[tuple[str, int, str]] = []
    for start in range(0, len(unl), 512):
        batch = unl[start:start + 512]
        sims = doc_vec[[ix[d] for d in batch]] @ L.T
        for d, near in zip(batch, np.argsort(-sims, axis=1)[:, :10]):
            count: dict[int, int] = {}
            for j in near:
                for t in of[lab[j]]:
                    count[t] = count.get(t, 0) + 1
            result += [(d, t, "knn") for t, n in count.items() if n >= 3]
    return result


def _write(cfg: Config, topics: list[tuple[str, str, str]], links: set[tuple[str, int]],
           size: dict[int, int], knn: list[tuple[str, int, str]]) -> None:
    import numpy as np

    model_dir = cfg.models_dir / "bge-m3"
    if not model_dir.exists():
        raise FileNotFoundError(f"找不到嵌入模型：{model_dir}；主题向量需要 bge-m3")
    from .deps import require_semantic

    torch, SentenceTransformer, _ = require_semantic()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = SentenceTransformer(str(model_dir), device=device)
    vec = model.encode(
        [text for _, _, text in topics],
        batch_size=64,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=True,
    ).astype(np.float16)

    path = cfg.index_dir / "topics.sqlite"
    tmp = path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    db.execute("create table topics(tid integer primary key, kind text, label text, text text, size integer)")
    db.execute("create table doc_topics(doc_id text, tid integer, src text)")
    db.executemany(
        "insert into topics values(?,?,?,?,?)",
        [(i, kind, label, text, size.get(i, 0)) for i, (kind, label, text) in enumerate(topics)],
    )
    db.executemany("insert into doc_topics values(?,?,?)", [(d, t, "declared") for d, t in sorted(links)])
    if knn:
        db.executemany("insert into doc_topics values(?,?,?)", knn)
    db.execute("create index ix_doc on doc_topics(doc_id)")
    db.execute("create index ix_tid on doc_topics(tid)")
    db.commit()
    db.close()
    os.replace(tmp, path)
    np.save(cfg.index_dir / "topic_vectors.npy", vec)


def load(cfg: Config) -> Topics | None:
    path = cfg.index_dir / "topics.sqlite"
    vec_path = cfg.index_dir / "topic_vectors.npy"
    if not path.exists() or not vec_path.exists():
        return None
    import numpy as np

    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    rows = db.execute("select tid, kind, label, size from topics order by tid").fetchall()
    members: dict[int, list[str]] = {}
    of_doc: dict[str, list[int]] = {}
    knn: dict[int, list[str]] = {}
    for doc_id, tid, src in db.execute("select doc_id, tid, src from doc_topics"):
        if src == "knn":
            knn.setdefault(tid, []).append(doc_id)
            continue
        members.setdefault(tid, []).append(doc_id)
        of_doc.setdefault(doc_id, []).append(tid)
    return Topics(
        rows=rows,
        vectors=np.load(vec_path).astype(np.float32),
        members=members,
        of_doc=of_doc,
        knn=knn,
    )


def labels(T: Topics | None, doc_id: str) -> str:
    """显示用：标签与树节点，如“标签：责任、反自欺；树：与社会/与组织/加入”。"""
    if T is None:
        return ""
    tags = [T.rows[t][2] for t in T.of_doc.get(doc_id, []) if T.rows[t][1] == "tag"]
    nodes = [T.rows[t][2] for t in T.of_doc.get(doc_id, []) if T.rows[t][1] == "node"]
    nodes = [n for n in nodes if not any(o != n and o.startswith(n + "/") for o in nodes)]
    parts = []
    if tags:
        parts.append("标签：" + "、".join(tags[:6]))
    if nodes:
        parts.append("树：" + "、".join(nodes[:3]))
    return "；".join(parts)
