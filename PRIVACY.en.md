# Privacy

[简体中文](PRIVACY.md) | English

## Default behavior

- Searching and indexing do not use the network. Models load from a local directory, and the program sets `HF_HUB_OFFLINE=1` by default.
- No telemetry. Retrieval itself calls no third-party API.
- Two optional commands do use the network or send content out: `doc2query` sends article text to the endpoint configured under `[llm]` (a cloud endpoint means the text leaves this machine), and `scripts/download_models.py` downloads models. Both run only when you start them.
- Queries are logged locally to `logs/queries.jsonl` by default, for review and retrieval tuning. Set `privacy.log_queries` to `false` if you do not want this. The log never leaves the machine.

## Corpus

This repository ships no real archive. You are responsible for confirming the source and license of anything you import.

If you import chat logs, private messages, or other people's words:

- make sure the people involved know;
- use them only on this machine, and never put the corpus, index, or logs in a public repository;
- Git keeps history, so deleting a file is not deleting the record; private data should never enter Git;
- treat output as retrieval leads, not as a basis for judging someone's personality, making a diagnosis, or inferring sensitive attributes.

## Models

Embedding and reranking models run locally; their input never leaves the machine. Model weights are not distributed with the repository.
