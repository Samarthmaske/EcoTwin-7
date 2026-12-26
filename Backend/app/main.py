
from fastapi import FastAPI, HTTPException, Query
from app.services.metrics_store import get_latest_metrics, get_metrics_history
from app.services.simulation_config import get_simulation_config_status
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
        return {"metrics": None, "message": "No metrics have been collected yet."}
    return {"metrics": snapshot}


@app.get("/api/metrics/history")
def metrics_history(limit: int | None = Query(default=None, ge=1, le=10_000)):
    snapshots = get_metrics_history(limit)
    return {"metrics": snapshots, "count": len(snapshots)}
