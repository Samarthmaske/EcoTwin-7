"""Manage one SUMO simulation and its worker-owned TraCI connection."""

import os
import math
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.services.metrics_store import add_edge_metrics, add_emissions, add_intersection_metrics, add_metrics, clear_metrics
from app.services.episode_metrics_store import store_episode_summary
from app.services.episode_telemetry import EpisodeTelemetry
from app.services.q_learning import LearningParameters, QLearningAgent
from app.services.rl_controller import RLEpisodeController, validate_live_signal
from app.services.rl_metrics_store import add_rl_metric, clear_rl_metrics
from app.services.rl_policy import PolicyStore
from app.services.rl_environment import REWARD_V1, STATE_V1, RewardConfiguration, StateRepresentation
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


def _get_step_delay_seconds() -> float:
    """Read optional wall-clock pacing, defaulting to unpaced execution."""
    try:
        delay = float(os.environ.get("ECO_TWIN_STEP_DELAY_SECONDS", "0"))
    except (TypeError, ValueError):
        return 0.0
    return delay if math.isfinite(delay) and delay > 0 else 0.0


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
    average_speed_mps = (
        sum(traci.vehicle.getSpeed(vehicle_id) for vehicle_id in vehicle_ids) / vehicle_count
        if vehicle_count
        else 0.0
    )
    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "simulation_time": float(traci.simulation.getTime()),
        "vehicle_count": vehicle_count,
        "average_speed_mps": average_speed_mps,
        "average_speed_kmh": average_speed_mps * 3.6,
        "vehicle_density_vehicles_per_km": vehicle_count / network_length_km,
    }


def _collect_emissions(
    traci: Any,
    simulation_time: float,
    cumulative_mg: float | None,
    emission_classes: set[str],
    classified_vehicle_ids: set[str],
) -> tuple[dict[str, Any], float | None]:
    """Aggregate SUMO's last-step vehicle CO2 rates and integrate over deltaT."""
    vehicle_ids = traci.vehicle.getIDList()
    rates: list[float] = []
    unavailable_count = 0
    for vehicle_id in vehicle_ids:
        try:
            if vehicle_id not in classified_vehicle_ids:
                emission_classes.add(str(traci.vehicle.getEmissionClass(vehicle_id)))
                classified_vehicle_ids.add(vehicle_id)
            rate = float(traci.vehicle.getCO2Emission(vehicle_id))
            if not math.isfinite(rate) or rate < 0:
                unavailable_count += 1
            else:
                rates.append(rate)
        except Exception:
            unavailable_count += 1
    complete = unavailable_count == 0
    rate_sum = sum(rates) if complete else None
    delta_t: float | None = None
    try:
        delta_t = float(traci.simulation.getDeltaT())
    except (TypeError, ValueError, AttributeError):
        delta_t = None
    if complete and rate_sum is not None:
        if delta_t is None or not math.isfinite(delta_t) or delta_t <= 0:
            complete = False
            rate_sum = None
            cumulative_mg = None
        elif cumulative_mg is not None:
            cumulative_mg += rate_sum * delta_t
    elif not complete:
        cumulative_mg = None
    snapshot = {
        "simulation_time": simulation_time,
        "emission_rate_mg_per_s": rate_sum,
        "cumulative_emissions_g": cumulative_mg / 1000 if cumulative_mg is not None else None,
        "measurement_status": "available" if complete else "unavailable",
        "unavailable_vehicle_count": unavailable_count,
        "active_vehicle_count": len(vehicle_ids),
        "step_length_s": delta_t,
        "emission_classes": sorted(emission_classes),
    }
    return snapshot, cumulative_mg


def _collect_edge_metrics(traci: Any, edge_ids: list[str], simulation_time: float) -> dict[str, Any]:
    """Collect a consistent per-edge snapshot using the worker-owned TraCI session."""
    edges = []
    for edge_id in edge_ids:
        vehicle_count = int(traci.edge.getLastStepVehicleNumber(edge_id))
        average_speed_mps = float(traci.edge.getLastStepMeanSpeed(edge_id)) if vehicle_count else 0.0
        edges.append({
            "edge_id": edge_id,
            "vehicle_count": vehicle_count,
            "average_speed_mps": average_speed_mps,
            "average_speed_kmh": average_speed_mps * 3.6,
            "simulation_time": simulation_time,
        })
    return {"simulation_time": simulation_time, "edges": edges}


