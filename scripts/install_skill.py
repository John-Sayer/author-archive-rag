"""把 author-archive 技能装进客户端的技能目录。

    python scripts/install_skill.py --client claude
    python scripts/install_skill.py --client opencode
    python scripts/install_skill.py --target D:/any/skills

Claude Code 读 ~/.claude/skills，OpenCode 读 ~/.agents/skills。
其他客户端用它自己的技能目录，通过 --target 传入。
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

NAME = "author-archive"
SOURCE = Path(__file__).resolve().parent.parent / "skill" / "SKILL.md"
CLIENTS = {
    "claude": Path.home() / ".claude" / "skills",
    "opencode": Path.home() / ".agents" / "skills",
}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--client", choices=sorted(CLIENTS), help="装到已知客户端")
    group.add_argument("--target", type=Path, help="存放技能文件夹的父目录")
    ap.add_argument("--force", action="store_true", help="覆盖已安装的版本")
    args = ap.parse_args(argv)

    if not SOURCE.exists():
        print(f"找不到 {SOURCE}；请在仓库目录里运行。")
        return 1

    base = CLIENTS[args.client] if args.client else args.target
    dest = base / NAME
    skill = dest / "SKILL.md"
    if skill.exists() and not args.force:
        print(f"已经装过：{skill}")
        print("要覆盖，加 --force。")
        return 1

    dest.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SOURCE, skill)
    print(f"已安装：{skill}")
    print("设置 ARCHIVE_RAG_CONFIG 指向你的 config.toml，然后开新会话。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
