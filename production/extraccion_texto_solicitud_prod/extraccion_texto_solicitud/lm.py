from __future__ import annotations

import logging
from typing import Any, Tuple

import dspy

from .models import ExtractorConfig

logger = logging.getLogger(__name__)


def build_lm(config: ExtractorConfig) -> dspy.LM:
    """Constructs an isolated dspy.LM instance from ExtractorConfig."""
    target_info = (
        f"{config.normalized_api_base} (model: {config.normalized_model})"
        if config.normalized_api_base
        else f"cloud provider (model: {config.normalized_model})"
    )
    logger.info("Initializing LLM client via %s", target_info)

    kwargs: dict[str, Any] = {
        "model": config.normalized_model,
        "temperature": config.llm_temperature,
        "max_tokens": config.llm_max_tokens,
        "cache": config.cache,
    }
    if config.llm_api_key:
        kwargs["api_key"] = config.llm_api_key
    if config.normalized_api_base:
        kwargs["api_base"] = config.normalized_api_base
    if config.llm_reasoning_effort and config.llm_reasoning_effort.strip():
        kwargs["reasoning_effort"] = config.llm_reasoning_effort.strip()

    return dspy.LM(**kwargs)


def build_adapter() -> dspy.ChatAdapter:
    """Constructs the DSPy ChatAdapter used for inference."""
    return dspy.ChatAdapter(use_json_adapter_fallback=False)


def extract_usage(tracker: Any, lm: Any) -> Tuple[int, int, int]:
    """Extracts (prompt_tokens, completion_tokens, total_tokens) from DSPy usage tracker."""
    prompt_tokens = 0
    completion_tokens = 0
    total_tokens = 0

    usage_by_lm = tracker.get_total_tokens() if tracker is not None else None
    if usage_by_lm:
        for entry in usage_by_lm.values():
            prompt_tokens += int(entry.get("prompt_tokens") or 0)
            completion_tokens += int(entry.get("completion_tokens") or 0)
            total_tokens += int(entry.get("total_tokens") or 0)
    elif getattr(lm, "history", None):
        last_usage = lm.history[-1].get("usage") or {}
        prompt_tokens = int(last_usage.get("prompt_tokens") or 0)
        completion_tokens = int(last_usage.get("completion_tokens") or 0)
        total_tokens = int(last_usage.get("total_tokens") or 0)

    if total_tokens == 0 and (prompt_tokens or completion_tokens):
        total_tokens = prompt_tokens + completion_tokens

    return prompt_tokens, completion_tokens, total_tokens
