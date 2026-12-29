"""EcoTwin multi-objective Reinforcement Learning reward functions."""

from __future__ import annotations

import math
from typing import Sequence


def _require_non_negative_finite(value: float, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"Expected numeric value for {name}, got {value!r}.")
    numeric = float(value)
    if not math.isfinite(numeric) or numeric < 0.0:
        raise ValueError(f"{name} must be finite and >= 0, got {numeric!r}.")
    return numeric


def compute_reward(
    *,
    avg_wait_time_s: float,
    co2_grid_mg_s: Sequence[float],
    alpha_wait: float = 1.0,
    beta_co2: float = 0.001,
    gamma_hotspot: float = 0.002,
) -> float:
    """Compute EcoTwin's negative multi-objective RL reward.

    Penalizes:
    1. Average vehicle waiting time (`avg_wait_time_s`).
    2. Total carbon emission rate across the city grid (`sum(co2_grid_mg_s)`).
    3. Localized CO2 hotspot excess (`max(co2_grid_mg_s) - mean(co2_grid_mg_s)`),
       rewarding the RL agent for actively flushing smog pockets.
    """
    wait = _require_non_negative_finite(avg_wait_time_s, "avg_wait_time_s")
    a = _require_non_negative_finite(alpha_wait, "alpha_wait")
    b = _require_non_negative_finite(beta_co2, "beta_co2")
    g = _require_non_negative_finite(gamma_hotspot, "gamma_hotspot")

    if a == 0.0 and b == 0.0 and g == 0.0:
        raise ValueError("At least one reward weight must be > 0.")
    if not co2_grid_mg_s:
        raise ValueError("co2_grid_mg_s must contain at least one grid cell.")

    cells = [
        _require_non_negative_finite(val, f"co2_grid_mg_s[{idx}]")
        for idx, val in enumerate(co2_grid_mg_s)
    ]
    total_co2 = sum(cells)
    mean_co2 = total_co2 / len(cells)
    hotspot_excess = max(cells) - mean_co2

    penalty = (a * wait) + (b * total_co2) + (g * hotspot_excess)
    return 0.0 if penalty == 0.0 else -penalty
