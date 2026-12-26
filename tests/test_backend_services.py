"""Day 8 unit tests verifying Backend services integrated from `srujith`."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from tests.traci_extractor import build_mock_traci


def _import_backend_services(project_root: Path):
    """Import `Backend/app/services/*` without requiring FastAPI/Uvicorn to be installed."""
    backend_dir = str((project_root / "Backend").resolve())
    if backend_dir not in sys.path:
        sys.path.insert(0, backend_dir)
    from app.services import metrics_store, simulation_config, simulation_runner

    return metrics_store, simulation_config, simulation_runner


@pytest.mark.unit
def test_metrics_store_thread_safe_append_limit_and_clear(project_root: Path) -> None:
    """Verify `metrics_store` stores copies, slices history limits, and clears cleanly."""
    metrics_store, _, _ = _import_backend_services(project_root)
    metrics_store.clear_metrics()

    assert metrics_store.get_latest_metrics() is None
    assert metrics_store.get_metrics_history() == []

    first = {"simulation_time": 1.0, "vehicle_count": 3, "total_co2_mg_s": 2500.0}
    second = {"simulation_time": 2.0, "vehicle_count": 5, "total_co2_mg_s": 4100.0}
    metrics_store.add_metrics(first)
    metrics_store.add_metrics(second)

    # Mutating caller dict must not corrupt stored snapshots.
    first["vehicle_count"] = 999
    assert metrics_store.get_latest_metrics() == second
    assert metrics_store.get_metrics_history(limit=1) == [second]
    history = metrics_store.get_metrics_history()
    assert len(history) == 2
    assert history[0]["vehicle_count"] == 3

    metrics_store.clear_metrics()
    assert metrics_store.get_latest_metrics() is None


@pytest.mark.sumo
@pytest.mark.unit
def test_simulation_config_finds_bundled_backend_sumo_files(project_root: Path) -> None:
    """Verify `Backend/sumo_files/` is populated so `simulation_config` locates all XML inputs."""
    _, simulation_config, _ = _import_backend_services(project_root)

    with patch.object(simulation_config, "_find_sumo_executable", return_value="/usr/bin/sumo"):
        status = simulation_config.get_simulation_config_status()

    assert status["config_file_exists"] is True
    assert status["network_file_exists"] is True
    assert status["route_file_exists"] is True
    assert status["simulation_begin"] == pytest.approx(0.0)
    assert status["simulation_end"] == pytest.approx(300.0)
    assert status["sumo_available"] is True
    assert status["ready_to_run"] is True


@pytest.mark.sumo
@pytest.mark.unit
def test_simulation_runner_collect_metrics_includes_co2_and_wait_time(project_root: Path) -> None:
    """Verify `_collect_metrics` retains all legacy fields and adds CO2 and waiting time."""
    _, _, simulation_runner = _import_backend_services(project_root)

    mock_traci = build_mock_traci(
        {
            "veh_0": {"speed_mps": 10.0, "waiting_time_s": 0.0, "co2_mg_s": 1400.0},
            "veh_1": {"speed_mps": 0.0, "waiting_time_s": 12.0, "co2_mg_s": 2600.0},
        },
        sim_time_s=15.0,
    )
    snapshot = simulation_runner._collect_metrics(mock_traci, network_length_km=2.0)

    assert snapshot["simulation_time"] == pytest.approx(15.0)
    assert snapshot["vehicle_count"] == 2
    assert snapshot["average_speed_mps"] == pytest.approx(5.0)
    assert snapshot["average_speed_kmh"] == pytest.approx(18.0)
    assert snapshot["vehicle_density_vehicles_per_km"] == pytest.approx(1.0)
    assert snapshot["total_co2_mg_s"] == pytest.approx(4000.0)
    assert snapshot["average_waiting_time_s"] == pytest.approx(6.0)
    assert "timestamp_utc" in snapshot

    empty_traci = build_mock_traci({}, sim_time_s=16.0)
    empty_snapshot = simulation_runner._collect_metrics(empty_traci, network_length_km=2.0)
    assert empty_snapshot["vehicle_count"] == 0
    assert empty_snapshot["average_speed_mps"] == 0.0
    assert empty_snapshot["total_co2_mg_s"] == 0.0
    assert empty_snapshot["average_waiting_time_s"] == 0.0
