"""Trace inspection API for the observability platform."""

from __future__ import annotations

from aiohttp import web

from nanobot.tracing.trace_service import TraceService


async def handle_list_traces(request: web.Request) -> web.Response:
    service: TraceService = request.app["trace_service"]
    limit = max(1, min(1000, int(request.query.get("limit", 100))))
    offset = max(0, int(request.query.get("offset", 0)))
    result = await service.list_traces(limit=limit, offset=offset)
    return web.json_response(result)


async def handle_get_trace_graph(request: web.Request) -> web.Response:
    service: TraceService = request.app["trace_service"]
    graph = await service.get_graph(request.match_info["trace_id"])
    if graph is None:
        return web.json_response({"error": "not found"}, status=404)
    return web.json_response(graph)


async def handle_get_trace(request: web.Request) -> web.Response:
    service: TraceService = request.app["trace_service"]
    tree = await service.get_trace(request.match_info["trace_id"])
    if tree is None:
        return web.json_response({"error": "not found"}, status=404)
    return web.json_response(tree)


async def handle_get_trace_timeline(request: web.Request) -> web.Response:
    service: TraceService = request.app["trace_service"]
    timeline = await service.get_timeline(request.match_info["trace_id"])
    if timeline is None:
        return web.json_response({"error": "not found"}, status=404)
    return web.json_response(timeline)


def register_trace_routes(app: web.Application, service: TraceService) -> None:
    app["trace_service"] = service
    app.router.add_get("/api/traces", handle_list_traces)
    app.router.add_get("/api/traces/{trace_id}/graph", handle_get_trace_graph)
    app.router.add_get("/api/traces/{trace_id}/timeline", handle_get_trace_timeline)
    app.router.add_get("/api/traces/{trace_id}", handle_get_trace)
