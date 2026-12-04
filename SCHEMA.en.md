# Data schema

[简体中文](SCHEMA.md) | English

## The content table

A corpus is a SQLite file with at least this table:

```sql
create table content(
  source       text,      -- source id, e.g. zhihu / local / messages
  type         text,      -- answer / article / note / message
  id           text primary key,
  title        text,      -- title; answer titles are often other people's questions
  url          text,
  published_at text,      -- ISO date or empty
  text         text,      -- body
  complete     integer,   -- 1: searchable, 0: skipped
  author_id    text,      -- author id, matched against author_ids in the config
  body_sha256  text,      -- body hash, used for deduplication
  extra        text       -- arbitrary extra data
)
```

Every column except `extra` is read; `body_sha256` and `extra` may be empty.

## Title policy

Titles of `article` and `note` documents are usually written by the author and participate in retrieval. Titles of `answer` and `message` documents are often someone else's question or the opening of a message and are excluded by default. This is controlled by `use_title` and `keep_title_types` in `config.toml`.

Changing the title policy requires rebuilding the index. `index/meta.json` records the choices and refuses to start when they no longer match.

## Chunking

Long articles merge paragraphs into 200–400 character chunks, with adjacent chunks overlapping by one paragraph. Conversations are first split into time windows by `import-messages`; each window becomes a document with `type=message`, keeping speakers and timestamps in the body.

## Index artifacts

```text
index/
  chunks.sqlite   -- chunks(row, type, doc_id, seq, title, tag, text)
  vectors.npy     -- float16, one row per chunks.row; absent with --no-vectors
  bm25.pkl        -- cache built on the first search
  meta.json       -- article count, chunk count, model, build time, title policy
```

The index can be deleted and rebuilt at any time; the corpus is read-only.

## Conversation input

`import-messages` reads JSONL, one object per line:

```json
{"time": "2026-01-02 21:14", "speaker": "Zhang San", "text": "Working late again"}
```

A gap longer than `--gap` minutes (default 30) starts a new window. Only the person named by `--speaker` is indexed; other speakers remain in the body as context.

## Topic input

`build-topics --from` reads JSONL, one object per line:

```json
{"doc_id": "abc123", "topics": [
  {"kind": "tag", "label": "avoidance", "text": "topic: avoidance"},
  {"kind": "node", "label": "self/ability/application", "text": "self: ability: application. Official definition..."},
  {"kind": "coll", "label": "reader collection", "text": "collection name. Introduction..."}
]}
```

`kind` is `tag`, `node`, or `coll`; `text` is used to compute the topic vector and defaults to `topic: <label>`. `build-topics --from-tags` needs no input file and reads `#tags#` at the start of each article.

Output: `index/topics.sqlite` (tables `topics` and `doc_topics`) and `index/topic_vectors.npy`. `--propagate` fills topics for unlabelled articles with kNN; propagated topics participate in retrieval but are not displayed.

## Pseudo-queries

`doc2query --src <version>` calls the OpenAI-compatible endpoint under `[llm]`, generates five reader questions per article, and writes `index/d2q_<version>.jsonl`. It can resume after an interruption.

`build-d2q --src <version>` vectorizes the questions and computes each question's best similarity to a chunk of its own article (fit). Output: `index/d2q_<version>.npy` and `.sqlite`.

Retrieval uses only questions whose fit is in the top `d2q_keep` share (default 70%), so questions the model invented are less likely to pull in unrelated articles.
