
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field
from app.services.episode_metrics_store import get_episode_summary
from app.services.metrics_store import get_current_simulation_id, get_emissions_history, get_emissions_latest, get_latest_edge_metrics, get_latest_intersection_metrics, get_latest_metrics, get_metrics_history
from app.services.q_learning import LearningParameters
from app.services.rl_metrics_store import get_rl_metrics_history, get_rl_simulation_id
from app.services.simulation_config import get_external_edge_ids, get_simulation_config_status
from app.services.simulation_runner import (
    get_simulation_status,
    start_fixed_baseline,
    start_rl_evaluation,
    start_rl_training,
    start_simulation,
    stop_simulation,
)


class RLRunRequest(BaseModel):
    seed: int = Field(ge=0)


class RLTrainingRequest(RLRunRequest):
    epsilon_decay: float = Field(default=0.995, gt=0, le=1)
    epsilon_min: float = Field(default=0.05, ge=0, le=1)

    def learning_parameters(self) -> LearningParameters:
        if self.epsilon_min > 1.0:
            raise ValueError("epsilon_min cannot exceed epsilon_initial (1.0).")
        return LearningParameters(epsilon_decay=self.epsilon_decay, epsilon_min=self.epsilon_min)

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


@app.post("/api/rl/baseline")
def run_fixed_time_baseline(request: RLRunRequest):
    try:
        return start_fixed_baseline(request.seed)
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.post("/api/rl/train")
def train_rl_policy(request: RLTrainingRequest):
    try:
        return start_rl_training(request.seed, request.learning_parameters())
    except (RuntimeError, ValueError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.post("/api/rl/evaluate")
def evaluate_rl_policy(request: RLRunRequest):
    try:
        return start_rl_evaluation(request.seed)
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.get("/api/rl/metrics/history")
def rl_metrics_history(limit: int | None = Query(default=None, ge=1, le=10_000)):
    snapshots = get_rl_metrics_history(limit)
    return {"simulation_id": get_rl_simulation_id(), "events": snapshots, "count": len(snapshots)}


@app.get("/api/rl/run-summary")
def rl_run_summary(simulation_id: str | None = None):
    return {"summary": get_episode_summary(simulation_id)}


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


@app.get("/api/emissions/latest")
def latest_emissions():
    snapshot = get_emissions_latest()
    if snapshot is None:
        return {"simulation_id": get_current_simulation_id(), "emissions": None, "message": "No CO₂ measurements have been collected yet."}
    return {"simulation_id": snapshot["simulation_id"], "emissions": snapshot}


@app.get("/api/emissions/history")
def emissions_history(limit: int | None = Query(default=None, ge=1, le=10_000)):
    snapshots = get_emissions_history(limit)
    return {"simulation_id": get_current_simulation_id(), "emissions": snapshots, "count": len(snapshots)}
