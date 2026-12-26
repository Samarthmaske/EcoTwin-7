"""Day 8 unit tests for EcoTwin's OpenAI Gym environment contract and multi-objective reward."""

from __future__ import annotations

import math

import pytest

from tests.gym_env_contract import (
    EcoTwinEnvConfig,
    EcoTwinMockEnv,
    compute_ecotwin_reward,
)


@pytest.mark.gym
@pytest.mark.unit
def test_reward_is_zero_for_free_flowing_zero_emission_fleet() -> None:
    """Zero waiting time and zero CO2 across all cells must achieve optimal reward 0.0."""
    reward = compute_ecotwin_reward(avg_wait_time_s=0.0, co2_grid_mg_s=[0.0, 0.0, 0.0, 0.0])
    assert reward == 0.0


@pytest.mark.gym
@pytest.mark.unit
def test_reward_strictly_penalizes_wait_time_and_total_co2() -> None:
    """Increasing wait time or total CO2 must strictly reduce the RL reward."""
    base = compute_ecotwin_reward(avg_wait_time_s=2.0, co2_grid_mg_s=[500.0, 500.0, 500.0, 500.0])
    higher_wait = compute_ecotwin_reward(
        avg_wait_time_s=8.0, co2_grid_mg_s=[500.0, 500.0, 500.0, 500.0]
    )
    higher_co2 = compute_ecotwin_reward(
        avg_wait_time_s=2.0, co2_grid_mg_s=[900.0, 900.0, 900.0, 900.0]
    )

    assert higher_wait < base
    assert higher_co2 < base
    assert base < 0.0


@pytest.mark.gym
@pytest.mark.unit
def test_reward_penalizes_localized_co2_hotspot_worse_than_dispersed_grid() -> None:
    """Concentrated smog pocket must receive a worse reward than same-total uniform CO2."""
    uniform = compute_ecotwin_reward(
        avg_wait_time_s=4.0,
        co2_grid_mg_s=[1000.0, 1000.0, 1000.0, 1000.0],
        alpha_wait=1.0,
        beta_co2=0.001,
        gamma_hotspot=0.002,
    )
    hotspot = compute_ecotwin_reward(
        avg_wait_time_s=4.0,
        co2_grid_mg_s=[3400.0, 200.0, 200.0, 200.0],
        alpha_wait=1.0,
        beta_co2=0.001,
        gamma_hotspot=0.002,
    )

    # Both grids total 4000.0 mg/s, so hotspot excess drives the extra penalty.
    assert sum([1000.0, 1000.0, 1000.0, 1000.0]) == sum([3400.0, 200.0, 200.0, 200.0])
    assert hotspot < uniform
    assert (uniform - hotspot) == pytest.approx(0.002 * 2400.0)


@pytest.mark.gym
@pytest.mark.unit
@pytest.mark.parametrize(
    "kwargs",
    [
        {"avg_wait_time_s": -1.0, "co2_grid_mg_s": [100.0]},
        {"avg_wait_time_s": math.nan, "co2_grid_mg_s": [100.0]},
        {"avg_wait_time_s": 0.0, "co2_grid_mg_s": []},
        {"avg_wait_time_s": 0.0, "co2_grid_mg_s": [-5.0, 10.0]},
        {"avg_wait_time_s": 0.0, "co2_grid_mg_s": [math.inf]},
        {"avg_wait_time_s": 0.0, "co2_grid_mg_s": [10.0], "alpha_wait": 0.0, "beta_co2": 0.0, "gamma_hotspot": 0.0},
    ],
)
def test_reward_rejects_invalid_inputs_and_zero_weights(kwargs: dict[str, object]) -> None:
    """Reject negative/non-finite metrics, empty grids, and all-zero weights."""
    with pytest.raises(ValueError):
        compute_ecotwin_reward(**kwargs)  # type: ignore[arg-type]


@pytest.mark.gym
@pytest.mark.unit
def test_mock_env_reset_is_deterministic_with_seed() -> None:
    """Resetting two environments with the same seed yields identical observations and info."""
    env_a = EcoTwinMockEnv(EcoTwinEnvConfig(num_phases=4, num_grid_cells=4, max_steps=10))
    env_b = EcoTwinMockEnv(EcoTwinEnvConfig(num_phases=4, num_grid_cells=4, max_steps=10))

    obs_a, info_a = env_a.reset(seed=42)
    obs_b, info_b = env_b.reset(seed=42)

    assert len(obs_a) == env_a.obs_dim == 7
    assert obs_a == obs_b
    assert info_a == info_b
    assert all(math.isfinite(x) and x >= 0.0 for x in obs_a)


@pytest.mark.gym
@pytest.mark.unit
def test_mock_env_step_enforces_reset_and_action_bounds() -> None:
    """Require `reset()` before `step()` and reject out-of-range or boolean actions."""
    env = EcoTwinMockEnv(EcoTwinEnvConfig(num_phases=4))

    with pytest.raises(RuntimeError, match="reset"):
        env.step(0)

    env.reset(seed=7)
    for bad_action in (-1, 4, 1.5, True, "0"):
        with pytest.raises(ValueError):
            env.step(bad_action)  # type: ignore[arg-type]


@pytest.mark.gym
@pytest.mark.unit
def test_mock_env_full_episode_truncates_cleanly_with_finite_values() -> None:
    """Verify a complete rollout flushes active phases, stays finite, and truncates at max_steps."""
    env = EcoTwinMockEnv(EcoTwinEnvConfig(num_phases=4, num_grid_cells=4, max_steps=12))
    obs, _ = env.reset(seed=123)
    assert len(obs) == env.obs_dim

    rewards: list[float] = []
    truncated = False
    for step_idx in range(12):
        obs, reward, terminated, truncated, info = env.step(step_idx % 4)
        assert terminated is False
        assert math.isfinite(reward) and reward <= 0.0
        assert all(math.isfinite(x) and x >= 0.0 for x in obs)
        assert info["step"] == step_idx + 1
        assert info["phase"] == step_idx % 4
        rewards.append(reward)
        if step_idx < 11:
            assert truncated is False

    assert truncated is True
    assert len(rewards) == 12
