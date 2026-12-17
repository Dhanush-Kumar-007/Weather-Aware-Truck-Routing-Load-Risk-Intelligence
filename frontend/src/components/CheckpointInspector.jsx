import React from "react";
import { MapPin } from "lucide-react";

function riskPillClass(risk) {
  return `risk-pill risk-${(risk || "LOW").replace(/\s+/g, "-")}`;
}

export default function CheckpointInspector({ checkpoint }) {
  if (!checkpoint) {
    return (
      <div className="panel-card">
        <div className="panel-header">
          <div className="panel-title">
            <MapPin size={16} color="var(--accent-teal)" />
            Checkpoint Details
          </div>
        </div>
        <p style={{ fontSize: "0.82rem", color: "var(--text-secondary)" }}>
          Click any checkpoint marker on the map to inspect arrival-time weather
          conditions, wind/precipitation values, and truck-load risk adjustments.
        </p>
      </div>
    );
  }

  const w = checkpoint.weather || {};
  const r = checkpoint.risk || {};
  const arrivalFormatted = new Date(checkpoint.estimated_arrival).toUTCString();

  return (
    <div className="panel-card">
      <div className="panel-header">
        <div className="panel-title">
          <MapPin size={16} color="var(--accent-teal)" />
          {checkpoint.index === 0
            ? "Origin Checkpoint"
            : checkpoint.is_destination
            ? "Destination Checkpoint"
            : `Checkpoint #${checkpoint.index}`}
        </div>
        <span className={riskPillClass(checkpoint.load_adjusted_risk)}>
          {checkpoint.load_adjusted_risk}
        </span>
      </div>

      <div className="checkpoint-grid">
        <div className="metric-cell">
          <div className="metric-label">Coordinates</div>
          <div className="metric-value" style={{ fontSize: "0.78rem" }}>
            {checkpoint.lat.toFixed(4)}, {checkpoint.lon.toFixed(4)}
          </div>
        </div>
        <div className="metric-cell">
          <div className="metric-label">Distance from Origin</div>
          <div className="metric-value">{checkpoint.distance_miles} mi</div>
        </div>
        <div className="metric-cell" style={{ gridColumn: "1 / -1" }}>
          <div className="metric-label">Estimated Arrival (UTC)</div>
          <div className="metric-value" style={{ fontSize: "0.78rem" }}>
            {arrivalFormatted}
          </div>
        </div>
        <div className="metric-cell">
          <div className="metric-label">Wind Speed</div>
          <div className="metric-value">
            {w.wind_mph !== null && w.wind_mph !== undefined
              ? `${w.wind_mph} mph`
              : "Unavailable"}
          </div>
        </div>
        <div className="metric-cell">
          <div className="metric-label">Rainfall</div>
          <div className="metric-value">
            {w.rain_in_per_hr !== null && w.rain_in_per_hr !== undefined
              ? `${w.rain_in_per_hr} in/hr`
              : "Unavailable"}
          </div>
        </div>
        <div className="metric-cell">
          <div className="metric-label">Snowfall</div>
          <div className="metric-value">
            {w.snow_in_per_hr !== null && w.snow_in_per_hr !== undefined
              ? `${w.snow_in_per_hr} in/hr`
              : "Unavailable"}
          </div>
        </div>
        <div className="metric-cell">
          <div className="metric-label">Weather Risk</div>
          <div style={{ marginTop: 2 }}>
            <span className={riskPillClass(r.weather_risk)}>
              {r.weather_risk}
            </span>
          </div>
        </div>
        <div className="metric-cell" style={{ gridColumn: "1 / -1" }}>
          <div className="metric-label">Load-Adjusted Risk</div>
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              marginTop: 4,
            }}
          >
            <span className={riskPillClass(r.load_adjusted_risk)}>
              {r.load_adjusted_risk}
            </span>
            <span style={{ fontSize: "0.72rem", color: "var(--text-muted)" }}>
              Forecast: {w.forecast_timestamp || "N/A"}
            </span>
          </div>
          {r.load_rule_triggered && (
            <div
              style={{
                fontSize: "0.72rem",
                color: "#fca5a5",
                marginTop: 6,
              }}
            >
              Rule triggered: {r.load_rule_triggered}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
