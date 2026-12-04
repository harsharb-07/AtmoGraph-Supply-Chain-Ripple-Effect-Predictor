"""Supply chain graph and news monitoring API."""

import asyncio
import os
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from neo4j.exceptions import DriverError, Neo4jError
from pydantic import BaseModel

from .api import poll, router
from .database import configure, database_name, open_driver, read_network
from .monitor import Monitor
from .ml.api import router as predictions_router
from .network import FacilityIdentity, Lane, load_sample
from .sec_graph import DEFAULT_CSV, load_sec_snapshot


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.source = configure()
    app.state.driver = open_driver() if app.state.source == "neo4j" else None
    app.state.sec_snapshot = None
    app.state.sec_ticker = None
    app.state.sec_monitor = None
    if app.state.source == "sec":
        path = Path(os.getenv("ATMOGRAPH_SEC_CSV") or DEFAULT_CSV)
        snapshot = load_sec_snapshot(path)
        ticker = os.getenv("ATMOGRAPH_SEC_TICKER", "LAC").strip().upper()
        app.state.sec_snapshot = snapshot
        app.state.sec_ticker = ticker
        app.state.monitor = Monitor(sec_graph=snapshot.network(ticker))

        @lru_cache(maxsize=16)
        def sec_monitor(symbol):
            return Monitor(sec_graph=snapshot.network(symbol), isolate_ledger=True)

        app.state.sec_monitor = sec_monitor
    else:
        app.state.monitor = Monitor(app.state.driver)
    stop = asyncio.Event()
    interval = int(os.getenv("GDELT_INTERVAL_SECONDS", "0"))
    if interval and interval < 60:
        raise ValueError("GDELT_INTERVAL_SECONDS must be zero or at least 60")
    task = asyncio.create_task(poll(app.state.monitor, interval, stop)) if interval else None
    try:
        yield
    finally:
        stop.set()
        if task:
            await task
        if app.state.driver:
            app.state.driver.close()


app = FastAPI(title="AtmoGraph", version="0.3.0", lifespan=lifespan)
app.include_router(router)
app.include_router(predictions_router)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5174", "http://127.0.0.1:5174"],
                   allow_methods=["GET", "POST"], allow_headers=["Content-Type"])


@app.exception_handler(DriverError)
@app.exception_handler(Neo4jError)
async def unavailable(request, exc):
    return JSONResponse(status_code=503, content={"detail": "Aura unavailable. Check connectivity and permissions."})


@app.get("/api/health")
def health():
    """Report API liveness and configured source. The network route reads the data."""
    return {"status": "ok", "source": app.state.source}


class NetworkResponse(BaseModel):
    nodes: list[FacilityIdentity]
    edges: list[Lane]
    source: str


@app.get("/api/network", response_model=NetworkResponse)
def network():
    if app.state.driver is None:
        graph = load_sample()
    else:
        try:
            with app.state.driver.session(database=database_name()) as session:
                graph = session.execute_read(read_network)
        except (DriverError, Neo4jError):
            raise HTTPException(503, "Aura is unavailable. Check the instance and API configuration.") from None
    return NetworkResponse(**graph.model_dump(), source="neo4j" if app.state.driver else "sample")
