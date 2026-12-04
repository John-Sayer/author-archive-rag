"""伪查询（doc2query）：让模型替读者写口语化提问，再算向量和贴合度。

生成：archive-rag doc2query --src title [--limit N]
建库：archive-rag build-d2q --src title

生成结果写在 index/d2q_<src>.jsonl，可断点续跑；建库输出 index/d2q_<src>.npy 和 .sqlite。
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import corpus
from .config import Config

PROMPT = """你会读到一位作者的一篇文章（篇名＋正文）。请设想：什么样的普通读者，带着自己生活里的什么困惑或处境，会因为读到这篇文章而得到帮助？
写出 5 条这样的读者提问。要求：
- 用读者自己的口吻和日常说法写，像在向朋友或 AI 倾诉、提问，第一人称，具体到处境（例如“我辞职后一直没找工作，是不是在逃避？”），不要用文章里的专门术语或金句；
- 5 条要覆盖文章里不同的角度或适用人群，彼此不要重复；
- 只写这篇文章确实能回答的问题，不要引申到文章没讨论的事；
- 每条 15–50 字。
只输出 JSON：{{"queries": ["…", "…", "…", "…", "…"]}}

标题：{title}

正文：
{body}
"""

QUESTIONS = 5


def _chat(cfg: Config, prompt: str) -> str:
    if not cfg.llm_base_url or not cfg.llm_model:
        raise ValueError("config.toml 的 [llm] 需要 base_url 和 model")
    key = os.environ.get(cfg.llm_api_key_env, "")
    payload = json.dumps({
        "model": cfg.llm_model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3,
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{cfg.llm_base_url}/chat/completions",
        data=payload,
        headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {})},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"]


def _parse(text: str) -> list[str]:
    text = re.sub(r"<think\b.*?</think\s*>", "", text, flags=re.S | re.I).strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I)
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            data = data.get("queries")
        if isinstance(data, list):
            return [str(x).strip() for x in data if str(x).strip()][:QUESTIONS]
    except json.JSONDecodeError:
        pass
    lines = [re.sub(r"^\s*[\d一二三四五]+[.、)）]\s*", "", x).strip(" -*\t") for x in text.splitlines()]
    return [x for x in lines if x and len(x) > 4][:QUESTIONS]


def generate(cfg: Config, src: str, limit: int | None = None, retries: int = 3, no_title: bool = False) -> dict:
    """Generate pseudo queries for documents that do not have them yet."""
    out = cfg.index_dir / f"d2q_{src}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out.exists():
        for line in out.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                if row.get("queries"):
                    done.add(row["doc_id"])

    conn = corpus.connect(cfg.db)
    docs = [d for d in corpus.documents(conn, cfg.author_ids) if d.id not in done]
    if limit:
        docs = docs[:limit]
    if not docs:
        return {"generated": 0, "skipped": len(done)}

    lock = threading.Lock()
    written = 0
    errors: list[str] = []

    def work(doc) -> tuple[str, list[str]]:
        keep = doc.type in cfg.keep_title_types
        title = (doc.title or "") if (not no_title or keep) else "（无标题）"
        prompt = PROMPT.format(title=title, body=(doc.text or "")[:6000])
        last: Exception | None = None
        for attempt in range(retries):
            try:
                return doc.id, _parse(_chat(cfg, prompt))
            except (urllib.error.URLError, TimeoutError, KeyError, json.JSONDecodeError) as exc:
                last = exc
                time.sleep(2 ** attempt)
        raise RuntimeError(f"{doc.id}: {last}")

    with out.open("a", encoding="utf-8") as f, ThreadPoolExecutor(max_workers=cfg.llm_workers) as pool:
        futures = [pool.submit(work, d) for d in docs]
        for future in as_completed(futures):
            try:
                doc_id, queries = future.result()
            except RuntimeError as exc:
                errors.append(str(exc))
                continue
            with lock:
                f.write(json.dumps({"doc_id": doc_id, "queries": queries, "model": cfg.llm_model}, ensure_ascii=False) + "\n")
                f.flush()
                written += 1
    return {"generated": written, "skipped": len(done), "errors": errors[:10], "error_count": len(errors)}


def build(cfg: Config, src: str) -> dict:
    """Embed the pseudo queries and compute their fit against the article's chunks."""
    import numpy as np

    path = cfg.index_dir / f"d2q_{src}.jsonl"
    if not path.exists():
        raise FileNotFoundError(f"还没有生成伪查询：{path}")
    rows: list[tuple[str, str]] = []
    seen: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        if not item.get("queries") or item["doc_id"] in seen:
            continue
        seen.add(item["doc_id"])
        for q in item["queries"]:
            rows.append((item["doc_id"], q))

    model_dir = cfg.models_dir / "bge-m3"
    if not model_dir.exists():
        raise FileNotFoundError(f"找不到嵌入模型：{model_dir}")
    if not (cfg.index_dir / "vectors.npy").exists():
        raise FileNotFoundError("索引没有向量；先运行 archive-rag index（不加 --no-vectors）")
    from .deps import require_semantic

    torch, SentenceTransformer, _ = require_semantic()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = SentenceTransformer(str(model_dir), device=device)
    if device == "cuda":
        model.half()
    qv = model.encode(
        [q for _, q in rows], batch_size=128, normalize_embeddings=True,
        convert_to_numpy=True, show_progress_bar=True,
    ).astype(np.float32)

    chunks = sqlite3.connect(f"file:{cfg.index_dir / 'chunks.sqlite'}?mode=ro", uri=True)
    chunk_doc = [d for (d,) in chunks.execute("select doc_id from chunks order by row")]
    vectors = np.load(cfg.index_dir / "vectors.npy").astype(np.float32)
    by: dict[str, list[int]] = {}
    for i, d in enumerate(chunk_doc):
        by.setdefault(d, []).append(i)
    fit = np.array(
        [float((vectors[by[d]] @ qv[i]).max()) if d in by else 0.0 for i, (d, _) in enumerate(rows)],
        dtype=np.float32,
    )

    np.save(cfg.index_dir / f"d2q_{src}.npy", qv.astype(np.float16))
    db_path = cfg.index_dir / f"d2q_{src}.sqlite"
    db_path.unlink(missing_ok=True)
    db = sqlite3.connect(db_path)
    db.execute("create table d2q(row integer primary key, doc_id text, query text, fit real)")
    db.executemany("insert into d2q values(?,?,?,?)", [(i, d, q, float(fit[i])) for i, (d, q) in enumerate(rows)])
    db.commit()
    db.close()
    meta = {"docs": len(seen), "questions": len(rows), "src": src}
    (cfg.index_dir / f"d2q_{src}.meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return meta
