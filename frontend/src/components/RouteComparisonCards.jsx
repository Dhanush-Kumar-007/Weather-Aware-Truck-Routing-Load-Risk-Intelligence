import React from "react";
import { AlertTriangle, CheckCircle2, Navigation } from "lucide-react";

function formatDuration(seconds) {
  const totalMins = Math.round(seconds / 60);
  const hrs = Math.floor(totalMins / 60);
  const mins = totalMins % 60;
  return hrs > 0 ? `${hrs}h ${mins}m` : `${mins}m`;
}

export default function RouteComparisonCards({
  routes,
  selectedRouteId,
  onSelectRoute,
}) {
  if (!routes?.length) return null;

  return (
    <div className="routes-grid">
      {routes.map((route) => {
        const m = route.metrics;
        const isSelected = route.route_id === selectedRouteId;
        const isRecommended = route.is_recommended;
        const isUnsafe = !m.is_safe;

        let badgeClass = "badge-alternative";
        if (isRecommended) badgeClass = "badge-recommended";
        if (isUnsafe) badgeClass = "badge-unsafe";

        return (
          <div
            key={route.route_id}
            onClick={() => onSelectRoute(route.route_id)}
            className={`route-card ${isSelected ? "selected" : ""} ${
              isRecommended ? "recommended" : ""
            }`}
          >
            <div className="route-card-top">
              <div>
                <div className="route-name">{route.name}</div>
                <div style={{ fontSize: "0.72rem", color: "var(--text-muted)" }}>
                  Rank #{route.rank} &middot; {route.provider}
                </div>
              </div>
              <span className={`status-badge ${badgeClass}`}>
                {isRecommended && (
                  <CheckCircle2
                    size={11}
                    style={{ verticalAlign: "middle", marginRight: 4 }}
                  />
                )}
                {isUnsafe && (
                  <AlertTriangle
                    size={11}
                    style={{ verticalAlign: "middle", marginRight: 4 }}
                  />
                )}
                {route.recommendation_status}
              </span>
            </div>

            <div className="metrics-grid">
              <div className="metric-cell">
                <div className="metric-label">Distance</div>
                <div className="metric-value">{route.distance_miles} mi</div>
              </div>
              <div className="metric-cell">
                <div className="metric-label">Est. Time</div>
                <div className="metric-value">
                  {formatDuration(route.duration_seconds)}
                </div>
              </div>
              <div className="metric-cell">
                <div className="metric-label">Checkpoints</div>
                <div className="metric-value">{m.checkpoint_count}</div>
              </div>
              <div className="metric-cell">
                <div className="metric-label">Severe Miles</div>
                <div
                  className="metric-value"
                  style={{
                    color: m.severe_miles > 0 ? "#f87171" : "var(--text-primary)",
                  }}
                >
                  {m.severe_miles} mi
                </div>
              </div>
              <div className="metric-cell">
                <div className="metric-label">High-Risk Mi</div>
                <div
                  className="metric-value"
                  style={{
                    color:
                      m.high_risk_miles > 0 ? "#fb923c" : "var(--text-primary)",
                  }}
                >
                  {m.high_risk_miles} mi
                </div>
              </div>
              <div className="metric-cell">
                <div className="metric-label">Avg Risk</div>
                <div className="metric-value">
                  {m.average_risk_score.toFixed(2)}
                </div>
              </div>
            </div>

            {m.no_travel_checkpoints > 0 && (
              <div
                style={{
                  fontSize: "0.75rem",
                  color: "#fca5a5",
                  background: "rgba(239, 68, 68, 0.12)",
                  padding: "0.35rem 0.55rem",
                  borderRadius: 6,
                }}
              >
                {m.no_travel_checkpoints} NO TRAVEL checkpoint(s) detected
              </div>
            )}

            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: "0.35rem",
                fontSize: "0.75rem",
                color: isSelected ? "var(--accent-teal)" : "var(--text-muted)",
              }}
            >
              <Navigation size={12} />
              {isSelected ? "Showing checkpoints on map" : "Click to inspect route"}
            </div>
          </div>
        );
      })}
    </div>
  );
}
