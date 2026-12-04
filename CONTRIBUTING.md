# Contributing

[简体中文](CONTRIBUTING.zh.md) | English

## What we accept

- Code and documentation for retrieval, chunking, importers, and the command line.
- Improvements to the demo corpus: original text only, never articles copied from another platform.
- Bug reports, ideally with a minimal reproduction (a few paragraphs you wrote yourself).

## Local checks

Run all three before sending a change:

```bash
bash checks/smoke.sh
bash checks/incremental.sh
bash checks/privacy_scan.sh
```

Run this before a release:

```bash
bash checks/release.sh
```

## Code conventions

- Comments cover three things only: external constraints, non-obvious trade-offs, and past pitfalls. Do not restate the code.
- Public functions carry type hints; errors are raised with context, never swallowed.
- Explain any new dependency before adding it; use the standard library when it is enough.
- Keep one change in one file when possible; cross-file changes update both call sites and docs.

## Versions and commits

- The version appears in `pyproject.toml` and `package.json`; the two must match.
- Say what changed and why; one commit does one thing.
