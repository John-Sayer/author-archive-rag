"""把 bge-m3 和 bge-reranker-v2-m3 下载到 models/，每个模型下载前先询问。

默认先试魔搭（ModelScope），失败后转 Hugging Face，每个来源可重试。

    python scripts/download_models.py              # 询问，然后魔搭 -> Hugging Face
    python scripts/download_models.py --yes        # 不再询问
    python scripts/download_models.py --source hf  # 只用 Hugging Face

两个模型合计约 4.3 GB，不随仓库分发。
"""

from __future__ import annotations

import argparse
import hashlib
import time
from pathlib import Path

MODELS = ("BAAI/bge-m3", "BAAI/bge-reranker-v2-m3")
APPROX_SIZE = {"BAAI/bge-m3": "约 2.2 GB", "BAAI/bge-reranker-v2-m3": "约 2.2 GB"}
SOURCE_ORDER = ("modelscope", "hf")
SOURCE_NAME = {"modelscope": "魔搭", "hf": "Hugging Face"}
SOURCE_PACKAGE = {"modelscope": "modelscope", "hf": "huggingface_hub"}
MANIFEST = Path(__file__).with_name("models.sha256")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def manifest_entries(prefix: str | None = None) -> list[tuple[str, str]]:
    entries: list[tuple[str, str]] = []
    if not MANIFEST.exists():
        return entries
    for line in MANIFEST.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        expected, rel = line.split(None, 1)
        rel = rel.strip()
        if prefix and not rel.startswith(prefix + "/"):
            continue
        entries.append((expected, rel))
    return entries


def has_weights(target: Path) -> bool:
    return target.is_dir() and (any(target.glob("*.bin")) or any(target.glob("*.safetensors")))


def verify(root: Path, name: str) -> bool:
    """清单里的文件必须都在，且哈希一致。"""
    if not MANIFEST.exists():
        print("没有校验清单，跳过核对。")
        return True
    entries = manifest_entries(name)
    if not entries:
        print(f"{name}：清单里没有这个模型，跳过核对。")
        return True
    ok = True
    for expected, rel in entries:
        path = root / rel
        if not path.exists():
            print(f"  缺少：{rel}")
            ok = False
            continue
        if sha256(path) != expected:
            print(f"  校验不通过：{rel}")
            ok = False
    return ok


def download(repo: str, target: Path, source: str) -> None:
    target.mkdir(parents=True, exist_ok=True)
    if source == "modelscope":
        from modelscope import snapshot_download
    else:
        from huggingface_hub import snapshot_download
    snapshot_download(repo, local_dir=str(target))


def confirm(question: str) -> bool:
    """问一句要不要下载；直接回车表示要。"""
    while True:
        try:
            answer = input(f"{question} [Y/n] ").strip().lower()
        except EOFError:
            print()
            print("没有输入，已跳过。要免确认下载，加 --yes。")
            return False
        if answer in ("", "y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("请回答 y 或 n。")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--source", choices=("auto", "modelscope", "hf"), default="auto",
                    help="下载来源；auto 表示先试魔搭，再试 Hugging Face")
    ap.add_argument("--target", type=Path, default=Path("models"), help="保存目录")
    ap.add_argument("--retries", type=int, default=2, help="每个来源最多尝试几次（默认 2）")
    ap.add_argument("--yes", action="store_true", help="不再逐个询问")
    ap.add_argument("--force", action="store_true", help="模型已存在也重新下载")
    ap.add_argument("--no-verify", action="store_true", help="跳过哈希核对")
    args = ap.parse_args(argv)
    if args.retries < 1:
        ap.error("--retries 至少为 1")

    sources = SOURCE_ORDER if args.source == "auto" else (args.source,)
    target = args.target.resolve()
    present: list[str] = []
    downloaded: list[str] = []
    skipped: list[str] = []
    failed: list[str] = []

    print(f"保存目录：{target}")
    print(f"来源顺序：{' -> '.join(SOURCE_NAME[s] for s in sources)}")
    print("两个模型合计约 4.3 GB，耗时取决于网速。")

    for repo in MODELS:
        name = repo.split("/")[-1]
        dest = target / name
        if has_weights(dest) and not args.force:
            print(f"{name}：已存在，跳过（要重下加 --force）。")
            present.append(name)
            continue

        question = f"是否从 {' / '.join(SOURCE_NAME[s] for s in sources)} 下载 {repo}（{APPROX_SIZE.get(repo, '约 2.2 GB')}）到 {dest}？"
        if not args.yes and not confirm(question):
            print(f"{name}：已跳过。")
            skipped.append(name)
            continue

        ok = False
        for source in sources:
            label = SOURCE_NAME[source]
            for attempt in range(1, args.retries + 1):
                print(f"{name}：{label}，第 {attempt}/{args.retries} 次 ...", flush=True)
                try:
                    download(repo, dest, source)
                except ModuleNotFoundError as exc:
                    print(f"{name}：未安装 {label}（{exc.name or exc}）。"
                          f"安装命令：pip install {SOURCE_PACKAGE[source]}")
                    break
                except Exception as exc:  # 网络错误、超时、HTTP 错误
                    print(f"{name}：{label} 失败：{type(exc).__name__}: {exc}")
                    if attempt < args.retries:
                        time.sleep(2 * attempt)
                    continue
                ok = True
                break
            if ok:
                print(f"{name}：已从{label}下载。")
                downloaded.append(name)
                break
            if source != sources[-1]:
                print(f"{name}：改用下一个来源。")

        if not ok:
            failed.append(name)

    if not args.no_verify:
        print("核对哈希 ...")
        for name in present + downloaded:
            if verify(target, name):
                print(f"{name}：校验通过")
            else:
                print(f"{name}：校验失败")
                failed.append(name)

    if skipped:
        print(f"已跳过：{', '.join(skipped)}")
    failed = sorted(set(failed))
    if failed:
        print(f"失败：{', '.join(failed)}")
        print("检查网络或代理；也可先安装下载器：pip install modelscope（或 huggingface_hub）")
        return 1
    print("完成。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
