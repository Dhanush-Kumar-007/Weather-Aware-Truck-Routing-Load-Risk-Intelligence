"""Routing service using OSRM (or Mapbox Directions if configured)."""
import logging
from dataclasses import dataclass
from typing import List, Optional, Tuple

import requests
from django.conf import settings

from .geocoding import GeoLocation

logger = logging.getLogger(__name__)

METERS_PER_MILE = 1609.344


class RoutingError(Exception):
    """Raised when routes cannot be retrieved from the routing provider."""


@dataclass
class RouteOption:
    route_id: str
    name: str
    distance_miles: float
    duration_seconds: float
    coordinates: List[Tuple[float, float]]  # List of (lat, lon)
    provider: str


def _fetch_osrm_routes(
    origin: GeoLocation, destination: GeoLocation, timeout: float
) -> List[RouteOption]:
    url = (
        f"{settings.OSRM_BASE_URL}/route/v1/driving/"
        f"{origin.lon},{origin.lat};{destination.lon},{destination.lat}"
    )
    params = {
        "alternatives": "3",
        "overview": "full",
        "geometries": "geojson",
        "steps": "false",
    }
    resp = requests.get(url, params=params, timeout=timeout)
    resp.raise_for_status()
    data = resp.json()

    if data.get("code") != "Ok":
        raise RoutingError(data.get("message") or "OSRM could not find a driving route.")

    raw_routes = data.get("routes") or []
    if not raw_routes:
        raise RoutingError("No driving routes returned between origin and destination.")

    options: List[RouteOption] = []
    for idx, route in enumerate(raw_routes[:3]):
        geom = route.get("geometry") or {}
        coords_lon_lat = geom.get("coordinates") or []
        if len(coords_lon_lat) < 2:
            continue
        # Convert GeoJSON [lon, lat] -> (lat, lon)
        coords_lat_lon = [(float(lat), float(lon)) for lon, lat in coords_lon_lat]
        dist_miles = float(route.get("distance", 0.0)) / METERS_PER_MILE
        duration_sec = float(route.get("duration", 0.0))

        legs = route.get("legs") or []
        summary = legs[0].get("summary", "").strip() if legs else ""
        label = f"Route {idx + 1}" + (f" via {summary}" if summary else "")

        options.append(
            RouteOption(
                route_id=f"route-{idx + 1}",
                name=label,
                distance_miles=round(dist_miles, 2),
                duration_seconds=duration_sec,
                coordinates=coords_lat_lon,
                provider="OSRM",
            )
        )
    return options


def _fetch_mapbox_routes(
    origin: GeoLocation, destination: GeoLocation, timeout: float
) -> List[RouteOption]:
    token = settings.MAPBOX_ACCESS_TOKEN
    url = (
        f"https://api.mapbox.com/directions/v5/mapbox/driving/"
        f"{origin.lon},{origin.lat};{destination.lon},{destination.lat}"
    )
    params = {
        "access_token": token,
        "alternatives": "true",
        "overview": "full",
        "geometries": "geojson",
    }
    resp = requests.get(url, params=params, timeout=timeout)
    resp.raise_for_status()
    data = resp.json()

    raw_routes = data.get("routes") or []
    if not raw_routes:
        raise RoutingError("Mapbox returned no routes between origin and destination.")

    options: List[RouteOption] = []
    for idx, route in enumerate(raw_routes[:3]):
        coords_lon_lat = (route.get("geometry") or {}).get("coordinates") or []
        if len(coords_lon_lat) < 2:
            continue
        coords_lat_lon = [(float(lat), float(lon)) for lon, lat in coords_lon_lat]
        dist_miles = float(route.get("distance", 0.0)) / METERS_PER_MILE
        duration_sec = float(route.get("duration", 0.0))
        legs = route.get("legs") or []
        summary = legs[0].get("summary", "").strip() if legs else ""
        label = f"Route {idx + 1}" + (f" via {summary}" if summary else "")
        options.append(
            RouteOption(
                route_id=f"route-{idx + 1}",
                name=label,
                distance_miles=round(dist_miles, 2),
                duration_seconds=duration_sec,
                coordinates=coords_lat_lon,
                provider="Mapbox",
            )
        )
    return options


def fetch_alternative_routes(
    origin: GeoLocation, destination: GeoLocation
) -> tuple[List[RouteOption], Optional[str]]:
    """
    Fetch up to 3 genuine alternative driving routes.
    Never fabricates routes if fewer than 3 are available; returns an informational note instead.
    """
    timeout = settings.REQUEST_TIMEOUT_SECONDS
    options: List[RouteOption] = []

    if settings.MAPBOX_ACCESS_TOKEN:
        try:
            options = _fetch_mapbox_routes(origin, destination, timeout)
        except (requests.RequestException, RoutingError) as exc:
            logger.warning("Mapbox routing failed, falling back to OSRM: %s", exc)

    if not options:
        try:
            options = _fetch_osrm_routes(origin, destination, timeout)
        except requests.Timeout as exc:
            raise RoutingError("Routing API timed out. Please try again.") from exc
        except requests.RequestException as exc:
            raise RoutingError(f"Routing API request failed: {exc}") from exc

    if not options:
        raise RoutingError("No valid driving routes could be generated.")

    note = None
    if len(options) < 3:
        note = (
            f"The routing provider returned {len(options)} genuine alternative route(s) "
            f"for this corridor (fewer than 3 available)."
        )

    return options, note
