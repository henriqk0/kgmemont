# Skill: Ontology Query

## Purpose

Answers natural-language questions about the entities and relationships stored in the Neo4j knowledge graph (per the ontological meta-model). Questions cover modeling consequences — removal/update impact ("what would be affected if class _X_ were removed?"), insertion guidance ("best way to insert class _Y_ / attribute _Z_ / requirement _O_?"), existence and relationship queries ("which events reference FR003?"), and hypothetical scenarios ("what if I added class _T_, one per Livro?").

The answer is produced **grounded in the live graph**: a deterministic layer resolves entity references and gathers evidence; the LLM then writes a **Markdown document** from that context only. If the question cannot be related to anything in the database, the service responds **out-of-scope without calling the LLM** — hallucination is structurally impossible.

> **Dependencies:** `ontological-meta-model` (registry authority), `rex-json-ingestion` (requirements/entities), `graph-audit` (planned — same evidence queries), `app/core/llm.py`.

## 1. Implementation Status

- **Live on `main`.** `POST /api/v1/query/` — implemented and tested.

## 2. Orchestration Flow

```
POST /api/v1/query/  {"question": "...", "include_cypher": 0|1}
        │
        ▼
1. Detect (deterministic)
   ├── tokenize + resolve instances (repo: label/key matches against live graph)
   ├── extract codes (FR\d{3}, BR\d{3})
   ├── detect hypothetical markers ("what if", "if I added", ...)
   └── classify question type (REMOVAL_IMPACT / UPDATE_IMPACT / INSERTION_GUIDANCE
        / EXISTENCE / RELATIONSHIP_QUERY / HYPOTHETICAL / GENERAL)
        │
        ▼
2. Guard — nothing resolved AND not hypothetical AND no ontology terms?
        │ Yes ───────────────►  out_of_scope answer (NO LLM call)
        ▼ No
3. Gather evidence (deterministic)
   ├── entity contexts: node + incoming/outgoing edges (types, endpoints)
   ├── registry excerpt: labels/properties/inheritance + relationship cardinalities
   └── matched subjects (cap: ~5 entities, bounded edge count)
        │
        ▼
4. LLM (app/core/llm.complete)
   └── system = ontology + grounding rules; user = question + context JSON + flag
        │
        ▼
QueryResponse { status, question_type, subject, answer: <markdown> }
```

## 3. Input

```json
POST /api/v1/query/
{
  "question": "What would be affected if class Livro were removed?",
  "include_cypher": 0
}
```

- `question`: min 3 characters.
- `include_cypher`: `0` (default) or `1`. When `1`, insertion/hypothetical answers include a parameterized `MERGE` Cypher block built from the registry's required properties; when `0`, only properties, keying, and dependencies are described — **no Cypher is emitted**.

## 4. Output

```json
{
  "status": "answered",
  "question_type": "REMOVAL_IMPACT",
  "subject": "Class:Livro",
  "answer": "# Impact of removing Livro\n\n## Impact\n...\n\n## Evidence\n- `Class Livro` ...\n\n## Recommendation\n..."
}
```

- `answer` is a **Markdown document** with grounded sections (Impact / Evidence / Recommendation, adjusted per question type).
- `status`: `answered` | `out_of_scope` | `error`.
- **out-of-scope** — reserved for questions with no resolvable entity, no code, no ontology term, and no hypothetical framing. Deterministic, no LLM call, e.g.:

```json
{ "status": "out_of_scope", "question_type": "UNRECOGNIZED", "subject": null,
  "answer": "This question does not relate to anything in the database (Neo4j). ..." }
```

## 5. Question Classification

| Type | Triggers | Behavior |
|---|---|---|
| `REMOVAL_IMPACT` | remove / delete / drop / "affected if ... removed" | Gather the entity + everything that references it (incoming edges, dependent requirements, events/steps that manipulate it) |
| `UPDATE_IMPACT` | change / update / modify / rename | Same evidence as removal; LLM reasons about rename/reshape ripple |
| `INSERTION_GUIDANCE` | "best way to insert/add/create ..." + a target label | Registry-required properties + keying; conditional Cypher per flag |
| `EXISTENCE` | "does ... exist" / "is there a ..." | Evidence = matched instances (or absence with count 0) |
| `RELATIONSHIP_QUERY` | "which ... reference/relate to ..." / "what depends on ..." | Incoming/outgoing edge evidence |
| `HYPOTHETICAL` | "what if I added ..." / "suppose ..." / one-per-/many-to cardinality phrasing | Anchor entities + registry; LLM reasons about the hypothetical shape |
| `GENERAL` | fallback (ontology terms present) | Schema-summary evidence |

## 6. Grounding Rules (system prompt)

1. Every claim must be supported **only** by the provided context (registry excerpt + live Neo4j evidence). Never invent nodes, edges, or properties.
2. If the context cannot support the question, say so explicitly.
3. Output Markdown with concrete, named nodes/relationships from the evidence.
4. For insertion/hypothetical questions: describe required properties and keying; emit a parameterized `MERGE` only when `include_cypher = 1`.

## 7. Key Files

| File | Role |
|---|---|
| `app/api/v1/routes/query.py` | `POST /api/v1/query/` handler |
| `app/services/ontology_query_service.py` | Detect → guard → evidence → prompt → LLM orchestration |
| `app/repositories/query_repo.py` | Evidence Cypher: instance resolution, entity context, schema summary |
| `app/ontology/registry.py` | Registry excerpt (labels, properties, relationships, inheritance) |
| `app/core/llm.py` | `complete()` — LLM call |
| `app/repositories/base.py` | `BaseRepository.run_query` |
| `tests/unit/test_query_repo.py` | Repo query-construction tests (fake driver) |
| `tests/unit/test_query_service.py` | Detection, guard, evidence, prompt, flags |
| `tests/unit/test_routes.py` | `TestQueryRoute` — HTTP contract |

## 8. Dependencies

- `ontological-meta-model` skill (registry excerpt)
- `app/repositories/base.py`, `app/repositories/query_repo.py`
- `app/core/llm.py` (OpenRouter)
- Live Neo4j for evidence (empty graph → empty evidence, still grounded)

## 9. Constraints

- **No hallucination:** out-of-scope is decided deterministically **before** any LLM call; LLM input is restricted to real evidence + registry.
- Evidence queries are parameterized (`$` syntax) and bounded (cap entities and edges).
- `include_cypher = 0` ⇒ the answer must not contain a Cypher block.
- LLM failures are captured as `status: "error"` with a factual Markdown note — never a fabricated answer.
- Follows the repository write-path whitelist: `query_repo.py` only reads; it never mutates the graph.

## 10. Test Plan

### Repo (`tests/unit/test_query_repo.py`)
- [x] Instance resolution issues parameterized queries per queryable (label, key)
- [x] Entity context runs outgoing + incoming edge queries
- [x] Schema summary queries labels and relationship types

### Service (`tests/unit/test_query_service.py`)
- [x] Out-of-scope question → guard, **no LLM call**, status `out_of_scope`
- [x] Existence question with a resolved entity → LLM called, context includes the entity
- [x] Removal phrasing → `REMOVAL_IMPACT`
- [x] Hypothetical phrasing → `HYPOTHETICAL`, anchor context gathered
- [x] `include_cypher=1` reaches the LLM prompt; `=0` suppresses Cypher
- [x] LLM exception → `status: error`, no fabricated answer

### Routes (`tests/unit/test_routes.py::TestQueryRoute`)
- [x] Valid question → 200, `answered`, Markdown answer
- [x] Out-of-scope → 200, `out_of_scope`
- [x] `include_cypher: 2` → 422; empty question → 422