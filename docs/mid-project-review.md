# EcoTwin — Week 1, Week 2 & Mid-Project Review Audit Report

- **Project:** Project 3 — *"EcoTwin": Reinforcement Learning for Urban Carbon Dispersal*
- **Role:** Senior QA Automation & Debugging Engineer (integration & Mid-Review sign-off)
- **Branch:** `samarth-maske` (synced with `origin/main` `2528c37` and `origin/srujith` `87d390c`)
- **Date:** 2026-12-29
- **Overall Automated Mid-Review Status:** **PASS (66/66 pytest, 0 warnings; 8/8 vitest across 3 test files)**

---

## 1. Milestone Checklist vs. Official Project Specification

| Milestone | Track | Official Requirement | Status | Verified Evidence |
| --- | --- | --- | --- | --- |
| **Week 1** | Backend & ML | Configure SUMO environment, mock city grid, realistic traffic demand routing | **DONE** *(1 non-blocking topology note)* | `grid.sumocfg`, `grid.net.xml`, `grid.rou.xml` (`emissionClass="HBEFA3/PC_G_EU4"`), `Backend/sumo_files/grid.*`, `EcoTwin_SUMO_MainTech.ipynb` (Return code 0), `tests/test_sumo_*.py` |
| **Week 1** | Frontend | Build React app, integrate Leaflet/Deck.gl, base city grid view | **DONE** | `frontend/src/App.jsx` (`MapContainer`, `TileLayer`, `CityGrid`, `Intersections`, `TrafficSignals`), `__tests__/mapRender.test.jsx` |
| **Week 2** | Backend & ML | Wrap SUMO in OpenAI Gym custom environment with multi-objective reward (penalizing wait times & localized CO2 buildup) | **DONE** | `Backend/app/rl/reward.py`, `Backend/app/rl/sumo_env.py` (`EcoTwinSumoEnv`), `tests/test_gym_env_contract.py`, `tests/test_mid_review_audit.py` |
| **Week 2** | Backend API | FastAPI & WebSockets streaming live simulation state (vehicle positions, carbon levels, light states) | **DONE** | `Backend/app/main.py` (`@app.websocket("/ws/simulation")` + Phase 6/7 REST routes), `Backend/app/services/metrics_store.py` (`set_latest_tick`/`get_latest_tick`), `Backend/app/services/simulation_runner.py` (`_collect_live_tick`) |
| **Week 2** | Frontend | Connect frontend via WebSockets to receive live coordinates and render moving vehicle dots | **DONE** | `frontend/src/App.jsx` (`<LiveVehicles />` rendering CO2-colored `<CircleMarker>` dots + live CO2 card), `__tests__/liveVehicleStream.test.jsx`, `__tests__/midReviewMemoryCheck.test.jsx` |
| **Mid-Project Review** | Backend & ML (Simulation Audit) | Prove SUMO environment runs correctly and API streams raw vehicle and emissions data | **PASS** *(offline mocked CI verified)* | `tests/test_mid_review_audit.py` (4/4 pass), `tests/test_ws_stream_contract.py` (6/6 pass), `tests/test_traci_extraction.py` (17/17 pass), `tests/test_sumo_tick_pipeline.py` (2/2 pass) |
| **Mid-Project Review** | Frontend (Rendering Check) | Ensure map UI renders live traffic updates without memory leaks | **PASS** | `__tests__/midReviewMemoryCheck.test.jsx` (2/2 pass): 200 streamed ticks with bounded DOM count (`12 + 3 = 15` markers), 5× mount/unmount cycles closing 5/5 WebSockets and clearing polling timers |

---

## 2. Verified Test Outputs (2026-12-29)

### Backend (`.\.venv\Scripts\python.exe -m pytest -v`)
- Environment: `win32 -- Python 3.14.7, pytest-9.2.0, pluggy-1.7.0`
- Result: **`66 passed in 1.12s`** (`0 failed`, `0 skipped`, `0 warnings`).
- Key Mid-Review assertions proved:
  - `EcoTwinSumoEnv` wraps TraCI, calls `setPhase`, returns finite `[avg_wait, avg_speed, *co2_grid, phase]` observations, penalizes localized CO2 hotspots strictly worse than uniform same-total CO2, truncates cleanly at `max_steps`, and closes cleanly.
  - `simulation_runner._collect_live_tick()` emits raw vehicle WGS84 coordinates, speeds, waiting times, CO2 rates, carbon grid cells, traffic light states, and consistent aggregates passing `validate_ws_tick_payload()` and `validate_ws_frame_sequence()`.
  - `metrics_store` enforces `MAX_METRICS_HISTORY = 10_000` strictly across `10_500` ingested ticks and deep-copies `latest_tick`.
  - `Backend/app/main.py` declares `@app.websocket("/ws/simulation")` alongside all Phase 6 & 7 REST endpoints.

### Frontend (`npm --prefix __tests__ test`)
- Runner: `vitest run` (`v3.2.7`, `jsdom`)
- Result: **`Test Files  3 passed (3)`**, **`Tests  8 passed (8)`** (`Duration  2.62s`):
  - `liveVehicleStream.test.jsx`: 3 passed (`58ms`)
  - `mapRender.test.jsx`: 3 passed (`433ms`)
  - `midReviewMemoryCheck.test.jsx`: 2 passed (`762ms`) — includes clicking real `"Start Simulation"`, confirming live CO2 card (`3.25 g/s`), streaming 200 ticks with exact bounded marker count, malformed JSON resilience, and 5× mount/unmount WebSocket + timer leak checks.

*(Minor test-noise note: `mapRender.test.jsx` logs React `act(...)` warnings from background polling timers inside the un-mocked `App` mount; all 3 assertions pass.)*

---

## 3. Open Follow-Up Notes (Non-Blocking for Mid-Review)

1. **SUMO topology typo (`grid.edg.xml` / `grid.net.xml`):** Edge `e_11_12` still points `from="n11" to="n21"` instead of `to="n12"` (duplicating `e_11_21`). Left unmodified so `grid.edg.xml` and compiled `grid.net.xml` stay in sync because `netconvert` is not installed on this Windows host. Fix when SUMO is available: update `to="n12"` in `grid.edg.xml`, re-run `netconvert`, and copy to `Backend/sumo_files/`.
2. **Live binary check:** This Windows sandbox has no local `sumo`/`netconvert` binary, so CI audit tests verify all SUMO/RL/WebSocket flows deterministically via mocked TraCI. Live SUMO execution remains backed by the Colab notebook (`EcoTwin_SUMO_MainTech.ipynb`, Return code 0) and Srujith's `Backend/README.md` run verification.
3. **Vite `/ws` dev proxy:** In local development with Vite + Uvicorn on separate ports, add a `/ws` WebSocket proxy entry (matching `/api`) in `frontend/vite.config.js` when running end-to-end manually.
4. **Next milestones (Week 3, Days 15–21):** PPO/DQN training with Ray RLlib, dynamic carbon heatmap overlay layer on the React map, and Docker reproducibility validation.
