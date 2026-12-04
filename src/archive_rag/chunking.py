"""把长文切成 200–400 字的块，相邻块重叠一段。"""

from __future__ import annotations

import re

MIN_CHARS = 200
MAX_CHARS = 400


def paragraphs(text: str) -> list[str]:
    text = re.sub(r"^\s*#[^#\n]{1,40}#", "", text or "")
    out: list[str] = []
    for p in (p.strip() for p in re.split(r"\n\s*\n|\n", text)):
        if not p:
            continue
        while len(p) > MAX_CHARS * 1.5:
            cut = max(p.rfind(ch, 0, MAX_CHARS) for ch in "。！？；…")
            cut = cut + 1 if cut > MIN_CHARS else MAX_CHARS
            out.append(p[:cut])
            p = p[cut:]
        out.append(p)
    return out


def chunks_of(text: str, min_chars: int = MIN_CHARS, max_chars: int = MAX_CHARS) -> list[str]:
    ps = paragraphs(text)
    result: list[str] = []
    i = 0
    while i < len(ps):
        j, size = i, 0
        while j < len(ps) and (size < min_chars or size + len(ps[j]) <= max_chars):
            size += len(ps[j])
            j += 1
            if size >= max_chars:
                break
        result.append("\n".join(ps[i:j]))
        if j >= len(ps):
            break
        i = j - 1 if j - 1 > i else j
    return result or [""]


def topic_tag(text: str) -> str:
    m = re.match(r"\s*(#[^#\n]{1,40}#)", text or "")
    return m.group(1) if m else ""
