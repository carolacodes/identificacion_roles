"""CLI para probar consolidacion_embargos_v2 sin reemplazar la V1."""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any

from .consolidacion_embargos_v2 import consolidar_documentos, resumir_consolidacion
from .exporter import export_consolidation

PROJECT_ROOT = Path(__file__).resolve().parents[1]
LOG_DIR = PROJECT_ROOT / "outputs" / "logs"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Consolida embargos con la arquitectura V2 identidad + exclusion."
    )
    parser.add_argument("--input", required=True)
    parser.add_argument("--name", default=None)
    return parser.parse_args()


def setup_logging() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s - %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(LOG_DIR / "consolidacion_embargos_v2.log", encoding="utf-8"),
        ],
    )


def _resolve_input_path(input_value: str) -> Path:
    path = Path(input_value)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path.resolve()


def load_predictions(input_path: str | Path) -> list[dict[str, Any]]:
    path = Path(input_path)
    if not path.exists():
        raise FileNotFoundError(f"No existe el archivo de entrada: {path}")
    if not path.is_file():
        raise ValueError(f"La ruta de entrada no es un archivo: {path}")

    try:
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except json.JSONDecodeError as exc:
        raise ValueError(f"El archivo no contiene JSON valido: {path}") from exc

    if not isinstance(data, list):
        raise ValueError("El JSON de entrada debe contener una lista de documentos.")

    for index, documento in enumerate(data):
        if not isinstance(documento, dict):
            raise ValueError(f"Documento invalido en indice {index}.")
        if "id" not in documento:
            raise ValueError(f"Documento en indice {index} no contiene campo 'id'.")
        if "resultados" not in documento or not isinstance(documento["resultados"], list):
            raise ValueError(f"Documento en indice {index} no contiene 'resultados' valido.")

    return data


def _derive_run_name(input_path: Path, explicit_name: str | None) -> str:
    if explicit_name:
        return explicit_name.strip()
    return input_path.parent.name.strip() or "consolidacion_embargos_v2"


def run_consolidacion(
    input_file: str | Path,
    run_name: str | None = None,
) -> dict[str, Path]:
    logger = logging.getLogger(__name__)
    input_path = _resolve_input_path(str(input_file))

    logger.info("Inicio consolidacion embargos V2")
    logger.info("Archivo de entrada: %s", input_path)

    documentos = load_predictions(input_path)
    resultados = consolidar_documentos(documentos)
    resumen = resumir_consolidacion(resultados)
    resolved_name = _derive_run_name(input_path, run_name)

    used_config: dict[str, Any] = {
        "input_file": str(input_path),
        "run_name": resolved_name,
        "consolidacion": {
            "version": "v2_identidad_exclusion",
            "regla_aceptacion": "nombre_valido + identificador_valido + sin_tercero_fuerte",
            "sin_identificador": "revision_manual",
            "usa_score": False,
            "usa_contexto_positivo_para_aceptar": False,
            "usa_repeticion_para_aceptar": False,
            "expande_nombre_gliner_2_o_mas_componentes": False,
        },
    }

    paths = export_consolidation(
        resultados=resultados,
        resumen=resumen,
        experiment_name=resolved_name,
        used_config=used_config,
    )

    logger.info(
        "Finalizado V2: documentos=%s resueltos=%s multiples=%s no_resueltos=%s "
        "personas=%s suficientes=%s insuficientes=%s revision=%s",
        resumen.get("total_documentos", 0),
        resumen.get("RESUELTO", 0),
        resumen.get("RESUELTO_MULTIPLE", 0),
        resumen.get("NO_RESUELTO", 0),
        resumen.get("total_personas_embargadas", 0),
        resumen.get("SUFICIENTES", 0),
        resumen.get("INSUFICIENTES", 0),
        resumen.get("documentos_requieren_revision", 0),
    )
    logger.info("Salida: %s", paths.get("consolidacion_dir"))
    return paths


def main() -> None:
    args = parse_args()
    setup_logging()
    run_consolidacion(args.input, args.name)


if __name__ == "__main__":
    main()
