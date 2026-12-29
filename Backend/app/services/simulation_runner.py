"""Manage one SUMO simulation and its worker-owned TraCI connection."""

import os
import math
import threading
import uuid
from datetime import datetime, timezone
from typing import Any

from app.services.metrics_store import (
    add_edge_metrics,
    add_intersection_metrics,
    add_metrics,
    clear_metrics,
    set_latest_tick,
)
from app.services.simulation_config import SUMO_CONFIG_PATH, get_simulation_config_status


_lock = threading.Lock()
_worker: threading.Thread | None = None
_stop_event = threading.Event()
_simulation_id: str | None = None
_status = "idle"
_exit_code: int | None = None
_error: str | None = None
_stop_requested = False
_active = False


def _get_step_delay_seconds() -> float:
    """Read optional wall-clock pacing, defaulting to unpaced execution."""
    try:
        delay = float(os.environ.get("ECO_TWIN_STEP_DELAY_SECONDS", "0"))
    except (TypeError, ValueError):
        return 0.0
    return delay if math.isfinite(delay) and delay > 0 else 0.0


def _load_sumo_tools() -> tuple[Any, Any]:
    """Import SUMO tools, which are usually exposed through SUMO_HOME."""
    try:
        import traci
        import sumolib
    except ImportError as error:
        raise RuntimeError(
            "SUMO Python tools are unavailable. Ensure SUMO_HOME points to the SUMO installation "
            "and that its tools directory is on PYTHONPATH."
        ) from error
    return traci, sumolib


def _network_length_km(sumolib: Any) -> float:
    network_path = SUMO_CONFIG_PATH.parent / "grid.net.xml"
    try:
        network = sumolib.net.readNet(str(network_path))
    except Exception as error:
        raise RuntimeError(f"Could not read SUMO network {network_path}: {error}") from error

    # Density uses total directed external edge length: each non-internal directed
    # edge is counted once, regardless of its number of lanes.
    total_length_m = sum(edge.getLength() for edge in network.getEdges() if not edge.getID().startswith(":"))
    if total_length_m <= 0:
        raise RuntimeError("SUMO network has no external directed road length.")
    return total_length_m / 1000.0


def _collect_metrics(traci: Any, network_length_km: float) -> dict[str, Any]:
    vehicle_ids = traci.vehicle.getIDList()
    vehicle_count = len(vehicle_ids)
    if vehicle_count:
        average_speed_mps = (
            sum(traci.vehicle.getSpeed(vehicle_id) for vehicle_id in vehicle_ids) / vehicle_count
        )
        total_co2_mg_s = sum(
            float(traci.vehicle.getCO2Emission(vehicle_id)) for vehicle_id in vehicle_ids
        )
        average_waiting_time_s = (
            sum(float(traci.vehicle.getWaitingTime(vehicle_id)) for vehicle_id in vehicle_ids)
            / vehicle_count
        )
    else:
        average_speed_mps = 0.0
        total_co2_mg_s = 0.0
        average_waiting_time_s = 0.0
    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "simulation_time": float(traci.simulation.getTime()),
        "vehicle_count": vehicle_count,
        "average_speed_mps": average_speed_mps,
        "average_speed_kmh": average_speed_mps * 3.6,
        "vehicle_density_vehicles_per_km": vehicle_count / network_length_km,
        "total_co2_mg_s": total_co2_mg_s,
        "average_waiting_time_s": average_waiting_time_s,
    }


def _collect_edge_metrics(traci: Any, edge_ids: list[str], simulation_time: float) -> dict[str, Any]:
    """Collect a consistent per-edge snapshot using the worker-owned TraCI session."""
    edges = []
    for edge_id in edge_ids:
        vehicle_count = int(traci.edge.getLastStepVehicleNumber(edge_id))
        average_speed_mps = float(traci.edge.getLastStepMeanSpeed(edge_id)) if vehicle_count else 0.0
        edges.append({
            "edge_id": edge_id,
            "vehicle_count": vehicle_count,
            "average_speed_mps": average_speed_mps,
            "average_speed_kmh": average_speed_mps * 3.6,
            "simulation_time": simulation_time,
        })
    return {"simulation_time": simulation_time, "edges": edges}


