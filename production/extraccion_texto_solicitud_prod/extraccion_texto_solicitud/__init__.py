"""
extraccion_texto_solicitud: format-agnostic judicial request extraction via DSPy.

Usage:
    from extraccion_texto_solicitud import SolicitudExtractor, ExtractorConfig

    config = ExtractorConfig(
        llm_model="qwen/qwen3.5-9b",
        llm_api_base="http://127.0.0.1:1234/v1",
        llm_api_key="lm-studio",
        optimized_json_path="ruta/a/optimize.json",
    )
    extractor = SolicitudExtractor(config=config)
    resultado = extractor.extract(texto_oficio)
"""
from .config import load_config_from_env
from .extractor import SolicitudExtractor
from .models import AnchorConfig, AnchorResult, ExtractionResult, ExtractorConfig

__all__ = [
    "SolicitudExtractor",
    "ExtractorConfig",
    "AnchorConfig",
    "AnchorResult",
    "ExtractionResult",
    "load_config_from_env",
]
__version__ = "1.0.0"
