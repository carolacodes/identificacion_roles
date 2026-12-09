#!/usr/bin/env python3
"""
Consolidación experimental nueva — arquitectura independiente de V17.8.

Principios:
- Trabaja exclusivamente con fragmentos enviados a GLiNER.
- Parte exclusivamente de los fragmentos y candidatos presentes en la entrada.
- La recuperación local solo completa campos faltantes/inválidos.
- Un nombre GLiNER con >=2 componentes no se expande.
- La aceptación NO depende de score, rol positivo ni frases positivas.
- Regla base: identidad válida + identificador válido + ausencia de tercero fuerte.
- DNI válido: 7 u 8 dígitos. CUIT/CUIL válido: 11 dígitos.
- El detector de terceros usa asociación local de roles/funciones con el candidato.
"""

from __future__ import annotations

import argparse
import json
import re
import unicodedata
from dataclasses import dataclass, asdict
from copy import deepcopy
from pathlib import Path
from typing import Any


VACIOS = {"", "none", "null", "nan", "n/a", "na", "no encontrado", "no_encontrado"}
CONECTORES_NOMBRE = {"de", "del", "la", "las", "los", "y", "da", "do", "dos", "das"}

SUFIJOS_JURIDICOS = re.compile(
    r"\b(?:S\.?\s*A\.?\s*S\.?|S\.?\s*R\.?\s*L\.?|S\.?\s*A\.?|S\.?\s*C\.?\s*S\.?|"
    r"S\.?\s*C\.?\s*A\.?|SOCIEDAD\s+ANONIMA|SOCIEDAD\s+DE\s+RESPONSABILIDAD\s+LIMITADA|"
    r"SOCIEDAD\s+POR\s+ACCIONES\s+SIMPLIFICADA)\b",
    re.I,
)

# Conceptos de terceros: vocabulario funcional estable, no frases de solicitud.
# Conceptos de terceros: vocabulario funcional estable, no frases de solicitud.
TERCERO_ROL = re.compile(
    r"\b(?:"
    # Profesionales / funcionarios
    r"abogad[oa]s?|letrad[oa]s?|apoderad[oa]s?|patrocinante(?:s)?|defensor(?:a|es|as)?|"
    r"jue(?:z|za|ces)|secretari[oa]s?|fiscal(?:es)?|perit[oa]s?|"

    # Autorizados / diligenciamiento
    r"autorizad[oa]s?|autoriza(?:do|da|dos|das|r|n|mos|ción|ciones)?|"
    r"facultad[oa]s?|diligenciante(?:s)?|diligenciador(?:a|es|as)?|"

    # Firma / suscripción del documento
    r"firmante(?:s)?|"
    r"firmad[oa]s?(?:\s+\w+){0,5}\s+por|"
    r"suscriptor(?:a|es|as)?|"
    r"suscrip(?:to|ta|tos|tas)(?:\s+\w+){0,5}\s+por|"
    r"suscri(?:to|ta|tos|tas)(?:\s+\w+){0,5}\s+por|"
    r"suscribiente(?:s)?|"
    r"signatari[oa]s?|"

    # Otros roles procesales
    r"denunciante(?:s)?|querellante(?:s)?"
    r")\b",
    re.I,
)

CREDENCIAL_PROFESIONAL = re.compile(
    r"\b(?:M\.?\s*P\.?\s*\d+|TOMO\.?\s*\d+|FOLIO\.?\s*\d+|CPACF|MATR[IÍ]CULA)\b",
    re.I,
)

PALABRAS_NO_NOMBRE = {
    "dni", "cuit", "cuil", "cvu", "cbu", "alias", "correo", "email", "domicilio",
    "calle", "fecha", "expediente", "juzgado", "oficio", "informacion", "datos",
    "abogado", "abogada", "letrado", "letrada", "secretario", "secretaria",
    "juez", "jueza", "fiscal", "perito", "perita", "autorizado", "autorizada",
}

ID_ETIQUETADO = re.compile(
    r"\b(?P<tipo>D\.?\s*N\.?\s*I\.?|C\.?\s*U\.?\s*I\.?\s*T\.?|C\.?\s*U\.?\s*I\.?\s*L\.?|CUIT\s*/\s*CUIL|CUIL\s*/\s*CUIT)"
    r"(?:\s*(?:ARGENTINO|ARGENTINA))?(?:\s*(?:N[°ºo.]|NRO\.?|N[ÚU]MERO|N[ÚU]MERO\s+DE\s+DOCUMENTO))?"
    r"\s*[:#-]?\s*(?P<valor>\d[\d.\-\s]{5,18}\d)",
    re.I,
)

