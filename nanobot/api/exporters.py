"""Exporter status API for the observability platform."""

from __future__ import annotations

from aiohttp import web


def register_exporter_routes(app: web.Application) -> None:
    app.router.add_get("/api/exporters", handle_exporter_status)


async def handle_exporter_status(request: web.Request) -> web.Response:
    exporter = request.app.get("exporter")
    if exporter is None:
        return web.json_response({"status": "disabled"})
    metrics = exporter.metrics.snapshot()
    config = {
        "type": type(exporter).__name__,
    }
    endpoint = getattr(exporter, "_endpoint", "")
    if endpoint:
        config["endpoint"] = endpoint
    return web.json_response({
        "status": "enabled",
        "config": config,
        "metrics": metrics,
    })
