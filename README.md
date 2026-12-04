# author-archive-rag

简体中文 | [English](README.en.md)

![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)
![Python](https://img.shields.io/badge/python-%3E%3D3.11-blue.svg)
![Node](https://img.shields.io/badge/node-%3E%3D18-green.svg)
![Local-First](https://img.shields.io/badge/mode-local--first-brightgreen.svg)

面向个人文集与长文本归档的本地检索与引文核对工具。支持关键词、语义向量、主题层与伪查询四路混合检索，提供全文阅读与逐字引文核对，并可作为 Agent Skill 接入 AI 客户端。

> 本仓库仅包含源代码、数据规范与原创示例语料，不附带真实文集与模型权重。

## 目录

- [核心特性](#核心特性)
- [工作原理](#工作原理)
- [环境要求](#环境要求)
- [安装](#安装)
- [快速开始](#快速开始)
- [配置与环境变量](#配置与环境变量)
- [命令参考](#命令参考)
- [AI 客户端集成](#ai-客户端集成)
- [目录结构](#目录结构)
- [开发与测试](#开发与测试)
- [隐私与离线说明](#隐私与离线说明)
- [许可协议](#许可协议)

## 核心特性

- **四路混合检索与重排**：融合 BM25（`jieba`）、语义向量（`bge-m3`）、主题层与伪查询（Doc2Query），通过 RRF 合并后使用 `bge-reranker-v2-m3` 重排。
- **两种检索入口**：`ask` 适合一个明确的问题；`story` 接收一段完整经历，按多个搜索方向分组召回不同角度的原文。
- **逐字引文核对**：`verify` 忽略标点与空白比对原文，不匹配时直接拒绝，避免把概括误标为原话。
- **多种语料入口**：内置 Markdown 目录导入器与按时间切窗的会话 JSONL 导入器，也可直接指向符合 [SCHEMA.md](SCHEMA.md) 的现有 SQLite 数据库（只读）。
- **增量索引**：按正文、类型与标题策略哈希复用旧向量，重复导入不产生重复篇目。
- **可以先只用关键词**：未建向量索引、未安装语义依赖时，仍可按关键词检索；语义通道需要本地模型，缺失时会提示下载方式。
- **原生适配 AI 技能**：附带标准 `SKILL.md` 与一键安装脚本，支持 Claude Code、OpenCode 及其他兼容 Agent Skills 的客户端。

## 工作原理

```text
语料来源（Markdown / 会话 JSONL / SQLite content 表，原始库只读）
  │
  ▼
切块与索引（chunks.sqlite / vectors.npy / topics.sqlite / d2q_*.npy）
  │
  ▼
四路召回（BM25 + 语义向量 + 主题层 + 伪查询）─► RRF 融合 ─► bge-reranker-v2-m3 重排
  │
  ▼
输出候选 ─► read 全文复核 ─► verify 逐字引文核对 ─► feedback 记录反馈
```

## 环境要求

- **Python**：3.11 或更高版本（必需）
- **Node.js**：18 或更高版本（仅在使用 `npx` 运行时需要）
- **硬件与存储**：仅关键词检索无需显卡；完整语义检索与重排需下载约 4.3 GB 本地模型，建议使用支持 CUDA 的显卡以加速建索引与重排，无显卡时在 CPU 上运行。

## 安装

### 通过 Python 安装（推荐）

```bash
git clone https://github.com/John-Sayer/author-archive-rag.git
cd author-archive-rag
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux / macOS: source .venv/bin/activate

# 完整安装（含语义检索与重排）
pip install -e ".[semantic]"

# 或仅安装关键词检索依赖
pip install -e .
```

安装完成后即可直接使用 `archive-rag` 命令，也可在仓库根目录运行 `python -m archive_rag.cli`。

### 通过 `npx` 直接运行

`author-archive-rag` 同时提供 npm 包装器。npm 包发布后可直接用 `npx` 调用；未发布前，请按上一节从仓库安装。包装器只调用本机 Python，不做自动安装。

```bash
pip install numpy jieba rank-bm25
npx author-archive-rag --config config.toml status
```

> 命名对应关系：仓库与 npm 包名为 `author-archive-rag`，Python CLI 命令为 `archive-rag`，AI 技能名称为 `author-archive`。

## 快速开始

### 1. 用内置示例体验（无需下载模型）

仓库在 `demo/corpus/` 中内置了 6 篇原创示例文章：

```bash
archive-rag --config demo/config.toml import-md demo/corpus --author demo
archive-rag --config demo/config.toml index --no-vectors
archive-rag --config demo/config.toml search 读书 笔记
```

### 2. 下载本地模型并开启语义检索

```bash
pip install modelscope   # 或 huggingface_hub
python scripts/download_models.py
archive-rag --config demo/config.toml index
archive-rag --config demo/config.toml ask --q "书读完了记不住" 读书 笔记
```

`download_models.py` 在下载每个模型前会先询问确认，默认依次尝试魔搭（ModelScope）与 Hugging Face，并在完成后按 `scripts/models.sha256` 校验哈希。

### 3. 接入自己的文集

```bash
cp config.example.toml config.toml
# 编辑 config.toml，设置 db、author_ids、models_dir、index_dir

archive-rag --config config.toml import-md /path/to/notes --author me
archive-rag --config config.toml index
archive-rag --config config.toml status
```

更多用法与故障排查见 [QUICKSTART.md](QUICKSTART.md)，数据表与导入格式见 [SCHEMA.md](SCHEMA.md)。

## 配置与环境变量

配置文件中的相对路径一律相对于配置文件所在目录解析，因此可以从任意工作目录执行命令。

| 配置项 / 环境变量 | 说明 | 默认值 |
| --- | --- | --- |
| `archive.db` | 语料 SQLite 路径（需含 `content` 表） | `archive.sqlite` |
| `archive.author_ids` | 参与索引的作者 ID 列表，留空表示全部 | 留空；示例配置为 `["demo"]` |
| `archive.models_dir` | 本地模型目录，下含两个 bge 模型文件夹 | `models` |
| `archive.index_dir` | 索引产物输出目录，可随时删除重建 | `index` |
| `search.use_title` | 是否让所有篇目的标题参与检索 | `false` |
| `search.keep_title_types` | 始终保留标题参与检索的篇目类型 | `["article", "note"]` |
| `search.topic_use_knn` | 检索时是否启用 kNN 传播补全的主题 | `false` |
| `search.d2q_versions` | 启用的伪查询版本列表 | `[]` |
| `privacy.log_queries` | 是否在本机记录查询与反馈日志 | `true` |
| `ARCHIVE_RAG_CONFIG` | 默认配置文件路径，可被 `--config` 覆盖 | `config.toml` |
| `ARCHIVE_RAG_MODELS` | 覆盖配置中的本地模型目录路径 | 未设置 |
| `ARCHIVE_RAG_API_KEY` | `doc2query` 调用 LLM 时读取密钥的变量名，可在 `[llm]` 中改 | 未设置 |

## 命令参考

| 命令 | 用途 | 常用参数 |
| --- | --- | --- |
| `archive-rag import-md <路径>` | 导入 Markdown 文集 | `--author <id>` |
| `archive-rag import-messages <路径.jsonl>` | 按时间切窗导入会话记录 | `--speaker <名字>`、`--gap 30` |
| `archive-rag index` | 建立或增量更新索引 | `--no-vectors`、`--full`、`--limit N` |
| `archive-rag build-topics` | 构建主题层与主题向量 | `--from <jsonl>`、`--from-tags`、`--propagate` |
| `archive-rag doc2query` | 生成读者视角的伪查询 | `--src <版本名>`、`--no-title`、`--limit N` |
| `archive-rag build-d2q` | 为伪查询计算向量与贴合度 | `--src <版本名>` |
| `archive-rag ask` | 混合检索并输出候选列表 | `--q "处境描述"`、`[关键词…]`、`--top N` |
| `archive-rag story` | 按原话与多个搜索方向分组检索 | `--q "原话"`、`--angle "方向"`、`--per 3` |
| `archive-rag search <词…>` | 仅关键词（BM25）检索 | `--top 10` |
| `archive-rag topic <词或主题名>` | 查找相近主题或列出主题下文章 | `--top 20` |
| `archive-rag read <编号>` | 输出单篇文章完整原文 | 无 |
| `archive-rag verify <编号> "引文"` | 逐字核对引文（忽略标点空白） | 无 |
| `archive-rag feedback <名次…> <标签>` | 记录对最近一次检索结果的反馈 | 如 `feedback 1 3 有用` |
| `archive-rag status` | 查看索引、主题、伪查询与语料状态 | 无 |

## AI 客户端集成

仓库提供标准技能文件 [skill/SKILL.md](skill/SKILL.md)，可一键安装到客户端技能目录：

```bash
# Claude Code (~/.claude/skills/author-archive/)
python scripts/install_skill.py --client claude

# OpenCode (~/.agents/skills/author-archive/)
python scripts/install_skill.py --client opencode

# 其他兼容 Agent Skills 的客户端
python scripts/install_skill.py --target /path/to/client/skills
```

安装后设置环境变量 `ARCHIVE_RAG_CONFIG` 指向你的 `config.toml`，重启会话即可自动生效。完整说明见 [skill/README.md](skill/README.md)。

## 目录结构

```text
author-archive-rag/
├── bin/                   # npx 入口包装器
├── checks/                # 冒烟、增量、隐私扫描与发布前验收脚本
├── demo/                  # 示例配置与 6 篇原创示例文章
├── scripts/               # 模型下载校验与技能安装脚本
├── skill/                 # AI 技能本体（SKILL.md）与安装说明
├── src/archive_rag/       # 核心源码（切块、索引、混合检索、主题、伪查询、导入器）
├── config.example.toml    # 配置模板
├── README.md              # 中文说明（本文件）
├── README.en.md           # 英文说明
├── QUICKSTART.md          # 完整上手指南
├── SCHEMA.md              # 语料表、会话、主题与伪查询数据规范
├── PRIVACY.md             # 隐私与离线运行说明
├── CONTRIBUTING.zh.md     # 中文贡献指南
├── CONTRIBUTING.md        # 英文贡献指南
└── CHANGELOG.md           # 版本更新记录
```

## 开发与测试

提交改动前请运行以下检查脚本：

```bash
bash checks/smoke.sh         # 无模型冒烟测试（导入、索引、检索、读全文、引文核对）
bash checks/incremental.sh   # 增量索引与重复导入验收
bash checks/privacy_scan.sh  # 敏感文件、个人路径与疑似密钥扫描
bash checks/release.sh       # 发布前全套检查与版本号一致性校验
```

代码约定与提交流程见 [CONTRIBUTING.zh.md](CONTRIBUTING.zh.md)，版本变更记录见 [CHANGELOG.md](CHANGELOG.md)。

## 隐私与离线说明

- **默认离线**：检索、建索引与引文核对均在本机执行，程序自动设置 `HF_HUB_OFFLINE=1` 与 `TRANSFORMERS_OFFLINE=1`，不发送遥测。
- **联网边界**：仅在主动运行 `scripts/download_models.py` 下载模型，或运行 `doc2query` 调用 `[llm]` 中配置的外部接口时才会联网。
- **本地日志**：查询日志默认写入本机 `logs/queries.jsonl`，可通过 `privacy.log_queries = false` 关闭。
- **数据责任**：使用者应确保所导入文本具有合法使用权，避免将个人语料、索引与日志提交至公开仓库。详见 [PRIVACY.md](PRIVACY.md)。

## 许可协议

- 源代码采用 [Apache-2.0](LICENSE) 许可协议。
- 文档采用 CC BY 4.0 许可协议。
- `demo/corpus/` 原创示例语料采用 CC BY 4.0 许可协议。
- 第三方组件与模型许可声明见 [NOTICE](NOTICE)。
