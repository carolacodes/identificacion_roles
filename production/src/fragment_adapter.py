"""Adaptacion de fragmentos a registros de entrada de GLiNER."""

from __future__ import annotations

from typing import Any

from .data_loader import InputRecord, FRAGMENT_MODE


# ============================================================
# NORMALIZACION DE VALORES
# ============================================================

def _to_str(value: Any) -> str:
    """Convierte valores a texto, respetando valores vacios."""

    if value is None:
        return ""

    return str(value)


# ============================================================
# ADAPTACION DE FRAGMENTOS
# ============================================================

def adaptar_fragmentos(
    resultado_extraccion: dict[str, Any],
    numero_archivo: str = "1",
) -> list[InputRecord]:
    """Convierte fragmentos principales en registros para GLiNER."""

    registros: list[InputRecord] = []

    numero_archivo = _to_str(numero_archivo)

    id_documento = _to_str(
        resultado_extraccion.get("id")
    )

    nombre = _to_str(
        resultado_extraccion.get("nombre_archivo")
    )

    texto_completo = _to_str(
        resultado_extraccion.get("texto_completo")
    )

    contexto_embargado = _to_str(
        resultado_extraccion.get("contexto_embargado")
    )

    palabra_clave_contexto = _to_str(
        resultado_extraccion.get("palabras_clave_contexto")
    )

    fragmentos = resultado_extraccion.get(
        "fragmentos_principales",
        [],
    )

    for contador, fragmento in enumerate(
        fragmentos,
        start=1,
    ):

        # Mantener la estructura historica del CSV.
        fila = {
            "numero_archivo": numero_archivo,
            "id": id_documento,
            "nombre": nombre,
            "contador_interno": str(contador),

            "palabra_clave": _to_str(
                fragmento.get("palabra_clave")
            ),

            "cantidad_palabras_clave": _to_str(
                fragmento.get("cantidad_palabras_clave")
            ),

            "categoria": _to_str(
                fragmento.get("categoria")
            ),

            "fragmento": _to_str(
                fragmento.get("fragmento")
            ),

            "contexto_embargado": contexto_embargado,

            "palabra_clave_contexto": palabra_clave_contexto,

            "posicion_inicio": _to_str(
                fragmento.get("posicion_inicio")
            ),

            "posicion_fin": _to_str(
                fragmento.get("posicion_fin")
            ),

            "inicio_fragmento": _to_str(
                fragmento.get("inicio_fragmento")
            ),

            "fin_fragmento": _to_str(
                fragmento.get("fin_fragmento")
            ),

            "texto_completo": texto_completo,
        }

        # Conservar todos los campos historicos como metadata,
        # excepto el fragmento que se utiliza como texto de entrada.
        metadata = {
            clave: valor
            for clave, valor in fila.items()
            if clave != "fragmento"
        }

        registro = InputRecord(
            numero_archivo=fila["numero_archivo"],
            id=fila["id"],
            nombre=fila["nombre"],

            texto=fila["fragmento"],
            modo_entrada=FRAGMENT_MODE,

            contador_interno=fila["contador_interno"],
            palabra_clave=fila["palabra_clave"],
            categoria=fila["categoria"],

            posicion_inicio=fila["posicion_inicio"],
            posicion_fin=fila["posicion_fin"],
            inicio_fragmento=fila["inicio_fragmento"],
            fin_fragmento=fila["fin_fragmento"],

            metadata=metadata,
        )

        registros.append(registro)

    return registros