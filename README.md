# Weather-Aware Truck Routing

A full-stack **React + Django** logistics dispatch application that evaluates up to three alternative trucking routes between an origin and destination, computes arrival-time weather forecasts at configurable mile checkpoints, applies truck load safety rules, and recommends the safest route.

---

## 1. Project Overview

Commercial trucks face severe safety risks from crosswinds, heavy rain, and snowstorms—especially when carrying heavy cargo. This application helps dispatchers and drivers compare up to three genuine driving routes and understand *why* one route is recommended over alternatives.

---

## 2. Features

- **Route & Load Input**: Origin, destination, departure date/time (UTC), truck load weight (lb), and weather sampling interval (10, 25, or 50 miles) with validation and loading indicators.
- **Alternative Route Generation**: Fetches up to 3 genuine driving routes with geometry, distance, and duration (gracefully handles corridors where fewer than 3 alternatives exist without fabricating routes).
- **Arrival-Time Weather Checkpoints**: Places checkpoints every 10, 25, or 50 miles plus the destination, calculates cumulative distance and `Estimated Arrival = Departure Time + Cumulative Travel Time`, and batches weather requests for those exact arrival timestamps.
- **Weather Risk Engine & Truck Load Rules**: Evaluates wind speed (mph), rainfall (in/hr), and snowfall (in/hr) against exact thresholds and applies truck load wind rules.
- **Lexicographic Route Recommendation**: Ranks routes strictly by:
  1. Safe routes (0 `NO TRAVEL` checkpoints) over unsafe routes
  2. Fewest `SEVERE` miles
  3. Fewest `HIGH` miles
  4. Lowest average risk score
  5. Shortest travel time
- **Interactive Enterprise Dashboard**: Dark-navy SaaS UI with interactive Leaflet map, color-coded route polylines, clickable checkpoint details, route comparison cards, and a 0–48h corridor weather heatmap slider.

---

## 3. Technology Stack

- **Backend**: Python 3.13, Django 5.x, Django REST Framework, `django-cors-headers`, `requests`, `gunicorn`, `whitenoise`, `dj-database-url`
- **Frontend**: React 18, Vite, Leaflet / `react-leaflet`, `lucide-react`
- **Database**: SQLite (local development) / PostgreSQL (production via `DATABASE_URL`)

---

## 4. Architecture

```text
├── backend/
│   ├── config/                 # Django settings, URLs, WSGI
│   ├── routing/
│   │   ├── services/
│   │   │   ├── geocoding.py    # Nominatim / Open-Meteo / optional Mapbox geocoding
│   │   │   ├── routing.py      # OSRM / optional Mapbox alternative routes
│   │   │   ├── checkpoints.py  # Haversine polyline interpolation & arrival times
│   │   │   ├── weather.py      # Batched Open-Meteo hourly forecast + unit conversion
│   │   │   ├── risk_engine.py  # Wind/rain/snow thresholds + truck load rules
│   │   │   └── recommendation.py # Segment-mile aggregation & lexicographic ranking
│   │   ├── serializers.py      # Request validation
│   │   ├── views.py            # /api/health/ and /api/routes/analyze/
│   │   └── tests.py            # Automated unit & API tests
│   ├── Procfile
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── RouteMap.jsx
│   │   │   ├── RouteComparisonCards.jsx
│   │   │   └── CheckpointInspector.jsx
│   │   ├── api.js
│   │   ├── App.jsx
│   │   └── index.css
│   └── vercel.json
└── render.yaml
```

---

## 5. API Integrations

- **Geocoding**: OpenStreetMap Nominatim (`nominatim.openstreetmap.org`) with Open-Meteo Geocoding fallback (or Mapbox Geocoding when `MAPBOX_ACCESS_TOKEN` is set).
- **Routing**: OSRM (`router.project-osrm.org`) returning up to 3 genuine driving alternatives with GeoJSON geometry (or Mapbox Directions when `MAPBOX_ACCESS_TOKEN` is set).
- **Weather**: Open-Meteo Forecast API (`api.open-meteo.com/v1/forecast`), batched across checkpoints, returning hourly `wind_speed_10m` (mph), `rain` (in/hr), and `snowfall` (converted from cm to in/hr dynamically via `hourly_units`).

