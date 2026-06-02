"""Metrics API handlers — /api/metrics endpoints."""

from __future__ import annotations

from aiohttp import web

from nanobot.tracing.trace_service import TraceService


def register_metrics_routes(app: web.Application) -> None:
    app.router.add_get("/api/metrics", handle_global_metrics)
    app.router.add_get("/api/metrics/tools", handle_tool_metrics)
    app.router.add_get("/api/metrics/models", handle_model_metrics)
    app.router.add_get("/api/metrics/sessions/{session_key}", handle_session_metrics)
    app.router.add_get("/api/metrics/trends/latency", handle_latency_trend)
    app.router.add_get("/api/metrics/trends/tokens", handle_token_trend)
    app.router.add_get("/api/metrics/trends/success-rate", handle_success_rate_trend)
    app.router.add_get("/api/metrics/memory", handle_memory_metrics)


def _get_engine(request: web.Request):
    service: TraceService = request.app["trace_service"]
    return service.metrics_engine


async def handle_global_metrics(request: web.Request) -> web.Response:
    engine = _get_engine(request)
    time_range = request.query.get("time_range", "all")
    result = await engine.get_global_metrics(time_range)
    return web.json_response(result)


async def handle_tool_metrics(request: web.Request) -> web.Response:
    engine = _get_engine(request)
    time_range = request.query.get("time_range", "all")
    result = await engine.get_tool_metrics(time_range)
    return web.json_response(result)


async def handle_model_metrics(request: web.Request) -> web.Response:
    engine = _get_engine(request)
    time_range = request.query.get("time_range", "all")
    result = await engine.get_model_metrics(time_range)
    return web.json_response(result)


async def handle_session_metrics(request: web.Request) -> web.Response:
    engine = _get_engine(request)
    session_key = request.match_info["session_key"]
    result = await engine.get_session_metrics(session_key)
    if result is None:
        return web.json_response({"error": "not found"}, status=404)
    return web.json_response(result)


async def handle_latency_trend(request: web.Request) -> web.Response:
    engine = _get_engine(request)
    time_range = request.query.get("time_range", "24h")
    result = await engine.get_latency_trend(time_range)
    return web.json_response(result)


async def handle_token_trend(request: web.Request) -> web.Response:
    engine = _get_engine(request)
    time_range = request.query.get("time_range", "24h")
    result = await engine.get_token_trend(time_range)
    return web.json_response(result)


async def handle_success_rate_trend(request: web.Request) -> web.Response:
    engine = _get_engine(request)
    time_range = request.query.get("time_range", "24h")
    result = await engine.get_success_rate_trend(time_range)
    return web.json_response(result)


async def handle_memory_metrics(request: web.Request) -> web.Response:
    engine = _get_engine(request)
    time_range = request.query.get("time_range", "all")
    result = await engine.get_memory_metrics(time_range)
    return web.json_response(result)
