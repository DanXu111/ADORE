"""Trace inspection API for the observability platform."""

from __future__ import annotations

from aiohttp import web

from nanobot.tracing.repository import TraceRepository
from nanobot.tracing.timeline import TimelineBuilder


async def handle_list_traces(request: web.Request) -> web.Response:
    repo: TraceRepository = request.app["trace_repo"]
    limit = max(1, min(1000, int(request.query.get("limit", 100))))
    offset = max(0, int(request.query.get("offset", 0)))
    total = await repo.count_traces()
    items = await repo.list_recent_traces(limit=limit, offset=offset)
    return web.json_response({"total": total, "items": items})


async def handle_get_trace(request: web.Request) -> web.Response:
    repo: TraceRepository = request.app["trace_repo"]
    tree = await repo.get_trace_tree(request.match_info["trace_id"])
    if tree is None:
        return web.json_response({"error": "not found"}, status=404)
    return web.json_response(tree)


async def handle_get_trace_timeline(request: web.Request) -> web.Response:
    repo: TraceRepository = request.app["trace_repo"]
    tree = await repo.get_trace_tree(request.match_info["trace_id"])
    if tree is None:
        return web.json_response({"error": "not found"}, status=404)
    builder: TimelineBuilder = request.app["timeline_builder"]
    return web.json_response(builder.build(tree))


def register_trace_routes(app: web.Application, repo: TraceRepository) -> None:
    app["trace_repo"] = repo
    app["timeline_builder"] = TimelineBuilder()
    app.router.add_get("/api/traces", handle_list_traces)
    app.router.add_get("/api/traces/{trace_id}", handle_get_trace)
    app.router.add_get("/api/traces/{trace_id}/timeline", handle_get_trace_timeline)
