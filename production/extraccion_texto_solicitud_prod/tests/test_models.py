from __future__ import annotations

import os
import tempfile
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path
from unittest import mock

from extraccion_texto_solicitud.config import load_config_from_env
from extraccion_texto_solicitud.models import AnchorConfig, ExtractorConfig


class TestModelsAndConfig(unittest.TestCase):
    def test_api_base_and_model_normalization_for_local_server(self) -> None:
        cfg = ExtractorConfig(
            llm_api_base="http://127.0.0.1:1234/",
            llm_model="qwen/qwen3.5-9b",
        )
        self.assertEqual(cfg.normalized_api_base, "http://127.0.0.1:1234/v1")
        self.assertEqual(cfg.normalized_model, "openai/qwen/qwen3.5-9b")

    def test_cloud_provider_keeps_model_without_prefix_injection(self) -> None:
        cfg = ExtractorConfig(
            llm_api_base=None,
            llm_model="gpt-4o-mini",
        )
        self.assertIsNone(cfg.normalized_api_base)
        self.assertEqual(cfg.normalized_model, "gpt-4o-mini")

    def test_known_prefix_is_not_duplicated(self) -> None:
        cfg = ExtractorConfig(
            llm_api_base="http://localhost:1234/v1",
            llm_model="openai/qwen3.5-9b",
        )
        self.assertEqual(cfg.normalized_model, "openai/qwen3.5-9b")

    def test_config_is_immutable(self) -> None:
        cfg = ExtractorConfig(llm_model="gpt-4o-mini")
        with self.assertRaises(FrozenInstanceError):
            cfg.llm_model = "otro-modelo"  # type: ignore[misc]

    def test_invalid_values_raise_value_error(self) -> None:
        with self.assertRaises(ValueError):
            ExtractorConfig(llm_model="   ")
        with self.assertRaises(ValueError):
            ExtractorConfig(llm_model="gpt-4o-mini", llm_temperature=-0.1)
        with self.assertRaises(ValueError):
            ExtractorConfig(llm_model="gpt-4o-mini", llm_max_tokens=0)
        with self.assertRaises(ValueError):
            ExtractorConfig(llm_model="gpt-4o-mini", request_delay_seconds=-1.0)
        with self.assertRaises(ValueError):
            AnchorConfig(min_score=101.0)
        with self.assertRaises(ValueError):
            AnchorConfig(anchor_len=0)

    def test_load_config_from_env_resolves_relative_json_against_env_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            custom_json = tmp_path / "custom_opt.json"
            custom_json.write_text("{}", encoding="utf-8")

            env_file = tmp_path / ".env"
            env_file.write_text(
                "LLM_API_BASE=http://localhost:9999\n"
                "LLM_API_KEY=test-key\n"
                "LLM_MODEL=my-model\n"
                "OPTIMIZED_JSON_PATH=custom_opt.json\n"
                "FUZZY_ANCHOR_MIN_SCORE=82.5\n",
                encoding="utf-8",
            )

            cfg = load_config_from_env(env_file=env_file)
            self.assertEqual(cfg.normalized_api_base, "http://localhost:9999/v1")
            self.assertEqual(cfg.normalized_model, "openai/my-model")
            self.assertEqual(cfg.optimized_json_path, custom_json)
            self.assertEqual(cfg.anchor.min_score, 82.5)

    def test_load_config_discovers_cwd_env_automatically(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            (tmp_path / ".env").write_text(
                "LLM_API_KEY=sk-test\n"
                "LLM_MODEL=gpt-4o-mini\n",
                encoding="utf-8",
            )

            original_cwd = Path.cwd()
            try:
                os.chdir(tmp_path)
                with mock.patch.dict(os.environ, {}, clear=True):
                    cfg = load_config_from_env()
                self.assertEqual(cfg.llm_model, "gpt-4o-mini")
                self.assertEqual(cfg.llm_api_key, "sk-test")
                self.assertIsNone(cfg.normalized_api_base)
            finally:
                os.chdir(original_cwd)

    def test_load_config_fails_fast_when_llm_model_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            original_cwd = Path.cwd()
            try:
                os.chdir(tmpdir)
                with mock.patch.dict(os.environ, {}, clear=True):
                    with self.assertRaises(ValueError):
                        load_config_from_env()
            finally:
                os.chdir(original_cwd)

    def test_explicit_missing_env_file_raises_file_not_found(self) -> None:
        with self.assertRaises(FileNotFoundError):
            load_config_from_env(env_file=Path("no_existe.env"))


if __name__ == "__main__":
    unittest.main()
