"""Pruebas unitarias de carga y compatibilidad de GLiNER2."""
import sys
from types import ModuleType
from unittest.mock import Mock

import pytest

from production.src.model_loader import LoadedModel, ModelLoaderError, load_model


@pytest.fixture
def config():
    return {
        "enabled": True,
        "model_id": "fastino/gliner2-multi-v1",
        "architecture": "gliner2",
        "display_name": "GLiNER2 Multi v1",
        "device": "cpu",
    }


@pytest.fixture
def fake_package(monkeypatch):
    package = ModuleType("gliner2")
    package.AutoExtractor = Mock()
    package.GLiNER2 = Mock()
    monkeypatch.setitem(sys.modules, "gliner2", package)
    return package


def test_autoextractor_success(config, fake_package):
    result = load_model(config)
    assert isinstance(result, LoadedModel)
    assert result.model is fake_package.AutoExtractor.from_pretrained.return_value
    assert result.architecture == "gliner2"
    assert result.model_id == config["model_id"]
    assert result.display_name == config["display_name"]
    fake_package.AutoExtractor.from_pretrained.assert_called_once_with(
        config["model_id"], map_location="cpu"
    )
    fake_package.GLiNER2.from_pretrained.assert_not_called()


def test_autoextractor_missing(config, fake_package):
    del fake_package.AutoExtractor
    result = load_model(config)
    assert result.model is fake_package.GLiNER2.from_pretrained.return_value
    fake_package.GLiNER2.from_pretrained.assert_called_once_with(
        config["model_id"], map_location="cpu"
    )


def test_autoextractor_failure(config, fake_package):
    fake_package.AutoExtractor.from_pretrained.side_effect = RuntimeError("auto failed")
    result = load_model(config)
    assert result.model is fake_package.GLiNER2.from_pretrained.return_value
    fake_package.AutoExtractor.from_pretrained.assert_called_once()
    fake_package.GLiNER2.from_pretrained.assert_called_once_with(
        config["model_id"], map_location="cpu"
    )


def test_both_loaders_fail(config, fake_package):
    fake_package.AutoExtractor.from_pretrained.side_effect = RuntimeError("auto failed")
    error = RuntimeError("fallback failed")
    fake_package.GLiNER2.from_pretrained.side_effect = error
    with pytest.raises(ModelLoaderError) as exc:
        load_model(config)
    assert "auto failed" in str(exc.value)
    assert "fallback failed" in str(exc.value)
    assert config["model_id"] in str(exc.value)
    assert exc.value.__cause__ is error


def test_package_missing(config, monkeypatch):
    monkeypatch.setitem(sys.modules, "gliner2", None)
    with pytest.raises(ModelLoaderError, match="No se pudo importar gliner2") as exc:
        load_model(config)
    assert isinstance(exc.value.__cause__, ImportError)


def test_disabled_model(config, fake_package):
    config["enabled"] = False
    with pytest.raises(ModelLoaderError, match="no está habilitado"):
        load_model(config)
    fake_package.AutoExtractor.from_pretrained.assert_not_called()
    fake_package.GLiNER2.from_pretrained.assert_not_called()


@pytest.mark.parametrize("model_id", [None, ""])
def test_missing_model_id(config, fake_package, model_id):
    config["model_id"] = model_id
    with pytest.raises(ModelLoaderError, match="no tiene model_id"):
        load_model(config)
    fake_package.AutoExtractor.from_pretrained.assert_not_called()
    fake_package.GLiNER2.from_pretrained.assert_not_called()


def test_unsupported_architecture(config, fake_package):
    config["architecture"] = "gliner"
    with pytest.raises(ModelLoaderError, match="Arquitectura no soportada"):
        load_model(config)
    fake_package.AutoExtractor.from_pretrained.assert_not_called()
    fake_package.GLiNER2.from_pretrained.assert_not_called()


@pytest.mark.parametrize("device", ["cpu", "cuda:0"])
@pytest.mark.parametrize("fallback", [False, True])
def test_device_forwarded(config, fake_package, device, fallback):
    config["device"] = device
    if fallback:
        del fake_package.AutoExtractor
        loader = fake_package.GLiNER2
    else:
        loader = fake_package.AutoExtractor
    load_model(config)
    loader.from_pretrained.assert_called_once_with(config["model_id"], map_location=device)


def test_default_device(config, fake_package):
    del config["device"]
    load_model(config)
    fake_package.AutoExtractor.from_pretrained.assert_called_once_with(
        config["model_id"], map_location="cpu"
    )


def test_no_autoextractor_and_fallback_fails(config, fake_package):
    del fake_package.AutoExtractor
    fake_package.GLiNER2.from_pretrained.side_effect = RuntimeError("fallback failed")
    with pytest.raises(ModelLoaderError) as exc:
        load_model(config)
    assert "AutoExtractor no está disponible" in str(exc.value)
    assert "fallback failed" in str(exc.value)
