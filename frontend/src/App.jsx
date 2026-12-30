
import {
  MapContainer,
  TileLayer,
  Polyline,
  CircleMarker,
  Popup
} from "react-leaflet";
import { memo, useEffect, useMemo, useRef, useState } from "react";

import "leaflet/dist/leaflet.css";
import "./App.css";


// Dashboard statistics
const CONGESTION_THRESHOLDS = {
  heavySpeedKmh: 15,
  moderateSpeedKmh: 30,
  heavyDensityVehiclesPerKm: 40,
  moderateDensityVehiclesPerKm: 20
};

const INITIAL_METRICS = {
  vehicle_count: 0,
  average_speed_kmh: 0,
  vehicle_density_vehicles_per_km: 0
};

function sameEmissionSnapshot(previous, next) {
  return previous === next || Boolean(previous && next && ["simulation_time", "emission_rate_mg_per_s", "cumulative_emissions_g", "measurement_status", "unavailable_vehicle_count", "active_vehicle_count"].every((key) => previous[key] === next[key]));
}

function sameEmissionHistory(previous, next) {
  return previous.length === next.length && previous.every((item, index) => sameEmissionSnapshot(item, next[index]));
}

function classifyCongestion(metrics) {
  const speed = Number(metrics?.average_speed_kmh);
  const density = Number(metrics?.vehicle_density_vehicles_per_km);
  const vehicleCount = Number(metrics?.vehicle_count);
  if (!Number.isFinite(speed) || !Number.isFinite(density) || !Number.isFinite(vehicleCount) || vehicleCount <= 0) {
    return { label: "Unavailable", tone: "unavailable" };
  }
  if (speed <= CONGESTION_THRESHOLDS.heavySpeedKmh || density >= CONGESTION_THRESHOLDS.heavyDensityVehiclesPerKm) {
    return { label: "Heavy Congestion", tone: "heavy" };
  }
  if (speed <= CONGESTION_THRESHOLDS.moderateSpeedKmh || density >= CONGESTION_THRESHOLDS.moderateDensityVehiclesPerKm) {
    return { label: "Moderate Congestion", tone: "moderate" };
  }
  return { label: "Normal", tone: "normal" };
}

function classifyEdgeCongestion(edge, hasSnapshot) {
  if (!hasSnapshot) return { label: "No data", tone: "unavailable" };
  const vehicleCount = Number(edge?.vehicle_count);
  const speed = Number(edge?.average_speed_kmh);
  if (!Number.isFinite(vehicleCount) || vehicleCount < 0 || !Number.isFinite(speed) || vehicleCount === 0) {
    return { label: vehicleCount === 0 ? "No vehicles" : "Unavailable", tone: "unavailable" };
  }
  if (speed <= CONGESTION_THRESHOLDS.heavySpeedKmh) {
    return { label: "Heavy Congestion", tone: "heavy" };
  }
  if (speed <= CONGESTION_THRESHOLDS.moderateSpeedKmh) {
    return { label: "Moderate Congestion", tone: "moderate" };
  }
  return { label: "Normal", tone: "normal" };
}

function sameEdgeSnapshot(previous, next) {
  if (previous === next) return true;
  if (!previous || !next || previous.simulation_time !== next.simulation_time || previous.edges.length !== next.edges.length) return false;
  const fields = ["edge_id", "vehicle_count", "average_speed_mps", "average_speed_kmh", "simulation_time"];
  return previous.edges.every((edge, index) => fields.every((field) => edge[field] === next.edges[index]?.[field]));
}

function CongestionStatus({ metrics }) {
  const classification = classifyCongestion(metrics);
  const speed = Number(metrics?.average_speed_kmh);
  const density = Number(metrics?.vehicle_density_vehicles_per_km);
  const available = classification.tone !== "unavailable";
  return (
    <section className="congestion-card" aria-live="polite">
      <div className="congestion-heading"><div><h2>Traffic conditions</h2><p>Classification from current simulation metrics</p></div>
        <span className={`congestion-indicator congestion-${classification.tone}`}><span className="congestion-dot" />{classification.label}</span>
      </div>
      <div className="congestion-values">
        <span>Average speed <strong>{available ? `${speed.toFixed(1)} km/h` : "Unavailable"}</strong></span>
        <span>Vehicle density <strong>{available ? `${density.toFixed(2)} vehicles/km` : "Unavailable"}</strong></span>
      </div>
    </section>
  );
}