def _collect_intersection_metrics(traci: Any, simulation_time: float) -> dict[str, Any]:
    """Collect live signal data and unique vehicles on each controlled node's approaches."""
    intersections = []
    for traffic_light_id in traci.trafficlight.getIDList():
        incoming_edges = sorted({
            traci.lane.getEdgeID(connection[0])
            for connection in traci.trafficlight.getControlledLinks(traffic_light_id)
            for connection in connection
            if connection and not connection[0].startswith(":")
            and not traci.lane.getEdgeID(connection[0]).startswith(":")
        })
        vehicle_ids = {
            vehicle_id
            for edge_id in incoming_edges
            for vehicle_id in traci.edge.getLastStepVehicleIDs(edge_id)
        }
        intersections.append({
            "intersection_id": traffic_light_id,
            "signal_state": traci.trafficlight.getRedYellowGreenState(traffic_light_id),
            "phase_index": int(traci.trafficlight.getPhase(traffic_light_id)),
            "phase_duration_s": float(traci.trafficlight.getPhaseDuration(traffic_light_id)),
            "phase_elapsed_s": float(traci.trafficlight.getSpentDuration(traffic_light_id)),
            "vehicle_count": len(vehicle_ids),
            "vehicle_count_method": "unique vehicles on incoming external edges",
            "incoming_edge_ids": incoming_edges,
        })
    return {"simulation_time": simulation_time, "intersections": intersections}


def _run_worker(
    simulation_id: str,
    mode: str = "dashboard",
    seed: int | None = None,
    rl_session: RLEpisodeController | None = None,
    policy_store: PolicyStore | None = None,
) -> None:
    global _status, _exit_code, _error, _stop_requested, _active
    traci = None
    error_message: str | None = None
    simulation_completed = False
    telemetry: EpisodeTelemetry | None = None
    try:
        traci, sumolib = _load_sumo_tools()
        network_length_km = _network_length_km(sumolib)
        comparison_end_time = (
            get_simulation_config_status().get("simulation_end")
            if mode in {"fixed_baseline", "training", "evaluation"}
            else None
        )
        step_delay_seconds = _get_step_delay_seconds()
        sumo_binary = "sumo-gui" if os.environ.get("ECOTWIN_SUMO_GUI", "").lower() in {"1", "true", "yes"} else "sumo"
        sumo_args = [sumo_binary, "-c", str(SUMO_CONFIG_PATH.resolve())]
        if seed is not None:
            sumo_args.extend(("--seed", str(seed)))
        traci.start(sumo_args)
        if rl_session is not None:
            validate_live_signal(traci)
            rl_session.initialize(traci)
        if mode in {"fixed_baseline", "training", "evaluation"}:
            telemetry = EpisodeTelemetry(simulation_id, mode, seed)
            telemetry.initialize(traci)
        cumulative_emissions_mg: float | None = 0.0
        emission_classes: set[str] = set()
        classified_vehicle_ids: set[str] = set()
        edge_ids = [edge_id for edge_id in traci.edge.getIDList() if not edge_id.startswith(":")]
        while True:
            if _stop_event.is_set():
                break
            traci.simulationStep()
            if rl_session is not None:
                for rl_metric in rl_session.on_step(traci):
                    add_rl_metric(rl_metric)
                    if (
                        mode == "training"
                        and rl_metric.get("kind") == "reward"
                        and rl_metric.get("q_value_after_update") is not None
                        and policy_store is not None
                    ):
                        # Atomic latest-policy writes make completed transition updates recoverable on interruption.
                        policy_store.save_agent(rl_session.agent)
            metrics = _collect_metrics(traci, network_length_km)
            emissions, cumulative_emissions_mg = _collect_emissions(
                traci,
                metrics["simulation_time"],
                cumulative_emissions_mg,
                emission_classes,
                classified_vehicle_ids,
            )
            add_metrics(metrics, simulation_id)
            add_emissions(emissions, simulation_id)
            if telemetry is not None:
                telemetry.observe(traci, metrics, emissions)
            add_edge_metrics(_collect_edge_metrics(traci, edge_ids, metrics["simulation_time"]), simulation_id)
            add_intersection_metrics(_collect_intersection_metrics(traci, metrics["simulation_time"]), simulation_id)
            if comparison_end_time is not None and metrics["simulation_time"] >= float(comparison_end_time):
                simulation_completed = True
                break
            if traci.simulation.getMinExpectedNumber() == 0:
                simulation_completed = True
                break
            if step_delay_seconds and _stop_event.wait(step_delay_seconds):
                break
    except Exception as error:
        error_message = f"SUMO simulation failed: {error}"
    finally:
        if rl_session is not None and traci is not None:
            try:
                for rl_metric in rl_session.finish(traci, completed=simulation_completed and error_message is None):
                    add_rl_metric(rl_metric)
                if mode == "training" and simulation_completed and error_message is None and policy_store is not None:
                    policy_store.save_agent(rl_session.agent)
            except Exception as rl_error:
                if error_message is None:
                    error_message = f"RL episode finalization failed: {rl_error}"
        if telemetry is not None:
            episode_summary = telemetry.summary(simulation_completed, error_message)
            if rl_session is not None:
                episode_summary["rl"] = rl_session.episode_summary()
            store_episode_summary(episode_summary)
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


