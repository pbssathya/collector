from datetime import datetime
from unittest.mock import patch

import fitz

from collector.collect import ingest_document
from collector.contracts.document import Document
from collector.storage.knowledge_store import KnowledgeRecord
from collector.storage.sqlite_store import SQLiteKnowledgeStore


KERALA_DOMAIN = "games/chance/lottery/kerala"

class TestDomainConnector:
    def parse(self, content):
        return {"parsed": True}



def make_pdf() -> bytes:
    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text(
        (72, 72),
        "AKSHAYA LOTTERY NO. AK-001 DRAW\n"
        "held on 01/12/2026\n"
        "1st Prize Rs :10000000/-\n"
        "1) AB 123456 (ERNAKULAM)\n"
        "9th Prize-Rs :100/-\n"
        "0072\n"
        "0254\n"
        "The prize winners are advised to verify the result.",
    )
    data = pdf.tobytes()
    pdf.close()
    return data


def acquired_document(content: bytes) -> Document:
    return Document(
        id="official-publication-uuid",
        source_url="https://official.example.gov/publication/official-publication-uuid",
        retrieved_at=datetime(2026, 12, 2, 18, 30, 0),
        content=content,
        run_id="photosynthesis-recovery-run",
        connector_id="human-assisted-download",
        content_type="application/pdf",
        metadata={
            "acquisition_location": "/downloads/result.pdf",
            "acquisition_method": "human-assisted download",
            "portal": "alternative official government portal",
        },
    )


def test_preacquired_document_reuses_kerala_parser_without_retrieval():
    document = acquired_document(make_pdf())

    with patch(
        "collector.domains.games.chance.lottery.kerala.connector.Connector.retrieve",
        side_effect=AssertionError("ingestion must not retrieve"),
    ):
        report = ingest_document(
            KERALA_DOMAIN,
            document,
            source=None,
            store=False,
            requester="photosynthesis",
        )

    assert report["execution"]["status"] == "success"
    assert report["execution"]["input_mode"] == "pre_acquired_document"
    assert [event["type"] for event in report["execution"]["events"]] == [
        "document_ingested"
    ]
    assert report["request"]["source"] is None
    assert report["data"]["raw"] == document.content
    assert report["data"]["parsed"]["first_prize"] == "AB 123456"
    assert report["metadata"]["source_url"] == document.source_url
    assert report["metadata"]["document"]["retrieved_at"] == "2026-12-02T18:30:00"
    assert report["metadata"]["document"]["connector_id"] == "human-assisted-download"
    assert report["metadata"]["document"]["run_id"] == document.run_id
    assert report["provenance"]["run_id"] != document.run_id
    assert report["metadata"]["document"]["metadata"] == document.metadata
    assert (
        report["metadata"]["document"]["metadata"]["acquisition_location"]
        == "/downloads/result.pdf"
    )


def test_ingestion_preserves_document_provenance_when_stored(tmp_path):
    document = acquired_document(make_pdf())
    store = SQLiteKnowledgeStore(str(tmp_path / "knowledge.db"))

    with (
        patch(
            "collector.domains.games.chance.lottery.kerala.connector.Connector.retrieve",
            side_effect=AssertionError("ingestion must not retrieve"),
        ),
        patch("collector.collect.SQLiteKnowledgeStore", return_value=store),
    ):
        report = ingest_document(
            KERALA_DOMAIN, document, source=None, store=True, requester="test-consumer"
        )

    record = store.get(report["metadata"]["record_id"])
    assert isinstance(record.raw_data, bytes)
    assert record.raw_data == document.content
    assert record.parsed_data == report["data"]["parsed"]
    assert record.metadata["source"] is None
    assert record.metadata["source_url"] == document.source_url
    assert record.metadata["input_mode"] == "pre_acquired_document"
    assert record.metadata["document"]["run_id"] == document.run_id
    assert record.metadata["document"]["retrieved_at"] == "2026-12-02T18:30:00"
    assert record.metadata["document"]["metadata"] == document.metadata
    assert store.query(source=record.source)[0].raw_data == document.content


def test_sqlite_preserves_existing_json_storage_behavior(tmp_path):
    store = SQLiteKnowledgeStore(str(tmp_path / "knowledge.db"))
    for raw in ("b'legacy bytes representation'", {"text": "original"}, [1, 2]):
        record_id = store.save(KnowledgeRecord(
            source="legacy", collected_at=datetime.now(), raw_data=raw
        ))
        assert store.get(record_id).raw_data == raw


def test_ingestion_does_not_invent_missing_source_identifier():
    document = acquired_document(b"raw")
    connector = TestDomainConnector()

    with patch("collector.collect.DomainRegistry.get_connector", return_value=connector):
        report = ingest_document("test/domain", document, source=None, store=False)

    assert report["request"]["source"] is None
    assert report["metadata"]["source_url"] == document.source_url


def test_ingestion_unknown_domain_fails_without_losing_acquisition_provenance():
    document = acquired_document(b"raw")

    with patch("collector.collect.DomainRegistry.get_connector", return_value=None):
        report = ingest_document("unknown/domain", document, source=None, store=False)

    assert report["execution"]["status"] == "failed"
    assert report["data"]["raw"] == document.content
    assert report["execution"]["input_mode"] == "pre_acquired_document"
    assert report["request"]["source"] is None
    assert report["metadata"]["source_url"] == document.source_url
    assert report["metadata"]["document"]["metadata"] == document.metadata


def test_ingestion_error_preserves_supplied_material():
    document = acquired_document(b"complete raw material")
    document.error = "Acquisition reported an error"
    with patch("collector.collect.DomainRegistry.get_connector", return_value=TestDomainConnector()):
        report = ingest_document("test/domain", document, store=False)
    assert report["execution"]["status"] == "failed"
    assert report["data"]["raw"] == document.content
    assert report["metadata"]["document"]["error"] == document.error
    assert report["execution"]["events"][-1]["type"] == "document_error"
