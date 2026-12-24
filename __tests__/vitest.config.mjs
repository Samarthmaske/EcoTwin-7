import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      'react-leaflet': path.resolve(__dirname, 'mocks/react-leaflet.jsx'),
      'leaflet/dist/leaflet.css': path.resolve(__dirname, 'mocks/empty.js'),
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./setupTests.js'],
    include: ['**/*.test.{js,jsx,ts,tsx}'],
    css: false,
  },
});
