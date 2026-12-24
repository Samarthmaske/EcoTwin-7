"""Day 7 integration tests tying together SUMO config, net, routes, and TraCI tick extraction."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import pytest

from tests.sumo_config_validator import validate_sumocfg
from tests.sumo_net_validator import validate_sumo_net
from tests.sumo_rou_validator import validate_sumo_routes
from tests.traci_extractor import build_mock_traci, extract_step_metrics


def _load_fixture_tl_phases(net_path: Path, tls_id: str) -> list[tuple[int, str]]:
    """Parse `(duration, state)` phases for a given `<tlLogic>` from a `.net.xml` file."""
    root = ET.parse(net_path).getroot()
    tl_elem = root.find(f"tlLogic[@id='{tls_id}']")
    assert tl_elem is not None, f"Missing <tlLogic id='{tls_id}'> in {net_path}"
    return [
        (int(phase.attrib["duration"]), phase.attrib["state"])
        for phase in tl_elem.findall("phase")
    ]


def _load_fixture_vehicle_emission_classes(rou_path: Path) -> dict[str, str]:
    """Return a mapping of vehicle id -> vType emissionClass from a `.rou.xml` file."""
    root = ET.parse(rou_path).getroot()
    vtype_emissions = {
        vt.attrib["id"]: vt.attrib["emissionClass"]
        for vt in root.findall("vType")
    }
    return {
        veh.attrib["id"]: vtype_emissions[veh.attrib["type"]]
        for veh in root.findall("vehicle")
    }


def _build_tick_payload(
    *,
    step: int,
    base_timestamp_ms: int,
    step_length_s: float,
    traci_snapshot: dict[str, Any],
    tls_id: str,
    phase_index: int,
    phase_state: str,
) -> dict[str, Any]:
    """Assemble a canonical EcoTwin simulation tick payload from TraCI step metrics."""
    vehicles = [
        {
            "id": veh["id"],
            "lat": 16.9900 + idx * 0.0005,
            "lon": 82.2450 + idx * 0.0005,
            "speed_mps": veh["speed_mps"],
            "co2_mg_s": veh["co2_mg_s"],
            "waiting_time_s": veh["waiting_time_s"],
        }
        for idx, veh in enumerate(traci_snapshot["vehicles"])
    ]
    return {
        "step": step,
        "timestamp_ms": base_timestamp_ms + int(round(step * step_length_s * 1000)),
        "vehicles": vehicles,
        "carbon_grid": [
            {
                "cell_id": "grid_0_0",
                "lat": 16.9900,
                "lon": 82.2450,
                "co2_ppm": 400.0 + traci_snapshot["metrics"]["total_co2_mg_s"] * 0.01,
            }
        ],
        "traffic_lights": [
            {"tls_id": tls_id, "phase": phase_index, "state": phase_state}
        ],
        "metrics": {
            "total_co2_mg_s": traci_snapshot["metrics"]["total_co2_mg_s"],
            "avg_wait_time_s": traci_snapshot["metrics"]["avg_wait_time_s"],
        },
    }


@pytest.mark.sumo
@pytest.mark.integration
def test_sumo_fixture_bundle_passes_full_week1_validation_chain(project_root: Path) -> None:
    """Validate `.sumocfg`, referenced `.net.xml`, and paired `.rou.xml` as one bundle."""
    cfg_path = project_root / "tests" / "fixtures" / "sumo" / "ecotwin_grid.sumocfg"
    assert validate_sumocfg(cfg_path) == []

    root = ET.parse(cfg_path).getroot()
    net_rel = root.find("input/net-file").attrib["value"]  # type: ignore[union-attr]
    rou_rel = root.find("input/route-files").attrib["value"]  # type: ignore[union-attr]
    net_path = (cfg_path.parent / net_rel).resolve()
    rou_path = (cfg_path.parent / rou_rel).resolve()

    assert validate_sumo_net(net_path) == []
    assert validate_sumo_routes(rou_path, net_path=net_path) == []

    step_length_s = float(root.find("time/step-length").attrib["value"])  # type: ignore[union-attr]
    assert step_length_s == pytest.approx(1.0)


@pytest.mark.sumo
@pytest.mark.integration
def test_multi_step_traci_pipeline_emits_valid_ticks_for_fixture_fleet(
    project_root: Path,
) -> None:
    """Run a 4-step mocked TraCI sequence aligned to `ecotwin_grid` TLS phases and vehicles."""
    sumo_dir = project_root / "tests" / "fixtures" / "sumo"
    net_path = sumo_dir / "ecotwin_grid.net.xml"
    rou_path = sumo_dir / "ecotwin_grid.rou.xml"

    phases = _load_fixture_tl_phases(net_path, "J_CENTER")
    assert len(phases) == 4
    veh_emissions = _load_fixture_vehicle_emission_classes(rou_path)
    assert veh_emissions == {
        "veh_0": "HBEFA3/PC_G_EU4",
        "veh_1": "HBEFA3/Bus",
        "veh_2": "Zero/default",
    }

    # Simulate one tick per phase state: WE green -> WE yellow -> SN green -> SN yellow
    step_states = [
        {
            "veh_0": {"speed_mps": 10.0, "waiting_time_s": 0.0, "co2_mg_s": 1500.0},
            "veh_1": {"speed_mps": 0.0, "waiting_time_s": 4.0, "co2_mg_s": 2400.0},
            "veh_2": {"speed_mps": 11.0, "waiting_time_s": 0.0, "co2_mg_s": 0.0},
        },
        {
            "veh_0": {"speed_mps": 4.0, "waiting_time_s": 0.0, "co2_mg_s": 1100.0},
            "veh_1": {"speed_mps": 0.0, "waiting_time_s": 5.0, "co2_mg_s": 2400.0},
            "veh_2": {"speed_mps": 5.0, "waiting_time_s": 0.0, "co2_mg_s": 0.0},
        },
        {
            "veh_0": {"speed_mps": 0.0, "waiting_time_s": 2.0, "co2_mg_s": 850.0},
            "veh_1": {"speed_mps": 7.5, "waiting_time_s": 0.0, "co2_mg_s": 3100.0},
            "veh_2": {"speed_mps": 0.0, "waiting_time_s": 2.0, "co2_mg_s": 0.0},
        },
        {
            "veh_0": {"speed_mps": 0.0, "waiting_time_s": 3.0, "co2_mg_s": 850.0},
            "veh_1": {"speed_mps": 3.0, "waiting_time_s": 0.0, "co2_mg_s": 2600.0},
            "veh_2": {"speed_mps": 0.0, "waiting_time_s": 3.0, "co2_mg_s": 0.0},
        },
    ]

    required_keys = {"step", "timestamp_ms", "vehicles", "carbon_grid", "traffic_lights", "metrics"}
    cumulative_co2 = 0.0
    prev_cumulative_co2 = -1.0
    base_ts = 1700000000000
    ticks: list[dict[str, Any]] = []

    for step_idx, fleet_state in enumerate(step_states):
        mock_traci = build_mock_traci(fleet_state, sim_time_s=float(step_idx))
        snapshot = extract_step_metrics(mock_traci)
        _, phase_state = phases[step_idx]
        tick = _build_tick_payload(
            step=step_idx,
            base_timestamp_ms=base_ts,
            step_length_s=1.0,
            traci_snapshot=snapshot,
            tls_id="J_CENTER",
            phase_index=step_idx,
            phase_state=phase_state,
        )
        ticks.append(tick)

        assert required_keys.issubset(tick.keys())
        assert tick["timestamp_ms"] == base_ts + step_idx * 1000
        assert set(tick["traffic_lights"][0]["state"]).issubset({"G", "g", "y", "r", "R"})
        assert tick["metrics"]["total_co2_mg_s"] == pytest.approx(
            sum(v["co2_mg_s"] for v in tick["vehicles"])
        )
        assert tick["metrics"]["avg_wait_time_s"] == pytest.approx(
            sum(v["waiting_time_s"] for v in tick["vehicles"]) / len(tick["vehicles"])
        )

        # EV (`Zero/default`) must emit zero CO2 on every simulation tick
        for veh in tick["vehicles"]:
            if veh_emissions[veh["id"]] == "Zero/default":
                assert veh["co2_mg_s"] == 0.0

        cumulative_co2 += tick["metrics"]["total_co2_mg_s"]
        assert cumulative_co2 >= prev_cumulative_co2
        prev_cumulative_co2 = cumulative_co2

    # Confirm signal switch from WE-green (step 0) to SN-green (step 2) flips bus waiting time to 0
    step0_bus = next(v for v in ticks[0]["vehicles"] if v["id"] == "veh_1")
    step2_bus = next(v for v in ticks[2]["vehicles"] if v["id"] == "veh_1")
    assert step0_bus["waiting_time_s"] == pytest.approx(4.0)
    assert step2_bus["waiting_time_s"] == pytest.approx(0.0)
    assert step2_bus["speed_mps"] > step0_bus["speed_mps"]
    assert cumulative_co2 == pytest.approx(14800.0)
