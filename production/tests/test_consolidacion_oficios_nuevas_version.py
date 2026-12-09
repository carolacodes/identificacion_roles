"""Pruebas unitarias con predicciones sinteticas; no ejecutan GLiNER."""
from production.src.consolidacion_oficios_nuevas_version import consolidar_documento

COUNT = 'cantidad_personas_objeto_oficio'
PEOPLE = 'personas_objeto_oficio'
NAME = 'nombre_persona'
ID_FIELDS = {'dni': 'dni_persona', 'cuit': 'cuit_cuil_persona'}
REVISION_SIN_ID = False
MOTIVO_SIN_PERSONA = 'sin_persona_objeto_oficio'
CONFLICTS = 'conflictos_identidad'
ESTADO_CONFLICTO = 'RESUELTO'
CANTIDAD_CONFLICTO = 1
ESTADO_DNI_CUIT = 'RESUELTO_MULTIPLE'
CANTIDAD_DNI_CUIT = 2
ESTADO_LEJANO = 'RESUELTO'
SUFICIENTE_LEJANO = True
CANTIDAD_LEJANO = 1

import pytest
from copy import deepcopy
import json


def candidato(nombre="JUAN PEREZ", dni=None, cuit=None, rol=None):
    return {"nombre_persona": nombre, "dni_persona": dni,
            "cuit_cuil_persona": cuit, "rol_persona": rol,
            "nombre_persona_confidence": 0.91}


def documento(*pares):
    return {"id": "test", "numero_archivo": "1", "nombre": "sintetico",
            "texto_completo": "\n".join(t for t, _ in pares),
            "resultados": [{"contador_interno": str(i), "fragmento": t,
                            "categoria": "Datos_Embargado", "palabra_clave": "dni",
                            "candidates": cs} for i, (t, cs) in enumerate(pares, 1)]}


def comprobar(doc, estado, suficiente, cantidad, revision=False):
    original = deepcopy(doc)
    r = consolidar_documento(doc)
    assert doc == original
    assert r["estado"] == estado
    assert r["suficiente"] is suficiente
    assert r[COUNT] == cantidad
    assert r["requiere_revision"] is revision
    assert r["cantidad_candidatos_evaluados"] == sum(len(x["candidates"]) for x in doc["resultados"])
    json.dumps(r, ensure_ascii=False)
    return r


@pytest.mark.parametrize("etiqueta,valor,campo", [("DNI", "30.123.456", "dni"), ("DNI", "1234567", "dni"), ("CUIT", "20-30123456-1", "cuit"), ("CUIL", "27-30123456-2", "cuit")])
def test_identificador_valido(etiqueta, valor, campo):
    r = comprobar(documento((f"JUAN PEREZ, {etiqueta} {valor}", [candidato(**{campo: valor})])), "RESUELTO", True, 1)
    assert r[PEOPLE][0][ID_FIELDS[campo]] == ''.join(c for c in valor if c.isdigit())


@pytest.mark.parametrize("rol", ["abogado", "juez", "fiscal", "autorizado"])
def test_tercero_por_rol(rol):
    comprobar(documento(("JUAN PEREZ, DNI 30123456", [candidato(dni="30123456", rol=rol)])), "NO_RESUELTO", False, 0)


@pytest.mark.parametrize("prefijo", ["Abogado ", "Juez ", "Firmado digitalmente por: "])
def test_tercero_por_contexto(prefijo):
    comprobar(documento((prefijo + "JUAN PEREZ, DNI 30123456", [candidato(dni="30123456")])), "NO_RESUELTO", False, 0)


def test_recuperar_nombre():
    r = comprobar(documento(("JUAN PEREZ, DNI 30123456", [candidato(nombre="JUAN", dni="30123456")])), "RESUELTO", True, 1)
    assert r[PEOPLE][0][NAME] == "JUAN PEREZ"
    assert r[PEOPLE][0]["evidencias"][0]["origen_nombre"] == "recuperacion_local"


def test_no_expandir_nombre_completo():
    r = comprobar(documento(("JUAN PEREZ GOMEZ, DNI 30123456", [candidato(dni="30123456")])), "RESUELTO", True, 1)
    assert r[PEOPLE][0][NAME] == "JUAN PEREZ"


def test_recuperar_id():
    r = comprobar(documento(("JUAN PEREZ, DNI 30123456", [candidato()])), "RESUELTO", True, 1)
    assert r[PEOPLE][0][ID_FIELDS["dni"]] == "30123456"
    assert r[PEOPLE][0]["evidencias"][0]["origen_identificador"] == "recuperacion_local"


def test_sin_nombre():
    comprobar(documento(("JUAN PEREZ, DNI 30123456", [candidato(nombre=None, dni="30123456")])), "NO_RESUELTO", False, 0)


