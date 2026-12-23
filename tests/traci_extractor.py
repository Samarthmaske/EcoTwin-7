"""TraCI telemetry extraction and mock helpers for EcoTwin SUMO QA tests.

Provides dependency-free utilities to extract vehicle speed (m/s), waiting time (s),
and CO2 emissions (mg/s) from a `traci`-compatible client, plus strict validation
against SUMO error sentinels and non-finite readings.
"""

from __future__ import annotations

import math
from typing import Any
from unittest.mock import MagicMock

# Standard SUMO TraCI sentinel returned when a double value is unavailable/invalid.
INVALID_DOUBLE_VALUE = -1073741824.0


class MockTraCIException(Exception):
    """Lightweight stand-in for `traci.exceptions.TraCIException` in unit tests."""


def _validate_non_negative_metric(value: Any, metric_name: str, veh_id: str) -> float:
    """Ensure a TraCI numeric reading is finite, non-sentinel, and >= 0."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(
            f"Vehicle '{veh_id}' returned non-numeric {metric_name}: {value!r}"
        )
    numeric = float(value)
    if numeric == INVALID_DOUBLE_VALUE:
        raise ValueError(
            f"Vehicle '{veh_id}' returned SUMO INVALID_DOUBLE_VALUE for {metric_name}."
        )
    if not math.isfinite(numeric):
        raise ValueError(
            f"Vehicle '{veh_id}' returned non-finite {metric_name}: {numeric!r}"
        )
    if numeric < 0.0:
        raise ValueError(
            f"Vehicle '{veh_id}' returned negative {metric_name}: {numeric}"
        )
    return numeric


def extract_vehicle_telemetry(traci_client: Any, veh_id: str) -> dict[str, Any]:
    """Extract and validate speed, waiting time, and CO2 emission for one vehicle.

    Returns keys aligned with EcoTwin's canonical simulation tick vehicle schema:
    `id`, `speed_mps`, `waiting_time_s`, and `co2_mg_s`.
    """
    if not isinstance(veh_id, str) or not veh_id.strip():
        raise ValueError(f"Expected non-empty vehicle id, got {veh_id!r}")

    speed_mps = _validate_non_negative_metric(
        traci_client.vehicle.getSpeed(veh_id), "speed_mps", veh_id
    )
    waiting_time_s = _validate_non_negative_metric(
        traci_client.vehicle.getWaitingTime(veh_id), "waiting_time_s", veh_id
    )
    co2_mg_s = _validate_non_negative_metric(
        traci_client.vehicle.getCO2Emission(veh_id), "co2_mg_s", veh_id
    )

    return {
        "id": veh_id,
        "speed_mps": speed_mps,
        "waiting_time_s": waiting_time_s,
        "co2_mg_s": co2_mg_s,
    }


def extract_step_metrics(
    traci_client: Any,
    *,
    skip_missing: bool = True,
) -> dict[str, Any]:
    """Extract per-vehicle telemetry and step-level aggregates from a TraCI client.

    When `skip_missing=True`, vehicles that raise a TraCI-style exception mid-step
    (for example after exiting the network between `getIDList()` and attribute queries)
    are skipped instead of aborting the step snapshot.
    """
    sim_time_s = _validate_non_negative_metric(
        traci_client.simulation.getTime(), "sim_time_s", "<simulation>"
    )

    vehicle_ids = list(traci_client.vehicle.getIDList())
    vehicles: list[dict[str, Any]] = []
    skipped_ids: list[str] = []

    for veh_id in vehicle_ids:
        try:
            vehicles.append(extract_vehicle_telemetry(traci_client, veh_id))
        except MockTraCIException:
            if not skip_missing:
                raise
            skipped_ids.append(veh_id)

    count = len(vehicles)
    if count == 0:
        total_co2 = 0.0
        avg_wait = 0.0
        avg_speed = 0.0
    else:
        total_co2 = sum(v["co2_mg_s"] for v in vehicles)
        avg_wait = sum(v["waiting_time_s"] for v in vehicles) / count
        avg_speed = sum(v["speed_mps"] for v in vehicles) / count

    return {
        "sim_time_s": sim_time_s,
        "vehicle_count": count,
        "vehicles": vehicles,
        "skipped_ids": skipped_ids,
        "metrics": {
            "total_co2_mg_s": total_co2,
            "avg_wait_time_s": avg_wait,
            "avg_speed_mps": avg_speed,
        },
    }


def build_mock_traci(
    vehicles_by_id: dict[str, dict[str, float]],
    *,
    sim_time_s: float = 0.0,
) -> MagicMock:
    """Create a deterministic `MagicMock` behaving like SUMO's `traci` module."""
    mock_traci = MagicMock(name="traci")
    mock_traci.exceptions.TraCIException = MockTraCIException

    def _require_vehicle(veh_id: str) -> dict[str, float]:
        if veh_id not in vehicles_by_id:
            raise MockTraCIException(f"Vehicle '{veh_id}' is not known.")
        return vehicles_by_id[veh_id]

    mock_traci.simulation.getTime.side_effect = lambda: sim_time_s
    mock_traci.vehicle.getIDList.side_effect = lambda: tuple(vehicles_by_id.keys())
    mock_traci.vehicle.getSpeed.side_effect = lambda vid: _require_vehicle(vid)["speed_mps"]
    mock_traci.vehicle.getWaitingTime.side_effect = (
        lambda vid: _require_vehicle(vid)["waiting_time_s"]
    )
    mock_traci.vehicle.getCO2Emission.side_effect = (
        lambda vid: _require_vehicle(vid)["co2_mg_s"]
    )
    return mock_traci
