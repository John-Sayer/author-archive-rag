# Quick start

[简体中文](QUICKSTART.md) | English

Run these commands from the repository root. On Windows activate with `.venv\Scripts\activate`; on Linux/macOS use `source .venv/bin/activate`. If `archive-rag` is not on PATH, replace it with `python -m archive_rag.cli`.

## 1. Install

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[semantic]"
```

For keyword search only:

```bash
pip install -e .
```

## 2. Try the demo (no models needed)

```bash
archive-rag --config demo/config.toml import-md demo/corpus --author demo
archive-rag --config demo/config.toml index --no-vectors
archive-rag --config demo/config.toml search 读书 笔记
```

The article 《读书慢下来才有用》 should appear near the top.

## 3. Download the models (optional)

```bash
pip install modelscope
python scripts/download_models.py
```

The script asks before each model and tries ModelScope first, then Hugging Face. To use Hugging Face only:

```bash
python scripts/download_models.py --source hf
```

The models go into `models/` and take about 4.3 GB; they are not part of the repository. To keep them elsewhere:

```bash
set ARCHIVE_RAG_MODELS=D:\models
```

## 4. Build the vector index

```bash
archive-rag --config demo/config.toml index
archive-rag --config demo/config.toml ask --q "书读完了记不住" 读书 笔记
```

`index` is incremental by default: unchanged articles reuse their old vectors, and only new or edited chunks are encoded again. Add `--full` to rebuild everything.

## 5. Run through npm (optional)

If Python and `numpy`, `jieba`, `rank-bm25` are already installed, you can skip installing the Python package and call the wrapper with `npx` (available after the npm package is published; before that, install from the repository):

```bash
npx author-archive-rag --config demo/config.toml status
npx author-archive-rag --config demo/config.toml search 读书 笔记
```

`npx` caches the package; it does not write a global installation.

## 6. Topic layer and pseudo-queries (optional)

Build topics straight from `#tags#` at the start of each article:

```bash
archive-rag --config demo/config.toml build-topics --from-tags
archive-rag --config demo/config.toml topic 读书
```

If you already have a topic mapping, write it as JSONL in the format described in [SCHEMA.en.md](SCHEMA.en.md) and import it with `--from`. Add `--propagate` to fill in topics for unlabelled articles with kNN.

Pseudo-queries need an OpenAI-compatible endpoint (local LM Studio, Ollama, or a cloud service). Set `base_url` and `model` under `[llm]` in `config.toml`:

```bash
archive-rag --config config.toml doc2query --src title --limit 20
archive-rag --config config.toml build-d2q --src title
```

Then add `["title"]` to `d2q_versions` under `[search]`. Generation is slow; start with `--limit`. Re-running the same command skips finished documents.

## 7. Use your own archive

1. Copy the config: `cp config.example.toml config.toml` (Windows: `copy`).
2. Edit `db`, `author_ids`, `models_dir`, and `index_dir` under `[archive]`.
3. Import Markdown:

```bash
archive-rag --config config.toml import-md D:\my-archive --author me
```

4. Build the index and check:

```bash
archive-rag --config config.toml index
archive-rag --config config.toml status
```

## 8. Verify the install

```bash
bash checks/smoke.sh
```

The script imports the demo corpus, builds a keyword index, searches, reads a full article, and confirms that `verify` rejects a tampered quote.

## Troubleshooting

**"Corpus does not exist"**: check `db` in `config.toml`. Relative paths resolve against the config file.

**No semantic channel in results**: the index has no vectors, or `models_dir` has no models. Run `python scripts/download_models.py`, then rebuild the index.

**Mojibake in Chinese output on Windows**: run `set PYTHONIOENCODING=utf-8`.

**Results change after switching GPUs or machines**: `index/meta.json` records build details. Rebuild the index; the corpus is untouched.
