
import {
  MapContainer,
  TileLayer,
  Polyline,
  CircleMarker,
  Popup
} from "react-leaflet";

import "leaflet/dist/leaflet.css";
import "./App.css";

// Dashboard statistics
function DashboardStats() {
  const stats = [
    {
      title: "Total Vehicles",
      value: "1,250",
      unit: "Vehicles in simulation",
      icon: "🚗"
    },
    {
      title: "Average Speed",
      value: "32 km/h",
      unit: "Average vehicle speed",
      icon: "🏎️"
    },
    {
      title: "Traffic Congestion",
      value: "Moderate",
      unit: "Overall traffic condition",
      icon: "🚦"
    },
    {
      title: "CO₂ Emissions",
      value: "450 kg",
      unit: "Illustrative emission value",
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
  return (
    <div className="app">

      {/* Application Header */}
      <header className="header">
        <h1>EcoTwin</h1>
        <p>Urban Traffic & Carbon Monitoring</p>
      </header>

      {/* Dashboard Statistics */}
      <DashboardStats />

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
