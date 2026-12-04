"""检索：BM25、向量、主题层、伪查询、重排，以及 RRF 合并。缺哪层就跳过哪层。"""

from __future__ import annotations

import json
import pickle
import re
import sqlite3

from . import topics as topics_mod
from .config import Config
from .deps import MissingDependencyError

RRF_K = 60
CHANNEL_TOP = 50   # 每路先取 50，再融合取前 pool 个；与私有版的参数一致


class Searcher:
    """一次进程内复用索引、数据库连接和模型。"""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.notes: list[str] = []
        self._conn: sqlite3.Connection | None = None
        self._chunks: sqlite3.Connection | None = None
        self._vectors = None
        self._chunk_docs: list[str] | None = None
        self._bm25 = None
        self._embed = None
        self._reranker = None
        self._topics = None
        self._topics_loaded = False
        self._d2q_cache: dict[str, tuple | None] = {}
        self._doc_sims_cache: tuple[str, dict[str, tuple[float, int]]] | None = None
        self._meta = self._load_meta()

    def _load_meta(self) -> dict:
        path = self.cfg.index_dir / "meta.json"
        if not path.exists():
            raise FileNotFoundError(f"还没有索引：{path.parent}；先运行 archive-rag index")
        meta = json.loads(path.read_text(encoding="utf-8"))
        if meta.get("use_title") != self.cfg.use_title:
            raise ValueError("索引的标题策略与当前配置不一致，请重新运行 archive-rag index")
        return meta

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(f"file:{self.cfg.db}?mode=ro", uri=True)
            self._conn.row_factory = sqlite3.Row
        return self._conn

    @property
    def chunks(self) -> sqlite3.Connection:
        if self._chunks is None:
            self._chunks = sqlite3.connect(f"file:{self.cfg.index_dir / 'chunks.sqlite'}?mode=ro", uri=True)
        return self._chunks

    @property
    def has_vectors(self) -> bool:
        return (self.cfg.index_dir / "vectors.npy").exists()

    @property
    def topics(self) -> topics_mod.Topics | None:
        if not self._topics_loaded:
            self._topics = topics_mod.load(self.cfg) if self.cfg.topics else None
            self._topics_loaded = True
        return self._topics

    def doc_meta(self, ids: list[str]) -> dict[str, dict]:
        if not ids:
            return {}
        q = ",".join("?" * len(ids))
        rows = self.conn.execute(
            f"select id,title,url,published_at,type from content where id in ({q})", ids
        ).fetchall()
        return {r["id"]: dict(r) for r in rows}

    def keyword(self, terms: list[str], top: int = 10) -> list[dict]:
        import jieba

        jieba.setLogLevel(60)
        bm, ids, docs = self._bm25_index()
        query = [w for t in terms for w in jieba.lcut(t) if w.strip()]
        if not query:
            return []
        scores = bm.get_scores(query)
        out = []
        for n in sorted(range(len(ids)), key=lambda i: -scores[i])[:top]:
            if scores[n] <= 0:
                break
            doc_id = ids[n]
            typ, title, text = docs[doc_id]
            hit = [w for w in terms if w in (text or "") or w in (title or "")]
            pos = min([(text or "").find(w) for w in hit if (text or "").find(w) >= 0] or [0])
            out.append({
                "id": doc_id,
                "type": typ,
                "title": title,
                "tag": (re.match(r"\s*(#[^#\n]{1,30}#)", text or "") or [None, ""])[1],
                "score": round(float(scores[n]), 4),
                "snippet": re.sub(r"\s+", " ", (text or "")[max(0, pos - 40): pos + 80]),
                "hits": hit,
            })
        return out

    def _bm25_index(self):
        if self._bm25 is not None:
            return self._bm25
        import jieba
        from rank_bm25 import BM25Okapi

        jieba.setLogLevel(60)
        cache = self.cfg.index_dir / "bm25.pkl"
        key = (self.cfg.db.stat().st_mtime, self.cfg.author_ids, self.cfg.use_title, self.cfg.keep_title_types)
        if cache.exists():
            saved_key, ids, toks, docs = pickle.loads(cache.read_bytes())
            if saved_key == key:
                self._bm25 = (BM25Okapi(toks), ids, docs)
                return self._bm25

        sql = "select id,type,title,text from content where complete=1"
        params: list[str] = []
        if self.cfg.author_ids:
            sql += f" and author_id in ({','.join('?' * len(self.cfg.author_ids))})"
            params.extend(self.cfg.author_ids)
        rows = self.conn.execute(sql, params).fetchall()
        ids = [r["id"] for r in rows]
        docs = {r["id"]: (r["type"], r["title"] or "", r["text"] or "") for r in rows}

        def keep_title(row) -> str:
            return (row["title"] or "") if self.cfg.use_title or row["type"] in self.cfg.keep_title_types else ""

        toks = [
            [w for w in jieba.lcut(f"{keep_title(r)} {keep_title(r)} {r['text'] or ''}") if w.strip()]
            for r in rows
        ]
        cache.write_bytes(pickle.dumps((key, ids, toks, docs)))
        self._bm25 = (BM25Okapi(toks), ids, docs)
        return self._bm25

    def _embed_model(self):
        if self._embed is not None:
            return self._embed
        model_dir = self.cfg.models_dir / "bge-m3"
        if not model_dir.exists():
            raise FileNotFoundError(f"找不到嵌入模型：{model_dir}；运行 python scripts/download_models.py")
        from .deps import require_semantic

        torch, SentenceTransformer, _ = require_semantic()
        device = "cuda" if torch.cuda.is_available() else "cpu"
        model = SentenceTransformer(str(model_dir), device=device)
        if device == "cuda":
            model.half()
        model.max_seq_length = 512
        self._embed = model
        return model

    def _rerank_model(self):
        if self._reranker is not None:
            return self._reranker
        model_dir = self.cfg.models_dir / "bge-reranker-v2-m3"
        if not model_dir.exists():
            raise FileNotFoundError(f"找不到重排模型：{model_dir}；运行 python scripts/download_models.py")
        from .deps import require_semantic

        torch, _, CrossEncoder = require_semantic()
        device = "cuda" if torch.cuda.is_available() else "cpu"
        model = CrossEncoder(str(model_dir), device=device, max_length=512)
        if device == "cuda":
            model.model.half()
        self._reranker = model
        return model

    def _vectors_and_docs(self):
        if self._vectors is None:
            import numpy as np

            self._vectors = np.load(self.cfg.index_dir / "vectors.npy").astype(np.float32)
            self._chunk_docs = [r[0] for r in self.chunks.execute("select doc_id from chunks order by row")]
        return self._vectors, self._chunk_docs

    def _qvec(self, query: str):
        return self._embed_model().encode([query], normalize_embeddings=True, convert_to_numpy=True)[0]

    def semantic(self, query: str, top: int = 30) -> list[dict]:
        import numpy as np

        vec, chunk_docs = self._vectors_and_docs()
        sims = vec @ self._qvec(query).astype(np.float32)
        best: dict[str, dict] = {}
        for row in np.argsort(-sims)[: top * 6]:
            doc_id = chunk_docs[int(row)]
            if doc_id in best:
                continue
            typ, title, tag, text = self.chunks.execute(
                "select type,title,tag,text from chunks where row=?", (int(row),)
            ).fetchone()
            best[doc_id] = {
                "id": doc_id, "type": typ, "title": title, "tag": tag,
                "score": round(float(sims[row]), 4), "snippet": text,
            }
            if len(best) >= top:
                break
        return list(best.values())

    def _doc_sims(self, query: str) -> dict[str, tuple[float, int]]:
        """每篇文章对问题的语义分与该篇最匹配段落的行号。"""
        if self._doc_sims_cache and self._doc_sims_cache[0] == query:
            return self._doc_sims_cache[1]
        import numpy as np

        vec, chunk_docs = self._vectors_and_docs()
        sims = vec @ self._qvec(query).astype(np.float32)
        best: dict[str, tuple[float, int]] = {}
        for row in np.argsort(-sims):
            d = chunk_docs[int(row)]
            if d not in best:
                best[d] = (float(sims[row]), int(row))
        self._doc_sims_cache = (query, best)
        return best

    def topic_rank(self, query: str, top: int = 50, n_topics: int = 5, use_knn: bool = False) -> list[dict]:
        import numpy as np

        T = self.topics
        if T is None:
            return []
        ok = np.array([k in ("tag", "node", "coll") and size >= self.cfg.topic_min_size for _, k, _, size in T.rows])
        if not ok.any():
            return []
        sims = np.where(ok, T.vectors @ self._qvec(query).astype(np.float32), -9)
        if float(sims.max()) <= -8:
            return []
        picked = [int(t) for t in np.argsort(-sims)[:n_topics]]
        ds = self._doc_sims(query)
        via: dict[str, list[str]] = {}
        for t in picked:
            for d in T.members.get(t, []) + (T.knn.get(t, []) if use_knn else []):
                via.setdefault(d, []).append(T.rows[t][2])
        out = []
        for d in sorted((d for d in via if d in ds), key=lambda x: -ds[x][0])[:top]:
            typ, title, tag, text = self.chunks.execute(
                "select type,title,tag,text from chunks where row=?", (ds[d][1],)
            ).fetchone()
            out.append({"id": d, "type": typ, "title": title, "tag": tag, "score": round(ds[d][0], 4),
                        "snippet": text, "via": via[d]})
        return out

    def _load_d2q(self, src: str):
        if src in self._d2q_cache:
            return self._d2q_cache[src]
        import numpy as np

        npy = self.cfg.index_dir / f"d2q_{src}.npy"
        db = self.cfg.index_dir / f"d2q_{src}.sqlite"
        if not npy.exists() or not db.exists():
            self._d2q_cache[src] = None
            return None
        conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        rows = conn.execute("select doc_id, fit, query from d2q order by row").fetchall()
        self._d2q_cache[src] = (
            np.load(npy).astype(np.float32),
            [r[0] for r in rows],
            np.array([r[1] for r in rows], dtype=np.float32),
            [r[2] for r in rows],
        )
        return self._d2q_cache[src]

    def d2q_rank(self, query: str, top: int = 50, src: str = "title", keep: float | None = None) -> list[dict]:
        import numpy as np

        D = self._load_d2q(src)
        if not D:
            return []
        V, docs, fit, texts = D
        keep = self.cfg.d2q_keep if keep is None else keep
        ok = fit >= np.quantile(fit, 1 - keep) if keep < 1 else np.ones(len(fit), bool)
        sims = np.where(ok, V @ self._qvec(query).astype(np.float32), -9)
        best: dict[str, tuple[float, str]] = {}
        for r in np.argsort(-sims):
            if sims[r] < -1:
                break
            if docs[r] not in best:
                best[docs[r]] = (float(sims[r]), texts[r])
            if len(best) >= top:
                break
        ds = self._doc_sims(query)
        out = []
        for d, (score, qtext) in best.items():
            row = ds.get(d, (0, None))[1]
            typ, title, tag, text = self.chunks.execute(
                "select type,title,tag,text from chunks where row=?", (row,)
            ).fetchone() if row is not None else ("", "", "", "")
            out.append({"id": d, "type": typ, "title": title, "tag": tag, "score": round(score, 4),
                        "snippet": text, "d2q": qtext})
        return out

    def rerank(self, query: str, docs: list[dict]) -> list[dict]:
        if not docs:
            return docs
        pairs = []
        for d in docs:
            keep = self.cfg.use_title or d.get("type") in self.cfg.keep_title_types
            head = f"《{d['title']}》" if keep and d.get("title") else ""
            pairs.append((query, f"{head}{d.get('tag', '')}\n{d['snippet']}"))
        scores = self._rerank_model().predict(pairs)
        for doc, score in zip(docs, scores):
            doc["rerank"] = round(float(score), 4)
        return sorted(docs, key=lambda d: -d["rerank"])

    def hybrid(self, query: str, terms: list[str], pool: int = 30) -> list[dict]:
        lists: list[tuple[str, list[dict]]] = []
        if self.cfg.bm25 and terms:
            try:
                lists.append(("关键词", self.keyword(terms, CHANNEL_TOP)))
            except ImportError:
                self.notes.append("没装 jieba / rank_bm25，跳过关键词检索")
        if self.cfg.semantic:
            if self.has_vectors:
                lists.append(("语义", self.semantic(query, CHANNEL_TOP)))
            else:
                self.notes.append("没有向量索引，只按关键词检索")
        # 主题层与伪查询都靠段落向量算分，没有向量时跳过，避免读 vectors.npy 报错
        if self.topics is not None and self.has_vectors:
            lists.append(("主题", self.topic_rank(query, CHANNEL_TOP, use_knn=self.cfg.topic_use_knn)))
        if self.has_vectors:
            for src in self.cfg.d2q_versions:
                if self._load_d2q(src) is not None:
                    lists.append((f"伪查询:{src}", self.d2q_rank(query, CHANNEL_TOP, src)))
        if not lists:
            raise RuntimeError("没有可用的检索通道：检查 index 是否建好、依赖是否安装")

        merged: dict[str, dict] = {}
        for name, docs in lists:
            for rank, doc in enumerate(docs, 1):
                item = merged.setdefault(doc["id"], {**doc, "found_by": {}, "rrf": 0.0})
                item["found_by"][name] = rank
                item["rrf"] += 1.0 / (RRF_K + rank)
                if name == "语义" or (name == "主题" and "语义" not in item["found_by"]):
                    item["snippet"] = doc["snippet"]
                if doc.get("via"):
                    item["via"] = doc["via"]
                if doc.get("d2q"):
                    item["d2q"] = doc["d2q"]
        ranked = sorted(merged.values(), key=lambda d: -d["rrf"])[:pool]
        if self.cfg.rerank and self.has_vectors:
            try:
                return self.rerank(query, ranked)
            except (FileNotFoundError, ImportError, MissingDependencyError) as exc:
                self.notes.append(f"重排不可用，按 RRF 排序：{exc}")
        return ranked
