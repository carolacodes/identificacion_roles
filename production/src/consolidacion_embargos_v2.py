#!/usr/bin/env python3
"""
Consolidación de embargos V2 — arquitectura simple/general.

Principios:
- Trabaja exclusivamente con candidatos y fragmentos producidos por GLiNER.
- No usa score, repetición, rol positivo ni contexto jurídico positivo para aceptar.
- Regla base de aceptación automática:
      identidad nominal válida + identificador válido + ausencia de tercero fuerte.
- Si el nombre es válido pero no hay identificador válido, el candidato pasa a
  REVISION_MANUAL (no se descarta silenciosamente).
- La recuperación local nunca crea una persona física desde cero:
  solo completa un nombre GLiNER de un componente o un identificador faltante.
- Un nombre GLiNER con 2 o más componentes no se expande.
- Los conflictos de identidad no se resuelven automáticamente: fuerzan revisión.
- Conserva el formato de salida histórico de embargos para compatibilidad con
  src.exporter.export_consolidation.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field, asdict
from typing import Any


# ============================================================
# ESTADOS / CONSTANTES
# ============================================================

ESTADO_RESUELTO = "RESUELTO"
ESTADO_RESUELTO_MULTIPLE = "RESUELTO_MULTIPLE"
ESTADO_NO_RESUELTO = "NO_RESUELTO"

DECISION_ACEPTAR = "ACEPTAR"
DECISION_REVISION = "REVISION_MANUAL"
DECISION_DESCARTAR = "DESCARTAR"
DECISION_APOYO = "APOYO_GRUPO_ACEPTADO"

VALORES_VACIOS = {
    "", "none", "null", "nan", "n/a", "na",
    "no encontrado", "no_encontrado",
}

CONECTORES_NOMBRE = {
    "de", "del", "la", "las", "los", "y",
    "da", "do", "dos", "das",
}

# Palabras que no deben convertirse en componentes nominales útiles.
PALABRAS_NO_NOMBRE = {
    "dni", "cuit", "cuil", "cvu", "cbu", "alias", "correo", "email",
    "domicilio", "calle", "fecha", "expediente", "juzgado", "oficio",
    "informacion", "información", "datos", "dato", "persona",
    "abogado", "abogada", "letrado", "letrada", "secretario", "secretaria",
    "juez", "jueza", "fiscal", "perito", "perita", "autorizado", "autorizada",
    "demandado", "demandada", "embargado", "embargada", "ejecutado", "ejecutada",
    "titular", "actor", "actora", "parte", "documento", "nro", "numero", "número",
}

# Tokens administrativos que pueden contaminar el span GLiNER. Solo se usan para
# elegir qué variante mostrar; no alteran la evidencia original.
TOKENS_ADMINISTRATIVOS = {
    "DNI", "CUIT", "CUIL", "CBU", "CVU", "NRO", "NUMERO", "DOCUMENTO",
}

SUFIJOS_JURIDICOS = re.compile(
    r"\b(?:"
    r"S\.?\s*A\.?\s*S\.?|S\.?\s*R\.?\s*L\.?|S\.?\s*A\.?|S\.?\s*C\.?\s*S\.?|"
    r"S\.?\s*C\.?\s*A\.?|SOCIEDAD\s+ANONIMA|SOCIEDAD\s+ANÓNIMA|"
    r"SOCIEDAD\s+DE\s+RESPONSABILIDAD\s+LIMITADA|"
    r"SOCIEDAD\s+POR\s+ACCIONES\s+SIMPLIFICADA"
    r")\b",
    re.I,
)

# Vocabulario funcional estable de terceros. La regla no depende de frases
# positivas de embargo; solo busca evidencia clara de que el candidato cumple
# otra función dentro del documento.
TERCERO_ROL = re.compile(
    r"\b(?:"
    r"abogad[oa]s?|letrad[oa]s?|apoderad[oa]s?|patrocinante(?:s)?|"
    r"defensor(?:a|es|as)?|jue(?:z|za|ces)|secretari[oa]s?|fiscal(?:es)?|"
    r"perit[oa]s?|procurador(?:a|es)?|mandatari[oa]s?|"
    r"autorizad[oa]s?|autoriza(?:do|da|dos|das|r|n|mos|ción|ciones)?|"
    r"facultad[oa]s?|diligenciante(?:s)?|diligenciador(?:a|es|as)?|"
    r"firmante(?:s)?|firmad[oa]s?(?:\s+\w+){0,5}\s+por|"
    r"suscriptor(?:a|es|as)?|suscrip(?:to|ta|tos|tas)(?:\s+\w+){0,5}\s+por|"
    r"suscri(?:to|ta|tos|tas)(?:\s+\w+){0,5}\s+por|"
    r"suscribiente(?:s)?|signatari[oa]s?|actuari[oa]s?|"
    r"auxiliar(?:es)?\s+letrad[oa]s?"
    r")\b",
    re.I,
)

CREDENCIAL_PROFESIONAL = re.compile(
    r"\b(?:M\.?\s*P\.?\s*\d+|TOMO\.?\s*\d+|FOLIO\.?\s*\d+|CPACF|MATR[IÍ]CULA)\b",
    re.I,
)

# Identificadores etiquetados. Las variantes mixtas se clasifican por estructura.
ID_ETIQUETADO = re.compile(
    r"\b(?P<tipo>"
    r"D\.?\s*N\.?\s*I\.?|"
    r"C\.?\s*U\.?\s*I\.?\s*T\.?|"
    r"C\.?\s*U\.?\s*I\.?\s*L\.?|"
    r"DNI\s*/\s*CUIT|CUIT\s*/\s*DNI|"
    r"DNI\s*/\s*CUIL|CUIL\s*/\s*DNI|"
    r"CUIT\s*/\s*CUIL|CUIL\s*/\s*CUIT"
    r")"
    r"(?:\s*(?:ARGENTINO|ARGENTINA))?"
    r"(?:\s*(?:N[°ºo.]|NRO\.?|N[ÚU]MERO|N[ÚU]MERO\s+DE\s+DOCUMENTO))?"
    r"\s*[:#-]?\s*[\(\[]?\s*(?P<valor>\d[\d.\-\s]{5,18}\d)",
    re.I,
)

# Campos estructurados genéricos, útiles para recuperación local conservadora.
CAMPO_NOMBRE = re.compile(r"\b(?:NOMBRE|NOMBRES)\s*:\s*([^\r\n;|]{1,90})", re.I)
CAMPO_APELLIDO = re.compile(r"\b(?:APELLIDO|APELLIDOS)\s*:\s*([^\r\n;|]{1,90})", re.I)
CAMPO_APELLIDO_NOMBRE = re.compile(
    r"\b(?:APELLIDO\s+Y\s+NOMBRE|APELLIDOS\s+Y\s+NOMBRES)\s*:\s*([^\r\n;|]{2,120})",
    re.I,
)

# Límites que impiden asociar un identificador con un nombre de otra cláusula.
BOUNDARY = re.compile(r"[\n\r;]")


# ============================================================
# DATACLASSES
# ============================================================

@dataclass
class Evidencia:
    numero_archivo: str
    id_documento: str
    contador_interno: str
    palabra_clave: str
    categoria: str
    fragmento: str

    nombre: str
    dni: str = ""
    cuit_cuil: str = ""
    rol: str = ""

    nombre_confidence: float | None = None
    dni_confidence: float | None = None
    cuit_cuil_confidence: float | None = None
    rol_confidence: float | None = None

    nombre_original_gliner: str = ""
    dni_original_gliner: str = ""
    cuit_cuil_original_gliner: str = ""

    origen_nombre: str = "gliner"
    origen_identificador: str = "gliner"
    metodos_recuperacion: list[str] = field(default_factory=list)

    tercero_fuerte: bool = False
    motivo_tercero: str = ""

    decision: str = DECISION_DESCARTAR
    motivo_decision: str = ""

    tipo_entrada: str = "fragmento"


@dataclass
class GrupoIdentidad:
    clave_tipo: str
    clave_valor: str
    evidencias: list[Evidencia] = field(default_factory=list)


# ============================================================
# NORMALIZACION
# ============================================================

def _texto_seguro(value: Any) -> str:
    if value is None:
        return ""
    s = str(value).strip()
    return "" if s.lower() in VALORES_VACIOS else s


def _sin_acentos(text: str) -> str:
    return "".join(
        char
        for char in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(char)
    )


def _normalizar_texto(value: Any) -> str:
    text = _texto_seguro(value)
    if not text:
        return ""
    text = _sin_acentos(text).upper()
    text = re.sub(r"[^A-Z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _normalizar_identificador(value: Any) -> str:
    return re.sub(r"\D", "", _texto_seguro(value))


def _dni_valido(value: Any) -> bool:
    return len(_normalizar_identificador(value)) in {7, 8}


def _cuit_cuil_valido(value: Any) -> bool:
    return len(_normalizar_identificador(value)) == 11

def _dni_incluido_en_cuit_cuil(
    dni: Any,
    cuit_cuil: Any,
) -> bool:
    """
    Comprueba si un DNI y un CUIT/CUIL corresponden
    estructuralmente a la misma persona.

    Ejemplo:
        DNI:  21.307.886
        CUIT: 20-21307886-1

    CUIT/CUIL:
        XX + DNI de 8 dígitos + dígito verificador

    Para DNI de 7 dígitos se completa con cero a la izquierda
    antes de comparar.
    """
    dni_norm = _normalizar_identificador(dni)
    cuit_norm = _normalizar_identificador(cuit_cuil)

    if len(dni_norm) not in {7, 8}:
        return False

    if len(cuit_norm) != 11:
        return False

    dni_8 = dni_norm.zfill(8)

    # CUIT/CUIL:
    # posiciones 0-1   -> prefijo
    # posiciones 2-9   -> DNI
    # posición 10      -> dígito verificador
    cuerpo_cuit = cuit_norm[2:10]

    return cuerpo_cuit == dni_8


def _claves_identificador_compatibles(
    clave_a: tuple[str, str] | None,
    clave_b: tuple[str, str] | None,
) -> bool:
    """
    Determina si dos identificadores pueden representar
    a la misma persona.

    - mismo DNI exacto -> compatibles
    - mismo CUIT/CUIL exacto -> compatibles
    - DNI contenido dentro de CUIT/CUIL -> compatibles
    """
    if clave_a is None or clave_b is None:
        return False

    if clave_a == clave_b:
        return True

    tipo_a, valor_a = clave_a
    tipo_b, valor_b = clave_b

    if (
        tipo_a == "DNI"
        and tipo_b == "CUIT_CUIL"
    ):
        return _dni_incluido_en_cuit_cuil(
            valor_a,
            valor_b,
        )

    if (
        tipo_a == "CUIT_CUIL"
        and tipo_b == "DNI"
    ):
        return _dni_incluido_en_cuit_cuil(
            valor_b,
            valor_a,
        )

    return False

def _componentes_nombre(nombre: Any) -> list[str]:
    tokens = re.findall(
        r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+",
        _texto_seguro(nombre),
    )
    return [
        token
        for token in tokens
        if token.lower() not in CONECTORES_NOMBRE
    ]


def _componentes_utiles_nombre(nombre: Any) -> list[str]:
    return [
        token
        for token in _componentes_nombre(nombre)
        if _normalizar_texto(token).lower() not in PALABRAS_NO_NOMBRE
    ]


# ============================================================
# VALIDACION DE NOMBRE
# ============================================================

def _es_persona_juridica(nombre: Any) -> bool:
    return bool(SUFIJOS_JURIDICOS.search(_texto_seguro(nombre)))


def _nombre_valido(nombre: Any) -> bool:
    text = _texto_seguro(nombre)
    if not text:
        return False

    normalizado = _normalizar_texto(text)
    if not normalizado:
        return False

    # Rechazos explícitos de términos/códigos no nominales.
    if normalizado.lower() in PALABRAS_NO_NOMBRE:
        return False

    if not re.search(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]", text):
        return False

    # Códigos alfanuméricos tipo s6fRMNN0z / 1mHrm5AP8 no son nombres.
    if re.fullmatch(r"(?=.*[A-Za-z])(?=.*\d)[A-Za-z0-9_-]+", text.strip()):
        return False

    componentes = _componentes_utiles_nombre(text)

    if _es_persona_juridica(text):
        return len(componentes) >= 1

    if len(componentes) < 2:
        return False

    # Los dos primeros componentes útiles deben tener estructura nominal mínima.
    return all(len(token) >= 2 for token in componentes[:2])


def _token_nominal(token: str) -> bool:
    t = _normalizar_texto(token).lower()
    return (
        bool(re.fullmatch(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+", token))
        and t not in PALABRAS_NO_NOMBRE
        and len(t) >= 2
    )


# ============================================================
# RECUPERACION LOCAL CONSERVADORA
# ============================================================

def _span_nombre(fragmento: str, nombre: str) -> tuple[int, int] | None:
    if not fragmento or not nombre:
        return None

    exacto = re.search(re.escape(nombre), fragmento, re.I)
    if exacto:
        return exacto.span()

    componentes = _componentes_nombre(nombre)
    if not componentes:
        return None

    # Fallback tolerante a coma/espacios entre componentes.
    patron = r"[\s,]+".join(re.escape(token) for token in componentes)
    match = re.search(patron, fragmento, re.I)
    return match.span() if match else None


def _limpiar_valor_campo(value: str) -> str:
    value = re.split(
        r"\s+-\s+(?=[A-Za-zÁÉÍÓÚÜÑáéíóúüñ /]+:)",
        value,
        maxsplit=1,
    )[0]
    return value.strip(" \t-–—,;:")


def _extraer_campos_estructurados(fragmento: str) -> dict[str, str]:
    salida: dict[str, str] = {}

    match = CAMPO_APELLIDO_NOMBRE.search(fragmento)
    if match:
        salida["nombre_completo"] = _limpiar_valor_campo(match.group(1))

    match_nombre = CAMPO_NOMBRE.search(fragmento)
    match_apellido = CAMPO_APELLIDO.search(fragmento)
    if match_nombre:
        salida["nombre"] = _limpiar_valor_campo(match_nombre.group(1))
    if match_apellido:
        salida["apellido"] = _limpiar_valor_campo(match_apellido.group(1))

    for match_id in ID_ETIQUETADO.finditer(fragmento):
        clasificacion = _clasificar_id_etiquetado(
            match_id.group("tipo"),
            match_id.group("valor"),
        )
        if clasificacion is None:
            continue
        tipo, valor = clasificacion
        salida.setdefault(tipo, valor)

    return salida


def _recuperar_segundo_componente(nombre: str, fragmento: str) -> str | None:
    """Solo se ejecuta si GLiNER devolvió exactamente un componente."""
    if len(_componentes_utiles_nombre(nombre)) != 1:
        return None

    campos = _extraer_campos_estructurados(fragmento)
    base = _normalizar_texto(nombre).lower()

    ncampo = campos.get("nombre")
    acampo = campos.get("apellido")
    completo = campos.get("nombre_completo")

    if completo:
        comps = _componentes_utiles_nombre(completo)
        if base in [_normalizar_texto(x).lower() for x in comps] and len(comps) >= 2:
            return " ".join(comps[:2])

    if ncampo and acampo:
        candidato = f"{ncampo} {acampo}".strip()
        comps = _componentes_utiles_nombre(candidato)
        if base in [_normalizar_texto(x).lower() for x in comps] and len(comps) >= 2:
            return " ".join(comps[:2])

    span = _span_nombre(fragmento, nombre)
    if not span:
        return None

    inicio, fin = span
    izquierda = fragmento[max(0, inicio - 55):inicio]
    derecha = fragmento[fin:min(len(fragmento), fin + 55)]

    # Un solo vecino inmediato; no expandimos cadenas arbitrarias.
    der = re.match(r"\s*,?\s*([A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{2,})", derecha)
    if der and _token_nominal(der.group(1)):
        return f"{nombre} {der.group(1)}".strip()

    izq = re.search(r"([A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{2,})\s*,?\s*$", izquierda)
    if izq and _token_nominal(izq.group(1)):
        return f"{izq.group(1)} {nombre}".strip()

    return None


def _clasificar_id_etiquetado(tipo_textual: str, valor: str) -> tuple[str, str] | None:
    """
    Valida coherencia etiqueta/estructura.

    DNI + 7/8 dígitos -> DNI
    CUIT/CUIL + 11 dígitos -> CUIT/CUIL
    etiqueta mixta DNI/CUIT o DNI/CUIL -> clasifica por longitud
    contradicción etiqueta/estructura -> None
    """
    etiqueta = re.sub(r"[^A-Z/]", "", _sin_acentos(tipo_textual).upper())
    dig = _normalizar_identificador(valor)

    es_mixta = (
        ("DNI" in etiqueta and "CUIT" in etiqueta)
        or ("DNI" in etiqueta and "CUIL" in etiqueta)
        or ("CUIT" in etiqueta and "CUIL" in etiqueta)
    )

    if es_mixta:
        if len(dig) in {7, 8} and "DNI" in etiqueta:
            return "dni", valor.strip()
        if len(dig) == 11:
            return "cuit_cuil", valor.strip()
        return None

    if etiqueta == "DNI":
        return ("dni", valor.strip()) if len(dig) in {7, 8} else None

    if "CUIT" in etiqueta or "CUIL" in etiqueta:
        return ("cuit_cuil", valor.strip()) if len(dig) == 11 else None

    return None


def _ids_locales(fragmento: str) -> list[tuple[str, str, int, int]]:
    encontrados: list[tuple[str, str, int, int]] = []
    for match in ID_ETIQUETADO.finditer(fragmento):
        clasificacion = _clasificar_id_etiquetado(
            match.group("tipo"),
            match.group("valor"),
        )
        if clasificacion is None:
            continue
        tipo, valor = clasificacion
        encontrados.append((tipo, valor, match.start(), match.end()))
    return encontrados

def _identificador_gliner_asociado_localmente(
    nombre: str,
    identificador: str,
    tipo_esperado: str,
    fragmento: str,
    distancia_max: int = 45,
) -> bool:
    """
    Comprueba que un identificador devuelto por GLiNER
    esté realmente asociado de forma local al nombre.

    No alcanza con que el DNI/CUIT/CUIL tenga una longitud válida:
    el mismo valor debe aparecer cerca del nombre dentro del texto.

    tipo_esperado:
        "dni"
        "cuit_cuil"
    """

    if not nombre or not identificador or not fragmento:
        return False

    identificador_norm = _normalizar_identificador(
        identificador
    )

    if not identificador_norm:
        return False

    # --------------------------------------------------------
    # Localizar TODAS las apariciones posibles del nombre.
    #
    # Esto evita depender solamente de la primera aparición
    # cuando el mismo nombre se repite en el contexto.
    # --------------------------------------------------------
    spans_nombre: list[tuple[int, int]] = []

    for match in re.finditer(
        re.escape(nombre),
        fragmento,
        re.I,
    ):
        spans_nombre.append(
            match.span()
        )

    # Fallback tolerante a espacios/comas.
    if not spans_nombre:
        componentes = _componentes_nombre(
            nombre
        )

        if componentes:
            patron = r"[\s,]+".join(
                re.escape(token)
                for token in componentes
            )

            for match in re.finditer(
                patron,
                fragmento,
                re.I,
            ):
                spans_nombre.append(
                    match.span()
                )

    if not spans_nombre:
        return False

    # --------------------------------------------------------
    # Recuperar IDs realmente escritos en el contexto.
    # _ids_locales() ya valida:
    #
    # DNI      -> 7/8 dígitos
    # CUIT/CUIL -> 11 dígitos
    #
    # y conserva sus posiciones.
    # --------------------------------------------------------
    ids = _ids_locales(
        fragmento
    )

    if not ids:
        return False

    # --------------------------------------------------------
    # Buscar EXACTAMENTE el identificador que GLiNER devolvió.
    # --------------------------------------------------------
    for tipo, valor, inicio_id, fin_id in ids:

        if tipo != tipo_esperado:
            continue

        if (
            _normalizar_identificador(valor)
            != identificador_norm
        ):
            continue

        # Probar contra todas las apariciones del nombre.
        for inicio_nombre, fin_nombre in spans_nombre:

            if inicio_id >= fin_nombre:

                distancia = (
                    inicio_id
                    - fin_nombre
                )

                entre = fragmento[
                    fin_nombre:inicio_id
                ]

            elif fin_id <= inicio_nombre:

                distancia = (
                    inicio_nombre
                    - fin_id
                )

                entre = fragmento[
                    fin_id:inicio_nombre
                ]

            else:
                distancia = 0
                entre = ""

            # Misma regla conservadora que ya usa
            # _recuperar_identificador().
            if (
                distancia <= distancia_max
                and not BOUNDARY.search(entre)
            ):
                return True

    return False

def _recuperar_identificador(nombre: str, fragmento: str) -> tuple[str, str] | None:
    """Recupera un ID solo si la asociación local con el nombre es inequívoca."""
    span = _span_nombre(fragmento, nombre)
    if not span:
        return None

    ids = _ids_locales(fragmento)
    if not ids:
        return None

    candidatos: list[tuple[int, str, str]] = []
    inicio_nombre, fin_nombre = span

    for tipo, valor, inicio_id, fin_id in ids:
        if inicio_id >= fin_nombre:
            distancia = inicio_id - fin_nombre
            entre = fragmento[fin_nombre:inicio_id]
        elif fin_id <= inicio_nombre:
            distancia = inicio_nombre - fin_id
            entre = fragmento[fin_id:inicio_nombre]
        else:
            distancia = 0
            entre = ""

        if distancia <= 45 and not BOUNDARY.search(entre):
            candidatos.append((distancia, tipo, valor))

    candidatos.sort(key=lambda x: x[0])

    if len(candidatos) == 1:
        _, tipo, valor = candidatos[0]
        return tipo, valor

    if len(candidatos) > 1 and candidatos[0][0] + 10 < candidatos[1][0]:
        _, tipo, valor = candidatos[0]
        return tipo, valor

    return None


# ============================================================
# TERCEROS
# ============================================================

def _detectar_tercero(
    nombre: str,
    rol: str,
    fragmento: str,
) -> tuple[bool, str]:
    """
    Detecta funciones de tercero solo cuando están
    localmente asociadas al candidato.

    La detección de firma se trata como exclusión fuerte:
    firmantes, certificados digitales y personas que
    aparecen en bloques de firma no son embargados.
    """

    # --------------------------------------------------------
    # 1. Rol explícito devuelto por GLiNER
    # --------------------------------------------------------
    rol_norm = _normalizar_texto(rol)

    if rol_norm and TERCERO_ROL.search(rol_norm):
        return True, f"rol_gliner:{rol}"

    # --------------------------------------------------------
    # 2. Credencial profesional incluida en el nombre
    # --------------------------------------------------------
    credencial_nombre = CREDENCIAL_PROFESIONAL.search(nombre)

    if credencial_nombre:
        return (
            True,
            f"credencial_en_nombre:{credencial_nombre.group(0)}",
        )

    # --------------------------------------------------------
    # 3. Localizar el nombre dentro del fragmento
    # --------------------------------------------------------
    span = _span_nombre(fragmento, nombre)

    if not span:
        return False, ""

    inicio, fin = span

    # ========================================================
    # 4. FIRMA / CERTIFICADO DIGITAL
    # ========================================================
    #
    # Casos reales:
    #
    # Datos del Firmante
    # Firmado por... : CUEVAS Eduardo Alberto
    #
    # Actuación firmada en fecha...
    # Certificado digital:
    # CN=GUTIÉRREZ Maria Valeria
    #
    # La asociación debe ser LOCAL al nombre.
    # ========================================================

    previo_firma = fragmento[
        max(0, inicio - 260):inicio
    ]

    previo_firma_norm = _normalizar_texto(
        previo_firma
    )

    # "Datos del Firmante"
    if re.search(
        r"\bDATOS\s+DEL\s+FIRMANTE\b",
        previo_firma_norm,
    ):
        return True, "firma:datos_del_firmante"

    # "Firmado por"
    # "Firmado digitalmente por"
    # "Firmada por"
    if re.search(
        r"\bFIRMAD[OA]\s+"
        r"(?:DIGITALMENTE\s+)?"
        r"POR\b",
        previo_firma_norm,
    ):
        return True, "firma:firmado_por"

    # Variante inglesa frecuente de firmas digitales.
    if re.search(
        r"\bDIGITALLY\s+SIGNED\s+BY\b",
        previo_firma_norm,
    ):
        return True, "firma:digitally_signed_by"

    # --------------------------------------------------------
    # Certificados digitales.
    #
    # Exigimos que "CERTIFICADO DIGITAL" y "CN"
    # aparezcan próximos al inicio del nombre.
    # --------------------------------------------------------
    previo_corto = fragmento[
        max(0, inicio - 160):inicio
    ]

    previo_corto_norm = _normalizar_texto(
        previo_corto
    )

    if re.search(
        r"\bCERTIFICADO\s+DIGITAL\s+CN\s*$",
        previo_corto_norm,
    ):
        return True, "firma:certificado_digital_cn"

    # Variante:
    #
    # Actuación firmada...
    # Certificado digital:
    # CN=NOMBRE
    if (
        re.search(
            r"\bACTUACION\s+FIRMADA\b",
            previo_firma_norm,
        )
        and re.search(
            r"\bCERTIFICADO\s+DIGITAL\b",
            previo_firma_norm,
        )
    ):
        return True, "firma:actuacion_firmada_certificado"

    # ========================================================
    # 5. LISTAS DE AUTORIZADOS / FACULTADOS
    # ========================================================

    previo_amplio = fragmento[
        max(0, inicio - 550):inicio
    ]

    ancla_lista = re.search(
        r"\b(?:se\s+encuentran?\s+)?"
        r"(?:autorizad[oa]s?|facultad[oa]s?)"
        r"(?:\s+para|\s+al)?"
        r"\s+(?:el\s+)?diligenc\w*\b|"
        r"\bse\s+autoriza\s+a\b|"
        r"\bautor[ií]zase\s+a\b",
        previo_amplio,
        re.I,
    )

    if ancla_lista:
        return (
            True,
            f"lista_terceros:{ancla_lista.group(0)}",
        )

    # ========================================================
    # 6. ROL FUNCIONAL INMEDIATAMENTE ANTERIOR
    # ========================================================

    previo = fragmento[
        max(0, inicio - 100):inicio
    ]

    previo_local = re.split(
        r"[\n\r;.]",
        previo,
    )[-1]

    roles = list(
        TERCERO_ROL.finditer(previo_local)
    )

    if roles:
        ultimo = roles[-1]
        cola = previo_local[ultimo.end():]

        if len(re.findall(r"\w+", cola)) <= 8:
            return (
                True,
                f"contexto_previo:{ultimo.group(0)}",
            )

    # ========================================================
    # 7. CREDENCIAL PROFESIONAL POSTERIOR
    # ========================================================

    despues = fragmento[
        fin:min(len(fragmento), fin + 60)
    ]

    credencial = CREDENCIAL_PROFESIONAL.search(
        despues
    )

    if (
        credencial
        and credencial.start() <= 25
    ):
        return (
            True,
            f"credencial:{credencial.group(0)}",
        )

    # ========================================================
    # 8. ENUMERACIÓN DE TERCEROS EN LA MISMA CLÁUSULA
    # ========================================================

    clausula_inicio = max(
        fragmento.rfind(";", 0, inicio),
        fragmento.rfind("\n", 0, inicio),
        fragmento.rfind(".", 0, inicio),
    )

    segmento = fragmento[
        clausula_inicio + 1:fin
    ]

    autorizacion = re.search(
        r"\b(?:"
        r"autoriza\w*|"
        r"autorizad[oa]s?|"
        r"facultad[oa]s?|"
        r"diligenc\w*"
        r")\b",
        segmento,
        re.I,
    )

    if autorizacion:
        return (
            True,
            f"enumeracion_tercero:"
            f"{autorizacion.group(0)}",
        )

    # ========================================================
    # 9. CIERRE DE LISTA DE AUTORIZADOS
    # ========================================================

    posterior = fragmento[
        fin:min(len(fragmento), fin + 150)
    ]

    if re.search(
        r"\by\s*/?\s*o\s+quienes\s+ellos\s+autoric\w*",
        posterior,
        re.I,
    ):
        return (
            True,
            "enumeracion_autorizados_cierre",
        )

    return False, ""


# ============================================================
# RESOLUCION DE CANDIDATO
# ============================================================

def _candidate_value(candidate: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = candidate.get(key)
        if value not in (None, ""):
            return value
    return None


def _resolver_candidato(
    documento: dict[str, Any],
    resultado: dict[str, Any],
    candidate: dict[str, Any],
) -> Evidencia:
    fragmento = _texto_seguro(
        resultado.get("fragmento")
        or resultado.get("texto_entrada_modelo")
    )

    nombre_original = _texto_seguro(_candidate_value(
        candidate,
        "nombre_embargado",
        "nombre_persona",
        "nombre",
    ))
    dni_original = _texto_seguro(_candidate_value(
        candidate,
        "dni_embargado",
        "dni_persona",
        "dni",
    ))
    cuit_original = _texto_seguro(_candidate_value(
        candidate,
        "cuit_cuil_embargado",
        "cuit_cuil_persona",
        "cuil_cuit",
    ))
    rol = _texto_seguro(_candidate_value(
        candidate,
        "rol_embargado",
        "rol_persona",
        "rol",
    ))

    evidencia = Evidencia(
        numero_archivo=_texto_seguro(documento.get("numero_archivo")),
        id_documento=_texto_seguro(documento.get("id")),
        contador_interno=_texto_seguro(resultado.get("contador_interno")),
        palabra_clave=_texto_seguro(resultado.get("palabra_clave")),
        categoria=_texto_seguro(resultado.get("categoria")),
        fragmento=fragmento,
        nombre=nombre_original,
        dni=dni_original,
        cuit_cuil=cuit_original,
        rol=rol,
        nombre_confidence=_candidate_value(
            candidate,
            "nombre_embargado_confidence",
            "nombre_persona_confidence",
            "nombre_confidence",
        ),
        dni_confidence=_candidate_value(
            candidate,
            "dni_embargado_confidence",
            "dni_persona_confidence",
            "dni_confidence",
        ),
        cuit_cuil_confidence=_candidate_value(
            candidate,
            "cuit_cuil_embargado_confidence",
            "cuit_cuil_persona_confidence",
            "cuil_cuit_confidence",
        ),
        rol_confidence=_candidate_value(
            candidate,
            "rol_embargado_confidence",
            "rol_persona_confidence",
            "rol_confidence",
        ),
        nombre_original_gliner=nombre_original,
        dni_original_gliner=dni_original,
        cuit_cuil_original_gliner=cuit_original,
    )

    # --------------------------------------------------------
    # 1. Recuperación nominal SOLO con un componente GLiNER.
    # --------------------------------------------------------
    if evidencia.nombre and len(_componentes_utiles_nombre(evidencia.nombre)) == 1:
        recuperado = _recuperar_segundo_componente(evidencia.nombre, fragmento)
        if recuperado and _nombre_valido(recuperado):
            evidencia.nombre = recuperado
            evidencia.origen_nombre = "recuperacion_local"
            evidencia.metodos_recuperacion.append("segundo_componente_local")

    # --------------------------------------------------------
    # 2. Validar nombre.
    # --------------------------------------------------------
    if not _nombre_valido(evidencia.nombre):
        evidencia.decision = DECISION_DESCARTAR
        evidencia.motivo_decision = "nombre_incompleto_o_invalido"
        return evidencia

    # --------------------------------------------------------
    # 3. Validar IDs GLiNER:
    #
    #    No alcanza con que tengan estructura válida.
    #    También deben estar localmente asociados al nombre.
    #
    #    Si GLiNER capturó un ID válido pero perteneciente a
    #    otra persona/entidad del contexto, se elimina antes
    #    de entrar a la consolidación.
    # --------------------------------------------------------

    dni_actual_valido = _dni_valido(
        evidencia.dni
    )

    cuit_actual_valido = _cuit_cuil_valido(
        evidencia.cuit_cuil
    )


    # ========================================================
    # DNI GLiNER
    # ========================================================

    if dni_actual_valido:

        dni_local = _identificador_gliner_asociado_localmente(
            nombre=evidencia.nombre,
            identificador=evidencia.dni,
            tipo_esperado="dni",
            fragmento=fragmento,
        )

        if not dni_local:

            # El original queda preservado en:
            # evidencia.dni_original_gliner
            evidencia.dni = ""

            evidencia.metodos_recuperacion.append(
                "dni_gliner_descartado_no_local"
            )

            dni_actual_valido = False


    # ========================================================
    # CUIT/CUIL GLiNER
    # ========================================================

    if cuit_actual_valido:

        cuit_local = _identificador_gliner_asociado_localmente(
            nombre=evidencia.nombre,
            identificador=evidencia.cuit_cuil,
            tipo_esperado="cuit_cuil",
            fragmento=fragmento,
        )

        if not cuit_local:

            # El original queda preservado en:
            # evidencia.cuit_cuil_original_gliner
            evidencia.cuit_cuil = ""

            evidencia.metodos_recuperacion.append(
                "cuit_cuil_gliner_descartado_no_local"
            )

            cuit_actual_valido = False

    # --------------------------------------------------------
    # 4. Recuperación local del ID solo si falta ID válido.
    # --------------------------------------------------------
    if not (dni_actual_valido or cuit_actual_valido):
        recuperado_id = _recuperar_identificador(evidencia.nombre, fragmento)
        if recuperado_id:
            tipo, valor = recuperado_id
            if tipo == "dni":
                evidencia.dni = valor
            else:
                evidencia.cuit_cuil = valor
            evidencia.origen_identificador = "recuperacion_local"
            evidencia.metodos_recuperacion.append("identificador_local_adyacente")

    # --------------------------------------------------------
    # 5. Detectar tercero ANTES de decidir revisión por falta de ID.
    #    Un abogado sin DNI sigue siendo tercero, no revisión.
    # --------------------------------------------------------
    evidencia.tercero_fuerte, evidencia.motivo_tercero = _detectar_tercero(
        evidencia.nombre,
        evidencia.rol,
        fragmento,
    )
    if evidencia.tercero_fuerte:
        evidencia.decision = DECISION_DESCARTAR
        evidencia.motivo_decision = "tercero_fuerte"
        return evidencia

    # --------------------------------------------------------
    # 6. Sin ID válido -> revisión manual.
    # --------------------------------------------------------
    if not (_dni_valido(evidencia.dni) or _cuit_cuil_valido(evidencia.cuit_cuil)):
        evidencia.decision = DECISION_REVISION
        evidencia.motivo_decision = "persona_sin_identificador_valido"
        return evidencia

    # --------------------------------------------------------
    # 7. Identidad completa y sin tercero -> aceptar.
    # --------------------------------------------------------
    evidencia.decision = DECISION_ACEPTAR
    evidencia.motivo_decision = "identidad_valida_con_identificador_sin_tercero_fuerte"
    return evidencia


# ============================================================
# IDENTIDAD / COMPATIBILIDAD DE NOMBRES
# ============================================================

def _clave_nombre(nombre: Any) -> tuple[str, ...]:
    return tuple(sorted(
        _normalizar_texto(token)
        for token in _componentes_utiles_nombre(nombre)
        if _normalizar_texto(token)
    ))


def _nombres_compatibles(nombre_a: str, nombre_b: str) -> bool:
    """
    Compatibilidad conservadora para el MISMO identificador.
    - mismo conjunto de componentes -> compatible
    - uno es subconjunto del otro con al menos 2 componentes -> compatible
    No se usa para aceptar; solo evita falsos conflictos entre variantes nominales.
    """
    a = set(_clave_nombre(nombre_a))
    b = set(_clave_nombre(nombre_b))

    if not a or not b:
        return False
    if a == b:
        return True
    if len(a) >= 2 and a.issubset(b):
        return True
    if len(b) >= 2 and b.issubset(a):
        return True
    return False


def _clave_identidad(evidencia: Evidencia) -> tuple[str, str] | None:
    if _cuit_cuil_valido(evidencia.cuit_cuil):
        return "CUIT_CUIL", _normalizar_identificador(evidencia.cuit_cuil)
    if _dni_valido(evidencia.dni):
        return "DNI", _normalizar_identificador(evidencia.dni)
    return None


# ============================================================
# CONFLICTOS
# ============================================================

def _detectar_conflictos(
    aceptados: list[Evidencia],
) -> list[dict[str, Any]]:
    """
    Detecta contradicciones reales entre identidades.

    IMPORTANTE:
    DNI y CUIT/CUIL de la misma persona NO constituyen
    conflicto si el DNI coincide con el cuerpo central
    del CUIT/CUIL.

    Ejemplo válido:
        DNI  21.307.886
        CUIT 20-21307886-1
    """

    conflictos: list[dict[str, Any]] = []

    # ========================================================
    # 1. MISMO NOMBRE + IDENTIFICADORES INCOMPATIBLES
    # ========================================================

    por_nombre: dict[
        tuple[str, ...],
        list[Evidencia],
    ] = {}

    for evidencia in aceptados:
        clave = _clave_nombre(evidencia.nombre)

        if clave:
            por_nombre.setdefault(
                clave,
                [],
            ).append(evidencia)

    for _, items in por_nombre.items():

        ids: list[tuple[str, str]] = []

        for item in items:
            clave_id = _clave_identidad(item)

            if (
                clave_id is not None
                and clave_id not in ids
            ):
                ids.append(clave_id)

        hay_incompatibilidad = False

        for i, id_a in enumerate(ids):
            for id_b in ids[i + 1:]:

                if not _claves_identificador_compatibles(
                    id_a,
                    id_b,
                ):
                    hay_incompatibilidad = True
                    break

            if hay_incompatibilidad:
                break

        if hay_incompatibilidad:
            conflictos.append({
                "tipo":
                    "mismo_nombre_identificador_distinto",

                "motivo":
                    "conflicto_identificador",

                "nombres": sorted({
                    item.nombre
                    for item in items
                }),

                "identificadores": sorted(
                    f"{tipo}:{valor}"
                    for tipo, valor in ids
                ),

                "fragmentos": sorted({
                    item.contador_interno
                    for item in items
                    if item.contador_interno
                }),
            })

    # ========================================================
    # 2. MISMO IDENTIFICADOR EXACTO + NOMBRES INCOMPATIBLES
    # ========================================================

    por_id: dict[
        tuple[str, str],
        list[Evidencia],
    ] = {}

    for evidencia in aceptados:

        clave = _clave_identidad(evidencia)

        if clave is not None:
            por_id.setdefault(
                clave,
                [],
            ).append(evidencia)

    for (tipo, valor), items in por_id.items():

        nombres: list[str] = []

        for item in items:
            if (
                item.nombre
                and item.nombre not in nombres
            ):
                nombres.append(item.nombre)

        incompatibles = False

        for i, nombre_a in enumerate(nombres):
            for nombre_b in nombres[i + 1:]:

                if not _nombres_compatibles(
                    nombre_a,
                    nombre_b,
                ):
                    incompatibles = True
                    break

            if incompatibles:
                break

        if incompatibles:
            conflictos.append({
                "tipo":
                    "mismo_identificador_nombre_distinto",

                "motivo":
                    "conflicto_identidad",

                "tipo_identificador":
                    tipo,

                "identificador":
                    valor,

                "nombres":
                    sorted(nombres),

                "fragmentos": sorted({
                    item.contador_interno
                    for item in items
                    if item.contador_interno
                }),
            })

    # ========================================================
    # 3. DNI ↔ CUIT/CUIL COMPATIBLES
    #    PERO ASOCIADOS A NOMBRES DIFERENTES
    # ========================================================
    #
    # Ejemplo peligroso:
    #
    # JUAN PEREZ DNI 30111222
    # MARIA LOPEZ CUIT 27-30111222-X
    #
    # El identificador estructuralmente coincide,
    # pero los nombres no.
    # Eso SÍ debe generar conflicto.
    # ========================================================

    for i, evidencia_a in enumerate(aceptados):

        clave_a = _clave_identidad(
            evidencia_a
        )

        if clave_a is None:
            continue

        for evidencia_b in aceptados[i + 1:]:

            clave_b = _clave_identidad(
                evidencia_b
            )

            if clave_b is None:
                continue

            # Solo nos interesa relación cruzada DNI/CUIT.
            if clave_a[0] == clave_b[0]:
                continue

            if not _claves_identificador_compatibles(
                clave_a,
                clave_b,
            ):
                continue

            if _nombres_compatibles(
                evidencia_a.nombre,
                evidencia_b.nombre,
            ):
                continue

            conflictos.append({
                "tipo":
                    "dni_cuit_compatible_nombre_distinto",

                "motivo":
                    "conflicto_identidad",

                "identificadores": sorted([
                    f"{clave_a[0]}:{clave_a[1]}",
                    f"{clave_b[0]}:{clave_b[1]}",
                ]),

                "nombres": sorted({
                    evidencia_a.nombre,
                    evidencia_b.nombre,
                }),

                "fragmentos": sorted({
                    x
                    for x in [
                        evidencia_a.contador_interno,
                        evidencia_b.contador_interno,
                    ]
                    if x
                }),
            })

    return conflictos


# ============================================================
# AGRUPACION / SERIALIZACION
# ============================================================

def _agrupar_aceptados(
    aceptados: list[Evidencia],
) -> list[GrupoIdentidad]:
    """
    Agrupa identidades por:

    1. identificador exacto + nombre compatible;
    2. DNI ↔ CUIT/CUIL compatibles + nombre compatible.

    Nunca fusiona personas solamente porque los
    identificadores sean compatibles si los nombres
    son incompatibles.
    """

    grupos: list[GrupoIdentidad] = []

    for evidencia in aceptados:

        clave = _clave_identidad(
            evidencia
        )

        if clave is None:
            continue

        destino: GrupoIdentidad | None = None

        for grupo in grupos:

            # ------------------------------------------------
            # Revisar cada evidencia existente porque un grupo
            # puede contener a la vez DNI y CUIT/CUIL.
            # ------------------------------------------------

            for existente in grupo.evidencias:

                clave_existente = _clave_identidad(
                    existente
                )

                if not _claves_identificador_compatibles(
                    clave,
                    clave_existente,
                ):
                    continue

                if not _nombres_compatibles(
                    evidencia.nombre,
                    existente.nombre,
                ):
                    continue

                destino = grupo
                break

            if destino is not None:
                break

        if destino is None:
            destino = GrupoIdentidad(
                clave_tipo=clave[0],
                clave_valor=clave[1],
            )
            grupos.append(destino)

        destino.evidencias.append(
            evidencia
        )

    return grupos


def _absorber_revisiones_resueltas(
    grupos: list[GrupoIdentidad],
    revisiones: list[Evidencia],
) -> list[Evidencia]:
    """
    Si una evidencia carece de ID pero el mismo nombre ya quedó resuelto en otro
    fragmento con identificador válido, se usa como evidencia de apoyo y no
    fuerza revisión manual del documento.
    """
    pendientes: list[Evidencia] = []

    for evidencia in revisiones:
        destino: GrupoIdentidad | None = None
        for grupo in grupos:
            if any(_nombres_compatibles(evidencia.nombre, e.nombre) for e in grupo.evidencias):
                destino = grupo
                break

        if destino is None:
            pendientes.append(evidencia)
            continue

        evidencia.decision = DECISION_APOYO
        evidencia.motivo_decision = "identidad_resuelta_por_otro_fragmento_con_identificador"
        destino.evidencias.append(evidencia)

    return pendientes


def _nombre_representativo(evidencias: list[Evidencia]) -> str:
    """
    El nombre representativo solo decide qué variante mostrar en el JSON final.
    No modifica identidad ni aceptación.

    Prioridad:
    1. menos tokens administrativos contaminantes;
    2. mayor cantidad de componentes nominales útiles;
    3. primera aparición (orden estable).
    """
    if not evidencias:
        return ""

    def calidad(item: tuple[int, Evidencia]) -> tuple[int, int, int]:
        index, evidencia = item
        tokens_norm = [_normalizar_texto(t) for t in _componentes_nombre(evidencia.nombre)]
        contaminantes = sum(1 for t in tokens_norm if t in TOKENS_ADMINISTRATIVOS)
        utiles = len(_componentes_utiles_nombre(evidencia.nombre))
        return (-contaminantes, utiles, -index)

    _, elegida = max(enumerate(evidencias), key=calidad)
    return elegida.nombre


def _serializar_evidencia(evidencia: Evidencia) -> dict[str, Any]:
    return {
        "tipo_entrada": evidencia.tipo_entrada,
        "contador_interno": evidencia.contador_interno,
        "palabra_clave": evidencia.palabra_clave,
        "categoria": evidencia.categoria,

        "nombre_detectado": evidencia.nombre,
        "dni_detectado": evidencia.dni,
        "cuit_cuil_detectado": evidencia.cuit_cuil,
        "rol_detectado": evidencia.rol,

        "nombre_confidence": evidencia.nombre_confidence,
        "dni_confidence": evidencia.dni_confidence,
        "cuit_cuil_confidence": evidencia.cuit_cuil_confidence,
        "rol_confidence": evidencia.rol_confidence,

        "nombre_original_gliner": evidencia.nombre_original_gliner,
        "dni_original_gliner": evidencia.dni_original_gliner,
        "cuit_cuil_original_gliner": evidencia.cuit_cuil_original_gliner,
        "origen_nombre": evidencia.origen_nombre,
        "origen_identificador": evidencia.origen_identificador,
        "metodos_recuperacion": list(evidencia.metodos_recuperacion),

        "tercero_fuerte": evidencia.tercero_fuerte,
        "motivo_tercero": evidencia.motivo_tercero,

        "decision": evidencia.decision,
        "motivo_decision": evidencia.motivo_decision,

        "fragmento": evidencia.fragmento,
        "contexto_local": evidencia.fragmento,
    }


def _serializar_grupo_aceptado(
    grupo: GrupoIdentidad,
) -> dict[str, Any]:

    evidencias = grupo.evidencias

    nombre = _nombre_representativo(
        evidencias
    )

    variantes: list[str] = []

    for evidencia in evidencias:
        if (
            evidencia.nombre
            and evidencia.nombre not in variantes
        ):
            variantes.append(
                evidencia.nombre
            )

    roles = sorted({
        e.rol
        for e in evidencias
        if e.rol
    })

    fragmentos = sorted({
        e.contador_interno
        for e in evidencias
        if e.contador_interno
    })

    # ========================================================
    # Recuperar TODOS los identificadores válidos del grupo.
    # ========================================================

    dnis: list[str] = []
    cuits: list[str] = []

    for evidencia in evidencias:

        if _dni_valido(evidencia.dni):
            valor = _normalizar_identificador(
                evidencia.dni
            )

            if valor not in dnis:
                dnis.append(valor)

        if _cuit_cuil_valido(
            evidencia.cuit_cuil
        ):
            valor = _normalizar_identificador(
                evidencia.cuit_cuil
            )

            if valor not in cuits:
                cuits.append(valor)

    dni = dnis[0] if dnis else ""
    cuit = cuits[0] if cuits else ""

    return {
        "nombre_embargado":
            nombre,

        "dni_embargado":
            dni,

        "cuit_cuil_embargado":
            cuit,

        "roles_detectados":
            roles,

        "variantes_nombre":
            variantes,

        "cantidad_fragmentos_soporte":
            len(fragmentos),

        "cantidad_evidencias":
            len(evidencias),

        # Compatibilidad con exporter.py.
        # En V2 no gobierna decisiones.
        "score_total":
            0.0,

        "identidad_inconsistente":
            False,

        "evidencias": [
            _serializar_evidencia(e)
            for e in evidencias
        ],

        "decision_consolidacion": {
            "aceptado": True,

            "motivos": [
                "identidad_valida",
                "identificador_valido",
                "sin_tercero_fuerte",
            ],

            "detalle": {
                "paradigma":
                    "identidad_mas_exclusion",

                # Se conserva la clave original del grupo
                # para compatibilidad.
                "tipo_identificador":
                    grupo.clave_tipo,

                "identificador_normalizado":
                    grupo.clave_valor,

                # Nuevos campos de trazabilidad.
                "dni_normalizado":
                    dni,

                "cuit_cuil_normalizado":
                    cuit,

                "cantidad_evidencias":
                    len(evidencias),

                "cantidad_fragmentos":
                    len(fragmentos),
            },
        },
    }


def _serializar_candidato_no_aceptado(evidencia: Evidencia) -> dict[str, Any]:
    return {
        "nombre_embargado": evidencia.nombre,
        "dni_embargado": (
            _normalizar_identificador(evidencia.dni)
            if _dni_valido(evidencia.dni)
            else ""
        ),
        "cuit_cuil_embargado": (
            _normalizar_identificador(evidencia.cuit_cuil)
            if _cuit_cuil_valido(evidencia.cuit_cuil)
            else ""
        ),
        "roles_detectados": [evidencia.rol] if evidencia.rol else [],
        "variantes_nombre": [evidencia.nombre] if evidencia.nombre else [],
        "cantidad_fragmentos_soporte": 1 if evidencia.contador_interno else 0,
        "cantidad_evidencias": 1,
        "score_total": 0.0,
        "identidad_inconsistente": False,
        "evidencias": [_serializar_evidencia(evidencia)],
        "decision_consolidacion": {
            "aceptado": False,
            "decision": evidencia.decision,
            "motivos": [evidencia.motivo_decision] if evidencia.motivo_decision else [],
            "detalle": {
                "paradigma": "identidad_mas_exclusion",
                "tercero_fuerte": evidencia.tercero_fuerte,
                "motivo_tercero": evidencia.motivo_tercero,
                "origen_nombre": evidencia.origen_nombre,
                "origen_identificador": evidencia.origen_identificador,
            },
        },
    }


# ============================================================
# REVISION MANUAL / SUFICIENCIA
# ============================================================

def _generar_revision_manual(
    revisiones: list[Evidencia],
    conflictos: list[dict[str, Any]],
) -> tuple[bool, list[dict[str, str]], str]:
    motivos: list[dict[str, str]] = []

    if revisiones:
        motivos.append({
            "codigo": "persona_sin_identificador",
            "descripcion": (
                "Se detectó al menos una persona con nombre válido y sin evidencia fuerte "
                "de tercero, pero no fue posible obtener un DNI/CUIT/CUIL válido. "
                "Debe revisarse manualmente antes de utilizar el resultado."
            ),
        })

    if conflictos:
        motivos.append({
            "codigo": "conflicto_identidad",
            "descripcion": (
                "Se detectaron identidades incompatibles o identificadores contradictorios. "
                "La consolidación no intenta resolver automáticamente el conflicto."
            ),
        })

    requiere_revision = bool(motivos)
    descripcion = " ".join(m["descripcion"] for m in motivos)
    return requiere_revision, motivos, descripcion


def _evaluar_suficiencia(
    estado: str,
    personas_embargadas: list[dict[str, Any]],
    revisiones: list[Evidencia],
    conflictos: list[dict[str, Any]],
) -> tuple[bool, list[str]]:
    motivos: list[str] = []

    if estado == ESTADO_NO_RESUELTO:
        motivos.append("no_resuelto")

    if not personas_embargadas:
        motivos.append("sin_persona_embargada")

    if revisiones:
        motivos.append("persona_sin_identificador")

    if conflictos:
        motivos.append("conflicto_identidad")

    # No hay score, repetición ni contexto como barreras de suficiencia.
    suficiente = bool(personas_embargadas) and not revisiones and not conflictos

    # Orden estable y sin duplicados.
    unicos: list[str] = []
    for motivo in motivos:
        if motivo not in unicos:
            unicos.append(motivo)

    return suficiente, unicos


# ============================================================
# CONSOLIDACION DE DOCUMENTO
# ============================================================

def consolidar_documento(documento: dict[str, Any]) -> dict[str, Any]:
    evaluados: list[Evidencia] = []

    for resultado in documento.get("resultados", []) or []:
        for candidate in resultado.get("candidates", []) or []:
            evaluados.append(_resolver_candidato(documento, resultado, candidate))

    aceptados = [e for e in evaluados if e.decision == DECISION_ACEPTAR]
    revisiones = [e for e in evaluados if e.decision == DECISION_REVISION]
    descartados = [e for e in evaluados if e.decision == DECISION_DESCARTAR]

    conflictos = _detectar_conflictos(aceptados)
    grupos = _agrupar_aceptados(aceptados)
    revisiones = _absorber_revisiones_resueltas(grupos, revisiones)
    personas_embargadas = [_serializar_grupo_aceptado(g) for g in grupos]

    if not personas_embargadas:
        estado = ESTADO_NO_RESUELTO
    elif len(personas_embargadas) == 1:
        estado = ESTADO_RESUELTO
    else:
        estado = ESTADO_RESUELTO_MULTIPLE

    suficiente, motivos_insuficiencia = _evaluar_suficiencia(
        estado=estado,
        personas_embargadas=personas_embargadas,
        revisiones=revisiones,
        conflictos=conflictos,
    )

    requiere_revision, revision_manual_motivos, revision_manual_descripcion = (
        _generar_revision_manual(revisiones, conflictos)
    )

    grupos_descartados = [_serializar_candidato_no_aceptado(e) for e in descartados]
    grupos_revision = [_serializar_candidato_no_aceptado(e) for e in revisiones]

    return {
        "id": documento.get("id"),
        "numero_archivo": documento.get("numero_archivo"),
        "nombre_documento": documento.get("nombre"),
        "texto_completo": documento.get("texto_completo", ""),

        "tipo_consolidacion": "fragmentos_v2_identidad_exclusion",
        "estado": estado,

        "suficiente": suficiente,
        "requiere_fallback_documento_completo": not suficiente,
        "motivos_insuficiencia": motivos_insuficiencia,

        "cantidad_embargados": len(personas_embargadas),
        "personas_embargadas": personas_embargadas,

        # Compatibilidad conceptual con la salida histórica.
        "cantidad_grupos_candidatos": len(grupos) + len(revisiones) + len(descartados),
        "cantidad_grupos_descartados": len(grupos_descartados),
        "grupos_descartados": grupos_descartados,

        # Nuevo: candidatos plausibles que no se aceptan por falta de ID.
        "cantidad_grupos_revision": len(grupos_revision),
        "grupos_revision": grupos_revision,

        "requiere_revision": requiere_revision,
        "revision_manual_motivos": revision_manual_motivos,
        "revision_manual_descripcion": revision_manual_descripcion,

        "cantidad_conflictos_identificador": len(conflictos),
        "conflictos_identificador": conflictos,

        # Auditoría general de la etapa de candidatos.
        "cantidad_candidatos_evaluados": len(evaluados),
    }


# ============================================================
# TODOS LOS DOCUMENTOS
# ============================================================

def consolidar_documentos(
    documentos: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    return [consolidar_documento(documento) for documento in documentos]


# ============================================================
# RESUMEN — MISMO CONTRATO DE EMBARGOS
# ============================================================

def resumir_consolidacion(
    resultados: list[dict[str, Any]],
) -> dict[str, int]:
    resumen = {
        "total_documentos": len(resultados),
        ESTADO_RESUELTO: 0,
        ESTADO_RESUELTO_MULTIPLE: 0,
        ESTADO_NO_RESUELTO: 0,
        "total_personas_embargadas": 0,
        "documentos_requieren_revision": 0,
        "total_conflictos_identificador": 0,
        "SUFICIENTES": 0,
        "INSUFICIENTES": 0,
    }

    for resultado in resultados:
        estado = resultado.get("estado")
        if estado in {ESTADO_RESUELTO, ESTADO_RESUELTO_MULTIPLE, ESTADO_NO_RESUELTO}:
            resumen[estado] += 1

        resumen["total_personas_embargadas"] += int(
            resultado.get("cantidad_embargados", 0) or 0
        )

        if resultado.get("requiere_revision", False):
            resumen["documentos_requieren_revision"] += 1

        resumen["total_conflictos_identificador"] += int(
            resultado.get("cantidad_conflictos_identificador", 0) or 0
        )

        if resultado.get("suficiente") is True:
            resumen["SUFICIENTES"] += 1
        else:
            resumen["INSUFICIENTES"] += 1

    return resumen


# Alias útil para ejecuciones experimentales directas.
def ejecutar(documentos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return consolidar_documentos(documentos)
