import React from 'react';
import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../frontend/src/App.jsx';

class MockWebSocket {
  static instances = [];

  constructor(url) {
    this.url = url;
    this.onmessage = null;
    this.onerror = null;
    this.closed = false;
    this.close = vi.fn(() => {
      this.closed = true;
    });
    MockWebSocket.instances.push(this);
  }

  emitTick(payload) {
    if (this.onmessage) {
      this.onmessage({
        data: typeof payload === 'string' ? payload : JSON.stringify(payload),
      });
    }
  }
}

function buildMockFetch() {
  let simRunning = false;
  return vi.fn(async (url) => {
    const target = String(url);
    if (target.includes('/api/simulation/run')) {
      simRunning = true;
      return {
        ok: true,
        json: async () => ({ simulation_id: 'sim-mid-review', status: 'running', exit_code: null }),
      };
    }
    if (target.includes('/api/simulation/status')) {
      return {
        ok: true,
        json: async () => ({
          simulation_id: simRunning ? 'sim-mid-review' : null,
          status: simRunning ? 'running' : 'idle',
          exit_code: null,
        }),
      };
    }
    if (target.includes('/api/metrics/latest')) {
      return {
        ok: true,
        json: async () => ({
          simulation_id: 'sim-mid-review',
          metrics: {
            simulation_id: 'sim-mid-review',
            simulation_time: 10,
            vehicle_count: 2,
            average_speed_kmh: 28.8,
            vehicle_density_vehicles_per_km: 1.2,
            total_co2_mg_s: 3250,
            average_waiting_time_s: 3.5,
          },
        }),
      };
    }
    if (target.includes('/api/metrics/history')) {
      return { ok: true, json: async () => ({ simulation_id: 'sim-mid-review', metrics: [], count: 0 }) };
    }
    if (target.includes('/api/traffic/edges/latest')) {
      return { ok: true, json: async () => ({ simulation_id: 'sim-mid-review', edge_ids: [], metrics: null }) };
    }
    if (target.includes('/api/intersections/latest')) {
      return { ok: true, json: async () => ({ simulation_id: 'sim-mid-review', metrics: null }) };
    }
    return { ok: true, json: async () => ({}) };
  });
}

describe('Mid-Project Review: Real App Live Render & Memory-Leak Checks', () => {
  beforeEach(() => {
    MockWebSocket.instances = [];
    vi.stubGlobal('WebSocket', MockWebSocket);
    vi.stubGlobal('fetch', buildMockFetch());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('starts simulation, shows live CO2 stat, and renders 200 live ticks without stale DOM leaks', async () => {
    const { unmount } = render(<App />);

    const startButton = await screen.findByRole('button', { name: 'Start Simulation' });
    await act(async () => {
      fireEvent.click(startButton);
    });

    expect(await screen.findByText('3.25 g/s')).toBeInTheDocument();

    expect(MockWebSocket.instances).toHaveLength(1);
    const socket = MockWebSocket.instances[0];
    expect(socket.url).toContain('/ws/simulation');

    // Static markers on real App.jsx: 9 Intersections + 3 TrafficSignals = 12
    const baselineMarkers = screen.getAllByTestId('leaflet-circle-marker').length;
    expect(baselineMarkers).toBe(12);

    // Stream 200 consecutive live frames with a rotating fleet of 3 vehicles
    for (let step = 0; step < 200; step += 1) {
      act(() => {
        socket.emitTick({
          step,
          timestamp_ms: 1700000000000 + step * 1000,
          vehicles: [
            { id: `veh_${step % 3}_a`, lat: 16.9891 + step * 0.00001, lon: 82.2475, speed_mps: 8.0, co2_mg_s: 600 },
            { id: `veh_${step % 3}_b`, lat: 16.9895, lon: 82.248 + step * 0.00001, speed_mps: 4.0, co2_mg_s: 1500 },
            { id: `veh_${step % 3}_c`, lat: 16.99, lon: 82.247, speed_mps: 0.0, co2_mg_s: 2600 },
          ],
        });
      });
    }

    // Confirm malformed JSON does not crash or leak markers
    act(() => {
      socket.emitTick('{bad-json');
    });

    const markersAfter200Ticks = screen.getAllByTestId('leaflet-circle-marker');
    expect(markersAfter200Ticks).toHaveLength(baselineMarkers + 3);

    const fills = markersAfter200Ticks.slice(-3).map((el) => el.getAttribute('data-fill'));
    expect(fills).toEqual(['#2ecc71', '#f1c40f', '#e74c3c']);

    unmount();
    expect(socket.close).toHaveBeenCalledTimes(1);
    expect(socket.closed).toBe(true);
  });

  it('closes every WebSocket and clears polling timers across 5 repeated mount/unmount cycles', () => {
    const clearTimeoutSpy = vi.spyOn(window, 'clearTimeout');
    const clearIntervalSpy = vi.spyOn(window, 'clearInterval');

    for (let cycle = 0; cycle < 5; cycle += 1) {
      const { unmount } = render(<App />);
      unmount();
    }

    expect(MockWebSocket.instances).toHaveLength(5);
    expect(MockWebSocket.instances.every((ws) => ws.closed && ws.close.mock.calls.length === 1)).toBe(true);
    expect(clearTimeoutSpy.mock.calls.length + clearIntervalSpy.mock.calls.length).toBeGreaterThanOrEqual(5);
  });
});
