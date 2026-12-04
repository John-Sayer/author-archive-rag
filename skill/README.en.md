# Skill: reading recommendations from your archive

[简体中文](README.md) | English

`SKILL.md` teaches an agent to search your local archive, recommend original articles, and verify quotes before using them. It works with Claude Code, OpenCode, and any client that loads Agent Skills. The instructions themselves are written in Chinese for Chinese-text corpora; the workflow is language-agnostic.

## Requirements

1. The archive is imported and indexed (see `QUICKSTART.en.md`).
2. A `config.toml` that points at that archive.
3. The `archive-rag` command, or Node 18+ to run it through `npx`.

## Install

From the repository root:

```bash
python scripts/install_skill.py --client claude     # ~/.claude/skills/author-archive/
python scripts/install_skill.py --client opencode   # ~/.agents/skills/author-archive/
```

For a client with a different skill directory, pass the parent folder:

```bash
python scripts/install_skill.py --target D:/my-client/skills
```

To install by hand, create a folder named `author-archive` in the client's skill directory and copy `SKILL.md` into it. Project-level installs also work: put the same folder under `.opencode/skill/` for OpenCode.

## Point the skill at your archive

Set the config path once:

```bash
# Windows
setx ARCHIVE_RAG_CONFIG "D:\my-archive\config.toml"

# Linux / macOS
export ARCHIVE_RAG_CONFIG="$HOME/my-archive/config.toml"
```

Or tell the agent the path in the conversation; the skill will pass `--config` explicitly. Relative paths in `config.toml` resolve against the config file, so the agent can run from any working directory.

## Check that it loaded

Start a new session and ask something that matches the trigger, for example:

```text
Search this author's archive for what he wrote about friendship.
```

The agent should call `archive-rag ... ask` or `story` before answering, then read the candidate articles and verify any quote.

## Update or remove

- Update: re-run the installer with `--force`, or copy the new `SKILL.md` over the old one.
- Remove: delete the `author-archive` folder from the skill directory.

## Notes

- The skill contains no sample questions or evaluation set. It only describes how to search, re-read, verify, and answer.
- The skill assumes one author per archive. For several authors, give each its own `config.toml`, or filter with `author_ids`.
- `npx author-archive-rag` works only after the package is published; until then, install from the repository with `pip install -e .`.
