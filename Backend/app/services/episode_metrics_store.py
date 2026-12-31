"""Latest completed per-run comparison telemetry, separate from dashboard history."""

import threading
from typing import Any


_lock = threading.Lock()
_latest: dict[str, Any] | None = None


def store_episode_summary(summary: dict[str, Any]) -> None:
    global _latest
    with _lock:
        _latest = dict(summary)


def get_episode_summary(simulation_id: str | None = None) -> dict[str, Any] | None:
    with _lock:
        if _latest is None or (simulation_id is not None and _latest.get("simulation_id") != simulation_id):
            return None
        return dict(_latest)
