"""Manage the single SUMO process started by this API instance."""

import subprocess
import threading
import uuid
from pathlib import Path
from typing import Any

from app.services.simulation_config import SUMO_CONFIG_PATH, _find_sumo_executable, get_simulation_config_status


_lock = threading.Lock()
_process: subprocess.Popen[str] | None = None
_simulation_id: str | None = None
_status = "idle"
_exit_code: int | None = None
_error: str | None = None
_stop_requested = False


def _refresh_status() -> None:
    global _status, _exit_code, _error, _stop_requested

    if _process is None or _status != "running":
        return

    try:
        code = _process.poll()
    except OSError as error:
        _status = "error"
        _error = f"Could not check SUMO process: {error}"
        return

    if code is not None:
        _exit_code = code
        _status = "completed" if code == 0 or _stop_requested else "error"
        if code != 0 and not _stop_requested:
            _error = f"SUMO exited with code {code}."
        _stop_requested = False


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
    global _process, _simulation_id, _status, _exit_code, _error, _stop_requested

    with _lock:
        _refresh_status()
        if _status == "running":
            raise RuntimeError("A SUMO simulation is already running.")

        config = get_simulation_config_status()
        if not config["ready_to_run"]:
            details = config.get("config_error") or "SUMO, the config, network, or route file is unavailable."
            raise RuntimeError(f"SUMO configuration is not ready: {details}")

        executable = _find_sumo_executable()
        if not executable:
            raise RuntimeError("SUMO executable could not be found in the current environment.")

        try:
            _process = subprocess.Popen(
                [executable, "-c", str(Path(SUMO_CONFIG_PATH).resolve())],
                cwd=str(SUMO_CONFIG_PATH.parent.resolve()),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                shell=False,
                text=True,
            )
        except OSError as error:
            _process = None
            _status = "error"
            _error = f"Could not start SUMO: {error}"
            _exit_code = None
            raise RuntimeError(_error) from error

        _simulation_id = str(uuid.uuid4())
        _status = "running"
        _exit_code = None
        _error = None
        _stop_requested = False
        _refresh_status()
        return {"simulation_id": _simulation_id, "status": _status}


def stop_simulation() -> dict[str, Any]:
    global _status, _exit_code, _error, _stop_requested

    with _lock:
        _refresh_status()
        if _process is None or _status != "running":
            return {"simulation_id": _simulation_id, "status": _status, "message": "No simulation is running."}

        try:
            _stop_requested = True
            _process.terminate()
            try:
                code = _process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                _process.kill()
                code = _process.wait(timeout=5)
            _exit_code = code
            _status = "completed"
            _error = None
            _stop_requested = False
            return {"simulation_id": _simulation_id, "status": _status, "exit_code": _exit_code}
        except (OSError, subprocess.TimeoutExpired) as error:
            _status = "error"
            _error = f"Could not stop SUMO cleanly: {error}"
            return {"simulation_id": _simulation_id, "status": _status, "error": _error}
