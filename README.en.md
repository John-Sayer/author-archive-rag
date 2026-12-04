# author-archive-rag

[简体中文](README.md) | English

![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)
![Python](https://img.shields.io/badge/python-%3E%3D3.11-blue.svg)
![Node](https://img.shields.io/badge/node-%3E%3D18-green.svg)
![Local-First](https://img.shields.io/badge/mode-local--first-brightgreen.svg)

Local-first retrieval and quote verification for a personal archive or a long-text collection. It combines keyword search, semantic vectors, a topic layer, and generated pseudo-queries, then lets you read the original articles and verify every quote word for word. It also ships as an Agent Skill for AI clients.

> This repository contains source code, the data schema, and original demo articles only. It does not ship a real archive or model weights.

## Contents

- [Features](#features)
- [How it works](#how-it-works)
- [Requirements](#requirements)
- [Installation](#installation)
- [Quick start](#quick-start)
- [Configuration and environment variables](#configuration-and-environment-variables)
- [Command reference](#command-reference)
- [AI client integration](#ai-client-integration)
- [Repository layout](#repository-layout)
- [Development and tests](#development-and-tests)
- [Privacy and offline behavior](#privacy-and-offline-behavior)
- [License](#license)

## Features

- **Four retrieval channels with reranking**: BM25 (`jieba`), semantic vectors (`bge-m3`), the topic layer, and pseudo-queries (Doc2Query), merged with RRF and reranked by `bge-reranker-v2-m3`.
- **Two entry points**: `ask` for a clear question; `story` takes a full personal account and retrieves from several search angles.
- **Word-for-word quote verification**: `verify` ignores punctuation and whitespace; a mismatch is rejected, so a summary cannot be passed off as the author's words.
- **Several corpus inputs**: Markdown directories, chat JSONL split into time windows, or an existing SQLite database with the [SCHEMA.md](SCHEMA.en.md) layout (opened read-only).
- **Incremental indexing**: unchanged articles reuse their old vectors; importing the same article again does not create duplicates.
- **Keyword-only mode**: without a vector index or the semantic extras, keyword search still works. The semantic channels need local models and tell you how to download them when missing.
- **Agent Skill included**: a standard `SKILL.md` plus a one-command installer for Claude Code, OpenCode, and other clients that load Agent Skills.

## How it works

```text
Corpus (Markdown / chat JSONL / SQLite content table, opened read-only)
  │
  ▼
Chunking and indexing (chunks.sqlite / vectors.npy / topics.sqlite / d2q_*.npy)
  │
  ▼
Four channels (BM25 + semantic vectors + topics + pseudo-queries) ─► RRF ─► bge-reranker-v2-m3
  │
  ▼
Candidates ─► read full text ─► verify quotes ─► feedback
```

## Requirements

- **Python**: 3.11 or newer (required)
- **Node.js**: 18 or newer (only for `npx`)
- **Hardware and storage**: keyword search needs no GPU. Full semantic search and reranking use about 4.3 GB of local models. A CUDA GPU speeds up indexing and reranking; without one, everything runs on the CPU.

## Installation

### Install with Python (recommended)

```bash
git clone https://github.com/John-Sayer/author-archive-rag.git
cd author-archive-rag
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux / macOS: source .venv/bin/activate

# Full install (semantic search and reranking)
pip install -e ".[semantic]"

# Or keyword search only
pip install -e .
```

The `archive-rag` command is then available. Inside the repository you can also run `python -m archive_rag.cli`.

### Run through `npx`

The repository is also an npm wrapper named `author-archive-rag`. Once the npm package is published, `npx` works directly; before that, install from the repository as above. The wrapper only calls the local Python and never installs anything.

```bash
pip install numpy jieba rank-bm25
npx author-archive-rag --config config.toml status
```

> Names: the repository and npm package are `author-archive-rag`, the CLI command is `archive-rag`, and the skill directory is `author-archive`.

## Quick start

### 1. Try the demo (no model download)

Six original demo articles live in `demo/corpus/`:

```bash
archive-rag --config demo/config.toml import-md demo/corpus --author demo
archive-rag --config demo/config.toml index --no-vectors
archive-rag --config demo/config.toml search 读书 笔记   # reading, notes
```

### 2. Download the models and enable semantic search

```bash
pip install modelscope   # or huggingface_hub
python scripts/download_models.py
archive-rag --config demo/config.toml index
archive-rag --config demo/config.toml ask --q "书读完了记不住" 读书 笔记
```

`download_models.py` asks before each model, tries ModelScope and then Hugging Face, and verifies the files against `scripts/models.sha256`.

### 3. Use your own archive

```bash
cp config.example.toml config.toml
# edit db, author_ids, models_dir, index_dir

archive-rag --config config.toml import-md /path/to/notes --author me
archive-rag --config config.toml index
archive-rag --config config.toml status
```

More usage and troubleshooting: [QUICKSTART.en.md](QUICKSTART.en.md). Data layout and import formats: [SCHEMA.en.md](SCHEMA.en.md).

## Configuration and environment variables

Relative paths in the config resolve against the config file, so commands work from any directory.

| Setting / variable | Meaning | Default |
| --- | --- | --- |
| `archive.db` | SQLite corpus with a `content` table | `archive.sqlite` |
| `archive.author_ids` | Author IDs to index; empty means all | empty; the example sets `["demo"]` |
| `archive.models_dir` | Local model directory containing the two bge folders | `models` |
| `archive.index_dir` | Index output directory; safe to delete and rebuild | `index` |
| `search.use_title` | Let every article title participate in retrieval | `false` |
| `search.keep_title_types` | Article types whose titles always participate | `["article", "note"]` |
| `search.topic_use_knn` | Use kNN-propagated topics during retrieval | `false` |
| `search.d2q_versions` | Enabled pseudo-query versions | `[]` |
| `privacy.log_queries` | Write query and feedback logs locally | `true` |
| `ARCHIVE_RAG_CONFIG` | Default config path, overridden by `--config` | `config.toml` |
| `ARCHIVE_RAG_MODELS` | Override the model directory from the config | unset |
| `ARCHIVE_RAG_API_KEY` | Environment variable read by `doc2query` for the LLM key; configurable under `[llm]` | unset |

## Command reference

| Command | Purpose | Common options |
| --- | --- | --- |
| `archive-rag import-md <path>` | Import a Markdown archive | `--author <id>` |
| `archive-rag import-messages <path.jsonl>` | Import chat logs split by time gaps | `--speaker <name>`, `--gap 30` |
| `archive-rag index` | Build or incrementally update the index | `--no-vectors`, `--full`, `--limit N` |
| `archive-rag build-topics` | Build the topic layer and vectors | `--from <jsonl>`, `--from-tags`, `--propagate` |
| `archive-rag doc2query` | Generate reader-voice pseudo-queries | `--src <name>`, `--no-title`, `--limit N` |
| `archive-rag build-d2q` | Vectorize pseudo-queries and compute fit | `--src <name>` |
| `archive-rag ask` | Hybrid retrieval, prints candidates | `--q "situation"`, `[terms…]`, `--top N` |
| `archive-rag story` | Group retrieval by the user's words and angles | `--q "words"`, `--angle "angle"`, `--per 3` |
| `archive-rag search <terms…>` | Keyword-only (BM25) search | `--top 10` |
| `archive-rag topic <words>` | Find similar topics or list their articles | `--top 20` |
| `archive-rag read <id>` | Print one article in full | none |
| `archive-rag verify <id> "quote"` | Verify a quote, ignoring punctuation and whitespace | none |
| `archive-rag feedback <ranks…> <label>` | Record feedback on the last result | e.g. `feedback 1 3 useful` |
| `archive-rag status` | Show index, topic, pseudo-query, and corpus status | none |

## AI client integration

The skill lives at [skill/SKILL.md](skill/SKILL.md). Install it with one command:

```bash
# Claude Code (~/.claude/skills/author-archive/)
python scripts/install_skill.py --client claude

# OpenCode (~/.agents/skills/author-archive/)
python scripts/install_skill.py --client opencode

# Any other Agent Skills client
python scripts/install_skill.py --target /path/to/client/skills
```

Then set `ARCHIVE_RAG_CONFIG` to your `config.toml` and start a new session. Details: [skill/README.en.md](skill/README.en.md).

## Repository layout

```text
author-archive-rag/
├── bin/                   # npx entry wrapper
├── checks/                # smoke, incremental, privacy, release checks
├── demo/                  # demo config and 6 original articles
├── scripts/               # model download and skill installer
├── skill/                 # Agent Skill (SKILL.md) and install notes
├── src/archive_rag/       # chunking, indexing, retrieval, topics, d2q, importers
├── config.example.toml    # config template
├── README.md              # Chinese README
├── README.en.md           # English README (this file)
├── QUICKSTART.md          # Chinese quick start
├── QUICKSTART.en.md       # English quick start
├── SCHEMA.md              # Chinese data schema
├── SCHEMA.en.md           # English data schema
├── PRIVACY.md             # Chinese privacy notes
├── PRIVACY.en.md          # English privacy notes
├── CONTRIBUTING.zh.md     # Chinese contributing guide
├── CONTRIBUTING.md        # English contributing guide
└── CHANGELOG.md           # version history
```

## Development and tests

Run these before sending a change:

```bash
bash checks/smoke.sh         # no-model smoke test: import, index, search, read, verify
bash checks/incremental.sh   # incremental indexing and duplicate imports
bash checks/privacy_scan.sh  # sensitive files, personal paths, likely secrets
bash checks/release.sh       # full release check plus version consistency
```

Coding rules: [CONTRIBUTING.md](CONTRIBUTING.md). Version history: [CHANGELOG.en.md](CHANGELOG.en.md).

## Privacy and offline behavior

- **Offline by default**: retrieval, indexing, and quote verification run locally. The program sets `HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1` and sends no telemetry.
- **Network boundary**: only `scripts/download_models.py`, or `doc2query` against the endpoint configured under `[llm]`, makes network requests, and only when you run them.
- **Local logs**: queries are written to `logs/queries.jsonl` on this machine; disable with `privacy.log_queries = false`.
- **Your data**: make sure you have the right to use the texts you import, and never commit a personal corpus, index, or query log to a public repository. See [PRIVACY.en.md](PRIVACY.en.md).

## License

- Source code: [Apache-2.0](LICENSE).
- Documentation: CC BY 4.0.
- `demo/corpus/`: CC BY 4.0.
- Third-party components and models: see [NOTICE](NOTICE).
