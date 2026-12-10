from __future__ import annotations

import json
import tempfile
import types
import unittest
from pathlib import Path
from typing import Iterator

import dspy

from extraccion_texto_solicitud import (
    ExtractionResult,
    ExtractorConfig,
    SolicitudExtractor,
)
from extraccion_texto_solicitud.program import load_optimized_program


class _FakeLM:
    def __init__(self, prompt_tokens: int = 120, completion_tokens: int = 30) -> None:
        self.history = [
            {
                "usage": {
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": prompt_tokens + completion_tokens,
                }
            }
        ]


class _FakeProgram:
    def __init__(self, response_text: str) -> None:
        self._response_text = response_text
        self.seen_contexts: list[object] = []

    def predictor(self, oficio: str) -> types.SimpleNamespace:
        self.seen_contexts.append(dspy.settings.lm)
        return types.SimpleNamespace(texto_solicitud=self._response_text)


class TestSolicitudExtractor(unittest.TestCase):
    def test_extract_exact_and_strips_dspy_markers(self) -> None:
        oficio = "Juzgado 1. Se solicita informar saldo de cuenta 12345. Atte."
        fake_lm = _FakeLM(prompt_tokens=100, completion_tokens=25)
        fake_prog = _FakeProgram(
            "[[ ## texto_solicitud ## ]] Se solicita informar saldo de cuenta 12345. [[ ## completed ## ]]"
        )

        extractor = SolicitudExtractor(lm=fake_lm, program=fake_prog)
        res = extractor.extract(oficio, anchor=True)

        self.assertIsInstance(res, ExtractionResult)
        self.assertEqual(res.texto_solicitud, "Se solicita informar saldo de cuenta 12345.")
        self.assertTrue(res.es_exacto)
        self.assertEqual(res.score_similitud, 100.0)
        self.assertEqual(oficio[res.span_inicio : res.span_fin], res.texto_solicitud)
        self.assertEqual(res.prompt_tokens, 100)
        self.assertEqual(res.completion_tokens, 25)
        self.assertEqual(res.total_tokens, 125)
        self.assertEqual(res.to_dict()["texto_solicitud"], res.texto_solicitud)

    def test_dspy_context_does_not_mutate_global_lm(self) -> None:
        previous_global_lm = dspy.settings.lm
        fake_lm = _FakeLM()
        fake_prog = _FakeProgram("informar saldo")

        extractor = SolicitudExtractor(lm=fake_lm, program=fake_prog)
        extractor.extract("Se solicita informar saldo.")

        self.assertEqual(fake_prog.seen_contexts, [fake_lm])
        self.assertIs(dspy.settings.lm, previous_global_lm)

    def test_extract_without_anchor_does_not_fake_exact_match(self) -> None:
        fake_lm = _FakeLM()
        fake_prog = _FakeProgram("resumen libre no presente")

        extractor = SolicitudExtractor(lm=fake_lm, program=fake_prog)
        res = extractor.extract("Oficio original.", anchor=False)

        self.assertEqual(res.texto_solicitud, "resumen libre no presente")
        self.assertIsNone(res.span_inicio)
        self.assertIsNone(res.span_fin)
        self.assertEqual(res.score_similitud, 0.0)
        self.assertFalse(res.es_exacto)

    def test_empty_or_none_input_skips_llm(self) -> None:
        class _ExplodingProgram:
            def predictor(self, oficio: str) -> None:
                raise AssertionError("LLM should not be called for empty input")

        extractor = SolicitudExtractor(lm=_FakeLM(), program=_ExplodingProgram())
        for empty in ("", "   \n\t ", None):
            res = extractor.extract(empty)
            self.assertEqual(res.texto_solicitud, "")
            self.assertIsNone(res.span_inicio)
            self.assertEqual(res.total_tokens, 0)

    def test_extract_batch_is_lazy_generator(self) -> None:
        fake_prog = _FakeProgram("informar saldo")
        extractor = SolicitudExtractor(lm=_FakeLM(), program=fake_prog)

        batch = extractor.extract_batch(["Doc 1 informar saldo", "Doc 2 informar saldo"])
        self.assertIsInstance(batch, Iterator)
        results = list(batch)
        self.assertEqual(len(results), 2)
        self.assertTrue(all(r.es_exacto for r in results))

    def test_caller_config_is_not_mutated_when_overriding_json_path(self) -> None:
        original_cfg = ExtractorConfig(
            llm_model="gpt-4o-mini",
            optimized_json_path=Path("uno.json"),
        )
        extractor = SolicitudExtractor(
            config=original_cfg,
            json_path=Path("dos.json"),
            lm=_FakeLM(),
            program=_FakeProgram("ok"),
        )
        self.assertEqual(original_cfg.optimized_json_path, Path("uno.json"))
        self.assertEqual(extractor.config.optimized_json_path, Path("dos.json"))

    def test_missing_config_without_injected_lm_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            SolicitudExtractor()

    def test_load_configurable_dspy_json_files(self) -> None:
        minimal_dspy_payload = {
            "predictor": {
                "traces": [],
                "train": [],
                "demos": [
                    {
                        "oficio": "Oficio judicial de ejemplo para que informe saldo.",
                        "texto_solicitud": "para que informe saldo.",
                    }
                ],
                "signature": {
                    "instructions": "Extraer el fragmento de solicitud.",
                    "fields": [
                        {"prefix": "Oficio:", "description": "Texto completo"},
                        {"prefix": "Texto Solicitud:", "description": "Fragmento"},
                    ],
                },
                "lm": None,
            },
            "metadata": {"dependency_versions": {}},
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            custom_json = Path(tmpdir) / "nuevo_optimizado_v2.json"
            custom_json.write_text(json.dumps(minimal_dspy_payload), encoding="utf-8")

            custom_prog = load_optimized_program(custom_json)
            self.assertTrue(hasattr(custom_prog, "predictor"))
            self.assertEqual(len(custom_prog.predictor.demos), 1)

    def test_missing_json_path_without_injected_program_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            SolicitudExtractor(config=ExtractorConfig(llm_model="gpt-4o-mini"), lm=_FakeLM())

    def test_missing_json_raises_file_not_found(self) -> None:
        with self.assertRaises(FileNotFoundError):
            SolicitudExtractor(json_path=Path("no_existe_dspy.json"), lm=_FakeLM())


if __name__ == "__main__":
    unittest.main()
