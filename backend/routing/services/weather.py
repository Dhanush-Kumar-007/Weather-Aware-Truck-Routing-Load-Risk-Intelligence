"""Batched weather forecast service using Open-Meteo API."""
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

# Open-Meteo supports batching multiple coordinates in a single request
BATCH_SIZE = 45
MAX_FORECAST_HOURS = 48


@dataclass
class WeatherObservation:
    wind_mph: Optional[float]
    rain_in_per_hr: Optional[float]
    snow_in_per_hr: Optional[float]
    forecast_timestamp: Optional[str]
    data_available: bool
    hourly_series: List[Dict]  # 0..48h offset series for heatmap slider


def _convert_wind_to_mph(value: Optional[float], unit: str) -> Optional[float]:
    if value is None:
        return None
    u = unit.lower()
    if "mp/h" in u or "mph" in u:
        return float(value)
    if "km/h" in u or "kmh" in u:
        return float(value) * 0.621371
    if "m/s" in u:
        return float(value) * 2.23694
    if "kn" in u:
        return float(value) * 1.15078
    return float(value)


def _convert_precip_to_inches(value: Optional[float], unit: str) -> Optional[float]:
    if value is None:
        return None
    u = unit.lower()
    if "inch" in u or "in" == u:
        return float(value)
    if "cm" in u:
        return float(value) / 2.54
    if "mm" in u:
        return float(value) / 25.4
    return float(value)


def _parse_iso_utc(ts_str: str) -> datetime:
    # Open-Meteo returns ISO timestamps like "2026-12-17T14:00"
    dt = datetime.fromisoformat(ts_str)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _extract_closest_hour_index(times_dt: List[datetime], target_dt: datetime) -> Optional[int]:
    if not times_dt:
        return None
    target_utc = target_dt.astimezone(timezone.utc) if target_dt.tzinfo else target_dt.replace(tzinfo=timezone.utc)
    best_idx = 0
    best_diff = abs((times_dt[0] - target_utc).total_seconds())
    for idx, dt in enumerate(times_dt[1:], start=1):
        diff = abs((dt - target_utc).total_seconds())
        if diff < best_diff:
            best_diff = diff
            best_idx = idx
    # If closest forecast is more than 3 hours away from target arrival, treat as out of range
    if best_diff > 3 * 3600:
        return None
    return best_idx


