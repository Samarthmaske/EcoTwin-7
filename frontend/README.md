# EcoTwin – Week 1 Progress Report

## 1. Overview

Week 1 focused on building the frontend foundation for the EcoTwin project. A React application was developed using Vite, and Leaflet was integrated to display a geographical city map with a visual city grid and illustrative traffic indicators.

## 2. Technologies Used

- **React.js** – Frontend development
- **Vite** – Development server and build tool
- **Leaflet** – Interactive map visualization
- **React-Leaflet** – Leaflet integration with React
- **OpenStreetMap** – Geographical map tiles
- **CSS** – Layout, styling, and responsive design
- **JavaScript** – Map components and marker generation

## 3. Implemented Features

### 3.1 React Application Setup
- Created the React application using Vite.
- Organized the frontend project structure.
- Integrated Leaflet and React-Leaflet dependencies.

### 3.2 Interactive City Map
- Integrated OpenStreetMap using Leaflet.
- Set up the base city map centered on Kakinada.
- Enabled map navigation and zoom controls.

### 3.3 City Grid Visualization
- Created a visual city grid using Leaflet Polyline components.
- Generated horizontal and vertical dashed green grid lines.
- Displayed the grid over the geographical map.

### 3.4 Intersection Markers
- Added nine illustrative city-grid intersection markers.
- Used orange circular markers to represent intersections.
- Implemented popups to display intersection information.

### 3.5 Traffic Signal Visualization
- Added three illustrative traffic signal markers.
- Implemented different colors to represent traffic conditions:

| Marker Color | Traffic Condition |
|---|---|
| Green | Normal Traffic Flow |
| Yellow | Moderate Congestion |
| Red | Heavy Congestion |

- Added interactive popups displaying traffic signal names and statuses.

### 3.6 Map Legend
Implemented a map legend to identify:
- City intersections
- City grid
- Existing roads on the basemap
- Normal traffic
- Moderate congestion
- Heavy congestion

### 3.7 Responsive Design
- Implemented responsive CSS for desktop, tablet, and mobile screens.
- Adjusted header dimensions and map legend positioning for smaller screens.
- Used viewport-based sizing to improve mobile display.

## 4. Project Structure

```text
frontend/
├── public/
├── src/
│   ├── assets/
│   ├── App.jsx
│   ├── App.css
│   ├── index.css
│   └── main.jsx
├── index.html
├── package.json
├── package-lock.json
└── vite.config.js
```

## 5. Running the Application

Navigate to the frontend directory:

```bash
cd frontend
```

Install dependencies:

```bash
npm install
```

Start the development server:

```bash
npm run dev
```

Open the local URL displayed in the terminal, usually:

```text
http://localhost:5173/
```

## 6. Week 1 Outcome

Successfully developed the initial EcoTwin frontend map interface with geographical visualization, city grid scaffolding, illustrative intersection markers, traffic signal indicators, interactive popups, a map legend, and responsive layouts.

**Note:** The city grid, intersection positions, and traffic signal conditions are currently illustrative frontend elements. Integration with actual SUMO simulation data and dynamic traffic conditions will be handled in subsequent development phases.

## 7. Future Work

- Develop dashboard components for traffic monitoring.
- Display traffic and environmental indicators.
- Prepare the frontend for integration with SUMO simulation data.
- Support future Reinforcement Learning model outputs.
