"""Day 9 WebSocket live-stream payload contract validators for EcoTwin.

Validates JSON-serializable simulation tick frames streamed from FastAPI WebSockets
to the React + Leaflet/Deck.gl dashboard, plus multi-frame ordering invariants.
"""

from __future__ import annotations

import math
from typing import Any

REQUIRED_TICK_KEYS = (
    "step",
    "timestamp_ms",
    "vehicles",
    "carbon_grid",
    "traffic_lights",
    "metrics",
)
VALID_TLS_STATE_CHARS = frozenset("GgyrR")


def _is_non_negative_int(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, int) and value >= 0


def _check_finite_range(
    value: Any,
    name: str,
    errors: list[str],
    *,
    min_value: float | None = None,
    max_value: float | None = None,
) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        errors.append(f"{name} must be numeric, got {value!r}.")
        return None
    numeric = float(value)
    if not math.isfinite(numeric):
        errors.append(f"{name} must be finite, got {value!r}.")
        return None
    if min_value is not None and numeric < min_value:
        errors.append(f"{name} must be >= {min_value}, got {numeric}.")
    if max_value is not None and numeric > max_value:
        errors.append(f"{name} must be <= {max_value}, got {numeric}.")
    return numeric


def validate_ws_tick_payload(payload: Any, *, tol: float = 1e-3) -> list[str]:
    """Validate one EcoTwin WebSocket simulation tick payload and return error strings."""
    if not isinstance(payload, dict):
        return [f"WebSocket tick payload must be a JSON object (dict), got {type(payload).__name__}."]

    errors: list[str] = []
    for key in REQUIRED_TICK_KEYS:
        if key not in payload:
            errors.append(f"Missing required tick key '{key}'.")

    step = payload.get("step")
    if "step" in payload and not _is_non_negative_int(step):
        errors.append(f"'step' must be a non-negative int, got {step!r}.")

    timestamp_ms = payload.get("timestamp_ms")
    if "timestamp_ms" in payload and not _is_non_negative_int(timestamp_ms):
        errors.append(f"'timestamp_ms' must be a non-negative int, got {timestamp_ms!r}.")

    vehicles = payload.get("vehicles")
    veh_co2_values: list[float] = []
    veh_wait_values: list[float] = []
    seen_veh_ids: set[str] = set()

    if "vehicles" in payload:
        if not isinstance(vehicles, list):
            errors.append(f"'vehicles' must be a list, got {type(vehicles).__name__}.")
        else:
            for idx, veh in enumerate(vehicles):
                ctx = f"vehicles[{idx}]"
                if not isinstance(veh, dict):
                    errors.append(f"{ctx} must be a dict, got {type(veh).__name__}.")
                    continue
                vid = veh.get("id")
                if not isinstance(vid, str) or not vid.strip():
                    errors.append(f"{ctx}.id must be a non-empty string, got {vid!r}.")
                elif vid in seen_veh_ids:
                    errors.append(f"Duplicate vehicle id '{vid}' in tick payload.")
                else:
                    seen_veh_ids.add(vid)

                _check_finite_range(veh.get("lat"), f"{ctx}.lat", errors, min_value=-90.0, max_value=90.0)
                _check_finite_range(veh.get("lon"), f"{ctx}.lon", errors, min_value=-180.0, max_value=180.0)
                _check_finite_range(veh.get("speed_mps"), f"{ctx}.speed_mps", errors, min_value=0.0)
                co2 = _check_finite_range(veh.get("co2_mg_s"), f"{ctx}.co2_mg_s", errors, min_value=0.0)
                wait = _check_finite_range(veh.get("waiting_time_s"), f"{ctx}.waiting_time_s", errors, min_value=0.0)
                if co2 is not None:
                    veh_co2_values.append(co2)
                if wait is not None:
                    veh_wait_values.append(wait)

    carbon_grid = payload.get("carbon_grid")
    if "carbon_grid" in payload:
        if not isinstance(carbon_grid, list):
            errors.append(f"'carbon_grid' must be a list, got {type(carbon_grid).__name__}.")
        else:
            seen_cells: set[str] = set()
            for idx, cell in enumerate(carbon_grid):
                ctx = f"carbon_grid[{idx}]"
                if not isinstance(cell, dict):
                    errors.append(f"{ctx} must be a dict, got {type(cell).__name__}.")
                    continue
                cid = cell.get("cell_id")
                if not isinstance(cid, str) or not cid.strip():
                    errors.append(f"{ctx}.cell_id must be a non-empty string, got {cid!r}.")
                elif cid in seen_cells:
                    errors.append(f"Duplicate carbon_grid cell_id '{cid}' in tick payload.")
                else:
                    seen_cells.add(cid)
                _check_finite_range(cell.get("lat"), f"{ctx}.lat", errors, min_value=-90.0, max_value=90.0)
                _check_finite_range(cell.get("lon"), f"{ctx}.lon", errors, min_value=-180.0, max_value=180.0)
                _check_finite_range(cell.get("co2_ppm"), f"{ctx}.co2_ppm", errors, min_value=0.0)

    traffic_lights = payload.get("traffic_lights")
    if "traffic_lights" in payload:
        if not isinstance(traffic_lights, list):
            errors.append(f"'traffic_lights' must be a list, got {type(traffic_lights).__name__}.")
        else:
            for idx, tls in enumerate(traffic_lights):
                ctx = f"traffic_lights[{idx}]"
                if not isinstance(tls, dict):
                    errors.append(f"{ctx} must be a dict, got {type(tls).__name__}.")
                    continue
                tid = tls.get("tls_id")
                if not isinstance(tid, str) or not tid.strip():
                    errors.append(f"{ctx}.tls_id must be a non-empty string, got {tid!r}.")
                phase = tls.get("phase")
                if not _is_non_negative_int(phase):
                    errors.append(f"{ctx}.phase must be a non-negative int, got {phase!r}.")
                state = tls.get("state")
                if not isinstance(state, str) or not state:
                    errors.append(f"{ctx}.state must be a non-empty signal string, got {state!r}.")
                elif not set(state).issubset(VALID_TLS_STATE_CHARS):
                    invalid_chars = sorted(set(state) - VALID_TLS_STATE_CHARS)
                    errors.append(f"{ctx}.state contains invalid signal chars {invalid_chars}: {state!r}.")

    metrics = payload.get("metrics")
    if "metrics" in payload:
        if not isinstance(metrics, dict):
            errors.append(f"'metrics' must be a dict, got {type(metrics).__name__}.")
        else:
            total_co2 = _check_finite_range(
                metrics.get("total_co2_mg_s"), "metrics.total_co2_mg_s", errors, min_value=0.0
            )
            avg_wait = _check_finite_range(
                metrics.get("avg_wait_time_s"), "metrics.avg_wait_time_s", errors, min_value=0.0
            )

            if isinstance(vehicles, list) and len(veh_co2_values) == len(vehicles):
                expected_co2 = sum(veh_co2_values) if vehicles else 0.0
                if total_co2 is not None and abs(total_co2 - expected_co2) > tol:
                    errors.append(
                        f"metrics.total_co2_mg_s ({total_co2}) does not match sum of vehicle CO2 ({expected_co2})."
                    )
            if isinstance(vehicles, list) and len(veh_wait_values) == len(vehicles):
                expected_wait = (sum(veh_wait_values) / len(vehicles)) if vehicles else 0.0
                if avg_wait is not None and abs(avg_wait - expected_wait) > tol:
                    errors.append(
                        f"metrics.avg_wait_time_s ({avg_wait}) does not match mean waiting time ({expected_wait})."
                    )

    return errors


def validate_ws_frame_sequence(frames: list[dict[str, Any]]) -> list[str]:
    """Verify every frame is valid and that `step` strictly increases with non-decreasing timestamps."""
    if not frames:
        return ["WebSocket frame sequence must contain at least one frame."]

    errors: list[str] = []
    prev_step: int | None = None
    prev_ts: int | None = None

    for idx, frame in enumerate(frames):
        frame_errors = validate_ws_tick_payload(frame)
        for err in frame_errors:
            errors.append(f"frame[{idx}]: {err}")

        step = frame.get("step") if isinstance(frame, dict) else None
        ts = frame.get("timestamp_ms") if isinstance(frame, dict) else None
        if _is_non_negative_int(step):
            if prev_step is not None and step <= prev_step:
                errors.append(
                    f"frame[{idx}]: step {step} must be strictly greater than previous step {prev_step}."
                )
            prev_step = step
        if _is_non_negative_int(ts):
            if prev_ts is not None and ts < prev_ts:
                errors.append(
                    f"frame[{idx}]: timestamp_ms {ts} went backwards from previous {prev_ts}."
                )
            prev_ts = ts

    return errors
