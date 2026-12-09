"""Agrupacion de resultados en memoria por documento."""
from __future__ import annotations
from dataclasses import asdict, is_dataclass
from typing import Any

def _to_dict(
    value: Any,
) -> dict[str, Any]:
    """
    Convierte distintos tipos de resultados internos
    del pipeline a diccionarios.

    Soporta:

    - dict
    - dataclasses
    - objetos con to_dict()
    - objetos con __dict__
    """

    # --------------------------------------------------------
    # Ya es dict
    # --------------------------------------------------------

    if isinstance(
        value,
        dict,
    ):
        return value

    # --------------------------------------------------------
    # Dataclass
    #
    # Ejemplo:
    # PostprocessedResult
    # --------------------------------------------------------

    if is_dataclass(
        value
    ):
        result = asdict(
            value
        )

        if isinstance(
            result,
            dict,
        ):
            return result

    # --------------------------------------------------------
    # Objetos con to_dict()
    # --------------------------------------------------------

    if hasattr(
        value,
        "to_dict",
    ):
        result = value.to_dict()

        if isinstance(
            result,
            dict,
        ):
            return result

    # --------------------------------------------------------
    # Objetos normales
    # --------------------------------------------------------

    if hasattr(
        value,
        "__dict__",
    ):
        return dict(
            vars(
                value
            )
        )

    raise TypeError(
        "No se puede convertir el resultado "
        f"a dict: {type(value)!r}"
    )

def _get_value(
    source: dict[str, Any],
    metadata: dict[str, Any],
    key: str,
    default: Any = "",
) -> Any:
    """Obtiene un valor primero desde el record y luego desde metadata."""

    value = source.get(key)

    if value not in (None, ""):
        return value

    value = metadata.get(key)

    if value not in (None, ""):
        return value

    return default

def _infer_text_column(
    source: dict[str, Any],
    metadata: dict[str, Any],
) -> str:
    """
    Intenta inferir qué columna fue enviada al modelo.

    Esto se usa solamente como fallback cuando
    build_document_rows() es llamado directamente
    sin recibir text_column.

    En las ejecuciones normales, export_results()
    recibe text_column desde experimentos.yaml y
    lo pasa explicitamente.
    """

    texto = str(
        source.get("texto")
        or source.get("text")
        or ""
    )

    # ========================================================
    # 1. Intentar detectar coincidencia exacta
    # ========================================================

    if texto:

        for column in (
            "fragmento",
            "contexto_embargado",
            "texto_completo",
        ):

            candidate = _get_value(
                source,
                metadata,
                column,
                "",
            )

            if (
                candidate
                and str(candidate) == texto
            ):
                return column

    # ========================================================
    # 2. Compatibilidad histórica
    #
    # Antes todos los registros con modo_entrada=fragmentos
    # utilizaban fragmento como entrada del modelo.
    #
    # Esto permite que tests y resultados antiguos sigan
    # funcionando aunque fragmento no estuviera duplicado
    # dentro de metadata.
    # ========================================================

    modo_entrada = str(
        source.get("modo_entrada")
        or metadata.get("modo_entrada")
        or ""
    )

    if modo_entrada == "fragmentos":
        return "fragmento"

    # ========================================================
    # 3. Documentos completos históricos
    # ========================================================

    if modo_entrada == "documentos_completos":
        return "texto_completo"

    # ========================================================
    # 4. No fue posible inferirlo
    # ========================================================

    return "texto"

