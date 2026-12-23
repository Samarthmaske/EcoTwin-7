"""Day 6 mock & unit tests verifying TraCI vehicle speed, waiting time, and CO2 extraction."""

from __future__ import annotations

import math
import sys
from unittest.mock import MagicMock, call, patch

import pytest

from tests.traci_extractor import (
    INVALID_DOUBLE_VALUE,
    MockTraCIException,
    build_mock_traci,
    extract_step_metrics,
    extract_vehicle_telemetry,
)


@pytest.mark.sumo
@pytest.mark.unit
def test_extract_single_vehicle_telemetry_matches_canonical_schema() -> None:
    """Verify speed, waiting time, and CO2 emission extraction for one vehicle."""
    mock_traci = build_mock_traci(
        {
            "veh_0": {
                "speed_mps": 8.5,
                "waiting_time_s": 0.0,
                "co2_mg_s": 1420.5,
            }
        },
        sim_time_s=1.0,
    )

    record = extract_vehicle_telemetry(mock_traci, "veh_0")

    assert record == {
        "id": "veh_0",
        "speed_mps": 8.5,
        "waiting_time_s": 0.0,
        "co2_mg_s": 1420.5,
    }
    mock_traci.vehicle.getSpeed.assert_called_once_with("veh_0")
    mock_traci.vehicle.getWaitingTime.assert_called_once_with("veh_0")
    mock_traci.vehicle.getCO2Emission.assert_called_once_with("veh_0")


@pytest.mark.sumo
@pytest.mark.unit
def test_extract_step_metrics_aggregates_petrol_bus_and_ev_archetypes() -> None:
    """Verify step aggregates across moving petrol, idling bus, and zero-emission EV."""
    mock_traci = build_mock_traci(
        {
            "veh_petrol": {"speed_mps": 10.0, "waiting_time_s": 0.0, "co2_mg_s": 1800.0},
            "veh_bus_idle": {"speed_mps": 0.0, "waiting_time_s": 15.0, "co2_mg_s": 2700.0},
            "veh_ev": {"speed_mps": 11.0, "waiting_time_s": 0.0, "co2_mg_s": 0.0},
        },
        sim_time_s=42.5,
    )

    snapshot = extract_step_metrics(mock_traci)

    assert snapshot["sim_time_s"] == pytest.approx(42.5)
    assert snapshot["vehicle_count"] == 3
    assert snapshot["skipped_ids"] == []
    assert [v["id"] for v in snapshot["vehicles"]] == [
        "veh_petrol",
        "veh_bus_idle",
        "veh_ev",
    ]
    assert snapshot["metrics"]["total_co2_mg_s"] == pytest.approx(4500.0)
    assert snapshot["metrics"]["avg_wait_time_s"] == pytest.approx(5.0)
    assert snapshot["metrics"]["avg_speed_mps"] == pytest.approx(7.0)

    expected_calls = [call("veh_petrol"), call("veh_bus_idle"), call("veh_ev")]
    assert mock_traci.vehicle.getSpeed.call_args_list == expected_calls
    assert mock_traci.vehicle.getWaitingTime.call_args_list == expected_calls
    assert mock_traci.vehicle.getCO2Emission.call_args_list == expected_calls


@pytest.mark.sumo
@pytest.mark.unit
def test_extract_step_metrics_handles_empty_network_without_zero_division() -> None:
    """Verify an empty simulation step yields zeroed aggregates safely."""
    mock_traci = build_mock_traci({}, sim_time_s=0.0)

    snapshot = extract_step_metrics(mock_traci)

    assert snapshot["sim_time_s"] == pytest.approx(0.0)
    assert snapshot["vehicle_count"] == 0
    assert snapshot["vehicles"] == []
    assert snapshot["skipped_ids"] == []
    assert snapshot["metrics"] == {
        "total_co2_mg_s": 0.0,
        "avg_wait_time_s": 0.0,
        "avg_speed_mps": 0.0,
    }


