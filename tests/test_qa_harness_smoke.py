"""Day 1 smoke tests verifying EcoTwin's backend QA harness and fixture contracts."""

import sys
from pathlib import Path
from typing import Any

import pytest


@pytest.mark.unit
def test_python_runtime_supported() -> None:
    """Verify the active Python interpreter meets EcoTwin's >=3.10 baseline."""
    assert sys.version_info >= (3, 10), f"Expected Python >=3.10, got {sys.version}"


@pytest.mark.unit
def test_qa_directory_and_config_layout(project_root: Path, tests_root: Path) -> None:
    """Verify core QA configuration and test directory scaffolding exist."""
    assert project_root.is_dir()
    assert tests_root.is_dir()
    assert (project_root / "pytest.ini").is_file()
    assert (project_root / ".gitignore").is_file()
    assert (tests_root / "conftest.py").is_file()
    assert (tests_root / "requirements-qa.txt").is_file()


@pytest.mark.unit
def test_sample_simulation_tick_contract(sample_simulation_tick: dict[str, Any]) -> None:
    """Verify the canonical simulation tick fixture obeys core EcoTwin invariants."""
    required_keys = {"step", "timestamp_ms", "vehicles", "carbon_grid", "traffic_lights", "metrics"}
    assert required_keys.issubset(sample_simulation_tick.keys())
    assert sample_simulation_tick["step"] >= 0
    assert len(sample_simulation_tick["vehicles"]) > 0

    for veh in sample_simulation_tick["vehicles"]:
        assert -90.0 <= veh["lat"] <= 90.0
        assert -180.0 <= veh["lon"] <= 180.0
        assert veh["speed_mps"] >= 0.0
        assert veh["co2_mg_s"] >= 0.0
        assert veh["waiting_time_s"] >= 0.0

    for tls in sample_simulation_tick["traffic_lights"]:
        assert set(tls["state"]).issubset({"G", "g", "y", "r", "R"})

    metrics = sample_simulation_tick["metrics"]
    assert metrics["total_co2_mg_s"] >= 0.0
    assert metrics["avg_wait_time_s"] >= 0.0
