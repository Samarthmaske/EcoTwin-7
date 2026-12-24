# EcoTwin QA Automation — Week 1 Write-Up (Days 1–7)

- **Role:** Senior QA Automation & Debugging Engineer
- **Branch:** `samarth-maske`
- **Date Range:** Week 1 (Days 1–7, closing 2026-12-24)
- **Scope:** Backend QA harness (`pytest`), isolated frontend QA harness (`vitest` + `jsdom`), SUMO XML validators (`.sumocfg`, `.net.xml`, `.rou.xml`), TraCI mock telemetry extraction, and end-of-week SUMO tick pipeline integration tests.

---

## 1. Delivered Work by Day (Verified Against `git log`)

| Day | Commit | Message | Key Files Added/Updated |
| --- | --- | --- | --- |
| Day 1 | `20e90f6` | `test(qa): initialize pytest test harness, fixtures, and repository smoke checks` | `.gitignore`, `pytest.ini`, `tests/__init__.py`, `tests/conftest.py`, `tests/requirements-qa.txt`, `tests/test_qa_harness_smoke.py` |
| Day 2 | `1daa9d8` | `test(frontend): configure vitest jsdom harness and base leaflet map render tests` | `__tests__/package.json`, `__tests__/package-lock.json`, `__tests__/setupTests.js`, `__tests__/vitest.config.mjs`, `__tests__/mapRender.test.jsx` |
| Day 3 | `c419f77` | `test(sumo): add sumocfg validation tests for inputs, step-length, and output flags` | `tests/sumo_config_validator.py`, `tests/test_sumo_config.py`, `tests/fixtures/sumo/ecotwin_grid.sumocfg` (plus initial net/rou stubs) |
| Day 4 | `220fa17` | `test(sumo): add net.xml validation tests for edges, junctions, tls logic, and bounds` | `tests/sumo_net_validator.py`, `tests/test_sumo_network.py`, `tests/fixtures/sumo/ecotwin_grid.net.xml` |
| Day 5 | `ca42dfb` | `test(sumo): add rou.xml validation tests for vehicle types, emissions, and routes` | `tests/sumo_rou_validator.py`, `tests/test_sumo_routes.py`, `tests/fixtures/sumo/ecotwin_grid.rou.xml` |
| Day 6 | `1c810c8` | `test(sumo): add traci mocks and unit tests for speed, wait time, and co2 extraction` | `tests/traci_extractor.py`, `tests/test_traci_extraction.py` |
| Day 7 | *(this commit)* | `test(sumo): add week 1 tick pipeline integration tests and verified write-up` | `tests/test_sumo_tick_pipeline.py`, `docs/weekly-writeups/week-1-writeup.md` |

All committed messages from Days 1–6 (and Day 7) follow Conventional Commits and exceed the 56-character minimum length requirement.

---

## 2. Test Coverage Summary

### Backend QA Suite (`pytest`)
Configured in `pytest.ini` with strict markers (`unit`, `integration`, `sumo`, `gym`, `ws`, `rl`, `e2e`, `perf`) and `--strict-config`.

- **Smoke & Harness (`tests/test_qa_harness_smoke.py`) — 3 tests**
  - Python `>= 3.10` runtime check, QA directory/config layout, canonical simulation tick fixture contract.
- **SUMO Config (`tests/test_sumo_config.py`) — 9 tests**
  - Repository `.sumocfg` discovery & validation, multi-route support, malformed XML / missing inputs, invalid `<time>` / `<step-length>` cases, empty output tags, invalid boolean report flags.
- **SUMO Network (`tests/test_sumo_network.py`) — 5 tests**
  - Repository `.net.xml` validation, malformed XML / wrong root, out-of-bounds geographic coordinates, broken junctions / invalid lane physics, invalid `<tlLogic>` phases / connection links.
- **SUMO Routes (`tests/test_sumo_routes.py`) — 5 tests**
  - Repository `.rou.xml` validation cross-checked against paired `.net.xml`, malformed XML / missing `emissionClass`, negative depart / unknown references / duplicate IDs, unknown or disconnected edges, invalid `<flow>` time window and probability.
- **TraCI Extraction (`tests/test_traci_extraction.py`) — 17 tests**
  - Single-vehicle telemetry (`speed_mps`, `waiting_time_s`, `co2_mg_s`), multi-archetype aggregation (petrol, idling bus, zero-emission EV), empty-network zero-division safety, 11 parameterized corrupt/sentinel rejections (`INVALID_DOUBLE_VALUE = -1073741824.0`, negatives, `NaN`/`±inf`, wrong types), mid-step vanished vehicle handling (`skip_missing`), `sys.modules["traci"]` patching without a live SUMO binary, blank vehicle ID rejection.
- **Week 1 Tick Pipeline Integration (`tests/test_sumo_tick_pipeline.py`) — 2 tests**
  - Full `.sumocfg` → `.net.xml` → `.rou.xml` bundle validation gate (`step-length = 1.0`).
  - 4-step mocked TraCI sequence aligned to `J_CENTER` `<tlLogic>` phases (`Gr`, `yr`, `rG`, `ry`) and fixture vehicles (`veh_0`, `veh_1`, `veh_2`), verifying zero-emission EV invariance, signal-switch wait-time recovery, monotonically non-decreasing cumulative CO2 (`14800.0 mg` across 4 one-second steps), and canonical tick contract keys.

### Frontend QA Suite (`vitest` + `jsdom`)
Isolated under `__tests__/` so teammates' source files remain untouched.

- **Leaflet Map Render (`__tests__/mapRender.test.jsx`) — 3 tests**
  - Base map rendering and container assertions inside `jsdom`.

---

## 3. Verification Outputs

### Backend (`.\.venv\Scripts\python.exe -m pytest -v`)
- Environment: `win32 -- Python 3.14.7, pytest-9.2.0, pluggy-1.7.0`
- Result: **`41 passed in 2.13s`** (`0 failed`, `0 skipped`, `0 warnings`).

### Frontend (`npm --prefix __tests__ test`)
- Runner: `vitest run` (`v3.2.7`, `jsdom`)
- Result: **`Test Files  1 passed (1)`**, **`Tests  3 passed (3)`** (`mapRender.test.jsx`, `116ms`; total duration `2.73s`).

---

## 4. Risks, Observations & Week 2 Readiness

- **No live SUMO binary required for CI unit/contract tests:** All Week 1 XML validators, TraCI mocks, and tick pipeline tests run cleanly offline in under 3 seconds.
- **Cross-team integration boundary:** Once teammates commit production SUMO launcher, Gym environment, and FastAPI/WebSocket modules to the repo, Week 1 validators (`validate_sumocfg`, `validate_sumo_net`, `validate_sumo_routes`) will automatically discover and validate any new `.sumocfg`, `.net.xml`, and `.rou.xml` files.
- **Next milestone (Week 2, Days 8–14):** Gymnasium environment contract tests (`reset`/`step` spaces, reward shaping, termination/truncation), Ray RLlib smoke/gradient sanity checks, and FastAPI/WebSocket streaming schema & connection tests.
