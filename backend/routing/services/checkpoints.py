"""Checkpoint generation service along a route polyline."""
import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import List, Tuple

EARTH_RADIUS_MILES = 3958.7613


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in miles between two (lat, lon) points."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_MILES * c


@dataclass
class CheckpointPoint:
    index: int
    lat: float
    lon: float
    cumulative_distance_miles: float
    cumulative_duration_seconds: float
    estimated_arrival: datetime
    is_destination: bool = False


def generate_checkpoints(
    coordinates: List[Tuple[float, float]],
    total_distance_miles: float,
    total_duration_seconds: float,
    departure_dt: datetime,
    interval_miles: int,
) -> List[CheckpointPoint]:
    """
    Generate checkpoints at every `interval_miles` (10, 25, or 50) along the route polyline,
    starting at mile 0 (origin) and always including the destination as the final checkpoint.
    """
    if len(coordinates) < 2:
        raise ValueError("Route must contain at least two coordinates.")
    if interval_miles not in (10, 25, 50):
        raise ValueError("Sampling interval must be 10, 25, or 50 miles.")

    # Compute cumulative haversine distances along polyline vertices
    poly_cum_miles: List[float] = [0.0]
    for i in range(1, len(coordinates)):
        d = haversine_miles(
            coordinates[i - 1][0],
            coordinates[i - 1][1],
            coordinates[i][0],
            coordinates[i][1],
        )
        poly_cum_miles.append(poly_cum_miles[-1] + d)

    poly_total = poly_cum_miles[-1]
    effective_total = total_distance_miles if total_distance_miles > 0 else poly_total
    scale = (effective_total / poly_total) if poly_total > 0 else 1.0

    # Target mile markers: 0, interval, 2*interval, ..., and finally effective_total
    targets: List[float] = [0.0]
    current = float(interval_miles)
    while current < effective_total - 0.5:
        targets.append(current)
        current += float(interval_miles)
    targets.append(effective_total)

    checkpoints: List[CheckpointPoint] = []
    seg_idx = 0

    for idx, target_mile in enumerate(targets):
        is_dest = idx == len(targets) - 1
        if idx == 0:
            lat, lon = coordinates[0]
        elif is_dest:
            lat, lon = coordinates[-1]
        else:
            raw_target = target_mile / scale if scale > 0 else target_mile
            while seg_idx < len(poly_cum_miles) - 2 and poly_cum_miles[seg_idx + 1] < raw_target:
                seg_idx += 1

            seg_start_dist = poly_cum_miles[seg_idx]
            seg_end_dist = poly_cum_miles[seg_idx + 1]
            seg_len = seg_end_dist - seg_start_dist
            frac = ((raw_target - seg_start_dist) / seg_len) if seg_len > 0 else 0.0
            frac = max(0.0, min(1.0, frac))

            lat1, lon1 = coordinates[seg_idx]
            lat2, lon2 = coordinates[seg_idx + 1]
            lat = lat1 + frac * (lat2 - lat1)
            lon = lon1 + frac * (lon2 - lon1)

        ratio = (target_mile / effective_total) if effective_total > 0 else 0.0
        cum_sec = total_duration_seconds * ratio
        est_arrival = departure_dt + timedelta(seconds=cum_sec)

        checkpoints.append(
            CheckpointPoint(
                index=idx,
                lat=round(lat, 5),
                lon=round(lon, 5),
                cumulative_distance_miles=round(target_mile, 2),
                cumulative_duration_seconds=round(cum_sec, 1),
                estimated_arrival=est_arrival,
                is_destination=is_dest,
            )
        )

    return checkpoints
