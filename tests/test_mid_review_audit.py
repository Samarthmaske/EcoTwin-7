"""Mid-Project Review audit tests proving SUMO RL env, live WS streaming, and bounded memory."""

from __future__ import annotations

import ast
import math
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from tests.ws_stream_contract import (
    validate_ws_frame_sequence,
    validate_ws_tick_payload,
)


def _ensure_backend_on_path(project_root: Path) -> None:
    backend_dir = str((project_root / "Backend").resolve())
    if backend_dir not in sys.path:
        sys.path.insert(0, backend_dir)


def _build_full_mock_traci(
    vehicles_seq: list[dict[str, dict[str, float | tuple[float, float]]]],
    *,
    tls_id: str = "n11",
) -> MagicMock:
    """Create a stateful mocked TraCI client supporting positions, CO2, wait, and TLS phases."""
    state = {"idx": 0, "phase": 0, "sim_time": 0.0}
    traci = MagicMock(name="traci")

    def _current_fleet() -> dict[str, dict[str, float | tuple[float, float]]]:
        return vehicles_seq[min(state["idx"], len(vehicles_seq) - 1)]

    def _step() -> None:
        state["idx"] += 1
        state["sim_time"] += 1.0

    def _set_phase(tid: str, phase: int) -> None:
        assert tid == tls_id
        state["phase"] = int(phase)

    traci.simulationStep.side_effect = _step
    traci.simulation.getTime.side_effect = lambda: state["sim_time"]
    traci.simulation.getMinExpectedNumber.side_effect = (
        lambda: max(0, len(vehicles_seq) - state["idx"])
    )
    traci.vehicle.getIDList.side_effect = lambda: tuple(_current_fleet().keys())
    traci.vehicle.getSpeed.side_effect = lambda vid: float(_current_fleet()[vid]["speed_mps"])  # type: ignore[arg-type]
    traci.vehicle.getWaitingTime.side_effect = lambda vid: float(_current_fleet()[vid]["waiting_time_s"])  # type: ignore[arg-type]
    traci.vehicle.getCO2Emission.side_effect = lambda vid: float(_current_fleet()[vid]["co2_mg_s"])  # type: ignore[arg-type]
    traci.vehicle.getPosition.side_effect = lambda vid: _current_fleet()[vid]["pos"]
    traci.trafficlight.getIDList.side_effect = lambda: (tls_id,)
    traci.trafficlight.getPhase.side_effect = lambda _tid: state["phase"]
    traci.trafficlight.getPhaseDuration.side_effect = lambda _tid: 35.0
    traci.trafficlight.getSpentDuration.side_effect = lambda _tid: 5.0
    traci.trafficlight.getRedYellowGreenState.side_effect = lambda _tid: (
        "GGrr" if state["phase"] % 2 == 0 else "rrGG"
    )
    traci.trafficlight.setPhase.side_effect = _set_phase
    return traci


@pytest.mark.gym
@pytest.mark.integration
def test_mid_review_backend_sumo_gym_env_runs_and_computes_hotspot_reward(
    project_root: Path,
) -> None:
    """Prove production `Backend/app/rl/sumo_env.py` wraps TraCI and rewards flushing smog pockets."""
    _ensure_backend_on_path(project_root)
    from app.rl.reward import compute_reward
    from app.rl.sumo_env import EcoTwinSumoEnv

    # Hotspot check on production reward module
    uniform = compute_reward(avg_wait_time_s=3.0, co2_grid_mg_s=[1000.0, 1000.0, 1000.0, 1000.0])
    hotspot = compute_reward(avg_wait_time_s=3.0, co2_grid_mg_s=[3400.0, 200.0, 200.0, 200.0])
    assert hotspot < uniform

    fleet_seq = [
        {
            "veh_0": {"speed_mps": 9.0, "waiting_time_s": 0.0, "co2_mg_s": 1400.0, "pos": (100.0, 200.0)},
            "veh_1": {"speed_mps": 0.0, "waiting_time_s": 8.0, "co2_mg_s": 2500.0, "pos": (200.0, 100.0)},
        },
        {
            "veh_0": {"speed_mps": 6.0, "waiting_time_s": 1.0, "co2_mg_s": 1200.0, "pos": (140.0, 200.0)},
            "veh_1": {"speed_mps": 5.0, "waiting_time_s": 0.0, "co2_mg_s": 2200.0, "pos": (200.0, 150.0)},
        },
        {
            "veh_0": {"speed_mps": 10.0, "waiting_time_s": 0.0, "co2_mg_s": 1100.0, "pos": (100.0, 100.0)},
            "veh_1": {"speed_mps": 8.0, "waiting_time_s": 0.0, "co2_mg_s": 1500.0, "pos": (300.0, 300.0)},
        },
    ]
    mock_traci = _build_full_mock_traci(fleet_seq)
    env = EcoTwinSumoEnv(
        tls_id="n11",
        num_phases=4,
        num_grid_cells=4,
        max_steps=2,
        traci_client=mock_traci,
    )

    obs, info = env.reset(seed=42)
    assert len(obs) == env.obs_dim == 7
    assert info["vehicle_count"] == 2
    assert all(math.isfinite(x) and x >= 0.0 for x in obs)

    obs_1, r_1, term_1, trunc_1, info_1 = env.step(1)
    assert term_1 is False
    assert trunc_1 is False
    assert info_1["phase"] == 1
    assert math.isfinite(r_1) and r_1 < 0.0
    assert all(math.isfinite(x) and x >= 0.0 for x in obs_1)

    obs_2, r_2, _term_2, trunc_2, info_2 = env.step(2)
    assert trunc_2 is True
    assert info_2["phase"] == 2
    assert math.isfinite(r_2) and r_2 < 0.0
    assert r_2 > r_1  # Lower wait and lower CO2 must yield a strictly better reward
    assert all(math.isfinite(x) and x >= 0.0 for x in obs_2)

    mock_traci.trafficlight.setPhase.assert_any_call("n11", 1)
    mock_traci.trafficlight.setPhase.assert_any_call("n11", 2)
    env.close()


