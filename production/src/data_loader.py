"""Registros de entrada en memoria."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any

DOCUMENT_MODE = "documentos_completos"
DOCUMENT_MODE_ALIAS = "documentos"
FRAGMENT_MODE = "fragmentos"

@dataclass(slots=True)
class InputRecord:
    """Registro normalizado usado por el pipeline."""

    numero_archivo: str
    id: str
    nombre: str
    texto: str
    modo_entrada: str

    contador_interno: str | None = None
    palabra_clave: str | None = None
    categoria: str | None = None

    posicion_inicio: str | None = None
    posicion_fin: str | None = None
    inicio_fragmento: str | None = None
    fin_fragmento: str | None = None

    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convierte el registro a dict conservando metadata adicional."""

        base = {
            "numero_archivo": self.numero_archivo,
            "id": self.id,
            "nombre": self.nombre,
            "texto": self.texto,
            "modo_entrada": self.modo_entrada,

            "contador_interno": self.contador_interno,
            "palabra_clave": self.palabra_clave,
            "categoria": self.categoria,

            "posicion_inicio": self.posicion_inicio,
            "posicion_fin": self.posicion_fin,
            "inicio_fragmento": self.inicio_fragmento,
            "fin_fragmento": self.fin_fragmento,
        }

        base.update(self.metadata)

        return base
