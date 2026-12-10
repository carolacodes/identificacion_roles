from __future__ import annotations

import unittest

from extraccion_texto_solicitud.anchoring import anchor_to_ocr
from extraccion_texto_solicitud.models import AnchorConfig
from extraccion_texto_solicitud.program import strip_dspy_markers


class TestStripDspyMarkers(unittest.TestCase):
    def test_strips_leading_and_completed_markers(self) -> None:
        raw = "[[ ## texto_solicitud ## ]] se solicita informar saldo [[ ## completed ## ]]"
        self.assertEqual(strip_dspy_markers(raw), "se solicita informar saldo")

    def test_strips_inline_markers(self) -> None:
        raw = "informar saldo [[ ## extra_field ## ]] de los ultimos 6 meses"
        self.assertEqual(strip_dspy_markers(raw), "informar saldo  de los ultimos 6 meses")

    def test_empty_string(self) -> None:
        self.assertEqual(strip_dspy_markers(""), "")


class TestAnchorToOcr(unittest.TestCase):
    def test_exact_substring_match(self) -> None:
        ocr = "OFICIO. Tengo el agrado de dirigirme a Ud. para que informe si el actor posee cuenta. Saludo atte."
        pred = "para que informe si el actor posee cuenta."
        res = anchor_to_ocr(pred, ocr)

        self.assertTrue(res.es_exacto)
        self.assertEqual(res.score_similitud, 100.0)
        self.assertEqual(res.aligned_text, pred)
        self.assertEqual(ocr[res.span_inicio : res.span_fin], pred)

    def test_whitespace_insensitive_match(self) -> None:
        ocr = "Autos caratulados.\nPara que   informe\nsi el demandado\tposee saldo.\nFin."
        pred = "Para que informe si el demandado posee saldo."
        res = anchor_to_ocr(pred, ocr)

        self.assertTrue(res.es_exacto)
        self.assertEqual(res.score_similitud, 100.0)
        self.assertEqual(
            ocr[res.span_inicio : res.span_fin],
            "Para que   informe\nsi el demandado\tposee saldo.",
        )

    def test_head_tail_anchoring_survives_internal_page_footer(self) -> None:
        head_part = (
            "se solicita a la entidad bancaria que informe de manera detallada los movimientos "
            "historicos correspondientes a la cuenta corriente del demandado Juan Perez DNI 20.111.222 "
        )
        page_noise = "\n--- PAGINA 2 DE 4 - PODER JUDICIAL DE LA NACION - EXPTE 12345/2025 ---\n"
        tail_part = (
            "durante el periodo comprendido entre enero de 2024 y diciembre de 2025 inclusive, "
            "indicando saldos diarios, transferencias recibidas y titularidad completa."
        )
        ocr = f"Encabezado judicial.\n{head_part}{page_noise}{tail_part}\nSin otro particular."
        pred = f"{head_part}{tail_part}"

        res = anchor_to_ocr(pred, ocr, AnchorConfig(min_score=75.0))
        self.assertFalse(res.es_exacto)
        self.assertGreaterEqual(res.score_similitud, 75.0)
        self.assertIsNotNone(res.span_inicio)
        self.assertIsNotNone(res.span_fin)
        self.assertTrue(res.aligned_text.startswith("se solicita a la entidad bancaria"))
        self.assertTrue(res.aligned_text.endswith("titularidad completa."))

    def test_fuzzy_fallback_does_not_cut_mid_word(self) -> None:
        ocr = "Texto previo. Solicito informar movimientos bancarios del titular Juan Carlos Gomez. Texto posterior."
        pred = "Solicito informar movimiento bancario del titular Juan Carlos Gomez"
        res = anchor_to_ocr(pred, ocr, AnchorConfig(min_score=70.0))

        self.assertIsNotNone(res.span_inicio)
        self.assertIsNotNone(res.span_fin)
        self.assertTrue(res.aligned_text.startswith("Solicito"))
        self.assertTrue(res.aligned_text.endswith("Gomez"))

    def test_low_similarity_returns_unanchored(self) -> None:
        ocr = "Oficio dirigido al registro civil solicitando partida de nacimiento."
        pred = "embargo preventivo sobre inmueble rural en Cordoba"
        res = anchor_to_ocr(pred, ocr, AnchorConfig(min_score=80.0))

        self.assertFalse(res.es_exacto)
        self.assertIsNone(res.span_inicio)
        self.assertIsNone(res.span_fin)
        self.assertEqual(res.score_similitud, 0.0)
        self.assertEqual(res.aligned_text, pred)

    def test_empty_inputs(self) -> None:
        res = anchor_to_ocr("", "algun texto")
        self.assertEqual(res.aligned_text, "")
        self.assertIsNone(res.span_inicio)


if __name__ == "__main__":
    unittest.main()
