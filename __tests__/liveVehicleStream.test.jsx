import React, { useEffect, useState } from 'react';
import { act, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

/**
 * Contract component verifying EcoTwin's Week 2 live WebSocket vehicle-dot
 * rendering lifecycle (connect -> update markers -> ignore bad JSON -> cleanup).
 */
function LiveVehicleLayer({ wsUrl }) {
  const [vehicles, setVehicles] = useState([]);

  useEffect(() => {
    const socket = new WebSocket(wsUrl);
    socket.onmessage = (event) => {
      try {
        const frame = JSON.parse(event.data);
        if (Array.isArray(frame?.vehicles)) {
          setVehicles(frame.vehicles);
        }
      } catch {
        // Malformed frames must be ignored safely without crashing the map UI.
      }
    };
    return () => {
      socket.close();
    };
  }, [wsUrl]);

  return (
    <div data-testid="live-vehicle-layer">
      {vehicles.map((veh) => (
        <div
          key={veh.id}
          data-testid={`vehicle-dot-${veh.id}`}
          data-lat={String(veh.lat)}
          data-lon={String(veh.lon)}
          data-co2={String(veh.co2_mg_s)}
        />
      ))}
    </div>
  );
}

class MockWebSocket {
  static instances = [];

  constructor(url) {
    this.url = url;
    this.onmessage = null;
    this.closed = false;
    this.close = vi.fn(() => {
      this.closed = true;
    });
    MockWebSocket.instances.push(this);
  }

  emitFrame(payload) {
    if (this.onmessage) {
      const raw = typeof payload === 'string' ? payload : JSON.stringify(payload);
      this.onmessage({ data: raw });
    }
  }
}

describe('Day 9: EcoTwin Live WebSocket Vehicle Dot Contract Tests', () => {
  beforeEach(() => {
    MockWebSocket.instances = [];
    vi.stubGlobal('WebSocket', MockWebSocket);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('renders moving vehicle dots and removes departed vehicles across streamed frames', () => {
    render(<LiveVehicleLayer wsUrl="ws://127.0.0.1:8000/ws/simulation" />);
    expect(MockWebSocket.instances).toHaveLength(1);
    const socket = MockWebSocket.instances[0];
    expect(socket.url).toBe('ws://127.0.0.1:8000/ws/simulation');

    act(() => {
      socket.emitFrame({
        step: 1,
        vehicles: [
          { id: 'veh_0', lat: 16.9891, lon: 82.2475, speed_mps: 8.5, co2_mg_s: 1420.5 },
          { id: 'veh_1', lat: 16.9895, lon: 82.248, speed_mps: 0.0, co2_mg_s: 980.0 },
        ],
      });
    });

    const v0 = screen.getByTestId('vehicle-dot-veh_0');
    expect(v0.getAttribute('data-lat')).toBe('16.9891');
    expect(screen.getByTestId('vehicle-dot-veh_1')).toBeInTheDocument();

    act(() => {
      socket.emitFrame({
        step: 2,
        vehicles: [
          { id: 'veh_0', lat: 16.9899, lon: 82.2482, speed_mps: 9.2, co2_mg_s: 1500.0 },
        ],
      });
    });

    expect(screen.getByTestId('vehicle-dot-veh_0').getAttribute('data-lat')).toBe('16.9899');
    expect(screen.queryByTestId('vehicle-dot-veh_1')).not.toBeInTheDocument();
  });

  it('ignores malformed JSON frames without crashing the rendered layer', () => {
    render(<LiveVehicleLayer wsUrl="ws://127.0.0.1:8000/ws/simulation" />);
    const socket = MockWebSocket.instances[0];

    act(() => {
      socket.emitFrame({
        step: 1,
        vehicles: [{ id: 'veh_0', lat: 16.9891, lon: 82.2475, speed_mps: 5.0, co2_mg_s: 900.0 }],
      });
      socket.emitFrame('{corrupt-json');
    });

    expect(screen.getByTestId('vehicle-dot-veh_0')).toBeInTheDocument();
  });

  it('closes the WebSocket connection cleanly on unmount to prevent leaks', () => {
    const { unmount } = render(<LiveVehicleLayer wsUrl="ws://127.0.0.1:8000/ws/simulation" />);
    const socket = MockWebSocket.instances[0];
    expect(socket.closed).toBe(false);

    unmount();
    expect(socket.close).toHaveBeenCalledTimes(1);
    expect(socket.closed).toBe(true);
  });
});
