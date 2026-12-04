"""面向使用者的命令：ask、story、search、read、verify、topic、feedback、status。"""

from __future__ import annotations

import difflib
import json
import re
import time

from . import corpus, topics as topics_mod
from .config import Config
from .deps import MissingDependencyError
from .rank import Searcher


def _log(cfg: Config, payload: dict) -> None:
    if not cfg.log_queries:
        return
    cfg.log_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), **payload}
    with cfg.log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False) + "\n")


def _print_hits(s: Searcher, hits: list[dict]) -> None:
    meta = s.doc_meta([d["id"] for d in hits])
    for n, d in enumerate(hits, 1):
        m = meta.get(d["id"], {})
        title = m.get("title") or d.get("title") or "（无标题）"
        date = (m.get("published_at") or "")[:10]
        url = m.get("url") or ""
        how = "、".join(f"{k}第{v}" for k, v in d.get("found_by", {}).items())
        score = f" 重排分:{d['rerank']:.3f}" if "rerank" in d else ""
        print(f"{n}. 《{title}》 [{date}]{score} 来源:{how}\n   {url}\n   编号 {d['id']}")
        snippet = re.sub(r"\s+", " ", d.get("snippet") or "")[:160]
        if snippet:
            print(f"   …{snippet}…")
        tl = topics_mod.labels(s.topics, d["id"])
        if tl:
            print(f"   {tl}")
        if d.get("via"):
            print(f"   对上的主题：{'、'.join(d['via'][:5])}")
        if d.get("d2q"):
            print(f"   对上的读者提问（AI 生成，只作线索）：{d['d2q']}")


def ask(cfg: Config, query: str, terms: list[str], top: int | None = None) -> int:
    """混合检索并打印候选，供人逐篇复核。"""
    s = Searcher(cfg)
    hits = s.hybrid(query, terms, cfg.pool)[: (top or cfg.top_k)]
    _log(cfg, {"mode": "ask", "query": query, "terms": terms, "results": [d["id"] for d in hits]})
    _print_hits(s, hits)
    for note in s.notes:
        print(f"注意：{note}")
    print("NEXT: 逐篇读全文（archive-rag read <编号>），能在原文里指出对得上的那一句才算相关")
    return 0


def story(cfg: Config, text: str, angles: list[str], per: int = 3) -> int:
    """按用户原话和若干搜索方向分别检索，分组输出。"""
    s = Searcher(cfg)
    groups = [("按原话找到的", text)] + [(f"搜索方向：{a}", a) for a in angles]
    seen: set[str] = set()
    logged: list[str] = []
    n = 0
    degraded = False
    for label, query in groups:
        try:
            cands = s.semantic(query, 30)
            cands = s.rerank(query, cands)
        except (FileNotFoundError, ImportError, MissingDependencyError) as exc:
            if not degraded:
                print(f"注意：语义检索不可用，本次只按关键词检索（{exc}）")
                degraded = True
            cands = s.keyword([query], 30)
        print(f"\n## {label}")
        picks = [d for d in cands if d["id"] not in seen][:per]
        if not picks:
            print("（这一组没有找到）")
        for d in picks:
            n += 1
            seen.add(d["id"])
            logged.append(d["id"])
            m = s.doc_meta([d["id"]]).get(d["id"], {})
            title = m.get("title") or d.get("title") or "（无标题）"
            print(f"{n}. 《{title}》 [{(m.get('published_at') or '')[:10]}]\n   {m.get('url', '')}\n   编号 {d['id']}\n   …{re.sub(chr(10), ' ', d.get('snippet') or '')[:140]}…")
    _log(cfg, {"mode": "story", "query": text, "terms": angles, "results": logged})
    print("NEXT: 按“作者从什么角度看类似的事”分组回答，不要替用户断定原因")
    return 0


def search(cfg: Config, terms: list[str], top: int = 10) -> int:
    s = Searcher(cfg)
    hits = s.keyword(terms, top)
    meta = s.doc_meta([d["id"] for d in hits])
    for n, d in enumerate(hits, 1):
        m = meta.get(d["id"], {})
        print(f"{n}. 《{m.get('title') or d['title']}》 [{(m.get('published_at') or '')[:10]}] 命中:{'、'.join(d['hits'])} 分:{d['score']}\n   {m.get('url', '')}\n   编号 {d['id']}\n   …{d['snippet']}…")
    if not hits:
        print("没有命中。换几个词，或先建语义索引。")
    return 0


