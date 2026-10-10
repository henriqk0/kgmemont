"""Ontology query service — grounded natural-language questions over the KG.

Flow: deterministic detection -> out-of-scope guard -> evidence gathering ->
LLM Markdown answer (context-injected). When nothing resolves to the graph,
the service answers *out-of-scope* without ever calling the LLM, which makes
the "must not hallucinate" rule structural.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from app.core.llm import complete
from app.ontology.registry import (
    ABSTRACT_LABELS,
    INHERITANCE_MAP,
    NODE_LABELS,
    RELATIONSHIP_DEFS,
)
from app.repositories.query_repo import QueryRepository

#: Limits that keep the LLM context bounded.
_MAX_ENTITY_CONTEXTS = 5
_MAX_EDGES = 120

OUT_OF_SCOPE_TEXT = (
    "## Out of scope\n\n"
    "This question does not relate to anything in the database (Neo4j). "
    "Ask about the entities stored in the knowledge graph — for example classes, "
    "attributes, requirements, events, actors, use cases, or relations — and how "
    "they affect each other."
)

SYSTEM_PROMPT = """You are a knowledge-graph assistant answering questions about a software \
engineering ontology stored in Neo4j.

STRICT GROUNDING RULES:
1. Base every claim ONLY on the CONTEXT section below (ontology registry + evidence \
gathered live from the graph). Never invent nodes, relationships, properties, or facts.
2. If the context does not support the question, say so explicitly and recommend what \
evidence would be needed. Do not guess.
3. Answer as a Markdown document with sections appropriate to the question, e.g. \
`## Impact`, `## Evidence`, `## Recommendation`. Use bullet lists that name concrete \
nodes and relationship types found in the context.
4. For insertion / hypothetical / modeling questions: describe the required properties \
and keying for the target label based on the registry. Only when INCLUDE_CYPHER=1 may \
you include one fenced ```cypher``` block with a parameterized MERGE; never emit Cypher \
when INCLUDE_CYPHER=0.
5. Keep the answer concise (under ~400 words) and directly tied to the question.
"""

_QUOTED_RE = re.compile(r"""["'`]([^"'`]{2,})["'`]""")
_CODE_RE = re.compile(r"\b([A-Z]{2}\d{3,4})\b")
_WORD_SPLIT_RE = re.compile(r"[^0-9A-Za-zÀ-ÿ]+")

#: Words that carry no entity-matching signal. Functional/analysis vocabulary plus
#: the ontology terms themselves (those are detected separately as domain terms).
_STOPWORDS = frozenset(
    [
        "a", "an", "the", "this", "that", "these", "those", "is", "are", "was",
        "were", "be", "been", "being", "of", "to", "in", "on", "at", "for",
        "and", "or", "but", "if", "then", "what", "which", "who", "whom",
        "whose", "how", "why", "would", "will", "could", "should", "can",
        "may", "must", "does", "do", "did", "have", "has", "had", "not", "no",
        "yes", "with", "without", "about", "from", "into", "over", "under",
        "between", "through", "during", "when", "where", "there", "here",
        "all", "any", "some", "one", "two", "both", "each", "many", "much",
        "more", "most", "other", "another", "every", "only", "also", "very",
        "just", "tell", "me", "please", "show", "list", "give", "explain",
        "describe", "happen", "happens", "affected", "affects", "impact",
        "affect", "removed", "remove", "removing", "delete", "deleting",
        "deleted", "drop", "dropping", "dropped", "change", "changing",
        "changed", "changes", "update", "updating", "updated", "modify",
        "modifying", "modified", "rename", "renaming", "renamed", "insert",
        "inserting", "inserted", "add", "adding", "added", "create", "creating",
        "created", "new", "best", "way", "need", "needs", "needed", "require",
        "requires", "required", "must", "should", "want", "wants", "like",
        "using", "use", "uses", "used", "made", "make", "makes", "based",
        "depends", "depend", "dependent", "reference", "references", "referencing",
        "referenced", "related", "relates", "relating", "regarding", "specific",
        "specified", "specify", "specifies", "suppose", "supposed", "imagine",
        "introduce", "introducing", "introduced", "consider", "considering",
        "hypothetical", "hypothetically", "would", "could", "might", "maybe",
        "possible", "possibly", "class", "classes", "attribute", "attributes",
        "requirement", "requirements", "event", "events", "actor", "actors",
        "relation", "relations", "relationship", "relationships", "usecase",
        "use", "case", "step", "steps", "enum", "entity", "entities",
        "cardinality", "stereotype", "de", "da", "do", "das", "dos", "em",
        "no", "na", "nos", "nas", "com", "para", "que", "uma", "um", "o", "a",
        "os", "as", "se", "ao", "aos", "um", "uma", "pelo", "pela", "ser",
        "sendo", "foi", "era", "sao", "estao", "estar", "tem", "ter", "há",
        "como", "quando", "onde", "por", "mais", "menos", "tudo", "todos",
        "toda", "todas", "outro", "outra", "outros", "outras", "cada", "qual",
        "quais", "existe", "existem", "existir", "exist", "exists", "inserir", "adicionar",
        "criar", "novo", "nova", "melhor", "forma", "precisa", "preciso",
        "depende", "afeta", "afetar", "remover", "remocao", "alterar",
        "modificar", "mudar", "referencia", "referenciar", "relacionado",
    ]
)

_HYPOTHETICAL_RE = re.compile(
    r"\b(what if|suppose|imagine|hypothetically|"
    r"if (i|we) (added|insert|introduce|created|create|put))\b",
    re.IGNORECASE,
)

_ONTOLOGY_TERMS_RE = re.compile(
    r"\b(class|classes|attribute|attributes|requirement|requirements|"
    r"functional requirement|business rule|event|events|actor|actors|"
    r"relation|relations|relationship|usecase|use case|step|steps|enum|"
    r"entity|entities|cardinality|stereotype)\b",
    re.IGNORECASE,
)


@dataclass
class QueryResult:
    """Outcome of answering a question over the graph."""

    status: str  # "answered" | "out_of_scope" | "error"
    question_type: str
    subject: str | None
    answer: str


def tokenize(question: str) -> list[str]:
    """Extract candidate entity tokens from a question.

    Quoted phrases and domain codes (FR001, BR003, ...) are kept whole; the
    remaining words are filtered for stopwords. Returns unique, lowercased
    tokens.
    """
    lowered = question.lower()
    raw: list[str] = [match.strip().lower() for match in _QUOTED_RE.findall(question)]
    raw.extend(code.lower() for code in _CODE_RE.findall(question))
    # Words inside quoted phrases were already captured whole — remove the
    # quoted spans so their parts do not leak back as separate tokens.
    stripped = _QUOTED_RE.sub(" ", lowered)
    raw.extend(word for word in _WORD_SPLIT_RE.split(stripped) if word not in _STOPWORDS)
    return list(dict.fromkeys(tok for tok in raw if len(tok) >= 2))


def is_hypothetical(question: str) -> bool:
    """True when the question proposes an entity/edge that may not exist yet."""
    return bool(_HYPOTHETICAL_RE.search(question))


def _has_ontology_term(question: str) -> bool:
    return bool(_ONTOLOGY_TERMS_RE.search(question))


def classify(question: str) -> str:
    """Determine the question type from phrasing (deterministic)."""
    if is_hypothetical(question):
        return "HYPOTHETICAL"
    q = question.lower()
    if re.search(r"\bremov\w*\b|\bdelet\w*\b|\bdrop\w*\b", q) or re.search(
        r"affected.*removed|removing.*affect", q
    ):
        return "REMOVAL_IMPACT"
    if re.search(r"\b(update|change|modify|rename)\w*\b", q):
        return "UPDATE_IMPACT"
    if re.search(
        r"\b(best way to (insert|add|create)|how (do|to|can) (i|we) (insert|add|create|put))\b",
        q,
    ):
        return "INSERTION_GUIDANCE"
    if re.search(r"\bdoes .* exist\b|\bexists\b|\bis there (a|an|any)\b", q):
        return "EXISTENCE"
    if re.search(
        r"\b(which|what|who)\b.*\b(reference[sd]?|relate[sd]?|depend[sd]?|affect\w*)\b", q
    ):
        return "RELATIONSHIP_QUERY"
    return "GENERAL"


def build_registry_excerpt() -> str:
    """Compact, human-readable registry excerpt for the LLM context."""
    lines = ["### Node labels (label -> properties)", ""]
    for name, defn in sorted(NODE_LABELS.items()):
        abstract = " (abstract)" if name in ABSTRACT_LABELS else ""
        lines.append(f"- `{name}`: {defn.properties}{abstract}")
    lines.extend(["", "### Relationships (TYPE: Source -> Target [min,max])", ""])
    for rdef in RELATIONSHIP_DEFS:
        lines.append(
            f"- `{rdef.type}`: `{rdef.source}` -> `{rdef.target}` "
            f"[{rdef.min_cardinality},{rdef.max_cardinality}]"
        )
    lines.extend(["", "### Inheritance (child -> parent)", ""])
    for child, parent in sorted(INHERITANCE_MAP.items()):
        lines.append(f"- `{child}` -> `{parent}`")
    return "\n".join(lines)


class OntologyQueryService:
    """Orchestrates detection, guard, evidence, and the LLM answer step."""

    def __init__(self, repo: QueryRepository | None = None) -> None:
        self.repo = repo or QueryRepository()

    async def answer(self, question: str, include_cypher: bool) -> QueryResult:
        """Answer a question, grounded in the live graph (or out-of-scope)."""
        tokens = tokenize(question)
        hypothetical = is_hypothetical(question)
        ontology_term = _has_ontology_term(question)
        qtype = classify(question)

        instances = await self.repo.find_instances(tokens)

        # Deterministic out-of-scope guard: nothing resolved, no hypothetical
        # framing, no ontology vocabulary -> no LLM call at all.
        if not instances and not hypothetical and not ontology_term:
            return QueryResult("out_of_scope", "UNRECOGNIZED", None, OUT_OF_SCOPE_TEXT)

        subject = (
            f"{instances[0]['label']}:{instances[0]['key_value']}" if instances else None
        )
        evidence = await self._gather_evidence(instances, hypothetical, ontology_term)
        prompt = self._build_prompt(question, include_cypher, qtype, evidence)

        try:
            text = await complete(system_prompt=SYSTEM_PROMPT, user_prompt=prompt)
        except Exception as exc:  # noqa: BLE001 — LLM failures must not fabricate
            return QueryResult(
                "error",
                qtype,
                subject,
                f"# Answer unavailable\n\n**Reason:** could not produce a grounded "
                f"answer ({exc}).",
            )
        return QueryResult("answered", qtype, subject, text)

    async def _gather_evidence(
        self,
        instances: list[dict[str, Any]],
        hypothetical: bool,
        ontology_term: bool,
    ) -> dict[str, Any]:
        contexts: list[dict[str, Any]] = []
        for inst in instances[:_MAX_ENTITY_CONTEXTS]:
            context = await self.repo.get_entity_context(
                inst["label"], inst["key_value"]
            )
            context["outgoing"] = context.get("outgoing", [])[:_MAX_EDGES]
            context["incoming"] = context.get("incoming", [])[:_MAX_EDGES]
            contexts.append(context)

        summary = None
        if not instances and ontology_term:
            summary = await self.repo.get_schema_summary()

        return {
            "subjects": [
                {
                    "label": i["label"],
                    "key_prop": i["key_prop"],
                    "key_value": i["key_value"],
                    "properties": i["properties"],
                }
                for i in instances[:_MAX_ENTITY_CONTEXTS]
            ],
            "contexts": contexts,
            "schema_summary": summary,
            "hypothetical": hypothetical,
        }

    def _build_prompt(
        self,
        question: str,
        include_cypher: bool,
        qtype: str,
        evidence: dict[str, Any],
    ) -> str:
        flag = "1" if include_cypher else "0"
        body = {
            "question_type": qtype,
            "matched_subjects": evidence["subjects"],
            "graph_context": evidence["contexts"],
            "schema_summary": evidence["schema_summary"],
            "hypothetical": evidence["hypothetical"],
        }
        return (
            f"QUESTION: {question}\n"
            f"INCLUDE_CYPHER={flag}\n\n"
            "CONTEXT (ground truth — do not add facts beyond this):\n"
            "[ONTO]\n"
            f"{build_registry_excerpt()}\n\n"
            "[EVIDENCE]\n"
            f"{json.dumps(body, ensure_ascii=False, default=str, indent=2)}\n"
        )
