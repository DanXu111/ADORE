"""Exporter factory — creates exporter from ObservabilityConfig."""

from __future__ import annotations


def create_exporter(config):
    """Create an exporter from config.exporter settings.

    Returns None if exporter is not enabled.
    """
    exporter_cfg = getattr(config, "exporter", None)
    if exporter_cfg is None or not getattr(exporter_cfg, "enabled", False):
        return None

    etype = getattr(exporter_cfg, "type", "otlp") or "otlp"

    if etype == "langfuse":
        from nanobot.tracing.exporters.langfuse_exporter import LangfuseExporter

        return LangfuseExporter(
            public_key=getattr(exporter_cfg, "public_key", "") or "",
            secret_key=getattr(exporter_cfg, "secret_key", "") or "",
            host=getattr(exporter_cfg, "endpoint", "https://cloud.langfuse.com") or "https://cloud.langfuse.com",
        )

    # Default: OTLP
    from nanobot.tracing.exporters.otlp_exporter import OtlpExporter

    return OtlpExporter(
        endpoint=getattr(exporter_cfg, "endpoint", "http://localhost:4318/v1/traces"),
        timeout_s=getattr(exporter_cfg, "timeout_s", 5.0),
        max_retries=getattr(exporter_cfg, "max_retries", 3),
        headers=getattr(exporter_cfg, "headers", {}) or {},
    )
