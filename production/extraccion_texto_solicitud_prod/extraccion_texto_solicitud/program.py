from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Union

import dspy

logger = logging.getLogger(__name__)

_DSPY_LEADING_HEADER_RE = re.compile(
    r"^\s*\[\[\s*##\s*[\w_]+\s*##\s*\]\]\s*",
    re.IGNORECASE,
)
_DSPY_COMPLETED_TAIL_RE = re.compile(
    r"\s*\[\[\s*##\s*completed\b.*$",
    re.IGNORECASE | re.DOTALL,
)
_DSPY_INLINE_MARKER_RE = re.compile(
    r"\[\[\s*##\s*[\w_]+\s*##\s*\]\]",
    re.IGNORECASE,
)


def strip_dspy_markers(text: str) -> str:
    """Removes residual DSPy ChatAdapter markers emitted inline without a newline."""
    if not text:
        return ""
    cleaned = _DSPY_LEADING_HEADER_RE.sub("", text)
    cleaned = _DSPY_COMPLETED_TAIL_RE.sub("", cleaned)
    cleaned = _DSPY_INLINE_MARKER_RE.sub("", cleaned)
    return cleaned.strip()


class ExtraerSolicitud(dspy.Signature):
    """Del oficio judicial recibido, copiar TEXTUALMENTE y sin modificar el párrafo completo donde se indica qué se le solicita informar o hacer a la entidad oficiada.
    No cortar: incluir todos los datos requeridos (personas físicas o jurídicas, números de DNI/CUIT/CUIL, números de cuenta, períodos temporales, montos, preguntas e ítems detallados), aunque la solicitud continúe o se complemente dentro de la cita de la resolución judicial o auto pertinente.
    Copiar tal como aparece en el texto del oficio, sin agregar resúmenes, explicaciones ni comentarios."""

    oficio: str = dspy.InputField(desc="Texto completo del oficio judicial")
    texto_solicitud: str = dspy.OutputField(
        desc="Párrafo completo y textual con la totalidad de los datos solicitados"
    )


class OptimizedSolicitudProgram(dspy.Module):
    """DSPy module matching the compiled JSON predictor structure."""

    def __init__(self) -> None:
        super().__init__()
        self.predictor = dspy.Predict(ExtraerSolicitud)

    def forward(self, oficio: str) -> dspy.Prediction:
        return self.predictor(oficio=oficio)


def load_optimized_program(json_path: Union[str, Path]) -> OptimizedSolicitudProgram:
    """Loads a compiled DSPy program state from a configurable JSON file."""
    model_path = Path(json_path)
    if not model_path.exists():
        raise FileNotFoundError(
            f"Optimized DSPy program JSON not found at: {model_path.resolve()}"
        )
    if not model_path.is_file():
        raise ValueError(
            f"Optimized DSPy program path must be a file: {model_path.resolve()}"
        )

    program = OptimizedSolicitudProgram()
    logger.info("Loading optimized DSPy program from: %s", model_path.resolve())
    program.load(str(model_path))
    return program
