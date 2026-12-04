# 技能：从自己的文集里找阅读篇目

简体中文 | [English](README.en.md)

`SKILL.md` 教 AI 在本机文集里检索、推荐原文，并在引用前核对。Claude Code、OpenCode 以及支持 Agent Skills 的客户端都能用。

## 前提

1. 文集已经导入并建好索引（见 `QUICKSTART.md`）。
2. 有一份指向该文集的 `config.toml`。
3. 有 `archive-rag` 命令，或者有 Node 18+ 用 `npx` 运行。

## 安装

在仓库根目录执行：

```bash
python scripts/install_skill.py --client claude     # ~/.claude/skills/author-archive/
python scripts/install_skill.py --client opencode   # ~/.agents/skills/author-archive/
```

客户端用别的技能目录时，把父目录传进去：

```bash
python scripts/install_skill.py --target D:/my-client/skills
```

手工安装：在客户端的技能目录里建一个 `author-archive` 文件夹，把 `SKILL.md` 复制进去。OpenCode 也可以放在项目的 `.opencode/skill/author-archive/` 下。

## 指向自己的文集

设置一次配置路径：

```bash
# Windows
setx ARCHIVE_RAG_CONFIG "D:\my-archive\config.toml"

# Linux / macOS
export ARCHIVE_RAG_CONFIG="$HOME/my-archive/config.toml"
```

也可以直接在对话里告诉 AI 路径，它会用 `--config` 显式传入。配置里的相对路径按配置文件所在目录解析，所以从哪个目录运行都可以。

## 确认装好了

开一个新会话，问一句能触发技能的话，例如：

```text
按这个作者的文章找找，他怎么看朋友之间疏远这件事。
```

AI 应该先调用 `archive-rag ... ask` 或 `story`，再读候选原文，引用前用 `verify` 核对。

## 更新或卸载

- 更新：重新运行安装脚本并加 `--force`，或用新的 `SKILL.md` 覆盖旧的。
- 卸载：删掉技能目录里的 `author-archive` 文件夹。

## 说明

- 技能不带示例题目和评测集，只写怎么检索、怎么复核、怎么核对、怎么回答。
- 默认一份配置对应一位作者。多位作者就各建一份 `config.toml`，或用 `author_ids` 过滤。
- `npx author-archive-rag` 要等包发布后才能用；在那之前，从仓库 `pip install -e .` 安装。
