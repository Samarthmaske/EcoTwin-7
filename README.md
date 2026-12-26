# EcoTwin – Backend Implementation Progress Report

## 1. Overview

The backend development focused on building the API foundation for the EcoTwin Urban Traffic & Carbon Monitoring project.

A FastAPI application was developed to communicate with the SUMO traffic simulator, manage simulation execution, and collect real-time traffic metrics using TraCI.

The backend provides REST API endpoints that allow the frontend to start and stop simulations, monitor simulation status, and retrieve traffic-related information.

## 2. Technologies Used

- **Python** – Backend development
- **FastAPI** – REST API development
- **Uvicorn** – ASGI server for running the application
- **SUMO** – Urban traffic simulation
- **TraCI** – Communication with and control of the SUMO simulation
- **sumolib** – SUMO network information and utility functions
- **Pydantic** – API data validation through FastAPI
- **Threading and Locks** – Background simulation execution and thread safety

## 3. Implemented Features

### 3.1 FastAPI Application Setup

- Created the backend application using FastAPI.
- Configured Uvicorn as the development server.
- Organized backend code into application and service modules.
- Implemented basic health-check and welcome endpoints.

### 3.2 SUMO Configuration Management

- Implemented a service to check SUMO availability.
- Verified the existence of the SUMO configuration, network, and route files.
- Retrieved simulation configuration details, including simulation start and end times.
- Added a readiness check to determine whether the simulation can be executed.

### 3.3 SUMO Simulation Execution

- Integrated SUMO execution with the FastAPI backend using TraCI.
- Implemented an API to start the traffic simulation.
- Added simulation status monitoring.
- Implemented simulation stop functionality.
- Generated unique simulation IDs to identify individual runs.
- Prevented multiple simultaneous simulations within the backend process.
- Used background execution to avoid blocking API requests.

### 3.4 Live Traffic Metrics Collection

Implemented TraCI-based traffic data collection during simulation execution.

The backend collects the following metrics:

| Metric | Description |
|---|---|
| Vehicle Count | Number of vehicles currently present in the network |
| Average Speed (m/s) | Average speed of vehicles in metres per second |
| Average Speed (km/h) | Average vehicle speed converted to kilometres per hour |
| Traffic Density | Number of vehicles per kilometre of external road length |
| Simulation Time | Current SUMO simulation time |
| Timestamp | UTC timestamp of the collected metrics |

**Note:** Average speed is reported as zero when no vehicles are present. Traffic density is calculated using the total length of external directed network edges, excluding internal connector edges.

### 3.5 Metrics Storage

- Implemented a thread-safe metrics storage service.
- Maintained the latest traffic metrics snapshot.
- Stored historical simulation metrics for retrieval.
- Limited the in-memory history to a maximum of 10,000 snapshots.
- Provided separate API endpoints for retrieving the latest metrics and historical data.

### 3.6 API Documentation

FastAPI automatically generates interactive API documentation through Swagger UI.

Available documentation:

```text
http://127.0.0.1:8000/docs
```

## 4. Project Structure

```text
Backend/
├── app/
│   ├── __init__.py
│   ├── main.py
│   └── services/
│       ├── simulation_config.py
│       ├── simulation_runner.py
│       └── metrics_store.py
│
├── data/
├── logs/
├── sumo_files/
│   ├── grid.nod.xml
│   ├── grid.edg.xml
│   ├── grid.net.xml
│   ├── grid.rou.xml
│   └── grid.sumocfg
│
├── requirements.txt
└── README.md
```

**Note:** The SUMO configuration and network files are maintained by the Main Tech team. They must be available inside `Backend/sumo_files/` for the backend to run the simulation.

## 5. API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/` | Returns the backend welcome message |
| GET | `/health` | Checks backend health |
| GET | `/api/simulation/config` | Retrieves SUMO configuration and readiness |
| POST | `/api/simulation/run` | Starts a SUMO simulation |
| GET | `/api/simulation/status` | Retrieves the current simulation status |
| POST | `/api/simulation/stop` | Requests the active simulation to stop |
| GET | `/api/metrics/latest` | Retrieves the latest traffic metrics |
| GET | `/api/metrics/history` | Retrieves historical traffic metrics |

## 6. Running the Backend

### 6.1 Navigate to the Backend Directory

```bash
cd Backend
```

### 6.2 Create a Virtual Environment

```bash
python -m venv venv
```

### 6.3 Activate the Virtual Environment

For Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, you can use the virtual environment's Python interpreter directly.

### 6.4 Install Dependencies

```bash
pip install -r requirements.txt
```

### 6.5 SUMO and TraCI Setup

Ensure SUMO is installed and its Python tools are accessible to the Python interpreter.

The backend requires the `traci` and `sumolib` Python modules to communicate with SUMO and inspect its network.

These modules are provided through the SUMO installation's Python tools. Their availability must be verified in the environment running the backend.

### 6.6 Start the Backend Server

From the `Backend` directory:

```bash
.\venv\Scripts\python.exe -m uvicorn app.main:app --reload --workers 1
```

The backend will normally be available at:

```text
http://127.0.0.1:8000
```

API documentation:

```text
http://127.0.0.1:8000/docs
```

**Important:** Use a single Uvicorn worker because the current simulation runner and metrics storage maintain in-memory state within one backend process.

## 7. Testing and Verification

The backend APIs were tested using Swagger UI and the actual SUMO configuration.

The following functionality was verified:

- Backend health-check endpoint returned HTTP 200.
- SUMO configuration readiness check returned HTTP 200.
- Simulation successfully started.
- Simulation status was retrieved successfully.
- Simulation completed with exit code 0.
- Latest traffic metrics were retrieved successfully.
- Historical traffic metrics were retrieved successfully.
- Vehicle count, average speed, and traffic density values were collected during simulation execution.
- A stop request against an already-completed simulation returned the appropriate no-running-simulation message.

The implementation was also tested for duplicate simulation prevention and simulation stop handling during development.

## 8. Development Outcome

Successfully developed the initial EcoTwin backend with FastAPI and SUMO integration.

The backend can execute traffic simulations, monitor their status, and collect traffic metrics through TraCI. It exposes REST APIs that can be consumed by the React frontend for traffic monitoring and visualization.

## 9. Future Work

- Integrate backend APIs with the React frontend.
- Display live vehicle count, average speed, and traffic density.
- Visualize historical traffic metrics using dashboard charts.
- Connect simulation outputs with the geographical city map.
- Integrate environmental indicators such as CO₂ emissions.
- Develop and integrate Reinforcement Learning models for traffic optimization.
- Support dynamic traffic signal control and optimization.