
import {
  MapContainer,
  TileLayer,
  Polyline,
  CircleMarker,
  Popup
} from "react-leaflet";
import { useEffect, useRef, useState } from "react";

import "leaflet/dist/leaflet.css";
import "./App.css";

// Dashboard statistics
function DashboardStats({ metrics, loading, error }) {
  const stats = [
    {
      title: "Total Vehicles",
      value: metrics ? metrics.vehicle_count.toLocaleString() : "--",
      unit: "Vehicles in simulation",
      icon: "🚗"
    },
    {
      title: "Average Speed",
      value: metrics ? `${metrics.average_speed_kmh.toFixed(1)} km/h` : "--",
      unit: "Average vehicle speed",
      icon: "🏎️"
    },
    {
      title: "Traffic Density",
      value: metrics ? `${metrics.vehicle_density_vehicles_per_km.toFixed(2)} vehicles/km` : "--",
      unit: "Vehicles per kilometre of road",
      icon: "🚦"
    },
    {
      title: "CO₂ Emissions",
      value: "Unavailable",
      unit: "Not provided by the backend API",
      icon: "🌱"
    }
  ];

  return (
    <section className="dashboard-stats">
      {stats.map((stat, index) => (
        <div className="stat-card" key={index}>
          <div className="stat-heading">
            <span>{stat.title}</span>
            <span className="stat-icon">{stat.icon}</span>
          </div>

          <h2>{stat.value}</h2>
          <p>{stat.unit}</p>
        </div>
      ))}
      {loading && <p className="metrics-status" role="status">Loading live metrics…</p>}
      {error && <p className="metrics-error" role="alert">Could not load metrics: {error}</p>}
    </section>
  );
}

// City grid visualization
function CityGrid() {
  const centerLat = 16.9891;
  const centerLng = 82.2475;
  const gridSize = 0.002;
  const lineCount = 10;

  const gridLines = [];

  // Generate horizontal grid lines
  for (let i = -lineCount; i <= lineCount; i++) {
    const lat = centerLat + i * gridSize;

    gridLines.push([
      [lat, centerLng - lineCount * gridSize],
      [lat, centerLng + lineCount * gridSize]
    ]);
  }

  // Generate vertical grid lines
  for (let i = -lineCount; i <= lineCount; i++) {
    const lng = centerLng + i * gridSize;

    gridLines.push([
      [centerLat - lineCount * gridSize, lng],
      [centerLat + lineCount * gridSize, lng]
    ]);
  }

  return (
    <>
      {gridLines.map((line, index) => (
        <Polyline
          key={index}
          positions={line}
          pathOptions={{
            color: "#16845b",
            weight: 1,
            opacity: 0.65,
            dashArray: "5, 5"
          }}
        />
      ))}
    </>
  );
}

// Illustrative city grid intersection markers
function Intersections() {
  const centerLat = 16.9891;
  const centerLng = 82.2475;
  const gridSize = 0.002;

  const intersections = [
    [-2, -2],
    [-2, 0],
    [-2, 2],
    [0, -2],
    [0, 0],
    [0, 2],
    [2, -2],
    [2, 0],
    [2, 2]
  ];

  return (
    <>
      {intersections.map(([row, col], index) => (
        <CircleMarker
          key={index}
          center={[
            centerLat + row * gridSize,
            centerLng + col * gridSize
          ]}
          radius={6}
          pathOptions={{
            color: "#ffffff",
            weight: 2,
            fillColor: "#e67e22",
            fillOpacity: 1
          }}
        >
          <Popup>
            City Grid Intersection {index + 1}
          </Popup>
        </CircleMarker>
      ))}
    </>
  );
}

// Illustrative traffic signal markers
function TrafficSignals() {
  const centerLat = 16.9891;
  const centerLng = 82.2475;
  const gridSize = 0.002;

  const signals = [
    {
      name: "Traffic Signal 1",
      position: [centerLat - 2 * gridSize, centerLng - gridSize],
      color: "#2ecc71",
      status: "Normal Traffic Flow"
    },
    {
      name: "Traffic Signal 2",
      position: [centerLat, centerLng + gridSize],
      color: "#f1c40f",
      status: "Moderate Congestion"
    },
    {
      name: "Traffic Signal 3",
      position: [centerLat + 2 * gridSize, centerLng - gridSize],
      color: "#e74c3c",
      status: "Heavy Congestion"
    }
  ];

  return (
    <>
      {signals.map((signal, index) => (
        <CircleMarker
          key={index}
          center={signal.position}
          radius={8}
          pathOptions={{
            color: "#ffffff",
            weight: 2,
            fillColor: signal.color,
            fillOpacity: 1
          }}
        >
          <Popup>
            <strong>{signal.name}</strong>
            <br />
            Status: {signal.status}
          </Popup>
        </CircleMarker>
      ))}
    </>
  );
}

