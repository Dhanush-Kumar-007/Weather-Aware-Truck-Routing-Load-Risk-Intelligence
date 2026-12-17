"""API views for weather-aware truck routing."""
import logging
from typing import Dict, List, Tuple

import requests
from django.conf import settings
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import RouteAnalyzeRequestSerializer
from .services.checkpoints import generate_checkpoints
from .services.geocoding import GeocodingError, geocode_location
from .services.recommendation import compute_route_metrics, rank_and_recommend_routes
from .services.risk_engine import assess_checkpoint_risk
from .services.routing import RoutingError, fetch_alternative_routes
from .services.weather import fetch_weather_for_coordinates

logger = logging.getLogger(__name__)


def _probe_url(url: str, params: dict | None = None, timeout: float = 3.0) -> bool:
    try:
        resp = requests.get(url, params=params, timeout=timeout)
        return resp.status_code < 500
    except requests.RequestException:
        return False


class HealthCheckView(APIView):
    """Health check endpoint reporting backend, routing, and weather availability."""

    def get(self, request):
        routing_provider = "Mapbox" if settings.MAPBOX_ACCESS_TOKEN else "OSRM"
        weather_provider = "Open-Meteo"

        if settings.MAPBOX_ACCESS_TOKEN:
            routing_ok = _probe_url(
                "https://api.mapbox.com/geocoding/v5/mapbox.places/Chicago.json",
                params={"access_token": settings.MAPBOX_ACCESS_TOKEN, "limit": 1},
            )
        else:
            routing_ok = _probe_url(
                f"{settings.OSRM_BASE_URL}/nearest/v1/driving/-87.6298,41.8781"
            )

        weather_ok = _probe_url(
            settings.OPEN_METEO_BASE_URL,
            params={
                "latitude": "41.8781",
                "longitude": "-87.6298",
                "hourly": "wind_speed_10m",
                "forecast_days": 1,
            },
        )

        overall_status = "ok" if (routing_ok and weather_ok) else "degraded"
        return Response(
            {
                "status": overall_status,
                "backend_status": "online",
                "routing_provider": routing_provider,
                "routing_status": "available" if routing_ok else "unavailable",
                "weather_provider": weather_provider,
                "weather_status": "available" if weather_ok else "unavailable",
            }
        )


class AnalyzeRoutesView(APIView):
    """
    POST /api/routes/analyze/
    Geocodes origin/destination, generates up to 3 alternative routes,
    places checkpoints at 10/25/50 mile intervals, fetches arrival-time weather,
    computes weather & truck-load risk, and recommends the safest route.
    """

    def post(self, request):
        serializer = RouteAnalyzeRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {"error": "Invalid request parameters.", "details": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        data = serializer.validated_data
        origin_query = data["origin"]
        dest_query = data["destination"]
        departure_dt = data["departure_dt"]
        load_weight_lb = float(data["load_weight_lb"])
        interval_miles = int(data["sampling_interval_miles"])

        try:
            origin_loc = geocode_location(origin_query)
            dest_loc = geocode_location(dest_query)
        except GeocodingError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        try:
            route_options, routing_note = fetch_alternative_routes(origin_loc, dest_loc)
        except RoutingError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)

        # Generate checkpoints for every route first so we can batch all weather calls
        route_checkpoints = []
        flat_weather_requests: List[Tuple[float, float, object]] = []

        for route in route_options:
            cps = generate_checkpoints(
                coordinates=route.coordinates,
                total_distance_miles=route.distance_miles,
                total_duration_seconds=route.duration_seconds,
                departure_dt=departure_dt,
                interval_miles=interval_miles,
            )
            route_checkpoints.append(cps)
            for cp in cps:
                flat_weather_requests.append((cp.lat, cp.lon, cp.estimated_arrival))

        observations, weather_meta = fetch_weather_for_coordinates(
            flat_weather_requests, departure_dt
        )

        # Reassemble evaluated routes
        evaluated_routes: List[Dict] = []
        obs_cursor = 0

        for route, cps in zip(route_options, route_checkpoints):
            cp_payloads: List[Dict] = []
            for cp in cps:
                obs = observations[obs_cursor]
                obs_cursor += 1

                risk = assess_checkpoint_risk(
                    wind_mph=obs.wind_mph,
                    rain_in_per_hr=obs.rain_in_per_hr,
                    snow_in_per_hr=obs.snow_in_per_hr,
                    load_weight_lb=load_weight_lb,
                )

                # Also compute risk for each hour in the 0..48h forecast series for heatmap
                forecast_series = []
                for h_point in obs.hourly_series:
                    h_risk = assess_checkpoint_risk(
                        wind_mph=h_point["wind_mph"],
                        rain_in_per_hr=h_point["rain_in_per_hr"],
                        snow_in_per_hr=h_point["snow_in_per_hr"],
                        load_weight_lb=load_weight_lb,
                    )
                    forecast_series.append(
                        {
                            **h_point,
                            "weather_risk": h_risk.weather_risk,
                            "load_adjusted_risk": h_risk.final_risk,
                            "risk_score": h_risk.risk_score,
                        }
                    )

                cp_payloads.append(
                    {
                        "index": cp.index,
                        "lat": cp.lat,
                        "lon": cp.lon,
                        "distance_miles": cp.cumulative_distance_miles,
                        "cumulative_duration_seconds": cp.cumulative_duration_seconds,
                        "estimated_arrival": cp.estimated_arrival.isoformat(),
                        "is_destination": cp.is_destination,
                        "weather": {
                            "wind_mph": obs.wind_mph,
                            "rain_in_per_hr": obs.rain_in_per_hr,
                            "snow_in_per_hr": obs.snow_in_per_hr,
                            "forecast_timestamp": obs.forecast_timestamp,
                            "data_available": obs.data_available,
                        },
                        "risk": {
                            "wind_risk": risk.wind_risk,
                            "rain_risk": risk.rain_risk,
                            "snow_risk": risk.snow_risk,
                            "weather_risk": risk.weather_risk,
                            "load_risk": risk.load_risk,
                            "load_rule_triggered": risk.load_rule_triggered,
                            "load_adjusted_risk": risk.final_risk,
                        },
                        "load_adjusted_risk": risk.final_risk,
                        "risk_score": risk.risk_score,
                        "forecast_series": forecast_series,
                    }
                )

            route_dict = {
                "route_id": route.route_id,
                "name": route.name,
                "provider": route.provider,
                "distance_miles": route.distance_miles,
                "duration_seconds": round(route.duration_seconds, 1),
                "geometry": [[lat, lon] for lat, lon in route.coordinates],
                "checkpoints": cp_payloads,
            }
            route_dict["metrics"] = compute_route_metrics(route_dict)
            evaluated_routes.append(route_dict)

        ranked_routes, recommendation = rank_and_recommend_routes(evaluated_routes)

        return Response(
            {
                "request": {
                    "origin": {
                        "query": origin_loc.query,
                        "display_name": origin_loc.display_name,
                        "lat": origin_loc.lat,
                        "lon": origin_loc.lon,
                    },
                    "destination": {
                        "query": dest_loc.query,
                        "display_name": dest_loc.display_name,
                        "lat": dest_loc.lat,
                        "lon": dest_loc.lon,
                    },
                    "departure_utc": departure_dt.isoformat(),
                    "load_weight_lb": load_weight_lb,
                    "sampling_interval_miles": interval_miles,
                },
                "routes": ranked_routes,
                "recommendation": recommendation,
                "routing_note": routing_note,
                "weather_meta": weather_meta,
            },
            status=status.HTTP_200_OK,
        )
