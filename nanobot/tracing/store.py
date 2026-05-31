"""JSONL append-only trace store."""

from __future__ import annotations

import asyncio
import json
from dataclasses import asdict
from pathlib import Path
from typing import Protocol

from nanobot.tracing.models import Span


class TraceStore(Protocol):
    """Shared interface for trace persistence backends."""

    async def write(self, span: Span) -> None: ...


class JsonlTraceStore:
    def __init__(self, path: Path) -> None:
        # If path has no file suffix, treat it as a directory and append default filename
        if not path.suffix:
            path = path / "traces.jsonl"
        self._path = path
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = asyncio.Lock()

    async def write(self, span: Span) -> None:
        line = json.dumps(asdict(span), default=str, ensure_ascii=False) + "\n"
        async with self._lock:
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(line)
