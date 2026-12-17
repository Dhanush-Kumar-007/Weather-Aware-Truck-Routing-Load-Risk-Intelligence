"""Geocoding service using Nominatim with Open-Meteo fallback."""
import logging
from dataclasses import dataclass
from typing import Optional

import requests
from django.conf import settings

logger = logging.getLogger(__name__)


class GeocodingError(Exception):
    """Raised when a location cannot be geocoded."""


@dataclass(frozen=True)
class GeoLocation:
    query: str
    display_name: str
    lat: float
    lon: float


def _geocode_mapbox(query: str, timeout: float) -> Optional[GeoLocation]:
    token = getattr(settings, "MAPBOX_ACCESS_TOKEN", "")
    if not token:
        return None
    url = f"https://api.mapbox.com/geocoding/v5/mapbox.places/{requests.utils.quote(query)}.json"
    resp = requests.get(
        url,
        params={"access_token": token, "limit": 1},
        timeout=timeout,
    )
    resp.raise_for_status()
    data = resp.json()
    features = data.get("features") or []
    if not features:
        return None
    feat = features[0]
    lon, lat = feat["center"]
    return GeoLocation(
        query=query,
        display_name=feat.get("place_name", query),
        lat=float(lat),
        lon=float(lon),
    )


def _geocode_nominatim(query: str, timeout: float) -> Optional[GeoLocation]:
    url = "https://nominatim.openstreetmap.org/search"
    headers = {"User-Agent": settings.NOMINATIM_USER_AGENT}
    resp = requests.get(
        url,
        params={"q": query, "format": "json", "limit": 1},
        headers=headers,
        timeout=timeout,
    )
    resp.raise_for_status()
    results = resp.json()
    if not results:
        return None
    top = results[0]
    return GeoLocation(
        query=query,
        display_name=top.get("display_name", query),
        lat=float(top["lat"]),
        lon=float(top["lon"]),
    )


def _geocode_open_meteo(query: str, timeout: float) -> Optional[GeoLocation]:
    # Open-Meteo geocoding works best on city names (strip state/country suffix if needed)
    city_part = query.split(",")[0].strip()
    url = "https://geocoding-api.open-meteo.com/v1/search"
    resp = requests.get(
        url,
        params={"name": city_part, "count": 1, "language": "en", "format": "json"},
        timeout=timeout,
    )
    resp.raise_for_status()
    data = resp.json()
    results = data.get("results") or []
    if not results:
        return None
    top = results[0]
    parts = [top.get("name"), top.get("admin1"), top.get("country")]
    display = ", ".join(p for p in parts if p)
    return GeoLocation(
        query=query,
        display_name=display or query,
        lat=float(top["latitude"]),
        lon=float(top["longitude"]),
    )


def geocode_location(query: str) -> GeoLocation:
    """Resolve a human-readable address or city name into latitude/longitude."""
    cleaned = query.strip()
    if not cleaned:
        raise GeocodingError("Location query cannot be empty.")

    timeout = settings.REQUEST_TIMEOUT_SECONDS
    errors = []

    if settings.MAPBOX_ACCESS_TOKEN:
        try:
            loc = _geocode_mapbox(cleaned, timeout)
            if loc:
                return loc
        except requests.RequestException as exc:
            logger.warning("Mapbox geocoding failed for '%s': %s", cleaned, exc)
            errors.append(str(exc))

    try:
        loc = _geocode_nominatim(cleaned, timeout)
        if loc:
            return loc
    except requests.RequestException as exc:
        logger.warning("Nominatim geocoding failed for '%s': %s", cleaned, exc)
        errors.append(str(exc))

    try:
        loc = _geocode_open_meteo(cleaned, timeout)
        if loc:
            return loc
    except requests.RequestException as exc:
        logger.warning("Open-Meteo geocoding failed for '%s': %s", cleaned, exc)
        errors.append(str(exc))

    if errors:
        raise GeocodingError(
            f"Unable to geocode '{cleaned}' due to external service error: {errors[0]}"
        )
    raise GeocodingError(f"Location not found: '{cleaned}'. Please enter a valid city or address.")