# Campos estructurados genéricos.
CAMPO_NOMBRE = re.compile(r"\b(?:NOMBRE|NOMBRES)\s*:\s*([^\r\n;|]{1,90})", re.I)
CAMPO_APELLIDO = re.compile(r"\b(?:APELLIDO|APELLIDOS)\s*:\s*([^\r\n;|]{1,90})", re.I)
CAMPO_APELLIDO_NOMBRE = re.compile(
    r"\b(?:APELLIDO\s+Y\s+NOMBRE|APELLIDOS\s+Y\s+NOMBRES)\s*:\s*([^\r\n;|]{2,120})", re.I
)
CAMPO_DOCUMENTO = re.compile(
    r"\b(?:(DNI|CUIT|CUIL)\s*:\s*|"
    r"(?:N[ÚU]MERO\s+DE\s+DOCUMENTO|NRO\.?\s+DE\s+DOCUMENTO|DOCUMENTO)\s*:\s*)"
    r"([0-9.\-\s]{7,18})",
    re.I,
)

BOUNDARY = re.compile(r"[\n\r;:.]|\s[-–—]\s")


@dataclass
class Identidad:
    nombre: str | None
    dni: str | None
    cuit_cuil: str | None
    rol: str | None
    fragmento: str
    numero_fragmento: str | None
    origen_nombre: str = "gliner"
    origen_identificador: str = "gliner"
    tercero_fuerte: bool = False
    evidencia_tercero: str | None = None
    decision: str = "DESCARTAR"
    motivo_decision: str = ""
    nombre_confidence: float | None = None
    dni_confidence: float | None = None
    cuit_cuil_confidence: float | None = None
    rol_confidence: float | None = None


def texto(v: Any) -> str:
    if v is None:
        return ""
    s = str(v).strip()
    return "" if s.lower() in VACIOS else s


