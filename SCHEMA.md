# 数据规范

简体中文 | [English](SCHEMA.en.md)

## content 表

语料库是一个 SQLite 文件，至少包含这张表：

```sql
create table content(
  source       text,      -- 来源标识，如 zhihu / local / messages
  type         text,      -- answer / article / note / message
  id           text primary key,
  title        text,      -- 篇名；回答类篇名常是别人的提问
  url          text,
  published_at text,      -- ISO 日期或空
  text         text,      -- 正文
  complete     integer,   -- 1 参与检索，0 跳过
  author_id    text,      -- 作者标识，配合 config 的 author_ids
  body_sha256  text,      -- 正文哈希，用于去重
  extra        text       -- 任意附加信息
)
```

除 `extra` 外，其余字段都会被读取；`body_sha256` 和 `extra` 可以为空。

## 标题策略

`type` 为 `article`、`note` 时，标题通常由作者自己起，参与检索；`answer`、`message` 的标题往往是别人的提问或消息开头，默认不参与。由 `config.toml` 的 `use_title` 和 `keep_title_types` 控制。

改动标题策略后必须重建索引，`index/meta.json` 会记录当时的选择并在不匹配时拒绝启动。

## 切块

长文按 200–400 字合并段落，相邻块重叠一段。会话由 `import-messages` 预先按时间切窗，每个窗口写成一篇 `type=message` 的文档，正文保留说话人和时间。

## 索引产物

```text
index/
  chunks.sqlite   -- chunks(row, type, doc_id, seq, title, tag, text)
  vectors.npy     -- float16，每行对应 chunks.row；--no-vectors 时不生成
  bm25.pkl        -- 首次检索时生成的缓存
  meta.json       -- 篇数、段数、模型、构建时间、标题策略
```

索引可以随时删除重建，原始语料只读。

## 会话输入格式

`import-messages` 接受 JSONL，每行：

```json
{"time": "2026-01-02 21:14", "speaker": "张三", "text": "今天加班到很晚"}
```

超过 `--gap` 分钟（默认 30）切一个新窗口。只给 `--speaker` 指定的人建索引，窗口里其他人的话保留在正文中作为上下文。

## 主题输入格式

`build-topics --from` 接受 JSONL，每行：

```json
{"doc_id": "abc123", "topics": [
  {"kind": "tag", "label": "逃避", "text": "主题：逃避"},
  {"kind": "node", "label": "与自己/与能力/运用", "text": "与自己：与能力：运用。官方定义……"},
  {"kind": "coll", "label": "读者专辑名", "text": "专辑名。简介……"}
]}
```

`kind` 取 `tag`、`node`、`coll`；`text` 用于算主题向量，省略时用 `主题：<label>`。
`build-topics --from-tags` 不需要输入文件，直接取每篇正文开头的 `#标签#`。

输出 `index/topics.sqlite`（topics 与 doc_topics 两张表）和 `index/topic_vectors.npy`。
`--propagate` 会用 kNN 给未标注文章补主题，补出来的主题只参与检索，不显示。

## 伪查询

`doc2query --src <版本名>` 调用 `[llm]` 里配置的 OpenAI 兼容端点，每篇生成 5 个读者提问，写入 `index/d2q_<版本名>.jsonl`，可断点续跑。

`build-d2q --src <版本名>` 为提问算向量，并计算每条提问与本篇段落的最高相似度（贴合度），输出 `index/d2q_<版本名>.npy` 和 `.sqlite`。

检索时只使用贴合度排前 `d2q_keep`（默认 70%）的提问，避免模型编出原文没有讨论的问题。