def _collect_intersection_metrics(traci: Any, simulation_time: float) -> dict[str, Any]:
    """Collect live signal data and unique vehicles on each controlled node's approaches."""
    intersections = []
    for traffic_light_id in traci.trafficlight.getIDList():
        incoming_edges = sorted({
            traci.lane.getEdgeID(connection[0])
            for connection in traci.trafficlight.getControlledLinks(traffic_light_id)
            for connection in connection
            if connection and not connection[0].startswith(":")
            and not traci.lane.getEdgeID(connection[0]).startswith(":")
        })
        vehicle_ids = {
            vehicle_id
            for edge_id in incoming_edges
            for vehicle_id in traci.edge.getLastStepVehicleIDs(edge_id)
        }
        intersections.append({
            "intersection_id": traffic_light_id,
            "signal_state": traci.trafficlight.getRedYellowGreenState(traffic_light_id),
            "phase_index": int(traci.trafficlight.getPhase(traffic_light_id)),
            "phase_duration_s": float(traci.trafficlight.getPhaseDuration(traffic_light_id)),
            "phase_elapsed_s": float(traci.trafficlight.getSpentDuration(traffic_light_id)),
            "vehicle_count": len(vehicle_ids),
            "vehicle_count_method": "unique vehicles on incoming external edges",
            "incoming_edge_ids": incoming_edges,
        })
    return {"simulation_time": simulation_time, "intersections": intersections}


def _local_xy_to_latlon(
    x: float,
    y: float,
    *,
    center_lat: float = 16.9891,
    center_lon: float = 82.2475,
    origin_xy: tuple[float, float] = (200.0, 200.0),
) -> tuple[float, float]:
    """Convert local SUMO meter coordinates to WGS84 offsets around the Kakinada map center."""
    dx = float(x) - origin_xy[0]
    dy = float(y) - origin_xy[1]
    lat = center_lat + (dy / 111_320.0)
    cos_lat = max(math.cos(math.radians(center_lat)), 1e-6)
    lon = center_lon + (dx / (111_320.0 * cos_lat))
    return lat, lon


def _collect_live_tick(
    traci: Any,
    *,
    step: int,
    timestamp_ms: int | None = None,
    center_lat: float = 16.9891,
    center_lon: float = 82.2475,
) -> dict[str, Any]:
    """Build a canonical EcoTwin WebSocket tick payload with raw vehicles, CO2, and signals."""
    if timestamp_ms is None:
        timestamp_ms = int(datetime.now(timezone.utc).timestamp() * 1000)

    vehicles: list[dict[str, Any]] = []
    for vid in traci.vehicle.getIDList():
        x, y = traci.vehicle.getPosition(vid)
        lat, lon = _local_xy_to_latlon(x, y, center_lat=center_lat, center_lon=center_lon)
        vehicles.append({
            "id": str(vid),
            "lat": round(lat, 6),
            "lon": round(lon, 6),
            "speed_mps": max(0.0, float(traci.vehicle.getSpeed(vid))),
            "co2_mg_s": max(0.0, float(traci.vehicle.getCO2Emission(vid))),
            "waiting_time_s": max(0.0, float(traci.vehicle.getWaitingTime(vid))),
        })

    total_co2 = sum(v["co2_mg_s"] for v in vehicles)
    avg_wait = (sum(v["waiting_time_s"] for v in vehicles) / len(vehicles)) if vehicles else 0.0

    traffic_lights: list[dict[str, Any]] = []
    for tls_id in traci.trafficlight.getIDList():
        traffic_lights.append({
            "tls_id": str(tls_id),
            "phase": max(0, int(traci.trafficlight.getPhase(tls_id))),
            "state": str(traci.trafficlight.getRedYellowGreenState(tls_id)),
        })

    return {
        "step": int(step),
        "timestamp_ms": int(timestamp_ms),
        "vehicles": vehicles,
        "carbon_grid": [
            {
                "cell_id": "grid_0_0",
                "lat": center_lat,
                "lon": center_lon,
                "co2_ppm": round(400.0 + total_co2 * 0.01, 3),
            }
        ],
        "traffic_lights": traffic_lights,
        "metrics": {
            "total_co2_mg_s": total_co2,
            "avg_wait_time_s": avg_wait,
        },
    }


