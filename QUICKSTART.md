# 快速开始

简体中文 | [English](QUICKSTART.en.md)

以下命令在仓库根目录执行。Windows 用 `.venv\Scripts\activate`，Linux/macOS 用 `source .venv/bin/activate`。

## 1. 安装

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[semantic]"
```

只做关键词检索：

```bash
pip install -e .
```

## 2. 跑示例（不需要模型）

```bash
python -m archive_rag.cli --config demo/config.toml import-md demo/corpus --author demo
python -m archive_rag.cli --config demo/config.toml index --no-vectors
python -m archive_rag.cli --config demo/config.toml search 读书 笔记
```

应当看到《读书慢下来才有用》排在前面。

## 3. 下载模型（可选）

```bash
pip install modelscope
python scripts/download_models.py
```

默认先试魔搭，失败后自动转 Hugging Face；每个模型下载前会先询问。只用 Hugging Face：

```bash
python scripts/download_models.py --source hf
```

模型在 `models/`，约 4.3 GB，不随仓库分发。也可以放在别处，用环境变量指定：

```bash
set ARCHIVE_RAG_MODELS=D:\models
```

## 4. 建向量索引

```bash
python -m archive_rag.cli --config demo/config.toml index
python -m archive_rag.cli --config demo/config.toml ask --q "书读完了记不住" 读书 笔记
```

`index` 默认走增量：没改过的文章复用旧向量，只有新增或改动过的段落才重新编码。要强制全量重建，加 `--full`。

## 5. 用 npm 命令运行（可选）

本机已装 Python 和 `numpy`、`jieba`、`rank-bm25` 时，可以完全不安装 Python 包，直接用 `npx`（npm 包发布后可用；未发布前请从仓库安装）：

```bash
npx author-archive-rag --config demo/config.toml status
npx author-archive-rag --config demo/config.toml search 读书 笔记
```

`npx` 会把包下载到缓存，不写入全局环境。

## 6. 主题层与伪查询（可选）

主题层直接用正文开头的 `#标签#`：

```bash
python -m archive_rag.cli --config demo/config.toml build-topics --from-tags
python -m archive_rag.cli --config demo/config.toml topic 读书
```

有现成的主题对照表时，按 `SCHEMA.md` 的格式写成 JSONL，用 `--from` 导入，加 `--propagate` 可给未标注文章补主题。

伪查询需要一个 OpenAI 兼容端点（本地 LM Studio、Ollama 或云端均可），在 `config.toml` 的 `[llm]` 填 `base_url` 和 `model`：

```bash
python -m archive_rag.cli --config config.toml doc2query --src title --limit 20
python -m archive_rag.cli --config config.toml build-d2q --src title
```

然后在 `[search]` 的 `d2q_versions` 里写上 `["title"]`。生成很慢，先用 `--limit` 试跑；中断后重跑同一条命令会跳过已完成的篇目。

## 7. 接入自己的文集

1. 复制配置：`copy config.example.toml config.toml`。
2. 改 `[archive]` 下的 `db`、`author_ids`、`models_dir`、`index_dir`。
3. 导入 Markdown：

```bash
python -m archive_rag.cli --config config.toml import-md D:\my-archive --author me
```

4. 建索引并确认：

```bash
python -m archive_rag.cli --config config.toml index
python -m archive_rag.cli --config config.toml status
```

## 8. 验收

```bash
bash checks/smoke.sh
```

脚本会导入示例语料、建关键词索引、检索、读全文，并确认 `verify` 能拦住篡改过的引文。

## 常见问题

**报错“语料库不存在”**：检查 `config.toml` 里的 `db`，相对路径按配置文件所在目录解析。

**检索结果里没有语义通道**：`index` 时没有向量，或 `models_dir` 下没有模型。先跑 `python scripts/download_models.py`，再重建索引。

**中文输出乱码**：Windows 控制台设置 `set PYTHONIOENCODING=utf-8`。

**换显卡或换机器后结果变了**：`index/meta.json` 记录了构建信息；重建索引即可，语料不受影响。
