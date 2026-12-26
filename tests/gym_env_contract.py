"""Day 8 OpenAI Gym / Gymnasium contract helpers and multi-objective reward for EcoTwin.

Implements a dependency-free mock environment matching the EcoTwin Week 2 RL spec:
- Discrete traffic light phase action space (e.g., 4 phases).
- Continuous observation vector containing queue/wait time, localized CO2 grid cells,
  average speed, and current traffic light phase index.
- Multi-objective reward function penalizing wait time, total CO2 emissions, and
  localized CO2 hotspot buildup ("smog pockets").
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Any


def _validate_non_negative_finite(value: Any, name: str) -> float:
    """Validate that a numeric input is finite, non-boolean, and >= 0."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"Expected numeric value for {name}, got {value!r}")
    val = float(value)
    if not math.isfinite(val) or val < 0.0:
        raise ValueError(f"{name} must be finite and >= 0, got {val!r}")
    return val


def compute_ecotwin_reward(
    *,
    avg_wait_time_s: float,
    co2_grid_mg_s: list[float],
    alpha_wait: float = 1.0,
    beta_co2: float = 0.001,
    gamma_hotspot: float = 0.002,
) -> float:
    """Compute EcoTwin's negative multi-objective RL reward.

    Reward formula:
        r = -(alpha_wait * avg_wait_time_s
              + beta_co2 * total_co2
              + gamma_hotspot * hotspot_excess)

    where `hotspot_excess = max(co2_grid) - mean(co2_grid)` captures localized smog
    concentration spikes above the grid average so flushing pollution pockets is
    explicitly rewarded relative to letting CO2 pool at one intersection.
    """
    wait = _validate_non_negative_finite(avg_wait_time_s, "avg_wait_time_s")
    a = _validate_non_negative_finite(alpha_wait, "alpha_wait")
    b = _validate_non_negative_finite(beta_co2, "beta_co2")
    g = _validate_non_negative_finite(gamma_hotspot, "gamma_hotspot")

    if a == 0.0 and b == 0.0 and g == 0.0:
        raise ValueError("At least one reward weight must be > 0.")

    if not co2_grid_mg_s:
        raise ValueError("co2_grid_mg_s must contain at least one grid cell.")

    validated_cells = [
        _validate_non_negative_finite(cell, f"co2_grid_mg_s[{idx}]")
        for idx, cell in enumerate(co2_grid_mg_s)
    ]

    total_co2 = sum(validated_cells)
    mean_co2 = total_co2 / len(validated_cells)
    hotspot_excess = max(validated_cells) - mean_co2

    penalty = (a * wait) + (b * total_co2) + (g * hotspot_excess)
    return 0.0 if penalty == 0.0 else -penalty


@dataclass(frozen=True)
class EcoTwinEnvConfig:
    """Configuration bounds for the canonical EcoTwin mock RL environment."""

    num_phases: int = 4
    num_grid_cells: int = 4
    max_steps: int = 60
    alpha_wait: float = 1.0
    beta_co2: float = 0.001
    gamma_hotspot: float = 0.002


class EcoTwinMockEnv:
    """Lightweight Gymnasium-style environment contract harness for EcoTwin RL QA tests."""

    def __init__(self, config: EcoTwinEnvConfig | None = None) -> None:
        self.config = config or EcoTwinEnvConfig()
        if self.config.num_phases < 2:
            raise ValueError("num_phases must be >= 2.")
        if self.config.num_grid_cells < 1:
            raise ValueError("num_grid_cells must be >= 1.")
        if self.config.max_steps < 1:
            raise ValueError("max_steps must be >= 1.")

        self.obs_dim = 2 + self.config.num_grid_cells + 1  # wait, speed, grid..., phase
        self._rng = random.Random(0)
        self._step_count = 0
        self._phase = 0
        self._wait_time_s = 0.0
        self._avg_speed_mps = 0.0
        self._co2_grid: list[float] = [0.0] * self.config.num_grid_cells
        self._initialized = False

    def _build_obs(self) -> list[float]:
        return [
            self._wait_time_s,
            self._avg_speed_mps,
            *self._co2_grid,
            float(self._phase),
        ]

    def reset(self, *, seed: int | None = None) -> tuple[list[float], dict[str, Any]]:
        """Reset environment state deterministically when `seed` is provided."""
        if seed is not None:
            self._rng = random.Random(seed)

        self._step_count = 0
        self._phase = 0
        self._wait_time_s = round(self._rng.uniform(2.0, 10.0), 3)
        self._avg_speed_mps = round(self._rng.uniform(4.0, 12.0), 3)
        self._co2_grid = [
            round(self._rng.uniform(400.0, 1800.0), 3)
            for _ in range(self.config.num_grid_cells)
        ]
        self._initialized = True

        info = {
            "step": self._step_count,
            "phase": self._phase,
            "total_co2_mg_s": sum(self._co2_grid),
        }
        return self._build_obs(), info

    def step(
        self, action: int
    ) -> tuple[list[float], float, bool, bool, dict[str, Any]]:
        """Advance one simulation tick and return `(obs, reward, terminated, truncated, info)`."""
        if not self._initialized:
            raise RuntimeError("Environment must be reset() before calling step().")
        if isinstance(action, bool) or not isinstance(action, int):
            raise ValueError(f"Action must be an int, got {action!r}")
        if not (0 <= action < self.config.num_phases):
            raise ValueError(
                f"Action {action} out of bounds [0, {self.config.num_phases - 1}]."
            )

        self._step_count += 1
        self._phase = action

        # Target cell served by the selected signal phase experiences partial flushing;
        # unserved cells accumulate mild traffic/CO2 buildup.
        flushed_idx = action % self.config.num_grid_cells
        updated_grid: list[float] = []
        for idx, val in enumerate(self._co2_grid):
            if idx == flushed_idx:
                updated_grid.append(max(0.0, val * 0.75))
            else:
                updated_grid.append(val + self._rng.uniform(20.0, 120.0))
        self._co2_grid = updated_grid

        max_cell = max(self._co2_grid)
        self._wait_time_s = max(0.0, self._wait_time_s + (0.5 if max_cell > 1600.0 else -0.4))
        self._avg_speed_mps = max(0.0, min(16.6, 13.89 - 0.15 * self._wait_time_s))

        reward = compute_ecotwin_reward(
            avg_wait_time_s=self._wait_time_s,
            co2_grid_mg_s=self._co2_grid,
            alpha_wait=self.config.alpha_wait,
            beta_co2=self.config.beta_co2,
            gamma_hotspot=self.config.gamma_hotspot,
        )
        terminated = False
        truncated = self._step_count >= self.config.max_steps
        info = {
            "step": self._step_count,
            "phase": self._phase,
            "avg_wait_time_s": self._wait_time_s,
            "total_co2_mg_s": sum(self._co2_grid),
            "hotspot_co2_mg_s": max_cell,
        }
        return self._build_obs(), reward, terminated, truncated, info