function sameHistorySummary(previous, next) {
  if (previous.length !== next.length) return false;
  if (previous.length === 0) return true;
  const fields = ["timestamp_utc", "simulation_time", "vehicle_count", "average_speed_mps", "average_speed_kmh", "vehicle_density_vehicles_per_km"];
  return previous.every((snapshot, index) => fields.every((field) => snapshot[field] === next[index]?.[field]));
}

function sameMetrics(previous, next) {
  if (previous === next) return true;
  if (!previous || !next) return false;
  return ["timestamp_utc", "simulation_time", "vehicle_count", "average_speed_mps", "average_speed_kmh", "vehicle_density_vehicles_per_km"]
    .every((field) => previous[field] === next[field]);
}

const DashboardStats = memo(function DashboardStats({ metrics, emissions, loading, error }) {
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
      value: emissions?.measurement_status === "available" && Number.isFinite(emissions.emission_rate_mg_per_s) ? `${emissions.emission_rate_mg_per_s.toFixed(1)} mg/s` : "Unavailable",
      unit: emissions?.measurement_status === "available" && Number.isFinite(emissions.cumulative_emissions_g) ? `${emissions.cumulative_emissions_g.toFixed(3)} g cumulative` : "Cumulative: unavailable",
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
});

function sampleSnapshots(snapshots, valueKey, maxPoints = 1200) {
  if (snapshots.length <= maxPoints) return snapshots;
  const bucketCount = Math.floor(maxPoints / 2);
  const bucketSize = (snapshots.length - 1) / bucketCount;
  const sampled = [snapshots[0]];
  for (let bucket = 0; bucket < bucketCount; bucket += 1) {
    const start = Math.floor(bucket * bucketSize);
    const end = Math.min(snapshots.length, Math.floor((bucket + 1) * bucketSize) + 1);
    let minIndex = start;
    let maxIndex = start;
    for (let index = start + 1; index < end; index += 1) {
      if (Number(snapshots[index][valueKey]) < Number(snapshots[minIndex][valueKey])) minIndex = index;
      if (Number(snapshots[index][valueKey]) > Number(snapshots[maxIndex][valueKey])) maxIndex = index;
    }
    [minIndex, maxIndex].sort((a, b) => a - b).forEach((index) => {
      if (sampled[sampled.length - 1] !== snapshots[index]) sampled.push(snapshots[index]);
    });
  }
  if (sampled[sampled.length - 1] !== snapshots[snapshots.length - 1]) sampled.push(snapshots[snapshots.length - 1]);
  return sampled;
}

