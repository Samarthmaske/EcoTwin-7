"""Shared pytest fixtures for the EcoTwin QA test suite."""

from pathlib import Path
from typing import Any

import pytest


@pytest.fixture(scope="session")
def project_root() -> Path:
    """Return the root path of the EcoTwin repository."""
    return Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def tests_root() -> Path:
    """Return the root path of the backend QA test suite."""
    return Path(__file__).resolve().parent


@pytest.fixture
def sample_simulation_tick() -> dict[str, Any]:
    """Provide a canonical mock EcoTwin simulation tick payload for contract tests."""
    return {
        "step": 1,
        "timestamp_ms": 1700000001000,
        "vehicles": [
            {
                "id": "veh_0",
                "lat": 18.5204,
                "lon": 73.8567,
                "speed_mps": 8.5,
                "co2_mg_s": 1420.5,
                "waiting_time_s": 0.0,
            },
            {
                "id": "veh_1",
                "lat": 18.5210,
                "lon": 73.8572,
                "speed_mps": 0.0,
                "co2_mg_s": 980.0,
                "waiting_time_s": 12.0,
            },
        ],
        "carbon_grid": [
            {"cell_id": "grid_0_0", "lat": 18.5205, "lon": 73.8568, "co2_ppm": 418.2}
        ],
        "traffic_lights": [
            {"tls_id": "tls_center_1", "phase": 0, "state": "GGrr"}
        ],
        "metrics": {
            "total_co2_mg_s": 2400.5,
            "avg_wait_time_s": 6.0,
        },
    }
