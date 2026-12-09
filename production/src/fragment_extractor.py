"""Integracion del extractor de fragmentos para produccion."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..extraccion_fragmento_embargo_prod.extraccion_fragmento import (
    ExtraccionFragmento,
    ExtractorConfig,
)

from .config_loader import (
    load_fragmentos_config,
    get_named_config,
)


# ============================================================
# RUTAS
# ============================================================

PRODUCTION_ROOT = Path(__file__).resolve().parents[1]

EXTRACTOR_DIR = (
    PRODUCTION_ROOT / "extraccion_fragmento_embargo_prod"
)

CAMPOS_TEXTO = (
    "texto_ocr",
    "texto_limpio",
    "texto",
)


# ============================================================
# CONFIGURACION DEL EXTRACTOR
# ============================================================

def crear_extractor(tipo_documento: str) -> ExtraccionFragmento:
    """Crea un extractor segun el tipo de documento."""

    configuraciones = load_fragmentos_config()

    config = get_named_config(
        configuraciones,
        "fragmentos",
        tipo_documento,
    )

    # Separar archivos de configuracion y parametros.
    parametros = config.copy()

    palabras_clave = parametros.pop("palabras_clave")
    palabras_reduccion = parametros.pop("palabras_reduccion")
    palabras_contexto = parametros.pop("palabras_contexto")

    # Construir configuracion original del extractor.
    extractor_config = ExtractorConfig(**parametros)

    # Inicializar extractor.
    return ExtraccionFragmento.from_files(
        keywords_path=EXTRACTOR_DIR / palabras_clave,
        reduction_path=(
            EXTRACTOR_DIR / palabras_reduccion
            if palabras_reduccion
            else None
        ),
        context_keywords_path=(
            EXTRACTOR_DIR / palabras_contexto
            if palabras_contexto
            else None
        ),
        config=extractor_config,
    )


def crear_extractor_embargos() -> ExtraccionFragmento:
    """Inicializa el extractor para embargos."""

    return crear_extractor("embargos")


def crear_extractor_oficios() -> ExtraccionFragmento:
    """Inicializa el extractor para oficios."""

    return crear_extractor("oficios")


# ============================================================
# RECUPERACION DEL TEXTO
# ============================================================

def obtener_texto(
    documento: dict[str, Any],
    campo_texto: str | None = None,
) -> str:
    """Recupera el texto del documento individual."""

    if campo_texto and campo_texto in documento:
        return str(documento[campo_texto] or "")

    for campo in CAMPOS_TEXTO:
        if campo in documento:
            return str(documento[campo] or "")

    return ""


# ============================================================
# EXTRACCION INDIVIDUAL
# ============================================================

def extraer_fragmentos(
    documento: dict[str, Any],
    extractor: ExtraccionFragmento,
    campo_texto: str | None = None,
) -> dict[str, Any]:
    """Procesa un documento y devuelve el resultado en memoria."""

    texto = obtener_texto(documento, campo_texto)

    resultado = extractor.extraer(texto)

    salida = {
        "id": documento.get("id", ""),
        "nombre_archivo": documento.get(
            "nombre_archivo",
            documento.get("nombre", ""),
        ),
        "texto_completo": texto,
        "tiene_coincidencias": resultado.tiene_coincidencias,
        **resultado.to_dict(),
    }

    if "clasificacion" in documento:
        salida["clasificacion"] = documento["clasificacion"]

    return salida