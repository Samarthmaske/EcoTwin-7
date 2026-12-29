
import asyncio
import os

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from app.services.metrics_store import (
    get_current_simulation_id,
    get_latest_edge_metrics,
    get_latest_intersection_metrics,
    get_latest_metrics,
    get_latest_tick,
    get_metrics_history,
)
from app.services.simulation_config import get_external_edge_ids, get_simulation_config_status
from app.services.simulation_runner import get_simulation_status, start_simulation, stop_simulation

app = FastAPI(
    title="EcoTwin API",
    description="Backend API for Urban Traffic and Carbon Monitoring",
    version="1.0.0"
)

@app.get("/")
def home():
    return {
        "message": "Welcome to EcoTwin Backend!",
        "status": "Running"
    }

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "project": "EcoTwin"
    }


@app.get("/api/simulation/config")
def simulation_config():
    return get_simulation_config_status()


@app.post("/api/simulation/run")
def run_simulation():
    try:
        return start_simulation()
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.get("/api/simulation/status")
def simulation_status():
    return get_simulation_status()


@app.post("/api/simulation/stop")
def stop_running_simulation():
    return stop_simulation()


@app.get("/api/metrics/latest")
def latest_metrics():
    snapshot = get_latest_metrics()
    if snapshot is None:
        return {"simulation_id": get_current_simulation_id(), "metrics": None, "message": "No metrics have been collected yet."}
    return {"simulation_id": snapshot.get("simulation_id"), "metrics": snapshot}


@app.get("/api/metrics/history")
def metrics_history(limit: int | None = Query(default=None, ge=1, le=10_000)):
    snapshots = get_metrics_history(limit)
    return {"simulation_id": get_current_simulation_id(), "metrics": snapshots, "count": len(snapshots)}


@app.get("/api/traffic/edges/latest")
def latest_edge_metrics():
    snapshot = get_latest_edge_metrics()
    if snapshot is None:
        return {
            "simulation_id": get_current_simulation_id(),
            "edge_ids": list(get_external_edge_ids()),
            "metrics": None,
            "message": "No edge metrics have been collected yet.",
        }
    return {
        "simulation_id": snapshot.get("simulation_id"),
        "edge_ids": list(get_external_edge_ids()),
        "metrics": snapshot,
    }


@app.get("/api/intersections/latest")
def latest_intersection_metrics():
    snapshot = get_latest_intersection_metrics()
    if snapshot is None:
        return {
            "simulation_id": get_current_simulation_id(),
            "metrics": None,
            "message": "No intersection metrics have been collected yet.",
        }
    return {"simulation_id": snapshot.get("simulation_id"), "metrics": snapshot}


@app.websocket("/ws/simulation")
async def simulation_stream(websocket: WebSocket):
    """Stream canonical live simulation ticks (vehicles, CO2 grid, signals) over WebSocket."""
    await websocket.accept()
    try:
        interval_s = max(0.1, float(os.environ.get("ECOTWIN_WS_INTERVAL_S", "1.0")))
    except (TypeError, ValueError):
        interval_s = 1.0

    last_sent_step: int | None = None
    try:
        while True:
            tick = get_latest_tick()
            if tick is not None and tick.get("step") != last_sent_step:
                await websocket.send_json(tick)
                last_sent_step = tick.get("step")
            await asyncio.sleep(interval_s)
    except WebSocketDisconnect:
        return
