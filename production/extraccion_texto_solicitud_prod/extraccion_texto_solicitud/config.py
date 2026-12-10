from __future__ import annotations

from pathlib import Path
from typing import Any, Optional, Union

from pydantic_settings import BaseSettings, SettingsConfigDict

from .models import AnchorConfig, ExtractorConfig


class _EnvSettings(BaseSettings):
    """Internal Pydantic Settings loader for environment variables and .env files."""

    model_config = SettingsConfigDict(
        env_file_encoding="utf-8",
        extra="ignore",
    )

    llm_api_base: Optional[str] = None
    llm_api_key: Optional[str] = None
    llm_model: Optional[str] = None
    llm_temperature: float = 0.0
    llm_max_tokens: int = 4096
    llm_reasoning_effort: Optional[str] = None
    optimized_json_path: Optional[Path] = None
    fuzzy_anchor_min_score: float = 75.0
    request_delay_seconds: float = 0.0


def _discover_env_file(env_file: Optional[Union[str, Path]]) -> Optional[Path]:
    """Resolves .env file precedence: explicit path -> CWD/.env -> process env vars."""
    if env_file is not None:
        explicit = Path(env_file)
        if not explicit.exists():
            raise FileNotFoundError(f".env file not found at: {explicit.resolve()}")
        return explicit

    cwd_env = Path.cwd() / ".env"
    if cwd_env.exists():
        return cwd_env

    return None


def _resolve_json_path(
    raw_path: Optional[Union[str, Path]],
    base_dir: Optional[Path],
) -> Optional[Path]:
    if raw_path is None:
        return None
    path = Path(raw_path)
    if path.is_absolute():
        return path
    for root in (base_dir, Path.cwd()):
        if root is not None:
            candidate = root / path
            if candidate.exists():
                return candidate
    return path


def load_config_from_env(
    env_file: Optional[Union[str, Path]] = None,
    **overrides: Any,
) -> ExtractorConfig:
    """Loads ExtractorConfig from environment variables and an optional consumer .env file.

    Precedence for .env discovery when ``env_file`` is omitted:
        1. ``Path.cwd() / ".env"`` (consumer project directory)
        2. Process environment variables only
    """
    resolved_env = _discover_env_file(env_file)
    anchor_override = overrides.pop("anchor", None)

    env_settings = _EnvSettings(
        _env_file=str(resolved_env) if resolved_env is not None else None,
        **overrides,
    )

    if not env_settings.llm_model or not env_settings.llm_model.strip():
        raise ValueError(
            "Missing required LLM_MODEL configuration. Set LLM_MODEL in your .env file, "
            "environment variables, or pass it explicitly via ExtractorConfig."
        )

    base_dir = resolved_env.parent if resolved_env is not None else Path.cwd()
    resolved_json = _resolve_json_path(env_settings.optimized_json_path, base_dir)

    anchor_cfg = (
        anchor_override
        if isinstance(anchor_override, AnchorConfig)
        else AnchorConfig(min_score=env_settings.fuzzy_anchor_min_score)
    )

    return ExtractorConfig(
        llm_model=env_settings.llm_model,
        llm_api_key=env_settings.llm_api_key,
        llm_api_base=env_settings.llm_api_base,
        llm_temperature=env_settings.llm_temperature,
        llm_max_tokens=env_settings.llm_max_tokens,
        llm_reasoning_effort=env_settings.llm_reasoning_effort,
        optimized_json_path=resolved_json,
        anchor=anchor_cfg,
        request_delay_seconds=env_settings.request_delay_seconds,
    )
