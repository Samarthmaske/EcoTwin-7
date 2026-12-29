"""OpenAI Gym / Gymnasium custom environment wrapping SUMO via TraCI for EcoTwin."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.rl.reward import compute_reward

try:
    import gymnasium as gym  # type: ignore[import-not-found]
    from gymnasium import spaces  # type: ignore[import-not-found]

    _BaseEnv: type[Any] = gym.Env
    _HAS_GYMNASIUM = True
except ImportError:  # pragma: no cover - lightweight environments without gymnasium
    spaces = None
    _BaseEnv = object
    _HAS_GYMNASIUM = False


@dataclass(frozen=True)
class SpaceDescriptor:
    """Fallback descriptor exposing shape/bounds when `gymnasium` is not installed."""

    kind: str
    shape: tuple[int, ...] | None = None
    n: int | None = None
    low: float | None = None
    high: float | None = None


class EcoTwinSumoEnv(_BaseEnv):
    """Multi-objective SUMO traffic signal control environment for Urban Carbon Dispersal.

    - Action space: Discrete traffic light phase index in `[0, num_phases - 1]`.
    - Observation vector: `[avg_wait_time_s, avg_speed_mps, *co2_grid_mg_s, phase_index]`.
    - Reward: Negative weighted sum of wait time, total CO2, and localized CO2 hotspot excess.

    Supports passing a `traci_client` directly for deterministic offline testing and CI audits
    without requiring a live SUMO binary.
    """

    metadata = {"render_modes": []}

    def __init__(
        self,
        *,
        sumo_config_path: str | Path | None = None,
        tls_id: str = "n11",
        num_phases: int = 4,
        num_grid_cells: int = 4,
        max_steps: int = 300,
        alpha_wait: float = 1.0,
        beta_co2: float = 0.001,
        gamma_hotspot: float = 0.002,
        traci_client: Any = None,
        grid_bounds: tuple[float, float, float, float] = (0.0, 0.0, 400.0, 400.0),
    ) -> None:
        if num_phases < 2:
            raise ValueError("num_phases must be >= 2.")
        if num_grid_cells < 1:
            raise ValueError("num_grid_cells must be >= 1.")
        if max_steps < 1:
            raise ValueError("max_steps must be >= 1.")

        self.sumo_config_path = Path(sumo_config_path) if sumo_config_path else None
        self.tls_id = tls_id
        self.num_phases = num_phases
        self.num_grid_cells = num_grid_cells
        self.max_steps = max_steps
        self.alpha_wait = alpha_wait
        self.beta_co2 = beta_co2
        self.gamma_hotspot = gamma_hotspot
        self.grid_bounds = grid_bounds

        self._injected_traci = traci_client
        self._traci: Any = traci_client
        self._owns_connection = False
        self._step_count = 0
        self._current_phase = 0
        self._initialized = False

        self.obs_dim = 2 + num_grid_cells + 1
        if _HAS_GYMNASIUM and spaces is not None:
            import numpy as np  # type: ignore[import-not-found]

            self.action_space = spaces.Discrete(num_phases)
            self.observation_space = spaces.Box(
                low=0.0, high=np.inf, shape=(self.obs_dim,), dtype=np.float32
            )
        else:
            self.action_space = SpaceDescriptor(kind="Discrete", n=num_phases)
            self.observation_space = SpaceDescriptor(
                kind="Box", shape=(self.obs_dim,), low=0.0, high=math.inf
            )

    def _compute_co2_grid(self, vehicle_ids: list[str]) -> list[float]:
        """Bucket per-vehicle CO2 emissions into `num_grid_cells` spatial grid cells."""
        grid = [0.0] * self.num_grid_cells
        xmin, ymin, xmax, ymax = self.grid_bounds
        span_x = max(xmax - xmin, 1.0)
        span_y = max(ymax - ymin, 1.0)
        side = max(1, int(math.isqrt(self.num_grid_cells)))

        for vid in vehicle_ids:
            co2 = max(0.0, float(self._traci.vehicle.getCO2Emission(vid)))
            if hasattr(self._traci.vehicle, "getPosition"):
                x, y = self._traci.vehicle.getPosition(vid)
                norm_x = min(max((float(x) - xmin) / span_x, 0.0), 0.999999)
                norm_y = min(max((float(y) - ymin) / span_y, 0.0), 0.999999)
                row = min(side - 1, int(norm_y * side))
                col = min(side - 1, int(norm_x * side))
                cell_idx = min(self.num_grid_cells - 1, row * side + col)
            else:
                cell_idx = 0
            grid[cell_idx] += co2
        return grid

    def _read_state(self) -> tuple[list[float], dict[str, Any]]:
        vehicle_ids = list(self._traci.vehicle.getIDList())
        count = len(vehicle_ids)
        if count:
            avg_wait = sum(float(self._traci.vehicle.getWaitingTime(v)) for v in vehicle_ids) / count
            avg_speed = sum(float(self._traci.vehicle.getSpeed(v)) for v in vehicle_ids) / count
        else:
            avg_wait = 0.0
            avg_speed = 0.0

        co2_grid = self._compute_co2_grid(vehicle_ids)
        phase = int(self._traci.trafficlight.getPhase(self.tls_id))
        self._current_phase = phase

        obs = [avg_wait, avg_speed, *co2_grid, float(phase)]
        info: dict[str, Any] = {
            "step": self._step_count,
            "simulation_time": float(self._traci.simulation.getTime()),
            "vehicle_count": count,
            "avg_wait_time_s": avg_wait,
            "avg_speed_mps": avg_speed,
            "co2_grid_mg_s": co2_grid,
            "total_co2_mg_s": sum(co2_grid),
            "hotspot_co2_mg_s": max(co2_grid),
            "phase": phase,
        }
        return obs, info

    def reset(
        self,
        *,
        seed: int | None = None,
        options: dict[str, Any] | None = None,
    ) -> tuple[list[float], dict[str, Any]]:
        """Start or restart the SUMO session and return the initial `(obs, info)`."""
        if _HAS_GYMNASIUM:
            super().reset(seed=seed)

        self._step_count = 0
        if self._injected_traci is not None:
            self._traci = self._injected_traci
            self._owns_connection = False
        else:
            if self.sumo_config_path is None or not self.sumo_config_path.is_file():
                raise RuntimeError("A valid `sumo_config_path` is required when no `traci_client` is injected.")
            import traci  # type: ignore[import-not-found]

            if self._owns_connection and self._traci is not None:
                self._traci.close()
            cmd = ["sumo", "-c", str(self.sumo_config_path.resolve())]
            if seed is not None:
                cmd.extend(["--seed", str(seed)])
            traci.start(cmd)
            self._traci = traci
            self._owns_connection = True

        self._initialized = True
        return self._read_state()

    def step(
        self, action: int
    ) -> tuple[list[float], float, bool, bool, dict[str, Any]]:
        """Apply a traffic light phase action, advance SUMO one step, and return Gymnasium tuple."""
        if not self._initialized or self._traci is None:
            raise RuntimeError("Environment must be reset() before calling step().")
        if isinstance(action, bool) or not isinstance(action, int):
            raise ValueError(f"Action must be an int, got {action!r}.")
        if not (0 <= action < self.num_phases):
            raise ValueError(f"Action {action} out of bounds [0, {self.num_phases - 1}].")

        self._traci.trafficlight.setPhase(self.tls_id, action)
        self._traci.simulationStep()
        self._step_count += 1

        obs, info = self._read_state()
        reward = compute_reward(
            avg_wait_time_s=info["avg_wait_time_s"],
            co2_grid_mg_s=info["co2_grid_mg_s"],
            alpha_wait=self.alpha_wait,
            beta_co2=self.beta_co2,
            gamma_hotspot=self.gamma_hotspot,
        )
        terminated = int(self._traci.simulation.getMinExpectedNumber()) == 0
        truncated = self._step_count >= self.max_steps
        return obs, reward, terminated, truncated, info

    def close(self) -> None:
        """Cleanly close the TraCI connection if owned by this environment."""
        if self._owns_connection and self._traci is not None:
            self._traci.close()
            self._owns_connection = False
        self._initialized = False
