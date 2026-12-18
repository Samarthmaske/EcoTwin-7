
import { MapContainer, TileLayer } from "react-leaflet";
import "leaflet/dist/leaflet.css";
import "./App.css";

function App() {
  return (
    <div className="app">
      <header className="header">
        <h1>EcoTwin</h1>
        <p>Urban Traffic & Carbon Monitoring</p>
      </header>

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
        </MapContainer>
      </main>
    </div>
  );
}

export default App;
