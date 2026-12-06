"""FastAPI application: REST + SSE, consistent error bodies, optional static frontend."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from devfactory import TAGLINE, __version__
from devfactory.api import routes
from devfactory.api.deps import orchestrator, recover_interrupted_runs
from devfactory.core.exceptions import (
    CassetteMissError,
    ConfigurationError,
    DevFactoryError,
    SecurityError,
)
from devfactory.utils.paths import resource_path


@asynccontextmanager
async def lifespan(_app: FastAPI):
    orchestrator()
    recover_interrupted_runs()
    yield


app = FastAPI(title="DEVFACTORY API", version=__version__, description=TAGLINE, lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(DevFactoryError)
async def devfactory_error(_req: Request, exc: DevFactoryError):
    status = 400
    if isinstance(exc, SecurityError):
        status = 403
    elif isinstance(exc, ConfigurationError | CassetteMissError):
        status = 422
    return JSONResponse(status_code=status, content=exc.to_dict())


for r in (routes.system, routes.repos, routes.runs, routes.tasks, routes.reports):
    app.include_router(r)

_dist = resource_path("frontend", "dist")
if _dist.is_dir():
    app.mount("/assets", StaticFiles(directory=_dist / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"error": "NotFound", "message": full_path})
        return FileResponse(_dist / "index.html")
