"""Pipeline de inferencia GLiNER en memoria para produccion."""

from __future__ import annotations

from typing import Any

from .config_loader import (
    get_named_config,
    load_experiments_config,
    load_models_config,
    load_schemas_config,
)

from .data_loader import InputRecord
from .model_loader import load_model
from .schema_builder import build_schema
from .inference import run_inference
from .postprocess import postprocess_results
from .document_builder import build_document_rows
from .thresholds import _apply_field_thresholds


class GlinerPipeline:
    """Pipeline reutilizable de inferencia por tipo de documento."""

    def __init__(self, tipo_documento: str):

        self.tipo_documento = tipo_documento

        # ====================================================
        # CONFIGURACIONES
        # ====================================================

        self.experiment = get_named_config(
            load_experiments_config(),
            "experiments",
            tipo_documento,
        )

        model_key = self.experiment["model"]
        schema_key = self.experiment["schema"]

        self.model_config = get_named_config(
            load_models_config(),
            "models",
            model_key,
        )

        schema_config_original = get_named_config(
            load_schemas_config(),
            "schemas",
            schema_key,
        )

        # Aplicar thresholds especificos por campo.
        self.schema_config = _apply_field_thresholds(
            schema_config_original,
            self.experiment,
        )

        # ====================================================
        # MODELO Y SCHEMA
        # ====================================================

        self.loaded_model = load_model(
            self.model_config
        )

        self.schema = build_schema(
            schema_key,
            self.schema_config,
            self.loaded_model,
        )

    def procesar(
        self,
        registros: list[InputRecord],
    ) -> list[dict[str, Any]]:
        """Ejecuta inferencia y agrupa resultados por documento."""

        if not registros:
            return []

        # ====================================================
        # INFERENCIA
        # ====================================================

        predictions = run_inference(
            self.loaded_model,
            self.schema,
            registros,
            self.experiment,
            self.model_config,
        )

        # ====================================================
        # POSTPROCESAMIENTO
        # ====================================================

        postprocessed = postprocess_results(
            predictions
        )

        # ====================================================
        # AGRUPACION POR DOCUMENTO
        # ====================================================

        documentos = build_document_rows(
            postprocessed,
            text_column=self.experiment["text_column"],
        )

        return documentos