@pytest.mark.ws
@pytest.mark.integration
def test_mid_review_backend_streams_valid_raw_vehicle_and_co2_ticks(
    project_root: Path,
) -> None:
    """Prove `simulation_runner._collect_live_tick` emits valid raw vehicle & CO2 frames."""
    _ensure_backend_on_path(project_root)
    from app.services import metrics_store, simulation_runner

    fleet_seq = [
        {
            "veh_0": {"speed_mps": 8.0, "waiting_time_s": 0.0, "co2_mg_s": 1350.0, "pos": (120.0, 200.0)},
            "veh_1": {"speed_mps": 0.0, "waiting_time_s": 10.0, "co2_mg_s": 2400.0, "pos": (200.0, 110.0)},
        },
        {
            "veh_0": {"speed_mps": 10.0, "waiting_time_s": 0.0, "co2_mg_s": 1200.0, "pos": (160.0, 200.0)},
            "veh_1": {"speed_mps": 6.5, "waiting_time_s": 0.0, "co2_mg_s": 1950.0, "pos": (200.0, 160.0)},
        },
    ]
    mock_traci = _build_full_mock_traci(fleet_seq)
    metrics_store.clear_metrics("audit-sim-1")

    frames = []
    base_ts = 1700000000000
    for step in range(2):
        tick = simulation_runner._collect_live_tick(
            mock_traci,
            step=step,
            timestamp_ms=base_ts + step * 1000,
        )
        assert validate_ws_tick_payload(tick) == []
        metrics_store.set_latest_tick(tick)
        fetched = metrics_store.get_latest_tick()
        assert fetched == tick
        frames.append(tick)
        mock_traci.simulationStep()

    assert validate_ws_frame_sequence(frames) == []
    # Mutating fetched tick must not mutate stored state
    fetched_copy = metrics_store.get_latest_tick()
    assert fetched_copy is not None
    fetched_copy["vehicles"].clear()
    assert len(metrics_store.get_latest_tick()["vehicles"]) == 2  # type: ignore[index]


@pytest.mark.integration
def test_mid_review_metrics_store_memory_is_strictly_bounded(project_root: Path) -> None:
    """Ensure high-volume simulation ingestion never exceeds `MAX_METRICS_HISTORY`."""
    _ensure_backend_on_path(project_root)
    from app.services import metrics_store

    metrics_store.clear_metrics("mem-audit")
    overflow = metrics_store.MAX_METRICS_HISTORY + 500
    for step in range(overflow):
        metrics_store.add_metrics({"simulation_time": float(step), "vehicle_count": step % 20})

    history = metrics_store.get_metrics_history()
    assert len(history) == metrics_store.MAX_METRICS_HISTORY
    assert history[0]["simulation_time"] == 500.0
    assert history[-1]["simulation_time"] == float(overflow - 1)
    metrics_store.clear_metrics()


@pytest.mark.ws
@pytest.mark.unit
def test_mid_review_fastapi_main_exposes_ws_simulation_route(project_root: Path) -> None:
    """Verify `Backend/app/main.py` declares the `@app.websocket('/ws/simulation')` endpoint."""
    main_py = project_root / "Backend" / "app" / "main.py"
    tree = ast.parse(main_py.read_text(encoding="utf-8"), filename=str(main_py))

    ws_paths: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for dec in node.decorator_list:
                if (
                    isinstance(dec, ast.Call)
                    and isinstance(dec.func, ast.Attribute)
                    and dec.func.attr == "websocket"
                    and dec.args
                    and isinstance(dec.args[0], ast.Constant)
                ):
                    ws_paths.append(str(dec.args[0].value))

    assert "/ws/simulation" in ws_paths
