"""
Generic Collector CLI

Collects data from any domain and returns a standardized report.
"""

import sys
import json
import uuid
import time
from datetime import datetime, timezone
from typing import Optional

from collector.storage.sqlite_store import SQLiteKnowledgeStore
from collector.storage.knowledge_store import KnowledgeRecord
from collector.domains.registry import DomainRegistry
from collector.contracts.document import Document


def collect(domain_path: str, source: str, store: bool = True, requester: Optional[str] = None) -> Optional[dict]:
    """Collect through a domain connector and return a standardized report."""
    run_id = f"run_{uuid.uuid4().hex[:12]}"
    start_time = time.time()
    requested_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    registry = DomainRegistry()
    connector = registry.get_connector(domain_path)

    if not connector:
        events = [{
            "type": "domain_not_found",
            "message": f"Unknown domain: {domain_path}",
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }]
        return _create_failed_report(
            domain_path,
            source,
            requested_at,
            requester,
            run_id,
            events,
            start_time=start_time,
            input_mode="connector_retrieval",
        )

    print(f"🔍 Collecting from domain: {domain_path}")
    print(f"   Source: {source}")

    try:
        doc = connector.retrieve(source)
    except Exception as exc:
        events = [{
            "type": "collector_error",
            "message": str(exc),
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }]
        return _create_failed_report(
            domain_path,
            source,
            requested_at,
            requester,
            run_id,
            events,
            error=str(exc),
            connector_used=connector.__class__.__name__,
            start_time=start_time,
            input_mode="connector_retrieval",
        )

    try:
        return _process_document(
            domain_path=domain_path,
            source=source,
            requested_at=requested_at,
            requester=requester,
            run_id=run_id,
            start_time=start_time,
            connector=connector,
            doc=doc,
            store=store,
            input_mode="connector_retrieval",
            initial_events=[],
        )
    except Exception as exc:
        events = [{
            "type": "collector_error",
            "message": str(exc),
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }]
        return _create_failed_report(
            domain_path,
            source,
            requested_at,
            requester,
            run_id,
            events,
            error=str(exc),
            document=doc,
            connector_used=connector.__class__.__name__,
            start_time=start_time,
            input_mode="connector_retrieval",
        )


def ingest_document(
    domain_path: str,
    document: Document,
    source: Optional[str] = None,
    store: bool = True,
    requester: Optional[str] = None,
) -> dict:
    """Process a previously acquired Document through an existing domain.

    No retrieval is performed. The supplied Document is parsed, optionally
    stored, and reported through Collector's normal post-retrieval mechanisms.

    source is optional so callers do not have to invent a domain source
    identifier when only the Document's original source identity is known.
    document.source_url remains that original source identity; local
    acquisition details belong in document.metadata.
    """
    run_id = f"run_{uuid.uuid4().hex[:12]}"
    start_time = time.time()
    requested_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    registry = DomainRegistry()
    connector = registry.get_connector(domain_path)

    if not connector:
        events = [{
            "type": "domain_not_found",
            "message": f"Unknown domain: {domain_path}",
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }]
        return _create_failed_report(
            domain_path,
            source,
            requested_at,
            requester,
            run_id,
            events,
            document=document,
            start_time=start_time,
            input_mode="pre_acquired_document",
        )

    events = [{
        "type": "document_ingested",
        "message": "Previously acquired document accepted for processing",
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }] if document is not None else []

    try:
        return _process_document(
            domain_path=domain_path,
            source=source,
            requested_at=requested_at,
            requester=requester,
            run_id=run_id,
            start_time=start_time,
            connector=connector,
            doc=document,
            store=store,
            input_mode="pre_acquired_document",
            initial_events=events,
        )
    except Exception as exc:
        events.append({
            "type": "document_ingestion_error",
            "message": str(exc),
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        })
        return _create_failed_report(
            domain_path,
            source,
            requested_at,
            requester,
            run_id,
            events,
            error=str(exc),
            document=document,
            connector_used=connector.__class__.__name__,
            start_time=start_time,
            input_mode="pre_acquired_document",
        )