def _run_worker(simulation_id: str) -> None:
    global _status, _exit_code, _error, _stop_requested, _active
    traci = None
    error_message: str | None = None
    try:
        traci, sumolib = _load_sumo_tools()
        network_length_km = _network_length_km(sumolib)
        step_delay_seconds = _get_step_delay_seconds()
        sumo_binary = "sumo-gui" if os.environ.get("ECOTWIN_SUMO_GUI", "").lower() in {"1", "true", "yes"} else "sumo"
        traci.start([sumo_binary, "-c", str(SUMO_CONFIG_PATH.resolve())])
        edge_ids = [edge_id for edge_id in traci.edge.getIDList() if not edge_id.startswith(":")]
        step_index = 0
        while True:
            if _stop_event.is_set():
                break
            traci.simulationStep()
            metrics = _collect_metrics(traci, network_length_km)
            add_metrics(metrics, simulation_id)
            add_edge_metrics(_collect_edge_metrics(traci, edge_ids, metrics["simulation_time"]), simulation_id)
            add_intersection_metrics(_collect_intersection_metrics(traci, metrics["simulation_time"]), simulation_id)
            set_latest_tick(_collect_live_tick(traci, step=step_index))
            step_index += 1
            if traci.simulation.getMinExpectedNumber() == 0:
                break
            if step_delay_seconds and _stop_event.wait(step_delay_seconds):
                break
    except Exception as error:
        error_message = f"SUMO simulation failed: {error}"
    finally:
        if traci is not None:
            try:
                # close() is safe after a successful start and releases the default
                # TraCI connection; this SUMO version has no module-level isConnected().
                traci.close()
            except Exception as close_error:
                if error_message is None:
                    error_message = f"Could not close TraCI cleanly: {close_error}"
        with _lock:
            _error = error_message
            _exit_code = 0 if error_message is None else 1
            _status = "error" if error_message else "completed"
            _stop_requested = False
            _active = False


def _refresh_status() -> None:
    global _status, _active, _error
    if _status == "running" and _worker is not None and not _worker.is_alive() and _active:
        # Defensive fallback if a worker exits before its finally block updates state.
        _status = "error"
        _active = False
        _error = _error or "SUMO worker exited unexpectedly."


def get_simulation_status() -> dict[str, Any]:
    with _lock:
        _refresh_status()
        result: dict[str, Any] = {
            "simulation_id": _simulation_id,
            "status": _status,
            "exit_code": _exit_code,
        }
        if _error:
            result["error"] = _error
        return result


def start_simulation() -> dict[str, Any]:
    global _worker, _simulation_id, _status, _exit_code, _error, _stop_requested, _active

    with _lock:
        _refresh_status()
        if _active:
            raise RuntimeError("A SUMO simulation is already running.")

        config = get_simulation_config_status()
        if not config["ready_to_run"]:
            details = config.get("config_error") or "SUMO, the config, network, or route file is unavailable."
            raise RuntimeError(f"SUMO configuration is not ready: {details}")

        try:
            _load_sumo_tools()
        except RuntimeError:
            raise
        _simulation_id = str(uuid.uuid4())
        clear_metrics(_simulation_id)
        _status = "running"
        _exit_code = None
        _error = None
        _stop_requested = False
        _active = True
        _stop_event.clear()
        _worker = threading.Thread(target=_run_worker, args=(_simulation_id,), name=f"sumo-{_simulation_id}", daemon=True)
        _worker.start()
        return {"simulation_id": _simulation_id, "status": _status}


def stop_simulation() -> dict[str, Any]:
    global _status, _exit_code, _error, _stop_requested

    with _lock:
        _refresh_status()
        if not _active or _status != "running":
            return {"simulation_id": _simulation_id, "status": _status, "message": "No simulation is running."}
        _stop_requested = True
        _stop_event.set()
        worker = _worker

    # Never hold the runner lock while waiting for the worker/TraCI cleanup.
    if worker is not None:
        worker.join(timeout=10)
    with _lock:
        if worker is not None and worker.is_alive():
            _status = "error"
            _error = "SUMO worker did not stop within 10 seconds."
        result: dict[str, Any] = {"simulation_id": _simulation_id, "status": _status}
        if _exit_code is not None:
            result["exit_code"] = _exit_code
        if _error:
            result["error"] = _error
        return result
