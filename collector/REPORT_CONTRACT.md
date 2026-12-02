# Collector Report Contract

The Collector produces a standardized report that any leaf can consume.

## Version

1.0.0

## Format

The report is a JSON object with the following structure:

```json
{
  "report_version": "1.0.0",
  "request": {
    "domain_path": "games/chance/lottery/kerala",
    "source": "75352",
    "requested_at": "2026-08-18T10:30:00Z",
    "requester": "nokku"
  },
  "data": {
    "raw": "...",
    "parsed": { ... },
    "format": "pdf"
  },
  "execution": {
    "status": "success",
    "duration_ms": 1234,
    "events": [
      {
        "type": "redirect",
        "from": "http://old.url",
        "to": "http://new.url",
        "timestamp": "2026-08-18T10:30:01Z"
      }
    ],
    "connector_used": "Connector"
  },
  "metadata": {
    "collected_at": "2026-08-18T10:30:02Z",
    "source_url": "http://result.keralalotteries.com/viewlotisresult.php?drawserial=75352",
    "content_type": "application/pdf",
    "size_bytes": 87147
  },
  "provenance": {
    "run_id": "run_123456",
    "collector_version": "1.0.0",
    "domain_version": "1.0.0"
  }
}
```

## Input modes and Document provenance

The report remains version 1.0.0. Additive execution and metadata fields identify how the raw Document entered the processing path:

- `execution.input_mode` is `connector_retrieval` for normal collection or `pre_acquired_document` for public Document ingestion.
- `metadata.source_url` is the Document's original source identity.
- `metadata.document` preserves the supplied Document acquisition observations: `id`, acquisition `run_id`, `retrieved_at`, `connector_id`, `encoding`, `error`, `status_code`, `duration_ms`, `redirects`, and arbitrary `metadata`. The report's own `provenance.run_id` identifies the current processing run, not the acquisition run.
- A pre-acquired ingestion may leave `request.source` as `null` when no truthful domain source identifier is known.
- The `document_ingested` event records the current ingestion action only. It does not assert that Collector retrieved the material.

For pre-acquired documents, `data.raw` retains the supplied material even when processing fails. The Python report preserves bytes directly; the CLI's JSON display is not the canonical binary payload. When storage is requested and parsing succeeds, the SQLite store preserves binary raw material as a BLOB and continues to read existing JSON rows. Use JSON-compatible metadata values for exact metadata round trips through SQLite.

These fields are additive; existing report fields and connector-driven collection remain supported.