def _start_simulation(
    mode: str = "dashboard",
    seed: int | None = None,
    learning_parameters: LearningParameters | None = None,
    training_context: dict[str, Any] | None = None,
    policy_path: Path | str | None = None,
    state_representation: StateRepresentation = STATE_V1,
    reward_configuration: RewardConfiguration = REWARD_V1,
) -> dict[str, Any]:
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
        rl_session: RLEpisodeController | None = None
        policy_store: PolicyStore | None = None
        if mode in {"training", "evaluation"}:
            if policy_path is None and state_representation == STATE_V1 and reward_configuration == REWARD_V1:
                policy_store = PolicyStore()
            else:
                policy_store = PolicyStore(policy_path or PolicyStore().path, state_representation, reward_configuration)
            try:
                if mode == "training":
                    if policy_store.path.is_file():
                        agent = policy_store.load_agent(seed=seed, parameters=learning_parameters)
                    else:
                        agent = QLearningAgent(
                            parameters=learning_parameters,
                            seed=seed,
                            state_representation=state_representation,
                        )
                else:
                    agent = policy_store.load_agent(seed=seed)
                if mode == "training" and training_context:
                    agent.training_configuration = dict(training_context)
            except (RuntimeError, ValueError) as error:
                raise RuntimeError(str(error)) from error
            rl_session = RLEpisodeController(
                agent, mode, str(uuid.uuid4()), episode_seed=seed,
                reward_configuration=reward_configuration,
            )

        _simulation_id = str(uuid.uuid4())
        if rl_session is not None:
            rl_session.simulation_id = _simulation_id
        clear_metrics(_simulation_id)
        if mode in {"training", "evaluation"}:
            clear_rl_metrics(_simulation_id)
        _status = "running"
        _exit_code = None
        _error = None
        _stop_requested = False
        _active = True
        _stop_event.clear()
        _worker = threading.Thread(
            target=_run_worker,
            args=(_simulation_id, mode, seed, rl_session, policy_store),
            name=f"sumo-{_simulation_id}",
            daemon=True,
        )
        _worker.start()
        return {"simulation_id": _simulation_id, "status": _status, "mode": mode, "seed": seed}


def start_simulation() -> dict[str, Any]:
    """Start the existing dashboard simulation with untouched fixed-time control."""
    return _start_simulation(mode="dashboard")


def start_fixed_baseline(seed: int) -> dict[str, Any]:
    return _start_simulation(mode="fixed_baseline", seed=seed)


def start_rl_training(
    seed: int,
    learning_parameters: LearningParameters | None = None,
    training_context: dict[str, Any] | None = None,
    *,
    policy_path: Path | str | None = None,
    state_representation: StateRepresentation = STATE_V1,
    reward_configuration: RewardConfiguration = REWARD_V1,
) -> dict[str, Any]:
    return _start_simulation(
        mode="training",
        seed=seed,
        learning_parameters=learning_parameters,
        training_context=training_context,
        policy_path=policy_path,
        state_representation=state_representation,
        reward_configuration=reward_configuration,
    )


def start_rl_evaluation(
    seed: int,
    *,
    policy_path: Path | str | None = None,
    state_representation: StateRepresentation = STATE_V1,
    reward_configuration: RewardConfiguration = REWARD_V1,
) -> dict[str, Any]:
    return _start_simulation(
        mode="evaluation", seed=seed, policy_path=policy_path,
        state_representation=state_representation, reward_configuration=reward_configuration,
    )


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
