from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional, Union

_KNOWN_PROVIDER_PREFIXES = (
    "openai/",
    "anthropic/",
    "gemini/",
    "google/",
    "azure/",
    "ollama/",
)


@dataclass(frozen=True)
class AnchorConfig:
    """Configuration for OCR text anchoring and fuzzy alignment."""

    min_score: float = 75.0
    anchor_len: int = 80
    min_long_text_len: int = 160
    max_internal_gap: int = 1500

    def __post_init__(self) -> None:
        if not (0.0 <= self.min_score <= 100.0):
            raise ValueError("min_score must be between 0.0 and 100.0")
        if self.anchor_len <= 0:
            raise ValueError("anchor_len must be greater than 0")
        if self.min_long_text_len <= 0:
            raise ValueError("min_long_text_len must be greater than 0")
        if self.max_internal_gap < 0:
            raise ValueError("max_internal_gap must be >= 0")


@dataclass(frozen=True)
class ExtractorConfig:
    """Immutable runtime configuration for SolicitudExtractor."""

    llm_model: str
    llm_api_key: Optional[str] = None
    llm_api_base: Optional[str] = None
    llm_temperature: float = 0.0
    llm_max_tokens: int = 4096
    llm_reasoning_effort: Optional[str] = None
    optimized_json_path: Optional[Union[str, Path]] = None
    anchor: AnchorConfig = field(default_factory=AnchorConfig)
    request_delay_seconds: float = 0.0
    cache: bool = False

    def __post_init__(self) -> None:
        if not self.llm_model or not self.llm_model.strip():
            raise ValueError("llm_model must be a non-empty string")
        if self.llm_temperature < 0.0:
            raise ValueError("llm_temperature must be >= 0.0")
        if self.llm_max_tokens <= 0:
            raise ValueError("llm_max_tokens must be greater than 0")
        if self.request_delay_seconds < 0.0:
            raise ValueError("request_delay_seconds must be >= 0.0")
        if self.optimized_json_path is not None and not isinstance(self.optimized_json_path, Path):
            object.__setattr__(self, "optimized_json_path", Path(self.optimized_json_path))

    @property
    def normalized_api_base(self) -> Optional[str]:
        if not self.llm_api_base or not self.llm_api_base.strip():
            return None
        base = self.llm_api_base.strip().rstrip("/")
        if not base.endswith("/v1") and not any(
            prov in base for prov in ("anthropic.com", "googleapis.com")
        ):
            base = f"{base}/v1"
        return base

    @property
    def normalized_model(self) -> str:
        model = self.llm_model.strip()
        if self.normalized_api_base and not any(
            model.startswith(prefix) for prefix in _KNOWN_PROVIDER_PREFIXES
        ):
            return f"openai/{model}"
        return model


@dataclass(frozen=True)
class AnchorResult:
    """Result of aligning predicted text back to the source OCR text."""

    aligned_text: str
    span_inicio: Optional[int] = None
    span_fin: Optional[int] = None
    score_similitud: float = 0.0
    es_exacto: bool = False


@dataclass(frozen=True)
class ExtractionResult:
    """Immutable result of request fragment extraction from a judicial document."""

    texto_solicitud: str
    span_inicio: Optional[int] = None
    span_fin: Optional[int] = None
    score_similitud: float = 0.0
    es_exacto: bool = False
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    duration_seconds: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
