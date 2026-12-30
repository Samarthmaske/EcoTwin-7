"""Thread-safe storage for timestamped SUMO traffic metrics."""

from collections import deque
import threading
from typing import Any


MAX_METRICS_HISTORY = 10_000
_lock = threading.Lock()
_history: deque[dict[str, Any]] = deque(maxlen=MAX_METRICS_HISTORY)
_latest_edge_metrics: dict[str, Any] | None = None
_latest_intersection_metrics: dict[str, Any] | None = None
_emissions_history: deque[dict[str, Any]] = deque(maxlen=MAX_METRICS_HISTORY)
_latest_emissions: dict[str, Any] | None = None
_current_simulation_id: str | None = None


def add_metrics(snapshot: dict[str, Any], simulation_id: str | None = None) -> None:
    """Store a copy of a metrics snapshot as both latest and history."""
    with _lock:
        stored_snapshot = dict(snapshot)
        current_simulation_id = simulation_id or _current_simulation_id
        if current_simulation_id is not None:
            stored_snapshot["simulation_id"] = current_simulation_id
        _history.append(stored_snapshot)


def get_latest_metrics() -> dict[str, Any] | None:
    with _lock:
        return dict(_history[-1]) if _history else None


def get_metrics_history(limit: int | None = None) -> list[dict[str, Any]]:
    with _lock:
        snapshots = list(_history)
        if limit is not None:
            snapshots = snapshots[-limit:]
        return [dict(snapshot) for snapshot in snapshots]


def add_edge_metrics(snapshot: dict[str, Any], simulation_id: str | None = None) -> None:
    """Replace the latest per-edge snapshot without retaining unbounded history."""
    global _latest_edge_metrics
    with _lock:
        _latest_edge_metrics = {
            "simulation_id": simulation_id or _current_simulation_id,
            "simulation_time": snapshot["simulation_time"],
            "edges": [dict(edge) for edge in snapshot["edges"]],
        }


def get_latest_edge_metrics() -> dict[str, Any] | None:
    with _lock:
        if _latest_edge_metrics is None:
            return None
        return {
            "simulation_id": _latest_edge_metrics["simulation_id"],
            "simulation_time": _latest_edge_metrics["simulation_time"],
            "edges": [dict(edge) for edge in _latest_edge_metrics["edges"]],
        }


def add_intersection_metrics(snapshot: dict[str, Any], simulation_id: str | None = None) -> None:
    """Replace the latest intersection snapshot for the active simulation."""
    global _latest_intersection_metrics
    with _lock:
        _latest_intersection_metrics = {
            "simulation_id": simulation_id or _current_simulation_id,
            "simulation_time": snapshot["simulation_time"],
            "intersections": [dict(intersection) for intersection in snapshot["intersections"]],
        }


def get_latest_intersection_metrics() -> dict[str, Any] | None:
    with _lock:
        if _latest_intersection_metrics is None:
            return None
        return {
            "simulation_id": _latest_intersection_metrics["simulation_id"],
            "simulation_time": _latest_intersection_metrics["simulation_time"],
            "intersections": [dict(intersection) for intersection in _latest_intersection_metrics["intersections"]],
        }


def get_current_simulation_id() -> str | None:
    with _lock:
        return _current_simulation_id


def add_emissions(snapshot: dict[str, Any], simulation_id: str) -> None:
    """Store an emissions snapshot and bounded per-run history."""
    global _latest_emissions
    with _lock:
        stored = {**snapshot, "simulation_id": simulation_id}
        _latest_emissions = stored
        _emissions_history.append(stored)


def get_emissions_latest() -> dict[str, Any] | None:
    with _lock:
        return dict(_latest_emissions) if _latest_emissions is not None else None


def get_emissions_history(limit: int | None = None) -> list[dict[str, Any]]:
    with _lock:
        snapshots = list(_emissions_history)
        return [dict(item) for item in (snapshots[-limit:] if limit is not None else snapshots)]


def clear_metrics(simulation_id: str | None = None) -> None:
    """Clear stored snapshots when a new simulation starts."""
    global _latest_edge_metrics, _latest_intersection_metrics, _latest_emissions, _current_simulation_id
    with _lock:
        _history.clear()
        _latest_edge_metrics = None
        _latest_intersection_metrics = None
        _latest_emissions = None
        _emissions_history.clear()
        _current_simulation_id = simulation_id
