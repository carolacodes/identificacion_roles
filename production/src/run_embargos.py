"""Punto de entrada para el procesamiento de embargos."""

from __future__ import annotations

from typing import Any

from .pipeline import PipelineIdentificacionRoles


_pipeline: PipelineIdentificacionRoles | None = None


def procesar_embargo(
    documento: dict[str, Any],
    campo_texto: str | None = None,
    numero_archivo: str = "1",
) -> dict[str, Any]:
    """Procesa un embargo individual y retorna el resultado."""

    global _pipeline

    if _pipeline is None:
        _pipeline = PipelineIdentificacionRoles("embargos")

    return _pipeline.procesar(
        documento=documento,
        campo_texto=campo_texto,
        numero_archivo=numero_archivo,
    )