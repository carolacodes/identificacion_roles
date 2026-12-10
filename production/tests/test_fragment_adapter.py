"""Pruebas unitarias del contrato de entrada de GLiNER, sin inferencia."""
from copy import deepcopy

import pytest

from production.src.data_loader import InputRecord, FRAGMENT_MODE
from production.src.fragment_adapter import adaptar_fragmentos


@pytest.fixture
def extraccion():
    return {
        'id': 'demo-1', 'nombre_archivo': 'ejemplo',
        'texto_completo': 'JUAN PEREZ, DNI 30123456.',
        'contexto_embargado': 'contexto de prueba',
        'palabras_clave_contexto': 'embargo',
        'fragmentos_principales': [{
            'palabra_clave': 'dni', 'cantidad_palabras_clave': 1,
            'categoria': 'Datos_Embargado', 'fragmento': 'JUAN PEREZ, DNI 30123456.',
            'posicion_inicio': 12, 'posicion_fin': 15,
            'inicio_fragmento': 0, 'fin_fragmento': 25,
        }],
        'fragmentos_reducidos': [{'fragmento': 'No debe procesarse'}],
    }


def test_contrato_input_record(extraccion):
    registros = adaptar_fragmentos(extraccion)
    assert len(registros) == 1
    r = registros[0]
    assert isinstance(r, InputRecord)
    assert r.modo_entrada == FRAGMENT_MODE
    assert r.texto == extraccion['fragmentos_principales'][0]['fragmento']
    assert r.id == 'demo-1'
    assert r.nombre == 'ejemplo'
    assert r.numero_archivo == '1'
    assert r.contador_interno == '1'
    assert r.palabra_clave == 'dni'
    assert r.categoria == 'Datos_Embargado'


def test_metadata_completa(extraccion):
    r = adaptar_fragmentos(extraccion, numero_archivo='8')[0]
    assert r.metadata == {
        'numero_archivo': '8', 'id': 'demo-1', 'nombre': 'ejemplo',
        'contador_interno': '1', 'palabra_clave': 'dni',
        'cantidad_palabras_clave': '1', 'categoria': 'Datos_Embargado',
        'contexto_embargado': 'contexto de prueba', 'palabra_clave_contexto': 'embargo',
        'posicion_inicio': '12', 'posicion_fin': '15',
        'inicio_fragmento': '0', 'fin_fragmento': '25',
        'texto_completo': extraccion['texto_completo'],
    }
    assert r.numero_archivo == '8'
    assert r.posicion_inicio == '12'
    assert r.posicion_fin == '15'
    assert r.inicio_fragmento == '0'
    assert r.fin_fragmento == '25'


def test_multiples_fragmentos(extraccion):
    segundo = deepcopy(extraccion['fragmentos_principales'][0])
    segundo['fragmento'] = 'MARIA GOMEZ, DNI 32123456.'
    extraccion['fragmentos_principales'].append(segundo)
    registros = adaptar_fragmentos(extraccion)
    assert [r.contador_interno for r in registros] == ['1', '2']
    assert [r.texto for r in registros] == [f['fragmento'] for f in extraccion['fragmentos_principales']]
    assert all(r.id == 'demo-1' for r in registros)


def test_sin_fragmentos_principales(extraccion):
    extraccion['fragmentos_principales'] = []
    assert adaptar_fragmentos(extraccion) == []


def test_entrada_vacia():
    assert adaptar_fragmentos({}) == []


def test_valores_nulos(extraccion):
    extraccion['id'] = None
    extraccion['contexto_embargado'] = None
    extraccion['fragmentos_principales'][0]['posicion_inicio'] = None
    r = adaptar_fragmentos(extraccion)[0]
    assert r.id == ''
    assert r.metadata['contexto_embargado'] == ''
    assert r.posicion_inicio == ''


def test_no_modifica_entrada(extraccion):
    original = deepcopy(extraccion)
    adaptar_fragmentos(extraccion)
    assert extraccion == original
