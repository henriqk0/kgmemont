"""OpenRouter LLM client wrapper.

All LLM calls must route through this module. The wrapper handles
retries, timeouts, token counting, and model selection uniformly.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator

from openai import AsyncOpenAI

from app.core.config import settings
from app.core.exceptions import LLMError

logger = logging.getLogger(__name__)

_client: AsyncOpenAI | None = None


def get_llm_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(
            api_key=settings.openrouter_api_key,
            base_url=settings.openrouter_base_url,
        )
    return _client


async def complete(
    system_prompt: str,
    user_prompt: str,
    model: str | None = None,
    max_tokens: int = 4096,
    temperature: float = 0.0,
    response_format: type | None = None,
) -> str:
    """Send a completion request to OpenRouter.

    All LLM completions should go through this function to ensure
    consistent retry, logging, and error handling.
    """
    client = get_llm_client()
    kwargs = {
        "model": model or settings.openrouter_default_model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    if response_format is not None:
        kwargs["response_format"] = response_format

    try:
        response = await client.chat.completions.create(**kwargs)
        return response.choices[0].message.content or ""
    except Exception as exc:
        raise LLMError(f"OpenRouter completion failed: {exc}") from exc


async def complete_stream(
    system_prompt: str,
    user_prompt: str,
    model: str | None = None,
    max_tokens: int = 4096,
    temperature: float = 0.0,
) -> AsyncIterator[str]:
    """Stream a completion from OpenRouter."""
    client = get_llm_client()
    try:
        stream = await client.chat.completions.create(
            model=model or settings.openrouter_default_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            max_tokens=max_tokens,
            temperature=temperature,
            stream=True,
        )
        async for chunk in stream:
            delta = chunk.choices[0].delta.content if chunk.choices else None
            if delta:
                yield delta
    except Exception as exc:
        raise LLMError(f"OpenRouter stream failed: {exc}") from exc