### Backend Endpoints

- `GET /api/health/` — Service health and configured providers.
- `POST /api/routes/analyze/` — Full route, checkpoint, weather, risk, and recommendation analysis.

---

## 6. Risk Calculation Logic

| Condition | LOW | MODERATE | HIGH | SEVERE | NO TRAVEL |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Wind (mph)** | `< 25` | `25 to < 35` | `35 to < 45` | `45 to < 55` | `>= 55` |
| **Rain (in/hr)** | `< 0.10` | `0.10 to < 0.25` | `0.25 to < 0.50` | `0.50 to 1.00` | `> 1.00` |
| **Snow (in/hr)** | `< 0.5` | `0.5 to < 1.0` | `1.0 to < 2.0` | `2.0 to 3.0` | `> 3.0` |

Combined weather risk = highest applicable risk across wind, rain, and snow.

---

## 7. Truck Load Rules

1. **Wind >= 55 mph**: `NO TRAVEL` for every truck.
2. **Wind 45–54 mph AND load > 30,000 lb**: `NO TRAVEL`.
3. **Wind 35–44 mph AND load > 40,000 lb**: `SEVERE`.

Final checkpoint risk = worst applicable risk between combined weather risk and truck load risk.

---

## 8. Route Recommendation Algorithm

Risk-category miles are estimated by attributing each route segment distance (`checkpoint[i].distance - checkpoint[i-1].distance`) to the load-adjusted risk at `checkpoint[i]`.

Routes with `NO TRAVEL` checkpoints are separated and marked `UNSAFE / NO TRAVEL`. Safe routes are ranked using strict lexicographic priority:
1. Fewest `SEVERE` miles
2. Fewest `HIGH` miles
3. Lowest average risk score (`LOW=1, MODERATE=2, HIGH=3, SEVERE=4, NO TRAVEL=5`)
4. Shortest travel duration

---

## 9. Environment Variables

### Backend (`backend/.env`)
See `backend/.env.example`:
- `DJANGO_SECRET_KEY`
- `DJANGO_DEBUG` (`True` locally, `False` in production)
- `DJANGO_ALLOWED_HOSTS`
- `DATABASE_URL` (optional; defaults to SQLite)
- `CORS_ALLOWED_ORIGINS` (e.g. `http://localhost:5173`)
- `MAPBOX_ACCESS_TOKEN` (optional)

### Frontend (`frontend/.env`)
See `frontend/.env.example`:
- `VITE_API_BASE_URL` (leave empty locally to use Vite's `/api` proxy; set to Render URL in production)
- `VITE_MAPTILER_API_KEY` (optional; if set, uses MapTiler `dataviz-dark` tiles; otherwise falls back to OpenStreetMap standard tiles with a dark-navy CSS theme)

---

## 10. Local Setup Instructions

```bash
# 1. Backend setup
cd backend
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate

# 2. Frontend setup
cd ../frontend
npm install
```

---

## 11. Backend Startup

```bash
cd backend
.\.venv\Scripts\Activate.ps1
python manage.py runserver 8000
```

Run unit & API tests:
```bash
python manage.py test routing
```

---

## 12. Frontend Startup

```bash
cd frontend
npm run dev
```
Open `http://localhost:5173`.

---

## 13. Deployment Instructions

- **Backend (Render)**:
  - Use the included `render.yaml` blueprint (rootDir: `backend`, `pip install -r requirements.txt && python manage.py collectstatic --noinput && python manage.py migrate --noinput`, start command: `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 2 --timeout 60`).
  - Set `CORS_ALLOWED_ORIGINS` to your deployed Vercel frontend URL.
- **Frontend (Vercel)**:
  - Import the repository with root directory `frontend` (uses `frontend/vercel.json`).
  - Set `VITE_API_BASE_URL` to your deployed Render backend URL.