const HistoryChart = memo(function HistoryChart({ title, unit, snapshots, valueKey, color }) {
  const width = 640;
  const height = 220;
  const padding = { top: 18, right: 20, bottom: 38, left: 48 };
  const chartSnapshots = useMemo(() => sampleSnapshots(snapshots, valueKey), [snapshots, valueKey]);
  const values = chartSnapshots.map((snapshot) => Number(snapshot[valueKey]));
  const times = chartSnapshots.map((snapshot) => Number(snapshot.simulation_time));
  const minTime = Math.min(...times);
  const maxTime = Math.max(...times);
  const minValue = Math.min(...values);
  const maxValue = Math.max(...values);
  const valueRange = maxValue - minValue || 1;
  const timeRange = maxTime - minTime || 1;
  const points = chartSnapshots.map((snapshot) => {
    const x = padding.left + ((Number(snapshot.simulation_time) - minTime) / timeRange) * (width - padding.left - padding.right);
    const y = height - padding.bottom - ((Number(snapshot[valueKey]) - minValue) / valueRange) * (height - padding.top - padding.bottom);
    return `${x},${y}`;
  }).join(" ");

  return (
    <article className="history-card">
      <h3>{title}</h3>
      <div className="chart-wrap">
        <svg className="history-chart" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`${title} over simulation time`}>
          <line x1={padding.left} y1={padding.top} x2={padding.left} y2={height - padding.bottom} className="chart-axis" />
          <line x1={padding.left} y1={height - padding.bottom} x2={width - padding.right} y2={height - padding.bottom} className="chart-axis" />
          <text x={padding.left - 8} y={padding.top + 4} textAnchor="end" className="chart-label">{maxValue.toFixed(1)}</text>
          <text x={padding.left - 8} y={height - padding.bottom} textAnchor="end" className="chart-label">{minValue.toFixed(1)}</text>
          <text x={padding.left} y={height - 10} textAnchor="middle" className="chart-label">{minTime.toFixed(1)} s</text>
          <text x={width - padding.right} y={height - 10} textAnchor="end" className="chart-label">{maxTime.toFixed(1)} s</text>
          {chartSnapshots.length > 1 && <polyline points={points} fill="none" stroke={color} strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />}
          {chartSnapshots.length <= 120 && chartSnapshots.map((snapshot, index) => {
            const x = padding.left + ((Number(snapshot.simulation_time) - minTime) / timeRange) * (width - padding.left - padding.right);
            const y = height - padding.bottom - ((Number(snapshot[valueKey]) - minValue) / valueRange) * (height - padding.top - padding.bottom);
            return <circle key={`${snapshot.simulation_time}-${index}`} cx={x} cy={y} r="3.5" fill={color} />;
          })}
        </svg>
      </div>
      <p className="chart-axis-caption">Simulation time (seconds) <span>{unit}</span></p>
    </article>
  );
});

const MetricsHistory = memo(function MetricsHistory({ history, loading, error }) {
  return (
    <section className="history-section" aria-labelledby="history-title">
      <div className="history-heading">
        <div><h2 id="history-title">Metrics history</h2><p>See how traffic changes during the simulation.</p></div>
      </div>
      {loading && <p className="history-message" role="status">Loading historical metrics…</p>}
      {error && <p className="history-error" role="alert">Could not load historical metrics: {error}</p>}
      {!loading && !error && history.length === 0 && <p className="history-message">No history yet. Start a simulation to see metrics here.</p>}
      {!loading && !error && history.length > 0 && (
        <div className="history-grid">
          <HistoryChart title="Vehicle Count vs Simulation Time" unit="Vehicles" snapshots={history} valueKey="vehicle_count" color="#16845b" />
          <HistoryChart title="Average Speed vs Simulation Time" unit="km/h" snapshots={history} valueKey="average_speed_kmh" color="#3187c8" />
        </div>
      )}
    </section>
  );
});

const EmissionsHistory = memo(function EmissionsHistory({ emissionsHistory, error }) {
  const valid = emissionsHistory.filter((item) => item.measurement_status === "available" && Number.isFinite(item.cumulative_emissions_g));
  return (
    <section className="history-section" aria-labelledby="emissions-history-title">
      <div className="history-heading"><div><h2 id="emissions-history-title">CO₂ emissions history</h2><p>Measured cumulative CO₂ over simulation time.</p></div></div>
      {error && <p className="history-error" role="alert">Could not load emissions history: {error}</p>}
      {!error && valid.length === 0 && <p className="history-message">CO₂ measurements are unavailable for this simulation.</p>}
      {valid.length > 0 && <div className="history-grid"><HistoryChart title="Cumulative CO₂ vs Simulation Time" unit="g CO₂" snapshots={valid} valueKey="cumulative_emissions_g" color="#16845b" /></div>}
    </section>
  );
});

