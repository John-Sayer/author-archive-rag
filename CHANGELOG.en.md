# Changelog

[简体中文](CHANGELOG.md) | English

## 1.0.0 (2026-12-03)

First public version.

- Hybrid retrieval: keyword (jieba + BM25), semantic (bge-m3), topic layer, and pseudo-queries, merged with RRF and reranked.
- Topic layer: import generic JSONL, build from `#tags#` in article bodies, fill with kNN, and browse by topic.
- Pseudo-queries: generate reader questions through an OpenAI-compatible endpoint, filter by fit, and combine several versions.
- Import: Markdown collections and chat JSONL; chats are split into time windows with other speakers kept as context.
- Incremental indexing: unchanged articles reuse their vectors; re-importing does not add duplicates.
- Quote verification: compare word for word, ignoring punctuation and whitespace; reject any mismatch.
- Commands: `ask`, `story`, `search`, `topic`, `read`, `verify`, `feedback`, `status`.
- Distribution: pip install and an npm wrapper; the skill works in Claude Code, OpenCode, and other Agent Skills clients.
- Not included: any real corpus or example question set.

## 0.1.0 (2026-12-03)

Internal starting point: retrieval, import, and quote verification.
