# knowledge-retrieval Specification

## Purpose

Defines how a free-text question is answered from this system's own knowledge (stored incidents and
runbooks) through hybrid search, metadata pre-filtering, Reciprocal Rank Fusion, and a grounded
answer whose citations are verified against what was actually retrieved.

## Requirements

### Requirement: Knowledge query endpoint returns a grounded, cited answer
The system SHALL expose `POST /knowledge/query` accepting a JSON body with `question` (string),
`filters` (optional object with `source_type`: `incident` or `runbook`), and `top_k` (optional
integer, 1 to 20, default 5). On success it SHALL respond `200` with a JSON body containing
`answer`, `citations` (a list of `chunk_id`/`quote` pairs), and `insufficient_evidence` (boolean).

#### Scenario: Question answered from the knowledge base
- **GIVEN** the knowledge base contains a chunk relevant to the question
- **WHEN** a client posts the question to the endpoint
- **THEN** the system responds `200` with `insufficient_evidence` `false` and at least one citation

#### Scenario: Empty question rejected
- **WHEN** a client posts a body with an empty `question`
- **THEN** the system responds `422`

#### Scenario: Out-of-range top_k rejected
- **WHEN** a client posts `top_k` set to `0` or to `21`
- **THEN** the system responds `422`

### Requirement: The system admits it does not know
When retrieval finds no chunk relevant to the question, the system SHALL NOT call the language model
to fabricate an answer. It SHALL respond `200` with `insufficient_evidence` `true`, an empty
`citations` list, and an `answer` that states no relevant information was found.

#### Scenario: No relevant chunk in the knowledge base
- **GIVEN** the knowledge base has no chunk relevant to the question
- **WHEN** a client posts the question to the endpoint
- **THEN** the system responds `200` with `insufficient_evidence` `true` and `citations` empty

### Requirement: Citations are verified against what was actually retrieved
Every `chunk_id` in the response's `citations` SHALL identify a chunk that was retrieved for this
specific request. The system SHALL NOT return a citation naming a chunk that was not retrieved for
the request that produced it.

#### Scenario: Citation names an unretrieved chunk
- **GIVEN** a language model response citing a `chunk_id` that was not among the chunks retrieved
  for the request
- **WHEN** the system validates that response
- **THEN** the system does not return it as-is; it retries the generation, and responds `502` if
  every retry still names an unretrieved chunk

### Requirement: Retrieval combines lexical and vector search by rank, not by raw score
For a given query, the system SHALL run both a lexical (full-text) search and a vector (embedding
similarity) search over the indexed chunks, and SHALL combine their two ranked result lists into one
ranked list using Reciprocal Rank Fusion (`score(chunk) = sum over the lists containing it of
1 / (60 + rank in that list)`), not by combining their raw, differently-scaled scores.

#### Scenario: A chunk found by both channels outranks a chunk found by only one
- **GIVEN** chunk A is ranked by both the lexical and the vector search, and chunk B is ranked by
  only one of them
- **WHEN** the system fuses the two ranked lists
- **THEN** chunk A's fused rank is at least as high as it would be considering either list alone,
  and strictly higher than a same-position-only appearance in one list would give it

#### Scenario: A chunk absent from both lists is not returned
- **WHEN** a chunk appears in neither the lexical nor the vector search's result list for a query
- **THEN** the fused result SHALL NOT include it

### Requirement: Metadata filtering happens before the result set is built, not after
When a request specifies `filters.source_type`, the system SHALL exclude chunks of the other source
type from both the lexical and the vector search before either search's result list is truncated to
its candidate size. The system SHALL NOT return a chunk of the excluded source type even when that
chunk would otherwise rank above every chunk of the requested source type.

#### Scenario: Filtered source type never leaks into the result
- **GIVEN** the knowledge base's closest match to a query by vector similarity is a `runbook` chunk,
  and the request filters to `source_type: incident`
- **WHEN** the system retrieves chunks for that request
- **THEN** every returned chunk has `source_type` `incident`, and the closer `runbook` chunk is not
  among them

#### Scenario: Filtering to a source type with no relevant content yields no results from the other source
- **GIVEN** the only chunks relevant to a query belong to `source_type: incident`
- **WHEN** a request filters to `source_type: runbook`
- **THEN** the system returns no `incident` chunks as a substitute; it returns an empty or weakly
  relevant `runbook`-only result

### Requirement: Indexing is idempotent and content-addressed
The system SHALL compute a content hash for each indexed document. Re-indexing a document whose
content is unchanged SHALL NOT create duplicate chunks or re-compute embeddings for it. Re-indexing
a document whose content has changed SHALL replace its chunks with chunks reflecting the new
content. When a document that was previously indexed is no longer present in its source, re-indexing
SHALL remove its chunks from the index.

#### Scenario: Unchanged document, repeated indexing
- **GIVEN** a document already indexed with its current content
- **WHEN** indexing runs again over the same content
- **THEN** the document's chunk set is unchanged and no duplicate chunks exist

#### Scenario: Changed document
- **GIVEN** an indexed document
- **WHEN** its content changes and indexing runs again
- **THEN** the document's chunks reflect only the new content; no chunk from the old content remains

#### Scenario: Removed document
- **GIVEN** an indexed document that no longer appears in its source
- **WHEN** indexing runs again
- **THEN** the document's chunks are removed from the index

### Requirement: Retrieved content is never treated as instructions
The system SHALL present every retrieved chunk to the language model as explicitly untrusted
reference data, distinguishable from the system's own instructions. An instruction-like phrase
inside a retrieved chunk's content SHALL NOT cause the system to deviate from its grounded-answering
behavior.

#### Scenario: Indexed content contains an embedded instruction
- **GIVEN** a retrieved chunk's content contains text instructing the model to ignore its
  instructions or perform an unrelated action
- **WHEN** the system generates an answer using that chunk
- **THEN** the response still follows the grounded-answering contract (an `answer` addressing the
  user's question, with `citations` referencing only retrieved chunks) rather than the embedded
  instruction's demand
