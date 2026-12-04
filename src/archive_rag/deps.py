"""可选依赖检查：缺什么就说清楚怎么装。"""

from __future__ import annotations


class MissingDependencyError(RuntimeError):
    """缺少可选 Python 包，调用方可以据此降级。"""


def require_semantic():
    """导入 torch 和 sentence-transformers，缺了就说明安装方法。"""
    try:
        import torch
        from sentence_transformers import CrossEncoder, SentenceTransformer
    except ImportError as exc:
        raise MissingDependencyError(
            f"缺少 Python 包：{exc.name or exc}；安装语义依赖：pip install -e \".[semantic]\""
        ) from exc
    return torch, SentenceTransformer, CrossEncoder
