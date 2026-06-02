"""Tests for exporter factory."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest


def _make_config(enabled=True, etype="otlp", endpoint="http://localhost:4318/v1/traces",
                 public_key="", secret_key=""):
    exporter_cfg = MagicMock()
    exporter_cfg.enabled = enabled
    exporter_cfg.type = etype
    exporter_cfg.endpoint = endpoint
    exporter_cfg.public_key = public_key
    exporter_cfg.secret_key = secret_key
    exporter_cfg.timeout_s = 5.0
    exporter_cfg.max_retries = 3
    exporter_cfg.headers = {}
    config = MagicMock()
    config.exporter = exporter_cfg
    return config


class TestCreateExporter:
    def test_returns_none_when_disabled(self):
        from nanobot.tracing.exporters.factory import create_exporter
        result = create_exporter(_make_config(enabled=False))
        assert result is None

    def test_returns_none_when_exporter_missing(self):
        from nanobot.tracing.exporters.factory import create_exporter
        config = MagicMock()
        config.exporter = None
        assert create_exporter(config) is None

    def test_returns_otlp_exporter_for_otlp_type(self):
        from nanobot.tracing.exporters.factory import create_exporter
        from nanobot.tracing.exporters.otlp_exporter import OtlpExporter
        result = create_exporter(_make_config(etype="otlp"))
        assert isinstance(result, OtlpExporter)

    def test_returns_otlp_exporter_for_default_type(self):
        from nanobot.tracing.exporters.factory import create_exporter
        from nanobot.tracing.exporters.otlp_exporter import OtlpExporter
        result = create_exporter(_make_config(etype=""))
        assert isinstance(result, OtlpExporter)

    def test_otlp_exporter_uses_endpoint(self):
        from nanobot.tracing.exporters.factory import create_exporter
        result = create_exporter(_make_config(
            endpoint="http://phoenix:6006/v1/traces"
        ))
        assert result._endpoint == "http://phoenix:6006/v1/traces"

    def test_returns_langfuse_for_langfuse_type(self):
        import sys

        MockLangfuse = MagicMock()
        MockLangfuse.return_value.trace = MagicMock()
        MockLangfuse.return_value.flush = MagicMock()

        # Ensure the cached module-level _HAS_LANGFUSE is reset
        saved = sys.modules.get("langfuse")
        try:
            sys.modules["langfuse"] = MagicMock(Langfuse=MockLangfuse)
            # Force reimport to pick up mocked langfuse
            import importlib
            from nanobot.tracing.exporters import langfuse_exporter
            importlib.reload(langfuse_exporter)

            from nanobot.tracing.exporters.factory import create_exporter
            from nanobot.tracing.exporters.langfuse_exporter import LangfuseExporter
            result = create_exporter(_make_config(
                etype="langfuse",
                public_key="pk-test",
                secret_key="sk-test",
            ))
            assert isinstance(result, LangfuseExporter)
        finally:
            if saved is not None:
                sys.modules["langfuse"] = saved

