"""Thread-safe storage for timestamped SUMO traffic metrics."""

from collections import deque
import threading
from typing import Any


MAX_METRICS_HISTORY = 10_000
_lock = threading.Lock()
_history: deque[dict[str, Any]] = deque(maxlen=MAX_METRICS_HISTORY)


def add_metrics(snapshot: dict[str, Any]) -> None:
    """Store a copy of a metrics snapshot as both latest and history."""
    with _lock:
        _history.append(dict(snapshot))


def get_latest_metrics() -> dict[str, Any] | None:
    with _lock:
        return dict(_history[-1]) if _history else None


def get_metrics_history(limit: int | None = None) -> list[dict[str, Any]]:
    with _lock:
        snapshots = list(_history)
        if limit is not None:
            snapshots = snapshots[-limit:]
        return [dict(snapshot) for snapshot in snapshots]


def clear_metrics() -> None:
    """Clear stored snapshots when a new simulation starts."""
    with _lock:
        _history.clear()
