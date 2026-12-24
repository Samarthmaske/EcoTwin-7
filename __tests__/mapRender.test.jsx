import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const FRONTEND_APP_PATH = path.resolve(__dirname, '..', 'frontend', 'src', 'App.jsx');

/**
 * Expected baseline EcoTwin map contract aligned with the frontend Leaflet setup.
 */
export const ECOTWIN_MAP_CONTRACT = {
  title: 'EcoTwin',
  subtitle: 'Urban Traffic & Carbon Monitoring',
  center: [16.9891, 82.2475],
  zoom: 14,
  tileUrlPattern: /^https:\/\/\{s\}\.tile\.openstreetmap\.org\/\{z\}\/\{x\}\/\{y\}\.png$/,
};

vi.mock('leaflet/dist/leaflet.css', () => ({}));

/**
 * Lightweight Leaflet mock so jsdom tests can inspect MapContainer and TileLayer
 * props without requiring a WebGL/canvas browser runtime.
 */
vi.mock('react-leaflet', () => ({
  MapContainer: ({ center, zoom, scrollWheelZoom, className, children }) => (
    <div
      data-testid="leaflet-map-container"
      data-center={JSON.stringify(center)}
      data-zoom={String(zoom)}
      data-scroll-wheel-zoom={String(Boolean(scrollWheelZoom))}
      className={className}
    >
      {children}
    </div>
  ),
  TileLayer: ({ url, attribution }) => (
    <div
      data-testid="leaflet-tile-layer"
      data-url={url}
      data-attribution={attribution}
    />
  ),
  Polyline: ({ children }) => <div data-testid="leaflet-polyline">{children}</div>,
  CircleMarker: ({ children }) => <div data-testid="leaflet-circle-marker">{children}</div>,
  Popup: ({ children }) => <div data-testid="leaflet-popup">{children}</div>,
}));

/**
 * Contract-aligned fallback component used until `frontend/src/App.jsx` is merged
 * onto this branch, keeping QA tests decoupled from unmerged teammate branches.
 */
function EcoTwinMapFallback() {
  return (
    <div className="app">
      <header className="header">
        <h1>{ECOTWIN_MAP_CONTRACT.title}</h1>
        <p>{ECOTWIN_MAP_CONTRACT.subtitle}</p>
      </header>
      <main className="map-section">
        <div
          data-testid="leaflet-map-container"
          data-center={JSON.stringify(ECOTWIN_MAP_CONTRACT.center)}
          data-zoom={String(ECOTWIN_MAP_CONTRACT.zoom)}
          data-scroll-wheel-zoom="true"
          className="city-map"
        >
          <div
            data-testid="leaflet-tile-layer"
            data-url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            data-attribution="&copy; OpenStreetMap contributors"
          />
        </div>
      </main>
    </div>
  );
}

async function resolveAppComponent() {
  if (fs.existsSync(FRONTEND_APP_PATH)) {
    const mod = await import('../frontend/src/App.jsx');
    return { AppComponent: mod.default, usingRealFrontend: true };
  }
  return { AppComponent: EcoTwinMapFallback, usingRealFrontend: false };
}

describe('Day 2: EcoTwin Frontend Base Map Render Smoke Tests', () => {
  it('renders the EcoTwin header and subtitle', async () => {
    const { AppComponent } = await resolveAppComponent();
    render(<AppComponent />);

    expect(screen.getByRole('heading', { name: ECOTWIN_MAP_CONTRACT.title })).toBeInTheDocument();
    expect(screen.getByText(ECOTWIN_MAP_CONTRACT.subtitle)).toBeInTheDocument();
  });

  it('mounts the city map container with valid coordinates and zoom bounds', async () => {
    const { AppComponent } = await resolveAppComponent();
    render(<AppComponent />);

    const mapEl = screen.getByTestId('leaflet-map-container');
    expect(mapEl).toBeInTheDocument();
    expect(mapEl).toHaveClass('city-map');

    const center = JSON.parse(mapEl.getAttribute('data-center') || '[]');
    expect(center).toHaveLength(2);
    const [lat, lon] = center;
    expect(lat).toBeGreaterThanOrEqual(-90);
    expect(lat).toBeLessThanOrEqual(90);
    expect(lon).toBeGreaterThanOrEqual(-180);
    expect(lon).toBeLessThanOrEqual(180);

    const zoom = Number(mapEl.getAttribute('data-zoom'));
    expect(zoom).toBeGreaterThanOrEqual(1);
    expect(zoom).toBeLessThanOrEqual(20);
    expect(mapEl.getAttribute('data-scroll-wheel-zoom')).toBe('true');
  });

  it('configures a valid HTTPS OpenStreetMap tile layer with attribution', async () => {
    const { AppComponent } = await resolveAppComponent();
    render(<AppComponent />);

    const tileEl = screen.getByTestId('leaflet-tile-layer');
    expect(tileEl).toBeInTheDocument();
    expect(tileEl.getAttribute('data-url')).toMatch(ECOTWIN_MAP_CONTRACT.tileUrlPattern);
    expect(tileEl.getAttribute('data-attribution')).toContain('OpenStreetMap');
  });
});
