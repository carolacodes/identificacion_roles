"""
SolicitudExtractor: in-memory black-box facade for judicial request extraction.

Receives plain text as a string and returns an ``ExtractionResult``.
Format-agnostic: never reads CSV/JSON/TXT inputs, never writes output files,
never calls ``sys.exit``, and never mutates global DSPy configuration.
"""
from __future__ import annotations

import time
from dataclasses import replace
from pathlib import Path
from typing import Any, Iterable, Iterator, Optional, Union

import dspy

from .anchoring import anchor_to_ocr
from .config import load_config_from_env
from .lm import build_adapter, build_lm, extract_usage
from .models import ExtractionResult, ExtractorConfig
from .program import load_optimized_program, strip_dspy_markers


class SolicitudExtractor:
    """Black-box extractor for judicial request fragments using a configurable DSPy JSON."""

    def __init__(
        self,
        config: Optional[ExtractorConfig] = None,
        json_path: Optional[Union[str, Path]] = None,
        *,
        lm: Optional[Any] = None,
        adapter: Optional[Any] = None,
        program: Optional[Any] = None,
    ) -> None:
        if config is None:
            if lm is None:
                raise ValueError(
                    "config is required when lm is not provided. "
                    "Pass an ExtractorConfig or use SolicitudExtractor.from_env()."
                )
            base_config = ExtractorConfig(llm_model="injected-lm")
        else:
            base_config = config

        resolved_json: Optional[Path]
        if json_path is not None:
            resolved_json = Path(json_path)
        else:
            resolved_json = base_config.optimized_json_path

        if program is None and resolved_json is None:
            raise ValueError(
                "Missing required optimized_json_path. Pass json_path, set "
                "optimized_json_path in ExtractorConfig, or define OPTIMIZED_JSON_PATH in your environment."
            )

        self.config: ExtractorConfig = replace(
            base_config, optimized_json_path=resolved_json
        )

        self._lm = lm if lm is not None else build_lm(self.config)
        self._adapter = adapter if adapter is not None else build_adapter()
        self._program = (
            program
            if program is not None
            else load_optimized_program(resolved_json)  # type: ignore[arg-type]
        )

    @classmethod
    def from_env(
        cls,
        env_file: Optional[Union[str, Path]] = None,
        json_path: Optional[Union[str, Path]] = None,
        **overrides: Any,
    ) -> SolicitudExtractor:
        """Creates a SolicitudExtractor configured from environment variables / .env file."""
        config = load_config_from_env(env_file=env_file, **overrides)
        return cls(config=config, json_path=json_path)

    def extract(self, oficio: Optional[str], anchor: bool = True) -> ExtractionResult:
        """Extracts the request fragment from plain document text.

        Args:
            oficio: Plain text of the judicial document.
            anchor: If True, anchors the LLM output back to the source text to compute
                exact character spans and similarity score.

        Returns:
            ExtractionResult with the extracted fragment, spans, score, token usage, and timing.
        """
        if not oficio or not oficio.strip():
            return ExtractionResult(texto_solicitud="")

        if self.config.request_delay_seconds > 0:
            time.sleep(self.config.request_delay_seconds)

        t_start = time.perf_counter()
        with dspy.context(lm=self._lm, adapter=self._adapter):
            with dspy.track_usage() as tracker:
                pred = self._program.predictor(oficio=oficio)
        duration = round(time.perf_counter() - t_start, 3)

        prompt_tokens, completion_tokens, total_tokens = extract_usage(tracker, self._lm)
        raw_text = strip_dspy_markers(getattr(pred, "texto_solicitud", "") or "")

        if not anchor:
            return ExtractionResult(
                texto_solicitud=raw_text,
                span_inicio=None,
                span_fin=None,
                score_similitud=0.0,
                es_exacto=False,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                duration_seconds=duration,
            )

        anchored = anchor_to_ocr(
            predicted_text=raw_text,
            ocr_text=oficio,
            config=self.config.anchor,
        )

        return ExtractionResult(
            texto_solicitud=anchored.aligned_text,
            span_inicio=anchored.span_inicio,
            span_fin=anchored.span_fin,
            score_similitud=anchored.score_similitud,
            es_exacto=anchored.es_exacto,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            duration_seconds=duration,
        )

    def extract_batch(
        self,
        oficios: Iterable[Optional[str]],
        anchor: bool = True,
    ) -> Iterator[ExtractionResult]:
        """Lazily extracts request fragments for any iterable of plain texts."""
        for doc in oficios:
            yield self.extract(doc, anchor=anchor)
