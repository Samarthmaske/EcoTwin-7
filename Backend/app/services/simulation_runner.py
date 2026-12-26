"""Manage one SUMO simulation and its worker-owned TraCI connection."""

import os
import threading
import uuid
from datetime import datetime, timezone
from typing import Any

from app.services.metrics_store import add_metrics, clear_metrics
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


def _run_worker() -> None:
    global _status, _exit_code, _error, _stop_requested, _active
    traci = None
    error_message: str | None = None
    try:
        traci, sumolib = _load_sumo_tools()
        network_length_km = _network_length_km(sumolib)
        sumo_binary = "sumo-gui" if os.environ.get("ECOTWIN_SUMO_GUI", "").lower() in {"1", "true", "yes"} else "sumo"
        traci.start([sumo_binary, "-c", str(SUMO_CONFIG_PATH.resolve())])
        while True:
            if _stop_event.is_set():
                break
            traci.simulationStep()
            add_metrics(_collect_metrics(traci, network_length_km))
            if traci.simulation.getMinExpectedNumber() == 0:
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
        clear_metrics()
        _simulation_id = str(uuid.uuid4())
        _status = "running"
        _exit_code = None
        _error = None
        _stop_requested = False
        _active = True
        _stop_event.clear()
        _worker = threading.Thread(target=_run_worker, name=f"sumo-{_simulation_id}", daemon=True)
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
