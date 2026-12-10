"""Pruebas unitarias del extractor integrado, sin cargar GLiNER."""
from copy import deepcopy

import pytest

from production.src.fragment_extractor import crear_extractor, extraer_fragmentos, obtener_texto


@pytest.fixture(params=['embargos', 'oficios'])
def extractor(request):
    return crear_extractor(request.param)


@pytest.mark.parametrize('campo', ['texto_ocr', 'texto_limpio', 'texto'])
def test_campos_texto(campo):
    assert obtener_texto({campo: 'Texto de prueba'}) == 'Texto de prueba'


def test_prioridad_texto():
    assert obtener_texto({'texto_ocr': 'OCR', 'texto_limpio': 'Limpio', 'texto': 'Otro'}) == 'OCR'


def test_campo_presente_vacio():
    assert obtener_texto({'texto_ocr': '', 'texto_limpio': 'Otro'}) == ''


def test_campo_personalizado():
    assert obtener_texto({'texto_ocr': 'OCR', 'contenido': 'Elegido'}, 'contenido') == 'Elegido'


def test_campo_personalizado_ausente():
    assert obtener_texto({'texto': 'Alternativo'}, 'contenido') == 'Alternativo'


@pytest.mark.parametrize('documento', [{}, {'texto_ocr': None}, {'texto_ocr': ''}])
def test_texto_vacio(documento):
    assert obtener_texto(documento) == ''


def test_fragmento_valido(extractor):
    texto = 'Se solicita informar los datos de JUAN CARLOS PEREZ, DNI 30123456.'
    documento = {'id': '1', 'nombre_archivo': 'ejemplo', 'clasificacion': 'prueba', 'texto_ocr': texto}
    original = deepcopy(documento)
    salida = extraer_fragmentos(documento, extractor)
    assert salida['tiene_coincidencias'] is True
    assert salida['id'] == '1'
    assert salida['nombre_archivo'] == 'ejemplo'
    assert salida['clasificacion'] == 'prueba'
    assert salida['texto_completo'] == texto
    assert len(salida['fragmentos_principales']) == 1
    f = salida['fragmentos_principales'][0]
    assert f['categoria'] == 'Datos_Embargado'
    assert '30123456' in f['fragmento']
    assert texto[f['posicion_inicio']:f['posicion_fin']].lower() == 'dni'
    assert texto[f['inicio_fragmento']:f['fin_fragmento']] == f['fragmento']
    assert documento == original


@pytest.mark.parametrize('texto', ['', 'Se comunica la recepción.'])
def test_sin_coincidencias(extractor, texto):
    salida = extraer_fragmentos({'texto_ocr': texto}, extractor)
    assert salida['tiene_coincidencias'] is False
    assert salida['fragmentos_principales'] == []


def test_fragmento_reducido(extractor):
    salida = extraer_fragmentos({'texto_ocr': 'Se informa DNI sin número asignado.'}, extractor)
    assert salida['fragmentos_principales'] == []
    assert salida['fragmentos_reducidos']
    assert salida['tiene_coincidencias'] is False


@pytest.mark.parametrize('tipo,cantidad', [('embargos', 1), ('oficios', 2)])
def test_multiples_fragmentos(tipo, cantidad):
    texto = 'JUAN CARLOS PEREZ, DNI 30123456.\n' + ('Texto neutral. ' * 30) + '\nMARIA ELENA GOMEZ, DNI 32123456.'
    salida = extraer_fragmentos({'texto_ocr': texto}, crear_extractor(tipo))
    assert len(salida['fragmentos_principales']) == cantidad
    assert '30123456' in salida['fragmentos_principales'][0]['fragmento']
    if tipo == 'oficios':
        assert '32123456' in salida['fragmentos_principales'][1]['fragmento']
