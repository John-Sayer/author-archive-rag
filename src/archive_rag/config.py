"""读取 config.toml，把相对路径解析到配置文件所在目录。"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Config:
    root: Path
    db: Path
    models_dir: Path
    index_dir: Path
    author_ids: tuple[str, ...]
    use_title: bool
    keep_title_types: tuple[str, ...]
    top_k: int
    pool: int
    semantic: bool
    rerank: bool
    bm25: bool
    topics: bool
    topic_min_size: int
    topic_use_knn: bool
    d2q_versions: tuple[str, ...]
    d2q_keep: float
    log_queries: bool
    log_path: Path
    llm_base_url: str
    llm_model: str
    llm_api_key_env: str
    llm_workers: int


def _resolve(root: Path, value: str) -> Path:
    p = Path(value)
    return p if p.is_absolute() else (root / p).resolve()


def load(path: str | Path = "config.toml") -> Config:
    """Read a TOML config. Raises FileNotFoundError when the file is missing."""
    cfg_path = Path(path).resolve()
    with cfg_path.open("rb") as f:
        raw = tomllib.load(f)
    root = cfg_path.parent
    archive = raw.get("archive", {})
    search = raw.get("search", {})
    privacy = raw.get("privacy", {})
    llm = raw.get("llm", {})
    models = os.environ.get("ARCHIVE_RAG_MODELS") or archive.get("models_dir", "models")
    return Config(
        root=root,
        db=_resolve(root, archive.get("db", "archive.sqlite")),
        models_dir=_resolve(root, models),
        index_dir=_resolve(root, archive.get("index_dir", "index")),
        author_ids=tuple(archive.get("author_ids", ())),
        use_title=bool(search.get("use_title", False)),
        keep_title_types=tuple(search.get("keep_title_types", ("article", "note"))),
        top_k=int(search.get("top_k", 8)),
        pool=int(search.get("pool", 30)),
        semantic=bool(search.get("semantic", True)),
        rerank=bool(search.get("rerank", True)),
        bm25=bool(search.get("bm25", True)),
        topics=bool(search.get("topics", True)),
        topic_min_size=int(search.get("topic_min_size", 3)),
        topic_use_knn=bool(search.get("topic_use_knn", False)),
        d2q_versions=tuple(search.get("d2q_versions", ())),
        d2q_keep=float(search.get("d2q_keep", 0.7)),
        log_queries=bool(privacy.get("log_queries", True)),
        log_path=_resolve(root, privacy.get("log_path", "logs/queries.jsonl")),
        llm_base_url=str(llm.get("base_url", "")).rstrip("/"),
        llm_model=str(llm.get("model", "")),
        llm_api_key_env=str(llm.get("api_key_env", "ARCHIVE_RAG_API_KEY")),
        llm_workers=int(llm.get("workers", 4)),
    )
