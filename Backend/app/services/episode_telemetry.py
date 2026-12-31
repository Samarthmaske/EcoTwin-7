"""Per-run comparison metrics collected from the existing worker connection."""

from __future__ import annotations

from typing import Any

from app.services.rl_environment import (
    APPROACH_A_LANES,
    APPROACH_B_LANES,
    IntersectionThroughputTracker,
)


class EpisodeTelemetry:
    def __init__(self, simulation_id: str, mode: str, seed: int | None) -> None:
        self.simulation_id = simulation_id
        self.mode = mode
        self.seed = seed
        self.steps = 0
        self.start_time_s: float | None = None
        self.end_time_s: float | None = None
        self.waiting_vehicle_seconds = 0.0
        self.queue_sum_a = 0
        self.queue_sum_b = 0
        self.max_queue_a = 0
        self.max_queue_b = 0
        self.max_queue_total = 0
        self.speed_vehicle_steps = 0.0
        self.vehicle_steps = 0
        self.co2_emissions_g: float | None = 0.0
        self.throughput = IntersectionThroughputTracker()

    def initialize(self, traci: Any) -> None:
        self.start_time_s = float(traci.simulation.getTime())
        self.throughput.prime(traci)

    def observe(self, traci: Any, metrics: dict[str, Any], emissions: dict[str, Any]) -> None:
        now = float(metrics["simulation_time"])
        if self.start_time_s is None:
            self.start_time_s = now - float(traci.simulation.getDeltaT())
        self.end_time_s = now
        delta_t = float(traci.simulation.getDeltaT())
        queue_a = sum(int(traci.lane.getLastStepHaltingNumber(lane_id)) for lane_id in APPROACH_A_LANES)
        queue_b = sum(int(traci.lane.getLastStepHaltingNumber(lane_id)) for lane_id in APPROACH_B_LANES)
        self.steps += 1
        self.queue_sum_a += queue_a
        self.queue_sum_b += queue_b
        self.max_queue_a = max(self.max_queue_a, queue_a)
        self.max_queue_b = max(self.max_queue_b, queue_b)
        self.max_queue_total = max(self.max_queue_total, queue_a + queue_b)
        self.waiting_vehicle_seconds += (queue_a + queue_b) * delta_t

        count = int(metrics["vehicle_count"])
        if count:
            self.speed_vehicle_steps += float(metrics["average_speed_mps"]) * count
            self.vehicle_steps += count
        self.throughput.update(traci)
        if emissions.get("measurement_status") != "available":
            self.co2_emissions_g = None
        elif self.co2_emissions_g is not None:
            self.co2_emissions_g = emissions.get("cumulative_emissions_g")

    def summary(self, completed: bool, error: str | None = None) -> dict[str, Any]:
        crossings = self.throughput.total_crossings
        return {
            "simulation_id": self.simulation_id,
            "mode": self.mode,
            "seed": self.seed,
            "completed": bool(completed),
            "error": error,
            "simulation_start_s": self.start_time_s,
            "simulation_end_s": self.end_time_s,
            "simulation_duration_s": (
                max(0.0, self.end_time_s - self.start_time_s)
                if self.start_time_s is not None and self.end_time_s is not None
                else 0.0
            ),
            "steps": self.steps,
            "total_waiting_vehicle_seconds": self.waiting_vehicle_seconds,
            "average_waiting_time_s_per_n11_crossing": (
                self.waiting_vehicle_seconds / crossings if crossings else None
            ),
            "average_queue_approach_a": self.queue_sum_a / self.steps if self.steps else 0.0,
            "average_queue_approach_b": self.queue_sum_b / self.steps if self.steps else 0.0,
            "average_queue_total": (self.queue_sum_a + self.queue_sum_b) / self.steps if self.steps else 0.0,
            "maximum_queue_approach_a": self.max_queue_a,
            "maximum_queue_approach_b": self.max_queue_b,
            "maximum_queue_total": self.max_queue_total,
            "intersection_throughput": crossings,
            "intersection_throughput_approach_a": self.throughput.approach_a_crossings,
            "intersection_throughput_approach_b": self.throughput.approach_b_crossings,
            "average_vehicle_speed_mps": self.speed_vehicle_steps / self.vehicle_steps if self.vehicle_steps else 0.0,
            "average_vehicle_speed_kmh": self.speed_vehicle_steps * 3.6 / self.vehicle_steps if self.vehicle_steps else 0.0,
            "total_co2_emissions_g": self.co2_emissions_g,
            "max_red_interval_s": 45.0 if self.mode == "fixed_baseline" else None,
        }