const EdgeTrafficPanel = memo(function EdgeTrafficPanel({ snapshot, edgeIds, loading, error }) {
  const edges = snapshot?.edges ?? edgeIds.map((edgeId) => ({ edge_id: edgeId, vehicle_count: 0 }));
  return (
    <section className="edge-traffic-section" aria-labelledby="edge-traffic-title">
      <div className="edge-traffic-heading">
        <div>
          <h2 id="edge-traffic-title">SUMO edge traffic</h2>
          <p>Live simulation segments. These entries are not geographically mapped to the Leaflet roads.</p>
        </div>
        {snapshot && <span className="edge-simulation-time">Simulation time: {Number(snapshot.simulation_time).toFixed(1)} s</span>}
      </div>
      <div className="edge-condition-key" aria-label="Edge traffic condition legend">
        <span><i className="edge-key-dot edge-key-normal" />Normal: above 30 km/h</span>
        <span><i className="edge-key-dot edge-key-moderate" />Moderate: above 15 through 30 km/h</span>
        <span><i className="edge-key-dot edge-key-heavy" />Heavy: 15 km/h or below</span>
        <span><i className="edge-key-dot edge-key-unavailable" />Gray: no vehicles or unavailable</span>
      </div>

      {loading && !snapshot && <p className="edge-traffic-message" role="status">Loading edge traffic…</p>}
      {error && <p className="edge-traffic-error" role="alert">Could not load edge traffic: {error}{snapshot ? " Showing the latest available snapshot." : ""}</p>}
      {!loading && !error && !snapshot && edgeIds.length > 0 && <p className="edge-traffic-message">No data for this page session yet. Edge vehicle counts are initialized to zero.</p>}
      {!loading && !error && !snapshot && edgeIds.length === 0 && <p className="edge-traffic-message">SUMO edge data is unavailable. Start a simulation after the backend connection is restored.</p>}
      {snapshot && snapshot.edges.length === 0 && <p className="edge-traffic-message">The latest snapshot contains no external SUMO edges.</p>}
      {edges.length > 0 && (
        <div className="edge-table-wrap">
          <table className="edge-traffic-table">
            <thead>
              <tr>
                <th scope="col">SUMO edge ID</th>
                <th scope="col">Vehicles</th>
                <th scope="col">Average speed</th>
                <th scope="col">Traffic condition</th>
              </tr>
            </thead>
            <tbody>
              {edges.map((edge) => {
                const classification = classifyEdgeCongestion(edge, Boolean(snapshot));
                const speed = Number(edge.average_speed_kmh);
                const vehicleCount = Number(edge.vehicle_count);
                return (
                  <tr key={edge.edge_id}>
                    <th scope="row">{edge.edge_id}</th>
                    <td>{Number.isFinite(vehicleCount) ? vehicleCount.toLocaleString() : "Unavailable"}</td>
                    <td>{snapshot && Number.isFinite(speed) ? `${speed.toFixed(1)} km/h` : "Unavailable"}</td>
                    <td><span className={`congestion-indicator congestion-${classification.tone}`}><span className="congestion-dot" />{classification.label}</span></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
});

const IntersectionMonitoring = memo(function IntersectionMonitoring({ snapshot, loading, error }) {
  return (
    <section className="intersection-section" aria-labelledby="intersection-title">
      <div className="intersection-heading">
        <div>
          <h2 id="intersection-title">Intersection monitoring</h2>
          <p>Live SUMO signal state and unique vehicles on incoming approaches.</p>
        </div>
        {snapshot && <span className="intersection-time">Simulation time: {Number(snapshot.simulation_time).toFixed(1)} s</span>}
      </div>
      {loading && !snapshot && <p className="intersection-message" role="status">Loading intersection data…</p>}
      {error && <p className="intersection-error" role="alert">Could not load intersection data: {error}{snapshot ? " Showing the latest available snapshot." : ""}</p>}
      {!loading && !error && !snapshot && <p className="intersection-message">No intersection data for this page session yet. Start a simulation to collect live signal information.</p>}
      {snapshot && snapshot.intersections.length === 0 && <p className="intersection-message">SUMO reports no signalized intersections in this network.</p>}
      {snapshot?.intersections.length > 0 && (
        <div className="intersection-cards">
          {snapshot.intersections.map((intersection) => (
            <article className="intersection-card" key={intersection.intersection_id}>
              <div className="intersection-card-title">
                <h3>{intersection.intersection_id}</h3>
                <span className="intersection-live">SUMO signal</span>
              </div>
              <dl>
                <div><dt>Signal state</dt><dd className="signal-state">{intersection.signal_state || "Unavailable"}</dd></div>
                <div><dt>Phase</dt><dd>{Number.isInteger(intersection.phase_index) ? intersection.phase_index : "Unavailable"}</dd></div>
                <div><dt>Phase duration</dt><dd>{Number.isFinite(Number(intersection.phase_duration_s)) ? `${Number(intersection.phase_duration_s).toFixed(1)} s` : "Unavailable"}</dd></div>
                <div><dt>Vehicles on incoming edges</dt><dd>{Number.isFinite(Number(intersection.vehicle_count)) ? intersection.vehicle_count : "Unavailable"}</dd></div>
              </dl>
              <p className="intersection-method">Counted once per vehicle across: {intersection.incoming_edge_ids?.join(", ") || "no incoming external edges"}</p>
            </article>
          ))}
        </div>
      )}
    </section>
  );
});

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
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [simulationStatus, setSimulationStatus] = useState(null);
  const [statusLoading, setStatusLoading] = useState(true);
  const [statusError, setStatusError] = useState("");
  const [activeSimulationId, setActiveSimulationId] = useState(null);
  const [actionInProgress, setActionInProgress] = useState("");
  const [simulationError, setSimulationError] = useState("");
  const [history, setHistory] = useState([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState("");
  const [edgeSnapshot, setEdgeSnapshot] = useState(null);
  const [edgeLoading, setEdgeLoading] = useState(true);
  const [edgeError, setEdgeError] = useState("");
  const [edgeIds, setEdgeIds] = useState([]);
  const [intersectionSnapshot, setIntersectionSnapshot] = useState(null);
  const [intersectionLoading, setIntersectionLoading] = useState(true);
  const [intersectionError, setIntersectionError] = useState("");
  const [emissions, setEmissions] = useState(null);
  const [emissionsHistory, setEmissionsHistory] = useState([]);
  const [emissionsError, setEmissionsError] = useState("");
  const actionLock = useRef(false);
  const historyRef = useRef([]);
  const activeSimulationIdRef = useRef(null);

  useEffect(() => {
    let active = true;
    let inFlight = false;
    let timerId;
    let controller;
    const poll = async () => {
      if (!active || inFlight) return;
      const simulationIdAtRequest = activeSimulationIdRef.current;
      inFlight = true;
      controller = new AbortController();
      try {
        const response = await fetch("/api/simulation/status", { signal: controller.signal });
        if (!response.ok) throw new Error(`Status request failed with HTTP ${response.status}`);
        const data = await response.json();
        if (active && simulationIdAtRequest === activeSimulationIdRef.current) {
          if (activeSimulationIdRef.current && data.simulation_id !== activeSimulationIdRef.current) {
            activeSimulationIdRef.current = null;
            setActiveSimulationId(null);
            setMetrics(null);
            setLoading(false);
            setError("");
            historyRef.current = [];
            setHistory([]);
            setHistoryLoading(false);
            setHistoryError("");
            setEdgeSnapshot(null);
            setEdgeLoading(false);
            setEdgeError("");
            setIntersectionSnapshot(null);
            setIntersectionLoading(false);
            setIntersectionError("");
            setEmissions(null);
            setEmissionsHistory([]);
            setEmissionsError("");
          }
          setSimulationStatus((current) => current?.status === data.status && current?.error === data.error && current?.simulation_id === data.simulation_id && current?.exit_code === data.exit_code ? current : data);
          setStatusError("");
        }
      } catch (fetchError) {
        if (active && fetchError.name !== "AbortError") setStatusError(fetchError.message || "Please check the backend connection.");
      } finally {
        inFlight = false;
        if (active) {
          setStatusLoading(false);
          timerId = window.setTimeout(poll, 2000);
        }
      }
    };
    poll();
    return () => {
      active = false;
      window.clearTimeout(timerId);
      controller?.abort();
    };
  }, []);

  useEffect(() => {
    const requestedSimulationId = activeSimulationId;
    let active = true;
    let inFlight = false;
    let timerId;
    let controller;
    if (!requestedSimulationId) {
      const loadEdgeCatalogue = async () => {
        controller = new AbortController();
        try {
          const response = await fetch("/api/traffic/edges/latest", { signal: controller.signal });
          if (!response.ok) throw new Error(`Edge traffic request failed with HTTP ${response.status}`);
          const data = await response.json();
          if (!Array.isArray(data.edge_ids)) throw new Error("Edge response did not contain the SUMO edge catalogue.");
          if (active && activeSimulationIdRef.current === null) {
            setEdgeIds(data.edge_ids);
            setEdgeError("");
          }
        } catch (fetchError) {
          if (active && fetchError.name !== "AbortError") setEdgeError(fetchError.message || "Please check the backend connection.");
        } finally {
          if (active) setEdgeLoading(false);
        }
      };
      loadEdgeCatalogue();
      return () => {
        active = false;
        controller?.abort();
      };
    }

    const poll = async () => {
      if (!active || inFlight) return;
      inFlight = true;
      controller = new AbortController();
      try {
        const response = await fetch("/api/traffic/edges/latest", { signal: controller.signal });
        if (!response.ok) throw new Error(`Edge traffic request failed with HTTP ${response.status}`);
        const data = await response.json();
        if (!data || !Array.isArray(data.edge_ids) || !(data.metrics === null || (
          typeof data.metrics === "object" &&
          Number.isFinite(Number(data.metrics.simulation_time)) &&
          Array.isArray(data.metrics.edges) &&
          data.metrics.edges.every((edge) => edge && typeof edge.edge_id === "string")
        ))) {
          throw new Error("Edge traffic response did not contain a valid metrics snapshot.");
        }
        if (active && activeSimulationIdRef.current === requestedSimulationId && data.simulation_id === requestedSimulationId) {
          setEdgeIds(data.edge_ids);
          const snapshot = data.metrics?.simulation_id === requestedSimulationId ? data.metrics : null;
          setEdgeSnapshot((current) => sameEdgeSnapshot(current, snapshot) ? current : snapshot);
          setEdgeError("");
        }
      } catch (fetchError) {
        if (active && activeSimulationIdRef.current === requestedSimulationId && fetchError.name !== "AbortError") setEdgeError(fetchError.message || "Please check the backend connection.");
      } finally {
        inFlight = false;
        if (active) {
          setEdgeLoading(false);
          timerId = window.setTimeout(poll, 2000);
        }
      }
    };
    poll();
    return () => {
      active = false;
      window.clearTimeout(timerId);
      controller?.abort();
    };
  }, [activeSimulationId]);

  useEffect(() => {
    const requestedSimulationId = activeSimulationId;
    let active = true;
    let inFlight = false;
    let timerId;
    let controller;
    if (!requestedSimulationId) {
      return () => { active = false; };
    }
    const poll = async () => {
      if (!active || inFlight) return;
      inFlight = true;
      controller = new AbortController();
      try {
        const response = await fetch("/api/intersections/latest", { signal: controller.signal });
        if (!response.ok) throw new Error(`Intersection request failed with HTTP ${response.status}`);
        const data = await response.json();
        if (!data || !(data.metrics === null || (
          typeof data.metrics === "object" &&
          Number.isFinite(Number(data.metrics.simulation_time)) &&
          Array.isArray(data.metrics.intersections) &&
          data.metrics.intersections.every((item) => item && typeof item.intersection_id === "string")
        ))) throw new Error("Intersection response did not contain a valid snapshot.");
        if (active && activeSimulationIdRef.current === requestedSimulationId && data.simulation_id === requestedSimulationId) {
          const snapshot = data.metrics?.simulation_id === requestedSimulationId ? data.metrics : null;
          setIntersectionSnapshot(snapshot);
          setIntersectionError("");
        }
      } catch (fetchError) {
        if (active && activeSimulationIdRef.current === requestedSimulationId && fetchError.name !== "AbortError") setIntersectionError(fetchError.message || "Please check the backend connection.");
      } finally {
        inFlight = false;
        if (active) {
          setIntersectionLoading(false);
          timerId = window.setTimeout(poll, 2000);
        }
      }
    };
    poll();
    return () => {
      active = false;
      window.clearTimeout(timerId);
      controller?.abort();
    };
  }, [activeSimulationId]);

  useEffect(() => {
    const requestedSimulationId = activeSimulationId;
    let active = true;
    let inFlight = false;
    let timerId;
    let controller;
    if (!requestedSimulationId) {
      return () => { active = false; };
    }
    const poll = async () => {
      if (!active || inFlight) return;
      inFlight = true;
      controller = new AbortController();
      try {
        const [response, emissionResponse] = await Promise.all([
          fetch("/api/metrics/latest", { signal: controller.signal }),
          fetch("/api/emissions/latest", { signal: controller.signal })
        ]);
        if (!response.ok) throw new Error(`Metrics request failed with HTTP ${response.status}`);
        if (!emissionResponse.ok) throw new Error(`Emissions request failed with HTTP ${emissionResponse.status}`);
        const data = await response.json();
        const emissionData = await emissionResponse.json();
        if (active && activeSimulationIdRef.current === requestedSimulationId && data.simulation_id === requestedSimulationId) {
          if (data.metrics !== null && (typeof data.metrics !== "object" || data.metrics.simulation_id !== requestedSimulationId)) throw new Error("Metrics response did not match the active simulation.");
          setMetrics((current) => sameMetrics(current, data.metrics) ? current : data.metrics);
          setError("");
        }
        if (active && activeSimulationIdRef.current === requestedSimulationId && emissionData.simulation_id === requestedSimulationId) {
          if (emissionData.emissions !== null && emissionData.emissions.simulation_id !== requestedSimulationId) throw new Error("Emissions response did not match the active simulation.");
          setEmissions((current) => sameEmissionSnapshot(current, emissionData.emissions) ? current : emissionData.emissions);
          setEmissionsError("");
        }
      } catch (fetchError) {
        if (active && activeSimulationIdRef.current === requestedSimulationId && fetchError.name !== "AbortError") {
          setError(fetchError.message || "Please check the backend connection.");
          setEmissionsError(fetchError.message || "Please check the backend connection.");
        }
      } finally {
        inFlight = false;
        if (active) {
          setLoading(false);
          timerId = window.setTimeout(poll, 2000);
        }
      }
    };
    poll();
    return () => {
      active = false;
      window.clearTimeout(timerId);
      controller?.abort();
    };
  }, [activeSimulationId]);

  useEffect(() => {
    const requestedSimulationId = activeSimulationId;
    let active = true;
    let inFlight = false;
    let timerId;
    let controller;
    if (!requestedSimulationId) {
      return () => { active = false; };
    }
    const poll = async () => {
      if (!active || inFlight) return;
      inFlight = true;
      controller = new AbortController();
      try {
        const [response, emissionResponse] = await Promise.all([
          fetch("/api/metrics/history", { signal: controller.signal }),
          fetch("/api/emissions/history", { signal: controller.signal })
        ]);
        if (!response.ok) throw new Error(`History request failed with HTTP ${response.status}`);
        if (!emissionResponse.ok) throw new Error(`Emissions history request failed with HTTP ${emissionResponse.status}`);
        const data = await response.json();
        const emissionData = await emissionResponse.json();
        if (!Array.isArray(data.metrics)) throw new Error("History response did not contain a metrics array.");
        if (active && activeSimulationIdRef.current === requestedSimulationId && data.simulation_id === requestedSimulationId) {
          if (data.metrics.some((snapshot) => snapshot.simulation_id !== requestedSimulationId)) throw new Error("History response contained data from another simulation.");
          if (!sameHistorySummary(historyRef.current, data.metrics)) {
            historyRef.current = data.metrics;
            setHistory(data.metrics);
          }
          setHistoryError("");
          if (emissionData.simulation_id !== requestedSimulationId || !Array.isArray(emissionData.emissions) || emissionData.emissions.some((item) => item.simulation_id !== requestedSimulationId)) throw new Error("Emissions history did not match the active simulation.");
          setEmissionsHistory((current) => sameEmissionHistory(current, emissionData.emissions) ? current : emissionData.emissions);
          setEmissionsError("");
        }
      } catch (fetchError) {
        if (active && activeSimulationIdRef.current === requestedSimulationId && fetchError.name !== "AbortError") {
          setHistoryError(fetchError.message || "Please check the backend connection.");
          setEmissionsError(fetchError.message || "Please check the backend connection.");
        }
      } finally {
        inFlight = false;
        if (active) {
          setHistoryLoading(false);
          timerId = window.setTimeout(poll, 2000);
        }
      }
    };
    poll();
    return () => {
      active = false;
      window.clearTimeout(timerId);
      controller?.abort();
    };
  }, [activeSimulationId]);

  const handleSimulationAction = async (action) => {
    if (actionLock.current) return;

    actionLock.current = true;
    setActionInProgress(action);
    setSimulationError("");
    let startedSimulationId = null;

    if (action === "run") {
      activeSimulationIdRef.current = null;
      setActiveSimulationId(null);
      setStatusError("");
      setMetrics(null);
      setLoading(true);
      setError("");
      historyRef.current = [];
      setHistory([]);
      setHistoryLoading(true);
      setHistoryError("");
      setEdgeSnapshot(null);
      setEdgeLoading(true);
      setEdgeError("");
      setIntersectionSnapshot(null);
      setIntersectionLoading(true);
      setIntersectionError("");
      setEmissions(null);
      setEmissionsHistory([]);
      setEmissionsError("");
    }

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

      if (action === "run") {
        if (typeof data.simulation_id !== "string") throw new Error("Simulation start response did not include a simulation ID.");
        startedSimulationId = data.simulation_id;
        activeSimulationIdRef.current = startedSimulationId;
        setActiveSimulationId(startedSimulationId);
      }
      setSimulationStatus(data);
      const statusResponse = await fetch("/api/simulation/status");
      if (!statusResponse.ok) {
        throw new Error(`Status request failed with HTTP ${statusResponse.status}`);
      }
      const statusData = await statusResponse.json();
      if (action !== "run" || statusData.simulation_id === startedSimulationId) setSimulationStatus(statusData);
      setStatusError("");
    } catch (actionError) {
      setSimulationError(actionError.message || "Please check the backend connection.");
    } finally {
      if (action === "run" && !startedSimulationId) {
        setLoading(false);
        setHistoryLoading(false);
        setEdgeLoading(false);
        setIntersectionLoading(false);
      }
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
      <DashboardStats metrics={metrics ?? INITIAL_METRICS} emissions={emissions} loading={loading} error={error} />

      <CongestionStatus metrics={metrics} />

      <MetricsHistory history={history} loading={historyLoading} error={historyError} />

      <EmissionsHistory emissionsHistory={emissionsHistory} error={emissionsError} />

      <EdgeTrafficPanel snapshot={edgeSnapshot} edgeIds={edgeIds} loading={edgeLoading} error={edgeError} />

      <IntersectionMonitoring snapshot={intersectionSnapshot} loading={intersectionLoading} error={intersectionError} />

      {/* Simulation Controls */}
      <section className="simulation-controls" aria-label="Simulation controls">
        <div className="simulation-status" aria-live="polite">
          <span className="simulation-status-label">Simulation status</span>
          <strong className={`status-${currentStatus}`}>{statusLoading ? "Checking…" : statusLabel}</strong>
          {currentStatus === "error" && simulationStatus?.error && (
            <span className="simulation-detail">{simulationStatus.error}</span>
          )}
        {statusError && <span className="simulation-detail" role="alert">Could not refresh simulation status: {statusError}</span>}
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
