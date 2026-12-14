from contextlib import asynccontextmanager
from datetime import datetime
import json
import logging
import threading
from typing import Annotated, Literal
from time import monotonic, perf_counter

from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from src import live
from src.config import REGISTRY
from src.features import NAMES
from src.service import Service

Mode = Literal["replay", "live"]
logger = logging.getLogger("uvicorn.error")
# How often a running server re-checks the active-model pointer. A daily retrain promotes a
# new version; within this many seconds any running instance swaps it in with no restart, so
# everyone using the system sees the newest model automatically.
RELOAD_SECONDS = 15


class Prediction(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    origin: datetime | None = None
    features: dict[str, float] | None = None


class Workload(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    energy_kwh: float = Field(gt=0)
    power_kw: float = Field(gt=0)
    earliest: datetime
    deadline: datetime
    max_duration: float | None = Field(default=None, gt=0)
    mode: Mode = "replay"
    origin: datetime | None = None
    expected_forecast_origin: datetime | None = None


def create_app(root=REGISTRY):
    guard = threading.Lock()

    def load():
        try:
            grid = Service(root)
            return grid, grid.manifest["version"]
        except (FileNotFoundError, ValueError, OSError) as exc:
            logger.error(json.dumps({"event": "release_unavailable", "reason": str(exc)}))
            return None, None

    def pointer_version():
        try:
            return json.loads((root / "active.json").read_text())["version"]
        except (OSError, ValueError, KeyError):
            return None

    @asynccontextmanager
    async def lifespan(app):
        app.state.grid, app.state.version = load()
        app.state.checked = monotonic()
        yield

    app = FastAPI(
        title="GridShift AI",
        version="1.0",
        lifespan=lifespan,
        description="Great Britain carbon intensity forecasting and workload scheduling. All times are UTC.",
    )
    # Defaults so the app also works on serverless platforms that do not run ASGI lifespan
    # events (e.g. Vercel): the first request then loads the model lazily via service().
    app.state.grid = None
    app.state.version = None
    app.state.checked = 0.0

    def service():
        with guard:
            due = monotonic() - app.state.checked >= RELOAD_SECONDS
            if due or app.state.grid is None:
                app.state.checked = monotonic()
                latest = pointer_version()
                if app.state.grid is None or (latest and latest != app.state.version):
                    grid, version = load()
                    if grid is not None and version != app.state.version:
                        app.state.grid, app.state.version = grid, version
                        logger.info(json.dumps({"event": "model_reloaded", "version": version}))
                    elif grid is not None:
                        app.state.grid = grid
            grid = app.state.grid
        if grid is None:
            raise HTTPException(503, "No readable accepted model version")
        return grid

    Grid = Annotated[Service, Depends(service)]

    @app.exception_handler(ValueError)
    async def invalid(request, exc):
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.middleware("http")
    async def audit_request(request: Request, call_next):
        t = perf_counter()
        response = await call_next(request)
        logger.info(
            json.dumps(
                {
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "duration_ms": round(1000 * (perf_counter() - t), 1),
                }
            )
        )
        return response

    @app.get("/health")
    def health(grid: Grid):
        return {"status": "ready", "version": grid.manifest["version"]}

    @app.get("/models")
    def models(grid: Grid):
        return {**grid.manifest, "feature_names": NAMES, "category_thresholds": grid.models["thresholds"]}

    @app.get("/grid/current")
    def current(grid: Grid, mode: Mode = "replay", origin: datetime | None = None):
        return grid.current(mode, origin)

    @app.get("/grid/history")
    def history(grid: Grid, hours: int = Query(168, ge=1, le=8784), end: datetime | None = None):
        return grid.history(hours, end)

    @app.get("/grid/official")
    def official(grid: Grid, kind: Literal["current", "forecast"] = "current"):
        try:
            return grid.cached("official-" + kind, lambda: live.official(kind))
        except ValueError as exc:
            raise HTTPException(503, str(exc)) from exc

    @app.get("/forecast")
    def forecast(grid: Grid, mode: Mode = "replay", origin: datetime | None = None):
        return grid.forecast(mode, origin)

    @app.get("/metrics")
    def metrics(grid: Grid):
        return grid.metrics

    @app.get("/monitoring")
    def monitoring(grid: Grid, mode: Mode = "replay"):
        return grid.monitoring(mode)

    @app.get("/analytics/{kind}")
    def analytics(kind: Literal["clusters", "associations", "pca"], grid: Grid):
        return grid.analytics[kind]

    @app.get("/recommend/analogs")
    def analogs(grid: Grid, origin: datetime | None = None, mode: Mode = "replay"):
        return grid.analogs(origin, mode)

    @app.post("/predict/classification")
    def classification(payload: Prediction, grid: Grid):
        r = grid.prediction(payload.features, payload.origin)
        return {k: r[k] for k in ("category", "probabilities", "version")}

    @app.post("/predict/regression")
    def regression(payload: Prediction, grid: Grid):
        r = grid.prediction(payload.features, payload.origin)
        return {"intensity": r["intensity"], "unit": "gCO2/kWh", "version": r["version"]}

    @app.post("/recommend/schedule")
    def recommend(payload: Workload, grid: Grid):
        return grid.recommend(**payload.model_dump())

    @app.post("/predict/batch")
    async def batch(grid: Grid, file: UploadFile = File(...)):
        data = await file.read(1_000_001)
        if len(data) > 1_000_000:
            raise HTTPException(413, "CSV exceeds 1 MB")
        return {"predictions": grid.batch(data)}

    return app


app = create_app()
