"""Day 9 unit tests validating EcoTwin WebSocket live-stream schemas and frame ordering."""

from __future__ import annotations

import copy
import json
import math
from typing import Any

import pytest

from tests.ws_stream_contract import (
    validate_ws_frame_sequence,
    validate_ws_tick_payload,
)


@pytest.mark.ws
@pytest.mark.unit
def test_canonical_simulation_tick_passes_ws_contract(
    sample_simulation_tick: dict[str, Any],
) -> None:
    """Ensure the canonical fixture payload satisfies all WebSocket contract rules and JSON round-trip."""
    assert validate_ws_tick_payload(sample_simulation_tick) == []

    wire_bytes = json.dumps(sample_simulation_tick)
    decoded = json.loads(wire_bytes)
    assert validate_ws_tick_payload(decoded) == []


@pytest.mark.ws
@pytest.mark.unit
def test_empty_vehicle_tick_is_valid_with_zero_aggregates() -> None:
    """Confirm frames with zero active vehicles validate cleanly when metrics are 0.0."""
    empty_tick = {
        "step": 0,
        "timestamp_ms": 1700000000000,
        "vehicles": [],
        "carbon_grid": [],
        "traffic_lights": [{"tls_id": "J_CENTER", "phase": 0, "state": "Gr"}],
        "metrics": {"total_co2_mg_s": 0.0, "avg_wait_time_s": 0.0},
    }
    assert validate_ws_tick_payload(empty_tick) == []


@pytest.mark.ws
@pytest.mark.unit
def test_ws_validator_rejects_non_object_and_missing_keys() -> None:
    """Reject non-dict payloads and dicts missing required top-level tick keys."""
    assert validate_ws_tick_payload("not-a-dict") != []
    assert any("Missing required tick key" in err for err in validate_ws_tick_payload({"step": 1}))


@pytest.mark.ws
@pytest.mark.unit
def test_ws_validator_rejects_corrupt_vehicle_coords_duplicates_and_non_finite(
    sample_simulation_tick: dict[str, Any],
) -> None:
    """Catch out-of-bounds coordinates, duplicate vehicle IDs, negatives, and NaN/inf metrics."""
    bad = copy.deepcopy(sample_simulation_tick)
    bad["vehicles"][0]["lat"] = 120.0
    bad["vehicles"][0]["lon"] = -200.0
    bad["vehicles"][0]["speed_mps"] = -2.0
    bad["vehicles"][1]["id"] = bad["vehicles"][0]["id"]
    bad["vehicles"][1]["co2_mg_s"] = math.nan
    bad["carbon_grid"][0]["co2_ppm"] = math.inf
    bad["traffic_lights"][0]["state"] = "GXz"

    errors = validate_ws_tick_payload(bad)
    assert any("vehicles[0].lat" in err for err in errors)
    assert any("vehicles[0].lon" in err for err in errors)
    assert any("vehicles[0].speed_mps" in err for err in errors)
    assert any("Duplicate vehicle id" in err for err in errors)
    assert any("vehicles[1].co2_mg_s" in err for err in errors)
    assert any("carbon_grid[0].co2_ppm" in err for err in errors)
    assert any("invalid signal chars" in err for err in errors)


@pytest.mark.ws
@pytest.mark.unit
def test_ws_validator_detects_inconsistent_aggregate_metrics(
    sample_simulation_tick: dict[str, Any],
) -> None:
    """Fail when `metrics` totals/averages disagree with the frame's `vehicles` array."""
    tampered = copy.deepcopy(sample_simulation_tick)
    tampered["metrics"]["total_co2_mg_s"] = 99999.0
    tampered["metrics"]["avg_wait_time_s"] = 42.0

    errors = validate_ws_tick_payload(tampered)
    assert any("total_co2_mg_s" in err and "does not match" in err for err in errors)
    assert any("avg_wait_time_s" in err and "does not match" in err for err in errors)


@pytest.mark.ws
@pytest.mark.unit
def test_ws_frame_sequence_enforces_monotonic_step_and_timestamp(
    sample_simulation_tick: dict[str, Any],
) -> None:
    """Validate strictly increasing steps and non-decreasing timestamps across streamed frames."""
    assert validate_ws_frame_sequence([]) != []

    frame_0 = copy.deepcopy(sample_simulation_tick)
    frame_1 = copy.deepcopy(sample_simulation_tick)
    frame_1["step"] = frame_0["step"] + 1
    frame_1["timestamp_ms"] = frame_0["timestamp_ms"] + 1000
    assert validate_ws_frame_sequence([frame_0, frame_1]) == []

    reordered = copy.deepcopy(frame_1)
    reordered["step"] = frame_0["step"]
    reordered["timestamp_ms"] = frame_0["timestamp_ms"] - 500
    seq_errors = validate_ws_frame_sequence([frame_0, reordered])
    assert any("strictly greater" in err for err in seq_errors)
    assert any("went backwards" in err for err in seq_errors)
