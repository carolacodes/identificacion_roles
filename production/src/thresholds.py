"""Configuracion de thresholds por campo."""
from __future__ import annotations
import copy
from typing import Any

def _apply_field_thresholds(
    schema_config: dict[str, Any],
    experiment: dict[str, Any],
) -> dict[str, Any]:
    """Aplica thresholds por campo definidos en el experimento.

    No modifica el schema original cargado desde YAML.

    Ejemplo:

        field_thresholds:
          nombre_embargado: 0.60
          dni_embargado: 0.50

    sobreescribe temporalmente:

        fields:
          nombre_embargado:
            threshold: ...
    """

    effective_schema = copy.deepcopy(
        schema_config
    )

    field_thresholds = experiment.get(
        "field_thresholds"
    )

    if not field_thresholds:
        return effective_schema

    if not isinstance(
        field_thresholds,
        dict,
    ):
        raise ValueError(
            "field_thresholds debe ser un objeto."
        )

    schema_type = effective_schema.get(
        "type"
    )

    if schema_type == "structured":

        fields = effective_schema.get(
            "fields"
        )

        if not isinstance(fields, dict):
            raise ValueError(
                "El schema structured no contiene fields."
            )

        unknown_fields = sorted(
            set(field_thresholds)
            - set(fields)
        )

        if unknown_fields:
            raise ValueError(
                "field_thresholds contiene campos "
                "que no existen en el schema: "
                + ", ".join(unknown_fields)
            )

        for field_name, threshold in (
            field_thresholds.items()
        ):

            if threshold is None:
                continue

            fields[field_name][
                "threshold"
            ] = float(threshold)

    elif schema_type == "entities":

        entities = effective_schema.get(
            "entities"
        )

        if not isinstance(
            entities,
            dict,
        ):
            raise ValueError(
                "El schema entities no contiene entities."
            )

        unknown_entities = sorted(
            set(field_thresholds)
            - set(entities)
        )

        if unknown_entities:
            raise ValueError(
                "field_thresholds contiene entidades "
                "que no existen en el schema: "
                + ", ".join(unknown_entities)
            )

        for entity_name, threshold in (
            field_thresholds.items()
        ):

            if threshold is None:
                continue

            entities[entity_name][
                "threshold"
            ] = float(threshold)

    else:

        raise ValueError(
            "Tipo de schema no soportado para "
            f"field_thresholds: {schema_type}"
        )

    return effective_schema