def build_document_rows(
    rows: list[Any],
    text_column: str | None = None,
) -> list[
    dict[str, Any]
]:
    """Agrupa resultados de inferencia por documento.

    La función ya no asume que ``InputRecord.texto`` es siempre el
    fragmento. ``InputRecord.texto`` representa exactamente el texto
    enviado al modelo y puede provenir de ``fragmento``,
    ``contexto_embargado`` u otra columna configurada en
    ``experimentos.yaml``.

    Además conserva por separado:

    - ``texto_entrada_modelo``: texto realmente enviado a GLiNER;
    - ``tipo_entrada_modelo``: columna de origen de ese texto;
    - ``fragmento``: fragmento original, si existe;
    - ``contexto_embargado``: contexto ampliado, si existe;
    - ``texto_completo``: documento completo, si existe.

    Soporta tanto el formato actual ``PostprocessedResult`` como el
    formato legacy/plano usado por algunos tests y scripts antiguos.
    """

    grouped: dict[
        tuple[str, str],
        dict[str, Any],
    ] = {}

    for raw_row in rows:

        row = _to_dict(raw_row)

        prediction = (
            row.get("prediction", {})
            or {}
        )

        if not isinstance(prediction, dict):
            prediction = {}

        record = (
            prediction.get("record", {})
            or {}
        )

        if not isinstance(record, dict):
            record = {}

        legacy_metadata = (
            row.get("metadata", {})
            or {}
        )

        if not isinstance(legacy_metadata, dict):
            legacy_metadata = {}

        record_metadata = (
            record.get("metadata", {})
            or {}
        )

        if not isinstance(record_metadata, dict):
            record_metadata = {}

        tiene_record_real = bool(record)

        if tiene_record_real:
            source = record
            metadata = record_metadata
        else:
            source = row
            metadata = legacy_metadata

        document_id = str(
            _get_value(
                source,
                metadata,
                "id",
                "",
            )
        )

        numero_archivo = str(
            _get_value(
                source,
                metadata,
                "numero_archivo",
                "",
            )
        )

        key = (
            numero_archivo,
            document_id,
        )

        if key not in grouped:
            grouped[key] = {
                "id": document_id,
                "numero_archivo": numero_archivo,
                "nombre": _get_value(
                    source,
                    metadata,
                    "nombre",
                    "",
                ),
                "texto_completo": _get_value(
                    source,
                    metadata,
                    "texto_completo",
                    "",
                ),
                "resultados": [],
            }

        documento = grouped[key]

        # Recuperar texto_completo desde otra fila del mismo documento
        # si la primera no lo contenía.
        if not documento.get("texto_completo"):
            texto_completo = _get_value(
                source,
                metadata,
                "texto_completo",
                "",
            )

            if texto_completo:
                documento["texto_completo"] = texto_completo

        # ----------------------------------------------------
        # Texto realmente enviado al modelo
        # ----------------------------------------------------

        if tiene_record_real:
            texto_entrada_modelo = str(
                source.get("texto")
                or ""
            )
        else:
            texto_entrada_modelo = str(
                source.get("texto_entrada_modelo")
                or source.get("text")
                or source.get("fragmento")
                or ""
            )

        tipo_entrada_modelo = (
            str(text_column)
            if text_column
            else _infer_text_column(
                source,
                metadata,
            )
        )

        # ----------------------------------------------------
        # Mantener las fuentes originales separadas
        # ----------------------------------------------------

        fragmento = _get_value(
            source,
            metadata,
            "fragmento",
            "",
        )

        contexto_embargado = _get_value(
            source,
            metadata,
            "contexto_embargado",
            "",
        )

        # Compatibilidad con experimentos históricos donde fragmento era
        # la columna enviada al modelo y por eso no estaba en metadata.
        if (
            not fragmento
            and tipo_entrada_modelo == "fragmento"
        ):
            fragmento = texto_entrada_modelo

        # Misma idea para contexto_embargado cuando se usa como entrada y
        # no quedó duplicado en metadata.
        if (
            not contexto_embargado
            and tipo_entrada_modelo == "contexto_embargado"
        ):
            contexto_embargado = texto_entrada_modelo

        resultado = {
            "contador_interno": _get_value(
                source,
                metadata,
                "contador_interno",
                "",
            ),
            "palabra_clave": _get_value(
                source,
                metadata,
                "palabra_clave",
                "",
            ),
            "categoria": _get_value(
                source,
                metadata,
                "categoria",
                "",
            ),

            # Entrada real usada por GLiNER.
            "tipo_entrada_modelo":
                tipo_entrada_modelo,
            "texto_entrada_modelo":
                texto_entrada_modelo,

            # Fuentes originales conservadas de forma independiente.
            "fragmento": fragmento,
            "contexto_embargado": contexto_embargado,
            "palabra_clave_contexto": _get_value(
                source,
                metadata,
                "palabra_clave_contexto",
                "",
            ),

            "posicion_inicio": _get_value(
                source,
                metadata,
                "posicion_inicio",
                None,
            ),
            "posicion_fin": _get_value(
                source,
                metadata,
                "posicion_fin",
                None,
            ),
            "inicio_fragmento": _get_value(
                source,
                metadata,
                "inicio_fragmento",
                None,
            ),
            "fin_fragmento": _get_value(
                source,
                metadata,
                "fin_fragmento",
                None,
            ),
            "status": row.get("status") or "",
            "candidates": row.get("candidates", []) or [],
        }

        documento["resultados"].append(resultado)

    return list(grouped.values())
