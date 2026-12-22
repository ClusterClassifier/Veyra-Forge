"""FastAPI application factory with middleware, OpenAPI metadata, routes, and optional SPA hosting."""

from __future__ import annotations

import logging
import time
import uuid
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.routing import APIRoute
from fastapi.staticfiles import StaticFiles

from api import API_VERSION
from api.exceptions import register_exception_handlers
from api.lifecycle import APIConfig, build_lifespan
from api.routes import (
    actuators,
    appliances,
    commands,
    diagnostics,
    electrical,
    events,
    faults,
    health,
    infrastructure,
    persistence,
    sensors,
    simulation,
    state,
)

_logger = logging.getLogger("veyra_forge.api")


def _unique_id(route: APIRoute) -> str:
    tag = route.tags[0] if route.tags else "api"
    return f"{tag}_{route.name}"


def create_app(config: Optional[APIConfig] = None) -> FastAPI:
    cfg = config or APIConfig.load()

    app = FastAPI(
        title="Veyra Forge API",
        version=API_VERSION,
        description="Deterministic Electrical & Appliance Simulation Web API",
        lifespan=build_lifespan(cfg),
        generate_unique_id_function=_unique_id,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_correlation_middleware(request: Request, call_next):
        rid = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = rid
        t0 = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        response.headers["X-Request-ID"] = rid
        _logger.debug("%s %s -> %s (%.2fms)", request.method, request.url.path, response.status_code, elapsed_ms)
        return response

    register_exception_handlers(app)

    for router in (
        health.router,
        state.router,
        simulation.router,
        commands.router,
        infrastructure.router,
        appliances.router,
        sensors.router,
        actuators.router,
        faults.router,
        electrical.router,
        events.router,
        persistence.router,
        diagnostics.router,
    ):
        app.include_router(router)

    if cfg.serve_frontend:
        dist_dir = Path(cfg.frontend_dist_dir).resolve()
        index_html = dist_dir / "index.html"
        assets_dir = dist_dir / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        async def spa_fallback(full_path: str):
            if full_path.startswith("api/") or full_path.startswith("ws/"):
                return JSONResponse(status_code=404, content={"error_code": "NOT_FOUND", "message": "Endpoint not found"})
            candidate = (dist_dir / full_path).resolve()
            if full_path and candidate.is_file() and str(candidate).startswith(str(dist_dir)):
                return FileResponse(str(candidate))
            if index_html.exists():
                return FileResponse(str(index_html))
            return JSONResponse(status_code=404, content={"error_code": "SPA_NOT_BUILT", "message": "Run scripts/build_frontend.py first"})

    return app
