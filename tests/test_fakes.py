from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from app.models.bug_report import BugReportCreate, Kind, Source, Status
from app.models.knowledge import ChunkRecord
from app.ports import EmbeddingPort, KnowledgeIndexPort, ReportRepository
from tests.fakes import (
    FakeEmbeddingAdapter,
    InMemoryKnowledgeIndexRepository,
    InMemoryReportRepository,
)


def make(**overrides: Any) -> BugReportCreate:
    data: dict[str, Any] = {
        "kind": Kind.BUG,
        "source": Source.JIRA,
        "title": "t",
        "description": "d",
        "occurred_at": datetime(2026, 1, 1, tzinfo=UTC),
    }
    data.update(overrides)
    return BugReportCreate(**data)


def test_add_new_report_is_queued_and_gettable() -> None:
    repo: ReportRepository = InMemoryReportRepository()
    stored, created = repo.add(make())
    assert created
    assert stored.status is Status.QUEUED
    assert repo.get(stored.id) == stored


def test_same_source_and_external_id_is_idempotent() -> None:
    repo = InMemoryReportRepository()
    first, _ = repo.add(make(external_id="BUG-7"))
    second, created = repo.add(make(external_id="BUG-7", title="other"))
    assert not created
    assert second.id == first.id
    assert second.title == "t"
    assert second == first


def test_same_external_id_other_source_creates_new() -> None:
    repo = InMemoryReportRepository()
    first, _ = repo.add(make(external_id="BUG-7"))
    second, created = repo.add(make(source=Source.SENTRY, external_id="BUG-7"))
    assert created
    assert second.id != first.id


def test_no_external_id_is_not_deduplicated() -> None:
    repo = InMemoryReportRepository()
    first, c1 = repo.add(make())
    second, c2 = repo.add(make())
    assert c1 and c2
    assert first.id != second.id


def test_get_missing_returns_none() -> None:
    assert InMemoryReportRepository().get(uuid4()) is None


def _chunk() -> ChunkRecord:
    return ChunkRecord(chunk_index=0, content="c", content_hash="h", metadata={})


def test_knowledge_index_repository_satisfies_the_port() -> None:
    port: KnowledgeIndexPort = InMemoryKnowledgeIndexRepository()

    assert port.get_document_hash("doc-1") is None
    port.replace_document_chunks(
        "doc-1", "incident", "hash-1", [_chunk()], "fake-model"
    )
    assert port.get_document_hash("doc-1") == "hash-1"
    port.delete_documents_not_in("incident", set())
    assert port.get_document_hash("doc-1") is None


def test_knowledge_index_repository_delete_only_affects_matching_source_type() -> None:
    fake = InMemoryKnowledgeIndexRepository()
    fake.replace_document_chunks(
        "incident-1", "incident", "h1", [_chunk()], "fake-model"
    )
    fake.replace_document_chunks("runbook-1", "runbook", "h2", [_chunk()], "fake-model")

    fake.delete_documents_not_in("incident", set())

    # The runbook document is untouched: delete_documents_not_in only ever drops documents
    # of the source_type it was called with.
    assert fake.get_document_hash("incident-1") is None
    assert fake.get_document_hash("runbook-1") == "h2"
    assert fake.chunks_for("runbook-1") != []


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def test_embedding_adapter_is_deterministic() -> None:
    adapter: EmbeddingPort = FakeEmbeddingAdapter()
    text = "database connection pool exhausted, requests timing out"

    first = adapter.embed_query(text)
    second = adapter.embed_query(text)

    assert first == second
    assert len(first) == 768


def test_embedding_adapter_embed_documents_matches_embed_query_per_text() -> None:
    adapter: EmbeddingPort = FakeEmbeddingAdapter()
    texts = ["database connection pool exhausted", "redis cache invalidation on deploy"]

    batch = adapter.embed_documents(texts)

    assert batch == [adapter.embed_query(text) for text in texts]


def test_embedding_adapter_near_duplicate_text_is_closer_than_unrelated_text() -> None:
    adapter: EmbeddingPort = FakeEmbeddingAdapter()
    original = "Database connection pool exhausted, requests timing out"
    near_duplicate = (
        "The database connection pool is exhausted and requests are timing out"
    )
    unrelated = "Redis cache invalidation on deploy caused stale reads"

    v_original = adapter.embed_query(original)
    v_near_duplicate = adapter.embed_query(near_duplicate)
    v_unrelated = adapter.embed_query(unrelated)

    near_duplicate_similarity = _cosine_similarity(v_original, v_near_duplicate)
    unrelated_similarity = _cosine_similarity(v_original, v_unrelated)

    # Concrete, measured values (not just a relative assertion) so a future change to the
    # hashing scheme that breaks this property fails loudly here.
    assert near_duplicate_similarity > 0.7
    assert unrelated_similarity < 0.1
    assert near_duplicate_similarity > unrelated_similarity + 0.5