def fetch_weather_for_coordinates(
    coord_arrival_pairs: List[Tuple[float, float, datetime]],
    departure_dt: datetime,
) -> tuple[List[WeatherObservation], Dict]:
    """
    Fetch hourly weather forecasts in batches for a list of (lat, lon, estimated_arrival).
    Returns (observations_list, metadata_dict).
    """
    if not coord_arrival_pairs:
        return [], {"provider": "Open-Meteo", "max_forecast_hours": 0, "warning": None}

    dep_utc = departure_dt.astimezone(timezone.utc) if departure_dt.tzinfo else departure_dt.replace(tzinfo=timezone.utc)

    # Compute forecast_days needed to cover departure + max arrival/48h from now
    now_utc = datetime.now(timezone.utc)
    max_target = max(
        [dep_utc + timedelta(hours=MAX_FORECAST_HOURS)] +
        [dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc) for _, _, dt in coord_arrival_pairs]
    )
    days_ahead = max(3, min(16, int((max_target - now_utc).total_seconds() // 86400) + 2))

    observations: List[WeatherObservation] = []
    api_warnings: List[str] = []
    max_supported_offset_hours = 0

    for start in range(0, len(coord_arrival_pairs), BATCH_SIZE):
        batch = coord_arrival_pairs[start : start + BATCH_SIZE]
        lats = ",".join(f"{lat:.4f}" for lat, _, _ in batch)
        lons = ",".join(f"{lon:.4f}" for _, lon, _ in batch)

        params = {
            "latitude": lats,
            "longitude": lons,
            "hourly": "wind_speed_10m,rain,snowfall",
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timezone": "UTC",
            "forecast_days": days_ahead,
        }

        try:
            resp = requests.get(
                settings.OPEN_METEO_BASE_URL,
                params=params,
                timeout=settings.REQUEST_TIMEOUT_SECONDS,
            )
            resp.raise_for_status()
            payload = resp.json()
        except requests.RequestException as exc:
            logger.warning("Open-Meteo batch request failed: %s", exc)
            api_warnings.append(f"Weather API error for batch {start // BATCH_SIZE + 1}: {exc}")
            for _ in batch:
                observations.append(
                    WeatherObservation(
                        wind_mph=None,
                        rain_in_per_hr=None,
                        snow_in_per_hr=None,
                        forecast_timestamp=None,
                        data_available=False,
                        hourly_series=[],
                    )
                )
            continue

        # Open-Meteo returns a single dict when 1 coordinate is passed, or a list of dicts for >1
        results = payload if isinstance(payload, list) else [payload]

        for idx, (_, _, arrival_dt) in enumerate(batch):
            item = results[idx] if idx < len(results) else {}
            hourly = item.get("hourly") or {}
            units = item.get("hourly_units") or {}
            raw_times = hourly.get("time") or []
            winds = hourly.get("wind_speed_10m") or []
            rains = hourly.get("rain") or []
            snows = hourly.get("snowfall") or []

            wind_unit = units.get("wind_speed_10m", "mph")
            rain_unit = units.get("rain", "inch")
            snow_unit = units.get("snowfall", "cm")

            times_dt = [_parse_iso_utc(t) for t in raw_times]
            match_idx = _extract_closest_hour_index(times_dt, arrival_dt)

            if match_idx is None:
                observations.append(
                    WeatherObservation(
                        wind_mph=None,
                        rain_in_per_hr=None,
                        snow_in_per_hr=None,
                        forecast_timestamp=None,
                        data_available=False,
                        hourly_series=[],
                    )
                )
                continue

            w_val = _convert_wind_to_mph(winds[match_idx] if match_idx < len(winds) else None, wind_unit)
            r_val = _convert_precip_to_inches(rains[match_idx] if match_idx < len(rains) else None, rain_unit)
            s_val = _convert_precip_to_inches(snows[match_idx] if match_idx < len(snows) else None, snow_unit)

            # Build 0..48h offset series relative to departure_dt
            hourly_series: List[Dict] = []
            for h_idx, dt in enumerate(times_dt):
                offset_h = round((dt - dep_utc).total_seconds() / 3600.0)
                if 0 <= offset_h <= MAX_FORECAST_HOURS:
                    if offset_h > max_supported_offset_hours:
                        max_supported_offset_hours = offset_h
                    hw = _convert_wind_to_mph(winds[h_idx] if h_idx < len(winds) else None, wind_unit)
                    hr = _convert_precip_to_inches(rains[h_idx] if h_idx < len(rains) else None, rain_unit)
                    hs = _convert_precip_to_inches(snows[h_idx] if h_idx < len(snows) else None, snow_unit)
                    hourly_series.append(
                        {
                            "offset_hours": int(offset_h),
                            "timestamp": raw_times[h_idx] + "Z",
                            "wind_mph": round(hw, 2) if hw is not None else 0.0,
                            "rain_in_per_hr": round(hr, 3) if hr is not None else 0.0,
                            "snow_in_per_hr": round(hs, 3) if hs is not None else 0.0,
                        }
                    )

            observations.append(
                WeatherObservation(
                    wind_mph=round(w_val, 2) if w_val is not None else None,
                    rain_in_per_hr=round(r_val, 3) if r_val is not None else None,
                    snow_in_per_hr=round(s_val, 3) if s_val is not None else None,
                    forecast_timestamp=raw_times[match_idx] + "Z",
                    data_available=True,
                    hourly_series=hourly_series,
                )
            )

    meta = {
        "provider": "Open-Meteo",
        "max_forecast_hours": max_supported_offset_hours,
        "warning": "; ".join(api_warnings) if api_warnings else None,
    }
    return observations, meta
