"""Pruebas unitarias del punto de entrada oficios."""
from copy import deepcopy
from unittest.mock import Mock
import importlib
import pytest
from production.src import run_oficios as modulo


@pytest.fixture
def constructor(monkeypatch):
    mock = Mock()
    monkeypatch.setattr(modulo, "_pipeline", None)
    monkeypatch.setattr(modulo, "PipelineIdentificacionRoles", mock)
    return mock


def test_importacion_sin_inicializacion(monkeypatch):
    from production.src import pipeline
    original = modulo.PipelineIdentificacionRoles
    mock = Mock()
    monkeypatch.setattr(pipeline, "PipelineIdentificacionRoles", mock)
    monkeypatch.setattr(modulo, "_pipeline", modulo._pipeline)
    try:
        importlib.reload(modulo)
        assert modulo._pipeline is None
        mock.assert_not_called()
    finally:
        modulo.PipelineIdentificacionRoles = original


def test_primera_llamada(constructor):
    modulo.procesar_oficio({"id": "1"})
    constructor.assert_called_once_with("oficios")
    assert modulo._pipeline is constructor.return_value


def test_reutilizacion(constructor):
    a, b = {"id": "1"}, {"id": "2"}
    modulo.procesar_oficio(a)
    modulo.procesar_oficio(b)
    constructor.assert_called_once_with("oficios")
    assert constructor.return_value.procesar.call_count == 2
    constructor.return_value.procesar.assert_called_with(documento=b, campo_texto=None, numero_archivo="1")


def test_parametros_por_defecto(constructor):
    doc = {"id": "1"}
    modulo.procesar_oficio(doc)
    constructor.return_value.procesar.assert_called_once_with(documento=doc, campo_texto=None, numero_archivo="1")


def test_parametros_personalizados(constructor):
    doc = {"id": "2", "contenido": "Texto"}
    modulo.procesar_oficio(doc, campo_texto="contenido", numero_archivo="7")
    constructor.return_value.procesar.assert_called_once_with(documento=doc, campo_texto="contenido", numero_archivo="7")


def test_retorno_sin_modificaciones(constructor):
    esperado = {"tipo_documento": "oficios", "extraccion_fragmentos": {}, "gliner": {}, "consolidacion": {"estado": "NO_RESUELTO"}}
    constructor.return_value.procesar.return_value = esperado
    assert modulo.procesar_oficio({}) is esperado


def test_entrada_no_modificada(constructor):
    doc = {"id": "1", "texto_ocr": "Texto", "metadata": {"origen": "test"}}
    copia = deepcopy(doc)
    modulo.procesar_oficio(doc)
    assert doc == copia
    assert constructor.return_value.procesar.call_args.kwargs["documento"] is doc


def test_error_procesamiento(constructor):
    error = RuntimeError("error de procesamiento")
    constructor.return_value.procesar.side_effect = error
    with pytest.raises(RuntimeError) as exc:
        modulo.procesar_oficio({})
    assert exc.value is error
    assert modulo._pipeline is constructor.return_value


def test_error_inicializacion(constructor):
    constructor.side_effect = RuntimeError("error de inicializacion")
    with pytest.raises(RuntimeError, match="error de inicializacion"):
        modulo.procesar_oficio({})
    assert modulo._pipeline is None
    constructor.side_effect = None
    modulo.procesar_oficio({})
    assert constructor.call_count == 2


def test_sin_exportaciones(constructor, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    modulo.procesar_oficio({})
    assert list(tmp_path.rglob("*")) == []