def topic_browse(cfg: Config, words: list[str], top: int = 20) -> int:
    """按主题浏览：给一个精确的主题名就列出其中文章，否则列出最接近的主题。"""
    s = Searcher(cfg)
    T = s.topics
    if T is None:
        print("没有主题层。先运行 archive-rag build-topics --from-tags 或 --from <topics.jsonl>")
        return 2
    name = " ".join(words)
    kind_zh = {"tag": "标签", "node": "树节点", "coll": "专辑"}
    exact = [t for t in T.rows if t[2] == name]
    if exact:
        for tid, kind, label, size in exact:
            print(f"## {kind_zh.get(kind, kind)}：{label}（{size} 篇）")
            ids = T.members.get(tid, [])
            meta = s.doc_meta(ids)
            ids = sorted(ids, key=lambda d: (meta.get(d, {}).get("published_at") or ""), reverse=True)[:top]
            for doc_id in ids:
                m = meta.get(doc_id, {})
                print(f"- 《{m.get('title') or '（无标题）'}》 [{(m.get('published_at') or '')[:10]}] 编号 {doc_id}\n  {m.get('url', '')}")
        print("NEXT: 挑相关的篇目用 archive-rag read <编号> 读全文")
        return 0
    if not s.has_vectors:
        print("按关键词找主题需要向量索引；先运行 archive-rag index（不加 --no-vectors）")
        return 2
    import numpy as np

    sims = T.vectors @ s._qvec(name).astype(np.float32)
    for t in np.argsort(-sims)[:top]:
        tid, kind, label, size = T.rows[int(t)]
        print(f"{kind_zh.get(kind, kind)}：{label}（{size} 篇，相似度 {sims[t]:.2f}）")
    print("NEXT: 要看某个主题下的文章，把上面列出的主题名原样接在 topic 后面")
    return 0


def feedback(cfg: Config, args: list[str]) -> int:
    """记录对最近一次 ask 结果的反馈：archive-rag feedback 1 3 有用。"""
    if not cfg.log_queries or not cfg.log_path.exists():
        print("没有查询日志，无法对应上次结果。先开启 privacy.log_queries。")
        return 2
    lines = [x for x in cfg.log_path.read_text(encoding="utf-8").splitlines() if x.strip()]
    last = next((row for row in (json.loads(x) for x in reversed(lines)) if "results" in row), None)
    if last is None:
        print("日志里还没有检索记录。")
        return 2
    label = next((w for w in args if not w.isdigit()), "有用")
    picks = {int(w): last["results"][int(w) - 1] for w in args if w.isdigit() and 0 < int(w) <= len(last["results"])}
    _log(cfg, {"feedback_for": last["at"], "query": last["query"], "label": label,
               "ranks": list(picks), "ids": list(picks.values())})
    print(f"已记录：第 {'、'.join(map(str, picks))} 篇 = {label}")
    return 0


def read(cfg: Config, doc_id: str) -> int:
    conn = corpus.connect(cfg.db)
    doc = corpus.get(conn, doc_id)
    if not doc:
        print(f"STOP: 找不到 {doc_id}")
        return 2
    mark = ""
    if doc.source and doc.source != "local":
        mark = f"【来源：{doc.source}】\n"
    print(f"{mark}《{doc.title}》 {(doc.published_at or '')[:10]}\n{doc.url}\n\n{doc.text}")
    return 0


def verify(cfg: Config, doc_id: str, quote: str) -> int:
    """核对引文是否一字不差（忽略空白和标点）。"""
    conn = corpus.connect(cfg.db)
    doc = corpus.get(conn, doc_id)
    if not doc:
        print(f"STOP: 找不到 {doc_id}")
        return 2
    norm = lambda s: re.sub(r"[\s\W_]+", "", s or "")
    if norm(quote) and norm(quote) in norm(doc.text):
        print("OK: 原文里有这句（忽略标点和空白）")
        return 0
    sentences = [x for x in re.split(r"(?<=[。！？!?\n])", doc.text or "") if x.strip()]
    best = max(sentences, key=lambda x: difflib.SequenceMatcher(None, norm(quote), norm(x)).ratio(), default="")
    ratio = difflib.SequenceMatcher(None, norm(quote), norm(best)).ratio() if best else 0.0
    print(f"STOP: 原文里没有这句，不能当原话引用。最接近的一句（相似度 {ratio:.0%}）：{best.strip()[:120]}")
    return 0


def status(cfg: Config) -> int:
    meta_path = cfg.index_dir / "meta.json"
    if not meta_path.exists():
        print(f"没有索引：{cfg.index_dir}")
    else:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        print(f"索引：{meta['docs']} 篇 / {meta['chunks']} 段，建于 {meta['built_at']}")
        print(f"向量：{'有' if (cfg.index_dir / 'vectors.npy').exists() else '无（只支持关键词检索）'}")
    print(f"主题层：{'有' if (cfg.index_dir / 'topics.sqlite').exists() else '无'}")
    d2q = sorted(p.stem.removeprefix("d2q_").removesuffix(".meta") for p in cfg.index_dir.glob("d2q_*.meta.json"))
    print(f"伪查询：{'、'.join(d2q) if d2q else '无'}")
    conn = corpus.connect(cfg.db)
    corpus.check_schema(conn)
    sql = "select count(*) from content where complete=1"
    params: list[str] = []
    if cfg.author_ids:
        sql += f" and author_id in ({','.join('?' * len(cfg.author_ids))})"
        params.extend(cfg.author_ids)
    total = conn.execute(sql, params).fetchone()[0]
    print(f"语料：{total} 篇可检索（按当前 author_ids）")
    return 0
