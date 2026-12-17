"""Weather and truck-load risk calculation engine."""
from dataclasses import dataclass
from typing import Dict, Optional

LOW = "LOW"
MODERATE = "MODERATE"
HIGH = "HIGH"
SEVERE = "SEVERE"
NO_TRAVEL = "NO TRAVEL"

RISK_ORDER: Dict[str, int] = {
    LOW: 0,
    MODERATE: 1,
    HIGH: 2,
    SEVERE: 3,
    NO_TRAVEL: 4,
}

# Numeric scores used for average risk calculation across checkpoints
RISK_SCORES: Dict[str, float] = {
    LOW: 1.0,
    MODERATE: 2.0,
    HIGH: 3.0,
    SEVERE: 4.0,
    NO_TRAVEL: 5.0,
}


def max_risk(*risks: str) -> str:
    """Return the highest severity risk level among the provided levels."""
    return max(risks, key=lambda r: RISK_ORDER.get(r, 0))


def calculate_wind_risk(wind_mph: Optional[float]) -> str:
    """Evaluate wind speed risk in mph using exact assessment thresholds."""
    if wind_mph is None:
        return LOW
    if wind_mph < 25.0:
        return LOW
    if wind_mph < 35.0:
        return MODERATE
    if wind_mph < 45.0:
        return HIGH
    if wind_mph < 55.0:
        return SEVERE
    return NO_TRAVEL


def calculate_rain_risk(rain_in_per_hr: Optional[float]) -> str:
    """Evaluate rainfall intensity risk in inches/hour."""
    if rain_in_per_hr is None:
        return LOW
    if rain_in_per_hr < 0.10:
        return LOW
    if rain_in_per_hr < 0.25:
        return MODERATE
    if rain_in_per_hr < 0.50:
        return HIGH
    if rain_in_per_hr <= 1.00:
        return SEVERE
    return NO_TRAVEL


def calculate_snow_risk(snow_in_per_hr: Optional[float]) -> str:
    """Evaluate snowfall intensity risk in inches/hour."""
    if snow_in_per_hr is None:
        return LOW
    if snow_in_per_hr < 0.5:
        return LOW
    if snow_in_per_hr < 1.0:
        return MODERATE
    if snow_in_per_hr < 2.0:
        return HIGH
    if snow_in_per_hr <= 3.0:
        return SEVERE
    return NO_TRAVEL


def calculate_load_risk(wind_mph: Optional[float], load_weight_lb: float) -> tuple[str, Optional[str]]:
    """
    Apply truck load rules based on wind speed and load weight (lb).
    Returns (risk_level, triggered_rule_description).
    """
    if wind_mph is None:
        return LOW, None

    if wind_mph >= 55.0:
        return NO_TRAVEL, "Wind >= 55 mph: NO TRAVEL for every truck"
    if 45.0 <= wind_mph < 55.0 and load_weight_lb > 30000.0:
        return NO_TRAVEL, "Wind 45-54 mph with load > 30,000 lb: NO TRAVEL"
    if 35.0 <= wind_mph < 45.0 and load_weight_lb > 40000.0:
        return SEVERE, "Wind 35-44 mph with load > 40,000 lb: SEVERE"

    return LOW, None


@dataclass(frozen=True)
class RiskAssessment:
    wind_risk: str
    rain_risk: str
    snow_risk: str
    weather_risk: str
    load_risk: str
    load_rule_triggered: Optional[str]
    final_risk: str
    risk_score: float


def assess_checkpoint_risk(
    wind_mph: Optional[float],
    rain_in_per_hr: Optional[float],
    snow_in_per_hr: Optional[float],
    load_weight_lb: float,
) -> RiskAssessment:
    """Compute individual, combined weather, and load-adjusted risk for a checkpoint."""
    w_risk = calculate_wind_risk(wind_mph)
    r_risk = calculate_rain_risk(rain_in_per_hr)
    s_risk = calculate_snow_risk(snow_in_per_hr)
    weather_risk = max_risk(w_risk, r_risk, s_risk)

    load_risk, rule_desc = calculate_load_risk(wind_mph, load_weight_lb)
    final_risk = max_risk(weather_risk, load_risk)

    return RiskAssessment(
        wind_risk=w_risk,
        rain_risk=r_risk,
        snow_risk=s_risk,
        weather_risk=weather_risk,
        load_risk=load_risk,
        load_rule_triggered=rule_desc,
        final_risk=final_risk,
        risk_score=RISK_SCORES[final_risk],
    )
