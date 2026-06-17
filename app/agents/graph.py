"""Master LangGraph StateGraph for architecture review workflow."""

from __future__ import annotations

from langgraph.graph import StateGraph

from app.agents.nodes.review_node import review_architecture
from app.agents.nodes.validate_node import validate_architecture
from app.agents.state import ArchitectureReviewState


def _should_review(state: ArchitectureReviewState) -> str:
    if state.get("ontology_violations"):
        return "report_violations"
    return "review"


workflow = StateGraph(ArchitectureReviewState)

workflow.add_node("validate", validate_architecture)
workflow.add_node("review", review_architecture)

workflow.set_entry_point("validate")
workflow.add_conditional_edges(
    "validate",
    _should_review,
    {"review": "review", "report_violations": "__end__"},
)
workflow.add_edge("review", "__end__")

review_graph = workflow.compile()
