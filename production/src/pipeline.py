"""Pipeline integral de identificacion de roles para produccion."""

from __future__ import annotations

from typing import Any

from .fragment_extractor import (
    crear_extractor,
    extraer_fragmentos,
)

from .fragment_adapter import adaptar_fragmentos

from .gliner_pipeline import GlinerPipeline

from .consolidacion_embargos_v2 import (
    consolidar_documento as consolidar_embargo,
)

from .consolidacion_oficios_nuevas_version import (
    consolidar_documento as consolidar_oficio,
)


class PipelineIdentificacionRoles:
    """Procesamiento individual de documentos legales."""

    def __init__(self, tipo_documento: str):

        if tipo_documento not in ("embargos", "oficios"):
            raise ValueError(
                f"Tipo de documento no soportado: {tipo_documento}"
            )

        self.tipo_documento = tipo_documento

        # Inicializar extractor de fragmentos.
        self.extractor = crear_extractor(tipo_documento)

        # GLiNER se inicializa cuando sea necesario.
        self.gliner: GlinerPipeline | None = None

        # Seleccionar consolidacion correspondiente.
        if tipo_documento == "embargos":
            self.consolidar = consolidar_embargo
        else:
            self.consolidar = consolidar_oficio

    def procesar(
        self,
        documento: dict[str, Any],
        campo_texto: str | None = None,
        numero_archivo: str = "1",
    ) -> dict[str, Any]:
        """Procesa un documento completo y retorna sus resultados."""

        # ====================================================
        # 1. EXTRACCION DE FRAGMENTOS
        # ====================================================

        extraccion = extraer_fragmentos(
            documento,
            self.extractor,
            campo_texto,
        )

        # ====================================================
        # 2. ADAPTACION PARA GLINER
        # ====================================================

        registros = adaptar_fragmentos(
            extraccion,
            numero_archivo=numero_archivo,
        )

        # ====================================================
        # 3. INFERENCIA GLINER
        # ====================================================

        if registros:

            # Cargar el modelo solo cuando sea necesario.
            if self.gliner is None:
                self.gliner = GlinerPipeline(
                    self.tipo_documento
                )

            documentos_gliner = self.gliner.procesar(
                registros
            )

            if len(documentos_gliner) != 1:
                raise RuntimeError(
                    "Se esperaba exactamente un documento "
                    "como resultado de GLiNER."
                )

            resultado_gliner = documentos_gliner[0]

        else:

            # Documento sin fragmentos principales.
            # No se ejecuta GLiNER.
            resultado_gliner = {
                "id": str(extraccion.get("id") or ""),
                "numero_archivo": str(numero_archivo),
                "nombre": extraccion.get("nombre_archivo", ""),
                "texto_completo": extraccion.get(
                    "texto_completo", ""
                ),
                "resultados": [],
            }

        # ====================================================
        # 4. CONSOLIDACION
        # ====================================================

        consolidacion = self.consolidar(
            resultado_gliner
        )

        # ====================================================
        # 5. RESULTADO INTEGRAL EN MEMORIA
        # ====================================================

        return {
            "tipo_documento": self.tipo_documento,
            "extraccion_fragmentos": extraccion,
            "gliner": resultado_gliner,
            "consolidacion": consolidacion,
        }