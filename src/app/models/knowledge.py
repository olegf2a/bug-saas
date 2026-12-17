from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class SearchFilter(BaseModel):
    """Metadata pre-filter applied inside the retrieval query itself, before any `LIMIT`.

    `source_type` is the only pre-filtering dimension this change implements (see
    `design.md` Decision 6 and `proposal.md`'s Out of Scope on multi-tenant ACL).
    """

    source_type: Literal["incident", "runbook"] | None = None


class SearchQuery(BaseModel):
    """A retrieval request: free-text `text`, how many fused results to return, and filters."""

    text: str
    top_k: int = Field(ge=1, le=20, default=5)
    filters: SearchFilter = SearchFilter()


class RetrievedChunk(BaseModel):
    """One chunk returned by `RetrieverPort.retrieve`, already fused and ranked."""

    chunk_id: str
    document_id: str
    source_type: str
    content: str
    score: float
    metadata: dict[str, str]


class Citation(BaseModel):
    """A single claim-to-evidence link inside a `GroundedAnswer`."""

    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    quote: str = Field(min_length=1, max_length=400)


class GroundedAnswer(BaseModel):
    """The answer a `GroundedAnswererPort` returns: text, its citations, and whether the
    retrieved chunks were insufficient to answer at all.
    """

    model_config = ConfigDict(extra="forbid")

    answer: str = Field(min_length=1, max_length=2000)
    citations: list[Citation] = Field(max_length=10)
    insufficient_evidence: bool


class KnowledgeQuery(BaseModel):
    """`POST /knowledge/query`'s request body (`design.md` Decision 10)."""

    question: str = Field(min_length=1)
    filters: SearchFilter = SearchFilter()
    top_k: int = Field(ge=1, le=20, default=5)


class ChunkRecord(BaseModel):
    """One chunk produced by a chunker, ready to be embedded and indexed.

    `embedding` is `None` until an `EmbeddingPort` has filled it in.
    """

    chunk_index: int
    content: str
    content_hash: str
    metadata: dict[str, str]
    embedding: list[float] | None = None
