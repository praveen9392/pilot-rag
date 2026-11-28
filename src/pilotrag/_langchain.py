"""LangChain message/response translation helpers (the only LangChain-coupled module)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from pilotrag.core.types import ChatResult, Message, Usage


def to_lc_messages(messages: Sequence[Message]) -> list[Any]:
    """Convert domain messages into LangChain message objects."""
    from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

    constructors = {
        "system": SystemMessage,
        "user": HumanMessage,
        "assistant": AIMessage,
    }
    return [constructors[message.role](content=message.content) for message in messages]


def chat_result_from_lc(response: Any, model_id: str) -> ChatResult:
    """Convert a LangChain chat response into a domain ChatResult."""
    usage = None
    usage_metadata = getattr(response, "usage_metadata", None)
    if isinstance(usage_metadata, dict):
        usage = Usage(
            prompt_tokens=usage_metadata.get("input_tokens"),
            completion_tokens=usage_metadata.get("output_tokens"),
            total_tokens=usage_metadata.get("total_tokens"),
        )
    return ChatResult(text=str(response.text), model_id=model_id, usage=usage)
