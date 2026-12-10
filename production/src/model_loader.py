"""Carga centralizada de modelos GLiNER2."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


class ModelLoaderError(ValueError):
    """Error al cargar o configurar un modelo."""


@dataclass(slots=True)
class LoadedModel:
    """
    Wrapper común para modelos de distintas arquitecturas.
    """

    model: Any
    architecture: str
    model_id: str
    display_name: str


def load_model(model_config: dict[str, Any]) -> LoadedModel:
    """
    Carga un modelo según la arquitectura declarada en modelos.yaml.

    Soporta únicamente GLiNER2.
    """
    if not model_config.get("enabled", False):
        raise ModelLoaderError(
            f"El modelo '{model_config.get('display_name')}' no está habilitado."
        )

    model_id = model_config.get("model_id")
    if not model_id:
        raise ModelLoaderError(
            "El modelo no tiene model_id configurado."
        )

    architecture = str(
        model_config.get("architecture", "")
    ).strip().lower()

    display_name = str(
        model_config.get("display_name", model_id)
    )

    device = str(
        model_config.get("device", "cpu")
    )

    if architecture != "gliner2":
        raise ModelLoaderError(
            f"Arquitectura no soportada: '{architecture}'. "
            "Valor permitido: gliner2."
        )

    model = _load_gliner2(
        model_id=model_id,
        device=device,
    )

    return LoadedModel(
        model=model,
        architecture=architecture,
        model_id=model_id,
        display_name=display_name,
    )


def _load_gliner2(
    model_id: str,
    device: str,
) -> Any:
    """
    Carga modelos GLiNER2 actuales.

    Se usa AutoExtractor cuando es posible.
    """
    try:
        import gliner2
    except ImportError as exc:
        raise ModelLoaderError(
            "No se pudo importar gliner2. "
            "Instalá las dependencias con: pip install -r production/requirements.txt. "
            f"Detalle: {exc}"
        ) from exc

    auto_error: Exception | None = None
    auto_cls = getattr(gliner2, "AutoExtractor", None)
    if auto_cls is not None:
        try:
            return auto_cls.from_pretrained(
                model_id,
                map_location=device,
            )
        except Exception as exc:
            auto_error = exc

    # Fallback útil para checkpoints span/legacy o versiones sin AutoExtractor.
    try:
        from gliner2 import GLiNER2

        return GLiNER2.from_pretrained(
            model_id,
            map_location=device,
        )
    except Exception as fallback_error:
        auto_detail = (
            str(auto_error) if auto_error is not None
            else "AutoExtractor no está disponible"
        )
        raise ModelLoaderError(
            f"No se pudo cargar el modelo GLiNER2 '{model_id}'. "
            f"AutoExtractor: {auto_detail}. "
            f"GLiNER2 fallback: {fallback_error}"
        ) from fallback_error
