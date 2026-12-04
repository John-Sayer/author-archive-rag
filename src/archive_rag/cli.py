"""命令行入口。"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import __version__, commands, d2q, index, topics
from .config import load
from .importers.markdown import import_markdown
from .importers.messages import import_messages


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="archive-rag", description="本地作者文集检索")
    ap.add_argument("--config", default=os.environ.get("ARCHIVE_RAG_CONFIG") or "config.toml",
                    help="配置文件路径")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("index", help="建索引（默认只重算改动过的文章）")
    p.add_argument("--limit", type=int, help="只索引前 N 篇，用于试跑")
    p.add_argument("--no-vectors", action="store_true", help="只建关键词索引，不加载模型")
    p.add_argument("--full", action="store_true", help="全量重建，不复用旧索引")
    p.add_argument("--batch-size", type=int, default=64)

    p = sub.add_parser("build-topics", help="建主题层")
    p.add_argument("--from", dest="source", type=Path, help="topics.jsonl")
    p.add_argument("--from-tags", action="store_true", help="直接取正文开头的 #标签#")
    p.add_argument("--propagate", action="store_true", help="用 kNN 给未标注文章补主题")

    p = sub.add_parser("doc2query", help="让模型生成读者会怎么问")
    p.add_argument("--src", default="title", help="版本名，对应 index/d2q_<src>.jsonl")
    p.add_argument("--limit", type=int, help="只生成前 N 篇，用于试跑")
    p.add_argument("--no-title", action="store_true", help="不把标题交给模型（标题常是别人的提问）")

    p = sub.add_parser("build-d2q", help="为伪查询建向量和贴合度")
    p.add_argument("--src", default="title")

    p = sub.add_parser("ask", help="混合检索，输出候选")
    p.add_argument("--q", required=True, help="一句中性的处境描述")
    p.add_argument("terms", nargs="*", help="关键词")
    p.add_argument("--top", type=int)

    p = sub.add_parser("story", help="按原话和多个搜索方向分别检索")
    p.add_argument("--q", required=True, help="用户原话")
    p.add_argument("--angle", action="append", default=[], help="搜索方向，可重复")
    p.add_argument("--per", type=int, default=3)

    p = sub.add_parser("search", help="只用关键词检索")
    p.add_argument("terms", nargs="+")
    p.add_argument("--top", type=int, default=10)

    p = sub.add_parser("topic", help="按主题浏览")
    p.add_argument("words", nargs="+")
    p.add_argument("--top", type=int, default=20)

    p = sub.add_parser("feedback", help="记录对上次 ask 结果的反馈")
    p.add_argument("args", nargs="+")

    p = sub.add_parser("read", help="读全文")
    p.add_argument("id")

    p = sub.add_parser("verify", help="核对引文")
    p.add_argument("id")
    p.add_argument("quote")

    sub.add_parser("status", help="查看索引、主题、伪查询与语料状态")

    p = sub.add_parser("import-md", help="导入 Markdown 文集")
    p.add_argument("path", type=Path)
    p.add_argument("--author", required=True)

    p = sub.add_parser("import-messages", help="导入会话 JSONL")
    p.add_argument("path", type=Path)
    p.add_argument("--speaker", required=True)
    p.add_argument("--gap", type=int, default=30, help="超过多少分钟切一个新窗口")
    return ap


def main(argv: list[str] | None = None) -> int:
    # 模型只从本机目录加载，避免 HuggingFace 库联网
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    args = _parser().parse_args(argv)
    try:
        cfg = load(args.config)
        if args.cmd == "import-md":
            meta = import_markdown(cfg.db, args.path, args.author)
            print(f"已写入 {meta['written']} 篇到 {cfg.db}（正文重复 {meta['duplicates']} 篇，沿用已有编号）")
            return 0
        if args.cmd == "import-messages":
            n = import_messages(cfg.db, args.path, args.speaker, args.gap)
            print(f"已导入 {n} 个会话窗口到 {cfg.db}")
            return 0
        if args.cmd == "index":
            meta = index.build(cfg, args.limit, args.no_vectors, args.batch_size, args.full)
            inc = meta["incremental"]
            print(f"索引完成：{meta['docs']} 篇 / {meta['chunks']} 段 → {cfg.index_dir}")
            print(f"  复用 {inc['reused_docs']} 篇，重算 {inc['encoded_docs']} 篇 / {inc['encoded_chunks']} 段")
            return 0
        if args.cmd == "build-topics":
            meta = topics.build(cfg, args.source, args.from_tags, args.propagate)
            print(f"主题层完成：{meta['topics']} 个主题，{meta['links']} 条对应，kNN {meta['knn']} 条")
            return 0
        if args.cmd == "doc2query":
            meta = d2q.generate(cfg, args.src, args.limit, no_title=args.no_title)
            print(f"已生成 {meta['generated']} 篇（跳过 {meta['skipped']} 篇，失败 {meta.get('error_count', 0)} 篇）")
            for err in meta.get("errors", []):
                print(f"  失败：{err}")
            return 0
        if args.cmd == "build-d2q":
            meta = d2q.build(cfg, args.src)
            print(f"伪查询索引完成：{meta['docs']} 篇，{meta['questions']} 条提问")
            return 0
        if args.cmd == "ask":
            return commands.ask(cfg, args.q, args.terms, args.top)
        if args.cmd == "story":
            return commands.story(cfg, args.q, args.angle, args.per)
        if args.cmd == "search":
            return commands.search(cfg, args.terms, args.top)
        if args.cmd == "topic":
            return commands.topic_browse(cfg, args.words, args.top)
        if args.cmd == "feedback":
            return commands.feedback(cfg, args.args)
        if args.cmd == "read":
            return commands.read(cfg, args.id)
        if args.cmd == "verify":
            return commands.verify(cfg, args.id, args.quote)
        if args.cmd == "status":
            return commands.status(cfg)
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        print(f"STOP: {exc}", file=sys.stderr)
        return 2
    except ImportError as exc:
        print(
            f"STOP: 缺少 Python 包：{exc.name or exc}；安装基础依赖："
            "pip install numpy jieba rank-bm25",
            file=sys.stderr,
        )
        return 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