def sin_acentos(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def norm(s: Any) -> str:
    return re.sub(r"\s+", " ", sin_acentos(texto(s))).strip()


def digitos(v: Any) -> str:
    return re.sub(r"\D", "", texto(v))


def dni_valido(v: Any) -> bool:
    return len(digitos(v)) in {7, 8}


def cuit_valido(v: Any) -> bool:
    return len(digitos(v)) == 11


def componentes_nombre(nombre: Any) -> list[str]:
    toks = re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+", texto(nombre))
    return [t for t in toks if t.lower() not in CONECTORES_NOMBRE]


def es_juridica(nombre: Any) -> bool:
    return bool(SUFIJOS_JURIDICOS.search(norm(nombre)))


def nombre_valido(nombre: Any) -> bool:
    n = texto(nombre)
    if not n:
        return False
    comps = componentes_nombre(n)
    if es_juridica(n):
        return len(comps) >= 2
    return len(comps) >= 2 and all(len(x) >= 2 for x in comps[:2])


def limpiar_valor_campo(v: str) -> str:
    # Los formularios suelen separar campos con " - Etiqueta:".
    v = re.split(r"\s+-\s+(?=[A-Za-zÁÉÍÓÚÜÑáéíóúüñ /]+:)", v, maxsplit=1)[0]
    return v.strip(" \t-–—,;:")


def extraer_campos_estructurados(fragmento: str) -> dict[str, str]:
    out: dict[str, str] = {}
    m = CAMPO_APELLIDO_NOMBRE.search(fragmento)
    if m:
        out["nombre_completo"] = limpiar_valor_campo(m.group(1))

    mn = CAMPO_NOMBRE.search(fragmento)
    ma = CAMPO_APELLIDO.search(fragmento)
    if mn:
        out["nombre"] = limpiar_valor_campo(mn.group(1))
    if ma:
        out["apellido"] = limpiar_valor_campo(ma.group(1))

    # Preferimos IDs con tipo explícito.
    for m in ID_ETIQUETADO.finditer(fragmento):
        tipo = re.sub(r'[^A-Z]', '', norm(m.group("tipo")).upper())
        valor = limpiar_valor_campo(m.group("valor"))
        if tipo == "DNI" and dni_valido(valor):
            out.setdefault("dni", valor)
        elif ("CUIT" in tipo or "CUIL" in tipo) and cuit_valido(valor):
            out.setdefault("cuit_cuil", valor)

    # Formato: Tipo de Documento: CUIT - Número de documento: 202...
    mt = re.search(
        r"\bTipo\s+de\s+Documento\s*:\s*(DNI|CUIT|CUIL)"
        r".{0,80}?\bN[úu]mero\s+de\s+documento\s*:\s*([0-9.\-\s]{7,18})",
        fragmento, re.I | re.S
    )
    if mt:
        tipo, valor = mt.group(1).upper(), limpiar_valor_campo(mt.group(2))
        if tipo == "DNI" and dni_valido(valor):
            out.setdefault("dni", valor)
        elif tipo in {"CUIT", "CUIL"} and cuit_valido(valor):
            out.setdefault("cuit_cuil", valor)
    return out


def span_nombre(fragmento: str, nombre: str) -> tuple[int, int] | None:
    if not fragmento or not nombre:
        return None
    m = re.search(re.escape(nombre), fragmento, re.I)
    if m:
        return m.span()
    # Fallback tolerante a espacios/puntuación entre componentes.
    comps = componentes_nombre(nombre)
    if not comps:
        return None
    pat = r"[\s,]+".join(re.escape(x) for x in comps)
    m = re.search(pat, fragmento, re.I)
    return m.span() if m else None


def token_nominal(tok: str) -> bool:
    t = norm(tok).lower()
    return bool(re.fullmatch(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+", tok)) and t not in PALABRAS_NO_NOMBRE and len(t) >= 2


def recuperar_segundo_componente(nombre: str, fragmento: str) -> str | None:
    """Solo para nombres GLiNER de un componente. Recupera UN componente vecino y se detiene."""
    if len(componentes_nombre(nombre)) != 1:
        return None

    campos = extraer_campos_estructurados(fragmento)
    base = norm(nombre).lower()
    ncampo, acampo = campos.get("nombre"), campos.get("apellido")
    if ncampo and acampo:
        if base in norm(ncampo).lower().split() or base in norm(acampo).lower().split():
            candidato = f"{ncampo} {acampo}".strip()
            # Mínimo: devolver solo dos componentes útiles.
            comps = componentes_nombre(candidato)
            if len(comps) >= 2:
                return " ".join(comps[:2])

    sp = span_nombre(fragmento, nombre)
    if not sp:
        return None
    ini, fin = sp

    # No cruzar límites fuertes. Miramos solo una ventana nominal inmediata.
    izquierda = fragmento[max(0, ini - 55):ini]
    derecha = fragmento[fin:min(len(fragmento), fin + 55)]

    # "PÉREZ, JUAN..." o "Juan Pérez..."
    der = re.match(r"\s*,?\s*([A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{2,})", derecha)
    if der and token_nominal(der.group(1)):
        return f"{nombre} {der.group(1)}".strip()

    izq = re.search(r"([A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{2,})\s*,?\s*$", izquierda)
    if izq and token_nominal(izq.group(1)):
        return f"{izq.group(1)} {nombre}".strip()
    return None


def ids_locales(fragmento: str) -> list[tuple[str, str, int, int]]:
    encontrados: list[tuple[str, str, int, int]] = []
    for m in ID_ETIQUETADO.finditer(fragmento):
        tipo = re.sub(r'[^A-Z]', '', norm(m.group("tipo")).upper())
        valor = m.group("valor").strip()
        if tipo == "DNI" and dni_valido(valor):
            encontrados.append(("dni", valor, m.start(), m.end()))
        elif ("CUIT" in tipo or "CUIL" in tipo) and cuit_valido(valor):
            encontrados.append(("cuit_cuil", valor, m.start(), m.end()))
    return encontrados


def recuperar_identificador(nombre: str, fragmento: str) -> tuple[str, str] | None:
    """Asocia ID solo cuando la relación local es inequívoca."""
    campos = extraer_campos_estructurados(fragmento)
    if campos.get("dni") and not campos.get("cuit_cuil"):
        return "dni", campos["dni"]
    if campos.get("cuit_cuil") and not campos.get("dni"):
        return "cuit_cuil", campos["cuit_cuil"]

    sp = span_nombre(fragmento, nombre)
    if not sp:
        return None

    ids = ids_locales(fragmento)
    if not ids:
        return None

    # Dividir por personas nominales es difícil sin otro NER; usamos una regla
    # deliberadamente conservadora: ID debe estar en la misma cláusula corta y
    # no puede haber otro nombre GLiNER aquí porque esta función trabaja por candidato.
    candidatos = []
    for tipo, valor, a, b in ids:
        dist = min(abs(a - sp[1]), abs(sp[0] - b))
        entre = fragmento[min(sp[1], b):max(sp[0], a)] if a >= sp[1] else fragmento[b:sp[0]]
        if dist <= 45 and not BOUNDARY.search(entre):
            candidatos.append((dist, tipo, valor))
    candidatos.sort()

    # Si hay dos IDs igualmente plausibles, no adivinar.
    if len(candidatos) == 1:
        _, tipo, valor = candidatos[0]
        return tipo, valor
    if len(candidatos) > 1 and candidatos[0][0] + 10 < candidatos[1][0]:
        _, tipo, valor = candidatos[0]
        return tipo, valor
    return None


def recuperar_razon_social_desde_cuit(fragmento: str, cuit: str) -> str | None:
    """Fallback conservador para GLiNER sin nombre pero con CUIT.
    Solo toma una unidad nominal inmediatamente anterior al rótulo CUIT.
    """
    ids = list(ID_ETIQUETADO.finditer(fragmento))
    for m in ids:
        if digitos(m.group("valor")) != digitos(cuit):
            continue
        previo = fragmento[max(0, m.start() - 100):m.start()].rstrip(' \t([{,;:-')
        # Última unidad con sufijo societario; máximo 6 palabras.
        candidatos = re.findall(
            r"([A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9&.'-]+(?:\s+[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9&.'-]+){0,4}\s+"
            r"(?:S\.?\s*A\.?\s*S\.?|S\.?\s*R\.?\s*L\.?|S\.?\s*A\.?))\s*$",
            previo, re.I
        )
        if candidatos:
            cand = candidatos[-1].strip(" ,;:-")
            # Evitar verbos/frases procesales pegadas.
            if len(componentes_nombre(cand)) <= 6:
                return cand
    return None


def detectar_tercero(nombre: str, rol: str | None, fragmento: str) -> tuple[bool, str | None]:
    rol_n = norm(rol).lower()
    if rol_n and TERCERO_ROL.search(rol_n):
        return True, f"rol_gliner:{rol}"

    # Credencial incorporada por GLiNER dentro del propio span nominal.
    mc_nombre = CREDENCIAL_PROFESIONAL.search(nombre)
    if mc_nombre:
        return True, f"credencial_en_nombre:{mc_nombre.group(0)}"

    sp = span_nombre(fragmento, nombre)
    if not sp:
        return False, None
    ini, fin = sp

    # Asociación local anterior: "abogado Roberto Gómez", "se autoriza a Roberto Gómez".
    previo = fragmento[max(0, ini - 85):ini]

    # No dejamos que una puntuación fuerte propague el rol desde otra cláusula.
    # El ":" se conserva para detectar casos como:
    # "Firmado digitalmente por: Juan Pérez".
    previo_local = re.split(r"[\n\r;.]", previo)[-1]

    roles = list(TERCERO_ROL.finditer(previo_local))

    if roles:
        ultimo = roles[-1]

        # "Fiscal" puede formar parte del nombre de una institución y no
        # representar el rol de la persona candidata.
        # Ej.: "Unidad Fiscal ... respecto de Juan Pérez".
        if ultimo.group(0).lower() == "fiscal":
            contexto_hasta_fiscal = previo_local[:ultimo.end()]

            if re.search(
                r"\b(?:unidad\s+fiscal|ministerio\s+p[uú]blico\s+fiscal)\s*$",
                contexto_hasta_fiscal,
                re.I,
            ):
                ultimo = None

        if ultimo is not None:
            cola = previo_local[ultimo.end():]

            # El ancla debe gobernar localmente al nombre; no más de ~8 palabras.
            if len(re.findall(r"\w+", cola)) <= 8:
                return True, f"contexto_previo:{ultimo.group(0)}"

    # Credencial profesional inmediatamente posterior.
    despues = fragmento[fin:min(len(fragmento), fin + 55)]
    mc = CREDENCIAL_PROFESIONAL.search(despues)
    if mc and mc.start() <= 25:
        return True, f"credencial:{mc.group(0)}"

    # Enumeración autorizada: si en la misma cláusula anterior existe un ancla de
    # autorización, se propaga a nombres coordinados hasta el límite de cláusula.
    clausula_ini = max(fragmento.rfind(";", 0, ini), fragmento.rfind("\n", 0, ini), fragmento.rfind(".", 0, ini))
    segmento = fragmento[clausula_ini + 1:fin]
    ma = re.search(r"\b(?:autoriza\w*|autorizad[oa]s?|facultad[oa]s?|diligenc\w*)\b", segmento, re.I)
    if ma:
        return True, f"enumeracion_tercero:{ma.group(0)}"

    # "y/o quienes ellos autoricen" después de una lista es evidencia de que
    # los nombres inmediatamente precedentes forman la lista de autorizados.
    post = fragmento[fin:min(len(fragmento), fin + 140)]
    if re.search(r"\by\s*/?\s*o\s+quienes\s+ellos\s+autoric\w*", post, re.I):
        return True, "enumeracion_autorizados_cierre"

    return False, None


def resolver_candidato(candidate: dict[str, Any], fragmento: str, numero_fragmento: Any) -> Identidad:
    nombre = texto(candidate.get("nombre_persona") or candidate.get("nombre")) or None
    dni = texto(candidate.get("dni_persona") or candidate.get("dni")) or None
    cuit = texto(candidate.get("cuit_cuil_persona") or candidate.get("cuil_cuit")) or None
    rol = texto(candidate.get("rol_persona") or candidate.get("rol")) or None

    ident = Identidad(
        nombre=nombre, dni=dni, cuit_cuil=cuit, rol=rol, fragmento=fragmento,
        numero_fragmento=texto(numero_fragmento) or None,
        nombre_confidence=candidate.get("nombre_persona_confidence"),
        dni_confidence=candidate.get("dni_persona_confidence"),
        cuit_cuil_confidence=candidate.get("cuit_cuil_persona_confidence"),
        rol_confidence=candidate.get("rol_persona_confidence"),
    )

    # Fallback nominal SOLO si GLiNER dio exactamente un componente.
    if ident.nombre and len(componentes_nombre(ident.nombre)) == 1:
        rec = recuperar_segundo_componente(ident.nombre, fragmento)
        if rec and nombre_valido(rec):
            ident.nombre = rec
            ident.origen_nombre = "recuperacion_local"

    # Fallback de identificador SOLO si no hay DNI/CUIT/CUIL válido.
    if ident.nombre and not (dni_valido(ident.dni) or cuit_valido(ident.cuit_cuil)):
        rec_id = recuperar_identificador(ident.nombre, fragmento)
        if rec_id:
            tipo, valor = rec_id
            if tipo == "dni":
                ident.dni = valor
            else:
                ident.cuit_cuil = valor
            ident.origen_identificador = "recuperacion_local"

    if not nombre_valido(ident.nombre):
        ident.decision = "DESCARTAR"
        ident.motivo_decision = "nombre_incompleto_o_invalido"
        return ident

    if not (dni_valido(ident.dni) or cuit_valido(ident.cuit_cuil)):
        ident.decision = "DESCARTAR"
        ident.motivo_decision = "sin_dni_cuit_cuil_valido"
        return ident

    ident.tercero_fuerte, ident.evidencia_tercero = detectar_tercero(
        ident.nombre or "", ident.rol, fragmento
    )
    if ident.tercero_fuerte:
        ident.decision = "DESCARTAR"
        ident.motivo_decision = "tercero_fuerte"
        return ident

    ident.decision = "ACEPTAR"
    ident.motivo_decision = "identidad_valida_sin_tercero_fuerte"
    return ident


def clave_identidad(i: Identidad) -> tuple[str, str]:
    if cuit_valido(i.cuit_cuil):
        return ("CUIT_CUIL", digitos(i.cuit_cuil))
    if dni_valido(i.dni):
        return ("DNI", digitos(i.dni))
    return ("NOMBRE", norm(i.nombre).upper())

def clave_nombre_conflicto(nombre: Any) -> tuple[str, ...]:
    """
    Genera una representación estable del nombre exclusivamente para
    detectar conflictos de identidad.

    - ignora mayúsculas/minúsculas
    - ignora acentos
    - ignora el orden de los componentes

    Ejemplo:
        "VILLARREAL ROSANA GABRIELA"
        "ROSANA GABRIELA VILLARREAL"

    producen la misma clave.
    """
    componentes = componentes_nombre(nombre)

    return tuple(
        sorted(
            norm(componente).upper()
            for componente in componentes
            if norm(componente)
        )
    )


def detectar_conflictos_identidad(
    aceptados: list[Identidad],
) -> list[dict[str, Any]]:
    """
    Detecta contradicciones entre candidatos ya ACEPTADOS.

    Casos que requieren revisión manual:

    1. Mismo nombre + DNI distinto.
    2. Mismo DNI + nombre distinto.

    Esta función NO intenta resolver el conflicto:
    - no elimina candidatos
    - no fusiona candidatos
    - no elige el DNI más frecuente
    - no usa confidence
    - no modifica decisiones anteriores

    Solamente informa que el documento es ambiguo.
    """

    conflictos: list[dict[str, Any]] = []

    # ---------------------------------------------------------
    # 1. MISMO NOMBRE + DNI DISTINTO
    # ---------------------------------------------------------

    por_nombre: dict[tuple[str, ...], list[Identidad]] = {}

    for identidad in aceptados:
        if not identidad.nombre:
            continue

        clave_nombre = clave_nombre_conflicto(identidad.nombre)

        if clave_nombre:
            por_nombre.setdefault(clave_nombre, []).append(identidad)

    for _, identidades in por_nombre.items():

        dnis = {
            digitos(x.dni)
            for x in identidades
            if dni_valido(x.dni)
        }

        if len(dnis) > 1:
            conflictos.append({
                "tipo": "mismo_nombre_dni_distinto",
                "motivo": "conflicto_identificador",
                "nombres": sorted({
                    texto(x.nombre)
                    for x in identidades
                    if texto(x.nombre)
                }),
                "dnis": sorted(dnis),
                "fragmentos": sorted({
                    x.numero_fragmento
                    for x in identidades
                    if x.numero_fragmento
                }),
            })

    # ---------------------------------------------------------
    # 2. MISMO DNI + NOMBRE DISTINTO
    # ---------------------------------------------------------

    por_dni: dict[str, list[Identidad]] = {}

    for identidad in aceptados:
        if not dni_valido(identidad.dni):
            continue

        dni = digitos(identidad.dni)
        por_dni.setdefault(dni, []).append(identidad)

    for dni, identidades in por_dni.items():

        nombres_por_clave: dict[tuple[str, ...], set[str]] = {}

        for identidad in identidades:
            if not identidad.nombre:
                continue

            clave_nombre = clave_nombre_conflicto(identidad.nombre)

            if not clave_nombre:
                continue

            nombres_por_clave.setdefault(clave_nombre, set()).add(
                texto(identidad.nombre)
            )

        # Si el mismo DNI aparece asociado a más de una
        # identidad nominal distinta, no intentamos decidir.
        if len(nombres_por_clave) > 1:

            nombres = sorted({
                nombre
                for variantes in nombres_por_clave.values()
                for nombre in variantes
            })

            conflictos.append({
                "tipo": "mismo_dni_nombre_distinto",
                "motivo": "conflicto_identidad",
                "dni": dni,
                "nombres": nombres,
                "fragmentos": sorted({
                    x.numero_fragmento
                    for x in identidades
                    if x.numero_fragmento
                }),
            })

    return conflictos

def serializar_evidencia(identidad: Identidad, resultado: dict[str, Any], candidato: dict[str, Any]) -> dict[str, Any]:
    """Conserva la evidencia original sin intervenir en las decisiones."""
    return {
        "contador_interno": identidad.numero_fragmento,
        **{campo: resultado.get(campo) for campo in (
            "categoria", "palabra_clave", "texto_entrada_modelo",
            "contexto_embargado", "palabra_clave_contexto", "posicion_inicio",
            "posicion_fin", "inicio_fragmento", "fin_fragmento",
        )},
        "fragmento": identidad.fragmento,
        "tipo_entrada": resultado.get("tipo_entrada_modelo"),
        "nombre_original_gliner": candidato.get("nombre_persona") or candidato.get("nombre"),
        "dni_original_gliner": candidato.get("dni_persona") or candidato.get("dni"),
        "cuit_cuil_original_gliner": candidato.get("cuit_cuil_persona") or candidato.get("cuil_cuit"),
        "rol_original_gliner": candidato.get("rol_persona") or candidato.get("rol"),
        "nombre_detectado": identidad.nombre,
        "dni_detectado": identidad.dni,
        "cuit_cuil_detectado": identidad.cuit_cuil,
        "rol_detectado": identidad.rol,
        "nombre_confidence": identidad.nombre_confidence,
        "dni_confidence": identidad.dni_confidence,
        "cuit_cuil_confidence": identidad.cuit_cuil_confidence,
        "rol_confidence": identidad.rol_confidence,
        "origen_nombre": identidad.origen_nombre,
        "origen_identificador": identidad.origen_identificador,
        "tercero_fuerte": identidad.tercero_fuerte,
        "evidencia_tercero": identidad.evidencia_tercero,
        "decision": identidad.decision,
        "motivo_decision": identidad.motivo_decision,
        "candidato_original_gliner": deepcopy(candidato),
    }


def consolidar_documento(doc: dict[str, Any]) -> dict[str, Any]:
    evaluados: list[Identidad] = []
    incompletos: list[dict[str, Any]] = []
    evidencias_por_identidad: dict[int, dict[str, Any]] = {}

    for resultado in doc.get("resultados", []) or []:
        fragmento = texto(resultado.get("fragmento") or resultado.get("texto_entrada_modelo"))
        numero = resultado.get("contador_interno")
        for cand in resultado.get("candidates", []) or []:
            original = deepcopy(cand)
            identidad = resolver_candidato(cand, fragmento, numero)
            evaluados.append(identidad)
            evidencias_por_identidad[id(identidad)] = serializar_evidencia(identidad, resultado, original)

            # RECUPERACIÓN DE PERSONAS JURÍDICAS DESHABILITADA TEMPORALMENTE.
            # Se conserva la lógica para retomarla más adelante.
            
            # nom = texto(cand.get("nombre_persona") or cand.get("nombre"))
            # cuit = texto(cand.get("cuit_cuil_persona") or cand.get("cuil_cuit"))
            # if not nom and cuit_valido(cuit):
            #     razon = recuperar_razon_social_desde_cuit(fragmento, cuit)
            #     if razon and nombre_valido(razon):
            #         pseudo = dict(cand)
            #         pseudo["nombre_persona"] = razon
            #         r = resolver_candidato(pseudo, fragmento, numero)
            #         r.origen_nombre = "recuperacion_local"
            #         evaluados.append(r)
            #     else:
            #         incompletos.append({
            #             "fragmento": numero, "cuit_cuil": cuit,
            #             "motivo": "cuit_sin_razon_social_inequivoca"
            #         })

    aceptados = [x for x in evaluados if x.decision == "ACEPTAR"]

    # Validación documental:
    # ante identidades contradictorias no intentamos resolver automáticamente.
    # El documento queda marcado para revisión manual.
    conflictos_identidad = detectar_conflictos_identidad(aceptados)

    # Consolidación nueva: identificador exacto normalizado es la clave primaria.
    grupos: dict[tuple[str, str], list[Identidad]] = {}
    for x in aceptados:
        grupos.setdefault(clave_identidad(x), []).append(x)

    personas = []
    for clave, items in grupos.items():
        # Preservamos el nombre GLiNER más informativo; la decisión ya ocurrió.
        elegido = max(items, key=lambda z: (len(componentes_nombre(z.nombre)), len(texto(z.nombre))))
        personas.append({
            "nombre_persona": elegido.nombre,
            "dni_persona": digitos(elegido.dni) if dni_valido(elegido.dni) else None,
            "cuit_cuil_persona": digitos(elegido.cuit_cuil) if cuit_valido(elegido.cuit_cuil) else None,
            "rol_persona": elegido.rol,
            "origen_nombre": elegido.origen_nombre,
            "origen_identificador": elegido.origen_identificador,
            "identidad_completa": True,
            "tercero_fuerte": False,
            "decision": "ACEPTAR",
            "cantidad_evidencias": len(items),
            "fragmentos": sorted({x.numero_fragmento for x in items if x.numero_fragmento}),
            "cantidad_fragmentos_soporte": len({x.numero_fragmento for x in items if x.numero_fragmento}),
            "variantes_nombre": sorted({texto(x.nombre) for x in items if texto(x.nombre)}),
            "roles_detectados": sorted({texto(x.rol) for x in items if texto(x.rol)}),
            "decision_consolidacion": {
                "aceptado": True,
                "motivos": sorted({x.motivo_decision for x in items if x.motivo_decision}),
                "detalle": {
                    "paradigma": "identidad_mas_exclusion",
                    "tipo_identificador": clave[0],
                    "identificador_normalizado": clave[1],
                    "dni_normalizado": digitos(elegido.dni) if dni_valido(elegido.dni) else None,
                    "cuit_cuil_normalizado": digitos(elegido.cuit_cuil) if cuit_valido(elegido.cuit_cuil) else None,
                    "cantidad_evidencias": len(items),
                    "cantidad_fragmentos": len({x.numero_fragmento for x in items if x.numero_fragmento}),
                },
            },
            "evidencias": [evidencias_por_identidad[id(x)] for x in items],
        })

    estado = "NO_RESUELTO" if not personas else (
        "RESUELTO" if len(personas) == 1 else "RESUELTO_MULTIPLE"
    )

    suficiente = bool(personas) and not conflictos_identidad
    
    motivos = {conflicto["motivo"] for conflicto in conflictos_identidad}
    if estado == "NO_RESUELTO":
        motivos.add("no_resuelto")
    if not personas:
        motivos.add("sin_persona_objeto_oficio")
    motivos_insuficiencia = sorted(motivos)
    candidatos_descartados = [evidencias_por_identidad[id(x)] for x in evaluados if x.decision == "DESCARTAR"]
    requiere_revision = bool(conflictos_identidad)
    
    return {
        "id": doc.get("id"),
        "numero_archivo": doc.get("numero_archivo"),
        "nombre_documento": doc.get("nombre"),
        "texto_completo": doc.get("texto_completo", ""),
        "resultados_gliner": deepcopy(doc.get("resultados", []) or []),
        "tipo_consolidacion": "fragmentos_v18_nueva_independiente",
        "estado": estado,
        "suficiente": suficiente,

        "motivos_insuficiencia": motivos_insuficiencia,
        "conflictos_identidad": conflictos_identidad,

        "cantidad_personas_objeto_oficio": len(personas),
        "personas_objeto_oficio": personas,
        "cantidad_candidatos_evaluados": len(evaluados),
        "candidatos_evaluados": [{**asdict(x), "evidencia": evidencias_por_identidad[id(x)]} for x in evaluados],
        "cantidad_candidatos_descartados": len(candidatos_descartados),
        "candidatos_descartados": candidatos_descartados,
        "cantidad_conflictos_identidad": len(conflictos_identidad),
        "requiere_revision": requiere_revision,
        "revision_manual_motivos": sorted({c["motivo"] for c in conflictos_identidad}),
        "revision_manual_descripcion": "Se detectaron conflictos de identidad que requieren revision manual." if requiere_revision else "",
        "candidatos_incompletos": incompletos,
    }


def consolidar_documentos(
    documentos: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Consolida una lista de documentos usando exclusivamente el paradigma nuevo."""
    return [consolidar_documento(doc) for doc in documentos]


def resumir_consolidacion(
    resultados: list[dict[str, Any]],
) -> dict[str, int]:
    """Genera el resumen esperado por run_consolidacion_oficios_nuevas_version.py."""
    resumen = {
        "total_documentos": len(resultados),
        "RESUELTO": 0,
        "RESUELTO_MULTIPLE": 0,
        "NO_RESUELTO": 0,
        "total_personas_objeto_oficio": 0,
        "SUFICIENTES": 0,
        "INSUFICIENTES": 0,
    }

    for resultado in resultados:
        estado = resultado.get("estado")

        if estado in {"RESUELTO", "RESUELTO_MULTIPLE", "NO_RESUELTO"}:
            resumen[estado] += 1

        resumen["total_personas_objeto_oficio"] += int(
            resultado.get("cantidad_personas_objeto_oficio", 0) or 0
        )

        if resultado.get("suficiente") is True:
            resumen["SUFICIENTES"] += 1
        else:
            resumen["INSUFICIENTES"] += 1

    return resumen


# Alias opcional para poder seguir ejecutando este módulo directamente
# sin romper usos experimentales anteriores.
def ejecutar(datos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return consolidar_documentos(datos)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("entrada")
    ap.add_argument("-o", "--salida", default="consolidacion_v18_nueva.json")
    args = ap.parse_args()

    with open(args.entrada, "r", encoding="utf-8") as f:
        datos = json.load(f)
    salida = consolidar_documentos(datos)
    with open(args.salida, "w", encoding="utf-8") as f:
        json.dump(salida, f, ensure_ascii=False, indent=2)
    print(f"Documentos: {len(salida)}")
    print(f"Resueltos: {sum(x['estado'] != 'NO_RESUELTO' for x in salida)}")
    print(f"Suficientes: {sum(bool(x['suficiente']) for x in salida)}")
    print(f"Salida: {args.salida}")


if __name__ == "__main__":
    main()
