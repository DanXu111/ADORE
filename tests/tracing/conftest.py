"""Shared fixtures for tracing tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from nanobot.tracing.collector import _collector_var
from nanobot.tracing.context import _span_id_var, _trace_id_var


@pytest.fixture(autouse=True)
def _clean_contextvars():
    """Reset tracing contextvars between tests for isolation."""
    _trace_id_var.set(None)
    _span_id_var.set(None)
    _collector_var.set(None)
    yield


@pytest.fixture
def tmp_workspace(tmp_path: Path) -> Path:
    return tmp_path


@pytest.fixture
def trace_dir(tmp_path: Path) -> Path:
    d = tmp_path / "traces"
    d.mkdir(exist_ok=True)
    return d