def _process_document(
    domain_path: str,
    source: Optional[str],
    requested_at: str,
    requester: Optional[str],
    run_id: str,
    start_time: float,
    connector,
    doc: Optional[Document],
    store: bool,
    input_mode: str,
    initial_events: list[dict],
) -> dict:
    """Parse, optionally store, and report a Document after acquisition."""
    events = list(initial_events)

    if not doc:
        events.append({
            "type": "fetch_failed" if input_mode == "connector_retrieval" else "document_missing",
            "message": "No document returned" if input_mode == "connector_retrieval" else "No document supplied",
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        })
        return _create_failed_report(
            domain_path,
            source,
            requested_at,
            requester,
            run_id,
            events,
            connector_used=connector.__class__.__name__,
            start_time=start_time,
            input_mode=input_mode,
        )

    if doc.error:
        events.append({
            "type": "fetch_error" if input_mode == "connector_retrieval" else "document_error",
            "message": doc.error,
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        })
        return _create_failed_report(
            domain_path,
            source,
            requested_at,
            requester,
            run_id,
            events,
            error=doc.error,
            document=doc,
            connector_used=connector.__class__.__name__,
            start_time=start_time,
            input_mode=input_mode,
        )

    if input_mode == "connector_retrieval" and doc.metadata.get("source_state") == "not_published":
        events.append({
            "type": "source_not_published",
            "message": "Requested source is not present in official published-source evidence",
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        })
        return _create_failed_report(
            domain_path,
            source,
            requested_at,
            requester,
            run_id,
            events,
            document=doc,
            connector_used=connector.__class__.__name__,
            start_time=start_time,
            input_mode=input_mode,
        )

    if not doc.content:
        events.append({
            "type": "empty_content",
            "message": "Document has no content",
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        })
        return _create_failed_report(
            domain_path,
            source,
            requested_at,
            requester,
            run_id,
            events,
            document=doc,
            connector_used=connector.__class__.__name__,
            start_time=start_time,
            input_mode=input_mode,
        )

    print(f"   Document: {len(doc.content)} bytes")

    parsed_data = None
    if hasattr(connector, "parse"):
        try:
            parsed_data = connector.parse(doc.content)
            if parsed_data:
                print("✅ Parsed successfully")
            else:
                events.append({
                    "type": "parse_failed",
                    "message": "Parser returned None",
                    "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                })
        except Exception as exc:
            events.append({
                "type": "parse_error",
                "message": str(exc),
                "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            })

    record_id = None
    if store and parsed_data:
        try:
            store_instance = SQLiteKnowledgeStore()
            record = KnowledgeRecord(
                source=_storage_source(domain_path, source, doc),
                collected_at=datetime.now(),
                raw_data=doc.content,
                parsed_data=parsed_data,
                metadata={
                    "domain": domain_path,
                    "source": source,
                    "run_id": run_id,
                    "requester": requester,
                    "connector": connector.__class__.__name__,
                    "input_mode": input_mode,
                    "source_url": doc.source_url,
                    "document": _document_provenance(doc),
                },
            )
            record_id = store_instance.save(record)
            print(f"   Stored: ID {record_id}")
        except Exception as exc:
            events.append({
                "type": "store_error",
                "message": str(exc),
                "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            })

    metadata = _report_metadata(doc)
    if record_id:
        metadata["record_id"] = record_id

    return {
        "report_version": "1.0.0",
        "request": {
            "domain_path": domain_path,
            "source": source,
            "requested_at": requested_at,
            "requester": requester,
        },
        "data": {
            "raw": doc.content,
            "parsed": parsed_data,
            "format": doc.content_type or "unknown",
        },
        "execution": {
            "status": "success" if parsed_data else "partial",
            "duration_ms": (time.time() - start_time) * 1000,
            "events": events,
            "connector_used": connector.__class__.__name__,
            "input_mode": input_mode,
        },
        "metadata": metadata,
        "provenance": {
            "run_id": run_id,
            "collector_version": "1.0.0",
            "domain_version": "1.0.0",
        },
    }


def _document_provenance(doc: Document) -> dict:
    """Return acquisition observations exactly as supplied by the Document."""
    return {
        "id": doc.id,
        "run_id": doc.run_id,
        "retrieved_at": doc.retrieved_at.isoformat(),
        "encoding": doc.encoding,
        "error": doc.error,
        "connector_id": doc.connector_id,
        "status_code": doc.status_code,
        "duration_ms": doc.duration_ms,
        "redirects": list(doc.redirects),
        "metadata": dict(doc.metadata),
    }


def _report_metadata(doc: Document) -> dict:
    """Build report metadata while preserving Document acquisition provenance."""
    return {
        "collected_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "source_url": doc.source_url,
        "content_type": doc.content_type,
        "size_bytes": len(doc.content) if doc.content else 0,
        "document": _document_provenance(doc),
    }


def _storage_source(domain_path: str, source: Optional[str], doc: Document) -> str:
    """Create an internal storage key without inventing a domain source identifier."""
    identity = source if source is not None else doc.source_url
    return f"{domain_path}_{identity}"


def _create_failed_report(
    domain_path,
    source,
    requested_at,
    requester,
    run_id,
    events,
    error=None,
    document: Optional[Document] = None,
    connector_used=None,
    start_time=None,
    input_mode=None,
):
    """Create a failed report."""
    metadata = (
        _report_metadata(document)
        if document is not None
        else {
            "collected_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "source_url": None,
            "content_type": None,
            "size_bytes": 0,
        }
    )
    execution = {
        "status": "failed",
        "duration_ms": (time.time() - start_time) * 1000 if start_time else 0,
        "events": events,
        "connector_used": connector_used,
    }
    if input_mode is not None:
        execution["input_mode"] = input_mode

    # Preserve already supplied material even if interpretation cannot proceed.
    preserve_document = input_mode == "pre_acquired_document" and document is not None

    return {
        "report_version": "1.0.0",
        "request": {
            "domain_path": domain_path,
            "source": source,
            "requested_at": requested_at,
            "requester": requester,
        },
        "data": {
            "raw": document.content if preserve_document else None,
            "parsed": None,
            "format": (document.content_type or "unknown") if preserve_document else None,
        },
        "execution": execution,
        "metadata": metadata,
        "provenance": {
            "run_id": run_id,
            "collector_version": "1.0.0",
            "domain_version": "1.0.0",
        },
    }

def list_domains():
    """List all available domains."""
    registry = DomainRegistry()
    domains = registry.list_domains_with_info()

    if not domains:
        print("No domains found.")
        return

    print("📋 Available Domains:")
    for name, info in domains.items():
        print(f"  - {name}: {info['doc'][:60]}...")


def main():
    """Main entry point."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Collect data from any domain.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python -m collector.collect collect games/chance/lottery/kerala 75352
  python -m collector.collect list
"""
    )

    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # Collect command
    collect_parser = subparsers.add_parser("collect", help="Collect data from a domain")
    collect_parser.add_argument("domain", help="Domain path (e.g., games/chance/lottery/kerala)")
    collect_parser.add_argument("source", help="Source identifier (e.g., serial number)")
    collect_parser.add_argument("--requester", help="Identifier of the requesting leaf")
    collect_parser.add_argument("--no-store", action="store_true", help="Don't store the result")

    # List command
    subparsers.add_parser("list", help="List available domains")

    args = parser.parse_args()

    if args.command == "list":
        list_domains()
        return 0

    elif args.command == "collect":
        result = collect(args.domain, args.source, not args.no_store, args.requester)
        if result:
            print("\n📊 Report:")
            print(json.dumps(result, indent=2, default=str))
            return 0 if result["execution"]["status"] != "failed" else 1
        else:
            return 1

    else:
        parser.print_help()
        return 0


if __name__ == "__main__":
    sys.exit(main())
