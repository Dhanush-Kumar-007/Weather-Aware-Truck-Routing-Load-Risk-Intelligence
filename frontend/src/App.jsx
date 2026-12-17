import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  CloudRain,
  Compass,
  Loader2,
  Route as RouteIcon,
  ShieldCheck,
  Sliders,
  Truck,
} from "lucide-react";
import { analyzeRoutes, checkHealth } from "./api";
import CheckpointInspector from "./components/CheckpointInspector";
import RouteComparisonCards from "./components/RouteComparisonCards";
import RouteMap from "./components/RouteMap";

function getDefaultDate() {
  const d = new Date();
  return d.toISOString().slice(0, 10);
}

export default function App() {
  const [origin, setOrigin] = useState("Chicago, IL");
  const [destination, setDestination] = useState("Minneapolis, MN");
  const [departureDate, setDepartureDate] = useState(getDefaultDate);
  const [departureTime, setDepartureTime] = useState("08:00");
  const [loadWeightLb, setLoadWeightLb] = useState("38000");
  const [intervalMiles, setIntervalMiles] = useState(25);

  const [health, setHealth] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [analysis, setAnalysis] = useState(null);
  const [selectedRouteId, setSelectedRouteId] = useState(null);
  const [selectedCheckpoint, setSelectedCheckpoint] = useState(null);

  const [showHeatmap, setShowHeatmap] = useState(true);
  const [forecastOffsetHours, setForecastOffsetHours] = useState(0);

  useEffect(() => {
    checkHealth()
      .then((res) => setHealth(res))
      .catch(() => setHealth(null));
  }, []);

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");

    if (!origin.trim() || !destination.trim()) {
      setError("Please enter both an origin and a destination.");
      return;
    }
    const weight = Number(loadWeightLb);
    if (Number.isNaN(weight) || weight < 0 || weight > 200000) {
      setError("Truck load weight must be between 0 and 200,000 lb.");
      return;
    }

    setLoading(true);
    try {
      const result = await analyzeRoutes({
        origin: origin.trim(),
        destination: destination.trim(),
        departure_date: departureDate,
        departure_time: departureTime,
        load_weight_lb: weight,
        sampling_interval_miles: intervalMiles,
      });
      setAnalysis(result);
      const topRoute = result.routes?.[0];
      setSelectedRouteId(topRoute?.route_id || null);
      setSelectedCheckpoint(topRoute?.checkpoints?.[0] || null);
      setForecastOffsetHours(0);
    } catch (err) {
      setError(err.message || "Failed to analyze routes.");
    } finally {
      setLoading(false);
    }
  }

  function handleSelectRoute(routeId) {
    setSelectedRouteId(routeId);
    const route = analysis?.routes?.find((r) => r.route_id === routeId);
    setSelectedCheckpoint(route?.checkpoints?.[0] || null);
  }

  function applyPreset(orig, dest, weight) {
    setOrigin(orig);
    setDestination(dest);
    setLoadWeightLb(String(weight));
  }

  const maxSupportedHours = analysis?.weather_meta?.max_forecast_hours ?? 48;
  const sliderOutOfRange =
    analysis && forecastOffsetHours > maxSupportedHours;

  return (
    <div className="app-shell">
      <header className="top-header">
        <div className="brand-group">
          <div className="brand-logo">
            <Truck size={20} />
          </div>
          <div>
            <div className="brand-title">Spotter Freight Dispatch</div>
            <div className="brand-subtitle">
              Weather-Aware Truck Routing &amp; Load Risk Intelligence
            </div>
          </div>
        </div>

        <div className="header-status">
          <span>
            Weather:{" "}
            <strong>{health?.weather_provider || "Open-Meteo"}</strong>
          </span>
          <span>
            Routing:{" "}
            <strong>{health?.routing_provider || "OSRM"}</strong>
          </span>
          <span className={`status-pill ${health ? "" : "offline"}`}>
            <span className="status-dot" />
            {health ? "API Connected" : "API Offline"}
          </span>
        </div>
      </header>

      <main className="dashboard-grid">
        {/* Left Sidebar: Route Input + Checkpoint Inspector */}
        <aside className="sidebar-col">
          <section className="panel-card">
            <div className="panel-header">
              <div className="panel-title">
                <Compass size={16} color="var(--accent-teal)" />
                Route &amp; Load Parameters
              </div>
            </div>

            <form className="form-stack" onSubmit={handleSubmit}>
              <div>
                <label className="field-label" htmlFor="origin-input">
                  Origin Location
                </label>
                <input
                  id="origin-input"
                  className="field-input"
                  value={origin}
                  onChange={(e) => setOrigin(e.target.value)}
                  placeholder="e.g. Chicago, IL"
                  required
                />
              </div>

              <div>
                <label className="field-label" htmlFor="dest-input">
                  Destination Location
                </label>
                <input
                  id="dest-input"
                  className="field-input"
                  value={destination}
                  onChange={(e) => setDestination(e.target.value)}
                  placeholder="e.g. Minneapolis, MN"
                  required
                />
              </div>

              <div className="preset-row">
                <button
                  type="button"
                  className="preset-chip"
                  onClick={() =>
                    applyPreset("Chicago, IL", "Minneapolis, MN", 38000)
                  }
                >
                  CHI → MSP
                </button>
                <button
                  type="button"
                  className="preset-chip"
                  onClick={() =>
                    applyPreset("Denver, CO", "Salt Lake City, UT", 44000)
                  }
                >
                  DEN → SLC
                </button>
                <button
                  type="button"
                  className="preset-chip"
                  onClick={() =>
                    applyPreset("Dallas, TX", "Atlanta, GA", 28000)
                  }
                >
                  DAL → ATL
                </button>
              </div>

              <div className="form-row-2">
                <div>
                  <label className="field-label" htmlFor="date-input">
                    Departure Date (UTC)
                  </label>
                  <input
                    id="date-input"
                    type="date"
                    className="field-input"
                    value={departureDate}
                    onChange={(e) => setDepartureDate(e.target.value)}
                    required
                  />
                </div>
                <div>
                  <label className="field-label" htmlFor="time-input">
                    Departure Time (UTC)
                  </label>
                  <input
                    id="time-input"
                    type="time"
                    className="field-input"
                    value={departureTime}
                    onChange={(e) => setDepartureTime(e.target.value)}
                    required
                  />
                </div>
              </div>

              <div>
                <label className="field-label" htmlFor="weight-input">
                  Truck Load Weight (lb)
                </label>
                <input
                  id="weight-input"
                  type="number"
                  min="0"
                  max="200000"
                  step="500"
                  className="field-input"
                  value={loadWeightLb}
                  onChange={(e) => setLoadWeightLb(e.target.value)}
                  required
                />
              </div>

              <div>
                <label className="field-label">
                  Weather Sampling Interval
                </label>
                <div className="interval-group">
                  {[10, 25, 50].map((val) => (
                    <button
                      key={val}
                      type="button"
                      className={`interval-btn ${
                        intervalMiles === val ? "active" : ""
                      }`}
                      onClick={() => setIntervalMiles(val)}
                    >
                      {val} mi
                    </button>
                  ))}
                </div>
              </div>

              <button
                type="submit"
                className="primary-btn"
                disabled={loading}
              >
                {loading ? (
                  <>
                    <Loader2 size={16} className="spin" />
                    Analyzing Routes &amp; Weather...
                  </>
                ) : (
                  <>
                    <RouteIcon size={16} />
                    Analyze Routes
                  </>
                )}
              </button>
            </form>
          </section>

          <CheckpointInspector checkpoint={selectedCheckpoint} />
        </aside>

        {/* Right Main Area: Recommendation Banner, Map + Heatmap Slider, Route Comparison Cards */}
        <section className="main-col">
          {error && (
            <div className="alert-box alert-error">
              <AlertTriangle size={18} style={{ flexShrink: 0 }} />
              <div>{error}</div>
            </div>
          )}

          {analysis?.routing_note && (
            <div className="alert-box alert-warning">
              <AlertTriangle size={18} style={{ flexShrink: 0 }} />
              <div>{analysis.routing_note}</div>
            </div>
          )}

          {analysis?.recommendation && (
            <div
              className={`alert-box ${
                analysis.recommendation.all_routes_unsafe
                  ? "alert-error"
                  : "alert-info"
              }`}
            >
              {analysis.recommendation.all_routes_unsafe ? (
                <AlertTriangle size={18} style={{ flexShrink: 0 }} />
              ) : (
                <ShieldCheck size={18} style={{ flexShrink: 0 }} />
              )}
              <div>
                <strong>
                  {analysis.recommendation.all_routes_unsafe
                    ? "Travel Advisory — Unsafe Conditions"
                    : `Recommended: ${analysis.recommendation.recommended_route_name}`}
                </strong>
                <div style={{ marginTop: 2 }}>
                  {analysis.recommendation.explanation}
                </div>
              </div>
            </div>
          )}

          {/* Map & Forecast Heatmap Panel */}
          <div className="panel-card">
            <div className="panel-header">
              <div className="panel-title">
                <CloudRain size={16} color="var(--accent-teal)" />
                Corridor Map &amp; Weather Risk Heatmap
              </div>
              <label
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: "0.4rem",
                  fontSize: "0.78rem",
                  color: "var(--text-secondary)",
                  cursor: "pointer",
                }}
              >
                <input
                  type="checkbox"
                  checked={showHeatmap}
                  onChange={(e) => setShowHeatmap(e.target.checked)}
                />
                Show Weather Heatmap
              </label>
            </div>

            <RouteMap
              analysis={analysis}
              selectedRouteId={selectedRouteId}
              onSelectRoute={handleSelectRoute}
              selectedCheckpoint={selectedCheckpoint}
              onSelectCheckpoint={setSelectedCheckpoint}
              showHeatmap={showHeatmap}
              forecastOffsetHours={forecastOffsetHours}
            />

            <div className="map-legend">
              <span className="legend-item">
                <span className="legend-dot" style={{ background: "#10b981" }} />
                LOW
              </span>
              <span className="legend-item">
                <span className="legend-dot" style={{ background: "#f59e0b" }} />
                MODERATE
              </span>
              <span className="legend-item">
                <span className="legend-dot" style={{ background: "#f97316" }} />
                HIGH
              </span>
              <span className="legend-item">
                <span className="legend-dot" style={{ background: "#ef4444" }} />
                SEVERE
              </span>
              <span className="legend-item">
                <span className="legend-dot" style={{ background: "#dc2626" }} />
                NO TRAVEL
              </span>
            </div>

            {/* 0 to 48 Hour Forecast Slider */}
            <div
              className="slider-box"
              style={{
                marginTop: "1rem",
                paddingTop: "0.85rem",
                borderTop: "1px solid var(--border-subtle)",
              }}
            >
              <div className="slider-header">
                <span
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: "0.4rem",
                    fontWeight: 600,
                  }}
                >
                  <Sliders size={14} color="var(--accent-teal)" />
                  Corridor Forecast Heatmap Offset
                </span>
                <span style={{ color: "var(--accent-teal)", fontWeight: 700 }}>
                  +{forecastOffsetHours} hours from departure
                </span>
              </div>
              <input
                type="range"
                min={0}
                max={48}
                step={1}
                value={forecastOffsetHours}
                onChange={(e) => setForecastOffsetHours(Number(e.target.value))}
                className="range-slider"
                disabled={!analysis}
              />
              {sliderOutOfRange && (
                <div style={{ fontSize: "0.75rem", color: "#fcd34d" }}>
                  Forecast data from Open-Meteo is currently available up to +
                  {maxSupportedHours}h for this departure window.
                </div>
              )}
            </div>
          </div>

          {/* Route Comparison Cards */}
          <RouteComparisonCards
            routes={analysis?.routes}
            selectedRouteId={selectedRouteId}
            onSelectRoute={handleSelectRoute}
          />
        </section>
      </main>
    </div>
  );
}