@pytest.mark.parametrize("dni", [None, "123"])
def test_sin_id_valido(dni):
    comprobar(documento(("JUAN PEREZ", [candidato(dni=dni)])), "NO_RESUELTO", False, 0, REVISION_SIN_ID)


@pytest.mark.parametrize("pares", [(), (("Sin datos", []),)])
def test_sin_candidatos(pares):
    r = comprobar(documento(*pares), "NO_RESUELTO", False, 0)
    assert "no_resuelto" in r["motivos_insuficiencia"]
    assert MOTIVO_SIN_PERSONA in r["motivos_insuficiencia"]


def test_duplicados():
    par = ("JUAN PEREZ, DNI 30123456", [candidato(dni="30123456")])
    r = comprobar(documento(par, par), "RESUELTO", True, 1)
    assert r[PEOPLE][0]["cantidad_evidencias"] == 2
    assert r[PEOPLE][0]["cantidad_fragmentos_soporte"] == 2


def test_variantes_orden():
    comprobar(documento(("JUAN PEREZ, DNI 30123456", [candidato(dni="30123456")]), ("PEREZ JUAN, DNI 30123456", [candidato(nombre="PEREZ JUAN", dni="30123456")])), "RESUELTO", True, 1)


def test_mismo_nombre_dni_distinto():
    r = comprobar(documento(("JUAN PEREZ, DNI 30123456", [candidato(dni="30123456")]), ("JUAN PEREZ, DNI 30987654", [candidato(dni="30987654")])), "RESUELTO_MULTIPLE", False, 2, True)
    assert r[CONFLICTS][0]["motivo"] == "conflicto_identificador"


def test_mismo_dni_nombre_distinto():
    r = comprobar(documento(("JUAN PEREZ, DNI 30123456", [candidato(dni="30123456")]), ("MARIA LOPEZ, DNI 30123456", [candidato(nombre="MARIA LOPEZ", dni="30123456")])), ESTADO_CONFLICTO, False, CANTIDAD_CONFLICTO, True)
    assert r[CONFLICTS][0]["motivo"] == "conflicto_identidad"


@pytest.mark.parametrize("mismo_fragmento", [True, False])
def test_multiples_personas(mismo_fragmento):
    a = candidato(dni="30123456")
    b = candidato(nombre="MARIA LOPEZ", dni="30987654")
    t1, t2 = "JUAN PEREZ, DNI 30123456", "MARIA LOPEZ, DNI 30987654"
    pares = [(t1 + "; " + t2, [a,b])] if mismo_fragmento else [(t1,[a]), (t2,[b])]
    comprobar(documento(*pares), "RESUELTO_MULTIPLE", True, 2)


def test_persona_y_tercero():
    comprobar(documento(("JUAN PEREZ, DNI 30123456", [candidato(dni="30123456")]), ("Abogado MARIA LOPEZ, DNI 30987654", [candidato(nombre="MARIA LOPEZ", dni="30987654")])), "RESUELTO", True, 1)


def test_evidencias():
    doc = documento(("JUAN PEREZ, DNI 30123456", [candidato(dni="30123456")]))
    r = comprobar(doc, "RESUELTO", True, 1)
    e = r[PEOPLE][0]["evidencias"][0]
    assert e["nombre_original_gliner"] == "JUAN PEREZ"
    assert e["nombre_confidence"] == 0.91
    assert e["fragmento"] == doc["resultados"][0]["fragmento"]
    assert e["decision"] == "ACEPTAR"


def test_dni_cuit_compatible():
    comprobar(documento(("JUAN PEREZ, DNI 30123456", [candidato(dni="30123456")]), ("JUAN PEREZ, CUIT 20-30123456-1", [candidato(cuit="20-30123456-1")])), ESTADO_DNI_CUIT, True, CANTIDAD_DNI_CUIT)


def test_id_lejano():
    t = "JUAN PEREZ. " + "Texto intermedio sin identificadores. " * 4 + "DNI 30123456"
    comprobar(documento((t, [candidato(dni="30123456")])), ESTADO_LEJANO, SUFICIENTE_LEJANO, CANTIDAD_LEJANO, REVISION_SIN_ID)


def test_conservar_resultados_gliner():
    doc = documento(("JUAN PEREZ, DNI 30123456", [candidato(dni="30123456")]), ("Sin candidatos", []))
    r = comprobar(doc, "RESUELTO", True, 1)
    assert r["resultados_gliner"] == doc["resultados"]
    assert r["resultados_gliner"] is not doc["resultados"]
    assert r[PEOPLE][0]["evidencias"][0]["candidato_original_gliner"] == doc["resultados"][0]["candidates"][0]
