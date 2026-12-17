import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Circle,
  CircleMarker,
  MapContainer,
  Polyline,
  Popup,
  TileLayer,
  useMap,
} from "react-leaflet";

const ROUTE_COLORS = ["#14b8a6", "#38bdf8", "#a78bfa"];

export const RISK_COLORS = {
  LOW: "#10b981",
  MODERATE: "#f59e0b",
  HIGH: "#f97316",
  SEVERE: "#ef4444",
  "NO TRAVEL": "#dc2626",
};

const OSM_TILE_CONFIG = {
  provider: "OpenStreetMap",
  isOsmFallback: true,
  url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
  attribution:
    '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
};

export function getTileConfig(forceOsmFallback = false) {
  const maptilerKey = (import.meta.env.VITE_MAPTILER_API_KEY || "").trim();
  if (maptilerKey && !forceOsmFallback) {
    return {
      provider: "MapTiler",
      isOsmFallback: false,
      url: `https://api.maptiler.com/maps/streets-v2-dark/256/{z}/{x}/{y}.png?key=${encodeURIComponent(
        maptilerKey
      )}`,
      attribution:
        '&copy; <a href="https://www.maptiler.com/copyright/">MapTiler</a> &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    };
  }
  return OSM_TILE_CONFIG;
}

function FitBounds({ selectedRoute, routes, origin, destination }) {
  const map = useMap();

  useEffect(() => {
    const points = [];
    const targetRoutes = selectedRoute ? [selectedRoute] : routes || [];

    if (targetRoutes.length) {
      targetRoutes.forEach((r) => {
        if (r.geometry?.length) {
          for (let i = 0; i < r.geometry.length; i += 10) {
            points.push(r.geometry[i]);
          }
          points.push(r.geometry[r.geometry.length - 1]);
        }
      });
    } else {
      if (origin) points.push([origin.lat, origin.lon]);
      if (destination) points.push([destination.lat, destination.lon]);
    }

    if (points.length >= 2) {
      map.fitBounds(points, { padding: [36, 36] });
    }
  }, [map, selectedRoute, routes, origin, destination]);

  return null;
}

function getForecastAtOffset(checkpoint, offsetHours) {
  if (!checkpoint?.forecast_series?.length) return null;
  let best = checkpoint.forecast_series[0];
  let bestDiff = Math.abs(best.offset_hours - offsetHours);
  for (const pt of checkpoint.forecast_series) {
    const diff = Math.abs(pt.offset_hours - offsetHours);
    if (diff < bestDiff) {
      best = pt;
      bestDiff = diff;
    }
  }
  return bestDiff <= 2 ? best : null;
}

export default function RouteMap({
  analysis,
  selectedRouteId,
  onSelectRoute,
  selectedCheckpoint,
  onSelectCheckpoint,
  showHeatmap,
  forecastOffsetHours,
  onTileStatusChange,
}) {
  const [forceOsmFallback, setForceOsmFallback] = useState(false);
  const tileConfig = useMemo(
    () => getTileConfig(forceOsmFallback),
    [forceOsmFallback]
  );
  const errorCountRef = useRef(0);

  const routes = analysis?.routes || [];
  const origin = analysis?.request?.origin;
  const destination = analysis?.request?.destination;
  const selectedRoute =
    routes.find((r) => r.route_id === selectedRouteId) || routes[0];

  const defaultCenter = origin ? [origin.lat, origin.lon] : [39.8283, -98.5795];

  return (
    <div className={`map-wrapper ${tileConfig.isOsmFallback ? "osm-dark-tiles" : ""}`}>
      <MapContainer
        center={defaultCenter}
        zoom={origin ? 6 : 4}
        scrollWheelZoom={true}
      >
        <TileLayer
          key={tileConfig.provider}
          attribution={tileConfig.attribution}
          url={tileConfig.url}
          eventHandlers={{
            tileload: () => {
              errorCountRef.current = 0;
              onTileStatusChange?.("available", tileConfig.provider);
            },
            tileerror: () => {
              errorCountRef.current += 1;
              if (!forceOsmFallback && tileConfig.provider === "MapTiler") {
                // Automatically fall back to OpenStreetMap if MapTiler key is rejected/restricted
                errorCountRef.current = 0;
                setForceOsmFallback(true);
                return;
              }
              if (errorCountRef.current >= 3) {
                onTileStatusChange?.("unavailable", tileConfig.provider);
              }
            },
          }}
        />

        <FitBounds
          selectedRoute={selectedRoute}
          routes={routes}
          origin={origin}
          destination={destination}
        />

        {/* Draw non-selected routes underneath */}
        {routes
          .filter((r) => r.route_id !== selectedRoute?.route_id)
          .map((route) => {
            const colorIdx = routes.findIndex((x) => x.route_id === route.route_id);
            const color = ROUTE_COLORS[colorIdx % ROUTE_COLORS.length];
            return (
              <Polyline
                key={route.route_id}
                positions={route.geometry}
                pathOptions={{
                  color,
                  weight: 4,
                  opacity: 0.45,
                  dashArray: "6 6",
                }}
                eventHandlers={{
                  click: () => onSelectRoute(route.route_id),
                }}
              />
            );
          })}

        {/* Selected route highlighted */}
        {selectedRoute && (
          <Polyline
            positions={selectedRoute.geometry}
            pathOptions={{
              color:
                ROUTE_COLORS[
                  routes.findIndex((x) => x.route_id === selectedRoute.route_id) %
                    ROUTE_COLORS.length
                ],
              weight: 6,
              opacity: 0.95,
            }}
          />
        )}

        {/* Weather Heatmap Corridor along selected route */}
        {showHeatmap &&
          selectedRoute?.checkpoints?.map((cp) => {
            const forecastPt = getForecastAtOffset(cp, forecastOffsetHours);
            const riskLevel = forecastPt
              ? forecastPt.load_adjusted_risk
              : cp.load_adjusted_risk;
            const color = RISK_COLORS[riskLevel] || "#10b981";
            return (
              <Circle
                key={`heat-${cp.index}`}
                center={[cp.lat, cp.lon]}
                radius={20000}
                pathOptions={{
                  color: "transparent",
                  fillColor: color,
                  fillOpacity: riskLevel === "LOW" ? 0.16 : 0.34,
                }}
                interactive={false}
              />
            );
          })}

        {/* Checkpoint markers on selected route */}
        {selectedRoute?.checkpoints?.map((cp) => {
          const isSelected = selectedCheckpoint?.index === cp.index;
          const color = RISK_COLORS[cp.load_adjusted_risk] || "#10b981";
          return (
            <CircleMarker
              key={`cp-${cp.index}`}
              center={[cp.lat, cp.lon]}
              radius={isSelected ? 9 : cp.is_destination || cp.index === 0 ? 7 : 5}
              pathOptions={{
                color: isSelected ? "#ffffff" : "#0b111e",
                weight: isSelected ? 2.5 : 1.5,
                fillColor: color,
                fillOpacity: 1,
              }}
              eventHandlers={{
                click: () => onSelectCheckpoint(cp),
              }}
            >
              <Popup>
                <div style={{ color: "#0f172a", minWidth: 190 }}>
                  <strong>
                    {cp.index === 0
                      ? "Origin (Mile 0)"
                      : cp.is_destination
                      ? `Destination (Mile ${cp.distance_miles})`
                      : `Checkpoint #${cp.index} (Mile ${cp.distance_miles})`}
                  </strong>
                  <div style={{ fontSize: 12, marginTop: 4 }}>
                    Risk: <strong>{cp.load_adjusted_risk}</strong>
                    <br />
                    Wind: {cp.weather?.wind_mph ?? "N/A"} mph
                    <br />
                    Rain: {cp.weather?.rain_in_per_hr ?? "N/A"} in/hr
                    <br />
                    Snow: {cp.weather?.snow_in_per_hr ?? "N/A"} in/hr
                    <br />
                    Forecast: {cp.weather?.forecast_timestamp || "N/A"}
                  </div>
                </div>
              </Popup>
            </CircleMarker>
          );
        })}

        {/* Origin & Destination Markers */}
        {origin && (
          <CircleMarker
            center={[origin.lat, origin.lon]}
            radius={8}
            pathOptions={{
              color: "#ffffff",
              weight: 2,
              fillColor: "#14b8a6",
              fillOpacity: 1,
            }}
          >
            <Popup>
              <div style={{ color: "#0f172a" }}>
                <strong>Origin</strong>
                <div>{origin.display_name}</div>
              </div>
            </Popup>
          </CircleMarker>
        )}

        {destination && (
          <CircleMarker
            center={[destination.lat, destination.lon]}
            radius={8}
            pathOptions={{
              color: "#ffffff",
              weight: 2,
              fillColor: "#f43f5e",
              fillOpacity: 1,
            }}
          >
            <Popup>
              <div style={{ color: "#0f172a" }}>
                <strong>Destination</strong>
                <div>{destination.display_name}</div>
              </div>
            </Popup>
          </CircleMarker>
        )}
      </MapContainer>
    </div>
  );
}
