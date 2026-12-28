# EcoTwin QA Automation — Week 2 Write-Up (Days 8–9 Snapshot)

- **Role:** Senior QA Automation & Debugging Engineer
- **Branch:** `samarth-maske` (synced with `main` at `4dc2f71`)
- **Date Range:** Week 2 (through 2026-12-28; Days 8–9 completed so far)
- **Scope:** Teammate backend integration & gap completion, OpenAI Gym / Gymnasium environment contract & multi-objective reward testing, FastAPI backend service unit tests, WebSocket live-stream schema & frame-ordering validation, and frontend live WebSocket vehicle-dot rendering contract tests.

> [!NOTE]
> Per project rules, full Week 2 closure occurs at Day 14. This write-up reflects verified work completed through Day 9 without fabricating Days 10–14.

---

## 1. Delivered Work (Verified Against `git log` & Working Tree)

| Item | Commit / Status | Message / Summary | Key Files Added/Updated |
| --- | --- | --- | --- |
| Main Sync & Backend Integration + Day 8 | `4dc2f71` *(committed & pushed to `main` and `samarth-maske`)* | `feat(qa): integrate srujith backend, complete week 1 gaps, and add day 8 gym env tests` | Merged `origin/srujith` (`1f99cc0`, `ef99d3d`, `5c80ff1`), resolved `.gitignore`, added `Backend/app/__init__.py`, `Backend/app/services/__init__.py`, populated `Backend/sumo_files/grid.*`, added explicit `emissionClass="HBEFA3/PC_G_EU4"` to `grid.rou.xml`, added `total_co2_mg_s` & `average_waiting_time_s` to `Backend/app/services/simulation_runner.py`, committed `docs/weekly-writeups/week-1-writeup.txt`, added `tests/gym_env_contract.py`, `tests/test_gym_env_contract.py`, `tests/test_backend_services.py` |
| Day 9 | *(this commit)* | `test(ws): add websocket stream contract, live render tests, and week 2 write-up` | `tests/ws_stream_contract.py`, `tests/test_ws_stream_contract.py`, `__tests__/liveVehicleStream.test.jsx`, `docs/weekly-writeups/week-2-writeup.md`, `docs/weekly-writeups/week-2-writeup.txt` |

All committed messages through `4dc2f71` follow Conventional Commits and exceed the 56-character minimum length requirement.

---

## 2. Week 2 Test Coverage Summary

### Backend QA Suite (`pytest`) — **62 tests total**
- **Week 1 Baseline (carried forward) — 41 tests**
  - Smoke & harness (3), SUMO `.sumocfg` (9), `.net.xml` (5), `.rou.xml` (5), TraCI extraction (17), Week 1 tick pipeline integration (2).
- **Day 8 — Backend Services (`tests/test_backend_services.py`) — 3 tests**
  - `metrics_store` thread-safe copy semantics, `limit` slicing, and `clear_metrics()`.
  - `simulation_config.get_simulation_config_status()` locating all bundled `Backend/sumo_files/grid.*` XML inputs (`begin=0.0`, `end=300.0`).
  - `simulation_runner._collect_metrics()` preserving all 6 legacy fields while adding `total_co2_mg_s` and `average_waiting_time_s` (plus empty-network zero-safety).
- **Day 8 — Gym Environment & Reward (`tests/test_gym_env_contract.py`) — 12 tests**
  - Optimal `0.0` reward for zero-wait, zero-emission fleets.
  - Strict monotonicity against waiting time and total CO2.
  - Localized CO2 hotspot penalty (`max(co2_grid) - mean(co2_grid)`) strictly penalizing smog pockets more than uniform same-total CO2 (`0.002 * 2400.0` delta verified).
  - Parameterized rejection of negative/non-finite metrics, empty grids, and all-zero weights.
  - Seeded `reset()` determinism, `reset()`-before-`step()` guard, invalid action rejection, and clean episode truncation at `max_steps` with finite observations and rewards.
- **Day 9 — WebSocket Live-Stream Contract (`tests/test_ws_stream_contract.py`) — 6 tests**
  - Canonical `sample_simulation_tick` fixture passes validation and JSON round-trip.
  - Empty-vehicle frame validates cleanly with `0.0` aggregates.
  - Rejection of non-dict payloads, missing required tick keys, out-of-bounds WGS84 coords, duplicate vehicle IDs, negative speed, `NaN`/`inf` emissions/CO2 ppm, and invalid TLS signal characters.
  - Aggregate consistency checks catching mismatches between `metrics` and `vehicles[]`.
  - Sequence validation enforcing strictly increasing `step` and non-decreasing `timestamp_ms`.

### Frontend QA Suite (`vitest` + `jsdom`) — **6 tests across 2 files**
- **Base Leaflet Map Render (`__tests__/mapRender.test.jsx`) — 3 tests**
  - Header/subtitle, `MapContainer` coordinate/zoom bounds, and OpenStreetMap HTTPS `TileLayer` against real `frontend/src/App.jsx`.
- **Day 9 — Live WebSocket Vehicle Dots (`__tests__/liveVehicleStream.test.jsx`) — 3 tests**
  - Renders moving vehicle dots and removes departed vehicles across streamed WebSocket frames.
  - Ignores malformed JSON frames safely without crashing.
  - Closes the WebSocket cleanly on unmount (preventing listener/memory leaks).

---

## 3. Verified Test Outputs

### Backend (`.\.venv\Scripts\python.exe -m pytest -v`)
- Environment: `win32 -- Python 3.14.7, pytest-9.2.0, pluggy-1.7.0`
- Result: **`62 passed in 2.70s`** (`0 failed`, `0 skipped`, `0 warnings`).

### Frontend (`npm --prefix __tests__ test`)
- Runner: `vitest run` (`v3.2.7`, `jsdom`)
- Result: **`Test Files  2 passed (2)`**, **`Tests  6 passed (6)`** (`liveVehicleStream.test.jsx` `151ms`, `mapRender.test.jsx` `626ms`; total duration `4.55s`).

---

## 4. Open Risks, Teammate Findings & Remaining Week 2 Items

- **Unmerged teammate commit observed (`origin/srujith`):** `eb5e76b` (*"Add simulation start and stop controls to dashboard"*, modifying `frontend/src/App.css`, `frontend/src/App.jsx`, and `frontend/vite.config.js`). Not yet merged into `main` or `samarth-maske`.
- **Open SUMO topology bug (`grid.edg.xml` / `grid.net.xml`):** Edge `e_11_12` still has `from="n11" to="n21"` instead of `to="n12"` (duplicating `e_11_21`). Left unmodified because `netconvert` is not installed in this environment. Needs regeneration via `netconvert` and copy into `Backend/sumo_files/`.
- **Resolved Week 1 warning:** Explicit `emissionClass="HBEFA3/PC_G_EU4"` was added to `grid.rou.xml` and `Backend/sumo_files/grid.rou.xml`, eliminating the previous `UserWarning`.
- **Remaining Week 2 items (Days 10–14):**
  - Integrate `eb5e76b` frontend start/stop controls and add Vitest tests for control state transitions.
  - Live FastAPI WebSocket endpoint (`/ws/simulation`) integration tests once backend streaming route is implemented.
  - Real `gymnasium` / Ray RLlib wrapper smoke tests and Mid-Project Simulation Audit checklist.