@pytest.mark.sumo
@pytest.mark.unit
@pytest.mark.parametrize(
    ("metric_key", "bad_value", "expected_fragment"),
    [
        ("speed_mps", INVALID_DOUBLE_VALUE, "INVALID_DOUBLE_VALUE"),
        ("waiting_time_s", INVALID_DOUBLE_VALUE, "INVALID_DOUBLE_VALUE"),
        ("co2_mg_s", INVALID_DOUBLE_VALUE, "INVALID_DOUBLE_VALUE"),
        ("speed_mps", -0.1, "negative speed_mps"),
        ("waiting_time_s", -3.0, "negative waiting_time_s"),
        ("co2_mg_s", -50.0, "negative co2_mg_s"),
        ("speed_mps", math.nan, "non-finite speed_mps"),
        ("waiting_time_s", math.inf, "non-finite waiting_time_s"),
        ("co2_mg_s", -math.inf, "non-finite co2_mg_s"),
        ("co2_mg_s", "1420.5", "non-numeric co2_mg_s"),
        ("speed_mps", True, "non-numeric speed_mps"),
    ],
)
def test_extract_vehicle_telemetry_rejects_corrupt_or_sentinel_readings(
    metric_key: str,
    bad_value: object,
    expected_fragment: str,
) -> None:
    """Reject SUMO error sentinels, negative values, non-finite floats, and wrong types."""
    payload = {
        "speed_mps": 5.0,
        "waiting_time_s": 2.0,
        "co2_mg_s": 900.0,
    }
    payload[metric_key] = bad_value  # type: ignore[assignment]
    mock_traci = build_mock_traci({"veh_bad": payload})

    with pytest.raises(ValueError, match=expected_fragment):
        extract_vehicle_telemetry(mock_traci, "veh_bad")


@pytest.mark.sumo
@pytest.mark.unit
def test_extract_step_metrics_skips_or_propagates_mid_step_vanished_vehicle() -> None:
    """Handle vehicles departing between `getIDList()` and per-vehicle TraCI queries."""
    mock_traci = MagicMock(name="traci")
    mock_traci.simulation.getTime.return_value = 12.0
    mock_traci.vehicle.getIDList.return_value = ("veh_active", "veh_departed")

    speeds = {"veh_active": 6.0}
    waits = {"veh_active": 4.0}
    emissions = {"veh_active": 1200.0}

    def _lookup(mapping: dict[str, float], vid: str) -> float:
        if vid not in mapping:
            raise MockTraCIException(f"Vehicle '{vid}' is not known.")
        return mapping[vid]

    mock_traci.vehicle.getSpeed.side_effect = lambda vid: _lookup(speeds, vid)
    mock_traci.vehicle.getWaitingTime.side_effect = lambda vid: _lookup(waits, vid)
    mock_traci.vehicle.getCO2Emission.side_effect = lambda vid: _lookup(emissions, vid)

    resilient = extract_step_metrics(mock_traci, skip_missing=True)
    assert resilient["vehicle_count"] == 1
    assert resilient["skipped_ids"] == ["veh_departed"]
    assert resilient["metrics"] == {
        "total_co2_mg_s": 1200.0,
        "avg_wait_time_s": 4.0,
        "avg_speed_mps": 6.0,
    }

    with pytest.raises(MockTraCIException, match="veh_departed"):
        extract_step_metrics(mock_traci, skip_missing=False)


@pytest.mark.sumo
@pytest.mark.unit
def test_extract_telemetry_works_via_patched_sys_modules_traci() -> None:
    """Confirm unit tests can substitute `sys.modules['traci']` with zero SUMO binary."""
    fake_traci = build_mock_traci(
        {
            "veh_0": {"speed_mps": 0.0, "waiting_time_s": 12.0, "co2_mg_s": 980.0},
        },
        sim_time_s=100.0,
    )

    with patch.dict(sys.modules, {"traci": fake_traci}):
        import traci  # type: ignore[import-not-found]

        snapshot = extract_step_metrics(traci)

    assert snapshot["sim_time_s"] == pytest.approx(100.0)
    assert snapshot["vehicle_count"] == 1
    assert snapshot["vehicles"][0]["speed_mps"] == pytest.approx(0.0)
    assert snapshot["vehicles"][0]["waiting_time_s"] == pytest.approx(12.0)
    assert snapshot["vehicles"][0]["co2_mg_s"] == pytest.approx(980.0)


@pytest.mark.sumo
@pytest.mark.unit
def test_extract_vehicle_telemetry_rejects_blank_vehicle_id() -> None:
    """Reject empty or whitespace-only vehicle IDs before querying TraCI."""
    mock_traci = build_mock_traci({})

    with pytest.raises(ValueError, match="non-empty vehicle id"):
        extract_vehicle_telemetry(mock_traci, "   ")

    mock_traci.vehicle.getSpeed.assert_not_called()
    mock_traci.vehicle.getWaitingTime.assert_not_called()
    mock_traci.vehicle.getCO2Emission.assert_not_called()
