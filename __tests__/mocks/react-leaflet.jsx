import React from 'react';

export function MapContainer({ center, zoom, scrollWheelZoom, className, children }) {
  return (
    <div
      data-testid="leaflet-map-container"
      data-center={JSON.stringify(center)}
      data-zoom={String(zoom)}
      data-scroll-wheel-zoom={String(Boolean(scrollWheelZoom))}
      className={className}
    >
      {children}
    </div>
  );
}

export function TileLayer({ url, attribution }) {
  return (
    <div
      data-testid="leaflet-tile-layer"
      data-url={url}
      data-attribution={attribution}
    />
  );
}

export function Polyline({ children }) {
  return <div data-testid="leaflet-polyline">{children}</div>;
}

export function CircleMarker({ children }) {
  return <div data-testid="leaflet-circle-marker">{children}</div>;
}

export function Popup({ children }) {
  return <div data-testid="leaflet-popup">{children}</div>;
}