// Main application
function App() {
  const [metrics, setMetrics] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [simulationStatus, setSimulationStatus] = useState(null);
  const [statusLoading, setStatusLoading] = useState(true);
  const [actionInProgress, setActionInProgress] = useState("");
  const [simulationError, setSimulationError] = useState("");
  const actionLock = useRef(false);

  useEffect(() => {
    let isMounted = true;

    const fetchDashboardData = async () => {
      try {
        const [statusResponse, metricsResponse] = await Promise.all([
          fetch("/api/simulation/status"),
          fetch("/api/metrics/latest")
        ]);

        if (!statusResponse.ok) {
          throw new Error(`Status request failed with HTTP ${statusResponse.status}`);
        }
        if (!metricsResponse.ok) {
          throw new Error(`Metrics request failed with HTTP ${metricsResponse.status}`);
        }

        const [statusData, metricsData] = await Promise.all([
          statusResponse.json(),
          metricsResponse.json()
        ]);
        if (isMounted) {
          setSimulationStatus(statusData);
          setMetrics(metricsData.metrics);
          setError("");
        }
      } catch (fetchError) {
        if (isMounted) {
          setError(fetchError.message || "Please check the backend connection.");
        }
      } finally {
        if (isMounted) {
          setLoading(false);
          setStatusLoading(false);
        }
      }
    };

    fetchDashboardData();
    const intervalId = window.setInterval(fetchDashboardData, 2000);

    return () => {
      isMounted = false;
      window.clearInterval(intervalId);
    };
  }, []);

  const handleSimulationAction = async (action) => {
    if (actionLock.current) return;

    actionLock.current = true;
    setActionInProgress(action);
    setSimulationError("");

    try {
      const response = await fetch(`/api/simulation/${action}`, { method: "POST" });
      let data;
      try {
        data = await response.json();
      } catch {
        data = {};
      }

      if (!response.ok) {
        throw new Error(data.detail || data.error || `Request failed with HTTP ${response.status}`);
      }

      setSimulationStatus(data);
      const statusResponse = await fetch("/api/simulation/status");
      if (!statusResponse.ok) {
        throw new Error(`Status request failed with HTTP ${statusResponse.status}`);
      }
      setSimulationStatus(await statusResponse.json());
    } catch (actionError) {
      setSimulationError(actionError.message || "Please check the backend connection.");
    } finally {
      actionLock.current = false;
      setActionInProgress("");
    }
  };

  const currentStatus = simulationStatus?.status || "idle";
  const statusLabels = {
    idle: "Idle",
    running: "Running",
    completed: "Completed",
    error: "Error"
  };
  const statusLabel = statusLabels[currentStatus] || "Unknown";

  return (
    <div className="app">

      {/* Application Header */}
      <header className="header">
        <h1>EcoTwin</h1>
        <p>Urban Traffic & Carbon Monitoring</p>
      </header>

      {/* Dashboard Statistics */}
      <DashboardStats metrics={metrics} loading={loading} error={error} />

      {/* Simulation Controls */}
      <section className="simulation-controls" aria-label="Simulation controls">
        <div className="simulation-status" aria-live="polite">
          <span className="simulation-status-label">Simulation status</span>
          <strong className={`status-${currentStatus}`}>{statusLoading ? "Checking…" : statusLabel}</strong>
          {currentStatus === "error" && simulationStatus?.error && (
            <span className="simulation-detail">{simulationStatus.error}</span>
          )}
        </div>
        <div className="simulation-buttons">
          <button
            type="button"
            className="simulation-button start-button"
            onClick={() => handleSimulationAction("run")}
            disabled={currentStatus === "running" || Boolean(actionInProgress) || statusLoading}
          >
            {actionInProgress === "run" ? "Starting…" : "Start Simulation"}
          </button>
          <button
            type="button"
            className="simulation-button stop-button"
            onClick={() => handleSimulationAction("stop")}
            disabled={currentStatus !== "running" || Boolean(actionInProgress)}
          >
            {actionInProgress === "stop" ? "Stopping…" : "Stop Simulation"}
          </button>
        </div>
        {simulationError && <p className="simulation-error" role="alert">Simulation request failed: {simulationError}</p>}
      </section>

      {/* City Map */}
      <main className="map-section">
        <MapContainer
          center={[16.9891, 82.2475]}
          zoom={14}
          scrollWheelZoom={true}
          className="city-map"
        >
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />

          <CityGrid />
          <Intersections />
          <TrafficSignals />

        </MapContainer>

        {/* Map Legend */}
        <div className="map-legend">
          <h3>Map Legend</h3>
          <p>Illustrative markers — not live simulation data</p>

          <div className="legend-item">
            <span className="legend-intersection"></span>
            <span>City Intersections</span>
          </div>

          <div className="legend-item">
            <span className="legend-grid"></span>
            <span>City Grid</span>
          </div>

          <div className="legend-item">
            <span className="legend-road"></span>
            <span>Existing Roads</span>
          </div>

          <div className="legend-item">
            <span className="signal-green"></span>
            <span>Normal Traffic</span>
          </div>

          <div className="legend-item">
            <span className="signal-yellow"></span>
            <span>Moderate Congestion</span>
          </div>

          <div className="legend-item">
            <span className="signal-red"></span>
            <span>Heavy Congestion</span>
          </div>

        </div>
      </main>

    </div>
  );
}

export default App;
