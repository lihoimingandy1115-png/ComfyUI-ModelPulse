"""PromptServer HTTP routes for ComfyUI-ModelPulse."""

from __future__ import annotations

from aiohttp import web

from .hooks import _sample_vram
from .state import STATE


def register_routes() -> None:
    try:
        from server import PromptServer
    except ImportError:
        return

    ps = getattr(PromptServer, "instance", None)
    if ps is None or getattr(ps, "_modelpulse_routes", False):
        return

    routes = ps.routes

    @routes.get("/modelpulse/snapshot")
    async def get_snapshot(_request: web.Request) -> web.Response:
        STATE.update_vram(_sample_vram())
        return web.json_response(STATE.snapshot())

    @routes.get("/modelpulse/status")
    async def get_status(_request: web.Request) -> web.Response:
        snap = STATE.snapshot()
        return web.json_response({
            "enabled": snap["enabled"],
            "status": snap["status"],
            "current_node_class": snap["current_node_class"],
            "current_node_stage": snap["current_node_stage"],
            "step": snap["active_sample"]["step"],
            "total_steps": snap["active_sample"]["total_steps"],
            "vram": snap["vram"],
        })

    @routes.post("/modelpulse/toggle")
    async def post_toggle(request: web.Request) -> web.Response:
        body = {}
        try:
            body = await request.json()
        except Exception:
            pass
        enabled = body.get("enabled", not STATE.enabled)
        return web.json_response(STATE.set_enabled(bool(enabled)))

    @routes.post("/modelpulse/clear")
    async def post_clear(_request: web.Request) -> web.Response:
        return web.json_response(STATE.clear())

    ps._modelpulse_routes = True
