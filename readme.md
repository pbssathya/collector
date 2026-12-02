# 🌿 Collector

> *"I am the Collector. I am a stable cell. I perform my duty."*

Collector is a domain-independent, open-source data collection cell.

It exists to connect, collect, parse, normalize, validate, store, update, and report what happened during collection. It does not analyse, predict, recommend, or decide for consumers.

## The Root Evolves. The Collector Remains.

Collector's duty is stable. It does not reinterpret its mission or decide how the ecosystem should evolve. The Root observes evidence from real execution and decides when the ecosystem needs new or changed capability.

## Core Principles

- **Architectural Independence:** Collector does not know its consumers.
- **Faithful Preservation:** Canonical collected material is preserved completely.
- **Explainability:** Execution facts and events are traceable.
- **No Judgment:** Collector does not analyse, predict, recommend, or decide.
- **Replaceability:** Connectors and supporting layers can change without consumers depending on collection internals.
- **Configuration over Hardcoding:** Domain-specific behaviour belongs outside reusable core capability.

## Knowledge Store

The Knowledge Store is the contract between Collector and its consumers. Collector may persist collected and structured material when requested, while consumers remain unaware of how that material was obtained.

The default SQLite implementation creates `knowledge.db` at runtime when no alternate database path is supplied. That runtime database is local state and is not tracked by the repository.

## Previously Acquired Documents

Collector can process a Document that was acquired before the current Collector run without performing retrieval again. This reuses the registered domain parser, standard report, complete raw preservation, and optional Knowledge Store.

```python
from datetime import datetime
from collector.collect import ingest_document
from collector.contracts.document import Document

document = Document(
    id="official-publication-uuid",
    source_url="https://official-government.example/publication/official-publication-uuid",
    retrieved_at=datetime.fromisoformat("2026-12-02T18:30:00"),
    content=pdf_bytes,
    run_id="acquisition-workflow-run",
    connector_id="human-assisted-download",
    content_type="application/pdf",
    metadata={
        "acquisition_location": "/downloads/result.pdf",
        "acquisition_method": "human-assisted download",
    },
)

report = ingest_document(
    "games/chance/lottery/kerala",
    document,
    source=None,
    store=False,
    requester="photosynthesis",
)
```

For this path:

- no Connector retrieval is performed;
- `source` may be `None` when a domain-specific source identifier is not actually known;
- `Document.source_url` is the original source identity, not the local download path;
- local acquisition location and other observations belong in `Document.metadata`;
- `Document.retrieved_at` must be the actual acquisition time supplied by the caller;
- Collector propagates the Document acquisition observations into `metadata.document`;
- the execution receipt uses `input_mode: "pre_acquired_document"` and records a `document_ingested` event rather than fabricating retrieval activity.

Callers are responsible for supplying only acquisition facts they actually possess. Previously acquired document ingestion does not resolve missing source identifiers or namespace mappings.

## Status

✅ **Collector 1.0.0 — Stable Cell**

The first stable Collector cell includes:

- domain registry and connector contract
- HTTP retrieval with redirect and execution observations
- raw `Document` preservation
- parsing support through domain connectors
- SQLite knowledge storage
- standardized Collector report contract
- automated test verification across supported Python versions

The current Kerala Lottery connector additionally demonstrates habitat-driven extension through official history/source resolution, dynamic prize-tier preservation, official upcoming-schedule collection, and a distinct `source_not_published` execution event when a requested modern drawserial is absent from official published-source evidence.

Future domains should extend Collector through connectors and configuration rather than architectural rewrites.

## Development

Install development dependencies:

```bash
python -m pip install -e '.[dev]'
```

Run tests:

```bash
python -m pytest -q
```

Collector currently supports Python 3.10, 3.11, and 3.12 in CI.
