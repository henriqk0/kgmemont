"""Review node — sends architecture to LLM for review."""

from __future__ import annotations

from app.agents.state import ArchitectureReviewState
from app.core.llm import complete


async def review_architecture(state: ArchitectureReviewState) -> ArchitectureReviewState:
    parsed = state.get("parsed_json") or {}

    prompt = (
        "Review the following software architecture description against best practices. "
        "Identify potential issues, risks, and improvement opportunities.\n\n"
        f"Architecture: {parsed}\n\n"
        "Provide your review as a structured report with: violations, recommendations, and overall score."
    )

    try:
        review = await complete(
            system_prompt="You are an expert software architecture reviewer.",
            user_prompt=prompt,
        )
        state["llm_review"] = review
    except Exception as exc:
        state["llm_review"] = f"Review failed: {exc}"

    return state
